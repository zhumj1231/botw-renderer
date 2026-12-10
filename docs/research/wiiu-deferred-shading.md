# Wii U: Delayed Material Lighting (`uking_sys_shading`)

Date: 2026-09-28 Subsystem: render, water. Related gap: RENDER-002 (archived reference). Context: [Water](wiiu-water-variants.md).

## Hateno terrain buffer diagnostic

Reference capture recorded with Wii U JPN v208, Cemu 1.26.2f, Vulkan,
zero graphic packs, frame 3830. The local capture and game data remain
outside source control.

| Stage | Reference event | Observed resources |
| --- | --- | --- |
| Opaque geometry | 1822 | RT0 RG8, RT1 sRGB RGBA8, RT3 RGBA8 and camera depth D32, 1280×720 |
| Coarse material classes | 5774 | D16 at 640×360, using mask 0x0e |
| Sun shadow raster | 6041, 6873, 8155 | Three 720×720 views into a D16 array |
| Pre-shading | 11011–11023 | Five outputs at 640×360, including two layers of a shared R11G11B10F texture and an R8 guide |
| Full material classes | 12831 | Separate D16 at 1280×720, using mask 0x0f |
| Material composition | 12855–12894 | Full-resolution Equal draws, HDR R11G11B10F, depth/normal-guided half-resolution reads |

The opt-in terrain geometry pass writes RT0/RT1/RT3 directly from the
visible terrain meshes, using the same material sampling code as forward
terrain. Both D16 class targets are generated independently, and the field
class (4) is drawn with a full-resolution Equal test. The mosaic shows
albedo, encoded normal, half-resolution class coverage, and full-resolution
Equal coverage in reading order.

Use the Hateno preset, the same baked assets, and a fixed time for comparison.
The first command captures the current forward lighting. The second captures
the G-buffer diagnostic.

    cargo render --assets assets-hateno --place hateno --time 10:00 --screenshot captures/terrain-forward.png
    cargo render --assets assets-hateno --place hateno --time 10:00 --terrain-gbuffer --screenshot captures/terrain-gbuffer.png

**SI-GBUF-02**. The diagnostic borrows Bevy's reverse-Z scene depth as a
read-only attachment after the depth prepass. The ordinary forward terrain
still draws in the experimental view, so a timing of this mode includes
both terrain draws. The diagnostic covers the field class. Other materials
and the capture cube keep their existing render paths. The new path
stops at classification coverage and does not composite lighting into HDR.

The previous diagnostic at `eea697d` used Bevy's packed
`RGBA32Uint` transport and a fullscreen unpack (SI-GBUF-01).
On Vulkan at 1600×900, comparing all 360,000 pixels in each Hateno mosaic
panel gave 100% overlap (IoU) for both thresholded coverage masks. The mean
absolute difference per displayed 8-bit color channel was 0.124 for albedo
and 0.011 for encoded normals. These measurements compare diagnostic PNGs.
The reference path for lighting is the same-view forward capture above.
The Wii U capture is the reference for pass order, formats, and lighting
behavior.

### Clear-day terrain Expand at EID 9949

Replay Wii U JP v208 frame 3830 with RenderDoc 1.38. At EID 9949,
the translated field fragment program reads the context from Vulkan
set 1 binding 7 (`uniformBlockPS1`) and the environment from binding
8 (`uniformBlockPS6`). Read the corresponding vectors at byte offset
`16 * index` from each bound descriptor's base.

| Draw-time field input | Value |
| --- | --- |
| `gsys_context[58].xyz` | (7.790757, 24.622145, 120) m |
| `gsys_environment[53].xy` | (1/720, 1/720), consistent with the three 720×720 cascade views |
| `gsys_environment[53].zw` | (100, 80) m, yielding an outer range of 120 m by both fade formulas |
| `gsys_environment[42].rgb` | (0, 0.26175392, 0.73824608), consistent with about 17:40 from the traced clock curve |

The second split matches `7.790757 + 0.15 * (120 - 7.790757)` within
float precision. The presented frame displays 17:40. The fragment
program binds the comparison
array at PS8 and baked shadow at PS15.

Read resource 12397 (RGBA8 UNORM) before and after the draw and resource
12332 (D16 class) after it. Count only the active 640×360 viewport.
The class-4 mask contains 201,187 cells. EID 9949 changes 196,975 of
these RGBA texels and zero texels outside the mask. After the draw,
66,006 class-4 cells have red below 255 and 5,241 have blue below 255.
This is a live clear-day reference for visibility and field SSAO.
It does not identify contact and silhouette samples for the final
ambient A/B, or establish a measured native hardware cost.

### Clear-day atmosphere in frame 3830

Replay Wii U JP v208 with Cemu 1.26.2f Vulkan and zero graphics packs.
EID 205 reads the 256×32 RGBA16F input in PS0 and writes the 256×256
sky LUT (resource 11528). Sky draw EID 5760 samples that LUT in PS0.
At full-resolution background pixel (640, 45), Pixel History records
the draw writing linear HDR RGB `(0.46875, 0.6171875, 0.4296875)`.
The classification at this pixel is 0, and full-resolution material
composition leaves the sky value intact through EID 12894.

The terrain pre-shading draw EID 11011 reads the same LUT in PS11.
Its RT0 resource 12784 is RGBA8 UNORM and stores transmission in blue.
RT1 resource 12787 is R11G11B10F and stores additive fog. Read the
following class-4 cells inside the 640×360 active viewport. The
reported view depth is `1 + 24999 * NLD` from resource 12401.
All four full-resolution neighbors have material class 4 at the
sampling points. The corresponding full-resolution HDR sample is
taken at `(2*x+1, 2*y+1)` immediately after EID 12855.

| Half pixel | View depth (m) | Transmission (UNORM8 byte) | Fog (linear RGB) | Field HDR (linear RGB) |
| --- | ---: | ---: | --- | --- |
| (98, 199) | 15.00 | 206 | (0.05615, 0.07422, 0.04785) | (0.15625, 0.12891, 0.07031) |
| (347, 142) | 62.83 | 163 | (0.15625, 0.19922, 0.10938) | (0.77344, 0.49219, 0.25000) |
| (436, 37) | 297.52 | 105 | (0.24219, 0.30859, 0.16797) | (0.26563, 0.32031, 0.17188) |

For the same view, the EID 9949 bound environment block contains
`env[4].xyz = (-0.445339, -0.397881, -0.802099)` for the main light
travel direction and `env[5].rgb = (7.0, 4.55686, 3.15)`. The fog
parameters at `env[26]`, `env[27]`, `env[28]` and `env[30]` include
scatter near/far of about -100 and 30,000 m, scatter density 0.85,
ad hoc inverse range 1/300 and ad hoc color `(0.655, 0.801, 0.357)`
with density 0.351178. The scatter near/far values are recovered
from the two raw affine depth coefficients.

Display mapping EID 14248 reads the 1280×720 main HDR image and
a 320×180 HDR input, and writes R10G10B10A2. Its translated fragment
program adds the inputs, uses an exponential display curve and a
color adjustment with constants 0.9900 and 0.1800. The sampled sky
pixel's raw main-HDR RGB before the pass is `(0.515625, 0.6640625, 0.4375)`
and the resulting 10-bit codes are `(390, 511, 315)`. This pass has
no binding to the LightAnalyzer 2×2 exposure texture or the 12×1
analyzer table. The [same-input comparison](wiiu-paired-tarrey-3830.md#same-input-display-curve-verification)
verifies the Bloom mip and the output codes for sampled pixels.
Subsequent display passes remain to be matched. This baseline is suitable for
comparing the atmospheric and display checkpoints to the same view
in clear night and rain.

### Fixed-camera clear day and night in Tarrey Town

Both captures are Wii U JP v208 in Cemu 1.26.2f Vulkan with zero
graphics packs. The two frames were taken in one session while the
character stood still. Frame 4188 is about 17:30 and frame 12902 is
about 22:20, as read on the game HUD. The saved location is Tarrey
Town. Frame 3830 is a separate Tarrey Town capture at a different
camera position. See the [camera and comparison setup](wiiu-paired-tarrey-3830.md).

Match the translated field Expand fragment program by byte digest
across frame 4188 EID 10327 and frame 12902 EID 8677. Context vectors
11–13 and environment vectors 43–45 encode the camera-to-world
rows. The largest absolute difference in the 3×3 basis is
`9.60e-6`, and the Euclidean distance between the two positions is
about `0.000245 m`. The near/far depths and field of view match.
The raw transforms are nearly equal, with a small difference even
though no movement or look input was sent between the captures.

The field pre-shading fragment program also matches by byte digest,
at EID 11389 in the day frame and EID 9763 in the night frame.
Both use a 640×360 active viewport. The same three pixels remain
class 4 at both times, with a depth change below 0.003 m. All RGB
values below are linear fog from RT1. Transmission is RT0.B as an
8-bit code value.

| Half pixel | Approximate view depth (m) | Transmission day → night | Fog RGB day | Fog RGB night |
| --- | ---: | ---: | --- | --- |
| (272, 237) | 14 | 215 → 237 | (0.03174, 0.04395, 0.03418) | (0.00388, 0.00989, 0.00879) |
| (236, 188) | 66 | 186 → 188 | (0.08887, 0.11816, 0.07813) | (0.01404, 0.03613, 0.03223) |
| (493, 154) | 210 | 149 → 131 | (0.12500, 0.16602, 0.11133) | (0.02197, 0.05713, 0.05176) |

The Expand environment block's main-light RGB changes from
`(7.0, 4.55686, 3.15)` to `(0.765, 1.44, 1.8)`. The night
fog is dimmer at all three points while transmission changes in
both directions depending on depth. The files, replay images,
camera constants and raw sample records remain local.

The same analyzer and display fragment programs match by byte digest
as well. The analyzer is EID 11296 by day and EID 9670 at night. Both
bind main-light alpha 1. The average of the four R16F exposure samples
changes from 0.936401 to 0.739746. The observed first R11G11B10F
analyzer texel changes from `(0.929688, 1, 1)` to
`(0.734375, 0.882813, 1)`. These are the measured outputs. The
10-bit display draws (EID 13867 and EID 12258) have identical shader
bytes and bound display constants. At the background screen pixel
(640, 45), the main HDR RGB moves from `(0.378906, 0.488281, 0.351563)`
to `(0.024414, 0.116211, 0.111328)`. Display RGB codes move from
`(304, 403, 276)` to `(20, 114, 109)`. For these two views the
input signal changes with time of day while the tested display
draw's curve and controls match.

### Independent renderer comparison of the fixed-camera pair

The native inverse-view rows give the following renderer settings.
Both runs use `--projection 50,1,25000 --weather bluesky --resolution
1280x720 --terrain-deferred`, the baked Tarrey Town story flag fixture,
and `BOTW_HAZE_LIVE=0.7` without capture replay inputs. The HUD time
gives the comparison time, while the renderer's particles and clouds
advance normally until the screenshot.

| Native frame | `--time` | Renderer `--camera x,y,z,yaw,pitch` |
| --- | --- | --- |
| 4188 | 17:30 | `3945.142578125,235.181243896484,-1615.53063964844,-146.162916495,1.044071619` |
| 12902 | 22:20 | `3945.14282226562,235.181228637695,-1615.53063964844,-146.162256208,1.044089445` |

In [the comparison script](../../tools/research/validate_day_night_stages.py),
set `BOTW_DAY_NIGHT_DIR` to the native capture directory and
`BOTW_FOG_OUT` to the directory containing
`renderer-paired-4188_capture.rdc` and
`renderer-paired-12902_capture.rdc`. The script checks the native
and renderer class-4 intersection. It accepts a sample when its
camera depths differ by at most the larger of 0.5 m or 2% of the
native depth. Many native class-4 samples have a different renderer
classification, so these statistics apply to the matched subset.

| Mean absolute error | 17:30 | 22:20 |
| --- | ---: | ---: |
| Matched half-resolution samples (count) | 56,463 | 56,844 |
| Expand shadow (8-bit codes) | 5.09 | 20.18 |
| Expand AO (8-bit codes, all matched pixels) | 3.58 | 2.95 |
| Expand AO on the union of pixels where either capture is below neutral 255 (8-bit codes) | 124.03 | 115.91 |
| Pre-shading fog (linear RGB per channel) | 0.02411 | 0.00223 |
| Pre-shading diffuse (linear RGB per channel) | 0.03364 | 0.02125 |
| Display-stage input HDR (linear RGB per channel) | 0.05630 | 0.03043 |

At night, the below-20 m Expand samples have mean absolute error
20.52 codes and the renderer is 17.23 codes brighter on average.
The over-120 m subset is only 166 samples and its mean bias is
0.50 codes. This points the next check toward the near nighttime
shadow inputs. In both frames fewer renderer pixels have active AO
(day 299 vs 1,509 native, night 300 vs 1,325 native). The open
ground hides this difference in the all-pixel AO average.

At the sky checkpoint (640, 45) the display-input HDR is
`(0.379, 0.488, 0.352)` native vs `(0.737, 0.839, 0.413)`
renderer at 17:30, and `(0.024, 0.116, 0.111)` native vs
`(0.015, 0.141, 0.136)` renderer at 22:20. This sample is
outside the depth-matched terrain statistics. At 17:30, the
pre-overlay sky is `(0.332, 0.465, 0.383)` native at E13389 and
`(0.331, 0.419, 0.266)` in the renderer at E24350. The native
overlay adds 0.047 red and 0.023 green at this pixel, while the
renderer overlay adds 0.406 red and 0.420 green. The daytime red
and green discrepancy here starts at the overlay. Compare the
live VFog intensity and effect target inputs before tuning sky
scattering or exposure.

#### Live haze intensity and mask after the day/night comparison

E13377 (4188) and E11744 (12902) both export uniform
`Sem4.x = 0.125` across the 102 vertices of the native projected
haze mesh. The daytime and nighttime shader palettes match the
renderer constants in each pair. ELink's Fog01 alpha curve has
knots (0.378, 0.125), (0.8, 0.341), (1, 0.35). The diagnostic input
`VFog=0.7` maps to approximately 0.289815 on that curve. The native
alpha falls on the first plateau, so it only bounds VFog at or
below 0.378. The automatic writer is still open.

The mask sampled around full pixel (640, 45) has a daytime
four-tap mean of 0.67346 native vs 1.57178 in the renderer with
the 0.7 override. Before particle mask writes, the four taps
are approximately 2.018 native and 1.999 renderer. At the
corresponding half pixel (320, 22), Pixel History sees one
passing fragment from each haze draw, with the same primitive
number 31. Source alpha is 0.03056 native and 0.16461 renderer.
This identifies particle mask attenuation and emitter alpha as
separate errors at that location.

The [input A/B script](../../tools/research/validate_day_night_haze_ab.py)
uses the two renderer captures in `BOTW_FOG_OUT` and requires
`spirv-cross` on PATH. It replaces the fragment's fade factor
with 0.125 and the mask sample with the native four-tap mean,
separately and together. The fixed mask is a local diagnostic.
Its result is meaningful at the measured sky point.

| Daytime sky HDR at (640, 45) | R | G | B |
| --- | ---: | ---: | ---: |
| Native after overlay | 0.379 | 0.488 | 0.352 |
| Renderer with VFog 0.7 | 0.737 | 0.839 | 0.413 |
| Replay with native fade only | 0.506 | 0.600 | 0.329 |
| Replay with native mask only | 0.505 | 0.599 | 0.329 |
| Replay with both | 0.406 | 0.496 | 0.293 |
| Live renderer with 0.378 and corrected vertex fade | 0.489 | 0.580 | 0.322 |

The native Fog01 vertex shader copies emitter alpha directly.
The live program now omits the generic particle distance and
area fade for its shader family. The 0.378 run confirms
exactly 0.125 for every valid live vertex. Its post-particle mask
still averages 1.36133 at the sky footprint.

#### Shared reduced cloud and haze target

Pixel History at native half pixel (320, 22) identifies E13045 as
the clear to (0, 0, 0, 1). E13054 is a 1,656-index cloud draw
with four BC4 512x512 bindings. It leaves RGBA (0.04800, 0.05432,
0.03323, 0.77197). E13377 writes the projected haze into the same
RGBA16F allocation (640x368, active 640x360). E13381 copies it for
full-resolution E13390, which blends src + dst * src.a. The mask
uses a separate 160x90 active viewport. Each tap around the sky
checkpoint has six passing native mask fragments (E11123, E11125,
E11135, E11171, E11181, E11183). The earlier live comparison has
three passing fragments per tap. Both the fragment count and
attenuation differ locally.

The independent renderer now accumulates live projected haze into
the reduced cloud target and reuses the depth-guided cloud composite.
It retains a private copy of the near mask because the earlier field
fog path consumes the unmodified mask. The existing fixture replay
entry still composites recorded inputs through its own pass.
[validate_shared_reduced_buffer.py](../../tools/research/validate_shared_reduced_buffer.py)
verifies the shared attachment, single full-resolution consumer and
blend state on a local capture named
`renderer-paired-4188-shared-reduced_capture.rdc` in `BOTW_FOG_OUT`.
The capture contains no replay geometry. E26256 writes red 0.1931 to
half pixel (320, 22). The indexed haze E26289 takes it to 0.3113.
E26673 composites sky at (640, 45) to linear RGB (0.44287, 0.53369,
0.30566), with mean absolute error 0.05073 per channel at this point.
The previous separate-pass 0.378 run had 0.077 at that point.
Live cloud positions and particle state vary with runtime, so this
check covers the pass structure and a representative image sample.

The original mask batch capacity also includes expired slots. In
frame 4188, 37 draws from E11123 through E11195 have the same shader
and mask texture. Attribute Sem6.w is 200 frames. Only 19 of those
draws have emitter frame minus Sem7.w at most 200. The observed birth
spacing while active is usually 9, 11 or 12 frames. A host renderer
frame can advance the simulation by more than one game frame, yet
the underlying fractional-rate emitter attempts emission once per
Calc. The live test mask uses a 30 Hz fixed step to preserve that
cadence. The local shared-buffer regression increases active mask
particles from 9 to 20 for this setup; 19 of 37 checked original
draws are within their lifetime. Four sky taps now average 0.79773
after blending, compared with 1.36133 in the earlier separate-pass
live run and 0.67346 native. The recorded displayed HDR at the day
checkpoint is (0.42383, 0.51318, 0.29907), with mean absolute RGB
error 0.04077. At night the same point is (0.00915, 0.08087, 0.08655),
with mean absolute error 0.02513. These points come from independent
live sequences; the exact native random state and VFog remain open.

Reusing the buffers removes one 640x360 and one 1280x720 RGBA16F
allocation from the live route (8.79 MiB of logical image storage)
and one full-resolution pass at 1280x720. This is a resource and
pass count, with no hardware bandwidth or timing measurement.

#### SSAO depth-source isolation

Set `BOTW_COMPARE_EXPAND_INPUTS=1` when running the comparison script
to recompute both AO outputs from the textures each draw actually
reads. The two 4x4 R8G8 rotation inputs match byte for byte. On the
56,463 matched day pixels and 56,844 matched night pixels, both GPU
outputs independently agree with the same four-tap formula to within
one 8-bit code at every pixel (native mean error below 0.001 codes).
Using the renderer depth with the same formula instead produces the
originally observed AO loss. Changing the sample corner alone improves
the mean slightly and still leaves most contact AO missing.

Native E6049 reads 1280x720 D32 and writes the half normalized linear
depth exported to the Expand input at E10303. Comparing each available
full-resolution child against the reduced depth finds that the upper-left
child matches every one of 185,304 non-far pixels within 1 mm; 97,869
pixels match only that child. The live path now takes this same explicit
tap for AO, cloud occupancy and the reduced composition guide. In the
old capture a substantial fraction of the native-only occluder taps
are class 4 in both images (1,203 day and 952 night), which includes
opaque field meshes and some vegetation. For example, at day receiver
(239, 222), the native neighbor at (246, 221) is 19.443 m and the prior
renderer sampled 20.729 m. Native and renderer center depths differ by
only 0.084 m, so center matching alone does not control the AO input.
The corrected live capture yields 333 and 334 active pixels, up
from 299 and 300. Capture setup is `BOTW_RENDERER_CAPTURE_PATTERN=
renderer-paired-%d-shared-fixed_capture.rdc` (one environment value)
and `BOTW_RENDERER_AO_CORNER=0,0`. The two recomputed live AO fields
again agree to within one code.

Frame 4188's blocker at full pixel (492, 442), half pixel (246, 221),
is a reproducible upstream mismatch. Native writer E4621 is a
384-index draw with primitive 10 at this pixel. It leaves 19.44340 m
in the D32 scene attachment sampled by E6049. The renderer's final
writer is E18239 (a 6,912-index indirect sub-command), leaving
20.92755 m in the attachment copied at E20429 for Expand E20964.
RenderDoc's Pixel History lists an earlier renderer fragment at
30.012 m and misses the later indirect sub-command. A binary search
over individual D32 attachment events and a direct read on either
side verify the latter write.

In the 13x13 full-resolution patch centered on that tap, 86 native
pixels and 55 renderer pixels are closer than 20 m. Of these, 32
are below 20 m only in the native frame. This identifies a region
of different depth coverage and the winning draws. A fresh pipeline
replay of native E4621 shows one packed R8G8B8A8 vertex stream. The
shader computes X/Z placements and samples three terrain textures,
including two height samples. Its 256 vertices form 64 four-vertex
quads. The first quad uses U bytes 51 and 140 and V bytes 0 and 255.
The tile scale and origin are (10, 10) m and (3950, -1610) m.
[validate_native_ao_grass.py](../../tools/research/validate_native_ao_grass.py)
matches all 32,768 top-mip alpha texels of the source BC3 texture to the
baked `GrassCrossAlb`. The fragment shader uses
`min(1000*n.y - 600, 1) * (sampleAlpha + 0.2) >= 0.5`
and a gloss code of `floor(19.125 * saturate(1 - 2*v))`.
The texture and gloss tie this to the tuft family. This draw's four
vertices and alpha bias differ from the two tuft shapes in the
[previous Wii U trace](wiiu-field-shading.md#beam-0x03709774-buffer-and-0x03705700-drawing-density-and-shape).
The 64 cards are one draw, within 11 draws that share this pipeline
and the tile origin (3950, -1610). E4588 submits 576 quads in one
draw on the adjacent tile at (3940, -1610), using the same shader
and packed layout.
The specific program and runtime branch that selects this variant
remain open.
Run [validate_ao_blocker_depth.py](../../tools/research/validate_ao_blocker_depth.py)
with the two existing capture directory variables and
`BOTW_HOST_EXPAND_EVENT=20964`.

#### Deformed blade and tuft depth A/B

`BOTW_GRASS_PREPASS=blades` puts the same deformed blade vertices into
the camera prepass. The prepass reads the lean and tangent inputs
even on the forward camera's depth-only path. The renderer's default
leaves the experimental path off. The fixed comparison uses frame
4188's camera, `--terrain-deferred --freeze-animation`, 1280x720 and
no live haze override, with the switch off/on for the two captures
`renderer-paired-4188-grass-depth-control_capture.rdc` and
`renderer-paired-4188-grass-depth-experiment_capture.rdc`.

[validate_grass_prepass.py](../../tools/research/validate_grass_prepass.py)
finds Expand E21922/E21951. The experiment writes nearer geometry at
489 full-resolution scene-depth pixels. Of 78,057 half pixels that
remain field class in both renders, 12 change their AO values
(11 darker, one lighter). The original blocker checkpoint at
(492, 442) stays at 20.92755 m in both runs and both retain 55
sub-20 m pixels in its 13x13 patch. The closest newly shortened
depth is at (542, 487), well outside that patch. Forward mode
with the opt-in depth-only variant also renders successfully.

#### Native tuft alpha-bias A/B

[validate_ao_grass_alpha.py](../../tools/research/validate_ao_grass_alpha.py)
replays frame 4188 with the original shader, an unchanged GLSL round
trip, the alpha bias set to zero, and the cut-out bypassed. Replacement
affects all draws sharing the pixel shader. Check the D32 value
immediately before and after E4621 to isolate its effect at the
blocker. The unchanged round trip matches the stock sampled buffers.

| Mode | Full blocker before E4621 (m) | After E4621 (m) | At half-depth input E6049 (m) | AO blue at half pixel (239, 222) |
| --- | ---: | ---: | ---: | ---: |
| Stock or GLSL round trip | 21.972 | 19.443 | 19.443 | 0 |
| Bias zero | 21.972 | 21.972 | 20.893 | 255 |
| Cut-out bypassed | 21.972 | 19.018 | 19.018 | 255 |

The original draw needs the bias to write this blocker. Turning off
the cut-out also changes which surfaces are sampled elsewhere, so
extra near coverage need not make the selected receiver darker.
This experiment changes the native shader and preserves its vertex
stream. In the viewer's opt-in tuft capture, the same validator
replaces the E18836 prepass pixel shader and reads the depth input
of Expand E19657. Adding the bias changes 1,789 full-resolution
depth pixels and bypassing the cut-out changes 30,053. All modes
retain 20.928 m at the target, 55 sub-20 m samples in its 13x13
patch, and AO blue 255 at the receiver. The viewer's current
cards have no nearer depth contribution at this pixel even with
the pixel cut-out disabled. The next variable is the four-vertex
geometry, including placement, deformation and coverage.

#### Projected card coverage at the AO blocker

[validate_ao_grass_geometry.py](../../tools/research/validate_ao_grass_geometry.py)
projects the indexed post-VS data of native E4621 and the 12 viewer
tuft prepass draws that use the captured texture and shader.
At the center of pixel (492, 442), six native triangles cover the
sample before alpha testing. Primitive 10 interpolates 19.443419 m,
within 0.02 mm of the native D32 measurement. Primitive 68
interpolates 19.017611 m and matches the cut-out-bypass depth.
No viewer triangle in the inspected set covers the center. This
agrees with the GPU cut-out bypass and localizes the remaining
viewer discrepancy to its terrain-aligned card geometry.

The packed input audit identifies the same four UVs across all
576 cards submitted at E4588 and all 64 at E4621. In the decoded
pre-deformation XZ coordinates the median card width is about
0.845 m. Binning the 576 centers into a 24×24 grid relative to the
draw's tile origin gives only 238 occupied cells, including cells
beyond the nominal tile. The measured layout therefore rules out
one card per regular 24×24 cell in this coordinate frame. Preserve
the distinction between the draw's origin and the card generator's
placement rules.

#### JP v208 CPU cross-card templates

[verify_grass_scatter_rpx.py](../../tools/research/verify_grass_scatter_rpx.py)
checks the local Wii U JP v208 `U-King.rpx`. The constructor binds
the CPU vertex writer at `0x0390b8f8` and the index writer at
`0x0390be94` through a relocated virtual table. The vertex writer
loads the four UVs observed in the capture. The scatter routine
uses paired-single operations for packing the XZ center. See the
[PowerPC instruction table](https://github.com/dolphin-emu/dolphin/blob/master/Source/Core/Core/PowerPC/PPCTables.cpp)
for the paired-single opcodes.

The generator fills two 576-card templates over a 10 m tile.
One scatters around a single center with sigma 1. The other
chooses between eight seeded centers with sigma 0.2. Each axis
uses a Box–Muller sample `sqrt(-2 ln U) sin(2 pi V)`. The
generator resamples occupied footprints, clamps each scatter
coordinate to [-2, 2], and packs the center as
`0.5 + 0.1875 * coordinate`. It rotates the card using the next
random value, adds the corners at the 0.06 packing scale, and
truncates the result to bytes. The four packed UVs are (51, 0),
(140, 0), (51, 255), and (140, 255).

[validate_native_ao_grass.py](../../tools/research/validate_native_ao_grass.py)
rebuilds both templates and compares them with the shared vertex
buffer at E4588. All 1,152 cards match in order, across 18,432
bytes. Stable sorting by the 4×4 Morton bin of the first packed
vertex also exactly reproduces both reordered copies. Each axis
uses `clamp((byte - 64) >> 5, 0, 3)`; the bits interleave X then Z.
The index writer emits (0, 1, 2, 1, 2, 3) per card.

In the inspected main-field pass, 22 tile transforms share this
pipeline. E4588 draws one whole clustered template. All 188
other draws submit contiguous prefixes of nonempty bins, with
`floor(bin_count * VS[7].z)` cards. The JP RPX multiplies the
bin size by the draw ratio and truncates at `0x03909668..6c`.
E4621 submits bin 15 of the clustered template at (3950, −1610).
It uses the first 64 of 72 cards at a ratio of 0.89488262 and
addresses shared vertex-buffer entries 8928–9183.

The 10 m density path at `0x039232e0` reads a distance
halfword at tile record offset `+0x10`. With halfword `q`,
`d = 1000q/65535` metres and `s = 0.46631 * abs(projection[1][1])`,
the draw ratio is `clamp((46 - d/s)/35, 0, 1)`.
The 19 partially drawn tiles in frame 4188 reconstruct integer
distance codes to within 0.0002 code. E4621 reconstructs 962.
The same branch reads a selector byte at `+0x15` from the record
address held at tile `+0x08`, then compares the normalized
byte to 0.5. The exact world-space origin used for distance
relative to the baked terrain bounds remains open.

The Wii U v208 caller at `0x03907970–0x039079d8` indexes
the array from owner `+0xc04` using a 59×59 grid and
0x14-byte records. It enters DrawCross only when the byte
at tile `+0x0f` is at least 8. The initialization at
`0x03924ef0` clears the distance and the nested selector.
The JP v208 writer initializes a scratch flag byte to `0x18`
at `0x0391dc2c–0x0391dc38`. In the audited four-corner branch,
`0x0391deb8–0x0391def0` calls the case with argument 2 only when
the `0x02` bit of the first halfword is set at all four corners.
Each `rlwinm.` rotates the bit to the least significant position
and masks out the others. The corner addresses index a 4-byte
grid relative to owner `+0x49098`; the first load is `lhz`.
The earlier interpretation treated the full halfword as the
predicate. At `0x0391e0e8`, `0x12`
is a mask on that scratch byte. `0x03923880` requires every
bit in the mask, using AND, XOR and count-leading-zero. The
previous check excludes the `0x20` bit. If both pass,
`0x0391e0f8–0x0391e100` increments the tile's eligibility byte.
The complete corner-data producer, alternate branches and
the counter's lifetime remain open.

The grid is explicitly passed to the tile reset routine at
`0x0391cb34–0x0391cb6c`. At `0x0392502c–0x03925044` that
routine zeroes each record's halfword and third byte, with a
0xec-byte row step (59 records of four bytes). Two later
writes clear bit `0x02` with AND `0xfffd`, at
`0x0391d894–0x0391d8ac` and `0x0391dbac–0x0391dbb4`.
These are reset and invalidation paths. The setter of bit
`0x02` and the source data are still being traced.

Testing raw baked terrain words as a standalone replacement gate
selects only 1–3 of 22 drawn Tarrey tile origins. The test uses the
four 10 m tile corners, nearest baked samples with LOD caps 6–8
and three lattice phases, plus a rounded bilinear height candidate.
Non-submitted neighbors also frequently pass the same four-bit test.
This rules out the attempted standalone height-code predicate.
The native caller has additional paths, and the test does not
identify the grid's original writer. Local distributions and
per-origin values are in `drawcross-audit/raw-eligibility-4188.json`.

The distance helper `0x03923868` branches to `0x03c6fd44`.
Paired-single loads and subtraction produce the XYZ deltas.
The sum-of-squares sequence at `0x03c6fd78–0x03c6fd80`
includes all three components. The caller writes distance
as a u16 code with a 1,000 m scale at `0x0391e1bc`.
It forms the candidate height from the minimum and maximum
of four masked corner values. The selector writer at
`0x03920348` remains separate and takes nested-record byte
`+0x3d` as an input. Run `verify_grass_scatter_rpx.py`
against the local JP v208 update RPX to check these signatures.

For the 19 partially drawn 10 m tiles in 4188, use the XZ
cell center and the midpoint of sampled corner height extrema
from the viewer's own baked terrain. Its distance code equals
the recovered native code in 17 cases and is one code low in
the other two. Sampling the height at the XZ center instead
matches only 13 cases, with errors from -9 to +10 codes.
The same four-corner min/max comparison with a texel-center
height phase also matches 17/19. This validates a useful
independent distance input while the specific height producer
and eligibility remain unverified.

Snow-day frame 142924 provides a separate distance holdout. Use
`index_prefixes.partial_density_distance_codes` from the native
DrawCross report and the registered 142924 camera from
`render_fixed_baselines.ps1`. Sample the baked terrain in the
four corners of each recorded 10 m origin. Average the minimum
and maximum elevations, then truncate
`length(vec3(tile_x + 5, elevation, tile_z + 5) - eye) * 65535 / 1000`.

| 142924 height input | Exact codes / 18 | Within one code | MAE (codes) |
| --- | ---: | ---: | ---: |
| Bilinear height at the centre, texel-centre sampling | 1 | 5 | 12.89 |
| Corner extrema midpoint, endpoint sampling | 10 | 17 | 0.50 |
| Corner extrema midpoint, texel-centre sampling | 11 | 18 | 0.39 |
| Corner extrema midpoint, texel-centre sampling, raw u16 samples masked with 0xFFFC | 13 | 18 | 0.28 |

The final setting has five errors of -1 code. The same results
are obtained with a maximum bake LOD of 7 or 8 for this cohort.
The observed origins still come from the capture. Independent
selection of the eligible tiles remains the next verification.

Set `"density_from_terrain": true` in a copy of a DrawCross
fixture to replace each binned tile's recorded density. The renderer
uses the viewport's vertical FOV and samples the four baked elevations
with the texel-centre phase. This control uses the regular height
sampler and leaves the raw height-code mask to the separate CPU audit.
It keeps the supplied origins, templates, bin masks and wind inputs.

The Vulkan A/B used baked geometry and the registered cameras in both
runs. With identical fixture inputs except for density, the 4188 draw
moves from 4,768 to 4,769 cards and changes 32 of 921,600 final pixels.
The 142924 draw moves from 4,446 to 4,448 cards and changes 216 pixels.
The full-frame MAE between the two viewer configurations is 0.00016
and 0.00342 RGB codes respectively. This isolates the distance and
density step for both scenes. Automatic tile eligibility and bin
selection remain separate inputs to verify.

#### DrawCross bin visibility controls

Use the 4188 and 142924 fixture tile origins and the registered
camera. Decode each bin into 2.5 m XZ bounds from its four-bit Morton
index. Skip bins whose verified prefix count is zero at the recorded
density. For the 3D control, use the min/max of the four baked corner
heights with 0.25 m vertical padding and test the resulting AABB against
the registered 50-degree vertical-FOV frustum and 1 m near plane.
For the horizontal control, use the same 2.5 m rectangle, camera yaw,
1 m near plane and 79.32-degree horizontal FOV (16:9).

| Mask reconstruction | 4188 exact / 21 | 4188 differing bits | 142924 exact / 19 | 142924 differing bits |
| --- | ---: | ---: | ---: | ---: |
| Horizontal AABB | 14 | 20 | 12 | 29 |
| 3D AABB | 14 | 21 | 14 | 16 |

With the 3D test, 4188 has 20 missing and one extra bin, and
142924 has 16 missing and zero extra bins. Several groups get
rejected in full. For example, the snow tile (-3680, -2820)
submits mask `0x0b00` while the simple 3D test gives zero.
Wider FOV and vertical padding reduce some errors but still
leave both captures unmatched. This rules out the tested camera
frustum as a direct replacement. Verify the CPU visibility inputs and
whether the native bounds cover full card extents before substituting
a runtime mask.

A Vulkan A/B substitutes the 3D AABB masks while keeping the recorded
density, full-template draws and baked vertex inputs fixed. In 4188,
the submission drops from 4,768 to 4,217 cards, but only 29 of
921,600 presented pixels change. The RGB MAE between viewer variants
is 0.00035 codes. In 142924, the submission drops from 4,446 to
3,997 cards and the two presented images are pixel-identical.
These cases distinguish submitted geometry from visible coverage.
Exact bin selection is still relevant to draw parity and workload.
Prioritize shared terrain shading and tile eligibility for the
current visual acceptance.

#### Ground-cover material and replay inputs

The JP v208 terrain BFRES maps `TeraFlower/DrawCross__Cross`
to its `Cross` material in `uking_flower_cross`. This is a
separate layer from `TeraGrass/Cross1` and `Cross2`. The
material declares `FlowerCrossAlb`; its entire 256×128 BC3
base level matches the captured E4621 binding and both
`GrassCrossAlb` base-level layers (32,768 bytes each). Baking
`grass/cross-card.ktx2` copies all nine authored BC3 mips from
`FlowerCrossAlb`, each matching the E4621 capture byte for byte.
The older `grass/tuft.ktx2` uses the same base level with rebuilt
lower mips. The ordinary terrain grass-amount channel and the baked grass
sample both read zero at the ground under the blocker.

The draw samples three vertex textures at LOD 0. The 160×160
RGBA16 UNORM terrain summary provides the two horizontal
normal components and height divided by 800 m. Comparing a
46×46 area with the baked terrain puts the summary's texel
centers at half-metre offsets on a 1 m lattice. This gives
7.36 mm mean absolute height difference over the sampled
area. A 512×512 RGBA8 UNORM map affects color, and a 320×64
R16_FLOAT swell map bends the normal direction. The first
two samplers use linear repeat, and the swell uses linear
mirrored repeat. The fragment atlas uses linear repeat and
point mip selection.

In the translated vertex program, the card root samples
terrain height at its own XZ. The height factor takes the
minimum of two terms. One interpolates tile-center and
bilinear corner strengths with the Chebyshev distance from
the normalized tile center, then clamps to [0, 1]. The other
multiplies the uniform tile draw ratio by a near-distance
fade. The vertex extends along the normalized terrain
normal plus two wind swells. The ground sink is
`1 - sat(10 * normal.y - 7)` metres. The UV height uses the
same factor, with an additional density and view-angle term.
The fragment keeps `(atlas_alpha + 0.2) * slope >= 0.5`,
where `slope = min(1000 * normal.y - 600, 1)`.

#### Independent DrawCross camera-depth A/B

Use `cargo bake --game <local-game-root> --out <assets> --only grass` to
populate the authored-mip texture. Run
[validate_native_ao_grass.py](../../tools/research/validate_native_ao_grass.py)
with the same local capture and baked assets. Set
`BOTW_CROSS_CARD_FIXTURE` to an output JSON path. This exports
only the measured tile draw parameters and wind constants.
Pass that file to the viewer as `--cross-card-fixture <json>`
alongside the 4188 pose, `--terrain-deferred`, `--freeze-animation`
and `BOTW_RENDERER_AO_CORNER=0,0`. The viewer builds positions
and indices from the seeds and samples its baked terrain.
One Vulkan geometry draw submits the 4,768 generated cards
and writes depth and RT0/1/3 together. The pass then updates
the sampled depth texture that feeds Expand.

Replay the control and experiment with
[validate_cross_card_ao.py](../../tools/research/validate_cross_card_ao.py).

| Readback | Original 4188 | Viewer control | Depth only, rebuilt mips | Depth only, authored mips | Combined depth and MRT, authored mips |
| --- | ---: | ---: | ---: | ---: | ---: |
| Full depth at (492, 442), m | 19.443400 | 20.927554 | 19.442284 | 20.927554 | 20.927554 |
| Expand class at receiver (239, 222) | 4 | 4 | — | 0 | 4 |
| Expand B at receiver (239, 222), 8-bit code | 0 | 255 | 0 | 0 | 255 |
| Expand B at (246, 221), 8-bit code | 255 | 255 | 0 | 0 | 255 |
| Pixels nearer than 20 m in the 13×13 full-depth patch | 86 | 55 | 101 | 89 | 89 |
| Full-depth patch MAE, m | 0 | 0.7174 | 0.2790 | 0.1515 | 0.1515 |
| Half-resolution receiver patch class-zero samples | 0 | 0 | — | 112 | 0 |
| Half-resolution receiver patch Expand B MAE, 8-bit codes | 0 | 3.178 | — | — | 2.071 |

The rebuilt-mip experiment hits the central blocker within 1.12 mm.
Using the authored mip chain improves the depth patch but misses
that exact pixel. In the authored-mip depth-only run, the priority
change invalidates the terrain material at 112 of 169 half-resolution
pixels around the receiver. Expand emits blue zero for these
class-zero pixels. An AO comparison has to verify classification
alongside the packed AO channel.

The intermediate two-draw implementation submitted MRTs against
read-only prepass depth. It left 70 class-zero samples despite
bit-identical post-VS clip positions for all 28,608 indexed vertices.
In inspected holes, the fragment depth reconstructed during the
material pass was slightly farther than the stored D32 value.
Writing depth and classification in one draw removed all 169-sample
patch holes. E19585 writes D32 and the three material attachments,
and E19619 reads the updated copy. The depth is nearer at 41,306
pixels after this draw. All 169 half-resolution receiver patch
samples are now valid class 4. The exact receiver still differs
by 255 blue codes, alongside the remaining central depth miss.
The fixture supplies measured tile parameters and approximates the
terrain summary, wind and color inputs (SI-GRS-11). Arbitrary-camera
placement still needs a live tile-record writer.

**Remaining contact pixel.** At full pixel (492, 442) the six tested
native E4621 triangles correspond to six triangles in viewer E19585.
Native primitive 10 has geometric depth 19.443419 m and passes.
Viewer primitive 3354 has geometric depth 19.442282 m and discards.
RenderDoc Pixel History reports a shader discard for all six viewer
fragments. Debug Pixel on the matching primitives gives:

| Fragment input or result | Native E4621, primitive 10 | Viewer E19585, primitive 3354 |
| --- | ---: | ---: |
| Perspective UV | (0.224897, 0.198501) | (0.223044, 0.205781) |
| Slope factor | 1.000000 | 1.000000 |
| Chosen authored mip, inferred from BC3 readback and screen derivatives | 2 | 2 |
| Texture sample alpha | 0.321904 | 0.297246 |
| Cutout value, after adding 0.2 and multiplying by slope | 0.521904 | 0.497246 |
| Alpha test reference | 0.500000 | 0.500000 |

For replay, use the two events and primitive IDs above. In the native
fragment trace, read `ImageSampleImplicitLod` on `textureUnitPS3`.
In the viewer trace, read the same operation in `outside_card`.
Both bindings use linear min/mag, point mip and repeating U/V.
The sampler upper limits are 13 and 32, respectively. Perspective
interpolation of post-VS UVs gives approximate unclamped LODs
1.733 and 1.724. Bilinear sampling of the captured BC3 mip 2
reproduces the alpha values within 0.0005 on both sides.
The observed material difference follows the UV change at the
fragment, including the shift of projected vertices. Root height,
normal and wind still need separate inputs for attribution. Keep
this single-pixel case for the final parity pass and use existing
captures to investigate broader scene differences first.

#### Live blade and tuft coverage

The `BOTW_GRASS_PREPASS=1` run adds the renderer's current tuft cards
with the same deformation and opacity cut as their forward material.
`BOTW_GRASS_CAPTURE_MODE=tufts` selects that capture for the validator.
Compared with the same control, Expand E19657 reads 1,157 nearer
full-resolution pixels. Of 77,904 half pixels that retain field class,
18 change AO (17 darker, one lighter). The center and the patch's 55
sub-20 m pixels remain unchanged, versus 86 in the native capture.
The closest added depth is at (495, 418). A 640x360 forward Vulkan
run also completed. The experiment remains opt-in. For the next
comparison, isolate the four-vertex variant within the measured tile and
test geometry coverage and the alpha bias separately.

#### Night shadow inputs

Flip the native view-space travel vector env[4].xyz and rotate it
by the camera basis to compare with the renderer's world-space
towards-light vector. The directions differ by only 0.061 degrees
by day and 0.025 degrees by night. Both captures have 120 m outer
range and 720x720 cascade maps. The measured context[58] split
distances are 7.91209 / 24.72528 / 120 m by day and 7.91199 /
24.72519 / 120 m by night.

The renderer was recaptured at 22:20 with `--shadow-cascades
7.91199,24.72519,120` while retaining its Bevy map allocation and
projection. Under 20 m, the same 53,732 depth-matched pixels go
from 20.52 to 20.15 mean absolute codes of Expand red error. Signed
bias goes from +17.23 to +16.34 codes. This separates sampled split
distances and light direction from the remaining discrepancies in
receiver offset, map projection, sampler or shadow caster geometry.

The native field-class PS 128 receiver offset uses the depth-derived
normal G from the center/right/down taps and the encoded normal N in
view space. With L the light's travel direction, set M to
normalize(1.5 N - G), d to dot(M, L), and translate the receiver by

```text
flag0 * sat(-dot(N,L)) * 0.0791 * (1 + 0.25 * z * tan(fovy/2))
      * (1 - d*d) * (M - d*L)
```

The half-resolution deferred terrain route now applies this offset
in place of Bevy's normal bias for those field draws, using the
measured half-depth sample phase. Frame 12902 at the matched native
splits, in `renderer-paired-12902-stock-receiver_capture.rdc`, then
gives 19.40 codes MAE under 20 m (previously 20.15) and 8.01 codes
in the 20-120 m band (previously 13.71). The 166-pixel over-120 m
subset worsens from 14.26 to 18.11 codes. Its receiver geometry and
baked map sampling need a separate comparison. Use
`BOTW_DAY_NIGHT_FRAMES=12902`, `BOTW_RENDERER_AO_CORNER=0,0` and
`BOTW_RENDERER_AO_REACH=120` for this capture.

#### Cascade projections in the two original frames

For each cascade the shader divides the first three row dots by
the fourth dot from context[42 + 4*i .. 45 + 4*i]. The first cascade's
fourth row is (0, 0, 0, 1) in both frames. Its orthographic rectangle
has view-axis-independent light-plane extents of about 15.96 x 10.69 m
in the day frame and 13.76 x 10.26 m at night. The other two have
a spatially varying homogeneous divider. Their fourth row's xyz
matches the normalized camera forward projected perpendicular to the
main light vector to 1.2e-7 in Euclidean distance. The UV numerators
and the divider are invariant to displacement along the light direction
within the measured precision.

| Original frame | Near w | Middle w offset | Far w offset |
| --- | ---: | ---: | ---: |
| 4188 | 1 | 36.95795 | 134.65979 |
| 12902 | 1 | 18.00452 | 68.25098 |
| 3830 (E9949) | 1 | 37.24854 | 142.87109 |
| 85916 (E9273) | 1 | 16.07983 | 69.94727 |
| 97432 (E7536) | 1 | 11.56299 | 52.23657 |
| 123839 (E7609) | 1 | 27.69421 | 102.70624 |
| 142624 (E10635) | 1 | 67.69824 | 236.81494 |

This demonstrates a light-space perspective warp in the latter two
receiver projections. Its axis agrees with the setup described by
[Wimmer et al.](https://www.cg.tuwien.ac.at/research/publications/2004/Wimmer-2004-LSPM/).
A provisional reconstruction using the eight uncut camera-frustum
corners and the paper's optimal near-plane expression divided by the
sine of the light angle overshoots the measured divider offset by
1.22 to 11.30 m over the four fixed-camera warps. This bounds the
remaining work to the crop and warp parameterization; the public
formula with that uncut frustum does not reproduce these captures.
The exact placement needs the CPU matrix builder. The current Bevy
directional-light path uses three square orthographic projections,
and its validation rounds 720 up to 1024. Matching only camera
splits will leave those structural differences.

The stage validator exports all four GX2 rows per cascade and
the view-space light direction with `BOTW_COMPARE_EXPAND_INPUTS=1`.
To test corner coverage for the village camera, run
`node tools/research/compare_cascade_crop.cjs STAGES_JSON 50 1.7777777777777777 1`.
The tool compares the eight corners of each disjoint split
with the eight corners of its cumulative camera-near range.
It uses a UV boundary tolerance of 1e-5.

All eight corners of both disjoint middle and far splits are
within the native UV bounds in captures 4188 and 12902.
The day capture also covers the cumulative corners. In the
night capture, four cumulative corners per outer cascade
fall outside the bounds. Their minimum v is −0.31359 for
the middle cascade and −0.27942 for the far cascade.
The same test on frames 78333, 85916, 133790, and 142924
covers all disjoint corners. Both hillside captures miss four
cumulative corners per outer cascade, and both snow captures
include all cumulative corners. This rejects cumulative
coverage as a general requirement while leaving disjoint
splits and limited overlap compatible with the six captures.
The exact warp parameterization and edge margins still
need a CPU builder trace.

In JP v208 RPX, the native shadow record stores the cascade count
at `+0x26c` and the array pointer at `+0x270`. The cascade
stride is `0x574` and the matrix is at cascade offset `+0x284`.
At `0x039df264` and `0x039cfae0` the original record is the
source for a 64-byte matrix copy at `0x03c6fa4c`; the destination
is a stack buffer. The other branch in `0x039df150–0x039df1f4`
also reads the record for a matrix operation before uniform upload.
A further consumer passes the matrix through `0x03b1768c`
and `0x03ac0e9c` to `0x030c2fdc`, which loads matrix rows
at `0x030c30b8–0x030c3168`. These static consumer traces rule
out the identified callsites as the origin of the warp.

The array constructor at `0x03b0a644` allocates
`count × 0x574` bytes and calls `0x03b0c878` for each record.
Its writes to `+0x284…+0x2c0` copy a static matrix from
`0x10263910`. The live loop at `0x03b0ad78` instead calls
`0x03b0f8d8` per cascade. It derives its two integer size
arguments from the shadow fields `+0x2b0` and `+0x2c0`
divided by `+0x228`. It passes the `+0x208` float for
the first cascade and `+0x218` for the last, using
`0x103704b0` as the other argument on each call.
The routine evaluates up to three valid AABBs and an aggregate.
It writes all eight pairs in the matrix field with
`psq_st` in `0x03b0fec0…0x03b0ff40` and calls
`0x03c6fa90` with the same field as input and destination.
The pre-write projection calculation and the final matrix
operation still need to be decoded before testing a live builder.

##### CPU composition, crop and perspective parameters

In JP v208, the last two paired-single blocks write

```text
cascade_from_world = G × B × A
A = record[+0x0f4], an affine 3×4 matrix with implicit row (0,0,0,1)
B = record[+0x0244], a 4×4 crop/projection matrix
G = ( 0.5   0.0  0.0  0.5 )
    ( 0.0  -0.5  0.0  0.5 )
    ( 0.0   0.0  0.5  0.5 )
    ( 0.0   0.0  0.0  1.0 )
```

At `0x03b0fe6c..0x03b0ff40` the paired instructions form
`B × A` and store the row-major result at `+0x284`. The
implicit row is supplied by the loaded pair `(0,1)` at
`0x10370718`. The call at `0x03b0ff44` replaces that result
in place with `G × (B × A)`. The constructor at `0x03b10fd4`
initializes the BSS matrix `G` at `0x10597a3c`; its stores start
at `0x03b1103c`. It maps forward clip space to homogeneous UV
and forward depth, including the texture Y flip. The renderer
converts that sampling convention back to reverse-Z raster clip
when applying a fixture. Run
[`verify_cascade_matrix_products.py`](../../tools/research/verify_cascade_matrix_products.py)
with the local JP v208 RPX. The two instruction blocks match
noncommuting synthetic matrix products in the order shown above.

The upstream `0x03b0de80` copies an initial projection from the
record's `+0x124` and calls `0x03b14534` for six bounds. If any
axis has a minimum greater than its maximum, the method leaves
`B` untouched. Otherwise it forms a row-major crop `C` and writes
`B = C × projection`. The usual crop maps each interval
`[lo,hi]` to `[-1,1]` using `2/(hi−lo)` and
`−(hi+lo)/(hi−lo)` at `0x03b0e0ec..0x03b0e1dc`. Mode 2 with
the `+0x560` flag adjusts the XY bounds and quantizes their offsets.
The helper at `0x03b0ddf8` returns `floor(t × s)/s` for positive
grid scale `s`. The actual modes, flags and bounds passed by the
six capture conditions still need to be matched.

In mode 0 a successful `0x03b0cd60` call first prefixes a
perspective transform to the initial projection. The near
parameter at `0x03b0db6c..0x03b0dbd4` is
`d / (f − n) × (n + sqrt(P))`. Here `d` is the prior
`f27` interval and `n` and `f` are the sorted values from
negated transformed Z. The product `P` uses two nonnegative
depth values after the `+0xe0` and `+0xf0` record limits and
the absolute per-side margins. Paired with the far argument
`near + d`, the expression is consistent with a LiSPSM-style
warp after clipping. The receiver/caster volume construction
and live input margins are the remaining evidence needed to
predict the native matrices from the scene.

Pass a candidate report with the same matrix schema as the final
argument to `compare_cascade_crop.cjs` to compare values instead
of containment alone. The comparison uses each native split's eight
corners and two asymmetric interior points, and reports maximum
absolute errors in post-divide U, V and forward depth. A positive
uniform scale of 2.5 on all four rows reproduces the reference
to within 1e-12 on all six frames. Raising only the perspective
divider's constant term by 10% raises the maximum U error for
each outer cascade to between 0.047 and 0.095 on the same frames.

#### Live orthographic near cascade

Let `F=(0,0,-1)` be the view-forward axis and `L` the main-light ray
direction in camera view space. The near projection axes are
`X=normalize(L×F)`, `Z=-normalize(L)` and `Y=Z×X`.
Transform the eight corners of the perspective frustum with
depth interval `[cameraNear, split0 + 0.5 m]` into those axes.
Use their componentwise minima and maxima for an orthographic
crop. Positive X and Y map to increasing raster clip X and Y,
and positive Z maps to increasing reverse depth. The game-space
conversion uses flipped V and forward depth as above.

Using the observed light direction and split as input, the crop
matches all six Wii U frames within 2.68e−5 in projected UV/depth,
over eight unexpanded split corners and two asymmetric interior
points each. The four weather-frame crop endpoints differ by at
most 0.37 mm from the values recovered from the native matrices.
The near row does not establish the outer frustum margins.

```text
node tools/research/compare_cascade_crop.cjs STAGES_JSON 50 1.7777777777777777 1 --native-projection
```

Pass either `runtime-cascade-inputs-4188-12902.json` or
`runtime-cascade-weather-inputs.json` as the stage report.
The opt-in `--native-near-shadow` installs this crop after the
Bevy update and before caster frustum culling. It uses the actual
camera frustum and current directional light. Pass the observed
splits separately with `--shadow-cascades` for a fixed-frame control.
The two outer projections, the shadow-map allocation and Bevy
bias metadata follow their existing paths.

#### Live perspective middle and far cascades

The perspective model shares the near light basis. Its crop
ranges are `[split0 − 1, split1 + 1]` and
`[split1 − 2, split2]` metres for the middle and far cascades.
The lower end cannot precede the camera near plane in
the viewer. Their orthographic Y bounds from these corners
agree with the native support planes, measured by solving
the captured warp at raster clip Y = ±1. Reusing the near
cascade's 0.5 m margin produces inconsistent bounds.

For a crop range `[a,b]`, compute the light-space Y extrema
`yLo,yHi` and set `Fy=dot(F,Y)`, `Fz=dot(F,Z)`.
The intersection of the near eye plane and the low Y
support plane at X = 0 supplies `z0`. Walk along +Y to the
upper support plane to establish its camera depth.

```text
z0 = (a − Fy*yLo) / Fz
effectiveFar = min(b, a + Fy*(yHi − yLo))
warpNear = (a + sqrt(a*effectiveFar)) / Fy
w = y + warpNear − yLo
warpedPoint = (x/w, 1/w, (z−z0)/w)
```

Project the eight light-space frustum corners with that function.
Their componentwise extremes supply the crop. Warped X maps
from +1 to −1, the reciprocal-W axis maps from −1 to +1, and
the centered light-depth axis maps from 0 to 1 in the viewer's
reverse-Z clip convention. This is a Light Space Perspective
Shadow Maps parameterization. In these captures the near
anchor, upper clamp and expanded frustum enforce the observed
rather than the general paper defaults. [Wimmer et al., revised LiSPSM paper](https://www.cg.tuwien.ac.at/research/publications/2004/Wimmer-2004-LSPM/Wimmer-2004-LSPM-Revised%20version.pdf)

The independent double-precision checker above recomputes
all three projections for 4188, 12902, 78333, 85916, 133790
and 142924. Across all 18 cascades it differs by at most
2.68e−5 in UV/forward depth over eight disjoint split corners
and two asymmetric interior points each. The maximum for
the 12 perspective projections alone is 2.12e−5. The nominal
outer split distances with no expansion, or the perpendicular
paper near formula applied directly to those splits, both
miss the measured denominator.

The standalone `--native-shadow-projection` builds all three
from the current camera and directional light. It uses the
configured split distances, including `--shadow-cascades` in
fixed-frame experiments. In nearly aligned and nearly
perpendicular cases where the support-plane solve becomes
ill-conditioned, the outer cascades keep the host's existing
orthographic projections. The six measured cameras do not
exercise those limits. Shadow allocation, caster content,
filtering and bias remain independent comparisons.

#### Portable terrain shadow receiver fixture

The [real-time shadows chapter](outdoor-frame-evidence.zh-CN.md#real-time-shadows-algorithm)
specifies the splits, receiver projections, depth comparison and baked
blend for Wii U JP v208 terrain. Run
`python tools/research/check_synthetic_field_shadows.py` from the repository
root. The analytic plane and blocker give eight checked receiver results,
including the middle-cascade edge where a 0.5 four-tap result becomes
0.25 after the previous-cascade comparison. The fixture uses synthetic
projections and bilinear comparison filtering. The six-frame matrix
comparison above is the evidence for the reconstructed game projections.

#### Fixed-camera projection and caster check

The shadow reader supplies homogeneous UV and forward depth as rows
u, v, z and w in camera view space. The equivalent Bevy clip rows are
(2u - w, w - 2v, w - z, w). Multiplying by the camera's view-from-world
matrix yields the caster and receiver view-projection matrix. The
readback script round-trips the three projected test positions per
cascade in both source frames. The transform retains the native
perspective denominator.

The diagnostic `--shadow-fixture <json>` uses these measurements for
fixed-camera screenshots. Save the matching frame's
`native_shadow_projection` object from the stage report as a JSON file.
Use the camera, time and projection from the fixed-camera comparison
table. The fixture also supplies the original split distances.
This path replaces the matrix after Bevy's cascade builder and before
light frustum culling. It retains Bevy's shadow texture allocation and
the scene's own caster geometry. Native runtime matrix generation is
still pending.

For night frame 12902, the matched-splits Bevy control is
`renderer-paired-12902-stock-receiver_capture.rdc`. The fixture A/B
is `renderer-paired-12902-native-projection_capture.rdc`. Run the stage
validation with `BOTW_DAY_NIGHT_FRAMES=12902`,
`BOTW_RENDERER_CAPTURE_PATTERN=renderer-paired-%d-native-projection_capture.rdc`,
`BOTW_COMPARE_EXPAND_INPUTS=1`, `BOTW_RENDERER_AO_CORNER=0,0` and
`BOTW_RENDERER_AO_REACH=120`. Keep this report as
`shadow-projection-ab.json` for the local verification scripts.
[validate_shadow_fixture_upload.py](../../tools/research/validate_shadow_fixture_upload.py)
checks the bound receiver matrices and three caster views. The
uploaded caster and receiver matrices match exactly in all three
layers at E14456, E14993 and E15787. Converting the receiver matrices
back to camera space shows a maximum coefficient error of 0.000882
from FP32 world/camera transforms.

| Frame 12902 Expand red, mean absolute 8-bit codes | Under 20 m | 20-120 m |
| --- | ---: | ---: |
| Matched split distances only | 19.40 | 8.01 |
| Matched splits and recorded projection | 19.33 | 7.74 |

The day fixture also completes on Vulkan. With its measured 120 m
range, it gives 4.72 codes under 20 m and 5.29 codes from 20 to 120 m.
The earlier day result used Bevy's 200 m range, so this is a smoke
comparison of the full fixture, with both inputs changed.

The remaining near-field error is spatially stable. With an absolute
visibility difference of at least 192 codes and matching upper-left
center depth within 0.2 m, there are 3,454 severe pixels in the
matched-splits control and 3,463 in the projection fixture. The
largest 16x16 tile in both cases starts at half pixel (432, 304).
At half pixels (441, 305), (448, 313) and (431, 313), the native
Expand red is 0 and the renderer's is 255 in both runs.

In the projection fixture the closest shadow-map layer already has a
different depth signal. At (448, 313), the un-offset receiver's
projected reverse depth is 0.26790. The native un-offset center texel
reads 0.42879 in reverse units; the renderer center is 0.26884.
All samples in an 11x11 native neighborhood have reverse depth
at least 0.42127, while the corresponding renderer neighborhood
ranges from 0.25642 to 0.28125. This is a difference in the
map input before PCF. Native map texel (324, 366) is copied at
E8657 from the active 720-wide portion of the 768-wide D16
allocation. The final source writer in Pixel History is E5643,
a 2,106-index draw, primitive 476. The vertex shader is skinned:
Sem0 is the packed half-float position, Sem4 the UNORM8 weights,
and Sem6 the bone indices. It fetches three rows per indicated
matrix from the second vertex constant block. The only equal-count
mesh in the tested baked character subset does not match the
index topology. The actor/mesh identity and the corresponding
renderer visibility decision remain open.
[validate_near_shadow_blocker.py](../../tools/research/validate_near_shadow_blocker.py)
reproduces the comparison with the fixture JSON named
`shadow-fixture-12902.json` and the stage report named
`shadow-hotspots-native-projection.json` in the local output directory.

#### Player shadow inside the near-field error

The skinned E5643 vertex output can be projected back into the main
view. Invert the measured first-cascade clip transform, using the
native negative-height raster viewport and converting native depth
to reverse Z. All 639 vertices project to (607-648, 414-468) on the
1280x720 camera, inside the visible player torso. A depth A/B at
E5642/E5643 changes only 91 near-map texels. The last writer found
by Pixel History at (324, 366) therefore describes a surface that
was already mostly in shadow.

Earlier E5599 has the same skinning input layout and changes 1,087
near-map texels. Its 2,653 vertices project to (603-653, 414-519)
at 5.57-6.22 m, on the same player. Of 3,109 severe native-dark
renderer-bright pixels in the closest cascade with matching
receiver depth, 942 first become shadowed at the center map texel
due to E5599 alone. A conservative candidate search within three
shadow texels finds 1,828. This second measure accounts for
uncertainty in un-offset receiver coordinates and does not
represent exact shader PCF. E5643 adds no new occluded samples
in this comparison. The baseline screenshots omit the player,
so player coverage must be controlled in future static-shadow A/Bs.
The exact equipment mesh name is still unverified.

For frame 12902, compare class-4 samples in the first cascade with
native and renderer view depths agreeing within 0.2 m. The native
projection fixture is applied in the renderer. Exclude candidate
receivers whose center, or any texel within a three-texel square
radius, first becomes occluded at E5599:

| E5599 exclusion | Samples | Mean absolute R error (8-bit codes) | Mean renderer bias (codes) | Renderer brighter by 192+ codes |
| --- | ---: | ---: | ---: | ---: |
| None | 37,112 | 23.35 | +22.83 | 3,109 |
| Center texel | 36,141 | 17.28 | +16.74 | 2,167 |
| Radius 3 | 35,057 | 11.15 | +10.60 | 1,281 |

These masks delimit the contribution of the measured draw. They
are computed from the shadow map before and after E5599, not from
the actual per-pixel PCF taps. The remaining errors can still include
other player draws, other caster coverage and shadow filtering.
On the radius-3 residual, the 32×32 half-resolution tile starting
at (512, 320) contains the most severe samples (263). The representative
receiver (530, 324) has 4.704 m view depth and a 255-code visibility
gap. Its projected near-map center is (347, 371). Track this cluster
separately from the earlier E5599 receiver region.

[trace_residual_shadow_writers.py](../../tools/research/trace_residual_shadow_writers.py)
uses Pixel History on the native near map and backprojects the first
candidate and last depth writers at each hotspot's representative
receiver. The first candidates E5575, E5582, E5567, E5617 and E5592 are
skinned draws. Their projected bounds lie on the visible player and
equipment, from the head through the boots. E5674, E5660 and E5624
also land on that player region. A second pass through the residual
finds E5562 on the torso. The union includes E5643 and E5599.

| Player candidate exclusion | Samples | Mean absolute R error (8-bit codes) | Renderer brighter by 192+ codes |
| --- | ---: | ---: | ---: |
| None | 37,112 | 23.35 | 3,109 |
| 10 draws, center texel | 34,369 | 6.51 | 664 |
| 10 draws, radius 3 | 32,748 | 1.50 | 43 |
| 11 draws, center texel | 34,054 | 4.30 | 371 |
| 11 draws, radius 3 | 32,602 | 1.21 | 19 |

These measurements describe the retained subsets. The candidate
region can include neighboring pixels influenced by other passes.
All 19 remaining severe samples fall in the half-resolution tile
beginning at (448, 288). At (455, 304), the gap is 247 codes and
the near-map center is (330, 342). Native Pixel History shows
E5951 and then E6288 at that center, neither passing the projected
occluder threshold there. Neighboring taps and the static/dynamic
merge are the next inputs to inspect for this cluster.

PostVS and direct depth readback narrow the caster question. On native
frame 12902, the four draws below target layer 0 of the 768×720
D16 staging image with a 720×720 viewport. The pixel-center depth
codes are forward depth.

| Draw | Unique PostVS vertices | Vertices beyond the z clip interval | Changed depth texels | Code at (330,342), before → after |
| --- | ---: | ---: | ---: | --- |
| E5599 | 2,653 | 0 | 1,087 | 65,535 → 65,535 |
| E5643 | 639 | 0 | 91 | 65,535 → 65,535 |
| E5951 | 755 | 704 | 200,499 | 65,535 → 51,013 |
| E6288 | 256 | 0 | 81,654 | 51,013 → 48,094 |

E5951 spans beyond the map in both axes and writes in-bounds texels as
far as both vertical edges. Its projected geometry extends past the
receiver crop. E6288 fits entirely inside the clip limits and still
writes the same center. This measures native caster clipping for the
selected draws and supplies a control for evaluating a live projection.
It does not attribute the remaining receiver mismatch to the crop.
[`trace_shadow_caster_clip.py`](../../tools/research/trace_shadow_caster_clip.py)

Run [validate_shadow_caster_contribution.py](../../tools/research/validate_shadow_caster_contribution.py)
in RenderDoc Python with `BOTW_FOG_OUT` and `BOTW_DAY_NIGHT_DIR`
pointing to the comparison and the native capture directories.
The comparison directory supplies `shadow-fixture-12902.json`
and `shadow-hotspots-native-projection.json`. Set `BOTW_CASTER_EVENT`
to 5599 or 5643.
For the combined mask set `BOTW_CASTER_EVENT=5599` and
`BOTW_ADDITIONAL_CASTERS=5575,5582,5567,5617,5592,5674,5660,5624,5643,5562`.
The residual writer tool uses the same directories and additionally
needs `BOTW_RESEARCH_TOOLS` pointing to `tools/research`. Set
`BOTW_SHADOW_RESIDUAL_MASK=group` to trace the combined result.

## Outdoor material paths

The archived frame above establishes the shared render targets and the
order of the opaque stages. The material inputs below are from the v208
shader and RPX studies. The independent paths describe the current source.

| Scene element | Wii U path | Independent renderer |
| --- | --- | --- |
| Terrain and trails | `uking_terrain` writes class 4 and its albedo, view normal and gloss. The field passes consume these through Expand, pre-shading and HDR composition. | `--terrain-deferred` writes terrain to RT0/1/3 and runs the class-4 lighting chain. The meshes still use skirts at LOD edges. [Terrain inputs](wiiu-field-shading.md#terrain-mesh-transitions-and-material-inputs) |
| Static objects | Rock and trunk material variants with class 4 also use the opaque field passes. Their G-buffer flags control AO and the contour term. | In deferred mode, `ObjectShading` writes mapped normals during the camera prepass. Terrain and opaque or cutout field objects share the half-resolution environment light and sun visibility. The objects reconstruct both in their material draw. [Object material variants](wiiu-field-shading.md#the-result) |
| Grass and tree crowns | The recovered grass blade, cross and cover variants write class 4 with the AO/contour flag off. Crown and distant-tree variants write class 7 and use `field_leaf`. | Deformed blades, grass cards and tree materials shade through their forward paths. Grass draws over the composed terrain. [Grass and tree G-buffer](wiiu-field-shading.md#grass-and-distant-trees-g-buffer-uking_grass-uking_tree) |
| Water | `TeraWater` writes class 22, albedo and normal, and stores transmitted scene color. The water pre-shading and class-6 composition consume the shared inputs. | The transmissive stage samples the composed scene and its depth. The water shader performs its own refraction and final lighting. [Water inputs and outputs](wiiu-water-variants.md) |
| Sky and aerial perspective | The sky setup supplies environment colors, cube reflection, cloud shadow and fog inputs to the material passes. | Day/night palettes, sky and cloud systems supply the view cubemap, look texture and cloud shadow map. The host shares the field haze computation across materials. [Sky resources](wiiu-sky-resources.md) |

The shared opaque chain can be validated with class 4 before adding other
writers. Grass also needs its deformed coverage to agree with the depth
attachment. Class 7 has separate visibility and pre-shading rules. The water
chain depends on the second shared lighting layer used when reconstructing
what is beneath the surface.

## Global outdoor lighting

| Input | Source and remaining work |
| --- | --- |
| Indirect light and exposure | Native `LightAnalyzer` reduces `Expand.x` and samples the environment cube. The result controls ambient brightness and saturation. The host now reduces the view's visibility into the second channel of its shared cube-mean texture. Terrain, forward field materials, characters and particles use the same value. [Native reduction and exposure](wiiu-character-shading.md#the-light-of-the-environment-lightanalyzer--gsys_user4--sem2) |
| SSAO and dynamic shadow | Native field PS 128 uses half normalized linear depth, a noise-rotated AO footprint and a dynamic shadow range. The host writes its existing AO and filtered visibility from three Bevy-generated cascades into Expand. Terrain ambient reads the AO from that texture. [Field visibility and AO](wiiu-field-shading.md#ps-128-shadows-and-ssao--expand) |
| Sky, day/night and weather | The host uses the baked area and time-of-day palettes, separate sun and moon paths, cloud shadows, fog scattering and a shared look texture. Regional climate and temperature drive precipitation. The traced MainField paths use authored snow terrain, temperature-dependent snowfall and time-of-day palettes. [Weather and precipitation](weather.md) · [Sky resources](wiiu-sky-resources.md) |

When terrain deferred lighting is active, Expand contributes shadow-map
visibility for terrain, visible leaf meshes and character materials. It
writes 1 where class 0 has no scene depth. Opaque pixels without a supported
class carry zero weight. The first LightAnalyzer draw samples the central
80% of Expand in X. Its target size comes from the native 0.8 width and 0.25 overall
scales followed by the first halving. Linear downsampling carries red
visibility and alpha weight through those levels, then samples their
center and divides.
The result is weighted by the main-light switch and lightning ratio
(`cMainLightColor.w`). Views without Expand use full visibility and the
same ratio.

The archived independent 640×360 Hateno Vulkan replays still used full
width and the former clear-sky weight. The half-sized input contained
51,593 terrain samples and 6,007 depth-covered pixels outside that
G-buffer. Those three replays used the same camera and projection.

| Case | Reduced visibility before weather | Analyzer coefficient | Mean terrain diffuse luminance |
| --- | ---: | ---: | ---: |
| Clear 10:00 | 0.748 | 0.749 | 0.355 |
| Cloudy 10:00 | 0.748 | 0.000 | 0.323 |
| Clear 23:00 | 0.146 | 0.146 | 0.296 |

The luminance column is from the terrain pre-shading attachment in linear
render units. A zero analyzer coefficient still allows environment light.
The same GPU readback with the synthetic valley's open sky verified all
6,507 background samples as full visibility. The forward-only case also
rendered with the weather-derived fallback.

The centered reduction was verified with a 640×360 flat-wall Vulkan
replay. Its 320×180 Expand source reduced to 32×23, 16×12, 8×6, 4×3,
and 2×2. Read-back red and alpha samples were within 0.0027 of the
bilinear reference at every level. Sampling the full width instead
would differ by as much as 1.0 at the first level.

Matched 640×360 flat-wall Vulkan replays read a main-light ratio of 1
in settled clear daylight, overcast daylight and clear night. The
independent final reduction used weather ratios of 1, 0.6001 and 1,
respectively. Its resolved shares were 0.8981, 0.5388 and 0.7522.
All five levels matched the bilinear reference within 0.0027 in red and
alpha. The last level scales red by the weather ratio and keeps alpha
as the coverage weight.

A 640×360 Hateno Vulkan replay at clear 10:00 used camera
`3592.7,278.0,2150.0,0,-19`. In the 320×180 Expand input, class 6 supplied
3,889 leaf samples with full weight. Of those, 2,849 had red below 1.
The GPU resolved 0.7241. The CPU reference resolved 0.7237 from the same
input and 0.7672 when the leaf samples were excluded. Read-back red and
alpha at each reduction level were within 0.0037 of the bilinear reference.

At the closer Hateno camera `3592.7,268.0,2122.0,0,-25` with
`--character link`, direct DX12 GPU readback confirmed character
coverage under three lighting conditions. All class-8 samples had full
weight. The last column recomputes the same input with zero weight for
those samples. Red and alpha at every reduction level matched the CPU
bilinear reference within 0.0038.

| Case | Class-8 samples | GPU resolved share | CPU reference without class 8 |
| --- | ---: | ---: | ---: |
| Clear 10:00 | 477 | 0.9634 | 0.9710 |
| Cloudy 10:00 | 487 | 0.4946 | 0.4986 |
| Clear 23:00 | 487 | 0.00586 | 0.00592 |

At the more distant camera, 20 character samples were written to Expand.
Removing them left the resolved share unchanged at that camera's
reduction sample positions.

Frozen day/night and weather cases can exercise this path with the existing
baked region. The independent path completed the 1280×720 Hateno night
case at 23:00 and the forced snow case at 10:00. The latter showed the
weather's diffuse lighting and haze changes. Snow particles and cold-region
surface coverage still need a dedicated fixture.

### Original Wii U capture checklist

Start with one replayable Cemu Vulkan capture from Hateno in clear
daylight. Choose a view with visible sky, a nearby object casting a shadow
onto terrain, and a distant slope. Record the save or location, in-game
time and weather. Keep the same view, resolution and graphics settings
for the Hateno follow-up captures. Match the daylight time for weather
comparisons when possible. Update this table after each completed
milestone until the five-topic outdoor lighting phase closes. PBR and
material systems are the sixth topic. Specific visual effects are the
seventh. Mark
the last column complete once the source, asset and offline questions
in scope are resolved. Record the specific unresolved input or code
path while a row is open.

| Topic | Capture | Question the capture can answer | Complete without a new capture? Evidence and blocker |
| --- | --- | --- | --- |
| Real-time shadows | Hateno clear daylight | Read the drawn cascade count and depth map dimensions, the first two splits in `gsys_context[58].xy` and the current range from `gsys_environment[53].z + 20`. Cross-check against `[53].w + 40`. Read `gsys_environment[42].rgb` and compare it to the clock-derived weights, then inspect Expand red on the distant slope. | **Complete for the JP v208 Main terrain algorithm and the clear-day capture inputs.** EID 9949 confirms splits of 7.79 and 24.62 m with a 120 m outer range, both fade starts and the baked RGB weights. [Clear-day Expand](#clear-day-terrain-expand-at-eid-9949) The traced main-view state leaves the history-based range guard off, while the scene preset and runtime offsets still determine the splits and fade starts. The field shader's cascade sampling and baked far-shadow blend are traced. Three live cascades are confirmed across the capture matrix: the near projection is orthographic and the two outer projections have a light-space perspective warp. Recorded transforms drive both Vulkan caster and receiver paths under `--shadow-fixture`. The [portable receiver fixture](#portable-terrain-shadow-receiver-fixture) verifies comparison, cascade boundaries, and fade order on synthetic geometry. Next, check the original caster and crop bounds and the terrain comparison sampler when validating the live matrix builder. Near night E5599 is a player caster and accounts for 942 newly occluded center samples in the matched severe-error set. Control player coverage before judging static casters. [Fixed-camera shadow validation](#fixed-camera-projection-and-caster-check) · [Field shadows](wiiu-field-shading.md#ps-128-shadows-and-ssao--expand) |
| SSAO | Hateno clear, with a rock or trunk in contact with the ground and nearby open ground | Verify the live depth, noise and final lighting sampler bindings. Compare Expand blue and the reconstructed ambient light at the contact, across the silhouette and on open ground. | **Complete for stock JP v208 MainField SSAO and the scene-profile selection in the audited transitions.** Expand AO is traced from field depth and material selection through reconstruction. EID 9949 confirms 5,241 class-4 cells below neutral blue in the clear-day game frame. On representative fixed-camera comparisons, the AO replay agrees within one code given each capture's own depth. Deformed blades and tuft cards add nearer scene depth at 1,157 pixels, but (492, 442) remains at 20.93 m rather than the original 19.44 m. The native writer E4621 is the separate DrawCross scatter layer. Generated cards with authored mips and simultaneous depth and MRT writes reduce the receiver patch AO error; compare the native summary and alpha mip at the remaining central miss. [DrawCross A/B](#independent-drawcross-camera-depth-ab) The shipped Main and UI profiles both disable creation of the separate AGL SSAO object. The graphics initialization loads these profiles. The audited indoor, shrine and event paths supply no replacement profile. [SSAO scene configuration](#ssao-scene-configuration) |
| Indirect light | Hateno clear, cloudy, and clear at night, with nearby foliage and an opaque character visible | Read the bound comparison sampler and Expand red for terrain, foliage and the character. Check the first reduction's input and output sizes, then read the final exposure and analyzer texels. | **Complete for the static JP v208 `DeferredMain` Expand red and LightAnalyzer paths.** The clear-day game replay confirms the six reduction sizes, the final analyzer exposure and the 12×1 table read by pre-shading. [Live analyzer readback](wiiu-character-shading.md#clear-day-lightanalyzer-readback-in-frame-3830) The four writer paths, foliage and opaque character comparison filters, character baked blend, reduction and weather and light inputs are traced. The independent renderer has separate foliage and opaque-character receiver offsets and filters, a time-weighted baked blend for characters, and a shared GPU reduction. Offscreen GPU readback verifies foliage and opaque-character red, the far blend, and the reduction. In the stock Wii U sequences, terrain composition reads a 64×64 environment cube that refreshes two of its six faces per frame; a separate geometry capture updates one face per frame in the observed samples. The live geometry camera and the partial update schedule are measured. Long-displacement recentering and filter/mip initialization remain open, as does the outdoor ambient match across views. [Live face updates](#live-face-refresh-across-consecutive-wii-u-frames) [Expand visibility](wiiu-character-shading.md#expand-visibility-for-foliage-and-opaque-characters) |
| Atmosphere and day/night | The same Hateno clear day and clear night views | Read the pre-shading fog and transmission at near and distant terrain, the main light direction and color, and the sky color before tone mapping. This gives per-view daylight and night reference values for the independent renderer. | **Complete for the JP v208 main view with the shipped atmosphere table.** The stock table load, scattering kernels and per-view palette-driven bake are traced. The independent bake passed the reference check on the decoded table. Frame 3830 supplies a clear-day sky, fog and transmission reference and identifies the HDR-to-10-bit display pass. The fixed-camera day/night pair confirms that the tested display shader and constants stay fixed while the HDR input changes. The independent renderer runs live haze through the reduced target and HDR composition with no frame inputs; visual parity remains open until the native haze activation/concentration writer is traced and validated across weather. [Day/night pair](#fixed-camera-clear-day-and-night-in-tarrey-town) · [Live haze](#live-haze-intensity-and-mask-after-the-daynight-comparison) [Clear-day atmosphere](#clear-day-atmosphere-in-frame-3830) [Sky LUT passes](wiiu-sky-resources.md#wii-u-v208-shipped-table-and-the-precompute-passes) |
| Weather and seasons | Hateno rain and clear daylight, with exposed terrain or stone visible in both. Hebra with falling snow. | Read `rain_ratio`, the wetness value in the green channel of PreShading(Shadow), and the opaque HDR result at the same Hateno surfaces. In the Hebra frame, identify the precipitation draws and read the ground's actual material, wetness and lighting. | **Complete for stock JP v208 MainField terrain and outdoor weather, as static research.** A matched rain and post-rain pair validates the wetness channel, the dry/wet field programs and their HDR consumer. [Live rain pair](weather.md#live-rain-and-post-rain-comparison) The tile data already contains the snow material mix. Snowfall uses a separate effect path, while the deferred rain inputs decay toward dry. The traced terrain, forecast and palette paths have no independent seasonal selector. Live snow E10370 confirms depth-tested additive HDR flakes, separately from the tile's snow material. Intermediate drying, a wetness-only HDR comparison, snowfall emitter mapping and the independent cold transition remain open. [Live snowfall](eft-shaders.md#live-snowfall-in-frame-123839) [Snow-covered terrain](weather.md#12-snow-covered-mainfield-terrain-in-jp-v208) |
| PBR and material systems | Reuse clear and rain Hateno views for terrain, stone and foliage. Reuse a Link view with visible skin, cloth and equipment. | Identify the selected shader variants and bound textures and constants for those draws. Compare the packed G-buffer channels and HDR output for the same surface. | **Open.** Frame 3830 identifies the terrain overlap writer EID 3529 and reproduces all three retained alpha bytes at EID 5681. Two class-7 foliage writers reach class-6 Expand and then class-7 HDR composition in the replay. The same-surface HDR check, native terrain permutation keys and Wii U prior-buffer access, and stone remain open. Link skin, cloth and equipment research remains paused. [Terrain overlap](wiiu-field-shading.md#live-terrain-material-sample-in-frame-3830) · [Foliage replay](wiiu-character-shading.md#live-class-7-foliage-in-frame-3830) · [Material variants](wiiu-material-variants.md) |
| Specific visual effects | Reproduce the wind-blown haze and small airborne grass or leaf fragments shown in the supplied gameplay recording. Capture before, during and after a gust, and take consecutive rainy frames for ground impacts. | Identify the haze, debris and ground-impact writers independently. Trace the emitter asset, trigger, wind inputs, vertex geometry, texture and blend/depth state. Compare with the ground-grass deformation and global atmosphere passes. | **Open for the three user-identified effects.** For the separate projected haze path, fixed-input mask and haze draws match the captured targets and the independent renderer now drives both passes and palette changes from live particles. The link to the user-recorded wind-blown haze, and the exact emitter and pass for the airborne vegetation fragments and ground rain impacts, remain unverified. [Wind-driven effects](eft-shaders.md#wind-blown-ground-haze-and-airborne-debris) · [Rain impact effects](eft-shaders.md#rain-impacts-on-the-ground) |

The clear daylight capture covers the starting checks for all five
topics. The other views provide specific weather and night outputs.
Keep the captures local.


### Independent renderer two-layer attachment test

Run the Tarrey renderer with `--terrain-deferred --local-light-test` and
capture the frame. Inspect `field half local-light test (two additive layers)`
after `field half pre-shading` and before `field HDR composition`. At an
interior class-4 or class-5 pixel, compare layer 0 RGB before and after the
test draw. Expect an increment of (0.125, 0.0625, 0.03125) within half-float
rounding. Expect layer 1 RGB (0, 0.125, 0.25) at the same pixel after its
clear and draw, and black outside the class mask. The compose shader reads
the updated layer 0 texture. Layer 1 remains available as a separate texture
with no consumer in this test.

SI-LGT-LPP-TEST supplies constant diagnostic RGB over the two field classes.
This run uses two blendable RGBA16Float attachments. The usual deferred
configuration keeps its packed Rg11b10Ufloat diffuse target. Use pre/post
readback in the same opt-in frame to avoid comparing different formats.
An offscreen Vulkan capture of the frame 4188 viewer pose verifies both
attachments at 170,877 drawn half-resolution pixels. All measured RGB
values match their expected FP16 results, and the other texels retain
their earlier values. The HDR compose binds the primary attachment and
changes 311,759 full-resolution pixels when the diagnostic source is
enabled. Substituting two zero outputs restores both attachments to their
pre-addition contents. Restoring the shader restores HDR bitwise.
[`validate_viewer_local_light.py`](../../tools/research/validate_viewer_local_light.py)

This establishes attachment lifetime, additive blending and the first
consumer. The local-light records and shader reconstruction are tracked
in the [frame 4188 checkpoint](wiiu-fixed-camera-baselines.md#lightprepass-two-layer-draw-in-frame-4188).


`--terrain-deferred --local-light-fixture <lightprepass-fixture.json>` runs both sphere-light expressions from frame 4188 draw E12706 on
class-4 receivers. Supply the locally exported PS2 R8 cube and PS3 R16F
LUT beside the JSON. The draw reads the viewer's live field depth and
normal. The class-4 writer leaves packed alpha bit 1 clear, so this run
covers the non-cubic PS3 LUT branch. The fixture transforms the captured
light center to world space and uses the live viewer camera.

At the 1280×720 Tarrey baseline pose, before/additive/compose events
E19572/E19586/E19611 verify 2,112 changed primary texels and 8,226
nonzero secondary texels. The maxima are 24.2053 added to primary RGB
and 4.515625 in the secondary output. The later composed run
(E19709/E19723/E19748) retains those attachment results. Its
field composer adds the reconstructed secondary term before applying
transmittance. Both local-light outputs affect 31,585 full-resolution
HDR pixels; clearing only secondary changes 30,389. Primary remains
bitwise unchanged during that control. Removing either control
restores HDR bitwise.
[GPU validator](../../tools/research/validate_viewer_local_light.py)

The viewer currently uses its existing four-tap depth/normal footprint
for this secondary term. The verified native E12911 variant uses a
displaced PS10 lookup on slice 1. Input layers and sample positions
must be checked when comparing coverage. The viewer fixture does
not reconstruct the other writers of the original slice.

In the native E12706 replay, transforming receiver-minus-light by the
inverse view reproduces the PS2 cube direction and preserves both
attachments bitwise, including the prefix and restoration controls.
The capture uses linear min/mag and point mip on PS2 and PS3. PS2 uses
ClampBorder and PS3 uses ClampEdge. The viewer currently shares a
linear ClampEdge sampler and does not establish PS2 seam parity.
The draw footprint, native CPU light inputs, other receiver classes,
and the packed target still need separate comparisons.
## Experimental terrain lighting

Capture both independent renderer modes with the same Hateno preset,
time, weather and 1280×720 resolution:

    cargo render --assets assets-hateno --place hateno --time 10:00 --weather bluesky --resolution 1280x720 --screenshot captures/terrain-forward.png
    cargo render --assets assets-hateno --place hateno --time 10:00 --weather bluesky --resolution 1280x720 --terrain-deferred --screenshot captures/terrain-deferred.png

For a paired Cemu capture, pass the measured position and orientation with
`--camera` and the measured vertical FOV in degrees and clip distances in
metres with `--projection fov,near,far`. The far distance sets Bevy's
culling range. Its perspective depth buffer uses reversed infinite depth,
so compare reconstructed view-space distances across the two renderers.

After the geometry pass, the D16 half-resolution classification selects
field pixels for Expand and pre-shading. Expand writes sun visibility and
SSAO. Pre-shading reads those values and applies cloud attenuation, wetness,
fog transmission, sky visibility, fog inscattering and diffuse ambient
light from the shared field and haze formulas. The half-resolution
normal guide is the mean of the three encoded normal channels, as observed
in EID 11019. Original PS 32 uses decoded RT3 normals with the view-space
ray for its incident angle. The host stores the mapped normal in view space
and takes the guide mean in that basis. Lighting rotates the decoded normal
back into the world basis used by Bevy.

Two matching 1280×720 Hateno captures verified the basis change over
823,996 common class-4 pixels. The rotated RGB differed from a CPU rotation
by at most 1.162 encoded channel units and the packed gloss and flags matched.
All 206,138 valid half-resolution guide texels matched the quantized mean
of the sampled RT3 normal in the view-space capture.

Composition uses full-resolution D16 Equal testing and the full-resolution
albedo, gloss and normal for direct light and reflections. It writes into the
view's HDR color before transparent draws and post-processing.

**SI-GBUF-03**. The host tracks linear view depth in metres in an R32F
texture written with pre-shading. Depth and surface position are reconstructed
from Bevy's depth prepass. The mapped G-buffer normal also biases Bevy's
directional shadow query. The regular forward terrain runs as a fallback
while custom resources are loading. The host HDR attachment is Bevy's
RGBA16F. Slot 3 of half-resolution pre-shading, the second shared lighting
layer used by water, is pending.

**SI-GBUF-04**. EID 12855 gathers four half-resolution depths and four
R8 normal guide samples before adjusting its sample coordinate. The Wii U
JP v208 `uking_sys_shading` program 32 confirms the reconstruction in PS
ALU groups 5–21 and the subsequent reads at that coordinate. Following
[Cemu's FETCH4 mapping](https://github.com/cemu-project/Cemu/blob/c717fcab1ccc3e0b0b97499a4d9b04a77084e347/src/Cafe/HW/Latte/LegacyShaderDecompiler/LatteDecompilerEmitGLSL.cpp),
the swizzled values are bottom-left, bottom-right, top-right and top-left
in the top-down texture coordinates. Each tap's error combines four times
the absolute encoded normal difference and a depth difference. Expressed
in linear view metres, the depth term is `2 * abs(tap_z - z) / (z * tan(fov_y / 2))`.
With `a = error(TL) - error(BR)` and `b = error(BL) - error(TR)`, the shader adds
`(a + b, a - b)` to the bilinear fraction and clamps each axis to `[0, 1]`.

The host applies this shift and bilinearly reads shadow, fog and diffuse
where all four field taps exist. At holes left by other material classes,
the host keeps the nearest matching valid tap. If none is available, it
recomputes visibility at the full-resolution receiver using the same
half-depth grid.

### SSAO depth and material boundaries

**A receiver and its occluders are selected separately.** PS 128 runs
for the field class and takes four samples of shared half-resolution
scene depth. It never reads the materials at the four sampled positions.
PS 112 applies that visibility to ambient light according to the
receiving pixel's normal flag. The traced rocks and trunks set the flag.
The traced grass variants clear it. Crown and distant foliage use the
leaf path and opaque characters use their own material AO. A visible
opaque or alpha-tested surface can still occlude the ground if it wrote
camera depth before the reduction. The alpha test limits that effect to
the surviving depth samples.

The stock v208 translucent event at `0x039ab438` binds the existing
pre-shading targets, including Expand, before `GBufferXlu(Invalidate)`
at `0x039ab4d0` and the subsequent translucent draws at
`0x039ab4e4` and `0x039ab50c`. Thus the late translucent water path
consumes results from earlier stages. A material that writes depth in
an earlier phase can affect AO at the shoreline. The depth and material
of a given shoreline still depend on the draws in that view.

**Reconstruction uses the guide footprint.** PS 32 gathers depth and
mean-encoded-normal guides in its first texture clause. Those gathers
have no material-ID lookup or per-tap material rejection. The shader
reads reconstructed Shadow, Diffuse and Fog at the adjusted coordinate
in its second texture clause. The v208 RPX constructs the six pre-shading
target wrappers at `0x03976390` via `0x0397616c`. Their sampler is
initialized at `0x03a82fcc` by `GX2InitSampler(Clamp, Linear)`.
The target relinks at `0x039766e4` and `0x03978778` use
`0x03a82dc8`, which copies the texture and leaves the sampler registers
at wrapper offset `0x9c` intact. The translucent event installs pointers
to those wrappers for the corresponding scene slots. This establishes
the initial linear and clamp state. A replay can verify the bindings
and any overrides at the actual draws.

**Independent verification.** The deferred terrain path and forward
field receivers now share the point-sampled half-depth grid, noise
phase and outer-cascade cutoff. In `--terrain-deferred`, the camera
prepass tags opaque and cutout object fragments after alpha and LOD
tests. Half classification assigns them internal class 5 to distinguish
the mapped normal in the camera prepass from the terrain G-buffer.
Both represent the original half-resolution field class 4. Both enter
Expand and write the same half-resolution diffuse and guide images.
The guide's red channel is linear view depth and its green channel
keeps the original 8-bit normal mean. A zero depth marks an empty tap.
The terrain composition and object draws run the same reconstruction.
Object direct lighting, reflection and haze use the object material.
The forward AO evaluation also supplies the fallback while the shared
pass is unavailable or the footprint has no valid taps.

In the 640×360 synthetic wall fixture, the deferred Vulkan replay
(`Expand` EID 894) had five terrain samples at 158.66 m with blue
251–252/255. With the wall removed at the same camera and projection
(EID 861), those exact receiver depths stayed bit-identical and blue
became 255/255. The CPU implementation of the four-tap formula using
the recorded D32 depth and RG8 rotations reproduced every terrain
sample's AO byte in both replays. In the wall replay, all 23,985 terrain
samples at or beyond the configured 200 m cutoff were neutral.
The forward wall draw (EID 860) bound the 640×360 scene depth and the same
4×4 rotation texture. These captures used independent synthetic assets.

A closer 640×360 capture at `-1.4,73,142,0,-12`, with projection
`43,0.3,30000`, verified the shared pre-shading. Terrain composition
(EID 1466) and the wall draw (EID 1487) both bound diffuse resource 395
and guide resource 381, produced by the pre-shading ending at EID 1441.
There were 23,945 terrain samples and 26,760 wall samples, with fully
populated guides and finite diffuse values. Expand contained 114 terrain
and six wall samples below neutral AO. There were 285 four-tap footprints
containing both materials and no missing guides.

At the Hateno reference camera, the independent 641×361 Vulkan frame
used a 320×180 pre-shading target. It contained 2,132 opaque object
samples and 3,863 foliage samples. Twenty-four opaque object samples
had AO below neutral. The foliage samples left the shared field guides
empty. The readback contained 450 complete terrain/object footprints.

### SSAO scene configuration

**The gameplay model scene selects `Main` at creation.** In the JP v208
RPX, the loader at `0x03a16f8c` reads `gsys.bgmsconf` from the KSys
graphics archive inside `Pack/Bootup_Graphics.pack`. The shipped list
has two named profiles, `Main` and `UI`. The two direct calls to the
model-scene factory (`0x039a85f0`) pass the literals `Main` at
`0x03406070` and `UI` at `0x03407888`. The factory resolves the name
at `0x039a8628` and supplies the returned pointer to the constructor.
The constructor stores it at `ModelScene+0xa0` at `0x039a5cec`.
The initialization loop at `0x039a7898`–`0x039a78b0` passes that same
pointer to each registered component, including the shadow component
at `ModelScene+0x1240`.

**Both shipped profiles leave `agl::sdw::SSAO` unallocated.** The
feature descriptor at `0x1034db28` links the label `SSAO` to the key
`ssocclusion`. This is index 14 in the feature table at `0x1034da48`.
The setup loop at `0x039b5e94`–`0x039b6124` adds the `create_` prefix
for the allocation flag. Index 14 in the allocation array at
`ModelSceneConfig+0x6f4` puts the Boolean value at `+0x7e0`.
The CRC32 of `create_ssocclusion` is `0xe94a0b77`. The shipped
`Main` and `UI` entries both set that key to false. The branch at
`0x039dd974` then skips the SSAO allocation, leaving `gsdw+0x380`
null as initialized at `0x039dbc10`. The draw guard at `0x039e03a8`
requires a non-null object and the separate `ssocclusion` draw flag
at `ModelSceneConfig+0x540`.

Both profiles also set `ssao_width_scale` to 0.5 and
`ssao_is_depth_full` to false for a configuration that enables the AGL path.
The registration at `0x039b7800` and `0x039b7848` places their values
at `ModelSceneConfig+0x10d4` and `+0x10e4`. The consumer at
`0x039e03d4` reads the depth flag and uses the scale for target sizing.
It calls the AGL SSAO implementation at `0x039e07bc` when enabled.
The component initializes the SSAO object at `0x039dd990` and
registers `ssao_parameter` at `0x039dd9d0`. The terrain's four-tap AO
is computed in field PS 128 from half NLD and written to Expand blue.
`depth_reduce` controls the depth-source permutation upstream of
that shader. An alternate deferred material model within `Main`
can be selected through `ItemFilter` at `0x038b315c` and `0x038b3290`.
[Field AO](wiiu-field-shading.md#ps-128-shadows-and-ssao--expand)

**The profile application sites belong to graphics setup and lookup.**
KSys graphics initialization at `0x03405df4` calls the routine at
`0x03a11ef4`, which reaches the config loader via `0x03a121a8` and
`0x03a17440`. At `0x03a17044` the loader passes the archive resource to
the list's AAMP application function, `0x039b4704`. The other two
direct callers reapply a stored archive resource. The one at
`0x039b4a18` is in the list's parameter callback, and the one at
`0x039b9ca4` is reached from the factory's name lookup. The AAMP
application function saves the archive pointer before dispatching
the virtual parameter reader. List lookup and component config
assignment (`0x039b3374`) each have one direct caller. The latter
receives the `ModelScene+0xa0` pointer during scene initialization.

| Transition | JP v208 static evidence |
| --- | --- |
| Ordinary `MainField` interior | The player sensor behind the `InDoor` query at `0x03677224` keeps the existing gameplay scene. Its rendering caller at `0x036580e8` changes the cloud-shadow strength target. The world environment also has an `IndoorPalette` for indoor lighting and fog. The traced path has no write to the model-scene profile or its two SSAO parameters. [Indoor sensor](wiiu-render-cpu.md#cloud-shadows-the-projection-shadow-cloudshadowonoff--proj_shadow_off) |
| Stock shrine (`CDungeon`) | The stage-type-2 path at `0x03676da4` reads `Map/DungeonData/CDungeon/<stage>.bdgnenv` and applies it to the world environment's `DungeonEnv` parameter list at `0x03676eac`. The 120 stock packs all have a decodable `DungeonEnv` with the same ten keys. The set includes `LightLongitude`, `DungeonSize`, `DungeonType` and `ChemicalType`. None of the keys match either SSAO parameter. The inspected packs contain no additional model-scene config. |
| Stock real-time demo | The base and update trees contain 163 and 243 `Demo*.sbeventpack` files respectively, and 710 and 754 other event packs. The archives contain no model-scene config. The 5,604 decoded event flow and timeline payloads contain no literal SSAO or scene-config reference under the audited names. The shaders do expose cutscene lighting controls such as `uking_dynamic_toon_light_adjust_for_demo`. No SSAO profile switch was identified for a stock demo. [Character lighting uniforms](wiiu-character-shading.md) |

The inventory recursively checks named SARC entries in the stock shrine,
event and boot graphics packs, including Yaz0-compressed archive members.
It checks both `.bgmsconf` and `.gmsconf` and searches decoded `.bfevfl`
and `.bfevtm` for `ssao`, `sceneconfig`, `gmsconf` and
`deferredshadingmodel`, ignoring case. File counts are per content layer,
so the same logical pack can appear in both counts. The RPX call audit
covers the loader, profile lookup, assignment and AAMP application
sites. The typed paths that allocate and draw AGL SSAO are ruled out
by the shipped configuration on the traced initialization path.
The audit does not resolve every indirect event callback, so available
runtime records remain insufficient to identify the AO material variant
that ran in a particular shrine or demo draw. Replay of the actual
draws can establish live bindings and pixel values.

### Half-resolution depth

**SI-GBUF-05**. The JP v208 `Main` configuration enables half-resolution,
32-bit normalized linear depth and disables `depth_reduce`.
The perspective `render_buffer_depth` variant 24
(PS binary 109 in `common.sharcb`) point-samples camera depth and emits
half NLD. Field PS 128 reads half NLD for its SSAO taps. Its VS indexes
the 4×4 rotation texture once per half-resolution pixel.

The host computes these depth taps from the matching half-grid centres
in Bevy's depth prepass. Half classification, Expand and pre-shading
share those centres, and the position follows the half-pixel ray.

The independent terrain Expand pass uses an RGBA8 UNORM attachment.
Red carries Bevy's sun-shadow visibility, blue carries the existing
SSAO evaluated in linear view metres, and alpha is 1 for field terrain.
Green is unused by this path. Pre-shading point-loads the same texel.
The native format is recorded in the target descriptors below. The host
uses Bevy-generated cascade maps and field shadow sampling. Terrain AO
uses that light's outer cascade bound, with the existing 150 m cutoff
as a fallback for views without a configured cascade. The composition
pass evaluates visibility directly when the four half-resolution
terrain taps are absent.

The 640×360 offscreen flat-wall Vulkan comparison at the original
camera position produced byte-identical Expand, class, and depth
attachments before and after the range change. A second view placed the
wall contact at about 158.7 m in view depth. Expand EID 894 had five field
texels below neutral AO in the 150–200 m band, with minimum blue 251/255.
All 23,985 field texels at or beyond 200 m were neutral. The fixture
used synthetic noise rotations.

With the same offscreen Vulkan invocation before and after the split, the
1280×720 Hateno images changed by at most one code value per RGB channel.
There were 359 changed channels in clear weather at 10:00 and 19 in rain
at 16:00, out of 2,764,800 channels per image.

The D16 classification identifies the field pixels for comparisons.
Use `--freeze-animation` for renderer A/B screenshots. It leaves the
scene clock at startup while asset loading and capture still advance.
At 1280×720, two separate Hateno captures with the same camera, time and
weather produced byte-identical PNGs with this option. The sky medium
and cloud-shadow updates use real time to finish applying the loaded
environment, so they can settle even while animation stays frozen.

The terrain and foliage composition shaders scale the direct specular
term by `uking_dynamic_cloud_ratio`. In JP v208 `uking_sys_shading` PS 32,
ALU group 56 multiplies this value into the direct specular chain (CB10,
vec4 1.x). The rainy field variant (PS 33) also reads the factor. The
host uses one minus the current overcast sky weight, the same source
as the water glint. In the frozen Hateno comparison, the 10:00 clear
image stayed pixel-identical and the 16:00 rain image lost its direct
specular highlights. The sky reflection and wet normal still contribute.

The rainy field pre-shading shader (PS 113) writes rain wetness into
`Shadow.y`. It computes the other channels with the G-buffer normal;
PS 33 changes gloss and tilts the normal during composition. The host
follows this order in both terrain lighting paths. Paired 640×360
Vulkan captures of a rainy terrain fixture show the same wetness, fog,
depth and normal guide. The ambient target changes where pre-shading
previously used the tilted normal.

### Capturing the same frame on Windows

Launch the release renderer with RenderDoc's `capture` command. Use
`--renderdoc` with `--screenshot` to capture the exact offscreen frame
that produces the PNG, after the world has loaded. Set the Vulkan backend
and choose local output paths.

```powershell
$env:WGPU_BACKEND = "vulkan"
New-Item -ItemType Directory -Force captures | Out-Null
renderdoccmd capture -w -c captures/hateno ./render.exe --assets assets-hateno --place hateno --time 10:00 --weather bluesky --resolution 1280x720 --terrain-deferred --freeze-animation --screenshot captures/hateno.png --renderdoc
```

In the 1280×720 Hateno validation capture, geometry used EID 34439,
half classification and pre-shading used EIDs 37952 and 37966, and full
classification and HDR composition used EIDs 37977 and 37991. The
replayed image at the screenshot copy (EID 39561) matched all 2,764,800
RGB bytes of the saved PNG. Keep the capture and game-derived images
outside source control.

Terrain composition precedes Bevy's main opaque pass. Grass blades have a
custom vertex shader and skip the standard depth prepass. Composing after
the opaque pass overwrote blades in pixels classified as terrain. In the
paired 1280×720 Hateno clear captures, 476,630 pixels that differed from
forward rendering before the change matched the forward RGB afterward.
The corrected Vulkan frame composed terrain at EID 31679, before the
main opaque draws at EID 31700 and later. These are independent renderer
captures.

In an earlier 1600×900 Hateno Vulkan verification frame, both terrain
paths drew in the same frame. Comparing class-4 pixels in HDR before and
after composition (EIDs 45256 and 45270) gave a mean absolute difference
of 0.0118 per linear RGB channel. The 95th-percentile maximum channel
difference per pixel was 0.0430. This comparison predates forward draw
suppression and the reconstruction above.

## Question and sources

- What makes G-buffer water (material id 22, albedo, normal, gloss)
  `L·(1−a)`) in the final color of the frame.
- Dump: Wii U update v208, `Pack/Bootup_Graphics.pack`
  `Shader/uking_sys.product.sbfsha` (extracted from `reference/visual-formulas/ shader-archives/uking_sys`) and `Model/SystemModel.sbfres` (extracted from `reference/visual-formulas/shading/`).
- Cemu: `20260928T012415Z-cache-replay` image, exact bytes matched
  `tools/research/cemu_shader_matches.py`.
- Ghidra: `U-King.rpx` (EU v208), reading only. line
  There is no `uking_deferred_shading_type` in the RPX; there are `gsys_deferred_shading_pass` (`0x10353a90`) and `gsys_deferred_shading_material` (`0x10353aac`).

## The result

**Facts dump.** BFSHA `uking_sys`, model 1 `uking_sys_shading`148 programs, dynamic options include `uking_deferred_pre_shading`, `uking_deferred_shading_type` (0–11), `gsys_gbuffer_xlu`, `gsys_assign_variation`Programmes 104-147 `pre_shading=1`, `gbuffer_xlu=1`Types 7-11. **144 Of the 148 programs in the Cemu image** `20260928T012415Z-cache-replay` (`matches.json`, 2026-09-28).

The lighting materials are in the `SystemModel.sbfres`, the `DeferredMain` model (22 materials, `uking_sys / uking_sys_shading` shader), each setting a `uking_deferred_compare_material_id`.

| Materials | compare id | shading_type | pre / xlu |
|---|---:|---:|---|
| `preshading_field_water` | 22 | 11 | 1 / 1 |
| `preshading_field_xlu` | 20 | 11 | 1 / 1 |
| `field_water` | 6 | 0 | 0 / 0 |

Id 22 matches `m = 22/255` in output0 G-buffer PS water. `preshading_field_water` options are the same as **140–143** programs (except `gsys_renderstate`/`gsys_alpha_test_func` is the same native substitution 0→3 and 0→6 as TeraWater); they differ only from `gsys_assign_variation` 0–3. Cemu-cache: 140/142/143 → PS `59cba7eb9a9c1df6` variation, 141 → PS `28e6a2be507943e4`.

PS-binding 140-143: `uking_tex0` 0, `gsys_gbuffer_normal` 2, `gsys_projection0` 4, `gsys_half_normalized_linear_depth` 5, `gsys_depth_shadow_cascade` 7, `gsys_user0` 10, `gsys_depth_shadow_quarter` 11, `gsys_user2` 14, `gsys_dynamic_reflection` 15; context, environment, scene material, material blocks. **Albedo G-buffer This passage doesn't read**, `gsys_light_prepass` Two outputs; output1 in matching GLSL is built from `gsys_environment` [13], [16], [30] output0 is from shadows/reflections, meaning outputs and their targets are not restored.

**The main passage does not illuminate the water.** Materials `DeferredMain` without pre-shading (type 0, etc.) compare id 4-14; id 22 is not among them. their PS (for example, program 0, Cemu) `7c6e02daf538f23e`) read albedo, normal, depth, `gsys_light_prepass`Static shadows; VS reads all programs `gsys_user4` Type classification of tiles by id (not checked).

**Dependences of PS 140 outputs** (`tools/research/cemu_glsl_deps.py`All branches are considered executed: output1 `uking_tex0` (PS0), `gsys_user0` (PS10), `gsys_user2` (PS14), depth (PS5), `environment[13]`, `[16]`, `[30]` and ~30 uniform component; **from `gsys_gbuffer_normal` depends**. output0 - Cascading and Quarter Shadows (PS7, PS11) `gsys_projection0` (PS4), `gsys_dynamic_reflection` (PS15), same `uking_tex0`/`user2`Which CPU textures are tied to `gsys_user0/user2` and `uking_tex0`The name shader-sampler is not called runtime resource.

**Next up the shot.** The cache has all 14 steps. `uking_pass_shader` `preshading_filter` (STEP 0–13; samplers) `cEffect`And STEP 7 has -- `cDiffuse` and `cMaterialId`STEP 9/10 has -- `cDiffuse`and `hdr_compose`Their order and relationship to pre-shading targets have not been established.

**CPU: textures `gsys_user*` (matching RPX, statically).**KSys update `0x033ff8cc` Each frame collects 10 textures and transmits them. `KSYS_SetViewUserTexture` (`0x038bf5e8`, object KSys+0x844, 0x27 words on view. `KSYS_BindUserTextureSampler` (`0x038bf714`) subtracts them to the sampler table `0x10331fec` = `[23,24,25,26,27,28,3,2,13,16]`Sampler names continue the block list. `0x1047daac` (Blocks 0-14: invalid...) `gsys_user0..2`, `gsys_material_ffl`) and begins with `0x1047dae8`; hence the KSys indexes 0-5 `gsys_user0..5`, 6 → `gsys_depth_shadow_quarter`, 7 → `gsys_depth_shadow_half`, 8 → `gsys_dynamic_reflection`, 9 → `gsys_sssss`The start of the sampler list is derived from the table neighborhood and aligned with PS anchors; a separate reader of this list is not traced. Index 0 source (Source: WEB )`gsys_user0`The output1 PS 140 is the object KSys+0x854 (`0x033f164c`It is created with the loading. `System/KSys/sky.skybin`), +0x670+4, with flags +0x88c bit2 and (bit5|bit6).Indices 8/9 array - textures of materials `preshading_shadow_clear`/`preshading_field` model `DeferredMain` (KSys+0xb70) found by name in the same update.**CPU: Pre-shading goals.**`GBUFFER_AllocatePreShadingTargets` (`0x03978418`) creates six targets on the label table `0x1047db9c`Diffuse (the only one with two layers) `FUN_03ac487c(...,2,...)`, or the outer surface , Specular (total surface GBuffer+0x2774), Shadow, Fog, Upscale, Expand (the latter only if you have GBuffer+0x2e48), each color slot is taken from a byte of the descriptor (+0x170). `gsys_light_prepass` (two-layer array, layer 1 reads G-buffer PS water), not installed.**CPU: bindings in the GBuffer Xlu aisle.**`GBUFFER_HandlePreShadingXluPassEvent` (`0x039ab208`), event 3, before `GBufferXlu(Invalidate)` trigger `GSYS_ReplaceViewSamplerTexture` (`0x0399c258`, table of samplers view + 0x10: `gsys_light_prepass` ← Goal 0 `PreShading(Diffuse)` (GBuffer+0x26cc, double-layer), `gsys_static_depth_shadow` ← Target 2 Shadow (+0x29cc) `gsys_normal_modify` ← Target 3 Fog (+0x2b4c) `gsys_projection1` ← Target 4 Upscale (+0x2ccc) `gsys_sssss` ← Expand (+0x2e4c) Target shifts – GBuffer + 0x26c8 array, step 0x180, texture by +4 (from `GBUFFER_AllocatePreShadingTargets`So, then `L` G-buffer PS water - layer 1 of the result of pre-shading an opaque scene, not a raw copy of the frame. Event 2 of the same handler highlights pre-shadying goals.**Id of material = flag Xlu | class (cache observation).**constants `n/255` in Cemu PS G-buffer: 4 (relief, etc.), 7 (folios), 8 and 10–14 (characters), 20,**22**(water and 15 PS) `uking_mat`Id 6 does not write any PS, although it is compared to the main material. `field_water`.Agrees with 22 = 16 | 6, 20 = 16 | 4, 24 = 16 | 8: bit 16 - Xlu, junior - class; separate masking code is not traced.** Final PS `field_water`.** The options of the `field_water` material (id 6, type 0) are the same as the programs 24–27 (Cemu: 24/27 → `2e2543216c04766d`, 25 → `07d4d8363600f2d4`, 26 → `9fbeb9714fd898d1`). Read in the GLSL program 24 (without native verification), bindings – by manifest and event 3:

```text
z = depth·(far−near)+near; P = position in view; N = 2·normal.xyz−1
albedo = saturate(1.07321·gbufferAlbedo − 0.000528) (inverse 0.93179x+0.000492)
up-uv = depth-aware selection for gather half-depth (PS6) and Upscale (PS7)
E = cube (rotating N via uf[6..8], LOD 3) - irradiance
R = reflected view corrected to the sphere |P|+200 around uf[3]
S = cube (rotation R, LOD 3−3·normal.w) - reflection
F = f + 0.02·(1−f) (f from angle and normal.w)
color = albedo·(sun·N·L·shadow + E·(1−F)) + S·F + solar glare + prepass1
out    = fog.rgb + fogT·color      (fog = Fog.rgb @ up-uv, fogT = Shadow.z)
```

`prepass₁` is a layer 1 `gsys_light_prepass` (Diffuse) in up-uv. Bit 0 albedo.a·255 switches a branch of glare. Bottom line for water: albedo ≈ 0.02 dark thickness gives little; turquoise remains a reflection of the sky `S·F` and `prepass₁`, where, hypothesized, writes output5 G-buffer water (`L·(1−a)`) and/or pre-shading water ( `environment[13/16/30]` environment light and `gsys_user0`). What outputs to which layers/targets go is not established.

**CPU: Target slots (initiation, matching RPX).** GBuffer is created in the `GSYS_CreateViewGBufferRecords` (`0x03a058a8`object 0x3150 on view, `GBUFFER_InitializeInstance` `0x0397625c`). `GBUFFER_InitializeTargetDescriptors` (`0x03976850`) specifies the descriptors (+0 internal agl format, +0x170 color slot, +0x171 second slot, +0x172 bit0 cleaning):

| G-buffer (`GBuffer+0x1260`) | format | sloth | second | | Pre-shading (`+0x1e10`) | format | sloth |
|---|---|---|---|---|---|---|---|
| Albedo | 0x1d | 1 | 2 | | Diffuse | 0x1a | 2 |
| Normal | 0x22 | 3 | 4 | | Specular | 0x1a | 3 |
| MaterialID | 1 | 0 | - (cleansed) | | Shadow | 0x1d | 0 |
| Emission | 0x1a | 5 | — | | Fog | 0x1a | 1 |
| Shadow | 10 | 7 | — | | Upscale | 1 | 4 |
| | | | | | Expand | 0x1d | 5 |

`GBUFFER_SetupTargetsForView` (`0x03976c08`) puts targets on slots and uses the GBuffer+0x19d0 surface for Emission, a scene color buffer, rather than a separate texture.

- Outputs 0/1/3/5 G-buffer PS water - id, albedo, normal and **buffer color**:
  `L·(1−a)` is written directly into the color of the frame as the “emission” of a water pixel.
- 0/1 pre-shading (PS 140) - targets **Shadow** and **Fog**:
  The "environmental light" from `environment[13/16/30]` and the `gsys_user0` sky is an in-scatter fog that the final `field_water` takes as `fog.rgb` and the transmission as `Shadow.z`.
- 2 pre-shading relief output (Diffuse, i.e. `gsys_light_prepass`)
  It depends on the albedo: the light prepass layer is lighting, not color.

**Mixing (FMAT render state, decoded).** agl-state (`FUN_030c0928`: polygon 0x280242, depth 0x36, color control 0xcc0100, target - blend control pair 0x25040504) shows layout: FMAT +0x14 - `CB_COLOR_CONTROL` (ROP `0xcc`, bits 8–15 – inclusion of blend by goals), +0x18 – target number, +0x1c – `CB_BLEND_CONTROL` (color: src 0-4, fn 5-7, dst 8-12; alpha: 16-20, 21-23, 24-28; bit 29 separate).

| Materials | color control | blend control | Meaning. |
|---|---|---|---|
| Main `DeferredMain` (`field_water`, `field_hybrid`, `chara_*`) | 0xcc0100 | 0x20010401 | target 0: `src·1 + dst·src.a` |
| `preshading_*`, `debug_simple` | 0xcc0000 | 0x20010504 | blend off |
| `TeraWater` `Translucent` (G-buffer water) | 0xcc0000 | 0x20010504 | blend off |

Enum GX2: 0 zero, 1 one, 4 src alpha, 5 inv src alpha; fn 0 - add. Overriding these states with a passcode is possible, but render info does not specify them.

**The result for the pixel of water.** PS. `field_water` `out.a = flag·s²`where `s = Shadow.z` (missing fog from pre-shading), flag - bit 0 of `albedo.a·255`G-buffer water writes `albedo.a = f32(1/255)`, so flag = 1.Taking into account the blend and the fact that G-buffer water without blend is recorded in the color buffer (Emission, slot 5) `L·(1−a)`:

```text
total = fog.rgb + s·C + s2·L·(1−a)
C = albedo·(sun + E·(1−f)) + S·F + sun glare + prepass1
f = (1 − saturate(−V·N′)) 5 · saturate(0.8 + shadow.x·shadow.w)
F    = f + 0.02·(1 − f)
```

`N′` is a normal slightly deflected to the sun (share of `(1−w)`, w = 0.5...1 in distance); S is a cube map in the direction of reflection corrected to the sphere of radius |P|+200, LOD `3−3·gloss`; E is a cube map according to normal, LOD 3.

**Native R700 ISA verification of PS 24 (`field_water`) and PS 140 (`preshading_field_water`) (Wii U JP v208, 2026-12-10).** Disassembling `uking_sys_v208/model001-program00024-ps.code` and `model001-program00140-ps.code` via `disassemble_gx2` settles the remaining ALU details:
- **Solar diffuse omits `N·L`:** groups 49.w, 57.y, 60.x, 61–62 compute `sun_diffuse = environment[5] · saturate(shadow.x·shadow.w + 0.25) · (1 − (1 − L·H)⁵)`, added directly to `E·(1 − f)` without `N·L` or `LightAnalyzer` scaling.
- **Main-light handoff ratio (`r = scene_material[2].w`):** groups 44–61 scale `L_scaled = −environment[4]·r` and `H_scaled = −normalize(V + L)·r`, so `L·H` scales by `r²`, `N·H` and `N·L` scale by `r`, and the GGX glint (`0.25 · F_LH / (k + N·V·(1−k)) · N·L · α² / ((N·H)²·(α²−1)+1)² / (k + N·L·(1−k))`, `α = saturate((1−gloss)² + 0.01)`) is multiplied by `scene_material[1].x · shadow.x·shadow.w · r⁴`.
- **`prepass1` and final fog blend:** group 42 samples `gsys_light_prepass` layer 1 (`t10, s10`), group 63 adds it to `S·F`, and groups 66–67 export `out.rgb = fog.rgb + s·C`, `out.a = flag·s²` (blend `src·1 + dst·src.a` over unfogged `L·(1−a)`).
- **Height-fog noise and `Shadow.w` in PS 140, plus rain variant PS 25:** group 91 (`SAMPLE_LZ R0.x, world.xz * 0.001, t0, s0`) matches PS 112/108 (`min_lod = 1`, `authored_height_fog_look`). Groups 12, 18–22, 99.t write `Shadow.w = saturate(mix(saturate(0.05·z − 3.5) + scene_material[3].y, 1, (1 − saturate(0.25·(cover − world.y)))³))` — omitting terrain PS 112's `+1.3 m` and normal/flag bias — and both PS 24 (group 45.z) and PS 25 (group 23.t) multiply `Shadow.x · Shadow.w`. Disassembling `model001-program00025-ps.code` (`PS 25` rain) confirms its only delta vs PS 24 is rain normal perturbation `n_rain = normalize(n0 − up·(up·n0)·1.6·rainfall·saturate(2·wetness − 1))` used for reflection and Fresnel/sun while keeping the unperturbed `n0` for the diffuse cubemap at LOD 3.

**E and S on GLSL program 24 (reread 2026-09-29).** PS textures - slots 1, 2, 4, 6, 7, 8 (cube), 10 (slots)`gsys_light_prepass`, layer 1), 11, 13; `LightAnalyzer` (`gsys_user4`) the programme does not read. `E = textureLod(cup, turn N, 3.0)` comes in only `albedo·(… + E·(1−f))` - without scale and saturation of the analyzer (at the relief - `field_ambient`). S: `V = P/|P|`, `r = V − 2(N·V)N`, `D = P − c` (`c` = u3), `b = r·D`, `t = −b + sqrt(b² − (|D|² − (|P|+200)²))`direction. `P + t·r − c`, normalized and rotated in rows `inverse(A)`module `r.y` Nope.

**Centre de la droit `environment[31]` (Ghidra, reading only).** Vector 31 - UBO `0x1f0`, custom payload KSys `+0x60` (payload with) `0x190`, see. [water](wiiu-water-variants.md#layout-and-ksys-extension)The writer -- `0x033ff8cc`, PPC `0x03400034..0x03400394`if the object `KSys+0x85c` jack-up `+0x348`, `+0x60 = M·(obj+0x1a0, 1)` (`0x03c6fdb4` - point on the matrix 3×4, M - record + 0x60 of the context view (copy of the camera matrix, `0x03b26d08`); otherwise, the constant from `.bss` `0x10549e0c` (filled in at launch, value not read) Object is 0x350 bytes, created in `0x03405f48` (`0x038c1f74`), updated `0x038c28e4`: `+0x194` - the transferred position, `+0x1a0` catch up with the position of the cube map buffer (`0x03a8a6f8`) with a share `+0x18c` (3.0 on restart, immediately) Reread 2026-10-01: at a share ≥ 1 `+0x1a0` := `+0x194` (transferred position), otherwise `+0x1a0` += (buffer position -) `+0x1a0`)·share; restart (bit 1) `+0x348` removed or bit 2 raised) puts buffer position = `+0x194` (`0x03a8a6dc`) and 3.0. So the center -- **cube-card**Wewer takes the cube map where the camera is.`cubemap.rs`), and takes center = camera; catch-up is not repeated. **Uniform of the Final `field_water` (native).** `tools/research/cemu_uniform_map.py` (total bypass of CF R700, tested on PS water - repeats published table 49/53) for program 24 gives 52 calls in 58 groups:

| Cemu | Block[vec4] | Meaning. |
|---|---|---|
| u0, u1, u2 | context[16], [14], [17] | far−near, near, `tan(fovy/2)` in .y |
| u3 | environment[31] | reflector |
| u4, u5, u9 | context[0], [1], [2] | A: (.y) = world vertical in view |
| u6, u7, u8 | context[13], [11], [12] | Inverse(A): Turning to the World for a Cube Card |
| u10, u13 | environment[4], [5] | direction and color of the main directional light |
| u11.w | scene_material[2].w | `uking_dynamic_base_light_change_ratio` |
| u12.x | scene_material[1].x | `uking_dynamic_cloud_ratio` |

Scene material names - from the layout of the block `uking_sys_scene_material` (u16 offset +1: 0x11 → vec4) `cloud_ratio·ratio⁴`].x, 0x2d → vec4[2]KSys writes them in setters `FUN_034088d4` (`cloud_ratio = saturate(1 − x)`and `FUN_03408770` (`base_light_change_ratio = 1 − x`The slope of the normal thus goes to the world vertical: `N′ = normalize(N − up·(N·up)·(1−w))`, `w = 0.5 + 0.5·saturate(25/(z·tan(fovy/2)))`N' in Fresnel and the sun, N in reflection and E. The glare of the sun is multiplied by `cloud_ratio·ratio⁴`Setter Challenges: KSys Mode Customization `0x03408b48` weather-like `FUN_036425b8` (PPC `0x03642b7c..0x03642ba0`) which conveys the weight of the state of heaven 1 ("Oblusive"), so that `cloud_ratio = 1 − cloud-weight`The object in the sky is storing its current state. `+0x184`target `+0x188` transition rate `+0x18c`Update. `0x03641c44`:

- at the end of the transition (`+0x18c ≥ 0.999`) the goal is state 0 in the weather
  `FUN_0366ad14` = 0 (`Bluesky`) or 8 (`BlueskyRain`), otherwise state 1, if the cloudiness of the world is `[+0x2120] > 0.2`.
- Exponential transition: `blend += (1−blend)·(1 − 0.99^Δ)`, step clamped in
  `[0.001Δ, 0.0025Δ]` (Δ - frame multiplier); in another mode ( `+0x624` flag), `0.9^Δ` and step exactly `0.01Δ`;
- state 2 puts `FUN_03641ab8` near the change of day (time angle)
  `FUN_03661b00` > 357.5 or ≤ 1.25), and also when the `'c'` symbol in the `+0x12a` of the current scene.

Weuer repeats this machine (`climate::SkyState`, 2026-09-29): the target is the weather `WeatherMgr+0x18`, the transition is the chase game.

**Cloud of the world `SkyMgr+0x2120`** (found 2026-09-30, Ghidra EU v208, read only) No direct records with offset 0x2120, because writes it `FUN_03655de8` (update of wind and clouds `SkyMgr`) through the `r28 = SkyMgr + 0x1cac` index with offset `+0x474` (`0x036567b8`, `0x036568dc`); designer puts 0 (`0x03654394`, via `+0x2104` + 0x1c).

- target - 1 if the weather the current climate wants (`FUN_03672890`)
  not `WeatherMgr+0x18`, not `Bluesky` (0) or `BlueskyRain` (8), otherwise 0;
- in weather conditions set to the world (`WorldMgr+0x649`  ⁇  0xff without `+0x64d`), or
  with `WorldMgr+0x53c` , the value is immediately set;
- Otherwise, the value goes to the goal in a step of no more than `0.0015·v·t` and no less.
  the fifth part of it (speed `1 − 0^t` = 1: the gap is less than a step closes immediately), where `v` - `TimeMgr+0xb0` (according to the layout of Switch - `_d0 = max(mTimeStep / DefaultTimeStep, 1)`, in the usual game 1), `t` - frame multiplier; with `WorldMgr+0x610`  ⁇  -1 step `0.01·v·t`. From 0 to 1 - 667 frames (≈ 22 s), threshold 0.2 - after 134 frames (≈ 4.5 s).

Readers: `SKY_UpdateWeatherStateBlend` (threshold 0.2), `FUN_03657fac` (share of weather `+0x215c…+0x2170` × cloudiness → `+0x2174` → KSys `FUN_03408948`), `FUN_03666714` lightning (thunderstorm with clouds ≥ 0.99), clouds `FUN_0365867c`, `FUN_0365ad1c`. Weuer repeats it from 2026-09-30 (`climate::Weather::cloudiness`): the sky in bad weather becomes cloudy only after clouds pass 0.2; in `--weather` - immediately.

**What is it? `L`.** During the G-buffer Xlu `gsys_light_prepass` target `PreShading(Diffuse)` (Two-layered; with active) `agl::lght::LightPrePass` - his buffer `LIGHTPREPASS_CreateViewLightBuffer` `0x03af3f74`where the two-layer version has two render target slices 0 and 1. `GBUFFER_AllocatePreShadingTargets` goal `PreShading(Specular)` is built on the surface of GBuffer+0x2774 inside the Diffuse record, the slice is the last layer (the slice is the slicing).`FUN_03a7e48c` It gives you the number of layers. **Layer 1 Diffuse = Specular target**which pre-shading writes with output 3; this output is in PS 108 (`preshading_field_leaf`; relief - PS 112, [table](wiiu-character-shading.md#materials-deferredmain--programs)) It depends on the albedo, the emission, the normal, the cube map and the shadows -- it's a shaded color, not light. `L` This is consistent with the sand being seen through shallow water. Untested: bitwise equivalence of this color to the bottom color (fog, local sources), exit parsing 3 PS 108.

`FUN_0399d74c` transfers the FMAT render state to the gsys state as is (includes blend on targets from `CB_COLOR_CONTROL`, one `CB_BLEND_CONTROL` on all 8 targets), so that the G-buffer water writes without mixing; `prepass₁` in the final `field_water` is the same layer 1 in the pixel of water.

Not established: formula 3 pre-shading relief (exact color `L`), input setter `base_light_change_ratio`, meaning `Shadow.w`, formula pre-shading water fog (`environment[13/16/30]`, `gsys_user0`), contents of the cube map `gsys_cube_map` (partially - below).

## Cube map gsys: models around the camera (Ghidra EU v208)

Restored (static parsing, not executed; Ghidra `U-King.rpx` EU v208, dump v208): gsys draws a cube map of the **sam - relief, models and sky** around the camera.

**Edge.** `FUN_03a22ed4(obj, ctx, face)`colback `obj+0xaa4` (vtable +0xc, phase 0), passageway `Model(CubeMap/Opa+AlphaMask)` (mask appearance) `1 << face`, drawing flags 0x80), colback (phase 1), `FUN_03a8c63c(obj+0x28c, …)` face-matrix, passage `Model(CubeMap/Xlu)`, `FUN_03a8ef04` (face count; sixth, filtering) The 0x80 flag goes into rendering state.`FUN_0399be9c` → `FUN_0399a198`) and not in the selection of models.

**Kolback is the sky and clouds of KSys.** KSys in the "Main" scene (`FUN_03405f48`) configures the cube map object (`gsys+0x3f4c`designer `FUN_03a223c0`, 0xb54 bytes: `+0xaa4` = delegate `KSys+0x8ec` methodically `FUN_0340b6cc` (`0x0340b6cc`, from the KSys designer `FUN_034051f0`), `+0xc` near = 0.1, `+0x10` far = 300.0 (`0x1046f474`), `+9` = 1, `+7` = 8. `FUN_0340b6cc` It only works in phase 1 (after opaque models): with sky flags `+0x88c` bit 2 and bit 5 draws the dome `SKY_DrawPostfxSkyDome` (same) `sky_postfx_sky`as in the frame, otherwise - the hemisphere `hemi_to_env` (`FUN_03402a1c`: `cColorSky`/`cColorGrd` from `KSys+0xb0`radius `−0.95·far`If there is a cloud, then the clouds are cloudy.`AGL_WriteCloudLayerUniforms`, `FUN_03a5b498`The relief of the colback doesn't paint.

**What models.** Render info material `gsys_cube_map` sort out `FUN_0399d74c` c bitmask passage (key table) `0x1047d9c0`: 0 `gsys_dynamic_depth_shadow`, 1 `_only`, 2 `gsys_static_depth_shadow`, 3 `_only`, **4 `gsys_cube_map`**, 5 `gsys_cube_map_only`6 and beyond. `dynamic_reflection`, `multi_filter`In the aisle of the cube map, the model falls on the unit flag. `+0x16` bit 4`FUN_039e6ca4`) and the selection of shapes on 6 facet planes (`FUN_03a22990`); that the unit flag is a bit of 4 materials, not traced. `material_census` (v208, `_a0`): `gsys_cube_map` = 1 for 12,748 materials = 0 for 6,426 (`_only` Normal forest trees do not (= 1 in 11).`Obj_TreeBroadleaf_A_L`/`_LL` 37 other materials and `Obj_TreeBroadleaf_A` Link, bogoblin, sword - 0; lava - 1; from trees = 1 rare ()`Obj_TreeBaobab_A`, `Obj_TreeGiant_A`Palm trees, dead. **relief** -Yes. `Terrain.sbfres` (update `TitleBG.pack`) `TeraTerrain` `OpaqueNear/Middle/Far` and `TeraRoute` — 1; `TeraTerrain` `Translucent`/`ZOnly`, `TeraGrass`, `TeraFlower`, `TeraTree`, `TeraWater`, `Horizon` — 0.

**How shaded.** Ugh `uking_terrain` (Model 0) There are separate programs. `gsys_assign_cubemap` (12 out of 72; e.g. 12 and 66): they read only the textures of the relief, `gsys_user4` (table) `LightAnalyzer`and `_a0`/`_s0`but **not** `gsys_depth_shadow_cascade` neither `gsys_cube_map` conventionally `gsys_assign_material` - both); the same thing `uking_terrain_route`Ugh. `uking_mat` significance `gsys_assign_cubemap` No, how objects are drawn in the face, and whether they have shadows, is not established. `reference/visual-formulas/ shader-archives/*/manifest.txt`.

**Personnel.** `FUN_03a23190` is `FUN_039d6d98`) draws for challenge `obj+8` facet `obj+6`The seventh step is filtration. `FUN_03a8e7f4(obj+0x930)`centre `obj+0x604..0x60c` ← `+0x40..0x48` camera object (render info) `+0x208`, `FUN_03ae4aa0`A new cycle (`FUN_03a226e8`When the card is not assigned, the card is `+8 = +9`, `+6 = 0`: `+9 = 1` from KSys. **face-to-face**, six frames per cube and a frame per filter.

**Filtration.** `FUN_03a8e7f4` builds levels one by one: `i` level (`FUN_03a86768`) - Gaussian blur with the number of references `⌊p₂₂₄ + (i·p₂₂₈)^p₂₂c⌋` (`powf` `FUN_0421067c`), the fraction of blur `min(1, i·p₂₃₀)`. KSys sets the environment object (`FUN_039d3c68`) `+0x224` = 2.0, `+0x228` = 0.7, `+0x22c` = 2.0, `+0x220` = 4:2, 3, 6, 9, 14 references at levels 1-5. That it is the same object, from the displacement.

Not established: face size (config gsys `+0xcc4`, filled with a list of parameters `FUN_039b4a64`, the value is not read), target format (`+0x1154` chooses 0x1a instead of 0x33/0x2b), core `FUN_03a86768`, as objects are shaded in the face, `amp` sky dome in the face (`+0x140`, `+0x144` of the face matrix), binding of this object as `gsys_cube_map` in PS 32/112.

**viewer** (`crates/the original renderer/src/cubemap.rs`, with a dump): six chambers of faces on its layer of drawing (relief, objects with a `gsys_cube_map`, dome of sky and clouds), one face per frame from the camera position, near 0.1 and far 300 m; faces are copied into a cube, levels build a Bevy filter`GeneratedEnvironmentMapLight`) instead of the Gaussian chain; the light of the faces is a copy of the sun and moon without shadows. RENDER-004 (archived reference)The choice of shadows. CUBEMAP-001 (archived reference).

### Live face refresh across consecutive Wii U frames

Nine stock JP v208 frames were captured with Cemu 1.26.2f Vulkan
and zero graphics packs. The RenderDoc 1.38 Target Control requests
returned three consecutive frame numbers for each input condition.
The three input conditions were recorded at different world positions.

Find the cubemap at terrain composition PS8. In all nine captures
it is the 64×64 R11G11B10F resource with four mips and six faces
(`tex_3d1ee800_fmt0816`). Inspect draw attachment slices and the
destination subresources on copies. The observed sequence is:

| Input condition | Frames | Mip 0 faces written in frame order |
| --- | --- | --- |
| Character and camera stationary | 85916–85918 | (2,3) → (4,5) → (0,1) |
| Right stick only | 97432–97434 | (0,1) → (2,3) → (4,5) |
| Left stick only | 100801–100803 | (2,3) → (4,5) → (0,1) |

Every frame issued six copies into mips 1–3 of its two faces before
the terrain composition read. In the stationary sequence, SHA-256
of all 24 face/mip subresources at composition is identical to the
next frame's initial state at both boundaries. Some writes reproduce
the same bytes. Count the writes independently of content changes.
The render-to-mip-0 source cube observed at frame 85917 renders
face 0. At frame 85918, it renders face 1. It has a separate schedule
from the terrain reader's two-face update. At frame 85917 a further
cube receives six mip-3 copies, one per face.

Read `environment[31]` in the field Expand context and apply
`environment[43..45]` to recover the corresponding center in world
space. This vector is used by the water parallax correction. In the
stationary triplet, the view vectors and reconstructed center are
constant. During the right-stick triplet, the camera changes its
orientation and position, while that reconstructed center moves
less than 2 mm. Across the left-stick triplet, the camera translates
about 6 cm with the direction vector unchanged, and the center moves
less than 0.1 mm. The center differs between the three locations.

These samples establish an ongoing partial update and persistence
across frames in this view. Keep the raw captures and per-subresource
hashes local.

### Live geometry capture camera

The JP v208 sequences above, an additional snowy-night capture, and a
three-frame Target Control follow-up contain nine frames with indexed
geometry draws into a separate 64×64 R11G11B10F cubemap at mip 0. Disassemble
the Cemu-translated vertex shader of frame 85917 E269 and read the
live vertex constant buffer at the bound descriptor offset. The shader
uses remapped vec4s 2–4 for model-to-world, 5–7 for world-to-face-view,
and 8–11 for face-view-to-clip. Its Vulkan output also remaps clip
depth with `z = (z + w) / 2`. Remapped offsets can change with the
material variant. For instance, E295 in the same frame uses 7–9 and
10–13 for the latter two transforms.

For a view matrix with rows `[R | t]`, solve `R C = -t` for the
world position `C`. The forward direction is the negative third
rotation row. Compare `C` with the independently reconstructed
water parallax center, `environment[43..45] × environment[31]`
from Field Expand in the same capture.

| Capture frame | Representative draw | Geometry color attachment | Face | View forward | Geometry origin (world XYZ, m) | Distance to water center (mm) |
| --- | ---: | --- | ---: | --- | --- | ---: |
| 85917 | E269 | `tex_3ce3d800_fmt0816` | 0 | +X | (3186.064399, 302.838464, −1651.254469) | 0.400 |
| 85918 | E280 | `tex_3ce3d800_fmt0816` | 1 | −X | (3186.064399, 302.838464, −1651.254469) | 0.400 |
| 97432 | E313 | `tex_3ce62000_fmt0816` | 5 | +Z | (3045.106808, 349.579408, −1525.307220) | 7.392 |
| 100801 | E295 | `tex_3ce62000_fmt0816` | 4 | −Z | (3030.518184, 355.656985, −1516.532683) | 0.614 |
| 100802 | E261 | `tex_3ce62000_fmt0816` | 5 | +Z | (3030.518184, 355.656985, −1516.532683) | 0.597 |
| 123839 (snowy night) | E264 | `tex_3ce62000_fmt0816` | 2 | +Y | (−3587.550965, 438.510616, −3008.733692) | 0.519 |
| 133790 | E252 | `tex_3ce3d800_fmt0816` | 3 | −Y | (−3677.659130, 252.102966, −2803.402845) | 0.046 |
| 133791 | E323 | `tex_3ce3d800_fmt0816` | 4 | −Z | (−3677.659130, 252.102966, −2803.402755) | 0.118 |
| 133792 | E280 | `tex_3ce3d800_fmt0816` | 5 | +Z | (−3677.659130, 252.102966, −2803.402755) | 0.118 |

The matching rows recur exactly across 112 sampled shader and frame
pairs in the table, counted once per shader per frame.
Stationary faces 0 and 1 share a capture position. Movement faces 4
and 5 also share a position while the main camera translates. The
capture and parallax centers agree to within 7.4 mm in these nine
frames. The turning frame resolves a nonzero difference between the
two centers. Its cause and the timing of their recentering over a
longer displacement remain open. All six face directions are now
covered. In the new consecutive captures, the raw geometry writes
advance 3 → 4 → 5 while the terrain refresh advances (0,1) → (2,3)
→ (4,5). This captures both schedules against the same raw
attachment, `tex_3ce3d800_fmt0816`, in one sequence.

The sampled projection rows read as a centered 90° square projection.
Their depth terms are approximately `z_clip = −1.00001991 z_view −
0.20000198`, `w_clip = −z_view` before Cemu's Vulkan remap. They
encode a near plane near 0.1 m and a far plane of order 10 km. The
static EU v208 trace above records a 300 m configuration value.
The relationship between that value, this live projection and CPU
draw eligibility has yet to be established.

### CPU reference point for the geometry cube

The local JP v208 RPX links the cube to a per-view camera focus
reference. At `0x03407484–0x03407488`, KSys constructs the reference
wrapper and stores it at `+0x434`. The record array starts at
wrapper `+8` and has stride `0x78`. In its update at
`0x038a83b8`, the default-camera branch reads the LookAtCamera
at `0x03191b70`, measures its eye-to-target distance with
`0x03c6fcf0`, copies and inverts the view matrix, and applies
the local translation `(0,0,-distance)`. Stores at
`0x038a8650/58/60` write the resulting world position to
record `+0x60/+0x64/+0x68`. An alternate camera and override modes
have separate branches.

KSys loads this reference at `0x033ff5f0–0x033ff610`, adds its
configured Y offset (constructor default zero), and can raise
Y to the ground-height query result plus 0.5 m when the conditional
query succeeds. XZ is passed to sky occlusion separately. The cube
update at `0x033ff780` consumes the XYZ before the downstream cube
capture and parallax stages. Its reset path writes the reference
to both buffers and starts the parallax weight at 3.0. The
parallax step uses the submitted reference directly for weight
at least 1 and otherwise interpolates toward a buffer position.
These are distinct from the face-refresh blend weight of 0.2.

| Native cube capture | Main-camera focus distance from XZ (m) | Residual versus focus XYZ (m) |
| --- | ---: | --- |
| Tarrey 4188 | 5.912105 | (−.000025, −.000004, +.000016) |
| Hillside 78333 | 4.341401 | (−.000001, −.000038, −.000003) |
| Snow 133790 | 6.974464 | (+.000006, +.773328, +.000010) |

These distances are reconstructed from the capture matrices and
known view angles. The first two give the live cubemap origins
within 0.04 mm on each axis. The snow origin has a distinct Y
residual. The four central samples of its downward D32 face are
2.300–2.343 m below the cube, so clamping to the rendered geometry
plus 0.5 m does not explain this difference. The collision/query
surface, alternate reference selection and capture epoch still
need a discriminating check. Use `--cube-focus-distance` for
camera-forward reconstruction and retain the measured fixed
snow origin while evaluating the terrain producer. The switch
follows the renderer camera continuously; native cycle and
restart behavior remain separate work.

Recheck the local RPX landmarks with
[`verify_cube_origin_rpx.py`](../../tools/research/verify_cube_origin_rpx.py).
The static formula does not establish which alternate branch is
active on every moving or overridden camera.

### Live filter targets and terrain binding

Two filter paths are visible in frames 97433 and 100803. Read bind
point PS0 at the filter draws, then follow each copy to its destination
mip and inspect PS8 at terrain composition.

| Stage in frame 100803 | Source | Destination |
| --- | --- | --- |
| E1474 mip-0 draw | `tex_3ce3d800_fmt0816` | `tex_3d1ee800_fmt0816`, 64×64 |
| E1487, E1500, E1513 mip draws | `tex_3ce3d800_fmt0816` | 32×32, 16×16 and 8×8 temporary targets |
| E7971–7991 copies | The three temporary targets | Faces 0 and 1, mips 1–3 of `tex_3d1ee800_fmt0816` |
| E338–438 staging draws | `tex_3ce62000_fmt0816` | Separate 64×64 staging cube |
| E446–1389 staging filters and copies | Separate intermediate targets | Mips 1–3 of `tex_3ce62000_fmt0816`, six faces per copy batch |

The terrain PS8 path reads the first destination. The eight draws
in the terrain refresh of frame 100803 share one pixel shader. Each
draw issues one explicit-LOD cubemap lookup per fragment. The bound
LOD values are 0, 1, 2 and 3 for the four output sizes. All eight draws
use additive blending with constant alpha and inverse constant alpha.
The bound alpha is 0.2 in the sampled draws of frames 85917, 97433 and
100803, giving `0.2 × sample + 0.8 × destination` before target
quantization. In frames 85917, 97433 and 100803, all 18 pre-draw
temporary face/mip subresources are byte-identical to the matching
prior published subresource. None is zero-filled. No earlier write
to that destination slice was observed within those captures. All
six temporary writes in 85917 change their texels, while the six in
each of the other frames reproduce them. This establishes that the
two-face refresh blends with the prior published texels at every
mip during steady state. Cold initialization and long-distance
recentering are still open. The check is reproducible with
[`trace_cubemap_refresh_destination.py`](../../tools/research/trace_cubemap_refresh_destination.py).

The second cubemap also receives raw geometry draws, including faces 4 and 5
in frames 100801 and 100802, then runs the six-face filter batches
in 100803. The same ordering is visible across frames 97432 and
97433. Keep the two-face terrain refresh and the six-face mip
filter batch distinct. Selection or exchange of the raw cubemap
roles across full cycles still needs a longer trace.

For frame 100803, the staging face-0 filter writes at E446 and
E555 for mip 1, E642/E798/E906 for mip 2, and
E1016/E1101/E1186/E1271/E1356/E1441 for mip 3 before E1474.
The first pass of each level reduces the cube from the
previous dimension. The later passes bind a single-mip source
at the new dimension. The common fragment shader
(`e9222ec4e224f451`) issues four explicit cubemap samples with
weights `(25,7,25,7)/64`. The vertex shader supplies candidate
directions. The fragment shader rotates them with a quaternion
derived from two interpolated directions before sampling.
The terrain refresh has its own single-lookup shader and blend.
Use the sampled directions and packed render targets to validate
the staging filter before changing the independent publisher.

DebugPixel on all six faces of the first reduction verifies the
pre-rotation axis along the face's positive image V tangent. The
four angular offsets are `(0.6, 2.1428, −0.6, −2.1428) × π/(2N)`,
where `N` is the input face width. The shortest-arc quaternion
rotates that footprint from the face axis to the normalized
destination pixel direction. The captured constants contain both
angular multipliers. Inverse rotation of three points per face
recovers the predicted offsets. A CPU replay of the first
64→32 step on the actual source gives linear RGB MAE
`(0.00112, 0.00147, 0.00138)` across all 6,144 output texels.

### Temporal cubemap publication in the independent renderer

`--temporal-cubemap` enables an experimental GPU publisher after the
Bevy environment filter and before CubeMean. The pass loads the
history attachment for each selected face and mip, reads a separate
filtered source, then blends at a constant 20% source weight.
Consumers retain a stable cubemap handle. The existing one-face
geometry capture and Bevy six-face GGX filter supply the source.
The experimental texture is 256² RGBA16F with nine mips, so its
dimensions, mip generation and warmup differ from the measured Wii U
terrain cubemap. History starts at zero and accumulates after the first
usable filter result.

### R11G11B10_FLOAT storage and history

The JP v208 captures 133790, 133791 and 133792 update consecutive
face pairs (0/1, 2/3, 4/5). For each face the publication draws read
the staging cube `tex_3ce62000_fmt0816` at 64², 32², 16² and 8².
The temporary attachment begins with the previous published mip and
its final bytes match the copy to the consumer cube. Frame 133792
writes face 5 at E965/E978/E991/E1004.

The first native angular reduction is a separate test of storage
precision. With the original 64² input and the four measured angular
taps, 5,267 of 5,376 interior 32² RGB texels match after truncation to
`R11G11B10_FLOAT`. Round-to-nearest matches 744. The packed unsigned
format has six stored fraction bits for R/G and five for B. Applying
truncation at each angular pass lowers blue MAE for the final 8²
staging input from 0.03617 to 0.01556 across the five usable faces in the
consecutive snow sequence. This CPU reconstruction uses a stitched
input cube assembled from three frames and approximates seam sampling.

Define `Q_down` as quantization toward zero to the unsigned packed
format. In linear RGB, the observed publication recurrence is

```text
published_next = Q_down(0.8 * published_previous + 0.2 * staging)
```

It reproduces all 32,576 readable RGB texels exactly, across
23 face/mip subresources. The local security scanner prevented reading
the remaining 64 texels for 133791 face 3 at 8², so that subresource
was excluded. In 133792 the write to the face-5 8² level leaves the
old value in all 64 texels. Every mixture remains in its prior
quantization bin. A fixed source can therefore retain different
steady values depending on the initial history. These captures begin
after the environment has warmed up, so they establish the update
rule and leave the original cold-start seed open.

### Angular filter in the independent renderer

`--native-cubemap-filter` is a second temporal publication mode.
It seeds a 64² staging cube from the renderer's live 256² raw
faces, then runs the measured four-direction filter in two
RGBA16F staging banks. Each stage stores RGB truncated to the
precision of `R11G11B10_FLOAT`, using exactly representable
half-float values for storage. Twelve compute dispatches cover the
64² seed plus the 2/3/6 passes for 32²/16²/8². Each dispatch
writes six layers. The published cube receives these four levels
as mips 2–5, which are the levels addressed by `cube_at` for
logical LOD 0–3. The other five levels come from the Bevy
filter. The publisher starts after the first complete staging
update and uses the existing two-face temporal blend with a
`Rg11b10Ufloat` history texture. The Bevy-only
`--temporal-cubemap` path retains RGBA16F.

The initial FP16 133790 Vulkan readback verifies the 12 dispatches and
eight staging inputs for two faces across the four published
levels. At 8² the GPU versus CPU linear RGB MAE is
`(0.00080, 0.00092, 0.00095)` on the same live raw cube.
The CPU calculation approximates cubemap seam interpolation
and applies half-float rounding at each pass. The runtime
uses the shader's filterable cube sampler.

After switching to the packed history attachment, a second Vulkan
capture again records 12 staging dispatches and 18 publication draws.
All 10,880 checked RGB texels from two faces at mips 2–5 match
`Q_down(0.8 * previous + 0.2 * source)` in the live viewer.
Round-to-nearest matches 5,792 of those texels. The checked machine
is the Vulkan research host. Other devices and APIs need their own
readback before assuming identical conversion at the attachment.
[Paired snow images and scores](wiiu-fixed-camera-baselines.md#paired-snow-control-for-packed-cubemap-precision)
cover the visual effect under the current registration.

In a Tarrey Town fixed-camera GPU capture with terrain deferred
shading, the publisher issues 18 draws for faces 4 and 5. All 36
unselected subresources remain byte-identical. CubeMean reads the
published image at E8673. The settled stock output changes no stored
components in this frame, so the replay replaces the producer shader
with constant RGBA `(4, 2, 1, 1)`. It changes 524,257 out of 699,048
checked components. Every checked component agrees with the 20/80
blend within FP16 tolerance, and removing the replacement restores
all six faces bitwise. See
[`validate_temporal_cubemap.py`](../../tools/research/validate_temporal_cubemap.py).
This validates steady-state publication in one renderer capture.
Motion, native coarse mips, and cross-scene color still need tests.
RenderDoc's Vulkan Event GPU Duration counters sum to about 41 µs
over the 18 draw events in this replay. This count covers the selected
draw events only. Render-pass overhead, source filtering, CPU cost and
device-specific frame cost need separate measurements.

## Pre-shading fog (PS 140, read in Cemu GLSL)

Cemu `59cba7eb9a9c1df6` (programs 140/142/143). Blocks: `uf_blockPS1` - context, `uf_blockPS6` - environment, `uf_blockPS10` - 4 vec4 (scene material or material; not matched). The same constants (2/π, −0.85, 25, 0.001, 0.005, 2.5) are in the PS sheets 108 (`fb2e18ae56397ca7`) and characters 104, so this is the **general fog of the** scene, not just water. Native-check was not done.

```text
z = linear depth, P = beam·z in view, d = |P|, V = P/d
W   = inverse(B)·P  (environment[43..45]), up = (ctx0.y, ctx1.y, ctx2.y)
u2 = gsys user2(uv screen), w = 1 − 0.85·u2.y
A   = e27.z·(1 − (1 − tA)^e27.x)·w,             tA = sat(z·e26.x − e26.y)
B   = e30.w·(1 − (1 − tB)^e29.x)·(1 − e29.w·sat(V·up)^e29.z)·w,
                                                tB = sat(z·e28.x − e28.y)
H   = sat((e52.x − y′)·e15.x + e14.w)·e13.w·w,   y′ = W.y + 25·(2·tex0(W.xz·0.001).x − 1)
D   = u2.y·e16.w·sat(z·e18.x + e17.w)^e18.y
T   = (1 − A)(1 − B)
Fog.rgb  = e30.rgb·B + LUT·m·A·(1 − B) + e13.rgb·H·T + e16.rgb·D·T·(1 − H)
Shadow.z = T·(1 − H)·(1 − D)
LUT = gsys user0(u, v): c = lerp(cos azimuth(V, L), V·L, 1 − tA), L = e4,
      u = 1 − (2/π)·acos(0.5 − 0.5·min(c, 0.99)),
      v = 0.5 + 0.5·((1 − e27.w)·(1 − tA)^e27.y + e27.w)
m   = lerp(0.1k + (1 − 0.1k)·sat(0.005z − 1.8), 1, sat(u2.x)),
      k = sat(2.5·(Sem2.w − 0.3)) (Sem2.w - VS variation, not read)
```

`acos` polynomial `√(1−x)·(1.5707 − 0.2121x + 0.0746x² − 0.0187x³)`Azimuth is considered in view space by the components of x/z beam and `e4`Conclusion (not verified): VS programs are read `gsys_user4` (above) at VS 112 `Sem2.w` - his tex 0 `.x` ([field](wiiu-field-shading.md#ps-112-pre-shading-relief)); which texel takes VS 140 for `k`Shadow.x is a cloud shadow. `gsys_projection0` × (baked shadow) `gsys_dynamic_reflection`4  ⁇  cascades), Shadow.w - shading from top to bottom `gsys_depth_shadow_quarter` (`e39`), Shadow.y = 0.

**CPU source of parameters (writer `0x033ff8cc`, matching Wii U).** Local buffer `pfVar15[k]` = environment[25 + k/4] (`[37]` - custom+0xc0). The object of the sky KSys+0x854 (`sky.skybin`) emits fogs through `FUN_033f7aec` / `FUN_033f7b6c` / `FUN_033f7c44`. Its fields are bksky parameters with 0x10 step, the order of registration in the `0x033f164c` constructor ( `0x102bf514…0x102bf1cc` lines):

| Field. | Parameter bksky | In the environment |
|---|---|---|
| +0x770, +0x780 | `scatter_fog_near`, `_far` | e26 = (1/(far−near), near/(far−near)) |
| +0x790 | `scatter_fog_density` (≥0) | e27.z |
| +0x7a0 | `scatter_fog_atten` (≥0) | e27.x |
| +0x7b0 | `scatter_fog_horz` (≥0) | e27.y |
| +0x7c0, +0x7d0 | `adhoc_fog_near`, `_far` | e28 |
| +0x7e0 | `adhoc_fog_atten_grd` (≥0) | e29.x |
| +0x7f0 | `adhoc_fog_atten_sky` (≥0.5, omitted 0.5) | e29.z |
| +0x800 | `adhoc_fog_atten_minscale_sky` (default 0.5) | e29.w = 1 − sat(·) |
| +0x810 | `adhoc_fog_color` (rgba) | e30 |

e27.w is the field +0xd68 of the current LUT sky record (+0x670): horizon cosine −√(1 − (6360/r)2), r = 6360 + Y of the camera/1000 km`SKY_BakeInscatterLut`, [LUTE](wiiu-sky-resources.md#cpu-chain--lut-of-the-sky-matching-wii-u-2026-09-28)) No active sky table (flags +0x88c bit2 and bit6, like y `gsys_user0`) the writer puts e27.z = 0 and e30.w = 0: fogs A and B are off. Scatter fog on the fly only specifies `SKY_SetScatterFogParams` (`0x033f7b2c`) from the weather update `ENV_UpdateWeatherPalettes` (`0x036425b8`) Checked by call code: near / atten / horz - mixture of palettes (division × state of the sky, `ENV_BilerpPaletteSetValues`), to which the palette of fields (0) are added `CalcSfParamNear` / `CalcSfParamAttenuation` climate (+0x29c, +0x2ac, mixture of two climates); far and density - static `+0x6c`, `+0x7c`; then a mixture of the two climates `+0x198`. **There are no other weather multipliers of scatter fog.**: weather only enters through the weight of an overcast set. `StageType` 4 (Dungeon-Monsters): Add-ons `Remains_N` (`SfParam_near`, `_attenuation`).

**Contribution of the H-layer to rain (formula score, not frame).** For the camera. `weather/fieldcam_*` (Y = 134, `tools/style_cams.txt`) and the overcast palette (Start -20, End 400) H = sat((134 − y′ + 20)/420)·humidity/100. The ground 30 to 50 m below the chamber gives ≤ 0.17· moisture so that H reaches 0.5 at a humidity of 100 you need ≥ 190 m of drop. The thick light rain range H does not explain; it is given by the layer A with the color LUT, which in the rain becomes gray-turquoise (`SkySunColor` cloud palette `FeatureColor` e52.x = min(Y cameras, 250) (`pfVar15[0x4f]` - the transfer of line 1 inverse(B)), e53.z/w - the beginning of attenuation of cascades.

`uf_blockPS10` - `gsys_scene_material` (manifesto layout): [1].y `depth_shadow_off`, [1].z `proj_shadow_off`, [2].z `world_shadow_off`, [2].w `base_light_change_ratio` ( `e4` multiplier in L), [3].y `skyocclusion_off`, [3].z `depth_shadow_scale`.

**`gsys_user2` The mask of the “internal” space.** `FUN_034030c4` target `inner_mask`: cleaning in (1,1,1,1), Inner Mask Sub/Add models, then pass `FUN_038bfeb0` The final mask of the KSys-record +0x254If there are models, but the layer is empty, it's copied. `Black2D` (+0x1c table `agl::utl::PrimitiveTexture`, `FUN_03adda44`name-by-name `0x1047ebd0`If the mask conditions are not met at all, the slot is empty and `KSYS_BindUserTextureSampler` substitute0x30 = **`White2D`** (0xffffffffConsensus reading (interpretation): u2 = 1 inside, 0 outside; outside w = 1 and D = 0, inside the outer fogs ×0.15 and working D; scenes without a mask (probably a sanctuary) entirely "inside" Polarity after `FUN_038bfeb0` untested.

**Ad hoc fog (B).** `SKY_SetAdhocFogParams` (`0x033f7bd8`) Weather update: color, power, Start/End - object `fog_scatter` (KSys+0xa4: +0xe8…+0xf4, +0xb8, +0xc8), which the palettes re-record `FogColor/FogStart/FogEnd` (rgb palette is the same as `baglenv`); `atten_grd`/`atten_sky` - palette +0x10c/+0x11c, `minscale_sky` Force (alpha) = 0.3. `fog_scatter`) in sets of field: moisture/100, not `FogColor.a`So in field B. **always on**when the air is moist (corrected 2026-09-28: before `FogColor.a` = 0 was thought to be off in clear weather; the same fog on the dome [sky_postfx_sky](wiiu-sky-resources.md#sky-dome-sky-postfx-sky-options-8-and-12-matching-wii-u-2026-09-28)) Scatter fog palette fields: +0xdc near (+ `CalcSfParamNear`), +0xec atten (+ `CalcSfParamAttenuation`), +0xfc horz; far and density are static (`SfParam_far` = 30000, 0.85).

**LUT (`gsys_user0`) is the sky table (interpretation).** This is the texture of the LUT of the sky object (+0x670+4), from which the sky itself is drawn.`sky_postfx_sky`: u is the angle to the sun, v = 0.5 + 0.5·y look). PS 140 takes it at v = 0.5 + 0.5·y, where y = (1 − e27.w)·(1 − tA)^horz + e27.w: the color of the fog is the sky at a height that drops with a depth from the zenith to e27.w. u in PS 140 is nonlinear (option − tA) `BAKED_SUNVIEW_NON_LINEAR`).

**In the vuere (2026-09-28).** `apply_haze` (`look.wgsl`, all surfaces) performs A: `colour·(1 − A) + colour_fog·m·A`, A and m - as above, parameters - the viewer palette (near, atten, climatic displacement) and static far/density, k = 0. `sky_lut.rs` It's baked on PS 413. `read_look_at` (`look.wgsl`) takes the formula above (u, v, e27.w; LUT - lines 65-320 of texture look), brightness - fit SKY-LUT-001 (archived reference)Azimuth on Cemu GLSL: `R9i.y = (Vx·Lx + Vz·Lz)/(√(1−Vy²)·√(1−Ly²))`, `R11i.w = V·L`, L = e4 × `base_light_change_ratio`; c = lerp(`R9i.y`, `R11i.w`, 1 − tA), u — `textureUnitPS10` (xyz. ν pastries = −c, so that e4 is directed from the light (output by peak Mi; interpretation). Without dump - the previous fit of haze (`fog.rs`, choice A in FOG-COLOR-001. High H is executed (`look.wgsl`Texels 12-13: The same color `fog_scatter`what B has`FogColor` × fog multiplier in units of LUT, 2026-09-29; without LUT - fitting `FOG_PER_LUX`), force - moisture `Moisture` (`fog.rs`: hour throw - hash instead `sead::Random`morning shift, `AddMoisture` weather-bound `TempMgr`, smoothing out), with noise of heights `cloud_noise` (Lines 1–64 of the texture look, `read_look_at`, bilinearly with replay; game sampler mode untested. B executed (2026-09-28): `apply_haze`Texels 16-19 (`SkyDome::surface_texels`, `fog.rs`), only with LUT, as in the game; power and atten sky - palette sets like the game (below), near/far - `FogStart`/`FogEnd` Not executed: D (only inside), s2 for `L` Water (viewer takes the already foggy color for water) Weather thickening - the old fit (atten / thickening), in game - weather palettes.

LUT and e27.w baking are restored ([ chain LUT](wiiu-sky-resources.md#cpu-chain--lut-of-the-sky-matching-wii-u-2026-09-28)) and executed in the viewer (see above). Not established: `gsys_user4` (k), polarity of the final `inner_mask`, the connection of the LUT recording with `gsys_user0` at the code level.

**The gsys e13...e18 and the matching Wii U.** `GSYS_BuildEnvironmentUniformRecord` (`0x03a0b78c`) writes objects of type `agl::env::Fog` Circumstances in order through `GSYS_WriteEnvironmentFogRecord` (`0x03a0b28c`) in the members of block 0xb, 0x10, 0x15, 0x1a (with a smooth transition between sets). fog recording - three vec4: color rgba (+0xe8); (direction +0x104, −Start·k); (k = 1/(End − Start), Damp +0xd8). Field of object (`AGL_ConstructEnvFogObject` `0x03a97844`): Start +0xb8 (1000), End +0xc8 (10000), Damp +0xd8 (1), Color +0xe8, Direction +0x104 ((0.0,−1)). `master_field.baglenv`: `fog_scatter` → e13…e15 (**H**), `fog_world` → e16…e18 (**D**), `fog_inner` → e19…

Weather update `0x036425b8` each frame rewrites objects ( `EnvPalette` fields to Wii U: +0x2c `FogColor`, +0x54 `FogStart`, +0x64 `FogEnd`, +0x74 `YFogColor`, +0x90 `YFogStart`; order as in Switch `worldEnvMgr.h`, offsets by code):

- `fog_scatter`: Color `FogColor` (time, weather, tint), Start/End
  `FogStart`/`FogEnd`; **alpha** in sets of palette {0, 1, 21–37, 48–55} (`WEATHER_IsFieldPaletteSet` `0x03642434`) - humidity `TempMgr` / 100; the replacement is in each of the four palettes to bilinear mixture (PPC) `0x036448ec..0x03644994`: each palette is checked separately; `EnvMgr+0x3d58` ⁇  0 all four take `+0x3cfc`? `atten_sky` - humidity/100·4.8 (`0x1030023c`) in sets 0 and 1 (`0x03647420..0x036474c4`otherwise `afParam_attenuationForSky` palettes (reread 2026-09-29; viewer - `Environment::moist_fog`after the mixture at w = `EnvMgr+0x3cd8` > f29 (probably 0) color (+0xe8) stretches to `+0x3c60…+0x3c6c` weight w6`0x03644aa0`Start (+0xb8) - to `+0x3ccc` weight w3`0x03644cfc`); writer and meaning `+0x3cd8` Not traced (Ghidra, 2026-10-02);
- `fog_world`: `YFogColor`, `YFogStart`, static `YFogEnd`
- `fog_inner`: Color `fog_scatter` x coefficients, Start/End/Damp
  indoor-value manager.

Humidity (`mMgrs[4]` = `TempMgr`field +0x28, `TEMPMGR_UpdateMoisture` `0x0365d3c4`): objective = `MoistureMin + (MoistureMax − MoistureMin)·r` (`TEMPMGR_LerpClimateMoisture`), r is accidental [01), re-selected at the change of hour (`time/15`) or climate; from 5 to 9 hours r → 0.5 + 0.5r (`0x0365d2f0`When the weather transition is completed (≥ 0.9), the weather values of the environment manager (by type of weather) are added to the target; no more than 100; Time flag +0x12e can force 7.5. The nonzero FogType branch is now traced in the [snow-day comparison](wiiu-fixed-camera-baselines.md#snow-day-cloud-projector-and-wind-driven-fog): the target follows world wind and retained weather moisture. The meaning extends to the objective: `m += (t − m)(1 − 0.9^Δ)`step-in `[0.01Δ, 0.1Δ]` (0.5Δ in special case) Reset `TempMgr` `0x0365cd68` (names designer) `0x0365ce08`, object 0x7c and the beginning of the scene `0x03673f6c`challenge `0x03677028` Unconditional, the condition before him only chooses `mMgrs[4]`; Ghidra, 2026-10-01 puts `+0x28` = 0: **Each scene starts with humidity.** And you chase it to the target, not straight away. `+0x64` = 0, bloom multipliers `+0x74` = `+0x78` = 1.0, `+0x10`, `+0x14`, `+0x18`, `+0x2c`, `+0x30`, `+0x34` = 23.0, `+0x44` = 0.4, `+0x48` = 50.0, `+0x4c` = −50.0, `+0x70` = 0.2, `+0x58` = `+0x5c` = −1, `+0x20`, `+0x24`, `+0x50`, `+0x54`, `+0x60`, `+0x68`, `+0x6c` = 0. **Hypothesis:** 23.0 is the default temperature (°C), −1 is “hour/climate not selected” (then the first frame throws a new target); the meaning of other fields is not traced.

Total high-altitude fog of the field: `H = sat((min(Y camera, 250) − y′ − FogStart)/(FogEnd − FogStart))·humidity/100`, color `FogColor`, y' = y + 25·(2·noise − 1), noise - channel R texture `cloud_noise` (64×64 BC4, `SystemModel.Tex2.sbfres`, sampler0 material = `uking_tex0`) on the world x/z·0.001. Internal D - `YFog` only inside `inner_mask`.

#### Independent renderer Look[12] experiment

Set `BOTW_EXPERIMENT_HEIGHT_FOG_YFOG=1` before launching the renderer to
substitute the active palette's `YFogColor` for the global height-fog color
and strength in Look texel 12 (SI-FOG-YFOG-TEST). RGB uses
`Sky::fog_feature` as a multiplier, and alpha comes from the palette
directly. Range and ad hoc fog B follow the normal code path. Compare
Look[12] in a fixed-camera Vulkan capture with the flag absent and set.
The snow-night renderer uploads `(0.077881, 0.212524, 0.183472, 0.399902)`
against Wii U E11964 `(0.083290, 0.218159, 0.188062, 0.405104)`.
The native shader also uses a 20–160 m interval. Testing that interval
in the viewer replay lowers transmission error further. See the
[paired readbacks](wiiu-fixed-camera-baselines.md#snow-night-global-fog-and-height-fog-controls).

Set `BOTW_EXPERIMENT_HEIGHT_FOG_YFOG=rgba-range` to also substitute the
active `YFogStart` and static `YFogEnd` in Look texel 13. The recorded
pre-shading shader constants agree across the four weather frames
(`[28].x = 250`, `[29].x = 1/140`, `[30].w = -20/140`). Compare
Look[13].xy against `(1/140, 20)` at the matched camera and retain the
`=1` run as the color-and-strength control. Ad hoc fog B keeps its range.


**Weather palette (matching Wii U)** Weather update `0x036425b8` Copy the static table 57 × 3 u32 s `0x1030024c` (`0x10300248` float 0.46 in front of it; the cycle copies with +4, index `row·3 + col`, line outside 57 → set 0: line - `PaletteSetSelect` climate (previous) `+0x190` current `+0x194`transition `+0x198`The sky is the sky, 1 is clear, 2 is a day. `SKY_UpdateWeatherStateBlend`:current `+0x184`target `+0x188`transition `+0x18c`:: 0 and 11 → (0, 1, 2), 1 → (3, 3, 3), 2 → (4, 4, 2), 3 → (6, 6, 6), 4 → (5, 5, 5), 5 → (8, 8, 8), 6 → (9, 9), 7 → (10, 10, 10), 8 → (11, 12, 11), 9 → (0.2), 10 → (13, 13, 13), 12 → (14, 14, 14, 16, 15 → (17, 2), 16, 16 → 16 (18, 18, 18), 9 (0, 18), 10 → 19, 18, 19, 18 – all `PALETTE_SET_ROWS` into `botw_formats::env`In the v208 dump, all climates except three are line 0; `DarkWoodsClimat` - 7 (set 10), `LostWoodClimate` - 1 (set 3), `KorogForest` - 10 (set 13) Set 10 in all divisions `BgDifIntencity` alpha `SkySunColor` = 0 (dam v208), `env_info --set 10`; set 13 - 4-4.5: what the game shines Forest wilds, not disassembled.

In addition to the climate, the palette set sets the map: `ChangeWeatherTag` with a parameter `PaletteSel` (≥ 0 is the dial number; probably through `EnvMgr::setPaletteSet`, `mPaletteSetOverride` with a timer 4 frames - decompilation Switch; handler `ChangeWeatherTagRoot::calc_` is not disassembled). Census MainField v208 (`actors_near`, 2026-09-29): of ~ 350 tags `PaletteSel`  ⁇  −1 for few - 4, 8, 11, 12, 13, 16, 0, 1, 2, 7, 18 (pall) (Train: 10, 040, 0, 04), from these (115 × 22.

Four sets (`+0x3cee8…+0x3cef4` = previous climate × (current, target state), current climate ×(same)) give the palette numbers through `ENV_GetPaletteIndexOfSetDivision` (`0x0364228c`: `EnvAttribute_set. PaletteSel{div}`,step of set 0xcc, `+0x178`/`+0x17c`; set > 58 - Selecting 0, silence `PaletteSel` 8 sets + divisions (Switch) `worldEnvMgr.cpp`); number > 207 `ENV_UpdateWeatherPalettes` It reads as palette 0; in dump v208, all 59 sets and numbers 0...206 are given. `ENV_BilerpPaletteSetValues` (`0x03642418`): `lerp(lerp(a, b, t), lerp(c, d, t), w)`, t is the transition of division (`+0x180`), w - transition of the state of the sky (`+0x18c`then `lerp` two-climate `+0x198`The weight of the cloudy sky (`dVar62` near, transmitted to `FUN_034088d4`how `cloud_ratio`): 1 with the current "overcast" (or 1 - transition, if the goal is different), otherwise the transition to the goal is "overcast".

`SKY_UpdateWeatherStateBlend` (`0x03641c44`The only challenge is `ENV_UpdateWeatherPalettes` `0x03642798`Order of branches (Ghidra, 2026-10-01): byte `EnvMgr+0x3cf11` ≠ 0 (`0x036414cc`) the whole function is an event branch `0x03641624` (below); otherwise, with `EnvMgr+0x3ceac` > 0.001 (`0x03641a78`) — `SKY_UpdateDayChangeStateBlend` (time angle > 357.5 or ≤ 1.25, writer) `+0x3ceac` not found; otherwise, a conventional machine in it at the end of the transition (≥ 0.999, then `+0x18c` = 1) target - "clear" in Bluesky/BlueskyRain weather`0x0366ad14` = `WeatherMgr+0x18` = 0 or 8), otherwise "opaque" if the cloudy world (`+0x2120`) > 0.2; a new transition starts with 0: `w += (1 − w)(1 − 0.99^Δ)`step-in `[0.001Δ, 0.0025Δ]` per frame, with the remainder ≤ 0.001Δ - immediately 1 (Δ - frames at 30 fps: ≈ 490 frames, ≈ 16 seconds for full transition; reread 2026-09-29).`+0x18`), not at the end of its transition. `WorldMgr+0x624` ⁇  0 and row of sets `+0x194` = 8 goal - 1, if `WorldMgr+0x5e8` ≤ `EnvMgr+0x3ce54`, otherwise 0 (the same bit is written in bytes) `+0x171` identifiable `0x03519ef4()`), chase `1 − 0.9^Δ` in exactly 0.01 Δ. At the end, outside the branch, "transition completed", `WorldMgr+0x53c` or `+0x530` = 1 s `+0x638` = `+0x63c` = 1 — `+0x18c` = 1 at once. In the vuere (`Environment::at_climate`) the sets are taken from this table and mixed by the weight of the cloudy sky. `climate::SkyState` (Automatic above) `Weather::overcast_sky`); the column "change of day", the branches of the change of day, events and lines 8 are not executed.

**Event Branch `0x03641624`** (1096 bytes, Ghidra, 2026-10-01) – state machine `EnvMgr+0x3cf00` with a timer `EnvMgr+0x3ce94` from 0 to 90, step – Δ (90 frames ≈ 3 s). Flags `EnvMgr`: `+0x3cf11` (input), `+0x3cf12` (reached 90), `+0x3cf18`, `+0x3cf19`; `Q` = `0x031ca674` = `*(DAT_1046d3ac + 0x175b0)`  ⁇  0 (object not identified):

```text
0: at +0x3cf11 and Q = 0 → timer 0, +0x3cf12 = 0, state 1
1: Q = 0 and +0x3cf18 = 0: timer += Δ, at ≥ 90 → 90, +0x3cf12 = 1, p.
   otherwise: timer −= Δ, at ≤ 0 → 0, +0x3cf12 = 0, state 0
   (in 1) w = timer/90; if sky target +0x188  ⁇  2:
   +0x184 = +0x188, +0x188 = 2, +0x18c = w - the sky goes into column 2
2: at (+0x3cf18 = 0 or +0x3cf19  ⁇  0) and +0x3cf12 = 0 and 0x036414d8() = 0
   → timer 90, state 3; at +0x3cf18  ⁇  0 and +0x3cf19 = 0 → +0x3cf12 = 0
   condition
3: timer −= Δ, at ≤ 0 → +0x3cf11 = +0x3cf12 = +0x3cf19 = 0, p.
4: at +0x3cf18  ⁇  0 and +0x3cf19 = 0: timer −= Δ, at ≤ 0 → state 0;
   other than the timer +=Δ, at ≥ 90 → state 2, +0x3cf12 = 1
(in ≥ 2) if +0x184  ⁇  2: +0x188 = +0x184, +0x184 = 2;
   +0x18c = 1 − timer/90 - the sky returns from column 2
```

`0x036414d8` — OR two object checks from the `DAT_1047e650+0x18` array (0x4e and 0x45; virtual `+0x14` and `0x03a3e880`). **Hypothesis:** are interface screens, and the branch holds the sky in column 2 "shift days" while some event screen is open. `+0x3cf11/+0x3cf18/+0x3cf19` writers are not found ( `st*` scan with `0x3d5d` offset from `EnvMgr+0x391b4` is empty; the base may be different).

**Interpretation (hypothesis).** The water lighting is multi-stage: G-buffer → pre-shading by material type (light and reflection in intermediate targets) → a separate passage that multiplies/mixes the albedo with them. The turquoise of the sea cannot be explained by any of these PSs; you need a final passage of the composition.

## Reproduction and limitations

```sh
OUT=$REF/shading/SystemModel.sbfres target/release/examples/pack_ls \
  $UPDATE/content/Pack/Bootup_Graphics.pack SystemModel.sbfres Model/SystemModel.sbfres
ALL_OPTIONS=1 target/release/examples/model_info $REF/shading/SystemModel.sbfres
```

No ALUs of these PSs were executed; Cemu matching is the presence of the program in the cache, not the order of the frame. G-buffer chain → pre-shading → 14 steps `preshading_filter` The composition is statically linked only through the CPU (render targets and bindings) `gsys_user*`choice `gsys_assign_variation`The most direct next step is to capture the water frame in Cemu (on macOS — Metal GPU capture via MoltenVK): it gives the order of passages, tied textures and blend states. The static alternative is the CPU tracker GBuffer Xlu/pre-shading render in Ghidra, then the native-probe PS 140 targets.
