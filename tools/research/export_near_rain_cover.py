"""Export the volume-cover inputs for the fixed hillside near-rain audit.

Run in RenderDoc Python. Use BOTW_NEAR_AUDIT for the output directory,
BOTW_NEAR_CAPTURE for the local RDC and BOTW_NEAR_SIDE=native or viewer.
The native event defaults to 13902. Pass BOTW_NEAR_EVENT for another
event, including the local age-matched viewer event. The JSON report is
published after its accompanying sky-cover binary is written.
"""

import json
import os
from pathlib import Path
import struct
import sys
import traceback
import renderdoc as rd

root=Path(os.environ["BOTW_NEAR_AUDIT"])
side=os.environ["BOTW_NEAR_SIDE"]
assert side in ("native", "viewer")
report=root/f"sky-cover-{side}.json"
native=side=="native"
capture=rd.OpenCaptureFile()
replay=None
try:
    assert capture.OpenFile(os.environ["BOTW_NEAR_CAPTURE"],"",None)==rd.ResultCode.Succeeded
    status,replay=capture.OpenCapture(rd.ReplayOptions(),None)
    assert status==rd.ResultCode.Succeeded,status
    event = int(os.environ["BOTW_NEAR_EVENT"]) if "BOTW_NEAR_EVENT" in os.environ else (13902 if native else 22275)
    replay.SetFrameEvent(event,True)
    p=replay.GetPipelineState()
    vs=rd.ShaderStage.Vertex
    reflection=p.GetShaderReflection(vs)
    textures={t.resourceId:t for t in replay.GetTextures()}
    bindings=p.GetReadOnlyResources(vs)
    result={"event": event}
    if native:
        binding,=[x for x in bindings if reflection.readOnlyResources[x.access.index].name=="textureUnitVS9"]
        ranges=rd.DescriptorRange()
        access=binding.access
        samplers=[x for x in p.GetSamplers(vs) if reflection.samplers[x.access.index].name=="textureUnitVS9"]
        if samplers:
            access=samplers[0].access
        ranges.offset=access.byteOffset
        ranges.descriptorSize=access.byteSize
        ranges.count=1
        s,=replay.GetSamplerDescriptors(access.descriptorStore,[ranges])
        result["sampler"]=[str(x) for x in (s.addressU,s.addressV,s.filter.minify,s.filter.magnify,s.filter.mip)]
        def words(name,offset,count):
            d,=[x.descriptor for x in p.GetConstantBlocks(vs) if reflection.constantBlocks[x.access.index].name==name]
            return struct.unpack("<%df"%count,replay.GetBufferData(d.resource,d.byteOffset+offset,count*4))
        result["cus1_map"]=words("uniformBlockVS13_var",32*16,4)
        result["dynamic"]=words("uniformBlockVS8_var",0,48)
    else:
        binding,=[x for x in bindings if x.descriptor.resource in textures and
                   (textures[x.descriptor.resource].width,textures[x.descriptor.resource].height)==(512,705)]
        buffers={b.resourceId:b.length for b in replay.GetBuffers()}
        d,=[x.descriptor for x in p.GetReadWriteResources(vs) if buffers.get(x.descriptor.resource)==528]
        result["dynamic"]=list(struct.unpack("<132f",replay.GetBufferData(d.resource,d.byteOffset,528)))
    d=binding.descriptor
    t=textures[d.resource]
    result["size"]=[t.width,t.height]
    result["format"]=t.format.Name()
    raw=bytes(replay.GetTextureData(d.resource,rd.Subresource(d.firstMip,d.firstSlice,0)))
    (root/f"sky-cover-{side}.bin").write_bytes(raw)
    report.write_text(json.dumps(result,indent=2))
except Exception:
    report.with_suffix(".log").write_text(traceback.format_exc())
    sys.exit(1)
finally:
    if replay: replay.Shutdown()
    capture.Shutdown()
sys.exit(0)
