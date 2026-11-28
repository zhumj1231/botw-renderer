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
