"""Score six 1280x720 stock screenshots against local presented references.

Rectangles use half-open x/y coordinates. Conservative masks suppress HUD and
the central actor region; they are not semantic segmentation or acceptance.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image

FRAMES = (4188, 12902, 78333, 85916, 133790, 142924)
PAIRS = {'tarrey': (4188,12902), 'hillside': (78333,85916), 'snow': (133790,142924)}
HUD = [(0,0,160,360), (0,27,360,74), (960,540,1280,720)]
# Deliberately broad, fixed across all six images; does not certify that all
# other moving NPCs, footprints or translucent effects are excluded.
ACTOR = [(480,260,800,720)]
CROPS = {'tarrey_left_ground': (150,540,470,680),
         'tarrey_right_road': (720,420,960,480),
         'hillside_right_crown': (1120,180,1280,270),
         'hillside_right_ground': (800,540,928,630),
         'snow_foreground': (320,450,480,630),
         'snow_right_slope': (800,360,960,450)}

def pixels(path):
    with Image.open(path) as image:
        a = np.asarray(image.convert('RGB'), dtype=np.int16)
    if a.shape != (720,1280,3):
        raise ValueError(f'{path}: expected 1280x720 RGB')
    return a

def valid(rectangles):
    mask = np.ones((720,1280), dtype=bool)
    for x0,y0,x1,y1 in rectangles:
        mask[y0:y1,x0:x1] = False
    return mask

def metric(delta, mask):
    data = delta[mask]
    if not len(data):
        return {'pixels': 0, 'mae_rgb8': None, 'signed_rgb8': None}
    return {'pixels': int(len(data)), 'mae_rgb8': float(np.abs(data).mean()),
            'signed_rgb8': data.mean(axis=0).tolist()}


def pixel_agreement(delta, mask):
    errors = np.abs(delta[mask]).max(axis=1)
    return {
        'pixels': int(len(errors)),
        'percent_at_most_max_channel_rgb8': {
            str(limit): float(100*np.count_nonzero(errors <= limit)/len(errors))
            if len(errors) else None
            for limit in (0, 1, 2, 4)
        },
        'p90_max_channel_rgb8': float(np.percentile(errors,90)) if len(errors) else None,
    }


def worst_tiles(delta, environment):
    tiles = []
    for y in range(0, 720 - 63, 64):
        for x in range(0, 1280 - 63, 64):
            sl = np.s_[y:y + 64, x:x + 64]
            m = environment[sl]
            # A mostly masked tile is not a dependable contiguous region.
            if m.sum() < 0.75*m.size:
                continue
            tiles.append({'bounds_xyxy': [x, y, x + 64, y + 64],
                          **metric(delta[sl],m)})
    tiles.sort(key=lambda t: t['mae_rgb8'],reverse=True)
    return tiles[:10]


def lowpass_tiles(delta, environment):
    # Normalize by valid support so excluded HUD or actor pixels do not bleed
    # into their surroundings. Smooth signed RGB before taking the absolute
    # error to distinguish broad shifts from alternating fine detail.
    sigma = 4
    radius = 3 * sigma
    weights = np.exp(-0.5 * (np.arange(-radius, radius + 1) / sigma) ** 2)
    weights = (weights / weights.sum()).astype(np.float32)
    filtered = np.concatenate((delta * environment[..., None], environment[..., None]), axis=2)
    filtered = filtered.astype(np.float32)
    for axis in (0, 1):
        along = np.moveaxis(filtered, axis, 0)
        padded = np.pad(along, ((radius, radius), (0, 0), (0, 0)), mode='edge')
        filtered = np.moveaxis(sum(weight * padded[i:i + len(along)]
                                     for i, weight in enumerate(weights)), 0, axis)
    support = filtered[..., 3]
    valid_support = environment & (support >= 0.95)
    residual = filtered[..., :3] / np.maximum(support[..., None], 1e-6)
    height, width = environment.shape
    tiles = []
    for y0 in range(0, height, 96):
        for x0 in range(0, width, 96):
            x1, y1 = min(x0 + 96, width), min(y0 + 96, height)
            region = np.s_[y0:y1, x0:x1]
            mask = valid_support[region]
            if mask.mean() >= 0.70:
                tiles.append({'bounds_xyxy': [x0, y0, x1, y1],
                              **metric(residual[region], mask)})
    return {'sigma_pixels': sigma, 'tile_edge_pixels': 96,
            'minimum_filter_support': 0.95, 'minimum_tile_coverage': 0.70,
            **metric(residual, valid_support), 'tiles': tiles}


def paired_lowpass_tiles(first, second):
    second_by_bounds = {tuple(tile['bounds_xyxy']): tile for tile in second['tiles']}
    shared = []
    for tile in first['tiles']:
        matching = second_by_bounds.get(tuple(tile['bounds_xyxy']))
        if matching:
            mae = [tile['mae_rgb8'], matching['mae_rgb8']]
            shared.append({'bounds_xyxy': tile['bounds_xyxy'], 'frame_mae_rgb8': mae,
                           'min_mae_rgb8': min(mae)})
    return sorted(shared, key=lambda tile: tile['min_mae_rgb8'], reverse=True)[:10]


def score(reference, candidate, native_class=None, *, lowpass=False):
    delta = candidate - reference
    hud = valid(HUD)
    actor = valid(ACTOR)
    environment = hud & actor
    crops = {}
    for name,(x0,y0,x1,y1) in CROPS.items():
        sl = np.s_[y0:y1,x0:x1]
        crops[name] = {'bounds_xyxy':[x0,y0,x1,y1], **metric(delta[sl],environment[sl])}
    result = {'full':metric(delta,np.ones((720,1280),bool)),
              'hud_excluded':metric(delta,hud), 'actor_excluded':metric(delta,actor),
              'environment':metric(delta,environment), 'crops':crops,
              'environment_pixel_agreement':pixel_agreement(delta,environment),
              'worst_64px_tiles':worst_tiles(delta,environment)}
    if lowpass:
        result['environment_lowpass'] = lowpass_tiles(delta, environment)
    if native_class is not None:
        # Wii U RT0 R8G8_UINT, with class in R. Class 8 is the opaque
        # character route. Hair, blended draws and HUD need separate review.
        opaque_character = native_class == 8
        field = environment & ~opaque_character
        result['native_class8'] = {
            'opaque_character':metric(delta,hud & opaque_character),
            'environment_without_class8':metric(delta,field),
            'environment_without_class8_pixel_agreement':pixel_agreement(delta,field),
            'worst_64px_tiles_without_class8':worst_tiles(delta,field),
        }
    return result


def read_native_class(path):
    raw = np.fromfile(path,dtype=np.uint8)
    if raw.size != 720*1280*2:
        raise ValueError(f'{path}: expected active 1280x720 R8G8_UINT RT0')
    return raw.reshape(720,1280,2)[...,0]

def compare_viewer_repeat(viewer, repeat):
    delta = repeat - viewer
    changed = np.any(delta != 0, axis=2)
    environment = valid(HUD) & valid(ACTOR)
    return {
        'difference': 'repeat minus viewer',
        'full_mae_rgb8': float(np.abs(delta).mean()),
        'full_changed_pixels': int(changed.sum()),
        'environment_mae_rgb8': metric(delta, environment)['mae_rgb8'],
        'environment_pixel_agreement': pixel_agreement(delta, environment),
    }


def frame_paths(parser, values, option, file_type):
    paths = {}
    for spec in values:
        key, separator, path = spec.partition('=')
        try:
            frame = int(key)
        except ValueError:
            parser.error(f'expected {option} FRAME={file_type}, got {spec}')
        if not separator or not path or frame not in FRAMES or frame in paths:
            parser.error(f'expected one {option} FRAME={file_type} per known frame, got {spec}')
        paths[frame] = Path(path)
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference_parent',type=Path)
    parser.add_argument('viewer_dir',type=Path)
    parser.add_argument('--prefix',default='renderer-stock')
    parser.add_argument('--native-class',action='append',default=[],metavar='FRAME=RT0',
                        help='Add the native opaque-character diagnostic for this frame.')
    parser.add_argument('--repeat-viewer',action='append',default=[],metavar='FRAME=PNG',
                        help='Compare a repeat using the same viewer build and settings.')
    parser.add_argument('--lowpass', action='store_true',
                        help='Rank broad RGB residuals shared by both frames of each pair.')
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f'refusing to overwrite {args.output}')
    native_classes = frame_paths(parser, args.native_class, '--native-class', 'RT0')
    repeats = frame_paths(parser, args.repeat_viewer, '--repeat-viewer', 'PNG')
    records = {}
    for frame in FRAMES:
        refs = list(args.reference_parent.rglob(f'*frame{frame}.presented.png'))
        if len(refs) != 1:
            raise ValueError(f'{frame}: expected exactly one reference, found {len(refs)}')
        viewer = args.viewer_dir / f'{args.prefix}-{frame}.png'
        native_class_path = native_classes.get(frame)
        native_class = read_native_class(native_class_path) if native_class_path else None
        view_pixels = pixels(viewer)
        record = {'reference':str(refs[0]), 'viewer':str(viewer),
                  **score(pixels(refs[0]),view_pixels,native_class,lowpass=args.lowpass)}
        if native_class_path:
            record['native_class8']['source'] = str(native_class_path)
        if repeat := repeats.get(frame):
            record['viewer_repeat'] = {'source': str(repeat),
                                       **compare_viewer_repeat(view_pixels, pixels(repeat))}
        records[str(frame)] = record
    pair = {name:{'frames':list(ids),'environment_mean_rgb8':float(np.mean(
            [records[str(f)]['environment']['mae_rgb8'] for f in ids]))} for name,ids in PAIRS.items()}
    if args.lowpass:
        for entry in pair.values():
            first, second = (records[str(frame)]['environment_lowpass'] for frame in entry['frames'])
            entry['worst_paired_lowpass_tiles'] = paired_lowpass_tiles(first, second)
    result = {'schema':1, 'units':'RGB8 codes', 'difference':'viewer minus reference',
              'mask_bounds_xyxy_half_open':{'hud':HUD,'actor':ACTOR},
              'limitations':'Broad geometric exclusions, not semantic masks; no acceptance threshold.',
              'frames':records, 'pairs':pair}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')

if __name__ == '__main__':
    main()
