"""Compare camera depth and Expand AO in two fixed-renderer captures."""
import json, os, struct, sys, traceback
from pathlib import Path
import renderdoc as rd

OUT = Path(os.environ["BOTW_FOG_OUT"])
PS = rd.ShaderStage.Pixel
SUB = rd.Subresource(0,0,0)

def actions(items):
    for item in items:
        yield item
        yield from actions(item.children)

def read(c):
    imgs={t.resourceId:t for t in c.GetTextures()}
    for a in reversed(list(actions(c.GetRootActions()))):
        if a.numIndices != 3 or a.instanceOffset != 4 or not a.outputs:
            continue
        t=imgs.get(a.outputs[0])
        if not t or (t.width,t.height,t.format.Name())!=(640,360,"R8G8B8A8_UNORM"):
            continue
        c.SetFrameEvent(a.eventId,False)
        p=c.GetPipelineState()
        shader=p.GetShaderReflection(PS)
        if shader and shader.entryPoint=="expand":
            break
    else:
        raise RuntimeError("Field Expand draw not found")
    c.SetFrameEvent(a.eventId,True)
    p=c.GetPipelineState()
    d=next(x.descriptor for x in p.GetReadOnlyResources(PS)
           if x.descriptor.resource in imgs and imgs[x.descriptor.resource].width==1280
           and imgs[x.descriptor.resource].format.Name()=="D32")
    depth=bytes(c.GetTextureData(d.resource,SUB))
    expand=bytes(c.GetTextureData(a.outputs[0],SUB))
    cls=bytes(c.GetTextureData(p.GetDepthTarget().resource,SUB))
    return a.eventId, depth, expand, cls

def load(name):
    cap=rd.OpenCaptureFile()
    c=None
    try:
        assert cap.OpenFile(str(OUT/name),"",None)==rd.ResultCode.Succeeded
        status,c=cap.OpenCapture(rd.ReplayOptions(),None)
        assert status==rd.ResultCode.Succeeded,status
        return read(c)
    finally:
        if c: c.Shutdown()
        cap.Shutdown()

def compare(a,b):
    ae,ad,ax,ac=a
    be,bd,bx,bc=b
    x,y=492,442
    target=lambda data,x,y: struct.unpack_from("<f",data,4*(1280*y+x))[0]
    metres=lambda d: 1/d if d>0 else 25000.
    patch=[(target(ad,i,j),target(bd,i,j)) for j in range(y-6,y+7) for i in range(x-6,x+7)]
    matched=changes=ao_down=ao_up=0
    for i,((old,),(new,)) in enumerate(zip(struct.iter_unpack("<H",ac),struct.iter_unpack("<H",bc))):
        if old!=1028 or new!=1028:continue
        matched+=1
        before,after=ax[4*i+2],bx[4*i+2]
        changes+=before!=after
        ao_down+=before>after
        ao_up+=before<after
    moved=[(i%1280,i//1280,before,after) for i,((before,),(after,)) in enumerate(
            zip(struct.iter_unpack("<f",ad),struct.iter_unpack("<f",bd))) if after>before+1e-6]
    full_nearer=len(moved)
    closest=min(moved,key=lambda v:(v[0]-x)**2+(v[1]-y)**2) if moved else None
    return dict(expand_events=[ae,be], nearest_depth_diff_to_center=closest, closer_full_depth_pixels=full_nearer,
                center_depth_metres=[metres(target(d,x,y)) for d in (ad,bd)],
                patch_sub_20m=[sum(metres(row[k])<20.0 for row in patch) for k in (0,1)],
                common_field_pixels=matched, changes_to_ao=changes, darker_ao=ao_down, lighter_ao=ao_up)

mode = os.environ.get("BOTW_GRASS_CAPTURE_MODE", "experiment")
report_path = OUT / f"grass-prepass-{mode}-validation"
with report_path.with_suffix(".log").open("w", buffering=1) as log:
    sys.stdout=sys.stderr=log
    try:
        a=load("renderer-paired-4188-grass-depth-control_capture.rdc")
        b=load(f"renderer-paired-4188-grass-depth-{mode}_capture.rdc")
        report=compare(a,b)
        report_path.with_suffix(".json").write_text(json.dumps(report, indent=2))
        print(report)
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    sys.exit(0)
