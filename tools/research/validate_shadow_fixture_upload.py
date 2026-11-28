"""Validate the sampled and rasterized shadow matrices for frame 12902.

Run with qrenderdoc --python. See the fixed-camera projection and caster
check for input capture and JSON names.
"""
import json, os, struct, sys, traceback
from pathlib import Path
import renderdoc as rd

out=Path(os.environ["BOTW_FOG_OUT"])

def rows(data,offset):
    return [[struct.unpack_from("<f",data,offset+4*(4*j+i))[0] for j in range(4)] for i in range(4)]

def product(a,b):
    return [[sum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]

def error(a,b):
    return max(abs(x-y) for p,q in zip(a,b) for x,y in zip(p,q))

def data(c,p,stage,index):
    desc=p.GetConstantBlock(stage,index,0).descriptor
    return bytes(c.GetBufferData(desc.resource,desc.byteOffset,desc.byteSize))

def verify(c):
    report=json.loads((out/"shadow-projection-ab.json").read_text())["12902"]
    event=report["events"]["renderer"]["expand_event"]
    c.SetFrameEvent(event,True)
    pipe=c.GetPipelineState()
    ps=rd.ShaderStage.Pixel
    vs=rd.ShaderStage.Vertex
    view=rows(data(c,pipe,ps,0),3*64)
    light=data(c,pipe,ps,1)
    upload=[rows(light,80*i) for i in range(3)]
    expected=[entry["reverse_z_clip_from_view_rows"] for entry in report["native_shadow_projection"]["projection"]]
    for i,(matrix,point) in enumerate(zip(upload,expected)):
        e=error(product(matrix,view),point)
        print("recipient",i,e)
        assert e<0.002
    images={t.resourceId:t for t in c.GetTextures()}
    res=next(x.descriptor.resource for x in pipe.GetReadOnlyResources(ps) if x.descriptor.resource in images
             and images[x.descriptor.resource].width==2048 and images[x.descriptor.resource].format.Name()=="D32")
    targets={}
    for use in reversed(c.GetUsage(res)):
        if use.eventId>=event or use.usage!=rd.ResourceUsage.DepthStencilTarget:
            continue
        c.SetFrameEvent(use.eventId,False)
        pipe=c.GetPipelineState()
        if not pipe.GetShaderReflection(vs):
            continue
        layer=pipe.GetDepthTarget().firstSlice
        if layer in targets or layer>=len(upload):
            continue
        comparisons=[]
        for i,block in enumerate(pipe.GetShaderReflection(vs).constantBlocks):
            b=data(c,pipe,vs,i)
            if len(b)>=64:
                comparisons.append((error(rows(b,0),upload[layer]),block.name))
        if comparisons:
            value,name=min(comparisons)
            targets[layer]=[use.eventId,value,name]
            print("caster",layer,targets[layer])
        if len(targets)==3: break
    assert len(targets)==3 and max(x[1] for x in targets.values())<0.002

with (out/"shadow-fixture-upload.log").open("w",buffering=1) as log:
    sys.stdout=sys.stderr=log
    cap=rd.OpenCaptureFile()
    c=None
    try:
        assert cap.OpenFile(str(out/"renderer-paired-12902-native-projection_capture.rdc"),"",None)==rd.ResultCode.Succeeded
        status,c=cap.OpenCapture(rd.ReplayOptions(),None)
        assert status==rd.ResultCode.Succeeded,status
        verify(c)
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    finally:
        if c: c.Shutdown()
        cap.Shutdown()
    sys.exit(0)
