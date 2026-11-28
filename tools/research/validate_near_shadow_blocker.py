"""Trace the captured frame 12902 near-shadow depth mismatch.

Run with qrenderdoc --python and the capture directories in the follow-up note.
"""
import json, math, os, struct, sys, traceback
from pathlib import Path
import renderdoc as rd

out=Path(os.environ["BOTW_FOG_OUT"])
ref=Path(os.environ["BOTW_DAY_NIGHT_DIR"])
fixtures=json.loads((out/"shadow-fixture-12902.json").read_text(encoding="utf-8-sig"))
clip=fixtures["projection"][0]["reverse_z_clip_from_view_rows"]
report=json.loads((out/"shadow-hotspots-native-projection.json").read_text(encoding="utf-8-sig"))["12902"]
points=[t["checkpoint_xy_z_native_renderer"] for t in report["severe_near_shadow"]["top_tiles"][:3]]
ps=rd.ShaderStage.Pixel
def read(c,native):
    event=8677 if native else report["events"]["renderer"]["expand_event"]
    c.SetFrameEvent(event,True)
    p=c.GetPipelineState()
    tex={t.resourceId:t for t in c.GetTextures()}
    size=720 if native else 2048
    fmt="D16" if native else "D32"
    d=next(r.descriptor for r in p.GetReadOnlyResources(ps) if r.descriptor.resource in tex
           and tex[r.descriptor.resource].width==size and tex[r.descriptor.resource].format.Name()==fmt)
    b=bytes(c.GetTextureData(d.resource,rd.Subresource(d.firstMip,d.firstSlice,0)))
    assert len(b)==size*size*(2 if native else 4),len(b)
    if native:
        def walk(items):
            for item in items:
                yield item
                yield from walk(item.children)
        actions={a.eventId:a for a in walk(c.GetRootActions())}
        px,py=324,366
        offset=2*(py*size+px)
        selected=b[offset:offset+2]
        print("target",px,py,selected.hex())
        for use in c.GetUsage(d.resource):
            if use.eventId>=event or use.usage!=rd.ResourceUsage.CopyDst:
                continue
            if use.eventId!=8657: continue
            source=actions[use.eventId].copySource
            t=tex[source]
            print("copy",use.eventId,str(source),t.width,t.height,t.arraysize)
            c.SetFrameEvent(use.eventId-1,True)
            for layer in range(t.arraysize):
                sub=rd.Subresource(0,layer,0)
                data=bytes(c.GetTextureData(source,sub))
                source_offset=2*(py*t.width+px)
                if data[source_offset:source_offset+2]!=selected:
                    continue
                print("source layer",layer)
                mods=c.PixelHistory(source,px,py,sub,rd.CompType.Typeless)
                hits=[(m.eventId,m.primitiveID,m.postMod.depth) for m in mods
                      if m.Passed() and m.preMod.depth!=m.postMod.depth]
                for e,primitive,depth in hits[-4:]:
                    a=actions[e]
                    print("write",e,primitive,depth,a.numIndices,a.customName)
    for x,y,z,ns,hs in points:
        t=math.tan(math.radians(25.0))
        view=((2*(x+0.5)/640-1)*z*t*1280/720,(1-2*(y+0.5)/360)*z*t,-z,1)
        hom=[sum(a*v for a,v in zip(row,view)) for row in clip]
        u,v,r=(0.5+0.5*hom[0]/hom[3],0.5-0.5*hom[1]/hom[3],hom[2]/hom[3])
        print("point",x,y,"output",ns,hs,"shadow UV, receiver reverse Z",u,v,r)
        radius=math.ceil(size*0.006)
        values=[]
        if not 0 < u < 1 or not 0 < v < 1:
            print("outside shadow UV")
            continue
        for py in range(max(0,int(v*size)-radius),min(size,int(v*size)+radius+1)):
            for px in range(max(0,int(u*size)-radius),min(size,int(u*size)+radius+1)):
                n=py*size+px
                values.append(1-struct.unpack_from("<H",b,2*n)[0]/65535 if native
                              else struct.unpack_from("<f",b,4*n)[0])
        center=int(v*size)*size+int(u*size)
        mid=1-struct.unpack_from("<H",b,2*center)[0]/65535 if native else struct.unpack_from("<f",b,4*center)[0]
        count=sum(d>r+0.002 for d in values)
        print("native" if native else "renderer","depth center/min/max",mid,min(values),max(values),"closer",count,len(values))
with (out/"night-shadow-caster-writer.log").open("w",buffering=1) as log:
    sys.stdout=sys.stderr=log
    try:
        for native,path in ((True,next(ref.glob("*frame12902.rdc"))),(False,out/"renderer-paired-12902-native-projection_capture.rdc")):
            cap=rd.OpenCaptureFile()
            c=None
            try:
                assert cap.OpenFile(str(path),"",None)==rd.ResultCode.Succeeded
                status,c=cap.OpenCapture(rd.ReplayOptions(),None)
                assert status==rd.ResultCode.Succeeded,status
                read(c,native)
            finally:
                if c: c.Shutdown()
                cap.Shutdown()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    sys.exit(0)
