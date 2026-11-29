"""Compare near-rain placement and sky cover in registered frame 85916.

Inputs are local RenderDoc readbacks. The first directory holds the native
EP04 dump, both particle input and sky-cover exports, and the viewer's
rain-ordered-last-calc post-VS export. The second holds the native
billboards-e13902/e13904/e13906 exports. See the hillside baseline notes.
"""

import argparse
import json
import struct
from pathlib import Path

import numpy as np

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("readbacks", type=Path)
parser.add_argument("native_billboards", type=Path)
args = parser.parse_args()
root = args.readbacks
earlier = args.native_billboards

def doc(name):
    return json.loads((root/name).read_text())

def load_maps():
    native = doc("sky-cover-native.json")
    viewer = doc("sky-cover-viewer.json")
    assert native["size"] == [192, 192] and native["format"] == "R16_UNORM"
    x, z, scale, height = native["cus1_map"]
    assert np.isclose(scale, 1 / 192)
    depth = np.fromfile(root / "sky-cover-native.bin", dtype="<u2").reshape(192, 192)
    native_heights = height * (1 - depth / 65535)
    assert viewer["size"] == [512, 705] and viewer["format"] == "R16G16B16A16_FLOAT"
    raw_atlas = np.fromfile(root / "sky-cover-viewer.bin", dtype="<f2")
    atlas = raw_atlas.astype(np.float32).reshape(705, 512, 4)
    source = atlas[321:417, 96:288]
    viewer_heights = np.empty((192, 192), np.float32)
    viewer_heights[::2, :] = source[..., 0] + source[..., 1]
    viewer_heights[1::2, :] = source[..., 2] + source[..., 3]
    xh, xl, zh, zl = atlas[0, 8, :]
    span, _, have_full, active = atlas[0, 9, :]
    assert have_full > 0.5 and active > 0.5
    return {
        "native": (native_heights, [x * 192, z * 192], 192),
        "viewer": (viewer_heights, [xh + xl, zh + zl], span),
    }

def samples(surface, xyz):
    image,corner,span=surface
    uv=(xyz[:,[0,2]]-corner)*(192/span)-.5
    i=np.floor(uv).astype(int)
    f=uv-i
    out=np.zeros(len(uv),np.float64)
    offsets=[(0,0),(1,0),(0,1),(1,1)]
    for x,z in offsets:
        q=i+[x,z]
        w=(f[:,0] if x else 1-f[:,0])*(f[:,1] if z else 1-f[:,1])
        valid=((q>=0)&(q<192)).all(1)
        out[valid]+=w[valid]*image[q[valid,1],q[valid,0]]
    return out

def read_ep04(packed):
    raw=struct.pack("<48I",*(int(w,16) for w in packed["vertex_uniform_words"]["sysEmitterPluginUniformBlock"]))
    return np.frombuffer(raw,dtype="<f4").reshape(12,4)

def points():
    buffers={s:doc("rain-input-"+s+".json")[0]["particle_inputs"] for s in ("native","viewer")}
    n=[read_ep04(d) for d in doc("rain-native-ep04.json")]
    v=buffers["viewer"]
    dynamic=np.array(doc("sky-cover-viewer.json")["dynamic"],np.float32)
    m=np.array(v["box"],np.float32).reshape(8,4)
    vsteps=np.arange(3,dtype=np.float32)[:,None]*np.array(v["step"],np.float32)
    half=dynamic[92:95]
    assert np.allclose(half,[13,5,13])
    output={}
    for side, buffer in buffers.items():
        copies = []
        alive=[p for p in buffer["particles"] if 0 <= p["age"] < p["life"]]
        assert len(alive)==250
        pos=np.array([p["position"] for p in alive],dtype=np.float32)
        emt=np.array([p["birth_matrix"] for p in alive],dtype=np.float32).reshape(-1,3,4)
        world=(emt[:,:,:3]*pos[:,None,:]).sum(-1)+emt[:,:,3]
        world_h=np.column_stack([world,np.ones(len(world),np.float32)])
        for k in range(3):
            if side == "native":
                step = n[k][0, :3]
                area, inverse, extent = n[k][2:6], n[k][6:10], n[k][11, :3]
            else:
                step = vsteps[k, :3]
                area, inverse, extent = m[:4], m[4:], half
            shifted=world_h.copy()
            shifted[:,:3]+=step
            fraction = (shifted @ inverse)[:, :3] / extent / 2 + 0.5
            local = extent * (2 * (fraction - np.floor(fraction)) - 1)
            copies.append(local @ area[:3, :3] + area[3, :3])
        output[side]=(np.concatenate(copies),[a["slot"] for a in alive])
    return output

def project(xyz):
    yaw,pitch=np.deg2rad([104.791658772,13.219825439])
    c,s=np.cos(yaw),np.sin(yaw)
    cp,sp=np.cos(pitch),np.sin(pitch)
    right = np.array([c, 0, -s])
    up = np.array([s * sp, cp, c * sp])
    back = np.array([s * cp, -sp, c * cp])
    q=xyz-[3190.150634765625,301.8456726074219,-1652.33349609375]
    w=q@-back
    scale=360/np.tan(np.deg2rad(25))
    return np.column_stack((640 + scale * (q @ right) / w, 360 - scale * (q @ up) / w, w))

def post_masks(name,slots):
    if name=="viewer":
        directory = root / "rain-ordered-last-calc"
        draw, = json.loads((directory / "post-vs.json").read_text())["draws"]
        assert draw["stride"] == 160 and draw["billboards"] == 768
        data = np.fromfile(directory / draw["file"], dtype="<f4").reshape(3, 256, 4, 40)
        arrays = data[:, slots].reshape(-1, 4, 40)
        return arrays[...,24].max(-1)>1e-6
    arrays=[np.fromfile(earlier/f"billboards-e{e}.bin",dtype="<f4").reshape(270,4,32)[slots] for e in (13902,13904,13906)]
    return np.concatenate(arrays)[...,12].max(-1)>1e-6

maps=load_maps()
world=points()
rows={}
for side,(pos,slots) in world.items():
    a=project(pos)
    # Centres only; no billboard size, distance fade, or depth test.
    inside=(a[:,2]>1)&(a[:,0]>=0)&(a[:,0]<1280)&(a[:,1]>=0)&(a[:,1]<720)
    bottom=inside&(a[:,1]>=480)
    empirical=post_masks(side,slots)
    row={"pre_cover_visible_centres":int(inside.sum()),"pre_cover_bottom_centres":int(bottom.sum()),"map":{}}
    gates = {}
    for mapname,data in maps.items():
        h=samples(data,pos)
        rejected=h>pos[:,1]
        gates[mapname] = rejected
        row["map"][mapname] = {
            "covered": int(rejected.sum()),
            "predicted_covered_but_positive_vs": int((rejected & empirical).sum()),
            "visible_centres": int((inside & ~rejected).sum()),
            "bottom_centres": int((bottom & ~rejected).sum()),
        }
    flipped = gates["native"] != gates["viewer"]
    row["map_flip_any"] = int(flipped.sum())
    row["map_flip_bottom"] = int((bottom & flipped).sum())
    rows[side]=row
print(json.dumps({"map_corners":{k:list(map(float,v[1])) for k,v in maps.items()},"rows":rows},indent=2))
