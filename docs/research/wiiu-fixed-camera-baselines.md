# Fixed-camera outdoor baseline set

A baseline is a named world-space pose, projection and scene state. Each
pair reuses that pose in the original game. Use the stored projection when
opening the same pose in the independent renderer. Frames from a new pose
can form a separate baseline.

The original captures below are Wii U JP v208, Cemu 1.26.2f Vulkan with
graphics packs disabled, at 1280×720. Frame numbers identify the local RDC
files. The filename prefix for the weather session includes "tarrey-weather"
even for captures taken after leaving the area.

| Baseline | Original game frames | Verified camera match | What to compare |
| --- | --- | --- | --- |
| Tarrey Town clear day and night | 4188 at 17:30 and 12902 at 22:20 | Position within 0.245 mm, inverse-view basis within 9.60e-6 | Expand shadow and AO, pre-shading fog, linear HDR and display input |
| Hillside clear and rain | 78333 at 04:45 and 85916 at 09:00 | Positions and inverse-view bases exactly match in the recorded uniforms | Wetness and rain layers on matched terrain, with changes in time, sky and ambient lighting recorded |
| Snowy slope night and day | 133790 at 04:00 and 142924 at 09:05 | Positions and inverse-view bases exactly match in the recorded uniforms | Snow surface, terrain shadow, fog and precipitation |
| Rain and post-rain terrain | 46236 at 12:55 and 53396 at 16:55, cloudy after rain | Position within 1.73 mm, inverse-view basis within 2.12e-5 | Wetness channel and transition between wet and dry shading |

Use the [Tarrey story flags and camera recipe](wiiu-paired-tarrey-3830.md)
for the original paired location and the
[fixed sun and night comparison](wiiu-deferred-shading.md#fixed-camera-clear-day-and-night-in-tarrey-town)
for the pair's precise poses. See the
[existing wetness readback](weather.md#live-rain-and-post-rain-comparison)
for frames 46236 and 53396.

## Added weather poses

Both use a vertical FOV of 50°, near clip 1 m and far clip 25,000 m.
The following values are ordered x, y, z, yaw and pitch for the viewer.
The clocks come from the captured HUD.

| Baseline | Camera position in metres | Yaw | Pitch | Field Expand EIDs |
| --- | --- | ---: | ---: | --- |
| Hillside clear and rain | (3190.150634766, 301.845672607, -1652.333496094) | 104.791658772° | 13.219825439° | 11585 and 9273 |
| Snowy slope night and day | (-3672.244873047, 253.989334106, -2806.903564453) | 122.885527918° | -22.417156889° | 11007 and 10404 |

Frame 142624 is a second 08:55 daylight view with the same snow camera.
Frame 123839 at 22:30 supports the
[snowfall draw trace](eft-shaders.md#live-snowfall-in-frame-123839)
from another view about 283 m away. Use it for the particle pass and
use 133790 for direct geometric comparisons against 142924.

## Pixel matching rule

Read class and linear camera depth from the bound inputs at Field Expand.
HUD, moving entities, vegetation, precipitation and weather-dependent
changes can alter pixels despite identical camera uniforms. The audit
retains common class-4 half pixels and marks a sample depth-matched when
its view-space depth agrees within 0.02 m.

| Baseline | Common class-4 half pixels | Depth within 0.02 m |
| --- | ---: | ---: |
| Hillside clear and rain | 136,484 | 88,275 |
| Snowy slope night and day | 214,592 | 204,934 |

The pairs establish same-view references under different conditions. To
measure the effect of only one input, hold clock and weather fixed
independently in a replay or viewer A/B. For a visual inspection, begin
with stable surfaces inside the matched mask. Compare the value consumed
by a pass before inspecting the display-mapped image.

Run [validate_weather_fixed_pairs.py](../../tools/research/validate_weather_fixed_pairs.py)
in RenderDoc Python with `BOTW_WEATHER_ROOT` pointing to the original
weather captures and `BOTW_FOG_OUT` to the local output folder.

## First independent renderer readback

On Windows Vulkan, use `--terrain-deferred --freeze-animation`,
`--projection 50,1,25000 --resolution 1280x720` and
`BOTW_RENDERER_AO_CORNER=0,0`. Use the poses above. The hillside
uses the Tarrey asset bake and `--place umiivillage`. The snowy
slope uses a regional bake centered at `dungeon087` with a radius
of 1100 m, taking base, v208 update and DLC in that order.
The initial weather presets are `bluesky` for 78333, `rain` for
85916 and `snow` for the two snowy captures.

For current comparisons, run
[`render_fixed_baselines.ps1`](../../tools/research/render_fixed_baselines.ps1)
with the built `-Renderer`, local `-TarreyAssets`, `-SnowAssets` and
`-OutputDirectory`. Add `-RenderDocCmd` for paired PNG and RDC output,
or `-Frame 142924` for one case. The current 142924 weather is clear.
The default registered recipe also passes its measured cloud offset.
`-Mode stock` omits that cloud override as a live-projector control.
`BOTW_RENDERER_CAPTURE_PATTERN=renderer-registered-%d_capture.rdc`
recognizes the registered output in the stage validator.

### Registered presented-image checkpoint

Vulkan viewer build `24dee17`, registered mode, warmed precipitation
where applicable. This is a single comparable rerun with the default
live renderer plus the registered 142924 cloud offset. It excludes the
separate moisture, local-light, and vegetation A/B fixtures.

| Pair | Frame | Full-frame RGB MAE (8-bit codes) | Pixel MAE 90th percentile (8-bit codes) |
| --- | ---: | ---: | ---: |
| Tarrey | 4188 | 12.555 | 27.67 |
| Tarrey | 12902 | 17.680 | 29.33 |
| Hillside | 78333 | 12.607 | 27.33 |
| Hillside | 85916 | 9.163 | 18.00 |
| Snow | 133790 | 12.773 | 27.33 |
| Snow | 142924 | 11.471 | 30.67 |

These scores compare all RGB channels of the 1280×720 presented PNGs,
including the original HUD and moving entities. The pixel percentile
uses mean absolute RGB error per pixel. Pair acceptance still requires
visual inspection and matched-receiver evidence. Tarrey night shows the
largest full-frame error, with mean signed RGB error
`(-11.05, -15.80, -9.15)` codes (viewer minus original). The
[night moisture control](#tarrey-night-ad-hoc-fog-input) already reduces
a major part of that visible error. Recover the upstream live input
before treating its camera-specific setting as a general fix.

Add `-ObservedMoisture` to the same runner to supply the original
field-fog amplitude as `--air-moisture`. This creates
`renderer-registered-moisture-<frame>` output, which can be compared
alongside the default registered images. The actual renderer computes
its normal fog inputs from the supplied percent.

| Frame | Moisture (%) | Default RGB MAE (8-bit codes) | Observed moisture RGB MAE (8-bit codes) |
| ---: | ---: | ---: | ---: |
| 4188 | 16.20297 | 12.555 | 13.341 |
| 12902 | 28.15956 | 17.680 | 11.817 |
| 78333 | 8.682099 | 12.607 | 15.285 |
| 85916 | 50.63931 | 9.163 | 9.014 |
| 133790 | 80.0 | 12.773 | 14.708 |
| 142924 | 60.0 | 11.471 | 11.471 |

The two 142924 images are identical. For frame 12902 mean signed
RGB error changes from `(-11.05, -15.80, -9.15)` to
`(-4.71, -5.24, -0.07)` codes. The three increases in full-frame
MAE are useful controls for tracking the remaining sky, surface and
compositing differences. Keep the live weather path and the observed
input A/B both available.

At both Tarrey and Hillside the local ecosystem lookup resolves
`TamourPlainClimate` (index 8, `FogType=0`), with a 7.5–37.5%
base moisture range. Under a settled clear-weather assumption and
with no retained rain contribution, the 4188 and 12902 observations
imply hourly roll fractions of about 0.2901 and 0.6887. The actual
roll, previous state and weather retention remain unobserved.
At Wii U JP v208 `0x0365d318–0x0365d348`, the roll uses the global
RNG pointer at `0x1046c948`, the xorshift step `0x030c499c`,
and a mantissa conversion. The viewer currently derives its roll
from a local day/hour/climate hash. Switch 1.5.0 provides separate
corroboration for the global random call and morning bias in
[`TempMgr::calcRandomMoisture`](https://github.com/zeldaret/botw/blob/master/src/KingSystem/World/worldTempMgr.cpp).

The snow-day percentage comes from native E11337, where Pre-Shading
uses the same shader as 4188. The native vec4 25.w gives
`0.600000024` and vec4 18.z gives the corresponding exponent
`2.880000114`. Frame 78333's measured exponent of 0.5 is at the
shader input floor. Use the table for fixed-state comparisons.
Validating the live producer requires a traced hourly transition
with the current moisture, target draw, weather hold and clock.

Run [validate_day_night_stages.py](../../tools/research/validate_day_night_stages.py)
with `BOTW_DAY_NIGHT_DIR` pointing to the weather captures,
`BOTW_FOG_OUT` to viewer captures, `BOTW_DAY_NIGHT_FRAMES=78333,85916,133790,142924`,
`BOTW_RENDERER_CAPTURE_PATTERN=renderer-weather-%d_capture.rdc`,
`BOTW_STAGE_REPORT=weather-baseline-stages`,
`BOTW_STAGE_SKIP_SKY_OVERLAY=1` and `BOTW_STAGE_MATCH_CORNER=0,0`.
This pass-by-pass viewer comparison matches class 4, then accepts
depth within the greater of 0.5 m or 2% of native depth. Use the
separate 0.02 m audit above for comparisons between native pairs.

| Frame | Viewer-matched half pixels | Expand R MAE (8-bit codes) | Wetness MAE (8-bit codes) | Fog RGB MAE (linear) | Display-input HDR RGB MAE (linear) |
| --- | ---: | ---: | ---: | ---: | ---: |
| 78333 clear | 46,407 | 14.52 | 0.00 | 0.00503 | 0.05192 |
| 85916 rain | 54,557 | 205.21 | 29.92 | 0.00059 | 0.10687 |
| 133790 snowy night | 82,103 | 3.03 | 0.00 | 0.03521 | 0.05009 |
| 142924 snowy day | 81,916 | 1.78 | 0.00 | 0.09137 | 0.51821 |

These are the initial readbacks, before wiring the native weather shadow
scale to the field path. Rain differs in Expand R before the image is
composited. The snowy day HDR gap was measured on a viewer forced to
the fully settled snow preset. Test other weather inputs in the same view
before attributing it to shading math.

## Weather shadow scale and controlled snow readback

Field Expand PS 128 applies `saturate(visibility * depth_shadow_scale
+ depth_shadow_off)` after blending the dynamic shadow and baked
irradiation. In these four captures the depth offset and world shadow
offset are zero. The 2×2 LightAnalyzer draw binds exactly the same
ratio as `depth_shadow_scale` in each frame:

| Frame | Field Expand depth scale | LightAnalyzer 2×2 draw |
| --- | ---: | ---: |
| 78333 clear | 1 | 12547 |
| 85916 rain | 0.2 | 10235 |
| 133790 snowy night | 0.15400058 | 11852 |
| 142924 snowy day | 1 | 11225 |

The [native constant audit](../../tools/research/validate_native_weather_shadow.py)
checks the two inputs. The viewer reuses the existing outdoor weather
chase and binds its ratio to Field Expand and the full-resolution
field fallback. The settled weather presets are unchanged. The
rain preset's scale matches the measured native ratio.

| Frame and viewer preset | Expand R MAE (8-bit codes) | Display-input HDR RGB MAE (linear) |
| --- | ---: | ---: |
| 78333 clear control | 14.52 → 14.52 | 0.05192 → 0.05192 |
| 85916 rain | 205.21 → 1.93 | 0.10687 → 0.05496 |
| 133790 snowy night, forced snow | 3.03 → 0.18 | 0.05009 → 0.05052 |
| 142924 snowy day, forced snow | 1.78 → 161.89 | 0.51821 → 0.68402 |
| 142924 snowy day, clear control with scale | 1.78 | 0.55268 |

The forced snow preset yields a different shadow ratio from native
frame 142924. The clear control restores that ratio while leaving
the scene's authored snow ground intact. Its fog and HDR readbacks
still differ. Treat surface snow, active particles, shadow weather
ratio and palette transition as separate state checks in this scene.
Rain wetness has an unchanged mean error of 29.92 codes.

The forward blade and tuft paths previously used cloud shadow but
omitted the field's outdoor `depth_shadow_scale`. With the same settled
weather controls, forwarding that scale into their direct visibility
reduces the overbright grass in 85916. In the displayed left-foreground
region `128 ≤ x < 360`, `390 ≤ y < 597`, the native mean green is
103.89 display codes. The viewer goes from 169.44 to 107.01 and
same-region RGB MAE goes from 38.76 to 5.52 display codes (48,024 pixels).
The 78333 clear screenshot has the same SHA-256 before and after
the change. Read these as final-image region comparisons; the exact
native blade raster is still different. The reduced terrain wetness
channel and low projected haze are separate checks.

Set `BOTW_STAGE_WETNESS_AB=1` for the 85916 wetness control.
The native rain ratio is 0.725 and the viewer is 0.72510 after
FP16 quantization. Substituting the native pulse phase alone changes
wetness MAE from 36.288 to 36.259 UNORM8 codes and reduces the
viewer wet count by one. Replacing the projected sky-cover corner
alone moves viewer wet coverage from 54,124 to 52,533 pixels (native
43,086) but raises MAE to 45.373 codes. The local cover texture is
preserved in this test. A corner shift alone is insufficient;
compare the native and viewer cover image and indoor mask together.

#### Rain terrain cover and the wetness residual

Run [validate_native_wetness_inputs.py](../../tools/research/validate_native_wetness_inputs.py)
with the local 85916 capture, `BOTW_FOG_OUT` and `BOTW_SPIRV_CROSS`.
At E10343, PS12 is the 96×96 `R16_UNORM` quarter-depth texture,
sampled bilinearly at LOD 0 with a white border. PS15 is
`R8G8_UNORM` 160×90. On all 142,887 class-4 fragments sampled
there, PS15.g is zero. Suppressing that term leaves Shadow.g bitwise
unchanged. The shader round-trip and restoration controls pass.

| Pair | Native cover corner (X, Z, m) | Viewer cover corner (X, Z, m) |
| --- | --- | --- |
| Tarrey 4188/12902 | (3854, −1706) | (3850, −1710) |
| Hillside 78333/85916 | (3090, −1746) | (3094, −1750) |
| Snow slope 133790/142924 | (−3774, −2898) | (−3770, −2902) |

The native hillside and snow corners agree with centering the
192 m square on the observed ambient-capture XZ snapped to a 4 m
cell. Static call sites support a shared input: `0x033ff5f0`
reads the reference position through KSys `+0x434 → +8`.
`0x033ff76c` passes its XZ to the sky-occlusion update and
`0x033ff778` passes the same position to the environment cube
update. Their downstream snapping and smoothing are separate.
The reference object's identity beyond that pointer is still open.
The viewer centers on its main camera. On the same-world
85916 overlap of 8,836 texels, the native and viewer heights differ
by 1.129 m MAE, with 0.372 m median and 5.796 m 95th percentile.
No frame-local attachment write to the bound 85916 surface was
found. Derive the game-side center and compare the terrain LOD and
forward blur before changing live cover.

For a fixture control, create a local JSON with
`"corner_xz": [3090, -1746]` and
`"depth_unorm16_le": "textureUnitPS12.bin"` next to the raw export.
Pass it to `--sky-cover-fixture` on the 85916 screenshot command.
Replacing both the image and corner cuts wetness MAE from **36.288
to 28.878 UNORM8 codes**, on the same 54,557 matched class-4 pixels.
The count of wet viewer pixels goes from 54,124 to 53,468, against
43,086 native. This is an input isolation test. Test the world-Y
reconstruction, normal flag and noise lookup for the remaining error.

Read back the cover gate, distance fade and noise pulse into RGB
with the guarded 85916 shader variants. Their product reconstructs
each renderer's original wetness within 0.23 (native) and 0.30
(viewer) UNORM8 codes MAE. Replacing one viewer factor at a time
with its native value yields the following errors on the matched
class-4 cohort. The reference cover fixture is active in all rows.

| Factor replaced | 54,557 matches, MAE (UNORM8 codes) | 9,262 matches within 0.02 m, MAE (UNORM8 codes) |
| --- | ---: | ---: |
| None | 28.878 | 23.449 |
| Cover gate | 14.519 | 19.093 |
| Noise pulse | 23.578 | 12.354 |
| Distance fade | 28.932 | |

The gate is the larger contributor across the broad cohort. Noise
has the largest effect in the tighter depth cohort. The distance
fade differs by only 0.098 codes MAE across the broad cohort.

With the zero-pack Wii U v208 frame in Cemu Vulkan, E10343
has seven `BC4_UNORM` noise levels. The PS0 sampler repeats
with linear min/mag and point mip filtering, a minimum LOD
of 1, and a maximum of 13. The earlier noise reads request
explicit LOD 0. The final pulse reads with implicit LOD
and a shader bias of −0.5 in the translated SPIR-V. At the
pulse UV, explicit LOD 0 and 1 match at all 142,887 class-4
pixels. Substituting explicit LOD 1 for the implicit read
differs by 46.66 UNORM8 codes MAE. Explicit LOD 5 and 6
give 15.75 and 16.08 codes MAE. The pulse therefore cannot
be replaced by a fixed read at one of those levels.
[Vulkan sampling and LOD rules](https://docs.vulkan.org/spec/latest/chapters/textures.html)

The smaller authored levels in `Model/SystemModel.Tex2.sbfres`
begin at the FTEX image pointer. Reading the conventional separate
mip pointer produced unrelated bytes and increased viewer wetness
MAE to 48.16 codes. The mip bake now uses the split texture
assembler. `BOTW_RENDERER_WETNESS_MIPS=1` selects the opt-in
viewer comparison after rebaking `sky`. All 1,365 decoded texels
of levels 1–6 now match the respective captured blocks. With
the verified mip chain and the same 54,557 matched class-4
samples, wetness MAE decreases from 28.878 to 27.264 codes.
The native cover fixture is active in both cases. The normal
viewer uses the existing level-0 model while the receiver
derivatives and cover-gate differences are being measured.

A second isolation exports the cover height, receiver world Y,
normal Y and the material flag. On 53,329 samples with the
packed heights in range, substituting only the original flag
reduces gate MAE from 0.18320 to 0.05809 in normalized units.
The flags disagree on 19.23% of those samples. Substituting
only normal Y gives 0.15768, only receiver Y gives 0.18754 and
only cover height gives 0.19473. With depth within 2 cm
(9,042 samples), normal and flag both matter: gate MAE 0.09547
falls to 0.05196 with the normal or 0.05761 with the flag.
Class 4 contains both native terrain (flag 1) and grass (flag 0).
Locate the writers before changing terrain's constant flag.
[`validate_wetness_gate.py`](../../tools/research/validate_wetness_gate.py)
replays the receiver probes and compares the two stage snapshots.
Take the viewer event ID from its exported stage snapshot.

With `--terrain-deferred --field-grass-gbuffer`, the viewer
reuses the live blade and card meshes, placement, deformation
and material data. The field geometry pass writes class 4,
albedo and normal/gloss with material flag 0, and publishes the
vegetation depth before Expand. The rain control drew 10 live
blade batches and 9 card batches with 40 terrain draws. It
reached the deferred lighting and HDR composition passes.
Leave the separate `BOTW_GRASS_PREPASS` and GPU occlusion
culling off for this control.

Use a common depth/class cohort for the forward-grass and G-buffer-grass
comparison. The G-buffer route changes the receiver surface and
therefore also changes each individual pair's selected sample count.
On 44,339 common samples, native wet coverage is 35,183 pixels,
forward grass is 43,682, and G-buffer grass is 35,436. Wetness
MAE changes from 27.73 to 30.34 codes and Expand AO MAE changes
from 21.07 to 27.32 codes. A closer wet count alone therefore
does not establish pixel-level parity. Preserve the opt-in
switch while matching grass depth and placement.

#### Sky-cover impact on the rain final image

The baseline screenshot command uses
`--terrain-deferred --freeze-animation --warm-precipitation`. During the
first cover A/B at 85916, changing the texture and corner coincided
with raw final-image RGB MAE changing from 14.27 to 9.16 display codes.
A viewer-map fixture round trip differed from stock by 0.014 codes
in that run. Later fixed-pose repetitions with the same executable and
identical arguments independently reproduced both whole-frame brightness
states (14.27 and 9.12 codes MAE). The initial image-level improvement
therefore remains confounded. The controlled E10343 wetness replays
above establish the contribution of the cover map to that buffer.

For an image-level isolation, lock `--air-moisture 20` in all shots.
This is a control value, not the measured native humidity. The viewer
with the new full-resolution precipitation map renders identical RGB
in two repetitions. Against that image, the re-encoded viewer quarter
fixture differs by 0.0145 display codes MAE. Comparing the viewer and
original quarter fixtures directly, within the same binary and locked
atmosphere, changes mean RGB by 1.553 codes. The raw final-image error
against the original increases from 22.90 to 23.82 codes in this
control. It includes the original-only character and HUD. The wetness
buffer improvement does not independently account for the prior
whole-frame brightness change.

With the clock fixed, the old air-moisture update snapped only on its
first valid input and could keep startup climate values for the whole
shot. The fixed-clock update now snaps to the currently resolved
target without retaining history from early frames. The interactive
chase still uses elapsed time. Without any moisture override or cover
fixture, two new clear renders and three rainy renders match each other
bit for bit within each condition at the registered camera pose. Raw RGB
MAE against the original presented image is 12.61 codes on clear and
9.14 on rain. HUD and actors are included in those numbers. The remaining
differences in cloud pattern, vegetation and low haze are visible in the
[side-by-side pair](../../captures/research-figures/hillside-fixed-pair-sky-cover.png).

Use [`export_native_sky_cover.py`](../../tools/research/export_native_sky_cover.py)
with the 85916 original capture and `BOTW_RAIN_COVER_EVENT=10343`.
RenderDoc usage separates two textures. The 96×96 R16_UNORM
`tex_3d1ac000_fmt0005` is read by the field fragment shader at E10343
and is byte-identical to the quarter fixture. The unblurred 192×192
R16_UNORM `tex_3d193900_fmt0005` is read by the rain vertex shaders at
E13902/13904/13906 and E13925/13927/13929. The six additive HDR draws
change 6,077 / 5,397 / 3,176 and 1,342 / 922 / 745 pixels respectively
per draw. Comparing before and after each triplet gives 14,614 and
2,990 changed HDR texels. The first batch reaches rows 0–715 and the
second ends at row 381. Use `trace_precipitation_draws.py` with
`BOTW_RAIN_DRAWS=13899:13902,13902:13904,13904:13906,13922:13925,13925:13927,13927:13929`
for individual draws or `BOTW_RAIN_DRAWS=13899:13906,13922:13929` for
the triplets.

In the independent Vulkan baseline runner, hold the stock 85916 settings
and toggle `-WarmPrecipitation`. It changes 12,088 display pixels by
at least two RGB codes in any channel. The counts in 120-row bands
are 2,296 / 3,400 / 4,224 / 1,933 / 235 / 0. Native values above are
HDR attachment changes and cannot be compared numerically to this
display threshold.

The pre-display attachment can be compared with the same linear RGB
delta threshold. Use `BOTW_RAIN_VIEWER=1` and
`BOTW_RAIN_DRAWS=22575:22580,22580:22583` with the warmed stock viewer
capture; these event IDs are capture-local. Use the actual preceding
draw marker, not `eventId - 1`, which returned the post-draw attachment
for the indirect commands in this capture.

| 85916 rain layer | Original changed pixels at delta ≥ 1/256 | Viewer changed pixels at delta ≥ 1/256 | Original / viewer in bottom 240 rows |
| --- | ---: | ---: | ---: |
| Near (native VS 57) | 11,738 | 12,223 | 1,314 / 245 |
| Far (native VS 56) | 2,568 | 1,121 | 0 / 0 |

Native uses R11G11B10_FLOAT and the viewer uses RGBA16F. Their precision
differs even at the shared HDR threshold. The coverage distribution
still isolates two distinct residuals: missing near rain in the bottom
part of the frame and fewer visible far rain samples.

The viewer's bound 528-byte dynamic storage buffers report active
counts 250 and 210, capacity 256 each and three EP04 copies each.
The near/far steps are (2.3, 1, 6) and (18, 15, 23) metres,
respectively, matching the original per-copy offsets in 85917.
The original 85916 submits 270 near and 230 far instances per draw.
Its post-VS lifetime sentinel rejects slots 118–137 in each of the
six draws, leaving 250 and 210 instances. The viewer's counts are
buffer uploads before its vertex age check.

Set `BOTW_RAIN_PARTICLE_INPUTS=1` in
[`trace_precipitation_draws.py`](../../tools/research/trace_precipitation_draws.py)
with candidates E13902/E13904/E13906 native and E22580 viewer.
The native copies share all 270 input records and each has 250
passing ages, ten each from 0 through 24. The viewer uploads 250
near particles, ten per age from 1 through 25. Its vertex lifetime
gate rejects age 25, leaving 240 age-valid records before area
wrapping and cover. Native mean stream-out horizontal velocity
per tick across the live records is (+0.04952,
+0.00851) in XZ, while both viewer lanes are zero. The mean
vertical components are −1.13688 and −1.13872 respectively.
This locates phase and horizontal drift differences before the
vertex shader. The result does not account for the screen-space
coverage gap until those inputs are changed and the draws replayed.

For a frozen 85916 age-phase control, pass `--warm-precipitation`
and set `BOTW_NEAR_RAIN_WARM_LAST_CALC=1`. It selects the last
warmup Calc clock for the near draw. In the Vulkan readback both
runs upload identical particle bytes. The dynamic draw clock changes
from 25 to 24 and the age-valid count rises from 240 to 250. There
are ten records per age across 0–24, matching the native histogram.
The bottom 240 rows change from 245 to 270 HDR pixels at
`max(abs(delta.rgb)) >= 1/256`. The native count is 1,314.
Far rain remains at 2,517 changed pixels. The first two launches
exposed a near/far sort tie because the camera and emitter set
share their origin. Apply the sibling sort offset along view +Z
for the camera's `FieldRain01`. Bevy then draws near before far,
as in the native sequence. Fresh stock E22146/E22149 and
last-Calc E22275/E22278 readbacks confirm that order and repeat
245 versus 270 bottom-row pixels. The age control applies to
warmed frozen shots.

The existing post-VS samples already locate some of the coverage
loss before scene-depth and texture-alpha tests. Of 302 native near
quads touching the viewport with positive vertex alpha, 10 have
centres in the bottom 240 rows. The stock viewer has 2 of 314.
The age-matched rerun still has 2 of 327. All 525 copy/slot
quads with positive vertex alpha in both viewer variants
have bit-identical clip positions. Age matching adds 22
positive-alpha quads across the three copies.
The age-matched pre-VS cohorts have median emitter-local Y of
−15.965 m native and −15.985 m viewer. Their 10th and 90th
percentiles differ by 0.605 m and 0.103 m, respectively.
The marginal height distribution alone does not predict the
joint XYZ distribution after the wrap.

Cross the EP04-wrapped centres from each side with both captured
192² sky-cover maps. Native E13902 VS9 binds R16_UNORM, with
linear minification and magnification and ClampBorder in U/V.
The native shader samples at LOD 0 and rejects if
`1000 · (1 − depth) > centre.y`. The independent Vulkan shader
samples its 192² terrain-and-model height map with manual
bilinear filtering. The native map starts at XZ (3090, −1746),
the viewer map at (3094, −1750).

| EP04 centre source | In bottom 240 rows before cover | Surviving native map | Surviving viewer map | Cover decisions changed across all 750 copies |
| --- | ---: | ---: | ---: | ---: |
| Native 85916, 250 × 3 | 73 | 12 | 12 | 3 |
| Viewer age-matched, 250 × 3 | 54 | 2 | 2 | 2 |

These are projected centres inside the viewport and past the
near plane, without billboard expansion, scene-depth testing,
fragment alpha, or other vertex rejection. The respective
own-map replays classify 174 native and 157 viewer quads as
covered. All have zero alpha in their captured post-VS output.
Neither map swap flips a bottom-row decision. For this fixed
pose, the missing low-screen placements survive changing the
sky-cover source. Continue tracing birth positions, random
state and stream-out wind or drift before changing the map.

The exact native pre-VS position and velocity ranges match
the data immediately after E5545 and E5549, respectively.
Both copy from Buffer 619. Its preceding writer E5541 draws
one vertex across 270 instances, stores two streams through
a VS storage binding, and matches the near-rain cohort size.
Its Cemu Vulkan module is `71230fbc83ddbc14_0000000000000204`.
The remapped uniform branch reads FCSF flags 0x51 from [1].w,
open wind 1.512172 from [27].w, XZ direction
(0.984727, 0.174108) from [27].xz, and sheltered wind 1.667714
from [28].z. The direct drift branch uses [30].xz, both zero
in this capture. The viewer's frozen warmup starts with zero
smoothed wind. Use the recovered wind as a controlled simulation
input before pursuing seed or emission-shape differences.

For that A/B, keep the age-phase flag and set
`BOTW_PRECIPITATION_WARM_WIND=1.512171984,1.667714238,0.984726548,0.174107909`.
The values are open and sheltered speed in the particle manager's
mapped units followed by the world-space XZ direction. They apply
only during the camera precipitation warmup. The independent simulation
generates its own particle inputs in both runs.

| 85916 condition | Mean local velocity XZ, ages 1–24 (m/tick) | Near HDR pixels at delta ≥ 1/256 in bottom 240 rows | Far HDR pixels at delta ≥ 1/256 over full frame |
| --- | ---: | ---: | ---: |
| Native | (0.051582, 0.008861) | 1,314 | 2,568 |
| Viewer, zero wind | (0.000000, 0.000000) | 270 | 2,517 |
| Viewer, measured wind | (0.051469, 0.009301) | 225 | 2,313 |

The wind input explains the mean horizontal velocity for this
cohort. It leaves the largest screen-space gap open. Keep the
measured-wind path opt-in for readbacks.
[Wind A/B final images](../../captures/research-figures/hillside-near-rain-wind-control.png)

The E5541 inputs also expose the CPU birth state. Sem8 is local
birth position and lifetime, Sem9 is initial velocity and birth
clock, and Sem10 is the four consecutive LCG random samples.
The E13902 draw carries those randoms as Sem8. All 250 age-valid
vectors match across the two events. Reorder each burst along the
LCG to handle slot wrap. Recovered states advance by 11 draws
between particles in each ten-particle burst and by 14 across all
24 burst boundaries. The oldest age-24 record, slot 138, begins its
Sem10 at `0x54403b7c`.

From that per-particle state, rewind 7, 6 and 5 draws to obtain
`u_angle`, `u_radius` and `u_y`. These reconstruct the native
annular cylinder births using
`theta = 2*pi*u_angle - pi`,
`r = sqrt(3.75^2 + (15^2 - 3.75^2)*u_radius)`,
`xz = r*(sin(theta),cos(theta))`,
`y = 15*u_y - 7.5 + initial_velocity.y`.
Over the 250 samples, double-precision reconstruction has a
maximum absolute axis error of 1.06 mm in XZ and 0.50 µm in Y.
The independent `calc == 2` code already advances birth position
by initial velocity.

Rewind the first Sem10 state by 15 draws to `0x0e835395`.
The constructor consumes six matrix draws. The first Calc
consumes one rate draw, one burst draw and seven particle draws
before writing Random.x. Set `BOTW_NEAR_RAIN_WARM_LCG_SEED=0x0e835395`
with the measured wind and age-phase options above. The seed
control uses the existing sim to generate its own positions
and changes only the first emitter's LCG in frozen FieldRain01.
The renderer's 250 age-valid records match all native LCG states
and ages. Before the EP04 wrap, mean absolute XYZ position
errors are (0.00439, 0.00117, 0.02347) m. The ten age-zero
positions match within 0.96 µm on any axis, and their velocities
are exact. Compare against the stream-out output at the draw.
The raw Sem8 birth input is one velocity integration earlier.

The seed raises near-rain HDR coverage to 1,394 pixels in the
bottom 240 rows, versus 1,314 native and 225 with measured wind
and an independent random phase. The full-frame near counts
are 12,526 viewer versus 11,738 native. This is a fixed-pose
diagnostic for the simulation and shading. The native RNG state
is scene-history dependent.

At the same HDR threshold, 4,626 pixels change in both draws
(IoU 23.6%). For the bottom 240 rows, overlap is 326 pixels
(IoU 13.7%). Matching particle keys across the two post-VS
outputs finds the same 302 positive-alpha quads touching
the viewport. Their median screen-centre error is 0.74 px
and p90 is 3.17 px. Median bounding-box widths and heights
are 5.32×42.44 px native and 5.43×42.53 px viewer.
The coverage count therefore closes much more tightly than
pixel placement. [Per-pixel HDR mask](../../captures/research-figures/hillside-near-rain-seed-overlap.png)

In E5541, Sem6 and Sem7 hold prior stream-out position and
velocity. Interpreting them as little-endian float32, the
240 age-1–24 records satisfy `outPosition = inPosition + inVelocity`
within 1.55 µm on any axis. Before EP04 wrap, the age-24
seeded viewer's mean XZ position offset is (−0.01236, +0.06723) m.
Its accumulated offset is almost perpendicular to the recovered
wind direction. E5541 verifies the latest integration step. A
fixed-wind warmup does not recover the preceding wind history.
The adjacent native frames 85916, 85917 and 85918 give XZ
wind headings 0.175, 0.180 and 0.185 radians, matching the
0.005 rad/tick limit already traced in WindMgr. With
`BOTW_PRECIPITATION_WARM_WIND_TURN=0.005`, hold the captured
speeds and step the heading across the 25 warmup ticks,
ending at the mapped wind direction in 85916. This extrapolates
from two observed transitions into the preceding warmup.

| 85916 seeded viewer control | Pre-wrap XYZ MAE (mm) | Median / p90 screen-centre error (px) | HDR coverage IoU, full / bottom 240 rows |
| --- | ---: | ---: | ---: |
| Fixed direction | 4.39 / 1.17 / 23.47 | 0.74 / 3.17 | 23.6% / 13.7% |
| Turning direction | 0.94 / 0.38 / 0.11 | 0.21 / 0.46 | 65.6% / 55.9% |

All 302 visible quads still correspond. Within one screen pixel,
the turning-wind mask covers 96.8% of the native reference mask.
Shared-pixel HDR delta MAE remains 0.01736 linear RGB. After
the major placement fix, the remaining audit should compare
UV interpolation, fragment shading, target quantization and
scene-depth rejection. [Turning-wind HDR mask](../../captures/research-figures/hillside-near-rain-turn-overlap.png)

To reproduce, run `trace_precipitation_draws.py` with
`BOTW_RAIN_PARTICLE_INPUTS=1` for E13902 native and the
age-matched viewer near draw. Save `rain-input-native.json`
and `rain-input-viewer.json`. Save the native three-copy
uniform report as `rain-native-ep04.json` with
`BOTW_RAIN_DRAW_STATE=1` and `BOTW_RAIN_UNIFORM_VALUES=1`.
Save the viewer billboard report as
`rain-ordered-last-calc/post-vs.json` and export the native
billboards separately. Use [the cover exporter](../../tools/research/export_near_rain_cover.py)
for the sampled resources and
[the offline comparator](../../tools/research/compare_near_rain_cover.py)
with the readback and native billboard directories.

| Wii U capture | 2×2 box and 5-tap binomial MAE (R16_UNORM codes) | 2×2 box and 9-tap Gaussian MAE (R16_UNORM codes) |
| --- | ---: | ---: |
| Hillside rain 85916 (fit) | 36.52 | 0.48 |
| Snow snowfall 123839 (independent map) | 45.24 | 0.56 |

Use [`compare_sky_cover_filter.py`](../../tools/research/compare_sky_cover_filter.py)
with the two exported R16 files. The Gaussian uses sigma 1.75
quarter-map texels and clamped edges in each pass. Trimming 10 texels from every side gives 0.46 and 0.53 codes
MAE. Frames 85917 and 85918 have the same two texture hashes as 85916,
so their results are repeat checks. The Wii U threshold path and the
viewer use world XZ, but the view-dependent producer centre and
terrain source can still differ. The native archive offers several
shader variants. The weights above describe the measured approximation,
and the originating Wii U shader invocation remains unobserved.

The viewer now uploads the 192² unblurred map alongside the 96² receiver
map in the existing look texture. Each packed entry holds two source
rows as split high and fractional heights. This fits in unused
columns of the same uploaded rows and leaves the volume mask layout
intact. The full map retains 144 KiB of CPU height data. The nine-tap
filter adds 73,728 weighted taps whenever the asynchronous map rebuilds.
The uploaded row count and texture size stay the same. The
precipitation Vertex Shader reads the full map for the
custom-3 top-down gate; older quarter-only fixtures retain their
quarter-map gate for comparison. The receiver uses the nine-tap
approximation above. These changes do not resolve the producer centre
or terrain LOD residual.

#### Native rain Vertex Shader routes

Read the Cemu SPIR-V cache for native near VS `675d8d29d48f00f0`
and far VS `a3ae2415764e1942` (VS 57/56 in the native EFT archive).
Both read `uniformBlockVS7[93].xy`, which contains the near fade pair.
Neither reads `.zw`, which contains the far fade pair. The actual
85916 UBO holds (0, 6, 80, 100) for near E13902 and (5, 15, 80, 100)
for far E13925. The authored 80–100 m values are inert in these two
shader variants. The far shader also uses the effect LightAnalyzer
entries, with UV base 8.5 of 12 and the rain param track.

Use [`capture_rain_billboards.py`](../../tools/research/capture_rain_billboards.py)
with the six original or two viewer draw IDs and a fresh output
directory for each capture. Then run
[`summarize_rain_billboards.py`](../../tools/research/summarize_rain_billboards.py)
with the report and add `--viewer` for the renderer. Counts below
are quads with nonzero vertex alpha and a projected viewport
intersection, before scene depth and texture-alpha tests.

| Far rain, 85916 | Quads over three copies | Largest intersecting clip W (m) | HDR pixels at delta ≥ 1/256 |
| --- | ---: | ---: | ---: |
| Original | 293 | 185.08 | 2,568 |
| Previous viewer | 61 | 100.85 | 1,121 |
| Viewer with effect LightAnalyzer route | Same geometry | Same geometry | 1,365 |
| Viewer with both changes | 286 | 187.41 | 2,517 |

The near draw is unchanged at the measured HDR threshold. Far coverage
is still distributed differently. Rows 0–119 gain 1,290 changed
viewer pixels against 979 native, while rows 120–239 have 706
against 1,188. Near rain remains sparse in the bottom 240 rows. These
are screen-space residuals, separate from ground wetness and low haze.
The stationary 85917 original EP04 box and the corrected 85916 viewer
box have centres agreeing within 0.26 mm and exactly equal half-extents.
Varying the copy offset or emission count without a shader or input
discrepancy would overfit this frame's placement.

### Camera precipitation in fixed screenshots

Keep the registered camera, clock and preset for 85916 and
133790. Omit `--freeze-animation` for a live simulation control.
Screenshot mode independently fixes the time of day.
With `RUST_LOG=info,render::effects::elink=debug`, the rain
run selects `GameResident/FieldRain01` and the snow run selects
`GameResident/FieldSnow`. Both produce visible precipitation
with a moving simulation clock. With a paused virtual clock,
the spawn counters, particle age and travel remain at startup.
The live-control screenshots still show differences in rain
coverage and ground-level snow and haze.

For a frozen shot, add `--freeze-animation --warm-precipitation`.
The viewer advances only the selected Camera ELink precipitation
sets by the longest authored lifetime in fixed unit ticks. In the
85916 setup, `FieldRain01` produces 460 live particles after 25
ticks. In the 133790 setup, `FieldSnow` produces 225 after 50
ticks. Both produce visible precipitation in the captured screenshot.
The warmup keeps unrelated scene animation paused. Compare the
visible footprint and draw ordering with the native triplets
before using the sampled particle placements as a parity measure.

### Hillside clear far-fog control

Run `validate_day_night_stages.py` with
`BOTW_STAGE_HEIGHT_FOG_AB=1` for 78333. The viewer replay
independently replaces the height-fog alpha, RGBA, and 20–160 m
range with measured native inputs. The GLSL round trip and stock
restoration pass. All three variations leave the recorded errors
identical in 788 matched pixels beyond 120 m. Transmission is
20.09 UNORM8 codes MAE and Fog RGB is (0.05271, 0.04607, 0.01937)
MAE in linear units. Trace the distance and ad hoc fog terms for
this hillside view. The YFog parameter discrepancy is observable
in uniforms but does not explain this distant cohort.

Set `BOTW_STAGE_SCATTER_FOG_AB=1` for separate substitutions
of the original scatter A and ad hoc B parameters. In this
viewer capture, `Look[16].w` is 0.216919 and `Look[18].x` is
1.041016. The native B values in e30.w and e29.z are 0.086821
and 0.500000. The 788-pixel far cohort is the same as above.

| Viewer inputs replaced | Transmission MAE (UNORM8 codes) | Fog RGB MAE (linear) |
| --- | ---: | --- |
| None | 20.086 | (0.052714, 0.046069, 0.019371) |
| Scatter A parameters | 21.148 | (0.052939, 0.046649, 0.020757) |
| Ad hoc B strength | 1.788 | (0.007102, 0.007584, 0.004240) |
| Ad hoc B strength and shape | 1.558 | (0.000415, 0.001871, 0.002174) |
| Scatter A and ad hoc B | 0.383 | (0.000520, 0.002425, 0.003272) |

The tests keep the viewer's fog RGB inputs. The native B strength
explains most of the transmission error in this cohort. The
viewer needs the native runtime inputs before the change can be
enabled without reference state.

The JP v208 CPU path from `TempMgr` through the field palette
and `SKY_SetAdhocFogParams` associates the B strength with
air moisture. In this field preset the sky attenuation exponent
is floored at 0.5 and otherwise scales as moisture times 4.8.
An independent capture with `--air-moisture 8.682099` produces
`Look[16].w = 0.086792` and `Look[18].x = 0.5`, after FP16
storage. That override gives the independent renderer a scene
state input. Weather history remains open. The new
frame's 733-sample far cohort gives 6.40 codes transmission
MAE, down from 22.08 in the same build without the humidity
override. Linear Fog RGB MAE falls from (0.04803, 0.04285,
0.02071) to (0.00338, 0.00521, 0.00620). Run the snapshot
comparison with `BOTW_STAGE_CONTROL_SNAPSHOT` pointing at
the default-humidity viewer snapshot to keep a common cohort.
The earlier shader replays hold the other atmosphere inputs
fixed. This full render propagates the moisture through all
of its consumers.

The original 78333 presented PNG compared with the two viewer
PNG controls gives whole-image RGB MAE 12.53 at default moisture
and 15.17 at the native B-strength-derived moisture. These
raw metrics include HUD and actor differences. In the foreground
box `[640,1184) × [544,672)` the same switch changes MAE from
21.54 to 21.29. The saved common class-4 and depth cohort reports
10,171 native AO-active samples versus 5,861 viewer samples in a
union of 13,616. This keeps foreground contact coverage open even
after the far-fog buffer improves.

In that box, 1,190 native-active AO receivers have neutral viewer
AO. All 1,190 retain class 4 and stay within the existing receiver
depth tolerance `max(0.5 m, 0.02·z)`. Replaying the four rotated
depth samples from each snapshot and the baked 4×4 AO noise
reproduces the captured AO with 0.0252 native and 0 viewer code
MAE on this cohort. In 1,013 of those receivers at least one
native tap is at least 5 cm nearer than its receiver and at
least 5 cm nearer than the corresponding viewer tap. Replacing
only those taps in the viewer replay reduces the AO blue MAE
from 120.60 to 38.70 codes at corner (0,0). The largest candidate
is native half pixel (359,264) sampled by receiver (365,276),
with a 5.05 m native-vs-viewer depth gap. This identifies the
missing samples at the blockers even where the receiver agrees.

Native E6966 reduces the full D32 at (718,528) to that half
pixel. The full-resolution writer is E2614. Its depth changes
from 20.336 to 4.427 m, and the half-resolution class there is
10. The projected mesh is compact, within x=611–725,
y=522–560 and clip W=4.35–4.53 m, near the foreground actor.
Keep this blocker separate from the class-4 vegetation validation.

Restricting the substitution to taps that are class 4 on both
sides affects 409 receivers and reduces their enclosing
1,190-pixel cohort's AO MAE from 120.60 to 87.04 codes. The
strongest such tap is (370,273) for receiver (376,276),
7.730 m native versus 8.344 m in the viewer. The D32 writer at
full pixel (740,546) is E6069. It moves depth from 17.481 to
7.730 m. Its two packed byte attributes, RT0/1/3 outputs,
texture-free fragment shader, and vertex bindings for the
256² mow, 512² wide mow, 128² terrain summary and 320×64
wind swell match the DrawTurf signature also observed in snow.
[Nearer AO taps by blocker class](../../captures/research-figures/hillside-clear-ao-nearer-taps.png)

The independent `--grass-turf-probe` control reuses SI-GRS-12's
procedural template. It accepts roots from the baked grass-density
threshold and blends the two terrain-material mean albedos. For 78333,
render with the registered camera, `--terrain-deferred`,
`--freeze-animation`, and `BOTW_RENDERER_AO_CORNER=0,0`. Capture
the stock and probe variants separately. At the two Expand events
(E21393 stock and E22157 probe here), compare B in the same common
class-4 ROI, using the same depth tolerance for both variants.

| 78333 foreground AO cohort | Pixels | Stock MAE (UNORM8 codes) | Turf probe MAE (UNORM8 codes) |
| --- | ---: | ---: | ---: |
| Matched in both variants | 15,498 | 9.30 | 11.07 |
| Native active, stock neutral within that cohort | 1,198 | 120.30 | 119.53 |

The blocker at (370,273) remains at 8.344 m in both viewer runs,
against 7.730 m native. AO B at receiver (376,276) stays at 255
against native 41. Pixels with depth more than 5 cm nearer than
native inside the common class-4 box increase from 2,073 to 2,198.
This control adds depth at other positions while leaving the
diagnosed blocker absent. Keep the approximation opt-in.

[Hillside final images and foreground crops](../../captures/research-figures/hillside-turf-rain-controls.png)

Read E6069's `ufBlock_var` at byte 16 and the indexed draw to
trace this blocker upstream. The tile is 3×3 m at world XZ
(3180, −1653). Base vertex is 0, with consecutive U16 indices
starting at 19,200. At the bound 8-byte vertex stride, that
starts at byte 153,600, the second unsorted 6,400-triangle
template. The 1,515 submitted triangles contain roots in all
16 Morton bins. This draw takes a full-template prefix of
[0.23671875, 0.236875) by count, unlike the binned snow draws
below. Project the native post-VS triangles with the draw
viewport and test the sample at (740.5, 546.5). Four triangles
contain it. Triangle 1,448 of the unsorted template is nearest,
at 7.72994 m by reciprocal-W interpolation, matching the D32
readback. Template selection and prefix length are required
before tuning material or wind inputs.

The JP v208 default seed is traceable without replay.
Run [the RPX verifier](../../tools/research/verify_grass_scatter_rpx.py)
with the local update RPX and `--turf`. Virtual table base
`0x103381f8` resolves slot `+0xec` to
`0x03910b14`, which returns type 0. The shared constructor
calls `sead::Random::init` at `0x03909c44` for the RNG at
`sp+0x84`. If object seed `+0x60` is unset, the constructor
reads the seed from `0x10337f54 + 28*type`. Entry 0 is
`0x01234567`. The virtual call at `0x0390a1e0` passes this
same RNG address in r8 to slot `+0x104`, the Turf writer
`0x0390b01c`. There is a draw on this RNG at `0x0390a1a4`
before entering the writer. Check the other RNG consumers and
compare both generated templates against the capture before
assuming the default seed reproduces the bound buffers.

The paired-single instructions at `0x0390b320–0x0390b324`
multiply each pre-pack root coordinate by float32 1/6 and
then add 0.5. The clamp restricts both results to [0,1].
At `0x0390b510/0x0390b524` each is multiplied by 255, then
converted toward zero with `fctiwz`. The low bytes land at
vertex offsets 0 and 1 in XZ order.

[The independent template verifier](../../tools/research/verify_turf_templates.py)
reproduces both 153,600-byte unsorted buffers by SHA-256.
Each candidate consumes nine `sead::Random` words from the
main stream, starting at `0x01234567`. Draws 1–4 after the
selector produce two sine-branch Box–Muller coordinates.
The selector picks a cluster with multiply-high. Template 0
uses the unscaled Gaussian and a zero cluster offset.
Template 1 scales the Gaussian by 0.5 and adds one of five
centres generated with a separate `0x98765432` stream and
Gaussian scale 0.8. The phase is the high byte of draw 7,
counting the selector as draw 0. Draws 5–6 generate the signed
lean. Draw 8 contributes an independent 0.2 length variation.
The remaining length term is 0.8, scaled in template 1 by
`clamp(1 - 0.5 * length(gaussian), 0.2, 1)`.

The occupancy checks at `0x0390a1ec–0x0390a3a4` accept at most
one root at each `(packed_x & 127, packed_z & 127)`. Rejected
candidates still advance the stream. Template 0 consumes 8,176
candidates and template 1 continues the same stream for another
9,084. This resolves the CPU template generation. The tile's
runtime selection and prefix remain open. The GPU inputs can
be verified separately at E6069.

The bound native VS is `88107bbdc63f5927_0000000000000000`.
It samples the small mow map (256² RG8 UNORM), large mow map
(512² RGBA8 UNORM), and terrain summary (128² RGBA16 UNORM)
with linear filtering and Wrap in U/V. Wind swell is
320×64 R16_FLOAT, linear with Mirror addressing. All reads use
explicit LOD 0. The terrain UV is
`(2 * packedXZ/255 - 0.5) * VS[2].xy + VS[2].zw`.
The shader sets root Y to 800 times the filtered blue channel.

Inverting the recorded view projection for all 1,515 post-VS
blade bases gives 3.03 mm mean absolute height error versus
floating-point bilinear sampling of the captured texture.
Rounding the result to R16_UNORM codes gives 0.115 mm mean
absolute error, with one-code residuals at a small number of
roots. At triangle 1,448, native base Y is 301.64035 m,
corresponding to code 24,710. The reproduced root XZ is
(3182.12353, −1651.22941) m. This identifies the native
height source before recovering the independent producer
and tip deformation.

[The E6069 geometry verifier](../../tools/research/verify_turf_vertex_geometry.py)
generates the vertex templates, then runs the recovered native
deformation with the captured texture and uniform inputs. It
compares all 4,545 vertices against native post-VS clip points.
World-space MAE is (0.112, 0.086, 0.047) mm across XYZ.
The largest Y residual is 12.31 mm, about one R16_UNORM
height code. Both paths cover (740.5, 546.5) with four
triangles and select triangle 1,448 at 7.72994 and 7.73000 m.

The side offset is camera-facing, with width selected by
large-mow alpha. Geometry fades by `saturate(10*normalY - 6)`.
The tip direction combines packed lean, signed small-mow RG,
and two wind-swell samples projected through the wind basis.
The wind sample using `VS[0].yz` feeds the first basis row;
`VS[4].yz` feeds the second. Swapping those samples shifts tips
along wind by around 11 mm per X or Z axis in this capture.
The fixed draw establishes the vertex algorithm. For the live
viewer, next generate the 128² summary, share the mow and wind
inputs, and compare full G-buffer depth, albedo and AO.

The 128² summary in this draw is written earlier in frame 78333
by E117, E126, E129 and E138. These indexed draws use VS
`8f5670e2d6c21968` and PS `74316e470307edba_000000000001ff6d`.
The producer binds terrain arrays at PS0–2 with observed
dimensions and formats 64² RGBA8_UNORM, 1024² R16_UNORM,
and 512² RGBA8_UNORM. The captured fragment variant samples
height through PS1 and horizontal normal through PS2, and
interpolates two PS0 samples into its separate color output.
The consumer inputs are now traceable to a real terrain-summary
render pass. Next reproduce the producer sampling coordinates
and tile/layer selection using the independent terrain bake.

##### Independent terrain-summary depth control

E6069 reads a 128² ring with 0.375 m texel pitch and 48 m
period. The phase corner for this comparison is XZ
(3144, −1656) m. E117, E126, E129 and E138 each draw a
16×16 patch and use array layer 7 at mip 1 for the inner height
and mip 2 for the outer height. Layer 7 is a runtime array
page. The blocker reads near texel (101, 12), outside those four
patches, so its source is resident ring data.

On the 143 texels around that blocker, centering the finest
available LOD7 bake samples gives 5.66 mm height MAE, versus
12.80 mm on an endpoint-aligned grid. Applying the same
mapping over the whole ring gives 324 mm MAE. The error is
concentrated in parts of the ring whose page residency is
still unresolved.

The opt-in `native` variant of `--turf-fixture` generates both
6,400-record blade templates, samples height and finite-difference
normals from the viewer's bake, then writes the startup mesh to
the field G-buffer. It uses neutral mow and the fixed-camera
wind and material parameters. The captured geometry is the
reference; the renderer reads no captured geometry or textures.
The frame 78333 Vulkan control uses 1,515 records from template 1
at XZ (3180, −1653) m with `lean_xz` set to zero:

```json
{
  "tiles": [{"origin": [3180, -1653], "triangles": 1515}],
  "lean_xz": [0, 0],
  "native": {
    "template": 1,
    "eye": [3190.150879, 301.845490, -1652.333496],
    "summary_origin": [3144, -1656],
    "length_focus_uv": [0.662745118, 0.43921569],
    "wind_strength": 0.427971333,
    "wind_phase": 0.024166666,
    "sample_directions_xz": [[0.707106829, -0.707106709], [0.708173931, -0.706037939]],
    "wind_basis": [[0.707106829, -0.707106709], [0, 0]],
    "base_color": [0.082352944, 0.090196081, 0.035294119],
    "tip_color": [0.12, 0.22, 0.01]
  }
}
```

| Clear-frame measurement | Wii U | Viewer stock | Terrain-summary control |
| --- | ---: | ---: | ---: |
| Tap depth at half pixel (370, 273), m | 7.72993 | 8.34355 | 7.73646 |
| Expand B at receiver (376, 276), UNORM8 code | 41 | 255 | 13 |
| Expand B MAE over 1,198 contact receivers, UNORM8 codes | — | 120.303 | 118.231 |
| Expand B MAE over 15,520 matched ROI pixels, UNORM8 codes | — | 9.286 | 9.553 |
| RGB MAE over full screenshot, UNORM8 codes | — | 12.607 | 12.557 |

The common half-resolution ROI is `[320, 592) × [272, 336)`
with class 4 and depth agreement within max(0.5 m, 2%).
Contact receivers also require native Expand B below 255 and
stock Expand B equal to 255. The control recovers the primary
blocker to within 6.53 mm and darkens its receiver. It also
increases samples more than 5 cm nearer than native from
2,073 to 2,093. Investigate the tile submission and coverage
before replacing the default grass path. This fixed-camera
control provides no measurement of ongoing deformation cost.

The added tile changes 60 matched AO receivers. It improves
18 and worsens 42, including 40 whose native Expand B is 255.
The sum of absolute errors drops by 2,482 codes on native-active
receivers and rises by 6,624 codes on native-neutral receivers.
Use the [local signed-error footprint](../../captures/research-figures/hillside-turf-ao-footprint.png)
to locate the extra occlusion. Green marks reduced absolute
error and red marks increased error. The
[local presented-image comparison](../../captures/research-figures/hillside-native-baked-turf.png)
shows the tile's contribution at display scale.

##### Adjacent tile submission control

E6036–E6084 contains 17 matching submissions, 3,903
triangles and seven 3 m tiles. Six draws take a prefix of
template 1. The remaining eleven draw the tile at
XZ (3186, −1653) m in stable Morton order. Sort by the
interleaved two-bit coordinates
`clamp(floor((packedXZ - 64) / 32), 0, 3)`.
Both sorted 153,600-byte payloads match the captured SHA-256.
The eleven draws start at their respective bin boundaries.
All counts admit the same per-tile multiplier
`[0.089285714, 0.089449541)` in `floor(bin_size * multiplier)`.
The measurement covers this draw run. The CPU rules for
selecting the multiplier and visible bins remain open.

Each fixture tile may now specify
`native_draw: { first_triangle, morton_order, length_focus_uv }`.
Use a triangle offset relative to the selected template or
its stable Morton ordering. Export the ranges with
[`read_turf_draw_ranges.py`](../../tools/research/read_turf_draw_ranges.py).
For each 78333 draw, divide `first_vertex` by 19,200.
Quotients 1 and 3 select the unsorted and sorted templates,
respectively. Divide the remainder by 3 for `first_triangle`.
Use the reported triangle count, XZ origin and length focus.
The group shares the earlier control's
wind and terrain-summary parameters. It still uses the same
approximate normals, neutral mow and debug material colors.

| Common 78333 receiver cohort | Samples | Stock MAE | One-tile MAE | Seven-tile MAE |
| --- | ---: | ---: | ---: | ---: |
| All matched | 15,510 | 9.225 | 9.492 | 9.593 |
| Native AO-active, neutral in stock | 1,192 | 120.033 | 117.951 | 116.970 |
| Native AO-neutral | 14,318 | 0.000 | 0.463 | 0.654 |

All columns use the same Class/Depth cohort and UNORM8
Expand B error. Expanding the group raises the number of
changed native-neutral receivers from 40 to 58. The local
blocker stays within 6.53 mm, with the same receiver code
13 versus 41. Hold the default grass path and use the
per-draw controls to distinguish coverage errors from the
underlying grass material and terrain sampling.

#### Rainy hillside air moisture control

Frame 85916's native Pre-Shading E10343 has ad hoc B strength
0.5063931 and sky attenuation 2.4306872. The latter matches
the field-palette factor `4.8 * moisture`. Use the fixed-camera
85916 recipe at 09:00 with warmed precipitation, then repeat
with `--air-moisture 50.63931`. This supplies an observed
endpoint for the A/B. It does not determine the precipitation
history that reached that value.

| Measurement | Default | Fixed moisture |
| --- | ---: | ---: |
| Look 16.w, ad hoc B strength | 0.513184 | 0.506348 |
| Look 18.x, sky attenuation | 2.462891 | 2.431641 |
| Transmittance MAE beyond 120 m, UNORM8 codes | 1.26945 | 0.63021 |
| Fog RGB MAE beyond 120 m, linear | (0.001897, 0.002669, 0.001066) | (0.000328, 0.000511, 0.000308) |
| Full presented RGB MAE, UNORM8 codes | 9.1627 | 9.0141 |

The far cohort contains 887 samples matched in all three
captures. Between the two independent renders, Class, Depth
and Expand readbacks match byte for byte. Ad hoc B RGB and
Look 17's range and ground attenuation stay constant. The
[local screenshot comparison](../../captures/research-figures/hillside-rain-humidity-ab.png)
includes HUD and actors in the native image. This setting
reduces the far fog residual in the rain sample. The pair
still has visible foreground and atmosphere differences.

#### Snowy daylight cloud phase priority

Run `render_fixed_baselines.ps1 -Frame 142924` in
stock and registered modes. Use the same Vulkan
release build, assets, camera, clear weather and
09:05 clock. Registered mode applies the measured
`--cloud-shadow-offset -0.717248672,-0.063380493`.
Compare both PNGs with the local 142924 presented
image. In the sun-facing snow ROI (x=240–499,
y=270–689), RGB MAE is 65.73 with the stock phase
and 7.14 with the registered phase, in 8-bit codes.
Over the whole image, including the original game's
HUD and player, MAE is 36.85 and 11.47. The ROI
excludes the HUD and player.

The snow slope is mostly blue-shadowed with the
stock phase. The registered phase restores the
large sunlit foreground. The remaining daylight differences
include white foreground foliage and smaller
terrain-lighting differences. The snow-night
receiver and its localized haze and particles
require their own comparison.

Run `validate_snow_cloud_projector.py` with
`BOTW_SNOW_PHASE_HOLDOUT=1` to read native E11964
(133790), E11568 (142624), and E11337 (142924). Seed
the phase at 142624 and advance 300 ticks using the
saturated westward branch of the existing wind equation
(`k1 = 0.3 × 0.001`, `Δu = −1.75 × k1`). The result
is within 5.8e-9 cycles in U and 1.6e-9 in V of the
held-out 142924 capture. Rendering the predicted
offset produces identical RGB pixels to the
registered 142924 image. The westward saturated
step and capture-ID delta are test inputs. The
earlier 133790-to-142624 check has a 0.00210-cycle
residual, about four such ticks. Absolute cold-start
phase and preceding wind history remain open.

#### Snowy daylight ad hoc surface fog

In 142924 the native pre-shading pass binds ad hoc surface fog
RGB (0.39711, 0.80952, 0.88356), strength 0.60000 and inverse
range 0.00333333 m⁻¹. The viewer clear control binds RGB
(0.39575, 0.80664, 0.87988), strength 0.02499 and inverse
range 0.00333398 m⁻¹. The native env block and the viewer's
look texture give these values before composition. The viewer
`fog_strength` consumes palette strength and per-climate moisture.

For a one-variable Vulkan A/B, temporarily replace the alpha
in `SkyDome::surface_texels` with 0.6 and repeat the clear control
with the same camera and 09:05 clock. On 81,916 matched field
samples, fog RGB MAE falls from 0.08489 to 0.00550 in linear
units and transmission MAE from 25.10 to 1.53 UNORM8 codes.
Expand R stays at 1.78 codes, pre-shading shadow R stays at
156.32 codes, and display-input HDR RGB MAE falls from
0.55268 to 0.49959 in linear units. The alpha override is an
experiment. The production source uses its normal palette and
moisture inputs. Trace the native writer and the remaining
pre-shading and HDR differences independently.

Use pattern `renderer-weather-scaled-%d_capture.rdc` to compare
the weather-scaled runs and `renderer-weather-scaled-%d-clear_capture.rdc`
with `BOTW_DAY_NIGHT_FRAMES=142924` for the additional clear control.
The isolated fog experiment uses `renderer-weather-adhoc-%d_capture.rdc`.

### Snow-day cloud projector and wind-driven fog

The native shadow gap appears after Expand. At half pixel (272, 237),
both paths write 255 in Expand red. Native pre-shading E11337
still writes 255, while the previous viewer writes 17. Shader
debugging traces those values to projected cloud-mask samples of
1.000000 and 0.066316 at different UVs. The 1024×1024 BC4
mask matches between the paths at all 11 mips.

The native fragment reads the projector's W, U and V rows from
`uf_remappedPS[22..24]` and `proj_shadow_off` from
`[27].z` (0 in this frame). At the world origin the unshifted
projector UV is (0.5, 0.5). Dividing U.w and V.w by W.w and
subtracting 0.5 yields the native translation, in texture repeats.
Run [validate_snow_cloud_projector.py](../../tools/research/validate_snow_cloud_projector.py)
to recover it from this capture. For the fixed sky and camera set
`--cloud-shadow-offset -0.717248672,-0.063380493` alongside the
clear control. The flag seeds the live cloud projector's existing
drift; `--freeze-animation` holds it for the comparison.

The local JP v208 RPX provides a second independent change. In
`TempMgr`, `0x0365d9f4` calls the climate FogType getter
`0x036774b4`. When FogType is nonzero, `0x0365da04`
calls the world wind getter `0x03672fe8`. Through
`0x0365da3c` the new target is
`60 * max(wind_mps/10, 0) + retained_weather_moisture`.
The divisors and multipliers are at `0x10301538` and
`0x1030153c`. For ordinary climates the target still uses
the random regional humidity. The hour-5–9 bias at
`0x0365d368..0x0365d38c` is skipped for FogType 1.
The Switch decompilation exposes the same bias guard in
[`TempMgr::calcRandomMoisture`](https://github.com/zeldaret/botw/blob/master/src/KingSystem/World/worldTempMgr.cpp),
while the wind formula here comes from the Wii U executable.

The existing weather timer supplies 15 angle degrees after rain
and 0.5 after snow (one game hour and two game minutes).
The renderer shares this table between bloom and humidity. In this
frozen dry baseline the climate's 10 m/s wind gives a 60% target,
which reaches the surface-fog look texel as 0.600098 in FP16.
The renderer now starts runtime moisture at zero and chases the target
by 0.01–0.1 percentage points per 30 Hz frame. A scene started with a
frozen clock still initializes at its target to make readbacks repeatable.
The deterministic initial wind, native RNG state, and weather-arrival
timing remain open (SI-SKY-12). Fixed-camera images do not validate the
live humidity trajectory.

| Controlled viewer case at 09:05 | Pre-shading shadow R MAE, 8-bit codes | Fog RGB MAE, linear | Display-input HDR RGB MAE, linear |
| --- | ---: | ---: | ---: |
| Clear control | 156.3235 | 0.08489 | 0.55268 |
| Native cloud offset | 2.0341 | 0.08489 | 0.16915 |
| Wind-driven fog | 156.3235 | 0.00581 | 0.48934 |
| Both changes | 2.0341 | 0.00581 | 0.14270 |

All four use 81,916 matched class-4 half pixels and Expand R
MAE is 1.7806 codes. The combined run's transmission MAE is
2.8414 codes against 25.0998 in the original clear control.
The screenshots recover the large bright slope and the blue haze
in the shaded valley. They still differ in snow-surface vegetation,
the player and far geometry. Use the stage numbers for a
same-camera lighting comparison.

A new Vulkan run of the registered recipe on the current renderer
retains 81,916 depth-matched samples. Pre-shading shadow R MAE is
2.0623 codes and display-input HDR RGB MAE is 0.10284 linear.
The unregistered run remains a separate test of the default live
cloud placement. It shows the large brightness error when the
capture's independent cloud phase is left unaligned.

Run the same stage validator with
`BOTW_RENDERER_CAPTURE_PATTERN=renderer-weather-registered-%d_capture.rdc`
and `BOTW_DAY_NIGHT_FRAMES=142924` for the combined case.
Set `BOTW_SNOW_VIEWER_CAPTURE=renderer-weather-registered-142924_capture.rdc`
for the projector validation to read the combined viewer's fog texel.

### Snow-day foreground vegetation

The registered snow-day comparison still lacks the tall white foreground
blades. Pixel History at (354, 576) finds E5158, primitive 9, writing
the bright foreground into RT1. Its vertex stage uses two packed
`R8G8B8A8_UINT` attributes in an 8-byte stride, with VS texture
slots 0–3 bound to the 256² mow, 512² wide mow, 128² terrain summary
and 320×64 wind swell maps. The fragment has no sampled resources.
This signature and the RT0/1/3 writes match program 3 of
`uking_flower_turf` in the JP v208 flower archive. In
`Model/Terrain.sbfres`, shape `TeraFlower/DrawTurf__Turf` uses
material `Turf`, which assigns that shader. Earlier
`DrawCross` draws bind the separate 256×128 alpha atlas.

E5107–E5329 contain 75 draws of this pipeline across 18 tiles of
3×3 m, with 2,860 triangles. Run
[validate_snow_turf.py](../../tools/research/validate_snow_turf.py)
on frame 142924 to discard the turf fragment during replay. The
A/B changes 56,633 camera-depth pixels, including 16,011 in the
foreground rectangle x=[140,545), y=[470,685). Within the same
rectangle 5,524 G-buffer albedo RGB pixels change. The tall white
strands vanish in the saved final image. Shorter scatter is still
visible, so the next pass should reproduce the 3 m turf before
adding other ground detail.

The JP RPX relocations at `0x103382fc` and `0x10338304`
refer to vertex construction `0x0390b01c` and index writing
`0x0390b630`. The per-variant vertex count includes the 6,400
factor at `0x0390ae48`; the index count includes the 19,200 factor
at `0x0390aed4`. E5158 draws 29 triangles using indices
24993–25079 and base vertex 38400. Each template contains 6,400
triangles before binning. Sorting by the same 4×4 Morton rule used
by DrawCross reproduces the two sorted regions through the last
referenced vertex. All 75 draws are contiguous bin prefixes, with
one compatible length multiplier interval per tile. E5158 uses
29 of bucket 3's 504 triangles. The shared ratio for that 3 m tile
lies in [0.0577617, 0.0580645).

The generator can reuse the existing `sead::Random` step at
`0x030c499c`. Its first four draws at `0x0390b0fc`,
`0x0390b118`, and the branch pairs at `0x0390b198/0x0390b1b4`
or `0x0390b210/0x0390b22c` feed two Box–Muller samples.
`0x10338084` and `0x10338088` hold `-2` and `2π`.
There are later random draws for the remaining packed attributes.
The float constants used by the packing block at `0x0390b4f0`–
`0x0390b570` include 255 and 127. Verify the remaining draw order
and quantization against the unsorted template before comparing
the binned index lists.

The replay audit checks all 12,800 triangles in the two unsorted
templates. The first six bytes are shared by all three vertices of a
triangle. The final two bytes form the signed corner pairs
`(-127, 0)`, `(127, 0)`, and `(0, 127)`. The translated vertex
shader reads the first attribute as UNORM8 and the second as SNORM8,
despite the Vulkan vertex declarations using UINT. It starts the
world-space root with `tile_xz + tile_size * (2 * packed_xz / 255 - 0.5)`.
The vertex stage samples four textures at LOD 0, with two lookups
into the wind texture and one into each other texture.

The same audit reads the 29 E5158 post-VS triangles in remapped
index order and recovers view-space distances from the captured
projection. Their base widths have min/median/max
**0.03344 / 0.03397 / 0.03448 m**. Base-midpoint to tip distances
are **0.10057 / 0.29096 / 0.44077 m**. Use these measured dimensions
before comparing depth and albedo. The 24-byte native triangle input
could be reduced to one six-byte payload with implicit corner IDs in
an independent renderer. That byte count describes the input
representation. GPU bandwidth and time would need separate profiling.

#### Independent live turf

The fixed-camera viewer can draw independent procedural blades with
`--terrain-deferred --turf-fixture <json>`. Generate the local JSON
with `BOTW_SNOW_TURF_EXPORT_FIXTURE=1` when replaying the native frame.
It stores per-tile origins and submission counts and the median
horizontal-to-vertical lean from E5158. The renderer generates all
blades from its own baked terrain and a deterministic random stream.
The vertex shader advances with the existing grass wind clock. The
new geometry writes camera depth and RT0/1/3 before Expand. Its
fragment has no texture binding.

SI-GRS-12 covers the procedural root distribution, blade
dimensions, simplified wind, frost albedo and foliage normal/gloss
in this diagnostic. The neutral albedo uses the native median on
shared coverage after conversion from sRGB8 to linear. This is a
fixed-scene reference value. Per-blade tint and the full
terrain-summary, wind, tile selection and density writers remain
open. The fixture leaves normal scene startup unchanged.

For the registered 142924 camera, use the clear 09:05 run with the
same projection and cloud offset as above. Set
`BOTW_SNOW_TURF_VIEWER=renderer-snow-turf-aligned-142924_capture.rdc`
to compare the viewer to the Wii U capture. The viewer draws 2,860
triangles in 18 batches (E11921–11938). The reference draws the same
total in 75 batches. Post-VS values below cover the complete draw set
on each side. The shared foreground rectangle is x=[140,545),
y=[470,685). Depth coverage comes from disabling the Wii U turf or
comparing the viewer's camera depth directly before and after its
turf draws.

| Measurement | Wii U | Viewer |
| --- | ---: | ---: |
| Median base width (mm) | 34.006 | 34.008 |
| Median base midpoint to tip (cm) | 21.87 | 27.06 |
| Median screen lean from vertical (degrees) | 23.19 | 17.39 |
| Turf depth coverage in the foreground (pixels) | 16,011 | 14,946 |
| Median RT1 RGB on shared coverage (sRGB8) | 183 / 183 / 183 | 180 / 180 / 180 |

Only 2,427 pixels are covered by turf on both sides. On that overlap,
linear view-depth MAE is **0.316 m** and per-channel albedo MAE is
**16.61 sRGB8 codes**. The first procedural run yielded 7.92° median
screen lean and 36.46 albedo codes over a different overlap set of
3,160 pixels. Aligning lean and the neutral albedo improves the
visible direction and tone. The per-blade distribution and height
profile remain prominent residuals. Check the native density and
cluster inputs and the shorter scatter draws before refining
sub-pixel turf rasterization.

#### Spatial coverage and the shorter scatter layer

The 18 turf tiles have 288 possible Morton bins and 75 submitted
prefixes. A tile at (-3678, -2799) submits 344 triangles in bin 0
alone. The new fixture optionally records 16 submission counts per
tile. The viewer samples independently within each submitted
bin's decoded interval. Its blade lengths, leaf shader and material
match the previous viewer control. The counts are capture controls.
The runtime selector and the nonuniform distribution within a bin
remain to be recovered.

| Turf spatial measurement for 142924 | Whole-tile sampling | Per-bin sampling |
| --- | ---: | ---: |
| Viewer foreground coverage (pixels) | 14,946 | 15,145 |
| Coverage intersection with Wii U (pixels) | 2,427 | 3,369 |
| Absolute coverage error (pixels per 16×16 screen cell) | 47.44 | 41.33 |
| Depth MAE on the corresponding intersection (m) | 0.316 | 0.305 |
| Albedo MAE on the corresponding intersection (sRGB8 codes) | 16.61 | 17.12 |

The screen-cell error includes partial cells on the rectangle
boundary. Each intersection uses the sampled positions from its own
run. Run the comparison against `renderer-snow-turf-binned-142924_capture.rdc`
to reproduce the per-bin row.

The layer starting at E4467 uses the existing DrawCross templates.
The generated records match 18,432 bytes of the two original
templates, and both reordered copies match. One whole template
and 165 bin-prefix draws cover 20 tiles of 10 m. All nine authored
`GrassCrossAlb` BC3 mips match the locally baked texture. The
32×128 atlas used by the other scatter group at E4967 is distinct.

With `BOTW_SNOW_SHORT_SCATTER=1`, the suppression experiment
reports the following changes against the final field buffers and
presented image in the same foreground rectangle.

| Disabled group | Full-frame depth pixels | Foreground depth pixels | Foreground albedo RGB pixels | Foreground display RGB pixels |
| --- | ---: | ---: | ---: | ---: |
| E4467 DrawCross | 32,878 | 1,432 | 239 | 10,824 |
| E4967 alternate atlas | 2,465 | 0 | 0 | 0 |

To reconstruct the DrawCross batch, use
[validate_native_ao_grass.py](../../tools/research/validate_native_ao_grass.py)
with `BOTW_CROSS_CARD_SCENE=snow`, `BOTW_DAY_NIGHT_DIR` set to
the original capture directory, and `BOTW_CROSS_CARD_FIXTURE` set
to a local output JSON path. Point `BOTW_CROSS_CARD_ASSETS` at a
bake with the authored grass atlas to verify its mips. Pass the
generated JSON to `--cross-card-fixture` alongside the turf fixture
and the same snow-day camera and time.

The combined capture `renderer-snow-turf-cross-142924_capture.rdc`
contains one live DrawCross G-buffer batch, E13426, with **4,446
generated cards**. Suppressing only its renderer fragment shader
changes **1,955 foreground depth pixels** after both vegetation
layers have drawn. Wii U changes 1,432, with 108 pixels in common.
On that common coverage the depth MAE is **0.349 m** and RT1 albedo
MAE is **17.26 sRGB8 codes**. The same template and mip content are
verified upstream. The measured overlap leaves significant runtime
geometry or alpha-coverage differences, including the existing
terrain-summary and wind substitutions in the DrawCross viewer.
The combined display still shows warm glints on the lit slope and
sharper dark bands in shadow. Keep the combined capture as a control
for separating these visible color and coverage differences.

#### DrawCross root height and terrain lookup

[validate_snow_cross_vertices.py](../../tools/research/validate_snow_cross_vertices.py)
pairs post-VS vertices from the 576-card native E4467 tile at
`(-3680, -2810)` with the first 576 cards of the equivalent viewer
batch. This is a full-template draw on each side. The original
fixture exporter inserts the tile first, and the viewer preserves
its card order. The report selects the 42 native card roots in the
foreground rectangle and measures the corresponding viewer
vertices before alpha testing.

The baseline root midpoint agrees in world X and Z within
0.08 mm mean absolute error per axis. The viewer is **13.10 cm
lower** on average. The tips are similarly low by **13.13 cm**.
The root error in screen Y is **17.14 px MAE**. Cemu's projected
position and the independent view are converted to world space
using the known camera. This comparison localizes the visible
shift to the vertex inputs or deformation.

The original vertex shader samples binding VS1, a 160×160
RGBA16 UNORM summary. The world-space terrain height is the
bilinearly filtered B channel times 800 m. For this tile the
sample coordinate is
`0.0625 * ((world_xz - tile_xz) / 10) + u[2].zw`, with repeat
addressing. The same replay reads the summary and checks its
decoded height against the two base vertices. Its native root
height MAE is **3.18 mm**. The viewer uses an independently
synthesized summary from baked height tiles.

In a separate 42×42 texel-center patch around this tile, the
baked-height samples using the existing 255-interval span are
**0.1365 m lower** on average. Moving the bake probe by half a
LOD7 sample interval along +X (125 / (2 × 255) m) gives
**0.0220 m MAE**. A 256-interval span tested independently gives
**0.0902 m MAE** on the same patch. Over a wider 78×78 patch the
half-sample +X check rises to **0.0749 m MAE**. This supports
testing the local sampling phase. The writer's actual origin
rule and behavior at LOD transitions remain open.

The optional `summary_sample_shift_m` pair in a DrawCross
fixture moves only the synthesized terrain lookup, leaving the
card anchors, atlas and camera in place. Omit it for the existing
behavior. For the snow-day test, copy the existing DrawCross
fixture, add `[0.2450980392, 0]` and set
`BOTW_SNOW_CROSS_VIEWER=renderer-snow-cross-shift-142924_capture.rdc`
when comparing post-VS output. This is a local A/B under SI-GRS-11.

| Snow DrawCross 142924 | Control | Shifted terrain lookup |
| --- | ---: | ---: |
| First tile, foreground root height MAE (cm) | 13.10 | 0.98 |
| First tile, foreground root screen Y MAE (px) | 17.14 | 1.23 |
| First tile, median normal angle error (degrees) | 0.66 | 0.74 |
| First tile, vertex atlas V MAE | 0.00146 | 0.00051 |
| Viewer foreground depth pixels, 4,446 cards | 1,955 | 1,765 |
| Native/viewer shared foreground depth pixels | 108 | 604 |
| Depth MAE on each run's intersection (cm) | 34.93 | 0.91 |
| RT1 RGB MAE on each run's intersection (sRGB8 codes) | 17.26 | 8.77 |

The native footprint covers 1,432 pixels. Depth and RGB errors
are conditional on the intersection, which changes between runs.
The A/B leaves the blade anchors' XZ unchanged and changes the
sampled height and normal. A large geometry-input residual is
confirmed at this scene. The different sampling support across
LOD levels and the visually apparent warm glints and dark bands
remain open for the terrain writer and material checks.

Run the short-scatter comparison again with
`BOTW_SNOW_CROSS_ALPHA_AB=1` to replace both DrawCross fragment
programs with an empty shader. The depth test and the other
geometry stay active. The shifted viewer and native foreground
footprints intersect at **16,083 of 22,703 union pixels** with
alpha discard disabled (70.8% IoU). With normal cut-out the
intersection is **604 of 2,593 union pixels** (23.3% IoU).
This measures how much of the residual is exposed by cut-out.
It does not identify whether the cause is the remaining projected
offset, mip selection, interpolation or the fragment calculation.
Trace an affected leaf fragment on the shifted capture before
changing its alpha threshold.

#### Matched DrawCross fragment replay

[validate_snow_cross_fragments.py](../../tools/research/validate_snow_cross_fragments.py)
uses the first 576-card tile from native E4467 and viewer E11949
with the shifted terrain lookup. Run from the repository root
with the same `BOTW_WEATHER_ROOT`, `BOTW_FOG_OUT` and
`BOTW_SNOW_CROSS_VIEWER` used for the vertex comparison. The
GPU atlas bytes match at all nine BC3 levels. Both Vulkan samplers
use linear minification and magnification, point mip selection
and repeat addressing. LOD bias is zero on both sides. The
sampler maximums are 13 and 32, beyond the nine authored mips.

The CPU survey treats each matching triangle and pixel center as
one candidate in the foreground rectangle. It estimates projected
coverage and perspective-correct UVs. Quad finite differences
approximate the implicit mip, and repeated bilinear sampling of
the BC3 alpha applies `(alpha + 0.2) * slope >= 0.5`. This
calculation does not resolve other cards or scene depth and can
count the same screen pixel more than once. Then replay the
common-coverage cases with the viewer's projected vertices and
native varyings, and with the native projection and viewer varyings.

| Difference among the 2,253 modeled cut-out disagreements | Triangle–pixel candidates |
| --- | ---: |
| One projection does not cover the pixel center | 958 |
| Both cover it, swapping only projection flips the decision | 1,276 |
| Either input swap flips the decision | 3 |
| The two input swaps are both needed | 16 |
| Swapping only varyings flips the decision while swapping projection does not | 0 |

For the strong case at (403, 470), primitive 8, the actual debug
alpha is **0.988281** native and **0.000000** in the viewer.
The native UV is (0.344931, 0.128474), and the viewer UV is
(0.341171, 0.119757). Both slopes are 1.0. The estimated LODs are
0.086 and 0.094 and the mip 0 readback matches the alpha on each
side. The native shader passes and the viewer shader discards.
Interpolating the native vertex varyings on the viewer's
projected triangle still yields alpha 0.0. On this sampled tile,
the leading residual is geometric registration. Retain the
observed UV/alpha behavior as a regression for the summary
writer work.

The inverse case at (402, 472), primitive 9, also selects mip 0:
the native shader discards at alpha 0 and the viewer passes at
0.835935. At (491, 477), primitive 267, the sampled alpha matches
mip 1 on both sides and Pixel History confirms the inverse
decision. At (418, 502), primitive 139, the alpha readback matches
mip 2 on both sides and only the native fragment passes. Of the
six examples selected for GPU readback, five match a unique common
mip. The viewer alpha at (222, 475) is consistent with both mips 0
and 1, so the level cannot be read from alpha alone there.

At (224, 497), primitive 21, both sampled values instead match
mip 3. The CPU derivative calculation predicted mip 2 and a
pass/discard disagreement in this sample. Pixel History shows
that both shaders discard. Keep the survey as a scoped estimate,
with the per-fragment GPU verification as the stronger criterion.

#### Cross-scene terrain-summary origin and native writer

[compare_grass_summary_origins.py](../../tools/research/compare_grass_summary_origins.py)
inverts the consumer's 160×160 repeat-addressed transform to
place texel centers on the world 1 m grid. It compares B times
800 m with the finest available baked height tile in a 64×64 m
square around each captured eye. It removes missing and invalid
heights and samples within two baked source texels of a tile
edge. The selected bake level describes the independent
asset lookup. It is distinct from the original GPU mip and
from the world span of the source tile used by the writer.

| Capture and local bake level | Samples | 255 intervals, current (cm MAE) | 255 intervals, +½ X sample (cm) | 256 scale, −½ sample on both axes (cm) |
| --- | ---: | ---: | ---: | ---: |
| Snow 142924, LOD7 | 4,096 | 13.78 | 5.33 | 8.27 |
| Hateno clear 4188, LOD8 | 4,032 | 6.73 | 5.69 | 4.83 |
| Hateno clear night 12902, LOD8 | 4,032 | 6.73 | 5.69 | 4.83 |
| Movement frame 100801, LOD7 | 4,096 | 12.30 | 27.70 | 2.07 |

The snow shift does not transfer even to a second patch with
the same bake LOD. Keep it local to the snow diagnostic. The
256-scale result also varies across scenes. These are tests of
candidate coordinate conventions against the live summary.

`GetUsage` identifies the native summary color-target writers
at E126/129/138/141 in 142924 and E151/154/163/166 in 4188.
They bind an R16 UNORM height array at PS1 with a 1024² base
level, eight layers and four mips. Other bindings carry the
64² RGBA8 inputs and the 512² RGBA8 input. The shader records
height in B of the 160² RGBA16 UNORM target.

In its translated fragment program, the first two components
of Sem0 become the local primary-tile coordinate after
`local = Sem0.xy * u[0].xy + u[0].zw`. Primary height uses
`local * u[2].xy + u[2].zw`, array layer `roundEven(u[1].x)`
and explicit mip `u[1].y`. The secondary contribution is
`saturate(max(abs(local.x - 0.5), abs(local.y - 0.5)) * u[4].z + u[4].w)`.
The shader samples the secondary height above weight 0.01.
It transforms the primary-local coordinate by u[3] and then
u[6], selects layer and mip from u[5], and mixes the two
R samples into B. Branch selection and source coordinates are
checked with DebugPixel under `BOTW_SUMMARY_DEBUG_WRITERS=1`.

Thirty DebugPixel probes in the two Hateno frames and the
movement capture agree with the coordinate reconstruction,
array layers and explicit GPU mip. The computed height agrees
with the recorded B channel to about one R16 code. At night
E190 pixel (39,16), the trace reads layers 7 and 6 at GPU mip 2.
The inferred secondary weight is 0.1727. The two heights are
only one code apart there, so this validates the two sample
coordinates and branch without tightly constraining the weight
from B alone. The snow frame identifies the writer bindings
without yielding a usable post-VS probe in these selected draws.

The change in primary-local coordinates per 1 m summary texel
gives a **125 m** source span at Hateno E163/166 and E190/193, and
**250 m** at movement E145/148. At the sampled Hateno locations a
62.5 m tile is available in the bake. Choosing the finest baked
tile everywhere therefore differs from the observed writer.
On the matched interior Hateno patch, switching to the 125 m
parent and keeping the 256-scale centered lookup reduces the
MAE from **4.81 to 2.84 cm**. The equivalent parent substitution
in the movement patch increases it from **2.08 to 2.51 cm**.
The patch includes multiple coordinates and may outlast a
single update draw. Preserve both the source selection and the
coordinate transform as variables.

PS1 uses repeat addressing on both axes and linear filtering
within the explicitly selected mip. Reducing captured primary
UV modulo one and applying the same texel-center convention to
the covering bake tile at the observed source span gives mean
absolute errors of **0.38 cm** (10 samples, Hateno day),
**0.48 cm** (10, Hateno night), and **1.45 cm** (8, movement),
compared with the original shader's primary sample before blending.
These matches support the coordinate convention at the measured
points.

At Hateno night E190 and E193, the secondary UV derivative
is half the primary derivative. Both inputs use GPU mip 2, but
the matched terrain tiles are **125 m** LOD7 `5700001B5D`
(layer 7) and **250 m** LOD6 `56000006D7` (layer 6).
The latter is the spatial parent of the former. Sampling the
baked parent at the recorded secondary UV gives mean absolute
errors of **0.10 cm** at E190 and **1.02 cm** at E193
(two samples each). This supports child-to-parent height blending
in these draws. In the movement capture, the primary itself is
layer 6 and matches a different 250 m tile, `56000006CD`.
Array layer and source world tile should therefore be tracked
separately across locations.

In consecutive movement frames 100801–100803, the summary
transform stays fixed and all 30 traced primary samples use
layer 6, mip 2, with a 250 m world span. None of the selected
points enter the secondary branch. Where the bake lookup is
interior, the matching source tile beats both neighboring
candidates at all 26 points. Per-frame mean absolute errors
are 1.45, 0.97 and 0.64 cm. The closest wrong tile across all
these comparisons differs by 1.06 m.

Within **one draw** (100803 E195), layer 6 at mip 2 reads
world tile `56000006C7` near wrapped V=0.986 and
`56000006CD` near V=0.046. The matching tile errors at those
points are 0.2–1.1 cm, and alternate tile errors are at least
9.17 m. With `BOTW_SUMMARY_HASH_ATLAS=1`, direct RenderDoc
readback of layer 6, mip 2 has the same SHA-256 at every one of
the 12 writer events in these three captures (`be72dfaaeb68…`).
An unchanged array layer can therefore contain contributions
from multiple world tiles. Resolve residency per UV region
and subresource, and use captures with larger camera displacement
to observe summary recentering independently from the child/parent
blend.

Across movement captures 77229, 97432 and 100801, the eye
moves about 205 m in XZ and the first DrawCross consumer uses
three different local tile origins. The apparent offset changes
disappear when converted to world UV. For each axis,
`phase = frac(offset - origin * scale / span)` is 0.5 within
0.000009 (under 1.5 mm at 160 m). The B-channel contents differ
between all three captures. The consumer therefore keeps a fixed
world-to-summary phase even when the sampled height content changes.
Frame 97432 has no writer event prior to the consumer in this
capture. The evidence supports a fixed world-aligned ring
addressing scheme. The update window extent and scheduling remain
open.

#### Incremental height-summary writer coverage

Use `BOTW_SUMMARY_EXPORT_HEIGHT=1` for the consumer's raw B channel
and `BOTW_SUMMARY_RASTER_BOUNDS=1` for the submitted post-VS
instance bounds. The snow day/night pair (142924/133790) and the
hillside clear/rain pair (78333/85916) agree at all 25,600 B
texels in each pair. The consecutive movement frames 100801–100803
also have the same B channel, yet each submits four 16×16
update quads, totaling 1,024 texels of disjoint geometrical
coverage per frame. The camera moves only centimetres.

The E145/E111/E192 sequence advances 16 texels in X each
frame. E148/E114/E195 crosses the horizontal wrap seam and
advances 16 texels in Y; each draw contributes two visible
8×16 pieces in different post-VS instances. In snow day
142924, the visible quads of E126, E129, E138 and E141 all
come from instances other than zero. Pixel comparisons alone
can miss equal-value redraws. These observations establish the
incremental raster footprint; the CPU scheduling order and
the dirty-region policy across larger displacements remain open.
Frames 97432 and 100801 are 16.25 m apart and differ at 11,586
B texels, with 6,364 differing by more than one R16 code. These
captures are nonconsecutive, so the final byte difference cannot
assign those changes to the four draws in frame 100801.

#### Recorded summary A/B for snow DrawCross

For the 142924 fixture, set `summary_rgba16` in the unshifted
DrawCross JSON to a local path relative to that JSON. The input
is the original 160×160 little-endian RGBA16 summary exported by
`compare_grass_summary_origins.py` with
`BOTW_SUMMARY_EXPORT_RGBA16=1`. The renderer repeats it
at a fixed world phase of 0.5, filters R/G and B bilinearly, and
decodes the normal and height. This is a diagnostic under SI-GRS-11.
Templates, tile selection, wind and raster still run in the renderer.

The Vulkan compare used snow camera 142924, the same 4,446
procedural cards, and the same foreground rectangle as the local
sample-shift trial.

| Measurement | Shifted baked summary | Recorded summary |
| --- | ---: | ---: |
| First-tile root screen Y MAE (px) | 1.23 | 0.31 |
| First-tile root height MAE (cm) | 0.98 | 0.23 |
| Foreground depth coverage shared with Wii U (pixels) | 604 | 1,103 |
| Foreground depth MAE on overlapping pixels (cm) | 0.91 | 0.21 |
| RT1 RGB MAE on overlapping pixels (sRGB8 codes) | 8.77 | 2.73 |

The recorded-summary run overlaps 1,103 of 1,432 native foreground
depth pixels with alpha testing enabled. Its own footprint is 1,694
pixels. The comparison confirms that the summary accounts for much
of the residual short-card position and albedo coverage mismatch.
Warm glints and dark bands remain visible in the final image, and
the taller turf remains a separate coverage gap. Use this run as
the matched-input control when testing runtime summary reconstruction.


#### Baked snow turf probe

Add `--snow-turf-probe` to the registered 133790 or 142924 command with
`--camera`, `--screenshot` and `--terrain-deferred`. The probe emits a
bounded start-camera neighborhood. It samples at most 64 candidates per
world-aligned 3 m cell in an eight-cell disk. Each cell has a stable
world-coordinate seed. Candidate material selection uses the sampled
terrain blend. A selected `Snow_*` material supplies blade albedo from the
baked material mean. Roots and normals use the baked heights, and blades
reuse the turf wind and G-buffer path above. The same camera and assets
give the same geometry across weather and time. Use the measured
`--turf-fixture` as a separate control.

The 18 native reference cells fall in snow bake tile `5700000C86`.
At nine evenly spaced interior points per cell, nearest MATE records
show 91.8–100% `Snow_SnowPowder_A` coverage per cell, with
`Rock_LargeCliff_C` supplying the remaining blend weight. SI-GRS-TURF-SNOW
uses snow material as an eligibility proxy. Candidate count and radius
bound startup work. Native tile selection, density and tint still
require tracing. Both registered times render the 197 cells from
baked inputs. The snow-day Vulkan replay reports 11,964 Post-VS
triangles. In the existing foreground ROI, the probe writes visible
depth at 4,335 pixels compared with 16,011 for the original, with
897 pixels in common. Median overlap albedo is (149, 148, 148) in
the viewer versus (182, 182, 182) in the native surface. This exposes
the coverage and texture-input gaps without relying on captured geometry.
Set `BOTW_SNOW_TURF_INDEPENDENT=1` for this readback.

A density A/B changed the baked candidate budget from 64 to 160 per
3 m cell, using the mean of the 2,860 blades observed in 18 native
snow-day cells. All other inputs were held fixed within each pair.
In the fixed foreground ROI (x=245–559, y=470–689), the shot at
04:00 improves from 19.11 to 17.27 displayed RGB MAE codes. The
shot at 09:05 with the registered cloud phase changes from 8.66
to 8.72. Full presented MAE moves from 13.85 to 12.84 at night
and from 11.52 to 11.60 by day. The probe retains 64 candidates
while native coverage and tint remain open.

#### Snow DrawCross summary normal-channel A/B

For a renderer-only control, copy the recorded summary and set its R
and G to raw UNORM16 code 32768 in all 25,600 texels. Preserve B
and A byte-for-byte and point the same fixture's `summary_rgba16`
at the copy. This keeps root heights fixed and supplies an approximately
upward decoded normal. Use the same camera, frozen animation, lighting,
tile parameters, and 4,446 submitted cards. Compare the two captures
against native 142924 with `BOTW_SNOW_SHORT_SCATTER=1`.

| Foreground metric | Recorded R/G/B/A | Flat R/G, recorded B/A | Baked terrain normals, recorded B | Recorded normals, baked height |
| --- | ---: | ---: | ---: | ---: |
| Viewer DrawCross depth footprint (pixels) | 1,694 | 606 | 1,716 | 1,931 |
| Depth coverage shared with native (pixels) | 1,103 | 304 | 1,110 | 107 |
| Depth MAE on the respective overlap (cm) | 0.21 | 0.55 | 0.20 | 34.99 |
| RT1 RGB MAE on the respective overlap (sRGB8 codes) | 2.73 | 4.01 | 2.74 | 17.65 |

The renderer uses the decoded normal for card sink, bend direction,
and the view-dependent atlas V term. The A/B measures their combined
effect and uses different overlap masks in the two runs. It shows
that flattening the normals leaves a large coverage gap. Set
`summary_use_baked_normals=true` with the same `summary_rgba16`
to test the viewer's existing terrain-derived normals at
recorded heights. They preserve the recorded summary's overlap
and depth error in this view. In the surveyed snow foreground,
prioritize the runtime B (height) source before finer R/G fitting.
The reciprocal `summary_use_baked_heights=true` test retains
recorded normals and uses the unshifted baked height path. Its
shared coverage drops to 107 pixels, isolating the largest
gap to the height input in this view. These results compare
separate overlap masks. The runtime height-source or phase
error should be measured at common world-space positions next.

With recorded R/G still held fixed, set
`summary_baked_height_texel_centers=true` on the reciprocal
fixture. Sampling baked B at the 256-scale texel centers lowers
the Y MAE of matching roots from 13.10 to 10.27 cm in 42 cards of
the first tile. The shared depth footprint rises from 107 to
115 pixels, and depth MAE on each run's respective overlap
moves from 34.99 to 28.50 cm. The recorded-B control shares
1,103 pixels, so the sampling convention explains only a fraction
of the snow gap. Runtime sampling retains its existing convention
until the remaining source mip, LOD blend and height phase are
validated together.

#### Snow summary partial updates

The debug inspector now probes all visible raster instances of each
summary writer. In snow-day frame 142924, the first instance in each of
E126, E129, E138 and E141 is outside the target. The active instances
write four 16×16 rectangles. Their 20 checked fragments reduce to a
single height sample from array layer 6, mip 2, with a 250 m source span
and zero secondary weight. The uniform-derived result agrees within
about one UNORM16 code.

The active rectangles sit outside the camera-centered 64 m comparison
patch. The frame's short-grass draw reads an already populated region
of the summary. The live writer probes verify the outer update
mechanism. They do not establish the cached inner patch's source LOD
or its historical blend state. The texture repeats every 160 m, so
selecting the camera-nearest wrapped texel also gives the wrong
world copy for some outer patches. Use atlas layer contents and an
initialization or recenter frame to trace the inner snow patch.

Reading the atlas at E4467 gives a source candidate for the cached
region. On a 24×24 training patch, fit the two address offsets
for each layer, mip and candidate source world span. Hold the
offsets fixed in the rest of the centered 64×64 m region.
Array layer 7, mip 1, with a 125 m span gives **0.780 codes
MAE (0.95 cm)** on the 3,520 holdout texels. Layers 7/mip 2 and
6/mip 2 give 1.115 and 1.493 codes respectively under the same
search. The fit identifies the atlas source that best explains
the available samples. It does not observe the historical
writer or establish every tile's residency transition.

For the offline reproduction, set `BOTW_SUMMARY_EXPORT_ATLAS=1`
and `BOTW_SUMMARY_EXPORT_RGBA16=1` in the summary inspector.
Run [`match_cached_summary_atlas.py`](../../tools/research/match_cached_summary_atlas.py)
with Python 3 and NumPy on that summary and the exported atlas
mips, with `--train-origin -3684.5 -2818.5`. The committed search
improves the layer 7/mip 1 holdout to 0.648 codes (0.79 cm) and
preserves the source ranking.

The complete extracted B channel has the same digest within each
registered pair: 4188/12902, 78333/85916 and 133790/142924.
This isolates those height inputs from the day/night and
clear/rain differences at the tested camera poses.

The full R16 atlas mip chain can also be checked without an
offset fit. Export mips 0–3 with `BOTW_SUMMARY_ATLAS_MIPS=0,1,2,3`
and run [`check_height_atlas_mips.py`](../../tools/research/check_height_atlas_mips.py)
on the scene's atlas prefix. In frames 4188, 85916 and 142924,
all eight layers match at every mip step. The reduced code is
`(a + b + c + d + 2) // 4` for the four adjacent uint16 values
accumulated in uint32. This is exact for 2,752,512 reduced texels
per scene, 8,257,536 total. It identifies the mip reduction rule.
The base-level atlas contents still depend on source-tile upload
and residency.

The local Wii U v208 `Pack/TitleBG.pack` contains the terrain
shader archive at
`Terrain/System/tera_resource.Cafe_Cafe_GX2.release.ssarc`.
Matching raw GX2 bytes against the transferable cache identifies
the 400-byte `gen_mipmap_height` FS at binaries 77 and 83 in
`tera_common.sharcb`. They share the `SOURCE_TYPE_2DARRAY` and
`PROC_TYPE_MIX` choices and differ in partial rendering. Cemu
base hash `8e73a399f08802fd` recovers the compiled SPIR-V.
The fragment program returns one sampled R value from
`cTexHeight`. Filtering at the 2×2 center is consistent with
the exact reduction found above. These frames do not contain
the atlas writes, so the matching shader alone does not prove
the writer invocation or sampler state for a particular scene.

The same cache matches `draw_texture_height_spec` binary 119
under base hash `ce24834ec5d5d4f7`. Its fragment shader returns
base height plus `cOffsetInfo.x` times two material offsets mixed
by the packed material B value. It decodes each R/G material ID
by integer truncation of `63.75 * channel + 0.125` for the row
and of four times the fractional part for the lane. This is a
source-backed candidate for the height-atlas material offset.
The producer, transform and offset table at actual uploads still
need to be linked to the resident atlas bytes.

The bake supplies a 256² height tile in this region. A separate
fitted bilinear phase gives 3.106 codes MAE on the same holdout,
compared with 11.309 for the stock 255-interval coordinates.
This fitted scale and phase are local controls. The terrain
tile upload and mip generation need a source-based explanation
before promoting the phase to runtime.

With the recorded normals and measured tile controls held fixed,
the test builds B from the 256² baked height data and renders
all 4,446 DrawCross cards without the separate tall turf draw.
For the same 42 first-tile cards, the root Y MAE is 0.66 cm and
the screen Y MAE is 0.82 px. The foreground cutout shares
854 of 1,432 native depth pixels, compared with 107 in the
archived unshifted baked-B control and 1,103 with recorded B.
Its per-overlap depth and albedo MAEs are 0.49 cm and 5.58
sRGB8 codes. The intersection differs across these controls.
The local phase shows the effect of improving the B channel.
The bake, recorded normals, and selection controls still need a
runtime implementation driven by the actual atlas writer.

[Evidence figure and metric caveats](experiment-appendix.md#a2-ao-and-drawcross-depth)

#### Short-grass warmth before display mapping

Run `validate_snow_turf.py` with `BOTW_SNOW_SHORT_SCATTER=1`
and `BOTW_SNOW_WARM_AB=1`, pointing the viewer capture at the
recorded-summary run above. It compares short-grass depth with
and without the draw, then samples the full-resolution display
input on the shared depth mask. A warm HDR sample has R > G
and R − B ≥ 10% of its maximum channel.

Of 1,103 foreground pixels written by DrawCross on both sides,
1,088 match within 2 cm in camera depth. Among the 704 that
also match RT1 RGB within two codes per channel, **431 viewer
samples and zero native samples** are warm. The respective
median linear HDR RGB values are (0.953, 0.980, 0.861) and
(0.945, 1.141, 1.125). The difference is already present in the
input to display mapping. The three most visibly warm sample
locations selected for inspection have a viewer DrawCross write
but no native DrawCross write, so use the 704-sample cohort to
compare like geometry.

On the 704-pixel cohort, the nearest half-resolution texel has
median shadow red 255 in both pipelines. Median blue diffuse
is 0.344 native and 0.484 viewer; median blue fog is 0.0625
in both. This rules out a blue deficit in that sampled
pre-shading texel. The full-resolution shader can choose other
guide-weighted taps or fall back to shading at the receiver, so
the half-texel readback does not determine the terms the blade
actually used. Audit the guide taps, fallback branch, main light
and reflection terms at the same pixels next.

The viewer's **depth- and normal-guided upsampling** shifts the
bilinear sample position from the mismatch at four half-resolution
taps. The audit recomputes its weights from the guide texture
actually bound by the full-resolution compose draw, using the
captured screen depth and G-buffer normal. All 704 short-grass
samples in the matched cohort use the four-guide path. The
weighted blue diffuse median is 0.483, close to the nearest
viewer texel's 0.484, and the weighted shadow red median is
252.95. The viewer fallback and a blue deficit from its tap
selection therefore do not explain the bias in this cohort.
This test replays viewer weights on captured data. It still
needs equivalent native tap verification.

As a cross-material control, sample a 2 px grid across the
frame's class-4 receivers with RT3.A bit 0 set. Thirty samples
match within 2 cm and two albedo codes per channel. All use
four-guide upsampling in the viewer; zero samples meet the
warm threshold on either side. The respective native and
viewer median linear HDR RGB are (0.652, 0.813, 0.820) and
(0.625, 0.779, 0.784). The ground control does not reproduce
the grass hue shift. Keep the short-grass case as a regression
and compare shared full-resolution terms on stable terrain and
rock in the existing fixed-camera pairs.

#### Full-resolution field comparison across the three pairs

Run `validate_day_night_stages.py` with `BOTW_STAGE_MATCH_FIELD=1`
and the original directories and viewer captures for each pair.
`BOTW_STAGE_PAIRS` accepts a JSON map of frame number to viewer
capture path. This audit uses village `shared-fixed`, weather
`scaled` and the snow-day `registered` viewer controls. It
reads the full-resolution field attachments before Expand.

At class-4 pixels with the terrain flag set on both sides,
select native/viewer depth within 2 cm and RT1 RGB within two
sRGB8 codes per channel. At these pixels the measured layouts
agree in all six captures: RG8, sRGB8 RGBA, RGBA8 UNORM and
D32. Integer gloss is RT3.A shifted right by two.

| Frame | Matched depth and albedo | Median max normal channel error (8-bit codes) | Median gloss error (6-bit codes) | Median signed HDR RGB difference (viewer minus native) |
| --- | ---: | ---: | ---: | --- |
| 4188 village day | 3,970 | 45 | 6 | (+0.060, +0.046, +0.019) |
| 12902 village night | 3,969 | 45 | 6 | (−0.020, −0.027, −0.018) |
| 78333 hillside clear | 1,010 | 41 | 4 | (−0.047, −0.027, +0.004) |
| 85916 hillside rain | 1,084 | 40 | 4 | (+0.052, +0.082, +0.017) |
| 133790 snow night | 97 | 38 | 17 | (−0.049, −0.076, −0.056) |
| 142924 snow day | 97 | 38 | 17 | (−0.049, −0.068, −0.024) |

No selected pixel matches view-normal components within
three codes per channel. Metalness and albedo flags are
nearly identical. At village pixel (358,234), RT3 is
(145,250,156,33) native and (147,239,187,1) viewer, with
the same bytes in both lighting conditions. The broad
cross-scene discrepancy already exists at the material
inputs to deferred lighting. Keep the HDR deltas as
end-to-end evidence. Isolate direct and reflected lighting
after tracing the normal/gloss writer or supplying common
RT3 inputs in a controlled replay.

#### Terrain normal/gloss input color space

`MaterialCmb` stores normal slopes and gloss in BC1. In the
Wii U v208 packs-off reference (frame 3830, E5681, PS10), the
bound array is `BC1_UNORM`. The bake also writes a linear KTX2,
but the previous viewer uploaded it as `BC1_SRGB` and sampled
its data channels through sRGB decode. The terrain loader now
requests linear decode. RenderDoc verifies the fixed viewer
binding is `BC1_UNORM` (village day control, E20862).

Using the same depth/albedo cohort criteria as above:

| Replayed frame | Samples | Median max normal error (8-bit codes) | Median gloss error (6-bit codes) | Pixels passing the full G-buffer match |
| --- | ---: | ---: | ---: | ---: |
| 4188 village day | 3,970 | 45 → 11 | 6 → 0 | 0 → 457 |
| 142924 snow day | 97 | 38 → 6 | 17 → 1 | 0 → 19 |

The errors compare against the unchanged Cemu references.
The snow cohort is small. This experiment covers two of the
six fixed-camera frames. 457 village pixels now also supply
a control for investigating downstream HDR lighting with
matched material inputs.

`validate_terrain_cmb_upload.py` compares BC1 hashes for layers
0, 8, 34, 49 and 82 across all ten mips. Both viewer captures
match the same KTX2 in all 50 samples. The Wii U comparison
matches all five mip-0 slices and differs in all 45 lower-mip
slices. The previous baker rebuilt the lower mips from mip 0.
The baker now assembles `MaterialCmb` with the authored mip
chain from `Terrain.Tex2` when it is present. A targeted
`bake --only terrain-textures` and replay of Wii U PS10 verified
the new `normals.ktx2` matches all 50 sampled slices, including
all 45 lower-mip slices. The table above isolates the
color-space correction using the older bake. A third capture
of 4188 swaps only `normals.ktx2` for the authored mip chain.
The 3,970-pixel cohort still has median errors of 11 normal
codes and 0 gloss codes. The full G-buffer match rises from
457 to 465 pixels. The authored mips fix the verified texture
input, with a small RT3 effect in this camera. The next
comparison can use those 465 pixels as a downstream lighting
control and trace terrain normal assembly on the rest.

The 78333 hillside clear stock replay provides another
check using the existing authored material bake. Native
and viewer use the same RT0/RT1/RT3 formats. Of 6,042
depth-matched samples, 1,010 also meet the albedo tolerance.
In those 1,010, metalness and albedo flags match at every
sample, and 993 gloss values are within one code. The
median maximum normal-channel difference is 11 UNORM8
codes. Only 60 samples pass the full G-buffer match.
At (782,214), RT3 is (59,205,201,29) native and
(78,208,213,17) viewer. At (1098,574), it is (127,255,118,25)
and (126,255,120,25), respectively. These bracket a
visible-normal residual and a close control for tracing
the material assembly.

Of the 60 matches, 58 also have valid four-tap composition
guides in both captures. Replacing just the viewer's
reconstruction weights with the native ones leaves the
largest diffuse error at 0.10945 linear in blue, versus
0.11005 from the unmodified inputs. This small cohort
points to the pre-shading values for that residual.
It does not resolve the much larger normal mismatch
outside the full-match cohort.

##### Material writer at the distant hillside probe

For both anchors the final RT3 bytes already exist at E6,
before the first recorded color-target use at E2247. A
search for the first event whose bytes equal the final
value therefore cannot attribute either pixel. PixelHistory
reports a passing E3414 fragment (primitive 1989, 7,080
indices) at (782,214) even though its pre- and post-draw
bytes are identical. The native and viewer depths there
are 209.68921 and 209.68915 m. The nearer control at
(1098,574) has no passing RT3 history entry in this replay.

E3414 renders class-4 material with two interpolated UV pairs and four
2D bindings. PS3 and PS5 share one BC1 sRGB albedo, and
PS4 and PS6 share one BC1 UNORM normal/gloss map. The
same image is sampled at distinct coordinates in each pair.
E3414 therefore distinguishes a field-material variant
from the terrain-array path described above. Its fragment
SPIR-V SHA-256 is
`db31470fad5a8412c6b98effcb370f0f3f31f9588a2f86d2a701886880d3280a`.

For `DebugPixel(782,214)`, select primitive 1989. Record
the two sample positions from Sem0, tint and weight from
Sem5, base normal `N = Sem3.xyz`, and tangent
`T = Sem4.xyz`. In this probe Sem5.w is 0.6.

```text
t = 1 - Sem5.w
unpack(c) = (xy, sqrt(1 - saturate(dot(xy,xy))))
    where xy = (255*c.rg - 128) / 127
q = normalize(lerp(unpack(PS4), unpack(PS6), t))
B = cross(N,T) * Sem4.w
RT3.rgb = (N*q.z + T*q.x + B*q.y) * 0.5 + 0.5
RT3.a = (4 * floor(63.75 * lerp(PS4.b,PS6.b,t)) + 1) / 255
RT1.rgb = Sem5.rgb * lerp(PS3.rgb,PS5.rgb,t)
```

The offline substitution of traced varying and sampled
values reproduces RT3 `[59,205,201,29]`. Floating-point
normal RGB agrees with the native debug output within
2.4e-8 before quantization.

The draw's entire 7,080-index sequence matches the baked
`FldObj_CliffDeathMt_D_10` mesh `Wall__Mt_Rock_DeathMt_Wall`.
Its source is `Model/FldObj_CliffDeathMt_D-07.sbfres` (the
file's numeric suffix differs from its internal model
name). Read the FMAT selected by the shape's material
index. `Mt_Rock_DeathMt_Wall` enables texcoords 0 and 1,
maps both from source channel 0, and selects SRT -1 and 1
respectively. Logical texture slots 0/1 select texcoord 0,
and slots 2/3 select texcoord 1. The authored
`tex_srt1` is `[0,8,8,0,0,0]` in mode/scale/rotation/
translation order.

At E3414 read the first eight floats of VS constant block
0 as two rows of four. They are `[8,-0,0,8]` and
`[0,-7,0,0]`. The mode-0 `TextureSrt` conversion
reproduces these coefficients, so Sem0 is
`(u,v,8*u,8*v-7)` from the single authored UV. Sem5
comes from packed RGBA8 vertex color. At (782,214) the
transformed coordinates reproduce the traced second UV
within 2e-6 texture-coordinate units.

The pre-change GLB carries POSITION, NORMAL, TEXCOORD_0
and TANGENT but omits vertex color and the second SRT.
The revised model bake matches the authored coordinate,
sampler and combiner options. It preserves `COLOR_0`
and records `dual_uv_srt` in material extras when all
three baked maps exist. A model-only smoke bake of
`FldObj_CliffDeathMt_D_10` and `_D_11` wrote 1,575 and
1,623 colors, respectively, with alpha in [0.4, 0.6].
Both wrote mode 0, scale (8,8), zero rotation and
translation. The class-4 label is shared with
terrain-array fragments.

The 78333 RT3 draw inventory gives this variant wider
scope than the single probe. Take the resource in color
slot 3 at E3414, intersect its RenderDoc `GetUsage` events
with draw actions, then require the same resource in slot
3 and hash each bound fragment program. Of 1,527 draws
with a bound fragment program, 64 share E3414's exact
SPIR-V hash, with 304,182 submitted indices across E3343
to E3544. These are draw and index counts. Pixel
coverage, per-draw FMAT selection and rainy-frame
coverage require separate verification.

The independent object material evaluates the second
coordinate in the normal prepass and main shading pass.
It decodes each tangent normal before blending, and the
main pass also blends albedo and gloss. The first
implementation used derived BC5 normal and BC4 gloss
maps. The current bake can share a BC1 UNORM map for
both roles, using its RG and B in the same samples. The
split-texture bakes still load. The normal prepass uses
Bevy's packing. For nonzero rotations, the independent
SRT conversion currently uses host sin/cos.

Run the 78333 stock baseline twice with the same Vulkan
release executable and camera. For the second run,
substitute only the smoke-baked `FldObj_CliffDeathMt_D_10`
GLB. In that capture, the material parameter storage
contains both affine rows and the enable flag for normal
prepass E20811/E20812 and main HDR E23642/E23643.
The A/B compares the old GLB against the new vertex
color and second sample together. The two screenshots
differ by more than one 8-bit code in at least one
channel on 19,004 pixels. Those differences fall within
x=413–1279, y=148–314. At (782,214), both screenshots
give RGB [153,121,110] and the two independent prepass
readbacks have the same packed normal.

To match the geometry, export `GetPostVSData` for native
E3414 and each of the six instances of viewer E20811.
Use each draw's viewport transform on clip-space XY
and compare triangle centroids in index order. Instance
2 of E20811 matches E3414, with median component
differences of 0.000061 px in X, 0.000198 px in Y and
0.000076 m in clip W. Select primitive 1989 in
`DebugPixel(782,214)`. The first UV agrees within
6e-8, interpolated tint and weight within 6e-8.
Rotate the viewer's world-space basis into native view
space before comparing normals and tangents.

The matched shader trace gives a linear albedo RGB
absolute error below 0.00020. Repacking the trace as
native RT3 gives [55,204,200,29] against [59,205,201,29].
The split-texture normal is about 1.97 degrees off before
quantization. The native first normal-map sample has
RG (0.350423,0.446021), and the viewer has
(0.325460,0.437369). The second samples differ by at
most 0.000306.

For the BC1 follow-up, use `bake --only models` with an
isolated actor manifest containing the target mesh unit.
The new GLB names the same linear BC1 texture for both
normal and gloss. Run the 78333 stock comparison with
that single GLB and its additional KTX2 texture. The
512×512 normal/gloss resource in viewer E20377 and
E23208 matches all 10 native E3414 mip hashes. The
viewer sampler defaults are held constant. At primitive
1989, the first normal-map sample's absolute R error
drops from 0.024964 to 0.000931. The traced normal
angle drops from 1.96567 to 0.09150 degrees. Repacking
normal and gloss gives all four native bytes
`[59,205,201,29]`. The native combined descriptors
use Repeat, linear min/mag, nearest mip, and no
anisotropy. The initial BC1 viewer run uses Repeat,
linear mip and 8× anisotropy.

The trace and the visible prepass receiver differ at
this pixel. Direct attachment and depth reads at
E20810/E20811/E20812 show identical values. E18679
already put reverse depth 0.00476896390 in the buffer.
The rock's debug fragment depth is 0.00476890570,
about 2.56 mm farther away at this camera distance.
`PixelHistory` reports a pass for E20811 but its
reported pre/post color values differ from both direct
reads. Use the direct buffer values for visibility at
this location.

##### Visible BC1 rock receivers in frame 78333

For the BC1 run, the corresponding viewer geometry is
E20377 instance 2. In the captured Vulkan command the
7080-index draw at E20377 and the 1770-index draw at
E20378 are subcommands 0 and 1 of
`vkCmdDrawIndexedIndirectCount` at E20376. Read the
viewer depth and normal after the parent call ends at
E20379. The first subcommand alone yields identical
attachments to the pre-call read at this replay
boundary. At E20378 and E20379 the same 21,245 depth
texels change within the projected comparison region.
The 1770-index batch contains no instance with vertices
matching the native rock's projected XYZ values.

Use `GetPostVSData` for native E3414 instance 0 and
viewer E20377 instance 2. Rasterize each indexed
triangle at pixel centers with its capture's viewport
transform. Select the front-face winding of the
verified primitive 1989. Interpolate NDC Z linearly
in screen space and choose the nearest triangle per
capture (smaller native D32, larger viewer reverse D32).
Require the same triangle ID, each minimum
barycentric component above 0.03, and each measured
depth within 8e-8 of its rasterized value. The
result is a measurement cohort with an explicit
depth tolerance in NDC units.

Use native reads before and after E3414 (E3413 and
E3414) and after the G-buffer draws at E6925. Require
a changed depth at E3414 and the same normal and
matching depth at E6925. Use viewer reads at E20376
and E20379 and require a changed depth across the
batch. The projected region contains 124,471 pixels.
13,563 pixels meet the native write and persistence
tests. 12,831 of these also meet the viewer depth
and write criteria (94.6%). Decode native RGB8 and
viewer RGB10 as signed normals, rotate the viewer
normal to the native view basis and compare direction.
Median angular error is 2.57 degrees, P90 is 10.86
degrees and P99 is 21.01 degrees. The readback
comparison is in
[`compare_receiver_normals.py`](../../tools/research/compare_receiver_normals.py).
It takes a JSON manifest containing the capture basis,
thresholds, triangle streams and raw attachments. The
triangle stream records little-endian float4 tuples
of screen X, screen Y, NDC Z and clip W in index order.

The anchor at (782,214) still retains its pre-draw
viewer depth even after the full indirect call. Its
earlier competing draw is a terrain quadrant. In
the BC1 run, the incoming 6912-index tile's post-VS
positions reconstruct to a 62.5 m square on the
terrain grid near X=2937.5–3000, Z=−1687.5–−1625.
Its world height at the anchor gives the existing
reverse-depth lead described above. The anchor is
outside the verified two-renderer write cohort.

The anchor's viewer UV derivatives give isotropic LODs
1.207 and 4.207 at the 512-square normal map. Decode
the BC1 blocks, apply Repeat and four-tap bilinear
interpolation at each fixed mip, then compare RGB against
the native shader trace. Mips 1 and 4 are the closest of
levels 0–5 for the two UVs, within 0.00265 and 0.00175
in normalized RGB. This indicates nearest-mip selection
for this probe. The integer BC1 decode and hardware
interpolation precision need a GPU control for tighter
numeric agreement.

The rainy capture has the same rock in E2020. Its
fragment SPIR-V hash equals clear E3414 and all three
projected vertices of primitive 1989 match exactly.
Compare both draws' direct depth transitions with
their last RT3 color-target use (clear E6925, rain
E5432). Of 16,356 pixels that write the same depth
in both frames and retain that depth and normal to
the last RT3 writer, all 16,356 have identical packed
RT3 bytes. For these receivers, weather-dependent
response can be traced downstream of this
normal/gloss write.

##### Authored FMAT sampler

All four FMAT sampler bindings for these sample sites
have the words `02021280 000d0000 80000000`. Their
decoded state matches the native E3414 descriptors.
The bake records a shared sampler when the four
states agree. The independent texture cache includes
that state in its key. Older GLBs without the sampler
metadata continue to use the default viewer sampler.
[Latte sampler word layout](https://github.com/decaf-emu/decaf-emu/blob/master/src/libgpu/latte/latte_registers_sq.h#L304)

The sampler-only A/B uses the same BC1 bytes and
the same SRT and vertex colors. At E22202 instance
4, the Vulkan descriptors confirm linear min/mag,
nearest mip, no anisotropy and max LOD 13. Read
depth and normal across E22201–E22204. The two
manifests share all 12,831 verified rock pixels.
Use `compare_receiver_normals.py <variant> --against
<control>` to measure that intersection.

| 78333 rock normal error | Default sampler | Authored sampler |
| --- | ---: | ---: |
| Median | 2.573° | 0.177° |
| P90 | 10.863° | 0.281° |
| P99 | 21.012° | 0.361° |

Whole-image RGB MAE for 78333 is 12.552 and 12.545
8-bit codes, respectively, including the original HUD.
The material fix affects only this rock batch in the
test, so the visible-frame score changes little.

The 85916 rain run uses the same baked GLB and
`--warm-precipitation`. Viewer E18467 instance 2
uses the authored descriptor. Read E18466–E18469
around the complete indirect batch. Of 13,211
native writes retained through E5432, 12,504 also
match the viewer geometry and recorded depth write.
Their median/P90/P99 normal error is
0.177°/0.281°/0.360°. The full presented comparison
with HUD and player included is 9.148 RGB MAE in
8-bit codes. Ground cover, distant illumination
and atmospheric differences remain visible in the
overall scene.

The 78333 offline snapshot comparison also groups the 58 shared
receivers by weighted Shadow.R, with native weights on both sides.
Fifty are lit on both sides (at least 254 of 255) and also agree
within two visibility codes. Their Pre-Shading Diffuse B has 0.10436
linear MAE, with a viewer-minus-native median of +0.10590. The
eight remaining samples have 0.14129 B MAE. The native and viewer
Diffuse values receive no subsequent additions on this cohort.
These observations isolate a blue input difference even on lit
receivers. Use the lighting setup and probe inputs on that cohort
for the next A/B, with material and guide weights fixed.

A second 78333 replay isolates the directional cube sample. The
Wii U Pre-Shading Diffuse draw is E12655. In its Cemu-translated
fragment shader, replace the first PS7 `textureLod` RGB result with
linear (0.08, 0.04, 0.02), preserving the downstream LightAnalyzer
scale, haze, AO and world-sky inputs. The second PS7 lookup is a
separate control. On the viewer's dual-UV FMAT capture at E23329,
return the same triplet from its directional cube helper after
the original radiance conversion. The viewer's separately
produced cube mean remains live. Both shaders round-trip byte
for byte as unmodified GLSL and restore their stock Diffuse
buffers after replacement.

| Common lit 78333 cohort, native interpolation weights | R MAE | G MAE | B MAE |
| --- | ---: | ---: | ---: |
| Stock on both sides | 0.04264 | 0.01361 | 0.10441 |
| Only the second native PS7 lookup overridden | 0.04264 | 0.01361 | 0.10441 |
| First native PS7 lookup and viewer directional helper use the common RGB | 0.01245 | 0.00545 | 0.00248 |

All rows cover the same 50 G-buffer-matched, sun-lit pixels. The
common input reduces blue MAE by 97.6% on this tested cohort.
This isolates sensitivity to the sampled cube radiance. The
constant is a diagnostic. Probe refresh, sampling direction, mip,
exposure conversion and LightAnalyzer inputs still need separate
comparison before choosing a runtime change. Direct sunlight is
written as visibility in Pre-Shading and applied at composition.

A viewer-only sweep on the same E23329 replay and 50 samples
keeps the cube texture and LightAnalyzer mean intact. The shader
patches the `cube_at` sample LOD, direction or final RGB scale.
With a 256-pixel, nine-level cube, the stock ambient lookup is
mip 5. The original's 64-pixel cubemap uses mip 3. Both are
nominally 8-pixel faces, with different filter chains.

| Viewer cube lookup at E23329 | R MAE | G MAE | B MAE |
| --- | ---: | ---: | ---: |
| Stock | 0.04264 | 0.01361 | 0.10441 |
| One mip finer | 0.09585 | 0.01697 | 0.10943 |
| One mip coarser | 0.01446 | 0.01008 | 0.11567 |
| Two mips coarser | 0.12077 | 0.05619 | 0.04898 |
| Remove Z flip | 0.04388 | 0.02052 | 0.09983 |
| Flip X instead | 0.09727 | 0.02170 | 0.10487 |
| Flip Y instead | 0.16953 | 0.13200 | 0.03880 |
| Half sampled RGB | 0.13751 | 0.09451 | 0.01510 |
| Twice sampled RGB | 0.16129 | 0.17428 | 0.32225 |

The no-op round trip and restoration are byte-identical.
Coarser sampling or reducing exposure can reduce one channel at
the expense of others. The shared RGB control produces a much
smaller residual. The next comparison is the incoming scene
cubemap and its mip generator before applying the shader's
exposure and LightAnalyzer normalization.

The 78333 texture readback locates the difference before the ambient
lookup. Original E12655 binds PS7 to six faces of a 64-pixel
`R11G11B10_FLOAT` cube. Viewer E23329 selects array element 0
of its cube binding, with six 256-pixel `RGBA16_FLOAT` faces.
The viewer probe intensity and view exposure uniforms give
`intensity_for_view / 0.5 * view.exposure = 1.000000016`.
The sampled texture values are already effectively in the units
used by the viewer's ambient shader.

| Face-texel mean across all six faces | Original RGB | Viewer RGB |
| --- | --- | --- |
| Mip 0 | (0.28073, 0.23519, 0.13799) | (0.37629, 0.31054, 0.19305) |
| Ambient lookup, 8×8 faces (native mip 3, viewer mip 5) | (0.27376, 0.22305, 0.11212) | (0.40182, 0.32468, 0.19852) |

All six viewer faces have higher mean RGB at the ambient mip.
At mip 0 the aggregate viewer blue channel is 39.9% higher.
At the sampled mip it is 77.1% higher. These are arithmetic
face-texel means without a solid-angle correction or receiver
weighting. The blue difference already exists at mip 0 and
the two mip chains change it further. Compare the geometry and
lighting entering the face render, then isolate filtering at
equal face size. Keep the exposure and lookup defaults while
testing the producer.

An equal-resolution control on 78333 reduced the viewer mip 0 from
256 to 64 pixels per face, then applied the same 2×2 box downsampling
to both cubes until 8 pixels per face. The table uses solid-angle
weights across all six faces. Each value is relative to the
corresponding original channel.

| Comparison | Red excess | Green excess | Blue excess |
| --- | ---: | ---: | ---: |
| At 64×64, before common downsampling | +31.81% | +31.57% | +40.53% |
| At 8×8, after common downsampling | +32.00% | +31.62% | +40.49% |
| At 8×8, actual bound textures | +47.85% | +46.30% | +77.90% |

The original bound 8×8 mip sits 10.87%, 10.07%, and 21.02%
below its own box-filtered result in RGB. The viewer mip stays within
0.17% in every channel. On the original bound texture, E12443/E12447
copy mip 1 for faces 2/3 from `tex_3d207000_fmt0816`, E12451/E12455
copy mip 2 from `tex_3d20f000_fmt0816`, and E12459/E12463 copy mip 3
from `tex_3d211000_fmt0816`. The 8×8 difference includes the original
filter and accumulated face history. The shared box control leaves
almost the entire 64×64 difference intact, so raw face input is the
first variable to isolate. The local control and event report are
`field-ambient-78333/bound-cubes/filter-chain-control.json` and
`cube-provenance.json` in the same directory.

The viewer's face cameras normally receive indirect lighting from the
previously published environment map. A Vulkan A/B at the same 78333
camera and frozen scene clock disabled only that feedback
(`--cube-no-feedback`). Both variants reached the main-view `preshade`
draw (E19125 stock and E22074 without feedback). The solid-angle
weighted mip 0 blue mean fell from 0.19966 to 0.18550. Relative to the
original mean of 0.14211, this removes about 25% of the blue excess.
At the sampled 8×8 mip the blue mean fell from 0.19929 to 0.18519
against the original 0.11204. The final screenshots differed by
0.447/0.180/0.152 codes per channel on average (8-bit RGB). Only
647 of 921,600 pixels changed by more than three codes in any channel.
The default keeps feedback. Compare raw capture camera placement and
terrain/sky coverage next. The local A/B report is
`field-ambient-78333/feedback-ab/feedback-summary.json`.

The same original frame contains an indexed raw face draw at E1282
into face 5 of `tex_3ce62000_fmt0816`. The consecutive rigid view
and 90° projection rows begin at vec4 15 in the live vertex
`ufBlock_var`. Solving the view gives world XYZ
`(3186.06434, 302.83846, -1651.25449)` m and forward +Z.
The viewer's main-camera origin is 4.341 m away. The projection
depth terms are `(-1.00001991, -0.20000198)`, consistent with the
near-0.1 m, far-of-order-10 km projection in the other JP v208
captures. This gives a measured world-space origin for the next
face-render A/B. The raw draw is upstream of the sampled PS7 texture.

The viewer rendered the same frozen baseline twice, changing only the
cube-face camera origin using
`--cube-origin 3186.06434,302.83846,-1651.25449`. The solid-angle
weighted per-texel RGB MAE between viewer variants was
`(0.08879, 0.05956, 0.03562)` at mip 0 and
`(0.01504, 0.00871, 0.00629)` at the 8×8 ambient mip. Despite the raw
texel differences, mean blue increased by 0.00319 and 0.00371
respectively, increasing the difference from the original. Final
8-bit RGB MAE between variants was `(0.121, 0.077, 0.106)` codes.
194 of 921,600 pixels changed by more than three RGB codes in any
channel. This comparison uses face coordinates, including parallax
and visibility changes. It justifies keeping the measured origin as
a diagnostic while deferring camera-placement fitting for this
color error. The local report is
`field-ambient-78333/origin-ab/feedback-summary.json`.

#### Field composition with matched G-buffer receivers

Used `validate_day_night_stages.py` with
`BOTW_STAGE_MATCH_FIELD=1`, `BOTW_STAGE_FIELD_LIGHTING=1` and
`BOTW_STAGE_MATCH_CORNER=0,0` on 4188 (authored mip chain) and
142924 (linear decode). Of the 465 and 19 G-buffer matches,
434 and 16 also have four valid class-4 taps in both captures.
The comparison reconstructs the depth- and normal-guided
bilinear weights on the CPU using the captured guides.
It holds the weights fixed to measure the input value delta,
then changes only the weights on the viewer inputs.

| Frame and stage | Input value delta, mean absolute RGB | Weight-only delta, mean absolute RGB |
| --- | --- | --- |
| 4188 Pre-Shading Diffuse | (0.06018, 0.03385, 0.01537) | — |
| 4188 bound Diffuse | (0.36445, 0.26340, 0.11949) | (0.00300, 0.00237, 0.00105) |
| 4188 bound Fog | (0.03954, 0.04791, 0.01996) | (0.00045, 0.00057, 0.00027) |
| 142924 bound Diffuse | (0.03733, 0.07125, 0.15593) | (0.00023, 0.00046, 0.00103) |

These are linear attachment values. For 4188, Shadow.B
(transmittance) has 14.45 codes of input value MAE and 0.19
codes of weight-only MAE. Shadow.R (sun visibility) has 6.67
and 5.44 codes respectively. Weight choice can still matter on
shadow edges. The captured composition HDR at E12911 versus
E21091 has a signed median RGB delta of (+0.03040, +0.03979,
+0.01917), viewer minus original. Output formats are
`R11G11B10_FLOAT` and `R16G16B16A16_FLOAT` respectively.

The original `field_hybrid` shader reads reduced depth at PS6,
`Upscale` at PS7, the two-layer `Diffuse` at PS10, `Shadow`
at PS11 and `Fog` at PS13. Capturing the inputs at the consumer
matters because Cemu copies the original targets into distinct
Vulkan resources and Diffuse is written again between the
Pre-Shading and composition draws.

In 4188, the writes ending at E11401, E12462 and E12476 have
zero layer-0 effect in this cohort after E11389. E12585 targets
only layer 1. The E12593–E12827 cluster includes indexed draws
with `One + One` additive blending into layer 0 and layer 1.
By E12827 the layer-0 increment has median RGB
(+0.10018, +0.07872, +0.03906) and MAE (0.30889, 0.24288,
0.11771). At half-resolution texel (429,223), direct readback
at consecutive draws E12704 and E12706 places the red change
from 0.3984375 to 28.5 on the 864-index draw E12706.
The viewer's Diffuse is unchanged between its
Pre-Shading and composition. In 142924 the original gives
zero layer-0 change at the 16 tested receivers. The village
evidence matches the location of the previously traced
`LightPrePass`; contributor identities and frame-wide coverage
still need verification. The viewer currently evaluates
Bevy local lights in full-resolution composition
(`SI-LGT-11`). The next A/B is to isolate the
additive light volumes and reproduce their contribution to
both layers, using the snow view as a control.

The public literature search on 2026-11-29 used
`BotW DeferredMain preshading_field field_hybrid RenderDoc`
and `joint bilateral upsampling depth deferred lighting`.
[Kopf et al., Joint Bilateral Upsampling](https://www.johanneskopf.de/publications/jbu/index.html)
is background for guided reconstruction. The specific
four-tap coordinate shift and Diffuse writes above are based
on the BotW shader and captures.

#### Village global atmosphere by distance

The `atmosphere_by_distance` output of
`validate_day_night_stages.py` uses matched class-4 depth
samples in the 4188 and 12902 captures. Read
`PreShading(Shadow).B` for transmittance and `Fog` for linear
inscattering before full-resolution composition. These are
global atmosphere inputs. Projected haze is measured in its
own mask and HDR draws.

| View | Distance band | Samples | Signed mean transmittance error (8-bit codes) | Signed mean linear Fog RGB error |
| --- | --- | ---: | ---: | --- |
| 4188 day | <20 m | 52,905 | −9.99 | (+0.0254, +0.0306, +0.0120) |
| 4188 day | 20–120 m | 3,722 | −18.45 | (+0.0520, +0.0630, +0.0265) |
| 4188 day | ≥120 m | 195 | −28.75 | (+0.1124, +0.1338, +0.0482) |
| 12902 night | <20 m | 53,196 | +2.90 | (−0.0009, −0.0023, −0.0020) |
| 12902 night | 20–120 m | 3,842 | +15.67 | (−0.0051, −0.0127, −0.0110) |
| 12902 night | ≥120 m | 190 | +38.15 | (−0.0160, −0.0400, −0.0342) |

Errors are viewer minus game. Both bands show a sign change
between day and night, with larger differences at distance.
The far counts are small. This is evidence for separate
day/night input comparisons with the same depth, focusing
on the transmittance and inscattering terms in `haze_terms`.

With `BOTW_STAGE_PRESHADING_BINDINGS=1`, both native draws
report PS key `bec68ec6f40a864f_00fffff249259249`. The local
cache provides its 4,432-byte GX2 pixel program. The ordered
ALU comparison maps 110 component references and recovers
native fog vectors from bank 6. The same readback reports
the viewer's half-float `Look` header before composition.

| Input | Native day | Viewer day | Native night | Viewer night |
| --- | ---: | ---: | ---: | ---: |
| Scatter fog density (`e27.z` / `Look[4].w`) | 0.8500 | 0.8501 | 0.8500 | 0.8501 |
| Scatter attenuation exponent (`e27.x` / `Look[5].z`) | 45 | 45 | 60 | 60 |
| Ad hoc fog amplitude (`e30.w` / `Look[16].w`) | 0.1620 | 0.3362 | 0.2816 | 0.0790 |
| Ad hoc fog zenith exponent (`e29.z` / `Look[18].x`) | 0.7777 | 1.6133 | 1.3517 | 0.5000 |

Use `BOTW_STAGE_ADHOC_AB=1` with the same viewer pair to
override `Look[16].w` and optionally `Look[18].x` in the
offline Pre-Shading replay. The unmodified SPIRV-Cross
GLSL round trip and restoration match the original viewer
Shadow and Fog buffers byte-for-byte in each run.

| View | Texels | Transmittance MAE, stock → amplitude → both (8-bit codes) | Fog RGB MAE, stock → amplitude → both (linear) |
| --- | ---: | --- | --- |
| 4188 day | 56,822 | 10.608 → 6.502 → 6.496 | 0.02451 → 0.01355 → 0.01352 |
| 12902 night | 57,228 | 3.884 → 1.736 → 1.706 | 0.002372 → 0.000999 → 0.000972 |

The amplitude change explains most of the improvement in
this two-parameter test. Additional inputs still produce
residual error. Prioritize the humidity-to-ad-hoc writer
before fitting fog colors.

#### Snow-night global fog and height-fog controls

Frame 133790 uses the same native Pre-Shading PS key as the
village audit. The JP v208 `HebraFrostClimate` bake has
`FogType=1` and a 10 m/s wind. Snow uses the 20-point
moisture addition. For the deterministic viewer pose the
settled target is therefore `60 * (10 / 10) + 20 = 80`.
The current build's `Look[16].w` reads 0.799805 in FP16
and `Look[18].x` reads 3.839844, matching the native
ad hoc values 0.8 and 3.84 to storage precision.

On the older 133790 renderer capture (0.224976 in
`Look[16].w`), replacing the ad hoc amplitude alone in
offline replay lowers Fog RGB MAE from 0.035208 to 0.001709
on the 82,103 depth-matched terrain samples. The current
stock build lowers it to 0.006248 and display-input HDR
MAE to 0.03053, from 0.05052 in the earlier weather-scaled
capture. Its live humidity update also affects height fog.
The two layers need separate evidence.

Native `e13.rgba`, the height-fog record, is
(0.08329, 0.21816, 0.18806, 0.40510) in this frame.
Current `Look[12]` is (0.13379, 0.23376, 0.23096, 0.79980).
On the current capture, `BOTW_STAGE_HEIGHT_FOG_AB=1`
holds ad hoc fog fixed while substituting the measured
height-fog values. The unmodified shader and restoration
match both target buffers bitwise.

| Current 133790 replay | Transmission MAE (8-bit codes) | Fog RGB MAE (linear) |
| --- | ---: | ---: |
| Stock | 8.975 | 0.006248 |
| Native height-fog Alpha only | 4.624 | 0.002993 |
| Native height-fog RGB and Alpha | 4.624 | 0.002465 |

The substitutions are controls for Pre-Shading, not runtime
parameters. Trace the height-fog record's writer before
changing the default. Evaluate the low localized mist and
foreground grass separately; whole-pair visual acceptance
remains open.

The JP v208 CPU height-fog call is `0x03a0c2e8` inside
`GSYS_BuildEnvironmentUniformRecord`. Its two input fog
object pointers come from indexed environment tables and
validator calls. The helper at `0x03a0b28c` tests the enabled
byte at object offset `0x30`, scales each enabled object's
RGBA at `+0xe8` by complementary weights, and adds the
result. The calls at `0x03a0b3d4`, `0x03a0b46c` and
`0x03a0b478` implement the two scale operations and addition.
The active output writes at `0x03a0b620`. The selected
object identities and blend input for E11964 still need
to be read. This explains why sharing the ad hoc moisture
Alpha with the height-fog record can lose a separate blend.

The native uniform values identify the active field input more
directly. In the two Tarrey captures the RGBA at remapped
index 31 matches the corresponding `YFogColor` RGBA from palette
4 (day) and 7 (night). In 133790 the active snow palette's
`YFogColor` tinted by the Hebra and snow features predicts
(0.077857, 0.212476, 0.183480, 0.400000). The viewer's opt-in
`BOTW_EXPERIMENT_HEIGHT_FOG_YFOG=1` uploads
(0.077881, 0.212524, 0.183472, 0.399902). Look[16], the ad hoc B
record, stays unchanged. On the same 82,103 matched samples,
Fog MAE is 0.002358, transmission MAE is 4.566 UNORM8 codes
and display-input HDR MAE is 0.02961.

Set `BOTW_STAGE_NATIVE_BINDINGS_ONLY=1` to audit the original
bindings without a paired renderer capture. The four weather
frames all bind 250 in index 28.x, 1/140 in 29.x and −20/140
in 30.w. The native shader forms the height drop using 28.x
and applies 29.x and 30.w before clamping and multiplying by
31.w. These values are consistent with `YFogStart=20` m and
`YFogEnd=160` m. The color/alpha-only experiment still uses
the viewer's existing range (start −20 m, end 400 m in the
snow-night capture). On that capture, `BOTW_STAGE_HEIGHT_FOG_AB=1`
with the range-only replacement further reduces transmission MAE
to 0.624 UNORM8 codes and Fog MAE to 0.000841. Neither the
palette terms nor ad hoc B change in this replacement.
The CPU resource naming and environment-slot order need to
be reconciled with this direct shader parameter evidence.

| Wii U frame | PS vector 31 RGBA | Independent palette evidence |
| --- | --- | --- |
| 78333 hillside clear | (0.50908, 1.08954, 0.66330, 0.46044) | Between the first two clear palettes, near a 0.8 blend |
| 85916 hillside rain | (0.29414, 0.38984, 0.20500, 0.50639) | The adjacent clear palettes do not match this rainy input |
| 133790 snow night | (0.08329, 0.21816, 0.18806, 0.40510) | Within 0.0057 of the tinted snow palette per channel |
| 142924 snow day | (0.94409, 1.68929, 1.26894, 0.48989) | Within 0.0013 of the two clear palettes blended by 0.1 and tinted for Hebra |

The daylight weather choice for 142924 also agrees with its
native depth-shadow scale of 1. Use clear palettes while
retaining the authored snow surface. Separately, the
85916 wetness multiplier at remapped 27.w is 0.725.

The paired Vulkan runs ask whether the baked RGBA and range
improve the full pre-shading output across all six poses. Run
with `BOTW_EXPERIMENT_HEIGHT_FOG_YFOG=rgba-range` for the candidate
and with the variable absent for stock. Use the registered
poses, the same time/weather on both sides, and clear weather
for 142924. Match the same class-4 depth cohort as above.

| Frame | Matched pixels | Transmission MAE, stock → candidate (UNORM8 codes) | Fog MAE, stock → candidate (linear RGB) | Display-input HDR MAE, stock → candidate (linear RGB) |
| --- | ---: | ---: | ---: | ---: |
| 4188 | 56,822 | 10.608 → 9.317 | 0.024511 → 0.029012 | 0.041299 → 0.045394 |
| 12902 | 57,228 | 3.884 → 2.689 | 0.002372 → 0.001757 | 0.021101 → 0.020625 |
| 78333 | 46,407 | 2.885 → 2.885 | 0.005027 → 0.005027 | 0.044318 → 0.044318 |
| 85916 | 54,557 | 0.380 → 0.380 | 0.000589 → 0.000589 | 0.038828 → 0.038828 |
| 133790 | 82,103 | 8.975 → 0.624 | 0.006248 → 0.000841 | 0.030534 → 0.029555 |
| 142924 | 81,916 | 2.841 → 1.189 | 0.005807 → 0.003853 | 0.448292 → 0.448912 |

Tarrey day Fog and HDR residuals increase even though the
measured range improves transmission. Replacing the ad hoc B
amplitude and exponent on that same candidate lowers Fog MAE
to 0.018128, versus 0.013520 on stock with the same replacement.
The default stays on stock while the height-fog contribution
and residual source are isolated. All three pairs still have
visible scene differences.

For the isolated component, `BOTW_STAGE_HEIGHT_FOG_OFF=1`
clears only the height alpha in each replay and verifies
the unmodified translation and restoration byte-for-byte.
In the matched Tarrey cohorts the selected native height term
causes no change in either frame. The viewer candidate reduces
transmission at 56,626 pixels by a mean of 5.081 UNORM8 codes in
4188, and at 57,036 by a mean of 2.966 in 12902 (means over each
full matched cohort). In 133790 the native component reduces
transmission at 13,400 pixels and the candidate at 2,407.
The snow-night component-only transmission error is 0.396
codes and Fog RGB MAE is 0.000256. Compare the actual noise
sample and world height at a matched Tarrey pixel next. The
native 4188 PS0 is a 64² BC4 image with mean about 32.87 codes,
consistent with the baked noise's aggregate mean.

As a separate localized-haze control, set `BOTW_FIELD_HAZE=1`
and `RUST_LOG=info,render::effects::elink=debug` on the 133790
renderer pose. Keep the same YFog setting across the control runs.
The baked Camera ELink selects `GameResident/FieldHaze_Lv02`
through `FieldHaze_Lv07` in the Hebra snow-night run. These
selectors execute, but the result still lacks the original's
visible low billows. Enabling the live VolumeMask path as well
did not restore that feature on this pose.

#### Snow-night localized FieldHaze_Plus

Run `validate_snow_field_haze.py` in RenderDoc Python with
`BOTW_NATIVE_FX_CAPTURE` set to the native 133790 capture,
`BOTW_NATIVE_FX_REPORT` to a fresh local JSON path and
`BOTW_NATIVE_FX_EFFECTS` to the baked `effects/files` directory.
The report and display images are local. A discard replacement acts on
the selected shader resource. The HDR prefix before the group and both
HDR targets after restoration must be bitwise unchanged.

| Original draw | Indices | Changed pixels in full HDR | Changed in shared ROI (350,330)–(1050,610) |
|---|---:|---:|---:|
| E13818 | 66 | 170,424 | 77,996 |
| E13832 | 66 | 32,415 | 8,008 |
| E13841 | 6 | 55,753 | 8,707 |
| E13855 | 480 | 416,010 | 5,129 |

E13818 removal clears the low billows immediately behind Link and
to the right across the slope. Its exact index sequence matches
`GameResident` primitive 1646662213 and the two texture mip 0 payloads
match `948d72d1` (PS0, 200² BC4 UNORM) and `25b8d8c1` (PS1,
128² BC3 sRGB). This combined fingerprint selects
`GameResident::FieldHaze_Plus/Haze` among the examined baked emitters.
The ordinary `FieldHaze_Lv01–07` uses different 24- or 15-index shapes.
E13832 shares the 66-index template but uses another texture and
binds the volume mask at PS9. E13855 is the 480-index VolumeMask
candidate and has much smaller coverage in the low-haze ROI.

E13818 draws 102 instances, with 200-frame lifetime in native Sem6.w.
The emitter matrix translation in Sem0–2.w begins at
(-3677.670654, 254.529678, -2803.502441), about 6.4 m horizontally
from the camera. The same primitive, texture payloads and 102 instances
occur in hillside rain frames 85916–85918, at a common emitter
translation (3186.032715, 306.038391, -1651.186035). Snow daylight
142924 uses the same asset and the snow-night translation (E13207).
All measured sequences have 101 intervals of five units in sorted
Sem7.w birth times. Match the effective emitter step and lifetime
units before tuning density from those fields. No explicit map
actor lies within 2.5 m horizontally of either anchor in the
original B-2 or I-3 MapUnit. A nearby character, a generated
location, and a scene-conditioned trigger remain possible.

For a live simulation control, add
`--field-haze-plus-probe -3677.6706543,254.5296783,-2803.5024414,54.330`
to the registered snow-night viewer command. This uses the captured
emitter anchor only. The effect library supplies the authored primitive
and textures, and the viewer generates its own particles. Native trigger
and anchor ownership remain open. The probe warms the simulation for
one authored particle lifetime (200 fixed ticks), then freezes it.
That produces 100 live particles and a Vulkan draw with both matching
texture payloads, versus the original 102 instances. Correct the probe's
vertex program to use authored mesh UV, which native Sem13 supplies.
Pixel History then finds passing fragments in the full-resolution
viewer draw. In five sampled locations the highest passing alpha was
0.000429. On five bright native half-resolution haze samples the
maximum alpha ranged from 0.0374 to 0.1556. These are different sampling
locations. Trace the simulation positions and interpolated alpha,
then compare the half-depth and HDR routes at the same locations.

The initial 2026-11-30 stock run with `--weather snow
--freeze-animation --warm-precipitation` logged Camera ELink
starting `FieldRain01` before `FieldSnow`. Both emitted
particles under frozen time. The screenshot warmup now removes
camera precipitation sets already fading out. With fresh Vulkan
runs, 133790 warms 225 snow particles and removes the vertical
rain streaks, and 85916 still warms 460 rain particles.
The full presented MAE for 133790 drops from 14.78 to 14.71
codes. Snowflake size, density and low haze remain open.
Use `RUST_LOG=warn,render::effects::run=debug,render::effects::elink=debug`
to repeat the trace. In the initial run the live
FieldHaze_Plus probe changes the snow-night ROI
(x=710–959, y=340–509) RGB MAE from 16.24 to
16.17 codes, while full-image MAE rises from 14.78
to 17.15. The warmup also changes particle draws
that can share the RNG. This is an exploratory
appearance check with no asset or runtime default change.

##### Matched snow-night particle cohort and wind

A fresh ReducedBuffer run with the direct emitter's default rate
warms 100 particles and puts its largest luminance change above
the original low billows. On the same viewer replay, dropping
E16714 moves displayed RGB by 15.33 codes on average over
`y=[0,130)`, but by only 0.023 in the low-haze core rectangle
`[710,959) × [340,509)`. Translation round trip and restoration
match the viewer display target bit-for-bit.

Read only the particle inputs at native E13818. Of 102 uploaded
instances, 40 are live at ages 3–198 in steps of five. Their 39
neighboring birth states advance by 14 calls each. Rewind the
oldest Sem10.x state `0x79cc3adc` by 15 calls to get the warmup
seed `0x46a59775`. Read the yaw from the observed birth matrix.
It is −54.328961774° in the viewer's convention. The positive
yaw in the earlier probe above gives the mirrored basis.

Use the 133790 baseline with `--air-moisture 80`, frozen time,
and the warmed native snow selection. The new rate control
lets the direct emitter use the same age distribution as the
original, including when the current Player ELink bake does not
start this leaf for the snowy condition.

```text
BOTW_FIELD_HAZE_REDUCED=1
BOTW_FIELD_HAZE_LCG_SEED=46a59775
--field-haze-plus-probe -3677.6706543,254.5296783,-2803.5024414,-54.328961774
--field-haze-probe-emission 0.5 --field-haze-warm-time 199
```

Both viewer variants match all 40 native ages, RNG states,
and scales, and the birth matrices agree within 1.8e−7.
The original particles move 6.180 m in XZ on average from
birth. Transform local displacements through the birth basis.
Fit one world-space displacement per simulation tick with
the authored per-particle weights
`sum(min(t/16,1)) × (1 − 0.05 × Random.x)`. This gives
0.06789 m/tick toward west. Invert the FCSF displacement
term using the authored 0.25 coefficient to obtain a mapped
wind of 2.72773. The two alternating-age holdouts leave 4.47
and 4.31 cm mean XZ errors in the constant-wind model.

Set `BOTW_FIELD_HAZE_WARM_WIND=2.72773071,2.72773071,-1,0`
and compare with and without `--field-haze-ground-projection`.

| 133790 matched variant | Mean XZ error (m) | Mean Y error (m) | Haze-core RGB8 MAE | Full-frame RGB8 MAE |
| --- | ---: | ---: | ---: | ---: |
| Observed moisture, haze probe off | — | — | 16.374 | 14.708 |
| Correct yaw and ground projection | 6.180 | 1.376 | 17.999 | 18.159 |
| FCSF wind, free birth height | 0.0761 | 4.786 | 16.333 | 16.798 |
| FCSF wind and ground projection | 0.0760 | 0.0810 | 10.506 | 14.736 |

The wind control uses a single inferred speed with a held-out
position check. The original WindMgr history and snow and clear
trigger selection remain open. The core improves by 5.87 RGB8
codes with nearly unchanged full-frame MAE. Retain this registered
control for tracking remaining opacity, terrain and silhouette
differences. The local `snow-haze-latest` run contains the particle
reports, comparison PNGs, wind estimate and `snow-wind-ab.json`.

#### Tarrey daytime ground-cover comparison

At the 4188 fixed camera and 17:30 with the same terrain bake, the
`--grass-turf-probe` control increases full presented RGB MAE
from 12.56 to 12.57 codes. Reconstructing DrawCross from its
verified templates and the existing captured tile parameters,
using `--cross-card-fixture`, reaches 12.38 instead.
Full presented measurements include the HUD and character.
The foreground and mid-ground figures below avoid those regions.

| 1280×720 ROI (exclusive end) | Stock | Grass turf probe | DrawCross tile control |
| --- | ---: | ---: | ---: |
| x=0–470, y=525–720 | 11.89 | 12.01 | 10.95 |
| x=280–581, y=450–525 | 7.94 | 7.98 | 7.67 |
| x=740–962, y=455–565 | 11.72 | 11.77 | 10.40 |

DrawCross changes 73,019 displayed pixels, including 22,769 in the
left foreground. Its coverage restores visible clumps near the
path. The [tile record writer](wiiu-deferred-shading.md#jp-v208-cpu-cross-card-templates)
shows an eligibility mask and a camera-distance halfword. The
independent distance approximation matches 17 of the 19 audited
partial tiles before changing card counts. Match tile eligibility
and corner inputs before making runtime DrawCross the default.

#### Tarrey static-model emission units

Baked object emission is expressed in frame units. `cpu_material`
multiplies it by the inverse camera exposure when preparing Bevy
materials, storing nits. Bevy 0.19.1 assigns the GPU emissive alpha
from `StandardMaterial::emissive_exposure_weight`, whose default is
zero. `object_material.wgsl` uses that alpha for
`mix(1, view.exposure, emissive.a)`. Setting the weight to 1 for
baked objects converts the sampled emission back to frame units
before the fog transmittance and display mapping.

For native 12902, read G-buffer slot 5 at E5513 and the input HDR of
E12258. Compare stock viewer E22167 against corrected viewer E22304.
`validate_tarrey_window_hdr.py` takes `BOTW_WINDOW_NATIVE`,
`BOTW_WINDOW_RENDERER` and `BOTW_WINDOW_OUT`. Use an existing output
directory and the replay wrapper, waiting for `12902-window-hdr.json`.

| Full-resolution pixel | Native slot 5 R | Native display-input R | Old viewer display-input R | Corrected viewer display-input R |
| --- | ---: | ---: | ---: | ---: |
| Window (630,247) | 0.765625 | 0.50 | 22,832 | 2.36328 |
| Window (744,254) | 0.953125 | 0.609375 | 21,760 | 2.25781 |
| Wall (632,236) | 0 | 0.01758 | 0.01942 | 0.01942 |
| Wall (744,243) | 0 | 0.01978 | 0.03087 | 0.03087 |

The windows and adjacent wall crop (x=590–774, y=220–301) improves
from 21.33 to 14.82 displayed RGB MAE codes. Whole presented MAE
moves from 17.57 to 17.68 at night and from 13.01 to 12.56 by day.
The night control combining this correction with the measured
moisture below reaches 11.82 whole-image MAE and 11.67 in the
window crop. Window emission remains too high after the conversion.
Trace the emission combiner and the shaded scene contribution before
fitting an intensity. Latched cubemap updates and local light pools
still require separate isolation.

#### Tarrey cooking-fire material and particle split

In 12902 the orange feature below the near lamp is the cooking
fire. Use the full-resolution rectangle `[986,1075) × [430,493)`
from the [pixel-difference heatmap](experiment-appendix.md#a0-pixel-difference-heatmaps-for-registered-images).
The initial viewer under observed moisture has 48.56 displayed
RGB8 MAE in that crop. At pixel (1049,463), the original displayed
RGB is (255,206,0) and the viewer is (36,52,52).

At native E5513, slot 5 is the emission target. The same image
`tex_f5c7b800_fmt0816` is reused later as display-input HDR at
E12258. Interpret Pixel History relative to each target lifetime.
At (1049,463) opaque draw E2921 writes emission (7.5,0.59375,0).
Its 3,072 indices match the high-detail `CookSet_A/Mt_Body`
primitive. The bound PS3 BC1 sRGB mip 0 matches the decompressed
`CookSet_A_Alb.ktx2` mip byte-for-byte. The pixel program
samples the PS6 BC4 mask and writes
`PS6.r × uf_remappedPS[0].rgb × uf_remappedPS[2].x` to slot 5.
The three captured color components are (24.36501,1.93650,0),
and the final scalar is 1. The local bake retains the
`_e0 → CookSet_A_Emm` sampler assignment, with an empty emissive
texture and zero emission in the cooked material. The original
authoring or actor-time state that selects the live emission
branch remains to be traced.

An isolated asset overlay repacked the captured PS6 mip chain
as a grayscale RGB mask and set just this material's measured
emission. With the standard live renderer and the 12902 camera,
the crop MAE drops from 48.56 to 42.17 RGB8 codes and whole-image
MAE from 11.817 to 11.770. Pixel (1049,463) reaches (255,142,0).
The overlay is a fixed-input control, with all derived data local.
It leaves the source bake intact.

A distinct forward effects draw, E11818, uses
`SrcAlpha, OneMinusSrcAlpha` and changes this pixel's HDR from
(6.5,0.53125,0.01392) to (11.25,1.125,0.14844). At (1021,462)
it changes HDR from (4.4375,0.5,0.10352) to
(11.625,1.09375,0.21094), with a further change at E11822.
Both draws bind the authored `GameResident` texture pair
`fe827e34` and `7f730a68` by exact mip-0 hashes. The same pair is
used by multiple emitter sets, including `Chemical_Fire`; the
texture pair alone leaves the exact emitter and actor binding
open.

The repeated draws have a verified actor transform. In frames
4188 and 12902, search for indexed draws with 360 indices and Cemu
VS key `0a97c84d6aa69830`. Read translations from the bound
vertex `uf_remappedVS` vec4s `[21,20,22].w` in world XYZ order.
All six hits share PS key `a959c1a210b5294e` and origin
`(3946.687012, 233.668579, -1603.175659)` m. This resolves to
`Item_CookSet` HashId 3778344531 in I-3, within 0.05 mm of its
baked translation. This draw family is present at both times.

| Frame | Draws with the same VS, PS and origin |
| --- | --- |
| 4188 day | E13450, E13454, E13458 |
| 12902 night | E11814, E11818, E11822 |

E11818 and E11822 have byte-identical captured VS and PS uniform
blocks. Two vertex-buffer offsets change by 640 bytes. This links
them to the same render configuration and placement. Distinguishing
separate emitter instances from submission splits requires the
streamed particle records or emitter identifiers.

The authored static blocks match remapped VS vec4s 37–39 for
four candidate sets: `Chemical_Fire`, `Chemical_Fire_Shield`,
`Chemical_Fire_Arrow`, and `Chemical_Fire_SSword`. This is a
vector match, with one authored offset per candidate, and the
vectors are shared across those candidates. The placement makes
`Chemical_Fire/Fire` a plausible candidate. Match the native
Latte program bytes to the authored GFX2 code to settle the
program identity. The local baked EffectFile records program
hashes while its resource blob holds emitter data.

Local evidence under the `fire` run includes
`native-fire-pixel-history.json`, `fire-material-readback.json`,
`fire-effect-texture-matches.json`, `fire-native-emitter-inputs.json`,
`fire-day-night-draws.json`, `fire-emitter-uniform-matches.json` and
`cookset-material-ab.json`.

#### Tarrey night ad hoc fog input

The latest 12902 fixed-camera run compares native Pre-Shading E9763
with the renderer's E19479. Re-run `validate_day_night_stages.py`
with `BOTW_DAY_NIGHT_FRAMES=12902` and `BOTW_STAGE_ADHOC_AB=1`.
A byte-identical replacement round trip precedes the A/B.

| Matched terrain samples | Stock RGB fog MAE | Native amplitude + exponent RGB fog MAE | Transmittance MAE (8-bit codes) |
| --- | ---: | ---: | ---: |
| All 56,844 | 0.00222716 | 0.00097665 | 3.643 → 1.705 |
| Beyond 120 m, 166 | 0.02990019 | 0.00000931 | 35.090 → 0.235 |

Setting only the measured amplitude leaves 10.723 transmittance codes
of error in the far subset. The measured amplitude is 0.2815956 and
the measured sky attenuation exponent is 1.351659. Both agree with
28.15956% under the field palette's moisture rule.

A separate complete renderer run with `--air-moisture 28.15956`
brings the night sky ROI from 18.99 to 8.39 displayed RGB MAE codes
(x=390–949, y=8–124), and the ridge ROI from 24.54 to 8.83
(x=180–554, y=165–244). Full presented MAE moves from 17.57 to 12.54
and includes the HUD and player. The daylight 4188 control at
16.20297% moves full presented error from 13.01 to 13.39, and the
same sky ROI from 3.81 to 7.95. This is an input isolation with
nighttime benefit. Recover the moisture history and compare the sky
and terrain programs separately before changing live defaults.

#### Night local-light replay at E11040

With the native 12902 capture, set `BOTW_LIGHTPREPASS_DRAW_FRAME=12902`
and `BOTW_LIGHTPREPASS_FIXTURE_OUT` before running
`validate_lightprepass_draw.py`. Compare E11038 and E11040.
The latter uses the same variant-102 fragment shader as 4188
E12706. Its two R11G11B10 targets change 3,043 primary and
7,458 secondary active texels. At (430,223), the final values
are (32,32,21) and (1.15625,0.92969,0.46094).

Use the 12902 camera with the fixture and matched scene bake, then
select `TwnObj_Village_IchikaraLamp_A_06/IC_Po_OrangeRamp_E`
using `--local-light-fixture-locator`. The resolved
`IC_Po_OrangeRamp_E_00` is about 0.69 mm from the captured
world center. Live position and camera rebuild the light range
and screen attenuation, while the recorded radiance, ray-check
cube and sphere LUT supply the remaining inputs.

Replay the viewer with `validate_viewer_local_light.py` using
`BOTW_VIEWER_LIGHT_MODE=composed`. Automatic discovery selects
the final Pre-Shading material-class draw before LightPrePass.
The first Pre-Shading draw still precedes a second stencil class and
does not provide the complete primary baseline. In the tested run
the correct events are E19620, E19634 and E19659. The zero shader
restores the previous primary and clears the secondary target.
Removing it restores HDR bytes exactly.

| Coverage | Original E11040 | Viewer locator control |
| --- | ---: | ---: |
| Primary half-resolution texels | 3,043 | 2,965 |
| Secondary half-resolution texels | 7,458 | 9,696 |
| Full-resolution HDR pixels affected by one lamp | — | 50,042 |
| Full-resolution HDR pixels affected by secondary only | — | 47,579 |

Both viewer screenshots use the measured night moisture from
the preceding section. Turning on E11040 reduces displayed RGB MAE
from 29.01 to 25.08 in the lamp crop (x=808–924, y=410–504).
The whole presented image, including the HUD and player, moves
from 11.82 to 11.77. Wider night lighting still needs runtime
light eligibility, temporal intensity and scene ray checks.
Target formats, displacement and receiver coverage differ across
the two pipelines. Use the layer counts and final-image check
as separate measurements.

The [registered-image heatmap](experiment-appendix.md#a0-pixel-difference-heatmaps-for-registered-images)
places the mid-ground lamp pool among the largest remaining local
deficits after matching moisture. In the full-resolution rectangle
`[762,976) × [393,453)`, the viewer averages 30.45 red codes below
the original. Read the packed R11G11B10F targets before and after
every two-layer draw whose footprint intersects the half-resolution
rectangle `[381,488) × [196,227)`. Seven draws change a texel there.
E11040 and E11050 together account for 96.9% of the summed
primary red increments and 90.8% of the secondary red increments
in this rectangle. E11050 shares E11040's variant 102 shader and
changes 531 primary and 716 secondary texels there. The recovered
light center is `(3954.71148, 233.56275, -1592.40721)` m.
Use E11050 with E11040 to test local-light accumulation on the
same receivers. These increment sums measure the half-resolution
buffers before HDR composition and display mapping.

##### Two-lamp accumulation control

Export the usual E11040 fixture, then set
`BOTW_LIGHTPREPASS_DRAW_FRAME=12902` and
`BOTW_LIGHTPREPASS_DRAW_EVENT=11050` with a separate
`BOTW_LIGHTPREPASS_FIXTURE_OUT` to export the second. Use the
registered 12902 camera, `--air-moisture 28.15956`, and repeat
`--local-light-fixture <json>` to pass both into the independent
renderer. For the order control, supply the two fixture paths in
reverse. Pass optional live locators in fixture order.
This run uses the two captured parameter and texture sets.

RenderDoc finds different uniform buffers for E22433/E22447 in the
paired viewer capture, and equal Pre-Shading results in all four
viewer captures. The output of each first draw matches its standalone
run exactly in both attachments. Compare the final primary as
`A + B − PreShading` and the final secondary as `A + B`. All channel
deviations fit the sum of the four relevant FP16 code spacings.
After the second draw, zero texels are lost in regions affected by
only the first light. The reversed order gives identical secondary
RGB. The largest primary difference from reversing order is
0.00390625 linear.

| 12902 presented case | Full-frame RGB MAE (8-bit codes) | Lamp pool RGB MAE (8-bit codes) |
| --- | ---: | ---: |
| Observed moisture only | 11.817 | 24.679 |
| E11040 | 11.771 | 22.119 |
| E11050 | 11.808 | 23.573 |
| E11040 + E11050 | 11.754 | 21.062 |

The E11040 screenshot matches the previous single-light fixture
byte-for-byte. The paired lamps recover 3.62 display codes in the
lamp pool. Both native centers map to different instances of
`TwnObj_Village_IchikaraLamp_A_06` within 0.66 mm in XZ.
Resolve their live locators and occlusion next. The stage report
`lamp-stages.json`, two-attachment A/B `lamp-ab-summary.json`,
and the four viewer images are local under the `two-lamp` run.

##### Live locators and occlusion for both lamps

Use the bake with locational light rig metadata and model locators.
Give both fixtures the selector
`TwnObj_Village_IchikaraLamp_A_06/IC_Po_OrangeRamp_E` by repeating
`--local-light-fixture-locator`. Each fixture resolves its own
instance using its capture center and the 1 cm match tolerance.
The range, radial falloff and screen attenuation are rebuilt for
each resolved center. With `BOTW_LOCAL_LIGHT_TERRAIN_RAYS=1`, each
light also receives a new R8 cube and world AABB from the baked
heightfield. The sphere LUT and radiance still come from the
registered fixture in this experiment.

| Vulkan readback | E11040 lamp | E11050 lamp |
| --- | ---: | ---: |
| Live center error from original (mm) | 0.563 | 0.585 |
| Terrain-only R8 matches (of 54) | 30 | 30 |
| Original hits missed by terrain-only | 20 | 18 |
| Additional terrain-only hits | 0 | 0 |
| MAE on jointly blocked rays (R8 codes) | 3.154 | 15.889 |
| Heightfield AABB floor below original (mm) | 4.97 | 14.62 |

The recorded-cube locator control matches all 54 R8 values for
both lights. Terrain-only preserves down-ray code 1 for both,
while enlarging the AABBs by several metres on their open sides.
The paired recorded screenshot is byte-identical across the basic
and locational-metadata bakes. In the lamp-pool rectangle,
presented RGB MAE is 21.062 codes with captured parameters,
21.063 with live locators, and 21.056 with live locators and terrain
rays. No pixel in either live control differs from the paired
recorded screenshot by more than three displayed RGB codes.
This fixed-camera result supports the locator and accumulation
paths. Scene occluders remain necessary for faithful ray cubes.
The local evidence is in `two-lamp/live/live-ray-cubes.json` and
`live-light-presented.json`.

#### LightPrePass two-layer draw in frame 4188

Run `validate_lightprepass_draw.py` with `BOTW_DAY_NIGHT_DIR`
pointing to the village day/night captures and `BOTW_FOG_OUT`
to a local output directory. The tool reads consecutive draw
events E12704 and E12706 and compares the active 640×360
extent of the two `R11G11B10_FLOAT` array layers. The
Cemu-translated fragment shader is exported locally for inspection.

| E12706 attachment | Changed texels | Footprint bounds (inclusive) | RGB delta at (429,223) |
| --- | ---: | --- | --- |
| RT0, layer 0 | 1,956 | (338,175)–(554,236) | (+28.10156, +22.58203, +11.09766) |
| RT1, layer 1 | 6,308 | (316,173)–(554,330) | (+0.65615, +0.52337, +0.25778) |

Both attachments use `One + One` for RGB and all changed
texels have nonnegative RGB deltas. The shader samples
half-resolution `R32_FLOAT` at PS0 and full-resolution
`R8G8B8A8_UNORM` at PS1. PS2 is a 3×3 single-channel cube
with six layers and PS3 is a 64×64 `R16_FLOAT` 2D texture.
PS2 and PS3 are sampled through their red channels. The
translated shader has two different RGB expressions with a
shared uniform RGB multiplier and separate scalar factors.
It clamps each exported RGB component to at most 32 before
the additive blend. The measured coverage and amplitudes
rule out duplicating one color output into both layers.

The E12706 PS2 view has six nonconstant faces. Across them
the raw UNORM8 codes span 1–255. PS3 contains 2,213 distinct
finite values in the active 64×64 extent and spans
0–0.9106445. The data confirm that neither input is a
constant fallback on this draw. Their interpretation
requires connecting the shader's sample coordinates to
the native shader and CPU light input.

The optional `BOTW_LIGHTPREPASS_SAMPLER_AB=1` test sets the
selected sample result to 1.0 in the translated pixel shader.
Set `BOTW_SPIRV_CROSS` to the executable if it is not on PATH.
The substitution affects uses of the shader resource through
E12706. Both the unmodified GLSL recompilation and restoration
of the original shader are required to match both active
layers exactly before a comparison is reported.

| Overridden sample | Changed layer 0 texels | Changed layer 1 texels |
| --- | ---: | ---: |
| PS2 cube | 8,646 | 18,922 |
| PS3 2D lookup | 106,992 | 0 |

The PS2 sample affects both accumulated outputs in this test.
The PS3 sample has a layer-0 effect under the tested
conditions. These deltas include earlier draws that reuse
the shader resource. The counts are not the footprint of
the single E12706 draw.

The same A/B sets `cUkingPointLight[0].w` to zero to bypass
the common gate. For world-space point `P` and each axis
`i`, the AABB term is
`g_i = 1 - max(sat(lower_i - P_i), sat(P_i - upper_i))`.
The shared gate is
`1 + cUkingPointLight[0].w * (a * g_x * g_y * g_z - 1)`,
where `a` is the extra saturated scalar entering the gate.
Trace of the output dependencies shows the gate multiplies
RGB in both exports. The validated replay changes 11,646
layer-0 and 31,170 layer-1 texels, with increases in all
three RGB channels at the peak sample in each layer. The
gate A/B does not isolate the extra scalar from the bounds.

The five consecutive examined 864-index draws E12702–E12710
use the same pixel shader. Readback confirms that the shared
RGB uniform at `uf_remappedPS[5]` varies per draw. Its red
component ranges from 46,924 to 188,894 and its RGB ratios
stay at approximately 1:0.8:0.4. Values are in the Cemu
translated constant block's units. This establishes a
per-draw color multiplier independently of the lookup A/B.
Its native CPU field and scale remain to be identified.

After identifying PS 219, run
`cemu_uniform_map.py PS219.code E12706.glsl --stage PS --flat-order`
on the exact GX2 code and SPIRV-Cross GLSL. All 54 ordered
ALU constant references match by component and the resulting
13-vector mapping is bijective. Remapped indices 0, 3, 5, 9,
11, and 12 are respectively `UKingPointLight` vec4 indices
6, 5, 3, 0, 1, and 2 in bank 2. The remaining referenced
vectors are in `UKingContext` bank 1. The shared RGB
multiplier is therefore native `cUkingPointLight[3].rgb`.
This identifies the record field used by the shader.
Its CPU writer and physical scaling are still open.

PS 219 reconstructs its view-space receiver from the
interpolated camera ray and linear depth, then subtracts
`cUkingPointLight[5].xyz` before evaluating distance and
direction. Apply `cContext_VMtxInv` to that vector to
obtain the light position in world space. At E12706 it is
(3950.996, 233.563, −1596.791) m. The shader compares the
world receiver with `cUkingPointLight[1].xyz` and
`[2].xyz`, the lower and upper AABB bounds in this path.
All five sampled draws place the transformed light
position inside their respective AABBs. This gives the
position, bounds, and RGB inputs for an independent
replay of the recovered local-light variant.

Two further one-variable substitutions constrain native
`cUkingPointLight[0]`. In E12706 `.x` is unused. The shader
multiplies a fragment value by `.y` and saturates it. It also
uses `.z` in a separate scale-and-bias term later clamped to
the unit interval. Shader replacements guarded by the captured
light position leave the 640×360 active Diffuse prefix at E12704
identical to the unmodified GLSL replay:

| E12706 override | Layer 0 changed texels | Layer 1 changed texels | Direction |
| --- | ---: | ---: | --- |
| `[0].y = 0` | 2,583 | 4,516 | Increases only |
| `[0].z = 0` | 1,587 | 5,911 | Decreases only |

Both controls restore the active E12706 output. The shared
shader affects other draws unless guarded. The unmodified
GLSL itself differs from stock by one texel at E12704 and
matches it at E12706, so the prefix control uses the
unmodified recompiled shader.

The same shader's `cSamplerSphereLight` lookup can now be
reconstructed from the uniform record. Let `P` be the view-space
receiver, `C = cUkingPointLight[5].xyz`, and `N` the unit normal
decoded from the sampled normal target. Let `A` be vec4 10 of
`UKingContext` and `r = cUkingPointLight[3].w`.

```text
D = P - C
q = max(dot(D,D), 0.001)
L = -D / sqrt(q)
u = A.x / min(r / sqrt(q), 1) + A.y
m = A.z * clamp(dot(N,L), -1, 1) + A.w
v = m  if (int(normalTex.a * 255) & 2) == 0
v = max(m,0)^3  otherwise
```

Replace only the PS3 UV expression for E12706's light position
in the replay. The computed lookup reproduces both active Diffuse
layers bitwise at E12706, with zero changed texels at the E12704
prefix and after restoration. This validates the LUT coordinates
for the observed draw. It does not validate the LUT generator or
the remaining lobe equations.

The preceding arithmetic also identifies the fragment values for
the two prior A/B substitutions. `[0].y` scales `q` before
saturation. `[0].z` scales a ray-check value `a` from PS2
before `saturate(2 + 0.5 * [0].z * a - 0.5 * sqrt(q))`.
The sample uses `a = 100` when PS2 exceeds 0.98, and PS2
itself otherwise. The units and CPU writers of these values
remain open.

A second guarded replay replaces the complete shared ray-check
and AABB gate with the combined equations above. The reconstruction
transforms the receiver into world space using `cContext_VMtxInv`,
evaluates the three independent axis terms, and applies the
ray-check scalar before the `[0].w` blend. Both active Diffuse
layers match the original E12706 draw bitwise. E12704 and replay
restoration also match bitwise. This establishes the gating term
for this variant separately from the remaining lighting lobes.

#### Reconstructed primary and secondary local-light outputs

The primary output multiplies the sphere-light LUT sample by
the common gate, light RGB, and the radial weight
`(1 - sat(q * cUkingPointLight[0].y)^2)^2 / pi`.
Above the U threshold from `UKingContext[11].x`, it also scales
the sample by `min(r / sqrt(q), 1)^2 * UKingContext[11].y`.

The secondary output uses the light direction toward a closest
point on the sphere, followed by a GGX distribution and a
Schlick Fresnel term. It reflects the view vector about the
receiver normal, removes the component of `D` along that ray,
then limits the residual length by `r` before offsetting the
light direction. The shader scales the lobe by the squared
radius-over-distance ratio, a roughness redistribution factor,
the screen-space attenuation from `cUkingPointLight[6]`, and an
interpolation of radial fade and view-space light direction.
The same gate and RGB apply. Both exports clamp each RGB value
to 32 before additive blending.

`BOTW_LIGHTPREPASS_SAMPLER_AB=1` replaces both full RGB
expressions for the selected light at E12706. It retains
the native geometry, depth/normal inputs and sampled LUT and
cube textures. At this draw the two active Diffuse layers,
the E12704 prefix, and the restored shader output all match
bitwise. The tested shader math is reproducible in
[`validate_lightprepass_draw.py`](../../tools/research/validate_lightprepass_draw.py).
The match applies to this variant and draw. The CPU light writer,
volume raster coverage, and target inputs for other classes need
independent validation.

The baked I-3 map unit has 18, 17, 20, 8 and 12 instances of
`TwnObj_Village_IchikaraLamp` variants A_01, A_02, A_05, A_06 and
B_01 respectively. The five independently decoded world centers
at E12702–E12710 match individual lamp placements:

| Draw | Lamp variant | Placement hash | Light center offset in Y (m) |
| --- | --- | ---: | ---: |
| E12702 | A_02 | 1760435204 | +0.28 |
| E12704 | A_06 | 1831577493 | +0.33 |
| E12706 | A_06 | 1836201597 | +0.33 |
| E12708 | A_01 | 1996230833 | +0.33 |
| E12710 | A_01 | 2146512545 | +0.28 |

The XZ residuals are below 1 mm at the stored coordinate precision.
All five use `cUkingPointLight[3].rgb` ratios of 1:0.8:0.4.
The product `P[0].x² * P[0].y` is within 7e-8 of 1, and
`P[3].r / P[0].x²` is 3685.54 to two decimals across these draws.
The matching A_01 and A_06 BFRES models place their `IC_Po_OrangeRamp_*`
bone at y=0.3255952 m. A_02 places it at y=0.3331471 m.
Applying each actor's scale reduces the five vertical residuals
to under 0.02 mm. A_05 and B_01 have other bones with the same
`IC_Po_` prefix. The five ActorLinks have no ELink user, and
the local lamp placements have no scalar `!Parameters` entries.
This establishes the authored position path. The ray-check
cube and runtime enable state still need to be resolved.

The authored profile is in `Pack/Bootup.pack` →
`Env/env.sgenvb` → `envobj/pl_ichikara.baglenv`, under the
`LocationalLightRig` AAMP list. Each object has a `BonePrefix`.
For example, an `IC_Po_OrangeRamp_E_00` locator matches
the authored `IC_Po_OrangeRamp_E` prefix. Profiles C and E
both specify RGBA (1, 0.8, 0.4, 1), `LightType` 0 and
`InnerRadius` 0.005. Their `Intensity` values are 4 and 13,
`FlickeringIntensityRate` values 0.12 and 0.2, and
`FlickeringSpeed` is 0.75 for both. The selected GPU records
bind an inner radius of 0.01. That gives an observed factor
of two for these profiles. The per-instance intensity
conversion and flicker time inputs still require the CPU trace.
The model bake now retains the locator transforms and the
environment bake retains the named rig objects.

The JP v208 rig registers its 0x280-byte object and constructor
`0x033e53bc` at `0x033e5038`. The flicker rate and speed values
are at offsets `+0x26c` and `+0x27c`. At runtime the phase is
stored at instance offset `+0x54` and is multiplied by 2π before
three calls to the sine approximation at `0x04210514`. The
intensity modulation is
`1 + rate · sin(θ) · sin(3θ) · sin(5θ)` (θ in radians).
The update also uses the global time step and a randomized factor
for phase, and an instance accumulator divided by 90 for one
multiplicative term. The point-object outputs at `+0xa0` and
`+0xa4` in the first branch still need to be traced into
`UKingPointLight`.

A normal `bake --only sky,models` run with the base and v208
update writes 16 rig documents (114 records). All three selected
lamp GLBs contain their original locator name and the verified
model-space translation in `extras.pointLightLocators`.
On the registered Tarrey day pose, `--locational-light-audit`
reports 43 live placed locators and 43 unique enabled profiles
from the three refreshed lamp GLBs. Comparing their transformed
XYZ centers to the 64 native variant-102 draws finds 29 within
2 mm in each frame. Their largest residuals are 0.313 mm by day
and 0.958 mm by night, using the same viewer locator export for
both native inventories. The E12702–E12710 sample has five
matches with a maximum day residual of 0.283 mm. This cohort
verifies world-transform composition and the profile join,
with other models and native variant-102 lights still open.

After refreshing `Lamp_A_05`, `Lamp_B_01` and the four
`Sighboard_A_01–04` models, the same live audit has 80 unique
profile matches. Compare with
`match_lightprepass_placements.py <inventory> --live-locators <audit>`.
Both native inventories now match **64/64** draw centers within
1 mm, with maxima of 0.452 mm (4188) and 0.957 mm (12902).
The 64 draw records use 62 distinct locators. Each of two A04
signs produces two native lights with the same center and separate
range, intensity and attachment writes. Other shader variants
and offscreen actor eligibility require separate validation.

In both variant-102 inventories, set
`Y = dot(P3.rgb, (0.298912, 0.586611, 0.114478))`.
`Y * P0.y` matches 3000 to within 0.00124 in all 128 draw
records. `P0.x = min(inverseSqrt(P0.y), P0.z)` agrees within
0.00000044 m, including E12696, where the cap reduces the screen
range without changing radial attenuation. The original point
setter at `0x038b5fd0` computes the same RGB weights from
`0x10331a7c–0x10331a84`. The update at `0x038b6424` computes
`sqrt(max(intensity, 0) / threshold)` at point offset `+0xac`;
`0x033de15c` reads a threshold initialized to 0.3 with a
minimum of 0.001. The global's live value and the GPU packing
stage still need to be traced. Measured ranges are consistent
with `Y ≈ 10000 * effective_intensity` under the 0.3 threshold.

The point-light uniform writer at `0x038b6840–0x038b685c`
packs the screen bound from point offset `+0xb0` and inverse
square attenuation from the uncapped radius at `+0xac`.
`0x038b66e4–0x038b6710` applies the associated object's optional
cap to the screen bound. `P0.z` is 20 m by default or the
associated cap when active. `0x038b68b4–0x038b68d8` writes
`P3.rgb` as luma-normalized point color times runtime intensity
divided by the squared inner radius. `0x038b6308` clamps
that radius to at least 0.01 m, so the observed 10,000 multiplier
is the squared inverse of the clamped radius. A fallback
manager-state branch omits the normalization by inner radius
and sets `P3.w` to zero. The 128 captured RGB ratios match
the authored light profiles within 8e-8. The inferred runtime
scalar divided by the authored intensity spans 0.832–1.183.
The native code applies
`1 + rate * sin(2π phase) * sin(6π phase) * sin(10π phase)`
and an elapsed-time fade. The phase state and elapsed time for
each capture still need to be reconstructed independently.

The viewer's hybrid locator fixture now computes `P0.x/y`.
On the 4188 viewer replay, the before/additive/compose events
`22027:22041:22066` change 2,112 primary pixels, write 8,226
nonzero secondary pixels and change 31,588 HDR pixels. The
two lobe comparisons, zero-light isolation and stock restoration
all pass. This run still supplies captured radiance, the cap and
texture inputs to the fixture.

With the same live locator, `--local-light-fixture-repack matched`
uses the authored color and 0.01 m minimum inner radius with the
capture's inferred effective intensity of 10.821503. It reproduces
the previous fixture PNG byte for byte. With `authored`, intensity
comes from the model profile (13), and the viewer computes an
uncapped range of 6.582806 m. Both runs produced Vulkan captures.
The static authored case deliberately omits temporal intensity
state. The ray cube, AABB, cap and sphere LUT remain fixture inputs.
The two additive GPU replays pass their lobe comparisons and
stock restoration. The matched case again affects 2,112 primary,
8,226 secondary and 31,588 HDR pixels. The authored case affects
2,564, 9,306 and 36,811 pixels respectively.

The native E12706 ray-check AABB is consistent with the extrema
of the 54 full-precision ray endpoints. Emit nine normalized
directions per cube face through the 3×3 texel centers. Encode
`floor(255 * hit_distance / cap)` for a hit and 255 for a clear
ray. Use unquantized endpoints when deriving the bounds. Axial
hits and the upper corner include observed truncation and
cap controls. The RPX uploader at `0x038b6878–0x038b68ac`
copies the two associated-object bounds into P1/P2.

The JP v208 update at `0x038beb34` constructs query endpoints
from the light center and the selected normalized direction.
It starts at a distance of twice point field `+0xa4`, ends
at `max(request_cap, 20 m)` and measures hit distance from the
center. The request at `0x038bee14` has entity mask `0x300`,
sensor mask zero and GroundHit selector 15. The call supplies
no actor/group exclusion handle. The public Switch 1.5.0
enumerations label entity bits 8 and 9 as `EntityGround` /
`EntityGroundSmooth`, and GroundHit 15 as `HitAll`.
[Public collision-layer definitions](https://raw.githubusercontent.com/zeldaret/botw/master/src/KingSystem/Physics/physDefines.h)

`BOTW_LOCAL_LIGHT_TERRAIN_RAYS=1` uses the live locator and
baked heightfield to supply PS2 and the bounds once. The
4188 probe hits terrain on 26 of 54 rays at a 20 m cap;
the vertical-down hit is 0.148544 m. The native AABB floor is
0.143575 m below the emitter. Ray checks involving walls or
props still require spatial geometry. The controlled runtime
also retains the recorded cap and sphere irradiance LUT.
The terrain-ray GPU run passes the lobe checks and stock
restoration, changing 2,115 primary, 9,070 secondary and
35,661 HDR pixels. Compared with the captured ray inputs
in the matched-radiance control, the larger secondary
footprint agrees with the omitted non-terrain blockers.

For a CPU control against the collision geometry, run
[`validate_terrain_collision_rays.py`](../../tools/research/validate_terrain_collision_rays.py)
on the local Wii U `35-9.shktmrb` with
`--center 3950.996 233.56274 -1596.7909 --expected-down 0.143575`.
The independently decoded big-endian Havok packfile supplies
2,191 candidate triangles in the fixture region. Of the 54
rays, 27 hit terrain, 32 of the resulting R8 codes match the
capture and the other 22 encode longer distances. The down
ray reports 0.141984 m and code 1. The expected down distance
is 0.143575 m from the native bounds. The standalone test
passes at 2 mm tolerance. The terrain-only probe leaves the
associated static-compound blockers outside its geometry.

Add `--compound I-3-1.shksc --reference-cube ray_check_cube_r8.bin`
to compare terrain and the placed Ground/GroundSmooth collision
group. The one-sided ray check matches 47 of the 54 native R8 values.
The seven mismatches hit three authored placements whose
`I-3_Static.smubin` `LinkTagAnd` records have conditional Delete links.
`UMiiMini_MakeVillage_Invite02` deletes actor HashId `640490708`.
`UMiiMini_MakeVillage_Invite04` deletes `605690253` and `4144219898`.
Applying those three authored deletions in the diagnostic matches all
54 R8 values for E12706. The procedural viewer still uses the
terrain-only control. Its map bake already accepts explicit Delete
flags for visual actors. Share the resolved flag results with collision
and compare a second light before drawing a scene-wide conclusion.

Use `BOTW_LIGHTPREPASS_INVENTORY_FRAME=4188` or `12902` to
discover the packed target by format and additive blend state
and export variant 102 records. Both Tarrey frames submit
108 two-layer draws. Of these, 46 change an active texel by day
and 44 by night. All 64 variant 102 centers agree in draw order
within 0.971 mm, and night/day red intensity ratios span
0.795–1.265. Use both recorded times for the light-on regression.
Wider clock and actor-state coverage remains open. Run
[`match_lightprepass_placements.py`](../../tools/research/match_lightprepass_placements.py)
against the local I-3 actor cell. The night frame matches 45
of 64 records to the selected lamp actors within 1 mm in XZ
using actor root positions.

Set `BOTW_LIGHTPREPASS_FIXTURE_OUT` to a local directory to
export the sampled cube, sphere LUT and relevant numeric
uniforms for an independent shader test. Keep those files
with the local captures.

The hybrid fixture accepts
`--local-light-fixture-locator <actor>/<bone-prefix>` together with
`--local-light-fixture <json>`, `--camera` and `--screenshot`.
For the E12706 control, use
`TwnObj_Village_IchikaraLamp_A_06/IC_Po_OrangeRamp_E` with the
registered 4188 camera and baked model and environment metadata.
It requires exactly one live, uniquely profiled locator within 1 cm of the
capture center. The locator supplies the world center, including instance
scale. The live camera transforms it to view space, where the secondary
screen falloff uses the observed relationships
`P[6].xy = Cview.xy / Cview.z` and `P[6].z = (Cview.z / P[0].x)^2`.
Across the two local inventories the maximum absolute errors are
0.000312, 0.000049 and 0.00156 in those three components.
The hybrid derives the screen range and radial attenuation from
the RGB luma relation. It retains the captured RGB, sphere radius,
distance cap, world AABB, ray-check cube and lookup settings. Use it at the matched scene
and camera to test the locator handoff. The camera-dependent volume and
remaining CPU light inputs require separate validation.
The Vulkan run resolves `IC_Po_OrangeRamp_E_00` at 0.273 mm
from the fixture center. The live-location draw touches 2,112 primary
and 8,226 secondary half-resolution texels. Final field HDR differs
at 31,588 pixels from the zero-light control. Both disjoint additive
outputs reach composition. Zero restores the prior primary and clears
secondary, and removal restores the original HDR bitwise.

The allocation trace places `PreShading(Specular)` on the last
slice of `PreShading(Diffuse)`. That name describes the
attachment. Layer 1 can already contain the shaded bottom
color before local-light accumulation and its contents
depend on the writer. The equations and sampler roles above
are specific to the verified sphere-light variant.
[Allocation and water consumer](wiiu-deferred-shading.md)

Set `BOTW_LIGHTPREPASS_INVENTORY=1` to enumerate the draws
that bind both slices and the downstream pixel-shader views.
After deduplicating the per-slice usage records, frame 4188
has 108 dual-target draws from E12593 through E12827. 46 draw
transitions change at least one active texel. 106 draws use
864 indices and two use 1,056. The two dominant shader
resources account for 64 and 42 draws. E12616 changes 43,934
primary and 51,225 secondary texels. E12646 changes 46,124 and
50,614 with much smaller maximum increments. Those counts
are per-draw changes and overlap across draws.

Cemu copies the target into a separate shader-readable
two-slice array. The class-4 E12911 HDR shader binds that array
at PS10. The live E12911 variant issues one PS10 lookup with
array index 1 after displacement computed from the PS6/PS7
gathers. This is distinct from explicitly summing four
independently depth-weighted values. Its depth/normal costs have
the same opposite-corner difference structure as the viewer's
four-valid-tap path. In GLSL gather order (BL, BR, TR, TL),
let `a = cost.w - cost.y`, `b = cost.x - cost.z`, and
`f = fract(Sem4.xy)`. The resulting UV is
`Sem0.xy + Sem4.zw * (saturate(f + (a+b, a-b)) - f)`.
The native PS6/PS7 guides use a +0.0001 offset in the gather UV;
the viewer also has a separate fallback for missing guide
texels. Validate the guide quantization and sampling at
material boundaries before equating the footprints. With
`BOTW_LIGHTPREPASS_SECONDARY_AB=1`, guarded
replacement clears only E12706's secondary output. The
preceding two slices and E12706 primary remain bitwise equal,
and secondary reverts to its preceding contents. Class-4 HDR
changes at 9,600 pixels (maximum absolute RGB component
delta 1.1875), with the original restored after removing the
replacement. This measures the consumer's response to one
light without discarding the existing contents of slice 1.

With `BOTW_LIGHTPREPASS_AB=1`, offline RenderDoc replay
substitutes a shader that exports zero to both targets.
The substitution applies to every draw using the selected
shader resource. In a replay that passed the restoration
control, 322,846 class-4 HDR pixels at E12911 changed and
no compared RGB component increased. The restoration
control requires bitwise equality in both active Diffuse
layers and in class-4 HDR. It failed in a repeat run, so
the tool flags those runs and suppresses their HDR
comparison. Treat the exact pixel count as a measured
run, pending investigation of replay reproducibility.
Use the single-draw readback above for attribution to E12706.

The host currently evaluates Bevy local lights in
`field_compose` (`SI-LGT-11`). Its terrain lava light is
spawned in `terrain.rs` via `water_material::lava_light`.
The hook for reproducing the reduced pass is after
`preshade` and before `compose` in
`terrain_gbuffer/lighting.rs`. An implementation needs a
separate accumulation for each layer and needs to avoid
counting the same light again in the existing full-resolution
evaluation. A single-layer color fit cannot verify this path.

The public search on 2026-11-29 used
`Zelda Breath of the Wild Wii U agl LightPrePass gsys_light_prepass`.
The recompilation project's public
[native renderer notes](https://github.com/Zarn17521/botwrecomp/blob/main/docs/native-renderer.md)
list `lght.sharcb` as a Wii U shader archive lead. The exact
VS/PS match identifies E12706 in the game's KSys archive
`uking_pass_shader.sharcb` as `lightprepass_point` variant
102. In this variant `IS_ENABLE_SPECULAR`, `IS_ENABLE_CUBEMAP`,
`IS_ENABLE_AABB`, and `IS_ENABLE_AABB_GEO` are 1.
`IS_OLD_LIGHT`, `IS_POINT_LIGHT`, and `IS_ENABLE_CONVEX_HULL`
are 0. Keep the literal options until their behavior is
traced. Native reflection names the four samplers
`cSamplerDepth`, `cSamplerNormal`, `cSamplerRayCheckCubeMap`,
and `cSamplerSphereLight` in slots 0–3. The uniform blocks are
`UKingContext` (256 bytes) and `UKingPointLight` (112 bytes).
[Draw-to-cache match](wiiu-shader-containers.md#linking-a-draw-to-the-cache)

In the viewer, bypassing DrawCross increases the count of
strongly warm display pixels in the foreground ROI from 1,044
to 1,690 as the surfaces underneath become visible. The effect
therefore cannot be assigned to the grass shader based on
the appearance of isolated glints alone.
