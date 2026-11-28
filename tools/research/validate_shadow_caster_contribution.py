"""Measure a native skinned draw in frame 12902 using its near-shadow target."""
import json, math, os, struct, sys, traceback
from pathlib import Path
import renderdoc as rd

out=Path(os.environ["BOTW_FOG_OUT"])
ref=Path(os.environ["BOTW_DAY_NIGHT_DIR"])
reference=json.loads((out/"shadow-fixture-12902.json").read_text(encoding="utf-8-sig"))
rows=reference["projection"][0]["reverse_z_clip_from_view_rows"]
report=json.loads((out/"shadow-hotspots-native-projection.json").read_text(encoding="utf-8-sig"))["12902"]
caster_event=int(os.environ.get("BOTW_CASTER_EVENT","5599"))
ps=rd.ShaderStage.Pixel
sub=rd.Subresource(0,0,0)

def walk(steps):
    for a in steps:
        yield a
        yield from walk(a.children)

def screen_bounds(replay, action):
    replay.SetFrameEvent(action.eventId, True)
    pipe = replay.GetPipelineState()
    viewport = pipe.GetViewport(0)
    mesh = replay.GetPostVSData(0, 0, rd.MeshDataStage.VSOut)
    index = pipe.GetIBuffer()
    assert index.byteStride == 2
    index_data = replay.GetBufferData(index.resourceId,
                                     index.byteOffset + action.indexOffset * index.byteStride,
                                     action.numIndices * index.byteStride)
    count = 1 + max(vertex for vertex, in struct.iter_unpack("<H", bytes(index_data)))
    data = bytes(replay.GetBufferData(mesh.vertexResourceId, mesh.vertexByteOffset,
                                      count * mesh.vertexByteStride))

    def view_point(clip):
        matrix = [list(row) + [value] for row, value in zip(rows, clip)]
        for col in range(4):
            pivot = max(range(col, 4), key=lambda j: abs(matrix[j][col]))
            matrix[col], matrix[pivot] = matrix[pivot], matrix[col]
            matrix[col] = [v / matrix[col][col] for v in matrix[col]]
            for j in range(4):
                if j != col:
                    factor = matrix[j][col]
                    matrix[j] = [a - factor*b for a, b in zip(matrix[j], matrix[col])]
        return [row[-1] for row in matrix]

    f = math.tan(math.radians(25.0))
    points = []
    for i in range(count):
        x, y, z, w = struct.unpack_from("<4f", data, i * mesh.vertexByteStride)
        if w == 0.0:
            continue
        sx, sy, sz, sw = view_point((x/w, (-y if viewport.height > 0 else y)/w, 1-z/w, 1))
        if sz < 0.0:
            points.append((640*(1+sx/(-sz*f*1280/720)), 360*(1-sy/(-sz*f)), -sz/sw))
    return {"vertices": len(points), "xy_depth_bounds": [[min(axis), max(axis)] for axis in zip(*points)]}


def read(c,native):
    steps={a.eventId:a for a in walk(c.GetRootActions())}
    event=report["events"]["original" if native else "renderer"]["expand_event"]
    c.SetFrameEvent(event,True)
    pipe=c.GetPipelineState()
    images={t.resourceId:t for t in c.GetTextures()}
    target=steps[event].outputs[5 if native else 0]
    cls=bytes(c.GetTextureData(pipe.GetDepthTarget().resource,sub))
    d=next(a.descriptor.resource for a in pipe.GetReadOnlyResources(ps)
           if a.descriptor.resource in images and (
            (images[a.descriptor.resource].width,images[a.descriptor.resource].format.Name())
            ==((640,"R32_FLOAT") if native else (1280,"D32"))))
    scene=bytes(c.GetTextureData(d,sub))
    result=dict(depth=scene, expand=bytes(c.GetTextureData(target,sub)), classes=cls)
    if native:
        source=steps[8657].copySource
        assert images[source].width==768
        values=[]
        for event in (caster_event-1,caster_event):
            c.SetFrameEvent(event,True)
            values.append(bytes(c.GetTextureData(source,sub)))
        result["maps"]=values
        result["main_view_bounds"]=screen_bounds(c,steps[caster_event])
    return result

def decode(data,i,fmt):
    return struct.unpack_from(fmt,data,i*struct.calcsize(fmt))[0]

def compare(a,b):
    previous,current=a["maps"]
    count=covered=center=0
    groups = {name: [] for name in ("matched", "center_excluded", "radius3_excluded")}
    t=math.tan(math.radians(25))
    changed=sum(one>two for (one,),(two,) in zip(struct.iter_unpack("<H",previous),struct.iter_unpack("<H",current)))
    for y in range(20,340):
        for x in range(20,620):
            idx=640*y+x
            if decode(a["classes"],idx,"<H")!=1028 or decode(b["classes"],idx,"<H")!=1028:continue
            delta = b["expand"][4*idx] - a["expand"][4*idx]
            z=1+24999*decode(a["depth"],idx,"<f")
            if z>=reference["split_m"][0]: continue
            h=decode(b["depth"],2*y*1280+2*x,"<f")
            if h<=0 or abs(z-1/h)>=0.2:continue
            p=((2*(x+0.5)/640-1)*z*t*1280/720,(1-2*(y+0.5)/360)*z*t,-z,1)
            h=[sum(i*j for i,j in zip(p,row)) for row in rows]
            u,v,receiver=0.5+0.5*h[0]/h[3],0.5-0.5*h[1]/h[3],h[2]/h[3]
            if not 0<u<1 or not 0<v<1:continue
            ix,iy=int(720*u),int(720*v)
            def contribution(i,j):
                n=j*768+i
                before=1-decode(previous,n,"<H")/65535
                after=1-decode(current,n,"<H")/65535
                return before<=receiver+0.002<after
            hit_center = contribution(ix, iy)
            hit_radius = any(contribution(i,j) for i in range(max(0,ix-3),min(720,ix+4))
                             for j in range(max(0,iy-3),min(720,iy+4)))
            groups["matched"].append(delta)
            if not hit_center:
                groups["center_excluded"].append(delta)
            if not hit_radius:
                groups["radius3_excluded"].append(delta)
            if delta >= 192:
                count += 1
                center += hit_center
                covered += hit_radius
    stats = {name: {"pixels": len(values),
                    "mean_abs_error_codes": sum(map(abs, values)) / len(values),
                    "mean_host_minus_native_codes": sum(values) / len(values),
                    "host_brighter_by_at_least_192": sum(value >= 192 for value in values)}
             for name, values in groups.items()}
    return dict(caster_event=caster_event, main_view=a["main_view_bounds"], changed_texels=changed,dark_native_lit_host_severe_within_near_map=count,
                become_occluded_at_projected_center=center,become_occluded_within_3_texels=covered,
                error_by_receiver_mask=stats)

with (out/"shadow-caster-contribution.log").open("w",buffering=1) as log:
    sys.stdout=sys.stderr=log
    try:
        cases=[]
        for native,path in ((True,next(ref.glob("*frame12902.rdc"))),(False,out/"renderer-paired-12902-native-projection_capture.rdc")):
            cap=rd.OpenCaptureFile()
            c=None
            try:
                assert cap.OpenFile(str(path),"",None)==rd.ResultCode.Succeeded
                status,c=cap.OpenCapture(rd.ReplayOptions(),None)
                assert status==rd.ResultCode.Succeeded,status
                cases.append(read(c,native))
            finally:
                if c: c.Shutdown()
                cap.Shutdown()
        result=compare(*cases)
        print(result)
        (out/("shadow-caster-contribution-%d.json" % caster_event)).write_text(json.dumps(result,indent=2))
    except Exception:
        traceback.print_exc()
        sys.exit(1)
    sys.exit(0)
