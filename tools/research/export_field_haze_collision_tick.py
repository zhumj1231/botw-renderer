"""Export verified native E12526 inputs for the FCSF collision audit.

Run with qrenderdoc --python after setting BOTW_FCSF_CAPTURE and BOTW_FCSF_OUT.
The output directory must be new or empty.
"""
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import traceback
import renderdoc as rd

EVENT = 12526
EXPECTED_SHADER = 'b3559536d27a8e55030badbc498bdefea65030d44107e573f7fba2966f3fc519'
EXPECTED_COPIES = (12530, 12534)

def walk(actions):
    for action in actions:
        yield action
        yield from walk(action.children)

def child(node, name):
    return next((node.GetChild(i) for i in range(node.NumChildren())
                 if node.GetChild(i).name == name), None)

def sha(data):
    return hashlib.sha256(data).hexdigest()

capture = rd.OpenCaptureFile()
replay = None
try:
    path = Path(os.environ['BOTW_FCSF_CAPTURE'])
    out = Path(os.environ['BOTW_FCSF_OUT'])
    if out.exists() and any(out.iterdir()):
        raise RuntimeError('BOTW_FCSF_OUT must be an empty directory')
    out.mkdir(parents=True, exist_ok=True)
    if capture.OpenFile(str(path), '', None) != rd.ResultCode.Succeeded:
        raise RuntimeError('Unable to open capture')
    status, replay = capture.OpenCapture(rd.ReplayOptions(), None)
    if status != rd.ResultCode.Succeeded:
        raise RuntimeError('Unable to open replay: ' + str(status))
    actions = {a.eventId: a for a in walk(replay.GetRootActions())}
    action = actions[EVENT]
    replay.SetFrameEvent(EVENT, True)
    pipe = replay.GetPipelineState()
    vs = pipe.GetShaderReflection(rd.ShaderStage.Vertex)
    digest = sha(bytes(vs.rawBytes))
    if digest != EXPECTED_SHADER or action.numIndices != 1 or action.numInstances != 102:
        raise RuntimeError(f'Unexpected E12526 shader/draw: {digest}, {action.numIndices}, {action.numInstances}')
    constant, = (item for item in pipe.GetConstantBlocks(rd.ShaderStage.Vertex)
                 if vs.constantBlocks[item.access.index].name == 'ufBlock_var')
    block = constant.descriptor
    uniforms = bytes(replay.GetBufferData(block.resource, block.byteOffset, 58 * 16))
    frame_clock, = struct.unpack_from('<f', uniforms)
    if frame_clock != 1835.0:
        raise RuntimeError(f'Unexpected E12526 emitter clock: {frame_clock}')
    resources = pipe.GetReadOnlyResources(rd.ShaderStage.Vertex)
    depth, = (x for x in resources
              if vs.readOnlyResources[x.access.index].name == 'textureUnitVS6')
    textures = {t.resourceId: t for t in replay.GetTextures()}
    desc = depth.descriptor
    tex = textures[desc.resource]
    if (tex.width, tex.height, tex.format.Name()) != (1280, 720, 'D32'):
        raise RuntimeError('Unexpected E12526 depth format or dimensions')
    raw_depth = bytes(replay.GetTextureData(desc.resource, rd.Subresource(desc.firstMip, desc.firstSlice, 0)))
    if len(raw_depth) != 1280 * 720 * 4:
        raise RuntimeError('Unexpected D32 byte count')
    (out / 'e12526-depth.bin').write_bytes(raw_depth)

    samplers = [x.access for x in pipe.GetSamplers(rd.ShaderStage.Vertex)
                if vs.samplers[x.access.index].name == 'textureUnitVS6']
    access = samplers[0] if samplers else depth.access
    sampler_range = rd.DescriptorRange()
    sampler_range.offset, sampler_range.descriptorSize, sampler_range.count = access.byteOffset, access.byteSize, 1
    sampler, = replay.GetSamplerDescriptors(access.descriptorStore, [sampler_range])
    info = {'event': EVENT, 'sha256': digest,
            'draw': dict(indices=action.numIndices, instances=action.numInstances,
                         baseVertex=action.baseVertex, vertexOffset=action.vertexOffset,
                         instanceOffset=action.instanceOffset),
            'sampler': [str(x) for x in (sampler.addressU, sampler.addressV,
                        sampler.filter.minify, sampler.filter.magnify, sampler.filter.mip)],
            'attr': [], 'copies': [],
            'depth': {'file': 'e12526-depth.bin', 'width': tex.width, 'height': tex.height,
                      'format': tex.format.Name(), 'sha256': sha(raw_depth)}}
    (out / 'e12526-ubo-0.bin').write_bytes(uniforms)
    buffers = pipe.GetVBuffers()
    known_inputs = {f'attrDataSem{index}' for index in range(11)}
    for entry in pipe.GetVertexInputs():
        if not entry.used or entry.name not in known_inputs:
            continue
        bound = buffers[entry.vertexBuffer]
        if bound.resourceId == rd.ResourceId.Null():
            continue
        count = action.numInstances if entry.perInstance else action.numIndices
        first = action.instanceOffset if entry.perInstance else action.vertexOffset
        start = bound.byteOffset + entry.byteOffset + first * bound.byteStride
        raw = bytes(replay.GetBufferData(bound.resourceId, start, (count - 1) * bound.byteStride + 16))
        filename = f'e{EVENT}-{entry.name}.bin'
        (out / filename).write_bytes(raw)
        info['attr'].append(dict(name=entry.name, format=entry.format.Name(), index=entry.vertexBuffer,
                                 stride=bound.byteStride, resource=str(bound.resourceId),
                                 offset=start, bytes=len(raw), file=filename))
    if {entry['name'] for entry in info['attr']} != known_inputs:
        raise RuntimeError('E12526 vertex inputs do not match the registered stream-out layout')
    structured = replay.GetStructuredFile()
    for event in EXPECTED_COPIES:
        a = actions[event]
        chunk = structured.chunks[a.events[-1].chunkIndex]
        regions = child(chunk, 'pRegions')
        if regions is None or regions.NumChildren() != 1:
            raise RuntimeError(f'Unexpected copy layout at E{event}')
        region = regions.GetChild(0)
        src, dst, size = [child(region, n).data.basic.u for n in ('srcOffset', 'dstOffset', 'size')]
        if size != action.numInstances * 16:
            raise RuntimeError(f'Unexpected copy size at E{event}: {size}')
        replay.SetFrameEvent(EVENT, True)
        before = bytes(replay.GetBufferData(a.copySource, src, size))
        replay.SetFrameEvent(event, True)
        after = bytes(replay.GetBufferData(a.copyDestination, dst, size))
        if before != after or len(after) != size:
            raise RuntimeError(f'Copy verification failed at E{event}')
        filename = f'e{event}-copy.bin'
        (out / filename).write_bytes(after)
        info['copies'].append(dict(event=event, src=src, dst=dst, size=size,
                                   file=filename, sha256=sha(after)))
    (out / 'native-e12526-verified-copy.json').write_text(json.dumps(info, indent=2) + '\n', encoding='utf8')
except Exception:
    traceback.print_exc()
    sys.exit(1)
finally:
    if replay:
        replay.Shutdown()
    capture.Shutdown()
sys.exit(0)
