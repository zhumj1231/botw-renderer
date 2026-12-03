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

def score(reference, candidate):
    delta = candidate - reference
    hud = valid(HUD)
    actor = valid(ACTOR)
    environment = hud & actor
    tiles = []
    for y in range(0,720,64):
        for x in range(0,1280,64):
            sl = np.s_[y:min(y+64,720),x:min(x+64,1280)]
            m = environment[sl]
            # A mostly masked tile is not a dependable contiguous region.
            if m.sum() < 0.75*m.size:
                continue
            tiles.append({'bounds_xyxy': [x,y,min(x+64,1280),min(y+64,720)],
                          **metric(delta[sl],m)})
    tiles.sort(key=lambda t: t['mae_rgb8'],reverse=True)
    crops = {}
    for name,(x0,y0,x1,y1) in CROPS.items():
        sl = np.s_[y0:y1,x0:x1]
        crops[name] = {'bounds_xyxy':[x0,y0,x1,y1], **metric(delta[sl],environment[sl])}
    return {'full':metric(delta,np.ones((720,1280),bool)),
            'hud_excluded':metric(delta,hud), 'actor_excluded':metric(delta,actor),
            'environment':metric(delta,environment), 'crops':crops, 'worst_64px_tiles':tiles[:10]}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference_parent',type=Path)
    parser.add_argument('viewer_dir',type=Path)
    parser.add_argument('--prefix',default='renderer-stock')
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f'refusing to overwrite {args.output}')
    records = {}
    for frame in FRAMES:
        refs = list(args.reference_parent.rglob(f'*frame{frame}.presented.png'))
        if len(refs) != 1:
            raise ValueError(f'{frame}: expected exactly one reference, found {len(refs)}')
        viewer = args.viewer_dir / f'{args.prefix}-{frame}.png'
        records[str(frame)] = {'reference':str(refs[0]), 'viewer':str(viewer),
                               **score(pixels(refs[0]),pixels(viewer))}
    pair = {name:{'frames':list(ids),'environment_mean_rgb8':float(np.mean(
            [records[str(f)]['environment']['mae_rgb8'] for f in ids]))} for name,ids in PAIRS.items()}
    result = {'schema':1, 'units':'RGB8 codes', 'difference':'viewer minus reference',
              'mask_bounds_xyxy_half_open':{'hud':HUD,'actor':ACTOR},
              'limitations':'Broad geometric exclusions, not semantic masks; no acceptance threshold.',
              'frames':records, 'pairs':pair}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')

if __name__ == '__main__':
    main()
