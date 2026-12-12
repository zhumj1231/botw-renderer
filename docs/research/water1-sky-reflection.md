# Water 1 • separating sky radiance, reflection and bloom

Wii U JP v208 through Cemu/Vulkan, graphics packs disabled. Viewer Vulkan on RTX 4080.
Event IDs are local to each capture. Linear RGB below precedes display conversion.
The control is the SRT-enabled viewer at 636fad8. Use the same camera, cloud state,
phase and masks for A/B. These observations do not establish Switch behavior.

## Is the top strip sky?

9648 has a pitch of −27.359° with a 50° vertical FOV. Even the centre of
the top edge looks below horizontal. At (700,2) the original E3077 sky draw
has finite scene depth 0.999054 and black output there. E7427 water composition
has RGB (0.332,0.480,0.313). Viewer E8757 water depth 0.010185 beats opaque
0.009482 in reverse Z. Call rows 0–109 **upper scene**, not a pure sky ROI.
This one pixel cannot classify all the other pixels.

| Boundary at 9648 | Original | Viewer |
|---|---|---|
| HDR E8046 / E8786 | .34375 .48828 .31250 | .36182 .51465 .34009 |
| Bloom near sample (nearest texel) | .0542 .07812 .05176 | .00008 .00004 .00001 |
| Composite E8297 / E8998 | .32063 .46041 .26979 | .27515 .41284 .25537 |

The sign flips between HDR and composite. The nearest texel is a diagnostic,
not a reconstruction of the filtered value. The original binds a 320×180
bloom texture, the viewer 160×90. Match the mask before changing blur or tone.

## Test the sky independently

E212 RID 22208 RGBA16F 256² feeds E804 and E3077 with amplifier 1.
Compare rows [128,256) against the same rows of the viewer Look LUT
(atlas x=0, y=65, RID 1710). RGB MAE 0.000951, sum(abs(error))/sum(reference)
0.084%. This tests the above-horizon LUT, not cloud radiance or exposure.
Enabling BOTW_CUBE_SKY_AMPLIFIER worsened all three frames. Leave it off.

## Match dimensions and world axes

E7427 RID 22944 R11G11B10_FLOAT mip 0/3 versus E8757 RID 401 RGBA16F
mip 2/5. Face order in world space +X, −X, +Y, −Y, −Z, +Z.
Numbers are means over the upper half of each published face, not a single
reflected ray or solid-angle integrals.

| Size and face | Original RGB | Viewer RGB |
|---|---|---|
| 64 −X | .594 .685 .531 | .753 .819 .679 |
| 64 −Z | .720 .793 .609 | 1.047 1.052 .842 |
| 64 +Y | .343 .488 .443 | .313 .462 .443 |
| 8 +Y | .356 .460 .296 | .365 .480 .379 |
| 8 −X | .426 .495 .316 | .613 .658 .488 |
| 8 −Z | .439 .523 .329 | .619 .677 .505 |

Native raw RID 24290 at E814 gives R .613/.742 on −X/−Z, versus
.594/.720 published. E804/810/814 target slice 5. Faces 1 and 4 may be
inherited. Their capture time and the matching viewer raw values remain
unresolved. A single global gain cannot explain opposite signs across faces.
Next compare raw and published values along actual water reflection vectors,
separating sky-only directions from occluded terrain and clouds. If raw agrees,
check the filter and publication cadence before changing materials.

## Recover the missing state

The original mask draws E8793/8056/7882 (8699/9648/10525) share a shader.
The pairs (mask_weight.w, mask_param.z) are (−.952221,.368819),
(−3.082838,.170015), (−4.880839,.163750). Viewer 9648 gives
(−12.331190,.113344), with matching RGB weights and nearly equal clamp
267.976 vs 267.974. Ratios 0.25 and 1.5 suggest retained heavy rain.
See [TempMgr](wiiu-render-cpu.md) and [post FX](wiiu-postfx-materials.md).
A single capture does not give the last rain time or prove the unique weather.

The optional viewer flag `--bloom-history thunderrain` seeds the existing
Moisture state with authored factors and the full hold at scene start only
when current weather has no moisture entry. Current weather takes precedence.
This assumes the prior weather just ended. The timer advances with game time
and the existing chase resumes on expiry. No change to air moisture, sky,
cubemap or default execution. The later 10525 frame tests transfer.

## Replay the measurements

Use NumPy and tightly packed mip exports (six layers, no row padding).
From the repository root with h pointing at the private hdr directory in PowerShell:

```powershell
$h='../local-evidence/w14c-check/hdr'; python tools/research/compare_water_sky.py --lut "$h/nativeLUT.json.22208" "$h/viewerSky.json.look" --cube 64 "$h/nativeSky.json.22944.64" "$h/viewerTrace.json.401.64" --cube 8 "$h/nativeSky.json.22944.8" "$h/viewerTrace.json.401.8"
```

Use the Water 1 SRT camera recipe with `--cube-no-feedback`,
`--cube-terrain-analyzer-diffuse`, frozen time and the corresponding cloud state.

| Frame | Game time | Weather | Air moisture % | Water phase |
|---|---|---|---:|---:|
| 8699 | 16:00:00 | thunderrain | 31.6891 | .87425734 |
| 9648 | 16:32:01.546 | bluesky | 31.5205 | .1454001963 |
| 10525 | 17:01:15.077 | bluesky | 27.9205 | .39597168 |

## Results and decision

Environment RGB8 MAE = sum of absolute channel errors / (3 × valid pixels),
1280×720, HUD + ACTOR exclusions from score_fixed_baselines.py.
History was enabled on both dry frames only. The rain row is a repeat control.

| Frame | SRT baseline | Sky amplifier | History | Upper scene baseline → history |
|---|---:|---:|---:|---:|
| 8699 | 7.12632 | 8.37529 | 7.12636 | 5.22 → 5.22 |
| 9648 | 11.48622 | 15.21438 | 10.89928 | 14.97 → 9.06 |
| 10525 | 11.26386 | 16.47274 | 16.58520 | 11.98 → 15.20 |

At 9648 (700,2) original RGB8 [153,179,142], baseline [145,173,138],
history [158,185,147]. The brighter version overshoots. In the glint box
x=[900,1280), y=[260,360), R>200 counts are 13765 / 11999 / 15577.
At 10525 those counts are 17139 / 18130 / 30403. The full hold is a poor
model for the later frame. Keep the baseline and retain this negative control.
Next extract the 10525 viewer mask constants and compare normalized factors
before inferring hold expiry or chase state. Do not key runtime behavior by
frame ID. Recheck all six Phase 1 images before promoting any default change.
