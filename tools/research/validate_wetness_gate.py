"""Replay and compare receiver inputs for Wii U rain frame 85916.

Run with qrenderdoc --python. BOTW_FOG_OUT contains the viewer capture's
stage-85916-renderer.json and the original stage-85916-original.json.
Use stage snapshots with BOTW_STAGE_MATCH_CORNER=0,0. Set BOTW_WETNESS_GATE
to "viewer" for the guarded replay and provide BOTW_WETNESS_VIEWER,
BOTW_WETNESS_VIEWER_EVENT (from the stage snapshot), and BOTW_SPIRV_CROSS.
Then set it to "compare" and BOTW_WETNESS_NATIVE_PROBE to the directory
produced by validate_native_wetness_inputs.py.
"""
import base64
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import traceback
from pathlib import Path

out = Path(os.environ["BOTW_FOG_OUT"])


def probe_viewer():
    import renderdoc as rd

    event = int(os.environ["BOTW_WETNESS_VIEWER_EVENT"])
    expected = "8302586dc29511aab48d54dc0d91959c219c3f46c00c0a0fa0c0b315d58ddb10"
    stage = rd.ShaderStage.Pixel
    cap = rd.OpenCaptureFile()
    replay = None

    try:
        assert cap.OpenFile(os.environ["BOTW_WETNESS_VIEWER"], "", None) == rd.ResultCode.Succeeded
        status, replay = cap.OpenCapture(rd.ReplayOptions(), None)
        assert status == rd.ResultCode.Succeeded, status
        replay.SetFrameEvent(event, True)
        pipe = replay.GetPipelineState()
        original = pipe.GetShader(stage)
        raw = bytes(pipe.GetShaderReflection(stage).rawBytes)
        assert hashlib.sha256(raw).hexdigest() == expected
        target = pipe.GetOutputTargets()[0]
        tex = next(t for t in replay.GetTextures() if t.resourceId == target.resource)
        assert (tex.width, tex.height, tex.format.Name()) == (640, 360, "R8G8B8A8_UNORM")
        def read():
            return bytes(replay.GetTextureData(target.resource, rd.Subresource(target.firstMip, target.firstSlice, 0)))
        stock = read()
        source = subprocess.check_output(
            [os.environ["BOTW_SPIRV_CROSS"], "-", "--vulkan-semantics"], input=raw,
        ).decode("utf-8")
        anchor, = re.findall(r"    return _40\(vec4\([^\r\n]+;", source)
        assert "_1712" in anchor and "_1491" in anchor
        assert source.count(anchor) == 1

        def probe(filename, rgba):
            new = """
        float worldY = _1689._m0._m4.y;
        float normalY = _1689._m2._m1.y;
        float flag = _1689._m2._m4;
        float wetGate = clamp(_1712 - worldY + 1.2999999523162841796875 - flag * (2.0 * normalY - 1.0), 0.0, 1.0);
        uint packedY = uint(roundEven(clamp((worldY - 256.0) / 128.0, 0.0, 1.0) * 65535.0));
        uint packedCover = uint(roundEven(clamp((_1712 - 256.0) / 128.0, 0.0, 1.0) * 65535.0));
        return _40(RGBA, vec4(0.0), vec4(0.0), vec2(0.0));
    """.replace("RGBA", rgba)
            patched = source.replace(anchor, new)
            shader, err = replay.BuildTargetShader("main", rd.ShaderEncoding.GLSL, patched.encode("utf-8"),
                                                  rd.ShaderCompileFlags(), stage)
            assert shader != rd.ResourceId.Null(), err
            replay.ReplaceResource(original, shader)
            try:
                replay.SetFrameEvent(event, True)
                pixels = read()
            finally:
                replay.RemoveReplacement(original)
                replay.FreeTargetResource(shader)
                replay.SetFrameEvent(event, True)
                assert read() == stock
            assert pixels != stock
            (out / filename).write_bytes(pixels)

        probe("viewer-gate-receiver.rgba8", "vec4(float(packedY >> 8u) / 255.0, float(packedY & 255u) / 255.0, normalY, flag)")
        probe("viewer-gate-cover.rgba8", "vec4(float(packedCover >> 8u) / 255.0, float(packedCover & 255u) / 255.0, wetGate, 1.0)")
        (out / "viewer-gate.json").write_text(json.dumps({"event": event, "stock_restored": True}))
    finally:
        if replay:
            replay.Shutdown()
        cap.Shutdown()


def compare_receiver_terms():
    native = Path(os.environ["BOTW_WETNESS_NATIVE_PROBE"])


    def data(snapshot, key):
        return base64.b64decode(snapshot[key]["tuple"][3]["bytes"])


    def pair(name):
        return json.loads((out / ("stage-85916-" + name + ".json")).read_text(encoding="utf-8"))


    def clamp(x):
        return min(max(x, 0.0), 1.0)


    def gate(height, y, normal, flag):
        w = clamp(height - y + 1.3 - flag * (2 * normal - 1))
        return 1 - w ** 3


    def read(path, name):
        return (path / (name + ".rgba8")).read_bytes()


    def value(hi, lo):
        return hi * 256 + lo


    def meters(packed):
        return 256.0 + 128.0 * packed / 65535.0


    a, b = pair("original"), pair("renderer")
    c0, c1 = data(a, "class"), data(b, "class")
    d0, d1 = data(a, "depth"), data(b, "depth")
    r0 = read(native, "85916-wetness-gate-receiver")
    r1 = read(out, "viewer-gate-receiver")
    w0 = read(native, "85916-wetness-gate-w")
    q0 = read(native, "85916-class4-probe")
    q1 = read(out, "viewer-gate-cover")
    cohorts = {k: [] for k in ("matched", "tight_2cm")}
    for y in range(20, 340):
        for x in range(20, 620):
            p = y * 640 + x
            if any(struct.unpack_from("<H", c, 2 * p)[0] != 1028 for c in (c0, c1)):
                continue
            z = 1.0 + 24999 * struct.unpack_from("<f", d0, 4 * p)[0]
            rev = struct.unpack_from("<f", d1, 4 * (2 * x + 2 * y * 1280))[0]
            if rev <= 0:
                continue
            dz = abs(z - 1.0 / rev)
            if dz > max(0.5, 0.02 * z):
                continue
            i = 4 * p
            assert q0[i + 3] == 197 and q1[i + 3] == 255
            ry0, ry1, cov1 = [value(v[i], v[i+1]) for v in (r0, r1, q1)]
            if min(ry0, ry1, cov1) <= 0 or max(ry0, ry1, cov1) >= 65535:
                continue
            cov0 = 1000.0 * (1.0 - value(q0[i], q0[i + 2]) / 65535.0)
            y0, y1, cov1 = map(meters, [ry0, ry1, cov1])
            n0, n1, f0, f1 = [buf[k] / 255.0 for buf, k in ((r0, i+2), (r1, i+2), (r0, i+3), (r1, i+3))]
            g0, g1 = 1 - (w0[i] / 255.0) ** 3, 1 - (q1[i + 2] / 255.0) ** 3
            terms = {
                "height_mae_m": abs(cov0 - cov1), "world_y_mae_m": abs(y0 - y1),
                "normal_mae": abs(n0 - n1), "flag_mismatch": int(f0 != f1),
                "gate_mae": abs(g0 - g1), "native_rebuild": abs(g0 - gate(cov0, y0, n0, f0)),
                "viewer_rebuild": abs(g1 - gate(cov1, y1, n1, f1)),
                "swap_cover_mae": abs(g0 - gate(cov0, y1, n1, f1)),
                "swap_y_mae": abs(g0 - gate(cov1, y0, n1, f1)),
                "swap_normal_mae": abs(g0 - gate(cov1, y1, n0, f1)),
                "swap_flag_mae": abs(g0 - gate(cov1, y1, n1, f0)),
                "swap_cover_y_mae": abs(g0 - gate(cov0, y0, n1, f1)),
            }
            cohorts["matched"].append(terms)
            if dz < 0.02:
                cohorts["tight_2cm"].append(terms)
    report = {}
    for name, values in cohorts.items():
        assert values, name
        report[name] = {k: sum(v[k] for v in values) / len(values) for k in values[0]}
        report[name]["pixels"] = len(values)
    (out / "gate-comparison.json").write_text(json.dumps(report, indent=2))


mode = os.environ["BOTW_WETNESS_GATE"]
try:
    {"viewer": probe_viewer, "compare": compare_receiver_terms}[mode]()
except Exception:
    (out / f"wetness-gate-{mode}.log").write_text(traceback.format_exc(), encoding="utf-8")
    sys.exit(1)
sys.exit(0)
