"""Read fixed Tarrey window pixels before display mapping and native slot 5."""
import json, os, struct, traceback
from pathlib import Path
import renderdoc as rd

out = Path(os.environ["BOTW_WINDOW_OUT"])
pixel_stage = rd.ShaderStage.Pixel
points = {"central_pane": (630, 247), "right_pane": (744, 254), "central_wall": (632, 236), "right_wall": (744, 243), "sky": (640, 45)}


def walk(root):
    for action in root:
        yield action
        yield from walk(action.children)


def decode(value, bits):
    exponent, fraction = divmod(value, 1 << bits)
    return (bool(exponent) + fraction / (1 << bits)) * 2.0 ** (max(exponent, 1) - 15)


def sample_rgb(replay, tex, binding):
    data = bytes(replay.GetTextureData(tex.resourceId, rd.Subresource(binding.firstMip, binding.firstSlice, 0)))
    result = {}
    for label, (x, y) in points.items():
        index = y * tex.width + x
        if tex.format.Name() == "R11G11B10_FLOAT":
            value = struct.unpack_from("<I", data, 4 * index)[0]
            result[label] = [decode(value & 2047, 6), decode((value >> 11) & 2047, 6), decode(value >> 22, 5)]
        elif tex.format.Name() == "R16G16B16A16_FLOAT":
            result[label] = list(struct.unpack_from("<4e", data, 8 * index))
        else:
            assert tex.format.Name() == "R8G8B8A8_UNORM", tex.format.Name()
            result[label] = list(data[4*index:4*index+4])
    return {"format": tex.format.Name(), "samples": result}


def inspect(path, native):
    cap = rd.OpenCaptureFile()
    replay = None
    try:
        assert cap.OpenFile(str(path), "", None) == rd.ResultCode.Succeeded
        status, replay = cap.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        textures = {tex.resourceId: tex for tex in replay.GetTextures()}
        draws = [a for a in walk(replay.GetRootActions()) if a.flags & rd.ActionFlags.Drawcall]
        display_event = 12258
        if not native:
            for action in reversed(draws):
                if action.numIndices != 3:
                    continue
                replay.SetFrameEvent(action.eventId, False)
                reflection = replay.GetPipelineState().GetShaderReflection(pixel_stage)
                if reflection and reflection.entryPoint == "hdr_compose":
                    display_event = action.eventId
                    break
            else:
                raise AssertionError("No renderer hdr_compose draw")
        replay.SetFrameEvent(display_event, True)
        p = replay.GetPipelineState()
        ref = p.GetShaderReflection(pixel_stage)
        for resource in p.GetReadOnlyResources(pixel_stage):
            b = resource.descriptor
            tex = textures.get(b.resource)
            if tex is None:
                continue
            if native and ref.readOnlyResources[resource.access.index].name == "textureUnitPS1":
                break
            if not native and (tex.width, tex.height, tex.format.Name()) == (1280, 720, "R16G16B16A16_FLOAT"):
                break
        else:
            raise AssertionError("No final HDR source")
        report = {"display_event": display_event, "display_hdr": sample_rgb(replay, tex, b)}
        if native:
            for a in reversed(draws):
                if a.eventId >= 8677 or len(a.outputs) < 6:
                    continue
                tex = textures.get(a.outputs[5])
                if tex and (tex.width, tex.height, tex.format.Name()) == (1280, 720, "R11G11B10_FLOAT"):
                    replay.SetFrameEvent(a.eventId, True)
                    targets = replay.GetPipelineState().GetOutputTargets()
                    report["gbuffer_emission_event"] = a.eventId
                    report["gbuffer_emission"] = sample_rgb(replay, tex, targets[5])
                    break
            else:
                raise AssertionError("No native slot 5 emission attachment")
        return report
    finally:
        if replay:
            replay.Shutdown()
        cap.Shutdown()


try:
    result = {"points": points,
              "native": inspect(Path(os.environ["BOTW_WINDOW_NATIVE"]), True),
              "renderer": inspect(Path(os.environ["BOTW_WINDOW_RENDERER"]), False)}
    (out / "12902-window-hdr.json").write_text(json.dumps(result, indent=2))
except Exception:
    (out / "12902-window-hdr.log").write_text(traceback.format_exc())
    raise
