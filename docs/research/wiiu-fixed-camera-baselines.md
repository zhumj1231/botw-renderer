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
`-OutputDirectory`. Use the [paired story-flag bake](wiiu-paired-tarrey-3830.md#save-flags-and-the-paired-scene-bake)
for `-TarreyAssets`. `-HillsideAssets` can point to the regular
regional bake for frames 78333/85916. Add `-RenderDocCmd` for paired PNG and RDC output,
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

#### Current six-frame reproduction

The 2026-12-02 Windows Vulkan rerun uses observed moisture,
warmed precipitation, terrain clipmap height, registered snow
wind and cube face 0 for all six captures. The snow-day frame
registers cloud offset. Specialized fixture and weather
diagnostics are disabled.

| Pair | Frame | Full MAE (RGB8 codes) | HUD-excluded MAE (RGB8 codes) |
| --- | --- | ---: | ---: |
| Tarrey | 4188 | 13.424 | 12.228 |
| Tarrey | 12902 | 11.915 | 10.529 |
| Hillside | 78333 | 15.244 | 13.836 |
| Hillside | 85916 | 8.992 | 8.142 |
| Snow | 133790 | 12.568 | 11.146 |
| Snow | 142924 | 9.936 | 7.803 |

The observer flags are `-WarmPrecipitation -ObservedMoisture
-RegisteredSnowWind -TerrainClipmapHeight -CaptureCubeFace 0`.
The primary report and image sheet are under `current-six-reference`.
The ground-cover and local-haze mismatches remain visible. Actor
and shadow differences also remain in the full-frame metric.
Overall fixed-camera acceptance is 0/3.

For visual diagnostics, `score_fixed_baselines.py` also reports
the exact RGB8 pixel share and the share with maximum channel
error at most 1, 2 or 4 codes. The denominator is the same
environment mask as the environment MAE. Exact agreement is
sensitive to output quantization, subpixel geometry and moving
effects. Compare the distribution and the full-size residual map
before deciding visual acceptance. A supplied
`--native-class FRAME=RT0` reports the opaque class-8 cohort
separately and can exclude it from the environmental diagnostics.
The usual environment and full-frame results are still reported.

##### Repeatable residual ranking (2371439)

Run `run-foliage-weather-baselines.ps1` twice with the same
Vulkan executable and `BOTW_FOLIAGE_EXPAND_LIGHT=1`, using
nearest foliage sampling in both runs. The runner uses
registered winds, observed moisture, warmed precipitation,
clipmap height, the cube-terrain analyzer and cube face 0.
Hillside also uses the registered cloud state. This control
has no CookSet effect fixture, measured stone cells or
registered turf submission.

| Frame | Environment MAE (RGB8) | Exact RGB8 pixels | All channels within 4 codes | Changed pixels between repeats |
| --- | ---: | ---: | ---: | ---: |
| Tarrey 4188 | 11.6948 | 0.0162% | 8.9258% | 1 |
| Tarrey 12902 | 10.2724 | 0.0152% | 8.3886% | 0 |
| Hillside 78333 | 8.6444 | 0.0813% | 27.9752% | 0 |
| Hillside 85916 | 5.8103 | 0.0283% | 16.7050% | 0 |
| Snow 133790 | 7.8647 | 0.0011% | 15.2101% | 0 |
| Snow 142924 | 8.2551 | 0.0529% | 28.8793% | 0 |

The only different pixel lies outside the environment mask.
On the paired low-pass ranking, the Tarrey firebox crop
`[960,1056) × [384,480)` scores 21.659/27.807 MAE.
Both reference crops have flames. Both viewer crops have
the firebox geometry and lack the flame. The paired hillside
tile at (384,480) scores 8.401/9.933 and shows local grass and
ground detail. The snow tile at the extreme right scores
9.254/9.264. A wider snow rock/fog tile at (864,288) scores
8.437/9.136. These are different residuals from the 142924
conifer sampling crop.

The existing registered flame already reduces its local error.
The next transferable change is the actor-state-to-ELink
lifecycle so an authored loop can start, follow and fade
outside a fixed capture fixture. The existing renderer runs
`Always` actor effects and emits one-shot keys. It has no
owner-scoped route for the persistent chemical key. The
current Tarrey locator bake also lacks the CookSet ELink user.
The JP v208 CookSet ActorLink gives both `ChemicalUser` and
`ElinkUser` as `Item_CookSet`. The original ELink call table
contains a root asset `Chemical_Fire` with runtime name
`Chemical_Fire_CookSet`. The raw table entry does not specify
when the actor's chemical state starts or stops the effect.
The original I-3 map contains the two nearby CookSet actors
with `!Parameters.InitBurnState=true`, including the target
at approximately (3946.7, 233.7, −1603.2). Both placements
were found through the regular static/dynamic map loader.
The baked object placement files currently omit `!Parameters`,
so the initial state must be carried from the raw map to the
runtime without guessing it from the model name or position.
The older bake admitted placed actor users through the
`Always` container filter. Adding the actor-state route
also requires admitting the users of its authored keys.
The local `six-frame-registered-repeat` folder has both runs,
`scores.json` and `paired-priority-crops.jpg`. Acceptance is 0/3.

##### Authored placement starts the cooking fire

The ELink bake now retains `InitBurnState=true` for modeled
actors in the baked cells whose ELink user has a root
`Chemical_Fire` key. It stores the actor name and placement
HashId. On object spawn the renderer adds that key as a
persistent effect and uses the actor's transform. Older
`effects/elink.ron` files still load. For new initial state data,
rebake `--only elink` if the effect file is already indexed.
Otherwise use `--only effects,elink`. Neither step needs to
rebake terrain or models. This path supports authored initial
state. The original gameplay activation and extinguishing
logic still needs a source-backed implementation.

Frozen screenshots warm the placed fire with a seed derived
from the placement and ELink call. The sample duration is
the longest authored emitter lifetime, capped at 480 ticks.
The Tarrey CookSet warms once for 45 ticks and produces 116
particles in both conditions. This is a deterministic
screenshot policy. The interactive path advances by scene time.
The Distorted Alpha path is selected by the exact authored
program hashes, switch values and texture availability.
`BOTW_PARTICLE_DISTORTED_ALPHA=0` selects the generic shader
for comparison. The depth-prepass requirement is unchanged.

| Arm | Day fire-body RGB8 MAE | Night fire-body RGB8 MAE | Day ground RGB8 MAE | Night ground RGB8 MAE | Environment day / night |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original viewer ELink bake | 33.739 | 44.303 | 10.448 | 14.266 | 11.6675 / 10.2076 |
| Initial state and generic shader | 23.061 | 30.441 | 7.947 | 10.480 | 11.4805 / 9.9878 |
| Initial state and Distorted Alpha | 19.787 | 18.980 | 5.296 | 5.771 | 11.4127 / 9.8880 |

These are same-build Vulkan shots with warm precipitation,
observed moisture, clipmap height and the cube-terrain
analyzer. They use no hand-authored CookSet fixture or
position. The independent repeats of the Distorted Alpha arm
are pixel-identical to the first render in both frames.
Rebuilding with Distorted Alpha enabled by default and leaving
the environment override unset gives the same fire crop in
both frames. The full night image matches exactly. The day
image differs at one pixel at (389,204), away from the fire.
An additional night screenshot with the scene clock advancing
shows the same authored fire without the frozen warmup.
The largest paired low-pass residual now covers the skyline
tile `[1056,1152) × [0,96)`, at 15.339/20.007 RGB8 codes.
The fire shape, sparks, lower geometry and skyline still
differ. The whole-pair acceptance remains 0/3.

The local `tarrey-init-burn-16e9816` folder contains the compared
shots, logs, verified old and updated ELink files, image scores,
repeat score and comparison sheet. The ELink-only bake identifies
additional FireWood and SignalFireWood actors with initial fire
but reports four unbaked effect sets for those users. The
on-screen validation here covers CookSet.

##### Authored object light receivers with placement-driven fire

Keep the new ELink bake and both fixed cameras. Enable the
same 42 authored lights with the scene's occlusion bake in
both arms. Toggle only `-AuthoredLightObjectReceivers`.
The object receivers use the existing shared half-resolution
Diffuse buffer. They improve both exposure conditions.

| Display RGB8 MAE | 4188 field only → field + objects | 12902 field only → field + objects |
| --- | ---: | ---: |
| Top skyline x=[1056,1152), y=[0,96) | 16.284 → 9.403 | 20.654 → 12.417 |
| Lamp canopy x=[1088,1152), y=[96,160) | 15.100 → 10.136 | 16.476 → 11.374 |
| Environment | 11.4150 → 11.0555 | 9.8142 → 9.5646 |

With both paths enabled, the largest residual common to the
pair moves to the near foreground tile
`[288,384) × [672,720)`, at low-pass MAE 10.012/9.408.
The side-by-side shows incomplete paving and absent DrawStone.
These runs omit the separate pavement overlap experiment
and the measured-cell stone fixture. The receiver switch
remains opt-in pending validation with visible authored lights
in another scene. The local `skyline-light-receivers` directory
contains both two-frame arms and the advancing-clock smoke
test. Acceptance remains 0/3.

With the object receivers and initial fire held on, adding
`-TerrainObjectOverlap` alone changes the foreground tile's
RGB8 MAE from 12.917 to 10.045 by day and 12.946 to 10.806
at night. Environment MAE moves 11.0555 → 10.9043 and
9.5646 → 9.4308. The overlap restores paving without the
measured-cell stone fixture. With these three controls the
two highest paired low-pass tiles are at (576,0) and (384,0).
Their day/night scores are 9.749/9.402 and 12.753/9.387.
The next pass isolation should distinguish the broad sky
and cloud residual from the remaining stone coverage.
See local `foreground-overlap/scores.json`.

##### Broad sky residual after lights and paving

Keep the placement-driven fire, object light receivers and
terrain overlap. Compare the viewer's live cloud inputs
against the two registered main-view layer states, then
apply those same states to the cubemap too. Use native far
depth to select sky pixels in `[390,949) × [8,124)`.
The final arm keeps registered main-view clouds and uses
the viewer's weather-derived moisture instead of the
observed moisture override.

| Arm | Open-sky RGB8 MAE, 4188 / 12902 | Environment RGB8 MAE, 4188 / 12902 |
| --- | ---: | ---: |
| Live clouds, observed moisture | 7.951 / 8.380 | 10.904 / 9.431 |
| Registered main clouds, observed moisture | 7.915 / 7.424 | 10.928 / 9.240 |
| Registered main and cubemap clouds, observed moisture | 7.916 / 7.424 | 10.925 / 9.230 |
| Registered main clouds, live moisture | 2.993 / 20.303 | 10.234 / 15.674 |

Registration changes the night sky but barely changes the
daytime open-sky average. Adding the cubemap treatment has
no material effect on this sky cohort. Moisture moves the
day and night residuals in opposite directions. Compare
native and viewer uniforms and linear HDR at the sky-dome
draw before using either moisture arm as a calibration.
In the central high tile, the registered main-cloud arm
has mean signed display RGB (−12.96, −9.89, +0.13) at
day and (+1.05, −14.78, −12.28) at night. This broad bias is
larger than the high-frequency star residual. The images,
masks, and both region score reports are local under
`tarrey-cloud-current-55e2f7c`.

The native sky-dome draws are E6016/E4845 and their
256×256 RGBA16F LUT producers are E200/E227. The native
normal fog vector is (4, 0.777742, 0.3, 0.162030) by day
and (4, 1.351659, 0.3, 0.281596) at night. Those values
match the viewer's observed-moisture dome inputs. Comparing
the completed independent and native LUTs on texels whose
alpha exceeds 0.5 in both gives RGB MAE
(0.000852, 0.000724, 0.000213) by day and
(0.000004, 0.000041, 0.000088) at night.

Evaluating the viewer dome formula on the CPU with its
independent LUT and the original camera rays agrees with
the native dome HDR to within 0.004 MAE per channel on both
high-sky tiles. A direct viewer GPU readback was attempted
but the capture stalled. For offline reproduction,
`BOTW_SKY_LUT_AUDIT` exports the latest table in row-major
float32 RGBA. Set `RUST_LOG=warn,render::sky_lut=debug,render::fog=debug`
for the inputs. Inspect the file after screenshot completion
because an early startup bake can have the previous palette.

Native sky RGB on those high tiles barely changes between
the dome and the input of E13390/E11757. It changes much
more during the later reduced Camera volume composite. In
the center tile, native mean linear RGB moves from
(0.336, 0.470, 0.388) to (0.382, 0.493, 0.352) by day and
from (0.027, 0.079, 0.078) to (0.025, 0.115, 0.110) at
night. The native readbacks are local under
`tarrey-native-sky-audit`.

With main-view cloud state and observed moisture fixed, the
registered Camera VolumeMask arm (Fog01 gain 0.35 with the
documented particle warmups and wind histories) changes
open-sky RGB8 MAE 7.915 → 1.543 and 7.424 → 1.056.
Environment MAE changes 10.928 → 8.546 and 9.240 → 7.525.
The viewer simulates and draws the particles and their mask.
Their startup inputs for this control are registered per frame.

With the same cloud and moisture settings but no registered Camera
particle seed or wind history, the simulator reaches open-sky MAE
6.183 / 2.193 and environment MAE 10.014 / 7.858. With the
registered seed and history restored, VFog 0.0001 and 0.35 yield
pixel-identical screenshots for both Tarrey frames. This agrees with
the first alpha plateau of the baked Fog01 ELink curve and the
original's observed alpha of 0.125. The two VFog inputs are experimental
property values.

The same-build holdout uses CubeTerrainAnalyzer, near height clipmap,
observed moisture and registered object wind across the four frames,
plus the recorded main cloud state on the Hillside pair. Set
`BOTW_HAZE_LIVE=0.0001` for the unregistered Camera particle arm and
use the same precipitation warmup in both arms. Scores apply the usual
HUD and actor exclusion masks.

| Frame | Environment MAE, off → live | Selected ROI MAE, off → live |
| --- | ---: | ---: |
| 78333 clear | 12.343 → 8.644 | Crown 11.715 → 14.454 |
| 85916 rain | 6.142 → 5.810 | Crown 8.118 → 4.983 |
| 133790 snow night | 7.865 → 7.788 | Right slope 31.380 → 31.099 |
| 142924 snow day | 8.249 → 7.741 | Right slope 8.745 → 8.745 |

The average environment improvement transfers to these controls.
The clear crown regresses and the snow-night slope stays far from
the reference with this recipe. Keep the Camera volume override
opt-in. Its native input comes from four camera-relative position
queries and a smoothed, mode-capped target. The shared grid also
supports a generic single-position query. Its producer and resource
identity remain open. See [VFog writer and reader](weather.md#21-property-definitions-fact).
Local images and numbers are under `tarrey-cloud-current-55e2f7c/holdout`.

The previous snow material and atmosphere recipe gives a stronger
snow control. Keep the dual terrain-object albedo, foliage Expand,
registered turf, reduced FieldHaze, angular native cubemap filter
and `BOTW_EXPERIMENT_HEIGHT_FOG_YFOG=rgba-range` active in both arms.
Retain the paired registered weather inputs and repeat the same
Camera volume toggle. The night environment is 4.104 → 4.116
and the right slope is 6.250 → 6.287. The day environment is
5.577 → 5.325 and the right slope is 5.453 → 5.553.
The darker snow-night slope in the simpler recipe should therefore
be investigated through the existing YFog and cubemap paths before
considering further Camera volume adjustments. These four images
also retain the registered turf input and do not establish stock-mode
acceptance. Local scores are in `snow-yfog-volume/scores.json`.

On the stronger snow arm with Camera volume off, the highest shared
96×96 low-pass tile is the left snowbank and tree base
`[288,384) × [192,288)`, at 7.714 night and 6.044 day RGB8
MAE. At that tile, previously retained buffer snapshots show the
mismatch already at Scene Compose. In the day snapshot, all 9,216
native pixels have field class 4. The viewer's early field buffer
has 3,244 class-0 pixels there, including 2,363 whose depth matches
within 2 cm. Of the 5,972 pixels where both have class 4, only 247
match depth within 2 cm. The older snapshots and the new A/B have
different render settings. The snapshot identifies a stage to
inspect on the current build before choosing a material or geometry
fix. The confirmed 2,691-index cliff owner described in the right
slope attribution was traced at a separate ROI. Local readback
summary: `snow-yfog-volume/retained-stage-left-cohort.json`.

A new same-recipe 142924 viewer capture at `095feec` renders the
tile within 0.003 MAE of the off-arm reference score. A prefix
search traces 25 grid points to their last depth-changing draw.
The final full field MRTs are native E6331 and viewer E12218.
The current viewer reproduces the earlier class-0 and depth
counts in this tile. The native depth writers at 18 points are
terrain draws E6290/E6296/E6299/E6305. They use the height atlas
and read prior full-resolution albedo, normal and eye depth.
The remaining seven points have object depth writers. At the 18
terrain points the viewer can land in front of or behind the
original. These are camera-axis depth differences.

| Same-build arm | Left tile low-pass MAE, 133790 / 142924 | Environment MAE, 133790 / 142924 |
| --- | ---: | ---: |
| Edge-aligned clipmap control | 7.714 / 6.044 | 4.104 / 5.577 |
| Centered 128 grid with clipmap | 8.477 / 4.366 | 4.171 / 5.630 |
| Clipmap disabled | 7.834 / 6.209 | 4.329 / 6.397 |
| Existing prior-object overlap | 8.672 / 6.234 | 4.346 / 5.599 |

The four Wii U draws share the 62.5 m inner patch origin at
(-3703.86914, -2837.79785), predicted from the camera lattice to
within 0.24 mm per component. They sample layer 7 mip 1 and mip 2.
The morph thresholds are those of the nominal 128 grid.
All 289 vertices in E6296 and all 272 in E6305 exceed the
0.01 secondary-sample threshold, compared with 47/272 in
E6290 and 16/256 in E6299. At the 18 terrain points, the
native terrain draws also change RT1 and move scene depth toward
the eye by 0.009–3.130 m relative to their immediate inputs.
The native buffers and scores are local under `left-snowbank-current`.

The experimental mesh-only morph synthesized mip 2 from the live
asset height atlas and blended the two levels at each vertex
using the camera-derived patch origin and native transition
weights. It kept the viewer mesh topology. The secondary UV
agrees with the original E6296 at the inner patch origin within
2e-7 normalized units. The primary path has a separate transform
and differs by up to 0.13 atlas mip-0 texel at that origin.
The experiment used the secondary normalized transform for both
levels and float height codes, removing the control's sample
rounding. Its opt-in flag was `BOTW_TERRAIN_HEIGHT_MORPH=1`.

| Same-build score, off → morph | 133790 night | 142924 day |
| --- | ---: | ---: |
| Left tile low-pass RGB8 MAE | 7.684 → 8.694 | 6.047 → 6.189 |
| Environment RGB8 MAE | 4.095 → 4.350 | 5.571 → 5.567 |

On 5,900 common class-4 pixels in the day tile, the morph changes
camera-axis depth MAE from 20.04 cm to 19.93 cm and albedo MAE
from 14.90 to 14.91 sRGB8 codes. The 2 cm depth match count
changes from 237 to 254. This minimal depth improvement and the
display regression rule out adopting this implementation. The
prototype was removed from the working renderer. Local
`height-morph.patch`, `morph-depth-ab.json`, cropped MRTs and
`mesh-overlap-ab.json` preserve reproduction and results.
The next controlled comparison is native versus independent
triangle interpolation at the same projected XZ on this patch,
with the two mip transforms decoded independently.
The native triangle readback already predicts all 18 owned samples
within 1.29e-7 normalized hardware depth. RenderDoc Post-VS for
the viewer's indirect child draws fails the same ownership check
at all 14 sampled points. Resolve the selected child and vertex
range, or decode the raw bound mesh and transform, before comparing
triangulation. Local output: `mesh-depth-validation.json`.

###### Direct geometry and height-source comparison

The two current viewer field writers, E12091 and E12092, use
6,912 indices per draw. Decode the bound index range and base
vertex, slot 0 positions, slot 1 per-instance translation, and
the ViewUniform at its bound offset. Project each triangle and
interpolate hardware depth. This reproduces all 14 sampled viewer
depths within 2.24e-7 without relying on the indirect-child
Post-VS export. The two viewer quadrants use a 1.953125 m grid.
The original inner patch uses 0.496032 m spacing, with the same
diagonal orientation on the 1,922 ordinary grid triangles in
E6290/E6296/E6299/E6305. The other 36 triangles are excluded from
that diagonal count.

Sample every third pixel and retain 602 points whose native and
viewer surfaces reproduce the captured depth and whose viewer
triangle vertices fall on the captured native patches. At the
original hit's world XZ, the viewer's vertical MAE is 8.98 cm.
Resampling the original surface at the coarse viewer vertices and
using the viewer triangle indices still gives 8.13 cm. Replacing
those native-sampled heights with the actual viewer heights changes
the result by 5.90 cm on average. These absolute errors overlap
and should not be added. With the native surface held fixed, the
128 and 252 grids give 1.54 cm and 0.077 cm, respectively. Moving
the 252 grid to the native origin leaves that last error nearly
unchanged in this cohort.

| Live arm | Left tile low-pass MAE, 133790 / 142924 | Environment MAE, 133790 / 142924 |
| --- | ---: | ---: |
| 64-quad control | 7.714 / 6.044 | 4.104 / 5.577 |
| 252 centered | 8.268 / 4.605 | 4.228 / 5.684 |
| 256 centered | 8.947 / 4.553 | 4.478 / 5.645 |

On 5,017 common class-4 pixels in the 142924 tile, 252 centered
reduces camera-axis depth MAE from 19.75 cm to 15.76 cm.
Median signed error falls from +15.87 cm to +13.50 cm.
The depth error remains biased and the count within 2 cm falls
from 208 to zero. The 252 grid raises each affected quadrant's
indices from 6,912 to 98,280, including skirts. Both centered
variants stay diagnostic because of the snow-night regression
and the extra geometry.

At 1,024 deduplicated original vertices, sampling the actual
E6296 height atlas with the separate mip-1 and mip-2 transforms
reconstructs height to 0.34 cm MAE. Using the secondary UV
for both raises it to 0.80 cm. Using only rounded mip 1
gives 1.11 cm. Starting at the captured layer-6 parent and
rebuilding layer 7 reproduces the 0.34 cm result. Starting
with baked LOD7 heights and applying the same child build
gives 4.72 cm with edge-aligned source sampling and 4.28 cm
with texel-centered source sampling. Tested LOD8 selects the
same available data as LOD7 for these tiles. The useful missing
input is the native layer-6 height content in this area,
especially before it is resampled up to the near patches.
The same recorded wrap and quadrant transforms let us start at
earlier original layers. Layer 5 gives the same 0.34 cm vertex
error as layer 6. Layer 4 gives 2.16 cm and layer 3 gives
6.38 cm. This narrows the source to the native layer-5 content
or a correction introduced between layers 4 and 5 on this patch.

Local evidence: `viewer-field-triangle-validation.json`,
`snowbank-world-height-holdout.json`, `mesh-overlap-ab.json`,
`centered-252-depth-ab.json` and
`snowbank-atlas-height-attribution.json` under
`left-snowbank-current`. This controls the geometric source
only. Whole-pair acceptance remains 0/3.

Near-only tessellation keeps the native inner patch footprint
at 62.5 m and increases density only in intersecting LOD7/8 viewer
quadrants. The other quadrants retain the usual grid. The frozen
snow camera selects the same four quadrants of one LOD7 tile in
both conditions. These four use 252 quads per tile edge; water
height sampling remains on the control. The left tile low-pass MAE
changes 7.683 → 9.104 at night and 6.048 → 4.597 by day.
Environment MAE changes 4.094 → 4.529 and 5.571 → 5.709.
The localized change reproduces the day benefit and preserves
the night regression, so the prototype was removed. Reproduction
is in local `inner-grid.patch`, `run-inner-grid-ab.ps1` and
`mesh-overlap-ab.json`.

To characterize additions at layer 5, subtract the wrapped
layer-4 prediction from captured L5 M0, then rotate the diagnostic
image to the camera window seam. More than one R16 code differs at
182,230 texels in 4188, 420,931 in 78333 and 244,764 in 142924,
out of 1,048,576 in each. Snow has large contiguous blocks
where almost every texel agrees within one code, adjacent to
regions with structured differences. All three have more than
rounding noise. The local absolute atlas maps preserve the
cohort and layout. They contain no update timing.

In a 120 m square centered on the eye, a direct baked LOD7
texel-center lookup and the native layer-4 upsample give the
following L5 errors. The baked lookup uses independent assets.
The upsample is a diagnostic using the captured native parent.

| Frame | Native parent upsample MAE (R16 codes) | Baked LOD7 field MAE (R16 codes) |
| --- | ---: | ---: |
| 4188 | 10.717 | 3.079 |
| 78333 | 2.581 | 1.613 |
| 142924 | 2.348 | 7.068 |

A single replacement with either source cannot explain the three
holds. To recover the update policy, compare moving-camera captures
that cross a layer-5 window boundary or trace the update's CPU-side
tile selection. Local evidence is in
`L5-parent-source-comparison.json` and the three
`L5-parent-residual-*.png` heatmaps under `left-snowbank-current`.

##### Next paired residual relative to the snowbank

Using the current registered controls for diagnosis, the strongest
shared low-pass tile across the three pairs is the right edge of
Tarrey at `[1248,1280) × [384,480)`. It scores 11.04 / 9.62
RGB8. The adjacent fence scores 9.07 / 9.35 and the firebox tile
8.71 / 10.26. In older retained stage snapshots, 2,586 / 2,584
right-edge pixels and 7,487 / 7,497 adjacent-fence pixels have class
4 in the native field buffer and class 0 in the view's early field
buffer. The viewer's forward objects can still write those pixels
later. Read the actual last depth and HDR writers before attributing
the gap to PBR material, lighting or missing coverage. These stage
snapshots predate the latest combined Camera volume and fire control.
See local `tarrey-right-residual.jpg`, `paired-right-retained-stages.json`
and `paired-priority-after-inner-grid.json`.
A 25-point native prefix trace at this right edge and fence finds
the same ordered-index digests by day and night. Five digests
match unique local baked primitives. At 18 points the last native
field depth writer is the house `TwnObj_Village_IchikaraHouse_A_03`
or nearby lamp `TwnObj_Village_IchikaraLamp_B_01`. The house
writers are Fence_100 and the Base_10 / Base_Floor primitives,
with wood materials HatenoFence_B and IchikaraHouse_G/D/C.
In the right-edge tile specifically, 12 of the 15 grid points
belong to Base_10 or Base_Floor, and three to terrain.
The digest confirms the baked mesh identities.
Current viewer material and lighting equivalence is open.
The point grid, EIDs and material map are local in
`right-edge-native-*/ownership.json` and
`tarrey-right-glb-owners.json`.

###### Tarrey right-edge geometry, material and lighting controls

The retained viewer scenes contain all five matched index streams in
their full-resolution forward pass. At the 18 selected samples,
their scene depths agree with the original within 2 cm. Current
combined-recipe Vulkan capture injection stalled after the 42
authored light receivers were ready. This stage uses retained GPU
replay for buffer evidence and fresh unhooked renderer screenshots
for the paired controls.

A denser diagnostic cross-references the older paired hardware
depths with current screenshots. It finds 2,652 / 2,653 native
class-4 right-edge pixels within 2 cm. The RGB8 MAE on these
pixels is 13.98 / 11.66 versus 6.28 / 5.69 on the other
420 / 419 class-4 pixels. The current view maintains the broad
bias even in the older depth-matched cohort. This comparison is
cross-build, and the sample set includes terrain.

The five viewer BC1 sRGB Albedo textures already match all native
mip payloads. The corresponding native normal and gloss are
packed into a linear BC1 map and sampled together. The stock
viewer uses BC5 slopes and BC4 gloss reconstructed from that
texture. At mip 0 the split-map error is 0.33–0.73° mean normal
angle and 0.14–1.14 gloss codes for these maps. Original albedo
alpha is zero at the 18 points. The generated specular-only
metal/roughness maps have zero metallic input, so removing that
fallback would not isolate the error.

`BOTW_BAKE_PACKED_OBJECT_NORMAL=1` preserves the native BC1
normal/gloss for eligible ordinary objects. The independent
renderer recognizes the alias of the normal and gloss bindings,
uses the regular object slope decode `(255*RG-128)/127`, and
quantizes gloss from blue. The five newly baked asset lines match
every original BC1 normal/gloss mip by SHA-256. Keep the same
two GLBs and replace only their five material bindings for this
test. Controls retain the registered Camera volume, 42 authored
lights with the occlusion bake, object receivers and terrain
overlap. The packed test holds viewer sampler state in this
ordinary material path.

| Arm | Wood point RGB8 MAE, 4188 / 12902 | Right-edge RGB8 MAE, 4188 / 12902 | Environment RGB8 MAE, 4188 / 12902 |
| --- | ---: | ---: | ---: |
| Stock shared lighting and split maps | 6.278 / 8.370 | 12.927 / 10.844 | 8.546 / 7.525 |
| Per-object local lighting and split maps | 7.537 / 8.611 | 13.091 / 11.051 | 8.940 / 7.807 |
| Shared lighting and exact packed BC1 | 6.241 / 8.407 | 12.975 / 10.836 | 8.544 / 7.520 |

The packed BC1 path improves texture fidelity and barely changes
the disputed pixels. The simple per-object lighting fallback
regresses the paired error. Turning Camera volume off improves
the right edge slightly by day and by 1.22 RGB8 codes at night,
while the larger sky error returns. The wood residual still
requires the full lighting and composite split.

Keeping the same recipe and switching off authored local-light
receivers on the objects changes environment MAE to 8.707 / 7.717.
In a separate arm, use the native angular cubemap filter and compare
it to temporal publication with the stock filter:

| Cubemap arm | Right-edge RGB8 MAE, 4188 / 12902 | Environment RGB8 MAE, 4188 / 12902 |
| --- | ---: | ---: |
| Temporal publication with stock filtering | 12.928 / 10.823 | 8.545 / 7.519 |
| Temporal publication with angular filtering | 12.418 / 8.889 | 8.295 / 7.109 |

The filter contributes to the overbright right edge, especially
at night. The result also transfers to the environment mask.
The effect persists with the same publication mode, current
receivers and baked object material. Local A/B is in
`tarrey-right-ambient-ab.json`.
Repeat with Hillside's registered clouds, object wind, observed
moisture and unregistered Camera volume. Angular filtering changes
environment MAE 8.644 → 8.830 in 78333 and 6.112 → 6.018 in
85916. The clear crown regresses 14.452 → 17.054; the rain
ground regresses 12.036 → 12.623. Keep the angular filter
selectable while comparing the native and viewer cubemap mip-0
inputs and their diffuse/specular contribution by surface.
The holdout is local in `hillside-cube-filter-holdout.json`.

Local reproduction: `wood-texture-audit/texture-digests.json`,
`wood-packed/overlay.json`, `wood-packed/channel-delta.json`,
`tarrey-right-normal-ab.json`, `tarrey-right-lighting-ab.json`,
`right-wood-depth-conditioned-display.json`,
`prepare-tarrey-wood-packed.ps1` and
`run-tarrey-packed-normal-stock-bindings.ps1`. Originals were
restored and verified after the experiment.

###### Direct viewer HDR and depth checkpoint

Enable `BOTW_CAPTURE_SCENE=1` with the ordinary fixed baseline
screenshot command. The viewer exports its main-view RGBA16F and
D32 together immediately before `game_postfx`. Both use little-endian
GPU layout, row strides rounded up to 256 bytes, and HDR first.
The D32 rows follow the final padded HDR row. This capture does not
require RenderDoc. It is the input to the viewer's HDR post-process,
before its optional replay overlay, bloom and tone mapping.

The native comparison uses the tone input of E13867 / E12258
and the earlier class-4 compose result at E12911 / E11236.
The native renderer and viewer store HDR in different formats
(R11G11B10F / RGBA16F). Decode both to linear RGB. Select
native RT0 class 4 and forward-depth agreement within 2 cm
using the same viewport. The viewer depth comes from this
capture, and the native depth from the retained G-buffer.
Depth agreement is consistent with the same opaque surface.
Other later draws, including particles, can cover that surface.

| Frame | Crop | Matched pixels | Median depth difference (mm) | Viewer minus native linear RGB, median | Native late RGB MAE | Final RGB8 MAE |
| --- | --- | ---: | ---: | --- | ---: | ---: |
| 4188 | Right edge | 2638 | 0.324 | +.0291 / +.0230 / +.0154 | .0165 | 13.963 |
| 12902 | Right edge | 2639 | 0.321 | +.0049 / +.0172 / +.0255 | .0036 | 11.631 |
| 4188 | Fence | 7552 | 0.404 | +.0163 / +.0159 / +.0081 | .0442 | 10.323 |
| 12902 | Fence | 7553 | 0.864 | +.0034 / +.0098 / +.0103 | .0281 | 10.943 |

The right-edge bias exists at the tone input. It is bright in all
three channels during the day and predominantly blue-green at
night. Native late MAE is the absolute change between the class-4
compose and tone-input images. Its smaller magnitude bounds the
native late contribution in this crop, but does not separate the
viewer's own opaque and late passes. Fence HDR mean red is dominated
by sparse bright outliers. The highest 1% of signed red errors
average +32.36 / +31.82 in linear red, while the other 99% average
−.0412 / −.0737. Use the distribution before fitting the fence
color to its mean.

Suppress only authored light injection into viewer object receivers.
The depth selection counts stay the same, and right-edge HDR MAE
changes .0781 → .0781 by day and .0172 → .0180 by night.
Fence HDR MAE changes .1621 → .1603 and .1508 → .1505.
The test keeps the terrain receivers active and neither removes
the core right-edge bias nor accounts for the fence outliers.
Local data: `scene-readback-current/scene-readback-scores.json`
and `scene-readback-no-object-receivers/scene-readback-scores.json`
under the Tarrey cloud study directory.

For the same depth cohort, suppressing cubemap specular on 4188
changes right-edge HDR MAE .0781 → .0749 and presented RGB8 MAE
13.963 → 13.161. Environment MAE rises 8.546 → 8.817.
Suppressing cubemap diffuse on 12902 changes right-edge HDR MAE
.0172 → .0076 and presented RGB8 MAE 11.631 → 4.418, while
environment MAE falls 7.525 → 7.010. The night signed mean reaches
(−.0046, −.0055, +.0018) before tone mapping. This is a receiver
ablation with the view's diffuse term removed, rather than a
replacement model for the original's ambient lighting.
Compare the native Pre-Shading diffuse and reduced guide on
the matched wood, then isolate the normalization, direction and
sky-visibility contribution in the live path. Raw and presented
night artifacts are in `scene-readback-cube-lobes`.

###### Half-resolution guide alignment and night diffuse

At E12911 / E11236, decode the native PS6 depth guide as
`z = 1 + 24999 * d` and PS7 as R8 normal guide. Compare the four
possible full-resolution source pixels per half-resolution texel.
In the right-edge crop all 768 native depths match the upper-left
full-res pixel within 2 cm in each frame, with median error about
1 µm. The other source corners match 333–573 texels. The R8
guide agrees with the mean encoded RT3 RGB of the upper-left
pixel within 0.24 code MAE. This verifies the source texel
used by the native guide, following the native PS109 depth
formula in [field shading](wiiu-field-shading.md).

Use `BOTW_CAPTURE_FIELD=1` to save the live half-resolution
diffuse after LightPrePass, the RG32F guides (linear metres,
normalized normal code), and RGBA8 Shadow before output.
This uses the screenshot's GPU readback and records rows with
256-byte alignment. Use `BOTW_CAPTURE_SCENE=1` alongside it
to verify the full-resolution depth cohort in the same render.
The `BOTW_FIELD_UPPER_LEFT=1` arm aligns the classifier, Expand,
Pre-Shading and local-light receiver to the upper-left tap.
It stays opt-in pending wider scene coverage.

| Tarrey frame | Right-edge half texels within 2 cm, current → upper-left | R8 guide MAE on shared cohort, current → upper-left | Depth-matched right-edge RGB8 MAE | Environment RGB8 MAE |
| --- | ---: | ---: | ---: | ---: |
| 4188 | 340 → 658 | 3.728 → 0.326 | 13.963 → 14.136 | 8.546 → 8.466 |
| 12902 | 346 → 658 | 3.780 → 0.383 | 11.631 → 11.423 | 7.525 → 7.407 |

The shared cohort holds 331 / 337 half texels. On that fixed
cohort, night median diffuse excess remains
(+.0253, +.1062, +.1851) linear RGB after the guide fix.
The actual native vs viewer median Shadow.w is .2275 vs .2000.
Reweighting the viewer diffuse by `(1 + native_w)/(1 + viewer_w)`
moves its median difference to (+.0278, +.1126, +.1916).
This scalar control tests the sky-visibility multiplier only.
It does not correct the saturation, direct/local lighting,
or capture cube.

For the registered Hillside holdout, keep the same Vulkan build,
temporal cubemap, cloud registration and camera mask. Environment
MAE changes 8.6534 → 8.6257 clear and 5.3769 → 5.4095 rain.
Rain crown MAE changes 5.0617 → 5.2026. The guide correction
isolates a sampling discrepancy; final color still depends
on the corresponding scene input and shading terms.

The same Pre-Shading pixel program is bound at 4188 E11389
and 12902 E9763, SPIR-V SHA-256 prefix `c3adb0d846e5f7e9`.
Its vertex shader has the 12×1 R11G11B10F LightAnalyzer LUT at
`textureUnitVS0`. Live texel 1 decodes to
(1.484375, 0.5, 0.953125) by day and
(3.125, 0.5, 0.875) at night for the near ambient gain,
saturation exponent and saturation scale. The day/night
LUT and consumer checkpoints are local in
`guide-native-uniforms`, `guide-readback-*/guide-common-scores.json`
and `guide-hillside-*`. Compare those native gain inputs to the
viewer reduction and cube direction before changing light intensity.

###### LightAnalyzer gain and directional cubemap readback

Keep the upper-left guide and use `BOTW_CAPTURE_FIELD=1`.
The additional `field-ambient.rgba16f` attachment records linear
directional cubemap RGB and the shader's near-field gain in A.
`field-mean.rg32f` records the 14-direction luminance and analyzed
main-light share in the first two floats. The formats retain their
normal row alignment. The viewer output uses the live source cube,
shader direction, exposure scaling and LightAnalyzer for each frame.

In the native E11389 / E9763 draw, replace only the PS112 Diffuse
export in replay. For the directional readback, forward the result of
the first PS7 cube sample (LOD 3, register `R14i.xyz` immediately
after sample). Separately forward `Sem2.xyz`, which reads the near
gain and saturation parameters. Each unchanged GLSL round trip and
each restoration reproduces the stock Diffuse buffer byte for byte.
Use native R11G11B10F and viewer RGBA16F decoded to linear values.

| Frame and region | Half texels within 2 cm | Native directional median RGB | Viewer directional median RGB | Native / viewer gain |
| --- | ---: | --- | --- | ---: |
| 4188 right edge | 658 | .3242 / .2930 / .1445 | .3961 / .3479 / .2106 | 1.4844 / 1.2217 |
| 12902 right edge | 658 | .0420 / .0635 / .0537 | .0793 / .1259 / .1067 | 3.1250 / 2.5254 |
| 4188 fence | 1901 | .2891 / .2539 / .1367 | .3967 / .3447 / .2111 | 1.4844 / 1.2217 |
| 12902 fence | 1901 | .0420 / .0625 / .0459 | .0547 / .1060 / .0931 | 3.1250 / 2.5254 |

The viewer's night gain is about 19% lower, but the directional
blue median at the right edge is about 1.99 times the native value.
The gain already suppresses some of the excess. On the shared
cohort the median blue residual of the simplified product
`directional * gain` is +.1680. Substituting only the native gain
in that product raises the residual to +.2318. This product does
not include saturation, sky visibility, AO, local lights or
post-processing. The directional samples use each renderer's live
surface normal and bound cube, so both normal-direction and cube
producer differences can contribute. It is a stage attribution,
not a new lighting constant. Prioritize cube producer inputs and
normal direction before adjusting gain.

Local reproducibility: `guide-native-uniforms/probe-radiance.py`,
`*-radiance.json`, and `guide-readback-analyzer/ambient-attribution.json`
in the Tarrey cloud study directory.

The world-to-view rows at VS remapped slots 15–17 in the 4188 raw
cubemap terrain draw E933 give origin
`(3948.434064, 235.288967, -1610.620701)` m by solving
`R C = -t`. E934 and E940 bind the same rows. Apply this origin
with `--cube-origin` in both viewer runs. The night frame has no
fresh raw writer before Pre-Shading, so reusing the measured
day origin there is a sensitivity control. In the final arm,
switch the cube-terrain producer from `--cube-terrain-analyzer`
to `--cube-terrain-diffuse`. These options are mutually exclusive.
The last occurrence on the command line wins.

| Viewer arm | Environment RGB8 MAE, 4188 / 12902 | Right-edge RGB8 MAE, 4188 / 12902 | Right-edge directional blue median, 4188 / 12902 |
| --- | ---: | ---: | ---: |
| Live camera origin and analyzer terrain | 8.4664 / 7.4067 | 13.0551 / 10.7076 | .2106 / .1067 |
| Registered origin and analyzer terrain | 8.5680 / 7.0016 | 13.3049 / 8.9616 | .2485 / .0828 |
| Registered origin and diffuse-only terrain | 8.4461 / 6.7097 | 12.8261 / 7.8780 | .2161 / .0753 |
| Native reference | — | — | .1445 / .0537 |

The last arm reduces both presented errors. The night gain rises
from 2.5254 to 2.9063 while the product's median blue excess
decreases from +.1680 to +.0463. The daytime directional sample
still differs. Do not promote the fixed origin as a general
runtime policy. Reconstruct its live ownership and movement
rule, then check current results in additional scenes and
capture phases. The new diagnostic outputs themselves leave
both original viewer PNGs pixel-identical to the preceding
upper-left baseline. Local evidence:
`guide-native-uniforms/4188-cube-origin-candidates.json`,
`guide-readback-native-origin/ambient-attribution.json`,
`guide-readback-origin-lambert/ambient-attribution.json` and
`tarrey-cube-origin-lighting.png`.

###### Cross-scene cubemap terrain producer

Measure two independent terrain choices at live and registered
cube origins. The existing diffuse-only mode removes sky
reflection and direct GGX, and uses the regular field ambient.
The analyzer mode keeps both specular terms and takes the neutral
LightAnalyzer term. Removing both specular terms **and** changing
the ambient source regresses more than four RGB8 codes in snow
night. For instance, at the live origin the snow-night environment
goes from 4.818 to 9.206. The same diffuse-only switch improves
Hillside rain from 5.410 to 5.178.

The observed original cube-terrain writer uses LightAnalyzer
texels 6/7 and directional diffuse. Use
`--cube-terrain-analyzer-diffuse` to enable both traits at once.
The same-build comparison keeps the upper-left guide,
registered camera focus for Tarrey and Hillside, and measured
origin for snow. The renderer tracks the configured focus
distance for Tarrey and Hillside. These distances come from the
captures. The cube terrain shader switch leaves the main-view
terrain path unchanged.

| Frame | Environment RGB8 MAE, analyzer → analyzer diffuse | Local RGB8 MAE, analyzer → analyzer diffuse |
| --- | ---: | ---: |
| Tarrey 4188 | 8.5680 → 8.4724 | 13.3049 → 12.9207 |
| Tarrey 12902 | 6.9995 → 6.8571 | 8.9552 → 8.2976 |
| Hillside 78333 | 8.6403 → 8.6041 | 13.5260 → 13.4257 |
| Hillside 85916 | 5.3936 → 5.3400 | 5.2483 → 5.0413 |
| Snow 133790 | 4.7867 → 4.7722 | 5.6316 → 5.6638 |
| Snow 142924 | 5.4699 → 5.4219 | 8.4411 → 8.4379 |

The local crops are the Tarrey right edge, Hillside crown and
snow foreground. Environment improves in all six shots. The
snow-night crop regresses slightly. The mixed conditions and
fixed reference locations keep this mode opt-in.

Re-rank broad errors at the combined arm with the same
control-to-native RGB8 low-pass scorer. Tarrey's strongest 96 px
shared tile is now the firebox at (960,384), with 8.87/10.12
low-pass MAE. The viewer flame has more bright sparks outside the
opening. The Hillside tile at (384,480), 8.56/10.11, contains thicker
foreground grass and misses exposed stone detail in both conditions.
The snow tile at (288,192), 5.51/5.79, includes a differently shaped
dark boundary behind the trunk and weaker snow highlights.
The comparison sheet supports these visual observations, not
attribution to individual shader draws. Current paired acceptance
remains 0/3.

Local evidence: `cube-terrain-transfer/scores.json`,
`cube-combined-transfer/scores.json`, `cube-combined-control/scores.json`,
`cube-combined-lowpass.json` and `cube-combined-next-priorities.png`
in the Tarrey cloud study directory.

###### Hillside foreground grass and stone coverage

Use the common tile `x=[384,480), y=[480,576)` with the cube
focus and combined terrain producer above. During native
RenderDoc replay, disable the DrawStone fragment shader
`shader_3534ec2c0c2ab5aa_00000000000787fd`. It has 37 indexed
draws in each capture, totaling 1,123 template blocks per
frame. The captured program and BC1 atlas match the DrawStone
route. Use E11584 in clear and E10343 in rain to read retained
RT0, RT1, RT3 and D32. Removing the replacement restores all
four cropped attachments byte for byte. Use the Blade, Cross
and Cover replacements independently, then together. The
rain replacements also restore byte-for-byte.

| Native writer removed | 78333, pixels with >1 mm deeper visible surface | 85916, pixels with >1 mm deeper visible surface |
| --- | ---: | ---: |
| DrawStone | 93 | 147 |
| DrawBlade | 3498 | 1384 |
| DrawCross | 0 | 0 |
| DrawCover | 0 | 0 |

DrawStone changes RT1 at 299 / 371 pixels, including
changes below the depth threshold. Zero deeper samples
for Cross and Cover does not rule out same-depth writes.
The current viewer has a closer final D32 hit by more than
1 cm at 5,178 / 7,268 pixels outside the respective native
vegetation depth mask. That mask only identifies the exposed
pixels from the three native replacements. It does not classify
the viewer draw responsible.

Build the same 37 cell submissions from the measured
3 m origins, block counts and uniforms. The existing
`--stone-fixture` generates geometry from its own template,
samples baked height, and loads the baked atlas. It imports
no original draw vertices or attachments. Run the four initial
Vulkan arms with normal grass reach and the same frame recipe.

| Viewer arm | Clear tile RGB8 MAE | Rain tile RGB8 MAE |
| --- | ---: | ---: |
| Control | 12.331 | 11.529 |
| Independent DrawStone | 12.376 | 11.517 |
| Blade into experimental G-buffer | 12.377 | 11.878 |
| Both | 12.420 | 11.873 |
| Grass reach at 0.01 | 11.626 | 8.256 |
| Grass reach at 0.01, centered 256-quad terrain | 11.592 | 8.121 |
| Normal grass reach, centered 256-quad terrain | 12.493 | 11.633 |

Switching the regular blade draw to the G-buffer barely moves
the median depth error on original DrawBlade pixels
(0.417/0.391 m with the control). Shrinking viewer grass reach
by 99% reduces the rain tile error but raises environment MAE
from 8.604/5.373 to 9.964/5.950. Outside native vegetation
knockout pixels, the signed median depth error shrinks
from −0.257/−0.349 m to −0.127/−0.116 m. Holding the reduced
reach, the 256-quad arm lowers that median to −0.062/−0.060 m.
With normal grass reach it gives the control medians unchanged.
This separates a grass-coverage contribution from a masked
terrain-height contribution. Adding the measured stones
under the reduced grass also has negligible tile impact.

Keep the rendering choices as diagnostic controls. For the next
coverage change, trace per-cell DrawBlade submissions and the
native near-field wind and height inputs at identified pixels.
A global reach fit would remove grass elsewhere.

The fixed-camera runner accepts `-StoneFixture` and
`-GrassReach`. Local evidence in the Tarrey cloud study directory:
`hillside-ground-owners/trace.py`, `trace-rain-grass.py`,
`*-owners.json`, `*-cells.json` and `coverage-ab-scores.json`.

###### Hillside DrawBlade wind crossover

The two captures submit 159 DrawBlade draws in the same cell order
(52 type 0 and 107 type 1), totaling 34,392 indices over 30 unique
3 m cell origins in both captures. Counts, cell origins, the two
vertex shader hashes and the summary-UV transforms agree. This check
does not establish per-draw index-buffer equality. The only changed
rows in the 22-row remapped vertex uniform block are
`gsys_environment[32]`, `[33]` and `[57]`. They contain the wind strength,
direction and swell clock, the directional transition, and the
transition-weighted directions respectively.

Replace just those three rows with values from the opposite capture
in both DrawBlade vertex shader variants. Check the unchanged GLSL
round trip and the restoration after replacement against the original
RT1 and D32 bytes. Read both attachments at E11584 / E10343 on the
same 96 × 96 foreground crop as the coverage test. Convert D32 to
eye depth with `25000 / (25000 - 24999 * d)`.

| Native receiver frame | Pixels with >1 mm change | D32 eye-depth MAE vs the opposite original, stock → swapped | RT1 pixels still different from opposite original after swap |
| --- | ---: | ---: | ---: |
| 78333 | 4,004 / 9,216 | 356.5 → 24.8 mm | 829 |
| 85916 | 4,006 / 9,216 | 356.5 → 21.8 mm | 701 |

These controls establish wind as the dominant cause of the native
frame-to-frame depth difference in this crop. They do not establish
that the independent renderer already supplies the right blade roots.
The remaining per-pixel differences include inputs that this control
keeps in their original frames.

Both vertex shader variants also shorten near, centered blades
before the nominal segment length is applied. For the root's
view-space lateral coordinate `x` and its distance `d` to the eye,
the length multiplier is
`max(1 - k*(1 - saturate(0.8*abs(x))), 1 - saturate((7.5-d)/9))`,
with measured `k = 0.12849426`.

In the independent renderer, `BOTW_BLADE_CAPTURE` points to a JSON
object with optional `wind` (three float4 rows in 32/33/57 order) and
`near_shortening` (the scalar `k`). Only DrawBlade consumes this
override; tufts keep live wind. Keep the registered cloud, Camera
mask and combined cube/terrain settings from the coverage study.
Run a fresh stock control with `{}`, and supply each field separately
and together. These are the `wind` arrays for the two frames:

```text
78333 [[0.42797133,0.70710683,-0.70710671,0.02416667],
       [0,0.70817393,-0.70603794,1],[0.70710683,-0.70710671,0,0]]
85916 [[0.81046426,0.99998736,0.00499996,1.60593748],
       [0.4900004,0.99999994,0,0.50999963],[0.5099932,0.00254998,0.49000037,0]]
```

| Independent arm | 78333 environment / crop RGB8 MAE | 85916 environment / crop RGB8 MAE |
| --- | ---: | ---: |
| Stock | 8.604 / 12.331 | 5.340 / 11.521 |
| Wind | 8.404 / 13.873 | 5.254 / 11.719 |
| Near shortening | 8.602 / 12.316 | 5.340 / 11.509 |
| Both | 8.404 / 13.871 | 5.254 / 11.717 |

For both inputs, environment exact RGB8 agreement rises from
0.0497% to 0.0574% in clear and 0.0286% to 0.0469% in rain.
The share within four codes in all three channels rises from
28.67% to 30.87% and from 19.65% to 21.71%. The foreground
crop moves in the opposite direction. On the clear pixels
outside the native vegetation knockout, the median signed depth
error increases in magnitude from −0.257 m to −1.114 m.
Keep this control opt-in. Check viewer-only grass ownership and
root placement before using the environment average to choose a
default. Near shortening in isolation has a small effect in this crop.
After gating the near-length math on nonzero `k`, rerunning clear
stock and both gives 12.331 and 13.869 crop RGB8 MAE. The final
PNGs differ from their first runs by 0.0050 and 0.0099 full-frame
RGB8 MAE respectively.

Replay evidence is under local `hillside-ground-owners/`:
`trace-blade-cells.py`, `*-blade-cells.json`,
`replay-blade-wind.py` and `*-wind-crossover.json`. Independent
output is in `blade-input-ab/`, with `run-blade-input-ab.ps1`,
`score-blade-input-ab.py` and `blade-input-ab-scores.json` alongside it.

The original DrawBlade VS reads `grass_summary0` via `textureUnitVS3`.
All 159 draws per frame bind a single 128 × 128 RGBA16_UNORM
resource. At first use, its 131,072-byte readback is identical between
E2648 and E1254 (SHA-256 `83985158bca4745f87cd9d8799c54250e917dc9b1c973c7a4c6da2f9a0916d8d`).
Channel B decodes to 294.646–319.829 m with the native scale of
800 m. Channel A is nonzero in 4,134 texels. Use this texture
as an offline oracle for the viewer's 1 m grass grid and compare
post-vertex root heights before changing the live producer.
The live blade grid calls `HeightSampler::height_at` directly.
The terrain clipmap is blended separately by `visual_height_at`,
so changing the terrain clipmap does not change the live blade
root inputs.
Local evidence: `export-blade-summary0.py`, `blade-summary0.json`
and `*-blade-summary0-*.rgba16`.

###### Hillside DrawBlade root height and amount

The native VS3 sampler uses linear magnification and minification,
wrap on both axes and point mip selection. DrawBlade requests mip 0.
The per-cell UV row gives `uv ≈ world_xz / 48 + (-65.5, 34.5)`
before wrap. Evaluate eight positions per axis within each of the
30 observed 3 m cells, using each cell's captured UV row and
bilinear texel-center sampling. The 1,920 positions are a shared
diagnostic lattice, independent of the emitted blade vertices.

The viewer's 1 m grid has 40.2 mm height MAE against native B before
its blade-root bias and 69.6 mm after the existing −40 mm bias.
Direct texel-center sampling of the finest available asset tile
gives 7.4 mm MAE on the same lattice. The independent height-only
control uses that sampling without the bias and keeps the original
placement, amount and normal inputs. Its foreground crop gets worse
in both frames. Height therefore needs to be evaluated together with
coverage and wind.

The rain capture writes the 128² summary target in E95, E104, E107
and E116. Their fragment shader bytes match the snow summary writer
(`39f2299183ef3ed44474e42bd9b4a2f460278e5d66ceb1e9c4cb450ec24ec84a`).
Let `m` be the edge-weighted blend of primary and secondary grass
texture R and `n_y` the reconstructed vertical component of the
PS2 normal. The writer stores this in summary A:

```text
amount = (0.3 * sat(10*m - 4.5) + 0.3 * sat(10*m - 6.5)
          + 0.4 * sat(10*m - 8.5)) * sat(10*n_y - 6.2)
```

CPU replay of the writer at 1,024 texels in the captured scissors
gives 941 within one R16 code. This includes zero-amount texels. The
largest work remains at the nonzero transition in E107 and E116,
each with about 35 codes mean error in its worst tested instance.
On the 1,920-position comparison, the asset-only ramp with the
texel-center map sample and a flat slope gate lowers amount MAE
from 0.2150 to 0.0642, on a 0–1 scale. At the viewer's 4/255 blade
threshold it reduces false-active positions from 757 to 70 and
introduces 84 false-inactive positions. Changing the asset sampling
phase without the writer equation still leaves 673 false-active
positions. The native slope gate saturates to 1 over this sample,
so this result does not validate slope handling in steeper scenes.

The independent renderer uses baked grass data and its mesh-grid
normal for this experiment. Set `"native_grass_amount":true`
in `BOTW_BLADE_CAPTURE` for the three ramps and slope gate.
Set `"texel_center_root_height":true` separately for the height
control. Do not use captured summary textures as runtime inputs.
Keep the same registered sky, moisture and camera volume settings.

| Independent arm | 78333 environment / crop RGB8 MAE | 85916 environment / crop RGB8 MAE |
| --- | ---: | ---: |
| Stock | 8.602 / 12.336 | 5.340 / 11.521 |
| Height | 8.626 / 13.309 | 5.414 / 12.610 |
| Amount | 8.785 / 11.591 | 5.284 / 9.033 |
| Amount + captured wind | 8.526 / 11.905 | 5.164 / 9.005 |
| Amount + wind + height + near shortening | 8.320 / 12.016 | 5.164 / 9.979 |
| Amount + captured wind + stone fixture | 8.566 / 11.947 | 5.172 / 9.005 |

Amount + wind improves both environment and foreground crop in
both frames. On the native blade cohort, median depth error falls
from 0.417/0.391 m to 0.337/0.225 m. The environment fraction
within four codes in every channel moves from 28.69% to 30.32%
and from 19.66% to 21.76%. Exact RGB8 agreement moves from
0.0500% to 0.0539% and from 0.0279% to 0.0414%.
The height-only column comes from an earlier isolated build
with stock crop MAE 12.332/11.529. The stock and amount
comparisons use a fresh stock run from the amount build.
The crop images still show missing pale stones and mismatched
grass silhouettes. Repeating the stone fixture on the thinner
amount + wind foreground changes final eye depth by more than
1 mm at just 14 crop pixels in each frame. The native DrawStone
ablation affects 93 and 147 pixels at that threshold, so thinning
the grass did not recover the missing stone coverage. Compare
the template's projected footprint, alpha discard and height
before tuning stone lighting. Test the grass amount writer on
the other baseline pairs before considering it for default rendering.

The registered material-parameter stone fixture also changes
depth by more than 1 mm at 14 pixels per frame, with zero overlap
with the 93/147 native stone knockout pixels. At every one of
those native pixels the viewer without the stone fixture has a
surface more than 1 mm closer than the native stone. The same
pattern holds with 1% viewer grass reach. This constrains depth
ownership and leaves the identity of the occluder open. All 37
rain DrawStone Post-VS outputs and their index remaps were saved
for the projection audit. The rain fragment SPIR-V contains no
`OpKill`, `OpTerminateInvocation` or `OpDemoteToHelperInvocation`.
Local records: `stone-projection-ab.json` and `stone-projected/`.

The [offline Post-VS audit](../../tools/research/validate_hillside_stone_projection.py)
reads the handoff ZIP directly. Pixel-center rasterization of the 37
remapped draws assigns all 147 rain knockout pixels to E3970 within
1 mm of the captured D32 eye depth. The median error is 0.018 mm and
the maximum is 0.187 mm. The opposite winding matches zero pixels
within 1 mm. E3970 is the 3 m cell at world XZ `[3180, -1650]`, with 48
blocks. It is cell index 10 in both `85916-cells.json` and
`85916-authored.json`. Compare this cell first in the viewer stone draw.
The Intel Iris Xe Vulkan run at 1280×720 repeats the depth result
with only that cell and 1% grass reach. It changes 14 pixels in the
crop. None intersect the native knockout mask. The stone-free viewer
surface remains 0.097–0.205 m closer than the native stones across the
147 pixels. This run omits the registered cloud state. All 9,216 crop
depths in each Intel run match their archived counterparts within 1 mm.
The viewer D32 is already closer at field geometry entry E18719. It
stays bit-identical across the crop up to E19182. Replay snapshots of
the prior depth-target draws identify E15927 as the last writer on all
147 pixels. Its index buffer and 6,912-index range, index offset and
base vertex match the same terrain mesh in E19161. The isolated stone
draw E19183 writes only the 14 pixels outside the native mask.

The same viewer draw has 576 Post-VS vertices and the same 2,880
remapped indices as native E3970. Rasterizing each draw with its signed
viewport, with depth testing disabled, gives 430 native and 310 viewer
pixels in the crop, with 10 in common. The viewer geometry covers only
5 of 147 native visible pixels. Rasterizing the viewer's front faces
reproduces all 14 D32 changes within 0.182 mm eye depth. Both the
terrain prepass depth and the stone projection require investigation.

Recovered tint and UV fingerprints separate the 37 native draws
into two shared template prefixes. All eight layer 0/1 draws match
the default template, including 102 blocks at E4013. All 29 layer 3
draws match the alternate prefix, including E3970 and the 64-block
E3985. None of those 64 alternate fingerprints occur in the 256-block
default template. The viewer currently uses the default template
for every cell. The observed atlas-layer association leaves the
native template selector open.
The clustered roots use the existing five-center distribution, a
fresh occupancy grid, and the RNG stream after the default template's
258 candidates. The computed roots match all 561 observed layer 3
blocks across the 29 draws. The fixture permits `"template": "clustered"`
on a cell or authored submission. The 64-block E3985 FNV-1a check
covers root XZ, atlas UV scale and center, and tint.

At the 147 viewer terrain hits, the captured native summary B
samples sit a median 45 mm below the viewer surface at the same XZ.
The native no-stone hit differs from the same summary sampler by
a median −0.9 mm at its own XZ. The 45 mm height difference and the
median 0.192 m eye-depth difference to the native no-stone hit use
different coordinates along the same camera rays. Compare the live
terrain mesh's height source and LOD selection on this tile.

With the clipmap enabled, the isolated clustered fixture writes zero
crop-depth pixels. Disabling the clipmap without stones lowers native
no-stone eye-depth MAE at the cohort from 0.185 to 0.016 m. Adding the
clustered fixture then recovers 140 of 147 pixels occupied by native
stones, at 8.8 mm eye-depth MAE. It writes 176 additional pixels, of
which 115 are inside the native E3970 footprint. The crop display MAE
improves from 8.300 to 7.800 with the clustered fixture when the clipmap
is removed. The no-stone display control shows a whole-environment
regression when the clipmap is removed, so the depth result does not
validate dropping it globally.
Switching to a 64-step texel-centered terrain grid with the clipmap
disabled restores the nearer terrain on all 147 pixels and rejects all
clustered stone writes in the crop. This phase control does not recover
the original occlusion boundary.

Local evidence in `hillside-ground-owners/` includes
`compare-blade-summary0-lattice.py`, `blade-summary0-lattice-score.json`,
`hillside-summary-writers/`, `score-hillside-summary-writer.py`,
`blade-amount-ab-scores.json`, and the contact sheet
`hillside-blade-amount-ab.png`.

###### Cubemap source and receiver ablation

For the Wii U JP v208 captures, export all faces of the published
R11G11B10F cubemap bound by Pre-Shading at E11389 / E9763 in Tarrey
and E12655 / E10343 in Hillside. Export mips 0 (64x64) and 3 (8x8).
The two alternate-condition frames have a published cube, but no
raw cube writer was observed before the selected events. Keep their
published resources as references.

On the independent Vulkan renderer, enable temporal publication
and set `BOTW_CAPTURE_CUBE_MIP0=1` before running the fixed-camera
screenshot recipe. It writes six raw 256x256 RGBA16F faces and six
published mip-0 faces in +X, -X, +Y, -Y, +Z, -Z order. Read the files
as little-endian binary. Average linear RGB across faces using
`(1 + u*u + v*v)^(-3/2)` at the texel centers. The numeric distances
below quantify the whole source signal, including scene composition,
history, publication, and resolution differences.

| Frame | Native published mip 0 mean RGB | Viewer raw mip 0, stock mean RGB |
| --- | --- | --- |
| 4188 | 0.3179 / 0.2754 / 0.1635 | 0.4504 / 0.3879 / 0.2234 |
| 12902 | 0.0502 / 0.0761 / 0.0616 | 0.0757 / 0.1405 / 0.1226 |
| 78333 | 0.3095 / 0.2492 / 0.1421 | 0.4768 / 0.3879 / 0.2262 |
| 85916 | 0.2049 / 0.2464 / 0.1182 | 0.3263 / 0.3941 / 0.1745 |

Use `BOTW_CUBE_SIGNAL_AB=no-specular` or `no-diffuse` separately.
These suppress the corresponding opaque field term for the widescreen
baseline view and preserve it in the square capture faces. Within a
filter arm the largest readback change caused by either ablation
was 0.106% of the stock raw RGB mean absolute value. Small raw
changes remain. The arm does not cover every water or particle receiver.

For each RGB8 pixel in the region, subtract the temporal-stock image
from the angular-filter image. This gives vector d. For an ablation
use its own stock/filtered images to calculate vector a. Report
dot(a,d)/dot(d,d), retaining the sign. This measures the change
along the original display delta after the ablation and includes
post-processing. It is not a physical percentage of reflected energy.

| Frame | ROI | Stock to angular ROI MAE | Projection with specular off | Projection with diffuse off |
| --- | --- | ---: | ---: | ---: |
| 4188 | Tarrey right edge | 12.928 -> 12.483 | 0.225 | 0.797 |
| 12902 | Tarrey right edge | 10.823 -> 8.891 | 0.995 | 0.036 |
| 78333 | Hillside crown | 16.747 -> 14.796 | 0.345 | 0.081 |
| 85916 | Hillside crown | 4.983 -> 4.552 | 0.617 | 0.014 |

The Tarrey day delta depends most on specular. At night it depends
most on diffuse. In Hillside, retain both lobes: suppressing diffuse
raises rain crown MAE to 11.167 in the stock filter arm. Those Hillside
rows are from the unregistered Camera volume control. Registering
Camera volume changes clear crown MAE from 13.526 to 14.040 under
angular filtering, versus 5.216 to 4.715 in rain. Environment MAE moves
from 8.653 to 8.595 in clear and 5.409 to 5.298 in rain. This still
leaves a visible local regression in clear. The registered control
also changes FieldHaze weight from 0.0001 to 0.35, so this result
does not isolate Camera volume by itself.

The default angular arm also switches the temporal publication target
from RGBA16F to R11G11B10F. Pin it with
`BOTW_CUBE_PUBLISH_FORMAT=rgba16f` or `r11g11b10f` independently of
`--temporal-cubemap` / `--native-cubemap-filter`. The angular compute
shader retains its packed rounding between angular stages. The
format control isolates temporal publication precision only.

| Registered Hillside arm | Clear crown MAE | Rain crown MAE | Clear / rain environment MAE |
| --- | ---: | ---: | ---: |
| Stock, RGBA16F | 13.526 | 5.061 | 8.653 / 5.377 |
| Angular, RGBA16F | 14.058 | 4.725 | 8.603 / 5.333 |
| Stock, R11G11B10F | 13.444 | 5.119 | 8.620 / 5.350 |
| Angular, R11G11B10F | 13.948 | 4.798 | 8.559 / 5.339 |

Clear crown error increases by approximately 0.5 RGB8 under
either publication format. Rain crown error decreases under either.
A separate default-format rain repeat produced stock crown MAE
5.216, compared with 5.061 in the cross-format run. The rain environment
change in this table is smaller than that repeat's environment spread.
The clear crown result survives the publication format check. In the
2x crop, the original has a thinner apparent bright diagonal branch
than all four viewer arms. Use matched material pixels and branch
coverage before treating the crown's remaining error as a color fit.

The newly refreshed native face 5 is brighter in the viewer before
angular filtering. In 4188, compare native E1224/face 5
(0.2783 / 0.2264 / 0.1513) with viewer face 5
(0.4940 / 0.3774 / 0.2181). In 78333, compare native E1537/face 5
(0.1995 / 0.1946 / 0.0948) with viewer face 5
(0.3177 / 0.3186 / 0.1580). This is an aggregate before-filter
difference. The separate depth-registered face experiment below
controls patch correspondence and isolates the terrain producer.

At the native 78333 cube origin
`(3186.06434,302.83846,-1651.25449)`, repeat with registered cube
clouds and `--capture-cube-face` 0, 3, 4 and 5. This waits for a
viewer face phase, while the assembled cubemap copies the preceding
frame's face. It does not reproduce the original producer scheduler.
The largest mean absolute change on any raw face relative to phase 0
is below 0.00004 linear RGB. The presented environment MAE varies
by less than 0.001 RGB8. Face 5 still averages about 0.3003 / 0.2981 /
0.1501, above the native 0.1995 / 0.1946 / 0.0948. This stable-scene
experiment rules out the viewer's screenshot phase as a practical
fix for the remaining source brightness on 78333. Motion and
temporal lag still require their own comparison. Local score:
`hillside-face-phase/scores.json`.

Local evidence in the Tarrey cloud study directory:
`cube-signal-audit/cube-signal-scores.json`,
`cube-registered-hill-audit/cube-signal-scores.json`,
`cube-format-*/cube-signal-scores.json`, and
`hillside-cubemap-publication-control.png`. This experiment leaves
all default filters intact.

##### Same-build visual residual ranking (2315dfa)

All six presented images were rendered with Vulkan build `2315dfa`.
The environment mask retains 649,800 pixels per frame. The optional
`score_fixed_baselines.py --lowpass` report smooths the signed RGB8
residual with a Gaussian of σ = 4 px, normalizes by the unmasked filter
support, and drops pixels with support below 95%. It compares 96 px
tiles with at least 70% retained coverage. Rank tiles by the lower of
the two frame MAEs to find regions with appreciable error in both
conditions. Isolated features can still dominate a tile. Inspect the
source and viewer images to identify its contents before attributing
the difference to a pass.

| Frame | Environment MAE (RGB8) | Low-pass MAE (RGB8) | Exact RGB8 pixels | All channels within 4 codes |
| --- | ---: | ---: | ---: | ---: |
| Tarrey 4188 | 10.5395 | 7.862 | 0.0060% | 12.18% |
| Tarrey 12902 | 9.6661 | 7.500 | 0.0248% | 10.21% |
| Hillside 78333 | 8.5058 | 5.716 | 0.0503% | 29.73% |
| Hillside 85916 | 4.9511 | 3.726 | 0.0592% | 23.56% |
| Snow 133790 | 5.0462 | 4.362 | 0% | 22.98% |
| Snow 142924 | 5.8083 | 4.299 | 0.1034% | 38.74% |

The Tarrey tile at (960,384) includes the firebox and ground. Its
low-pass MAE is 18.55 in daylight and 23.15 at night. The tile at
(1056,96) covers sky and ridge near the tall lamp and gives 15.00
and 15.05. The large hillside 78333 error at the right edge includes
a moving actor outside the fixed exclusion rectangles. The snow
comparison shows a sustained foreground turf coverage difference.
[Six-frame contact sheet and residuals](../../captures/research-figures/wiiu-six-frame-lowpass-2315dfa.jpg).

For Tarrey, use the 42-light occlusion bake and registered near
FieldHaze birth phase (see the near-haze comparison below). Test
distant FieldHaze with `BOTW_DISTANT_FIELD_HAZE=1` separately from
`BOTW_HAZE_LIVE=0.35`. The final arm uses the registered Camera mask
phase and fitted wind history from “Matching Camera mask particle
state”. Near FieldHaze stays enabled in all four arms this time.
The narrow sky tile is x=[1088,1152), y=[64,128). The wider sky and
ridge rectangle is x=[960,1120), y=[90,180).

| Tarrey arm | 4188 environment | 12902 environment | 4188 narrow sky | 12902 narrow sky | 4188 sky/ridge | 12902 sky/ridge |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Control | 10.5395 | 9.6661 | 26.23 | 31.58 | 16.25 | 13.16 |
| Distant FieldHaze | 10.5416 | 9.6651 | 26.23 | 31.58 | 16.25 | 13.16 |
| Fog01 | 13.9694 | 8.1591 | 27.00 | 26.22 | 18.88 | 9.28 |
| Fog01 with Camera mask registration | 12.8206 | 7.9404 | 25.26 | 25.91 | 17.15 | 9.17 |

Distant FieldHaze submitted 240 indices per frame and left both
target crops pixel-identical to control. Fog01 with mask registration
improves the narrow sky crop in both frames while increasing the
daylight scene error. The firebox tile changes by no more than
1.15 RGB8 MAE across these arms. Keep the mask registration as a
diagnostic. Further work on the sky should isolate the native
Fog01 coverage and the sky color entering ReducedBuffer composite.

For snow, keep the 04:00 and 09:05 inputs, registered cloud offset
and wind, clipmap heights, live FieldHaze and native cascade
projection. Add only `--snow-turf-probe`. It generated 11,964
procedural blades across 197 tiles per frame. The foreground
x=[245,559), y=[470,689) changes 5.894 → 5.723 at night and
8.242 → 8.374 by day. Environment MAE changes 5.046 → 5.123 and
5.808 → 5.879 respectively. Candidate coverage and selection
remain open. Keep the probe opt-in.

The original six-image run did not supply the authored CookSet
effect fixture. A same-build A/B keeps the near-haze inputs, firebox
material and 42-light occlusion bake identical. Both fire arms spawn
`Item_CookSet / Chemical_Fire_CookSet` at
`(3946.687,233.66858,-1603.1757)` and warm 22 ticks; both logs show
38 particles. The Distorted Alpha arm also enables the specialized
program, emitter alpha and authored UV inputs. The control retains
the firebox and embers with no flame emitter fixture.

| Tarrey fire arm | 4188 body | 12902 body | 4188 ground | 12902 ground | Environment, 4188 / 12902 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Control | 33.31 | 43.77 | 12.07 | 9.56 | 10.5395 / 9.6661 |
| Generic | 27.88 | 40.44 | 11.74 | 9.57 | 10.4760 / 9.6406 |
| Distorted Alpha | 16.86 | 17.47 | 8.81 | 7.20 | 10.3444 / 9.4691 |

The body crop is x=[998,1075), y=[424,486), and the ground crop
is x=[972,1120), y=[486,530). The paired firebox tile improves
from 22.13/26.07 to 14.34/14.71. These gains support the
specialized draw route when the fixture supplies the emitter.
The original activation and arbitrary-frame animation phase remain
open. The caller can now pass `-TarreyEffectProbe <json>` to
`render_fixed_baselines.ps1`, with `-DistortedParticleAlpha` for
the specialized arm. The fixture's keys are `file`, `set`,
`translation` and `warm_ticks`. The exact validation renders also
use the previously registered scene inputs in the local recipe.
[Fire particle A/B close-up](../../captures/research-figures/wiiu-tarrey-fire-ab-2315dfa.png).

The independent 12902 render also combines Distorted Alpha with
the registered Fog01 mask. Against the original control, its
environment MAE moves 9.6661 → 7.7431 and the low-pass environment
MAE moves 7.500 → 5.671. The narrow sky is 25.92 and the flame
body is 17.81. The slight regression from the fire-only body's
17.47 measures overlap between the two effects in display space.
Daylight keeps the fire-only arm because the paired Fog01 control
increased its scene error. This is a registered composition with
fixed warmups, so neither its night result nor the combined table
establishes automatic runtime state or whole-pair acceptance.

The local `six-frame-refresh-2315dfa` directory retains the exact
inputs, executable hash, `registered-score-v1.json`,
`paired-ab.json`, `tarrey-fire-ab.json`,
`tarrey-night-composed/score.json`, arm logs and full-resolution
images. The registered fixture comparison still leaves whole-pair
acceptance at 0/3.

##### Tarrey main-view cloud phase and depth-separated skyline

The 1656-index native producers on the ReducedBuffer are E13054
and E13058 for 4188, and E11416 and E11420 for 12902. View-space
heights identify upper then lower in both frames. The upper layer
uses four textures by day and two at night, with texture-blend
factors 0.21458 and 0 respectively. The lower layer uses blend
factors 1 and 0.88929. Export the uniforms with
`export_wiiu_cloud_state.py` and `BOTW_CLOUD_FRAME=4188` or
`12902`. Use the local JSON via `--cloud-capture-state`.

The Vulkan `2315dfa` renderer evaluates its own cloud geometry,
textures, depth and composition. The daylight A/B keeps the
Distorted Alpha fire arm above. The night A/B keeps that fire arm
plus the registered Fog01 mask. Only the main-view cloud-state
fixture changes within each pair.

| Region | 4188 control → registered (RGB8 MAE) | 12902 control → registered (RGB8 MAE) |
| --- | ---: | ---: |
| Environment | 10.344 → 10.194 | 7.743 → 7.542 |
| Depth-confirmed open sky | 3.766 → 2.993 | 2.122 → 1.055 |
| Depth-confirmed sky, right rectangle | 8.343 → 7.296 | 2.596 → 1.714 |
| Mixed top-right tile | 26.233 → 26.446 | 25.915 → 25.901 |

Open sky is x=[390,949), y=[8,124), and the right rectangle is
x=[944,1144), y=[12,200). Both select the far-depth pixels common
to the original and the available viewer depth captures. The rocky
edge requires its own diagnosis: only 262 of 4,096 pixels in the
previously named narrow sky tile are sky. All other 3,834 pixels
are native RT0 class 4, with median camera depth near 244 m.
After cloud registration their RGB8 MAE is 27.29 by day and 27.58
at night.

Native E13390/E11757 and the earlier fitted Fog01 viewer captures
at E25125/E25036 provide full-resolution HDR before and after
the ReducedBuffer composite. On common open sky, per-channel
linear MAE changes 0.09427 → 0.06703 by day and
0.01836 → 0.00357 at night. The corresponding daylight right-sky
MAE increases 0.08478 → 0.10963. The captures compare the older
fitted Fog01 recipe and predate the standalone cloud-state A/B.
Their HDR taps locate the stage carrying the residual. They do
not measure the cloud-state change itself.

The earlier viewer G-buffer readback has median absolute depth
differences of 4.1 mm and 6.4 mm on the native class-4 tile.
Within a 2 cm depth match, the 3,158 day and 2,419 night samples
all have zero in the viewer's field class and field albedo
targets. Direct RT0 and RT1 readback from the fitted Fog01
viewer captures at E22540/E22451 also returns zero on both
near and far depth-matched cohorts. The viewer's forward and
field routing need a draw-level check before treating these
zeros as the cause of the displayed error.

Splitting the mixed tile by native camera depth isolates the tall
near lamp and its canopy from the ridge. In the registered-cloud
arms, surfaces within 40 m account for 1,808 day and 1,786 night
pixels and give 39.38 and 52.73 RGB8 MAE. The corresponding surfaces
beyond 150 m give 16.49 and 5.65. The enlarged crops show that
the canopy is especially underlit in the viewer. Removing the 42
occluded authored lights changes that near cohort by at most one
RGB8 code in either frame. The current authored light path has
little influence on those pixels. Identify the native canopy
material draw and receiver route before tuning light intensity.
[Lamp canopy and ridge crop](../../captures/research-figures/wiiu-tarrey-skyline-depth-crop-2315dfa.png).

Local `tarrey-sky-attribution-9038d5d` retains the fixture
inputs, four composite event reports, `cloud-attrib-score.json`
and the depth/class cohort reports, including
`lamp-roof-lights-ab.json`. RenderDoc PixelHistory alone
reported writes inconsistent with the corresponding direct
attachment reads at the queried viewer coordinates. Keep the
raw readbacks as the authority for these class counts.
[Main-view cloud phase A/B](../../captures/research-figures/wiiu-tarrey-cloud-phase-2315dfa.jpg).

##### Authored sphere lights on forward opaque receivers

Native albedo PixelHistory at (1120,96) and (1092,112)
identifies the 1,149-index draw E3439 by day and E2291 at night.
The independent asset has the matching wood primitive in
`TwnObj_Village_IchikaraLamp_B_01`, instance 802051580.
The native near-crop Diffuse layer grows by a median linear
RGB of (2.346, 1.879, 0.936) by day and (2.294, 1.831, 0.916)
at night after Pre-Shading. Direct per-draw layer-0 readback
isolates the source. E12616/E10950 change 386/381 texels in
the half-resolution rectangle x=[544,576), y=[32,64).
Both centers match the baked `IC_Po_OrangeRamp_I_00` locator
within 1 mm. In the captured pair the native center illuminates
the near structure through LightPrePass.

In the independent implementation, the additive sphere shader
previously used a depth-equal class mask for terrain receivers.
Set `BOTW_AUTHORED_LIGHT_OBJECT_RECEIVERS=1` along with
`--authored-local-lights` to submit each scissored locator for
ordinary opaque object classification as well. The extra class
reuses the normal prepass and camera depth, then writes the primary
lobe into the existing shared half-resolution Diffuse buffer. The
forward shader consumes it through its existing depth/normal-guided
footprint. The object receiver contributes no secondary lobe because
its normal prepass has no gloss.

| Same-build Vulkan RGB8 MAE | 4188 field only → objects | 12902 field only → objects |
| --- | ---: | ---: |
| Canopy and supports, below 40 m | 39.384 → 10.441 | 52.729 → 15.937 |
| Whole mixed tile | 26.446 → 13.794 | 25.901 → 10.153 |
| Far ridge in that tile | 16.493 → 16.763 | 5.652 → 6.225 |
| Environment | 10.194 → 10.029 | 7.542 → 7.392 |

Both field-only controls reproduce the earlier cloud-registered
images pixel for pixel. The change recovers most of the local
warm lighting. The far ridge slightly regresses and the daytime
underside and nighttime highlights still show differences.
Keep this path opt-in pending another scene with authored lights
and a pass-level isolation of the residual. The test neither
requires a lamp-specific shader nor imports native light attachments.

Local `tarrey-canopy-4cb3cb1` holds the native writer and sphere
reports, `canopy-receivers-ab.json`, Vulkan logs, and the full
screenshots. The render crate test run passed 194 tests with
four ignored. Replacing only Tarrey in the six-frame diagnostic
with the final registered cloud and receiver arms brings Tarrey
low-pass environment MAE from 7.862/7.500 to 7.354/5.274. The
largest shared Tarrey tile is now the right edge at (1248,384),
followed closely by the foreground at (288,672). The paired
firebox tile is 9.175/10.430, previously 18.55/23.15 in the
initial six-image run. This cumulative comparison includes the
fire, cloud, night Fog01, and receiver changes. The other four
images are reused from the earlier build in
`updated-six-score.json`. Whole-pair acceptance is still 0/3.
[Opaque receiver A/B](../../captures/research-figures/wiiu-tarrey-opaque-light-receiver-ab.png).

The foreground tile x=[288,384), y=[672,720) misses visible
paving and rock detail in both conditions. All 4,608 native
pixels in the tile have RT0 class 4. In the earlier viewer
composite captures only 13 day and 11 night pixels exceed a
5 cm camera-depth difference. This favors inspecting the
material/terrain blend and receiver data at matching depth.
[Remaining Tarrey crops](../../captures/research-figures/wiiu-tarrey-after-opaque-receivers-regions.png).

##### Re-enable terrain overlap on the current Tarrey comparison

The recent Tarrey frame recipe omitted the previously verified
`BOTW_FIELD_TERRAIN_OVERLAP=1` path. Re-run the final cloud and
opaque-object receivers pair with this one additional switch.
The terrain pass restores the major exposed part of the Spring
paving material in both frames using independent scene inputs.

| Display RGB8 MAE | 4188 off → on | 12902 off → on |
| --- | ---: | ---: |
| Foreground tile x=[288,384), y=[672,720) | 13.781 → 11.558 | 12.874 → 10.721 |
| Wider foreground x=[225,440), y=[604,720) | 12.901 → 11.362 | 11.014 → 9.328 |
| Environment | 10.029 → 9.936 | 7.392 → 7.248 |

`render_fixed_baselines.ps1` exposes `-TerrainObjectOverlap`
and `-AuthoredLightObjectReceivers` for reproducing these
controls. The second switch requires `-AuthoredLocalLights`.
The overlap still uses the experimental prior-material targets.
[Foreground overlap A/B](../../captures/research-figures/wiiu-tarrey-foreground-overlap-01d10b5.png).

The dark stones on and beside the paving remain absent with
overlap on. Direct native RT1/D32 region readbacks put them
before terrain E5934/E4763. At the seven sampled stone pixels,
each retained pre-terrain write has identical albedo and depth
to the end of the native G-buffer. E5132/E3984 own five of the
points, E5126/E3978 and E5129/E3981 own one each. All six draws
use the same shader pair and 256² BC1 sRGB texture. Each
index buffer repeats a 60-index, 12-vertex block. The three
batches contain 66, 23 and 48 blocks in both frames.
All 30 undirected edges appear twice and all 12 vertices have
degree five, giving icosahedral topology. All three paired
packed streams, index buffers and shader binaries are
byte-identical across day and night. The 23- and 48-block
streams are also byte-for-byte prefixes of the 66-block stream.
The vertex program reads the same packed offsets against a
different tile origin and height input per draw. Captured
runtime origins are (3945, −1614), (3948, −1617) and
(3948, −1614) in XZ, with a 3 m edge. The prefix reuse points
to a shared ordered template with per-tile submit counts.
The CPU generator, count rule and terrain texture selection
still need to be identified before adding independent stones.

The local `tarrey-foreground-01d10b5` directory holds the
`overlap-paired-scores.json`, native RT1 and D32 crops,
`prior-rocks-*.json` and `rock-paired-inputs.json`. The restored
paving is a paired improvement. Whole-pair acceptance remains
0/3.

##### Tarrey DrawStone asset and vertex-height validation

`Pack/TitleBG.pack:Model/Terrain.sbfres` names the path
`TeraFlower/DrawStone__Stone`. Its `Stone` material binds
`FlowerStoneAlb` as `_a0`. The authored shape contains one vertex
and three indices, so it does not supply the geometry seen in
the G-buffer. Deswizzle the mip 0 of `FlowerStoneAlb` from
`Model/Terrain.Tex1.sbfres` and compare against Pixel Shader slot
3 in native 4188 E5132. All six 256 × 256 `BC1_SRGB` slices match
byte for byte, 32,768 bytes per slice. The three foreground
draws use the same material texture.

The capture binds a 128 × 128 `R16G16B16A16_UNORM` VS texture
with a wrapped, linear sampler. For the three foreground cells
the world coverage of that texture is 48 m per axis. With
captured remapped constant rows `U`, let `a = Sem0 / 255`,
`b = Sem1 / 255`, and `n = max(Sem2 / 127, -1)` for the
unsigned and signed packed attributes. The vertex program is
equivalent to the following operations:

```text
size = (1 + b.x * U0.z) * a.z
q = 2 * a.xy - 0.5 + n.xz * (size * U1.y / 3)
uv = U5.zw + q * U5.xy
worldXZ = U6.zw + q * U6.xy
T = sample_wrapped_linear(uv)
slopeXZ = 2 * T.rg - 1
Ny = sqrt(1 - clamp(dot(slopeXZ, slopeXZ), 0, 1))
worldY = 800 * T.b + (n.y + U1.z) * size * U1.x
       - 10 * (1 - clamp(5 * Ny - 3, 0, 1)) - 0.15 * U2.x
```

Against 3,288 post-VS vertices from both frames, rounding the
software bilinear height to the nearest UNORM16 code before
applying the local offset lowers per-draw mean absolute Y error
from 2.029–2.828 mm to 0.010–0.032 mm. Per-draw P99 is at most
0.036 mm, with four vertices still over 1 mm. This reproduces
the observed capture sampling behavior. The steep-slope term
is present in the program and evaluates to zero on these cells.
Sampling the independent baked LOD8 terrain at those XZ
positions gives 1.85, 3.52 and 4.78 mm mean absolute source-height
error using texel centers.

Both frames have the same 35 drawn cells and per-cell counts
for this shader pair. The `U4.w` values are 3, 4 and 5, with
respective observed prefixes of 5–51, 51–256 and 7–71 blocks.
For value 5, 13 of 30 draws submit 71 blocks. Regressing
those 30 counts against distance, nearby Grass Height or
individual MATE material fractions gives no simple linear predictor.

The updated JP v208 `U-King.rpx` binds the DrawStone name and
type 4 to the virtual table at `0x103387c0`. Its type-4 template
descriptor at `0x10337fc4` specifies default seed `0x41234567`,
capacity 256 blocks and stride 12 B per vertex. The virtual
vertex and index writers are `0x0390dd44` and `0x0390e2c8`.
The static index writer emits four rings of five triangles.
The shared template setup uses 25 RNG words per candidate,
including the caller's initial selector draw. Center coordinates
use Box–Muller samples, a scale of 1/6 and bias of 0.5 before
UNORM8 packing. The remaining packed random fields use
integer multiply-high. Duplicate packed roots on the wrapped
128 × 128 occupancy grid are rejected after consuming their
words. The verifier uses the fixed signed normal axis ordering
observed in the captures. The executable builds that normal
table at runtime, so its initializer is still unverified.

[verify_drawstone_template.py](../../tools/research/verify_drawstone_template.py)
takes the updated RPX, optional raw little-endian u16 index
streams and optional `--packed` vertex readbacks. It reproduces
all 16,440 indices and 39,456 vertex bytes from the six
foreground draws. E5138, E5189 and E5195 are separate native
4188 holdout draws of 71, 209 and 256 blocks. All indices
and packed vertex bytes also match in these draws. The
full 256-block prefix needs 258 candidates. DrawStone still
needs independent per-cell submission and a live renderer pass.

`cargo bake --only grass` now exports `grass/stone.ktx2`
using the authored levels from Terrain.Tex1 and Terrain.Tex2.
All 54 layer-level subresources in the KTX2 match native 4188
E5132 PS slot 3 byte for byte. This checks the standard bake
output in addition to the earlier mip 0 deswizzle experiment.

The vtable slot at `+0xf4` resolves to `0x0390934c`. In the
short-cell path, the caller forms a distance-dependent multiplier
from the quantized distance at cell offset `+0x10`, with an
override to 1 for input types 2 through 5. It multiplies that
value by the result of `0x035af91c` at `0x03908474`. The
`0x03908aec` call supplies the result in `f1` and sentinel
`0xffff` in `r6` for whole-template mode. That mode submits
`trunc(256 * ratio) * 60` indices for type 4 at `0x03909940`.
The bin and prebuilt-list branches have separate code paths.
The helper reads flags at cell `+0x08` and follows the pointer
at `+0x0c` to a summary with terrain/material attributes.
The Stone constructor at `0x036dff58` installs the vtable
at `0x036e00ac` and the registry loop stores that object in
slot `0x84`. Selector 11 chooses that slot and passes case 2
to the density helper. Case 2 reads the signed selector at
summary `+0x36` and looks up a record via `0x035c6a2c`. It
multiplies the UNORM8 coverage at summary `+0x26` by a lerp
between the selected record's `+0x15c` and `+0x16c` floats.
The lerp input is a clamped affine transform of a further
summary byte selected by the record. The short-cell distance
multiplier is forced to 1 for case 2 after its initial gate.
The shader atlas layer is separate from this CPU selector.
Reconstructing those summary bytes from world data and
predicting all 35 counts remain open.

The 4188 E5132 output merger binds slots 0, 1 and 3 with formats
`R8G8_UNORM`, `R8G8B8A8_SRGB` and `R8G8B8A8_UNORM`.
They are the same attachments as the main terrain draw E5934.
The PS writes RT0 R = 4/255 and G = PS row 1.z, observed as
96/255 for E5132. RT1 RGB is `Sem0.rgb * FlowerStoneAlb.rgb`
with alpha 0, using the atlas layer from PS row 0.w. RT3 XYZ
is the encoded view normal from `Sem2.xyz`. RT3 alpha contains
`(4 * floor(dot(RT1_linear, vec3(0.298912, 0.586611, 0.114478))
* PS_row2.w * 191.25) + 1) / 255` before UNORM conversion.
The RGB in the texture sample register is overwritten before
the RT0 export.

For offline replay, the local `tarrey-stone-inputs-4be0592`
directory contains `native-4188.json`, `native-12902.json`,
`stone-height-quantization.json`,
`independent-baked-stone-height.json`, `stone-atlas-parity.json`,
and `rpx-stone-template-parity.json`. The 4188 holdout is in
`rpx-stone-template-holdout.json`. The source-to-KTX2 and
attachment checks are in `stone-bake-mip-parity.json`
and `stone-mrt-4188.json`.

##### DrawStone in the independent G-buffer

`--stone-fixture <json> --terrain-deferred` enables SI-GRS-13
for fixed-camera comparison. The JSON contains per-cell origin,
submitted count and material parameters. The renderer generates
the index and packed-vertex template itself, reconstructs the
height and surface direction from the baked terrain on a
0.375 m lattice and reads the baked `grass/stone.ktx2`.
The native sampler is wrap, bilinear, nearest mip and no bias.
The renderer uses that sampler and the native class-4 MRT
payload. The Rust template and index checksums match the
full 256-block native readback. No captured geometry, texture,
depth or G-buffer is needed to render the comparison.

The same-build Vulkan on/off run uses the registered Tarrey
day and night inputs and terrain-paving overlap. It restores
the foreground stones in both conditions:

| Display RGB8 MAE | 4188 off → on | 12902 off → on |
| --- | ---: | ---: |
| Foreground tile x=[288,384), y=[672,720) | 11.558 → 10.330 | 10.721 → 9.256 |
| Foreground x=[225,440), y=[604,720) | 11.362 → 9.981 | 9.328 → 7.720 |
| Environment | 9.936 → 9.872 | 7.224 → 7.142 |

The `stone-live` folder under the local batch directory holds
`cells-4188.json`, `cells-12902.json`, `render-stone-ab.ps1`
and `drawstone-ab-scores.json`. Color and stone silhouette
differences remain in the crop. This is a geometry and shading
control with registered submission. Whole-pair acceptance is
0/3.
[Native, off, on and difference crops](../../captures/research-figures/wiiu-tarrey-drawstone-ab.png).

##### DrawStone material and density inputs from vege.bvege

`Pack/TitleBG.pack` contains
`Terrain/System/tera_resource.Cafe_Cafe_GX2.release.ssarc`,
which contains an AAMP archive named `vege.bvege`. Its
`tera_mat.geo_id` array maps base terrain material IDs to
`geo_set_NNN/info`. The latter supplies
`tex_id`, `tera_nrm0`, `1.5 * tera_nrm1`, `spike`,
`size`, `size * aspect`, `y_pos`, `col`,
`col_width` and `spec_mask` to the verified DrawStone
material slots. The three distinct records in both Tarrey captures are:

| `geo_set` index | Default terrain material ID in this area | Atlas layer | Draws per frame | Density min / max |
| --- | ---: | ---: | ---: | --- |
| 000 | 11 | 3 | 2 | 0.02 / 0.25 |
| 002 | 9 | 4 | 3 | 0.20 / 1.00 |
| 009 | 24 | 5 | 30 | 0.00 / 0.28 |

All 70 draws match those source values within `1.5e-8`.
Profile 009's authored maximum gives
`trunc(256 * 0.28) = 71`, matching the repeated upper count.
The record values also explain why identifying a profile
by atlas layer alone is ambiguous across the world.

`cargo bake --only grass` emits `grass/stone-profiles.ron`.
A fixture with an `authored_cells` list gives the renderer
`origin`, `blocks`, `sink` and `rt0_green` for each cell.
The renderer selects the profile from the baked terrain at
the 3 m cell center using the default mapping and MATE
blend. That selection matches all 35 captured cells in each
Tarrey frame. Alternative controls at the near or far
cell corner each produce several mismatches. Native category
overrides remain outside this center-sample control.
Both same-build Vulkan screenshots are pixel-identical to
the corresponding fixture with registered material parameters.
The `stone-live/authored-profile` folder contains
`capture-uniform-parity.json` and `same-build-vs-registered.json`.

The CPU coverage and distribution paths are separate.
The summary writer samples two material IDs plus one blend
byte and stores them at `+0x07..+0x09`. `0x035c6878`
selects the profile, honoring valid category overrides and
using the blend threshold 128 for two valid candidates.
`0x035c6c08` in mode 0 linearly interpolates the
two predicates `density_max > 0` using `(blend - 1) / 254`.
The writer scales and truncates that coverage into `+0x26`.
For the density input, the writer calls `0x0370b43c` on the
same world XZ divided by 96 m. The shared 32 × 32 map is
filled by octave accumulation at `0x0370b2a8`. It is sampled
at nearest points, with rotations 0, 1, 2 and 2 for summary
bytes `+0x38..+0x3b`. Case 2 uses the profile's
`distribution_type` as the byte index and returns
`density_type` separately. The JP v208 parameter constructor
registers the names at `0x035c4694` and `0x035c46d0`.
The generator's unique direct caller
`0x035ae5fc` sets two octaves, initial amplitude 0.5 and an
octave amplitude multiplier of 0.3. Its noise state initializer
uses seed `0x23456789` at `0x0370adac`. It takes the high 23
bits from each `sead::Random` output, scales the unit float by
255 and truncates to build the 32 × 32 byte lattice. The float
map accumulates two periodic bilinear lattice samples. In lattice
units the coordinates are `(x + 16, z + 16)` and
`(x/2 + 8, z/2 + 8)` for an output grid index `(x,z)`.
The consumer indexes the map with the first rotated world
coordinate as row and the second as column. The summary multiplies
by 255 and truncates. Constructor stores at `0x035ae630` and
`0x035ae648` establish the case-2 density transform:
`t = clamp(fma(noise_byte / 255, 4.16, -1.35), 0, 1)`.
It interpolates the profile's min and max using `t`, then
multiplies by the independent coverage term.

The local control `reproduce-stone-density.py` generated the
procedural map. The direct center lookup with full coverage matched
7/35 native draw counts, with mean absolute error 37.23 template
blocks. Neither corner phase nor transposed lookup resolved the
counts (`density-affine-controls.json`). Applying coverage from
the baked center MATE sample matched 8/35 counts and increased
the mean absolute error to 38.20 blocks
(`density-coverage-control.json`). In E5126 that sample yields
coverage byte 152. Even at maximum profile density it caps the draw
at 42 blocks, while the original draws 66. This supplies a
counterexample to using that baked sample directly for coverage.
The live renderer still takes the measured count. Follow the
world XZ and material readout used by the cell summary before
replacing the fixture count.
Whole-pair acceptance remains 0/3.
[Native stone counts by 3 m cell](../../captures/research-figures/wiiu-tarrey-drawstone-cells.png).

##### Hillside right-slope short-grass color control

Run the hillside pair with the cubemap terrain analyzer
option held on and switch only `BOTW_GRASS_COLOR=data`.
This makes the short-grass shader fall back to its baked
species/map color instead of the live material color grid.

| Region | 78333 stock → baked RGB8 MAE | 85916 stock → baked RGB8 MAE |
| --- | ---: | ---: |
| Full frame | 15.023 → 15.002 | 9.153 → 9.124 |
| Right slope, [1120,1280) × [360,450) | 28.004 → 28.004 | 5.473 → 5.473 |
| Right slope, [1120,1280) × [450,540) | 27.360 → 27.436 | 8.798 → 8.696 |
| Upper sky check, [240,880) × [10,100) | 11.614 → 11.614 | 5.824 → 5.824 |

The clear upper slope still has a +38.09 RGB8 green-channel
bias and changes by at most two codes per pixel in the
test. Changing the short-grass color source does affect other
areas, including 34,181 pixels over two codes on the clear
frame. It does not explain that slope's visible green.
Keep the live material color path and inspect receiver class,
material albedo and large-scale lighting on the right slope.
Local report: `hillside-grass-baked-color-ab/paired-results.json`.

The archived full-resolution RT0 comparison explains most of
the right-slope signal. In the upper crop 9,006 of 14,400
pixels are native class 8 and viewer class 4. Their presented
green-channel bias is +55.89 RGB8 codes. The 3,583 shared
class-4 pixels have signed green bias −0.19. The lower crop
contains 7,685 class-8/class-4 pixels and 6,495 shared class-4
pixels, with green biases +58.44 and −0.78 respectively.
Defer the native character surface cohort with actor drawing.
Reranking the remaining scene points to the left cliff and
the background foliage. The upper left-cliff region
[0,160) × [210,270) includes 8,100 native-class-4 pixels
whose viewer RT0 is zero. Its presented MAE is 33.48 RGB8
codes on those samples. Identify the actual viewer writer
before attributing that residual.

All 8,100 samples carry the field-object tag in the archived
viewer normal prepass. Of these, 7,727 match native depth
within 2 cm. Native Pixel History identifies E3385 and E3481
over the upper cliff. They use the same repeated texture pair
as the previously audited E3414 dual-UV material. Viewer
opaque Pixel History identifies the field-object forward
shader `ResourceId::34725`. On 7,725 matched pixels reached
by the existing viewer shader probe, mean linear albedo is
(0.09435, 0.04627, 0.03361) native and
(0.10310, 0.05024, 0.03597) viewer. Bypassing shared
pre-shading in that archived viewer run moves presented MAE
from 35.459 to 35.310 RGB8. Much of this difference survives
the branch switch. Compare the native and current viewer
visibility and ambient inputs on those receivers.

The dual-UV capture writes the viewer's field-object cohort
in E23330, instance code 5. E23329 is the preceding
terrain-only draw, instance code 4. Its zero values at the cliff
are an intermediate state. After both draws, mean half-resolution
Shadow red is 0.3224 in the viewer and 0.3356 in the native
capture on the depth-matched cliff cohort. Pixelwise MAE is
0.1111. Grouping pixels by Shadow red shows that the large HDR
gap also exists where both are shadowed. In 3,520 pixels where
both samples are below 0.05, mean linear HDR RGB is
(0.11878, 0.10054, 0.08040) native and
(0.06865, 0.05695, 0.04772) viewer. This limits the share
attributable to the visibility mismatch alone.
Local reports: `cliff-depth-and-class.json`,
`cliff-material-light-inputs.json` and
`cliff-shadow-group-attribution.json` in
`hillside-grass-baked-color-ab`.

##### Late Camera VolumeMask on the hillside cliff

At native E15039 the field composition finishes the opaque
lighting on the cliff. PS10 layer 0, PS11 and PS13 agree with
the earlier Pre-Shading readback on the matched pixels.
Removing the second PS10 lookup leaves the 7,727-pixel
cliff cohort unchanged. In the 3,520 pixels shadowed on both
sides, suppressing the native reflection term changes mean
HDR red by 0.00348. Neither explains the main illuminated haze.

Native E15817 writes a 480-index mesh to the 640×368
RGBA16F reduced effect target. PS9 reads a 160×90 R16F
mask. This is the Camera VolumeMask fog route also observed in
[3830](wiiu-paired-tarrey-3830.md#camera-relative-mask-emitter).
E15821 copies the valid 640×360 area, and E15830 composites it
with the full and half depth guides using `One, SrcAlpha`.
The other reduced-effect producers leave the cliff cohort's
half-resolution inputs at RGB zero and alpha one before E15817.
That draw adds mean RGBA (0.07820, 0.06514, 0.04400, −0.05097).
The E15830 composite adds mean HDR RGB (0.07447, 0.06241, 0.04093)
to the matching full-resolution cliff samples.

Disable only E15817's fragment shader. Compare the original
8-bit presented target at E17434 and require exact round-trip
and restoration. The stock output matches the original
baseline image pixel for pixel. Removing the volume draw
changes 684,574 of 921,600 pixels by more than two codes,
with 7.862 RGB8 codes mean absolute image change. The upper
cliff changes by 23.753 and the upper sky by 10.390 codes.

Use the existing live renderer with
`BOTW_HAZE_LIVE=0.35`, `-WarmPrecipitation`, observed
moisture, terrain clipmap height, and the cube analyzer option.
The test runs the authored Camera ELink emitters, mask
and depth-guided composite with its own resources.

| Viewer condition | Upper cliff 78333 RGB8 MAE | 78333 full | 85916 full |
| --- | ---: | ---: | ---: |
| Volume disabled | 31.145 | 15.023 | 9.153 |
| VFog 0.35 | 14.952 | 12.364 | 10.534 |
| VFog 0.70 | 22.396 | 17.971 | — |
| VFog 1.00 | 34.801 | 24.611 | — |

The shader's vertex row 6.x supplies Sem4.x and reads as
0.125 in 78333 E15817, 85916 E13565, 142924 E13225, 4188
E13377 and 12902 E11744. Those frames agree with the first
plateau of the ELink curve. Measure how the R16F mask
changes across those scenes and recover the activation
history before choosing a runtime default. The clear-frame
diagnostic also increases the background foliage error.
[Native dropout and viewer comparison](../../captures/research-figures/hillside-omitted-volume-mask-ab.png).
Local reports include `cliff-native-volume-dropout-scored.json`,
`native-volume-sem4-writer.json` and `hillside-volume-live-scores.json`.

##### Camera mask births and shared wind history

The original Camera mask updates a 160×90 region of a 192×96
R16F allocation. Draws E12365–E12439 in 78333 and
E10053–E10127 in 85916 each submit 38 single-instance draws
with 144 indices and SrcAlpha, InvSrcAlpha blending.
The later E15803 and E13551 copies are exact across all
14,400 active texels and supply the sampled Fog01 mask.
The respective base and updated means are 1.353 → 0.765
and 1.376 → 0.861. Of the 38 distinct particle records per
frame, 20 have age below the authored lifetime of 200.
Fourteen draws change the clear target and 19 change it in rain.

The native ages differ by nine or eleven ticks. The four
random components recover a unique LCG state per particle.
Chronological transitions use 18 or 19 LCG calls. The
live emitter's rate accumulator and interval produce those
same cadences. For the frozen tests set
BOTW_CAMERA_MASK_WARMUP=263,bbb57022 in 78333 and
BOTW_CAMERA_MASK_WARMUP=203,249e5586 in 85916.
The first value is the number of warmup ticks and the
second is the initial LCG word. Use the standard camera
warmup with --warm-precipitation. The rain run verifies
all 20 ages and four-component random vectors. Its
pre-wind birth positions differ from the native vertex
stream by 1.30 µm mean Euclidean distance.

The raw birth position and the stream-out position are
separate operands. The native mask's simulated position
arrives through a 608-byte copy. It follows E7017→E7021 in
78333 and E5524→E5528 in 85916. Read the little-endian
stream-out data from the range bound as Sem3. The two
writers select FCSF flags 0x19, using sheltered wind and
curl with authored displacement coefficient 0.8 and random
modulation 0.3. At the 85916 capture boundary, the Camera
mask's stream-out blocks give the same wind direction and
open/sheltered strengths as FieldHaze_Plus E12526. This
links both effects to the shared environment input.

Use BOTW_CAMERA_MASK_WIND_HISTORY with the same
ticks-back and mapped-wind fields as the existing
FieldHaze history. For 85916 use the already measured
three intervals from the independent FieldHaze_Plus
rain control below. The independent stream-out and curl
code reduce mean current-center distance from 15.60 to
0.159 m. The current centers serve as comparison data.
For 78333 the instantaneous writer gives the single-interval
input 0:1.416149735,1.428132772,.707106829,-.707106709.
A separately fitted steady control uses
0:1.416149735,1.514590377,.7039691,-.7102306.

| 85916 control | R16F mask MAE | Whole RGB8 MAE | Sky RGB8 MAE |
| --- | ---: | ---: | ---: |
| Stock camera warmup | 0.3760 | 7.979 | 4.550 |
| Matched initialization | 0.1344 | 7.228 | 2.833 |
| Matched initialization and shared wind history | 0.0427 | 7.201 | 3.031 |

The stock viewer's pre-update R16F mask already agrees with the
original to 0.0510 MAE. Most of the final mask discrepancy
accumulates in the particle draw. The 78333 stock, measured
instantaneous wind and fitted steady wind cases score
11.151, 11.067 and 10.986 over the full image. The upper
cliff scores 18.696, 14.548 and 14.506. The measurements
use identical cloud, moisture and camera settings per frame.
The frozen diagnostics preserve the live simulation. A cold
start needs the weather history and particle activation clock
to initialize those states without a registered fixture.

Both native sequences follow decreasing view depth of
the unwrapped birth position. Sorting the stationary viewer
particles gives the exact 85916 age order and changes
mask MAE from 0.1344 to 0.1339. The effect on the presented
frame is about 0.001 RGB8 MAE. The temporary control sorted
current centers, so it changes keys after wind advection.
The general birth-position sort remains recorded for later.

The local directory camera-mask-producers retains the active
texture readbacks, both buffer writer proofs, vertex outputs
and numerical controls.
[Local mask and display comparison](../../captures/research-figures/hillside-rain-camera-mask-seed-wind.png).

##### Reduced-cloud transmittance before VolumeMask

In 85916, use the half-resolution sky crop x=[120,440), y=[5,50).
Mean transmittance before VolumeMask is 0.05024 in the original and
0.86981 in the independent renderer. Recover the Fog source alpha
per pixel as `1 - A_after/A_before` on valid nonzero samples.
Its mean is 0.05434 at original E13565 and 0.05257 at viewer E21184.
The large sky transmittance difference is already present upstream.

Original E13005 and E13009 each draw 1,656 cloud-dome indices,
after the reduced target was cleared to alpha 1. At (320,22)
they leave alpha 0.21631 and 0.03180 respectively. The intervening
particle draws preserve that sample before VolumeMask. Viewer E21151
composites the two layers and leaves alpha 0.91064. All three
512×512 BC4 base, alternate-base and noise textures have identical
level-0 SHA-256 digests on both sides. The paused viewer initializes
the texture blend rates to (0,0), while the original uses
(0.42324,1). Scroll, noise phase and the effective cloud shape
vary independently. Both original rain layers use density 0.57551
and alpha threshold 0.79342.

Use viewer E21151 to change the reduced-cloud inputs in isolation.
Keep the camera, geometry, textures, depth, Fog and downstream
composition. The unchanged Vulkan GLSL round-trip and restoration
are byte-exact. E22427 is the offscreen screenshot color attachment
and agrees with the saved viewer PNG. The visible swapchain is black
in this screenshot run.

| Viewer input control, 85916 | Reduced sky alpha MAE | Sky crop RGB8 MAE | Full image RGB8 MAE |
| --- | ---: | ---: | ---: |
| Stock clouds, VFog 0.35 | 0.81957 | 8.470 | 10.534 |
| Density, alpha coefficient and threshold | 0.26539 | — | — |
| Shape, including height, texture scale and distortion | 0.17086 | 3.321 | 9.441 |
| Base and noise scroll only | 0.63192 | — | — |
| Texture blend only | 0.19150 | — | — |
| Scroll and texture blend | 0.04866 | 3.795 | 9.531 |
| Shape, scroll, blend and density spot | 0.01167 | 3.730 | 9.316 |

The presented sky crop excludes the HUD at x=[400,880), y=[10,100).
The remaining RGB error includes cloud radiance and composite
differences. Shape alone gives a lower presented sky RGB error
despite a larger transmittance error. Keep both measurements
when evaluating the path.

The independent renderer accepts `--cloud-capture-state <json>` for
the main view's reduced buffer. Run
`render_fixed_baselines.ps1 -Frame <id> -CloudCaptureState <json>`
with the fixture for frame 78333 or 85916. Run
[`export_wiiu_cloud_state.py`](../../tools/research/export_wiiu_cloud_state.py)
with the standard RenderDoc replay launcher. Set `BOTW_CLOUD_CAPTURE` to the
original RDC, `BOTW_CLOUD_FRAME` to its frame ID and `BOTW_CLOUD_STATE_OUT`
to `captures/research-fixtures/wiiu-cloud-state-<id>.json`. The local fixture
stores two layers of scalar inputs and UV offsets. The renderer evaluates
its own dome, textures, light, depth and later passes. The fixture
leaves the cube-capture material and the cloud-shadow projector
on their regular inputs. Recovering the corresponding live SkyMgr
phase and weather state remains open. Local replay reports are
`85916-viewer-cloud-uniform-ab-scored.json` and
`85916-viewer-cloud-presented-ab-scored.json`.

For 78333, the corresponding native producers are E15291 and E15295.
Recycle the capture uniforms by reading the remapped VS and PS
blocks at the four draws. VS row 0.xy supplies base scroll, row 1
the density spot, row 13.y the dome height, row 17.w the base texel
scale and row 18.x the texture blend endpoint or fraction.
PS row 8.yz is distortion and density. Combine PS row 7.xyz with
row 8.w for noise offsets. Rows 12.yz (four textures) and 10.yz
(two textures) supply the normalized alpha multiplier and threshold.
Multiply the former by 1 minus threshold for the fixture's unnormalized
`alpha_mul`.

[Rain cloud alignment and transmittance](../../captures/research-figures/hillside-rain-cloud-state-ab.png).

Fresh standalone Vulkan screenshots with VFog 0.35 compare the same
executable and camera with and without the cloud state input.

| Frame | Full image RGB8 MAE, control → registered | HUD-free sky RGB8 MAE, control → registered |
| --- | ---: | ---: |
| 78333 clear | 12.043 → 11.673 | 3.174 → 1.837 |
| 85916 rain | 10.534 → 9.316 | 8.470 → 3.730 |

The rain screenshot reproduces the GPU replay within 0.001 RGB8
MAE. With the VolumeMask path disabled, the registered results
are 15.393 for clear and 9.052 for rain. Keep both arms so local
improvements in the sky can be compared with changes elsewhere.
After excluding the HUD and the skinned class cohort, the
remaining right background x=[1120,1280), y=[180,270) has
19.60 and 19.99 RGB8 MAE in the registered screenshots. This
region is about 87% class-7 foliage in each original.

##### Maple crown coverage across the hillside pair

The right crown crop x=[1120,1280), y=[180,270) is bitwise
identical with the viewer's billboards on or off. Native Pixel
History at (1180,212) and (1205,238) points to E4329 in 78333
and E2946 in 85916. Each draw uses 2,772 indices, the same
class-7 fragment shader and three 256² textures. The
normalized u32 index payload matches the viewer mesh on
all 2,772 indices. Similar broadleaf meshes reuse this
connectivity. The native model translation
`(3139.2114, 306.7827, -1665.8274)` selects the placed
`Obj_TreeMaple_A_LL_01` from the region's I-3 placement
table. The matched instance is viewer E23354 instance 0 in
78333. Without wind, the mean projected error is 2.966 px
and the mean absolute camera-axis error is 0.151 m.

Re-bake only the seven `Obj_TreeMaple_A` model units used by
the regional bake. Install those GLBs in an alternate asset
root and reuse the original textures and map. The current bake
retains the authored intensity 0.15 and `_WIND_WEIGHT` in the
`Mt_Treeleaf_00` crown. Run the same baseline with the wind
flag off and with `-RegisteredHillsideWind`, which uses the
native VS rows 0 and 2 for each frame. Hold `-CloudCaptureState`,
`-WarmPrecipitation` and VFog 0.35 in both arms.

| Frame | Whole image RGB8 MAE | Crown crop RGB8 MAE | Native class-7 pixels in crop RGB8 MAE |
| --- | ---: | ---: | ---: |
| 78333 | 11.672 → 11.205 | 19.595 → 14.454 | 20.017 → 14.705 |
| 85916 | 9.316 → 9.225 | 19.993 → 18.904 | 20.443 → 19.510 |

The two overlay runs with the wind flag off are bitwise
identical to the original regional bake. The registered
state changes 10,793 clear and 10,285 rain pixels in the crop
by more than two RGB8 codes. It uses renderer-owned geometry,
swell data and the shared wind vertex function. The remaining
rain crown color difference is large. In native E4329, all of
`attrDataSem12.rgb` is 255, and `Sem6.x` passes its red channel
to the albedo multiplier. The same attribute's alpha has
seven values and controls the verified wind weight. This draw
allows the viewer's crown-core shading to be tested separately
from wind, vertex tint and billboard selection.

The registered 78333 color draw is E23607, instance 3. The
85916 color draw is E21086, instance 0. Compare the raw
post-VS vertices in normalized index order, including repeats,
and match every candidate instance. Mean screen error is
0.00162 px in clear and 0.00174 px in rain. Mean camera-axis
error is 0.055 mm and 0.082 mm. The corresponding prepass
draws reproduce the same projection. Instance order can change
after a re-bake or runtime specialization.

`Sem2` is the view-space radial direction from the modeled
crown center to the wind-deformed vertex, scaled by
`const_vector0.w`. In 78333 the scale is 10. Independently
reconstructing that unit vector from the captured view-space
vertex position gives a maximum vector error of 8.4e-5.
`Sem4` and `Sem5.xyz` match the baked vertex normal and
tangent transformed to view space. The original fragment
forms `N = normalize(Sem2 + Sem4)`, `B = cross(N,T)`,
`T' = cross(B,N)` and
`normalize(N*q.z + T'*q.x + B*(Sem5.w*q.y))`.
The cross-derived axes retain their lengths. The
independent path bends the already-mapped normal, after
its tangent frame has been applied.

With wind fixed, replace only the viewer crown shading in the
replay, verify an exact GLSL round-trip and restore. The
core-reach multiplier has negligible effect in this crop.
Removing the viewer's bend reduces the rain crop MAE from
19.947 to 11.407 RGB8 codes, but clear increases from
16.751 to 19.244. A per-fragment approximation of the
native tangent basis changes those errors to 16.129 and
20.818. Keep these as controls. The precise per-vertex
interpolation and the same-surface native normal, albedo
and lighting comparison are still needed. Local evidence is
in `paired-hillside-crown-clip-scored.json`,
`paired-hillside-crown-shading-scored.json` and
`paired-hillside-crown-basis-scored.json`.

Use `DebugPixel` with primitive IDs 193 and 271 in original
E4329 and E2946, and `PixelHistory` of instrumented shader
outputs at the matched viewer draws. Read native RT3 from the
binding of the actual draw. The native formula reproduces
the four decoded normals within 0.151°. The viewer stock
normals differ by 7.30–15.94° at those samples. Applying the
native tangent-basis approximation reduces this to 0.99–4.33°.
The stock material albedo differs by less than 0.002 linear RGB
MAE across all four samples. The angle improvement alone
does not improve the rain image.

In 85916, hold the exact viewer replay and test the remaining
light inputs individually. Zeroing wetness strength changes
the crop MAE to 19.527 RGB8 codes. Neutralizing the
projected cloud shadow is bitwise identical. Zeroing the
leaf diffuse ambient term changes the crop from 19.947 to
15.056 and the signed red bias from +36.023 to +23.467 codes.
At the matched samples the viewer diffuse ambient red is
0.474 and 0.497 while the native values are 0.602 and 0.594.
This ablation darkens the crop without aligning its ambient
input.

Native PS108 E10347 reads 0.2 in both red and alpha from
`Expand` at the two matched half-resolution samples. In
78333 E12659 the alpha samples are 1 and 0.9647. The rain
draw selects `Expand.A` because the crown's packed albedo
has bit 1 set. The two scenes have `proj_shadow_off = 1`;
the viewer has cloud projector strength zero. All 11 mips
of the projector mask match in each pair. With the viewer
leaf direct visibility set to the observed 0.2, the rain
crop falls to 7.490 and the whole captured screenshot to
8.618 RGB8 MAE (stock 19.947 and 9.574). The crop's signed red
bias falls to +5.101. This is a constant-input diagnostic.
See
`same-writer-crown-normal-scored.json`,
`85916-crown-lighting-ab-scored.json` and
`85916-crown-visibility-ab-scored.json`.

#### Live weather visibility in foliage

In 85916 E10164 writes the weather-scaled solar visibility to
`Expand.R` and leaves alpha at 1. At E10278 a half-resolution
filter reads an intermediate RGBA8 texture and writes a weighted
sum of its red samples to `Expand.A`. Three taps along Y have
weights 6/17, 5/17 and 6/17. E10323 updates SSAO without changing
alpha. The clear draw chain is E12476, E12590 and E12635.
The direct visibility survives those passes at the measured leaf
pixels. See [the weather shadow scale](#weather-shadow-scale-and-controlled-snow-readback)
for the source of that scale.

Near foliage and far trees now use the live `Look.light[0].z`
weather factor for direct irradiance, and class-7 foliage retains
the scale in the standalone half-resolution Expand stage. The
forward foliage programs still use their existing per-pixel cloud
projector in place of the resolved Expand taps. Ambient and
non-foliage materials use their existing terms.

The table compares fresh Vulkan screenshots from both release builds.
Both builds use observed moisture, terrain clipmap height, capture
cube face 0, the cube terrain analyzer, registered vegetation wind
and warmed precipitation. The hillside shots additionally register
the native reduced-cloud inputs and use the Camera VolumeMask
diagnostic at 0.35. Positive gains refer to this registered input set.

| Frame | Full RGB8 MAE before | Full RGB8 MAE after | Pixels that change |
| --- | ---: | ---: | ---: |
| 4188, Tarrey day | 13.4085 | 13.4085 | 0 |
| 12902, Tarrey night | 11.8777 | 11.8777 | 0 |
| 78333, hillside clear | 11.2048 | 11.2048 | 0 |
| 85916, hillside rain | 9.2254 | 8.0571 | 366,525 |
| 133790, snowy slope night | 14.4223 | 9.2167 | 921,600 |
| 142924, snowy slope day | 11.0766 | 11.0766 | 0 |

On 85916, the right crown crop x=[1120,1280), y=[180,270)
improves from 18.9045 to 4.9833 RGB8 MAE, with signed red error
from +35.6414 to −0.4487 codes. The same clear crop remains at
14.4539. In 78333, restrict E12659's half-resolution PS14
alpha to the right-crown crop and require all four pixels
in each 2×2 block of the native G-buffer to be class 7 with
the transmission bit. The 2,969 retained samples have a
mean alpha of 0.9624, median 1, and 16.7% below 240/255.
The low-alpha subset remains a candidate for a local test.
The restriction establishes a class-level correspondence.
It does not establish that the viewer renders the same leaf
at every selected sample. Snow-night error after removing the HUD regions
drops from 13.3800 to 7.8599. Snow-night changes extend beyond
visible foliage. The A/B combines main-view foliage with
cubemap foliage and doesn't isolate how much each contributed.
Full images retain the HUD and player in the native reference.
Local evidence is `leaf-weather-after/scored.json` and
`captures/research-figures/hillside-live-foliage-weather.png`.

##### Vertex radial normal in the independent foliage draw

`BOTW_FOLIAGE_RADIAL_NORMAL=1` passes a radial vector from
the wind-deformed vertex to the fragment. It uses the baked
crown center and the original scale from `const_vector0.w`.
The non-bindless forward shader for this material family
reconstructs the tangent frame after interpolation. The
normal-map sample then uses that frame before leaf lighting.
The experiment leaves the normal prepass and the other
vertex/material variants on their prior paths.

Both arms render with the same built executable and authored
wind, weather visibility, cloud capture state, terrain height
clipmap and Camera VolumeMask setting. The stock crop scores
reproduce the prior weather-visibility comparison.

| Display RGB8 MAE | 78333 stock → vertex radial | 85916 stock → vertex radial |
| --- | ---: | ---: |
| Right crown `[1120,1280) × [180,270)` | 14.454 → 13.725 | 4.983 → 5.582 |
| Full frame | 11.205 → 11.133 | 8.057 → 8.097 |

Both Vulkan draws complete. The crown changes by more than two
codes on 8,617 clear and 3,906 rain pixels. Keep the experiment
opt-in. The per-vertex varying and final mapped normal still
need comparison against native readbacks. A visual change
alone does not establish the native normal-map convention or
the remaining visibility contribution.
[Local A/B with error-change maps](../../captures/research-figures/hillside-foliage-vertex-radial-ab.png).

#### Composed snow environment and turf holdout

In the same release build, combine the registered steady-state field
emitter controls, live foliage weather visibility, cube terrain
analyzer, live FCSF target, reduced FieldHaze UV phase and warmed
precipitation. The day shot also registers the cloud projector
phase and warms the Camera VolumeMask diagnostic at 0.35. Use the
same object-wind overlay for both composed arms. The baseline row
uses the regular snow asset bake with registered wind, and has no
FieldHaze or Camera VolumeMask diagnostic.

| Frame and measurement, RGB8 MAE | Registered baseline | Composed environment | Composed environment + native turf state |
| --- | ---: | ---: | ---: |
| 133790, full frame | 9.217 | 6.650 | 6.636 |
| 133790, HUD regions excluded | 7.860 | 5.156 | 5.150 |
| 133790, low haze at x=[710,960), y=[340,510) | 21.574 | 5.868 | 5.880 |
| 142924, full frame | 11.077 | 8.684 | 8.788 |
| 142924, HUD regions excluded | 8.575 | 6.543 | 6.547 |
| 142924, mountain at x=[320,480), y=[180,270) | 31.372 | 8.523 | 8.523 |

The additional turf arm reconstructs near coverage from the
native tile submission state and the independent baked terrain.
It is a same-build geometry A/B. Grass is visible again in the
foreground but blade positions differ. In x=[140,545),
y=[470,685), adding it increases the night RGB8 MAE from 5.222
to 5.378 and daytime from 7.477 to 8.145. The reference player
and HUD remain visible in the comparison. The daytime shadow
boundary and near-ground detail in both images still stand out.
The local runner is `render-snow-composed-current.ps1` and the
scores are in `composed-current-scored.json`.

[Snow day/night comparison](../../captures/research-figures/snow-composed-foliage-haze-turf.png).

#### Snow-day cascade projection control

The largest contiguous sharp boundary in the composed snow-day
image is the shadow cast onto the foreground slope. Use the
142924 `native_shadow_projection` object from the existing
`runtime-cascade-weather-inputs.json` report as a local fixture.
The associated native Expand is E10404. The fixture sets the
three split distances to 8.97452, 25.62834 and 120 m and applies
the native camera-space transforms to the independent scene's
casters and receivers. Compare this with Bevy's default cascade
configuration and with the measured split distances alone.

| 142924 current composed image | Mean absolute horizontal edge offset (px) | Edge-strip RGB8 MAE | Full-frame RGB8 MAE |
| --- | ---: | ---: | ---: |
| Bevy default | 9.333 | 16.511 | 8.684 |
| Measured split distances | 8.500 | 15.948 | 8.711 |
| Measured splits and live near cascade | 8.667 | 15.998 | 8.711 |
| Measured splits and cascade matrices | 2.167 | 8.478 | 8.514 |

The edge score uses six rows away from the player, y=350, 380,
490, 510, 530 and 552. For each row choose the maximum green
channel downward step within a 49-pixel strip centered on the
reference transition, after a seven-row mean and a nine-pixel
horizontal box filter. The measured native edge x values are
516, 577, 781, 819, 863 and 911. The computed offsets under the
matrix fixture are +3, 0, −2, +2, −2 and −4 px. The edge-strip MAE
uses a 51×9 rectangle at each row. This diagnostic controls the
projection and leaves the renderer's caster geometry and shadow
texture extent in use. The input resolves most of the visible
edge shift in those lanes. The live middle/far warp builder, the filtered
shadow widths and the remaining daytime foreground material still
need verification.

Compare `--shadow-cascades 8.97451973,25.62834358,120` with
`--shadow-fixture <142924.json>` in the same composed command.
The local score report is `snow-shadow-current/scored.json`. The
snow-night projection holdout changes full-frame RGB8 MAE
from 6.6496 to 6.6510. With projection fixed on both sides,
the separate YFog `rgba-range` control changes snow-night
full-frame MAE to 6.5393 and snow-day to 8.4758. It slightly
worsens the snow-night low-haze and mountain regions, and
the snow-day low-haze region. Keep it opt-in. The independent
metrics are in `snow-yfog-current/scored.json`. The
live near-cascade arm uses the same composed scene and measured
splits with `--native-near-shadow`. It changes 2,533 output
pixels relative to splits alone while retaining essentially the
same measured edge displacement. The full projection control
changes 297,555 pixels relative to splits alone. The reproduced
orthographic near crop is insufficient for this edge. Reading
linear camera depth from the native E11337 PS6 input gives
24.291, 20.252, 11.662, 10.721, 9.942 and 9.230 m at the
six boundary samples. Each is in the middle cascade under
the measured 8.975 m and 25.628 m split distances. See
`snow-live-near-current/scored.json`.

[Snow daylight cascade projection comparison](../../captures/research-figures/snow-day-cascade-projection-ab.png).

#### Snow-day clock precision and the live shadow projection

The six scanlines above use frame 142924 with the renderer at 09:05.
The new live three-cascade path initially gives 8.833 px mean
edge displacement at that time. Its uploaded split distances
match all three native values and its outer rows contain the
perspective denominator. The snow-night holdout renders
pixel-for-pixel equivalent to the captured-matrix diagnostic.

For the day frame, RenderDoc E11796 reads the independent
main-light ray in view space as
`(−0.3179082,−0.2791599,−0.9060928)`. Native E10404 uses
`(−0.3199784,−0.2805031,−0.9049485)`, an angular difference
of 0.15585°. Rotate the latter into world space and invert
the existing sun arc. Away from azimuth ambiguity, the world
X/Z ratio gives `t=atan2(lightZ / SunSlope, lightX) / π` for
the toward-light vector. The field's `SunSlope = −1.1` and
04:00–21:00 arc place the native vector at approximately
09:06:03.814. This estimate uses the light direction rather
than the HUD clock.

| 142924 shadow arm | Viewer clock | Edge offset (px) | Full RGB8 MAE |
| --- | --- | ---: | ---: |
| Measured splits, Bevy matrices | 09:05 | 8.500 | 8.7112 |
| Measured splits, live recovered matrices | 09:05 | 8.833 | 8.7086 |
| Measured splits, Bevy matrices | 09:06 | 2.167 | 8.5138 |
| Captured matrices | 09:06 | 2.167 | 8.5136 |
| Measured splits, live recovered matrices | 09:06 | 2.167 | 8.5117 |
| Measured splits, live recovered matrices | 09:06:03.814 | 2.167 | 8.4877 |

At 09:06 the variants agree on all six measured integer offsets.
The earlier captured-matrix control also installed the original
light orientation embodied in those matrices. The clock
adjustment explains the largest observed slope-edge shift here.
For other frames use matched light direction or sub-minute
clock before comparing the matrix shape. Minute estimates
affect the runtime sun path even when the camera pose is exact.
Use `--time 09:06:03.814` to reproduce the later arm;
its HUD-region-excluded RGB8 MAE is 6.3978. The local
upload and score reports are `snow-live-all-gpu-readback/uploaded-matrices.json`,
`snow-live-clock-0906/scored.json` and
`snow-live-exact-clock/scored.json`.

[Snow-day clock comparison](../../captures/research-figures/snow-day-clock-and-live-cascades.png).

Apply the same X/Z inversion to four other registered frames as a
holdout, with the same live projection code, split inputs and per-scene
controls. The comparison uses full presented RGB8 MAE.

| Frame | Direction-derived clock | Nominal clock | Derived clock |
| --- | --- | ---: | ---: |
| 4188, Tarrey day | 17:29:39.958 | 12.6176 | 12.6231 |
| 12902, Tarrey night | 22:20:03.699 | 11.8764 | 11.8720 |
| 78333, hillside clear | 04:48:07.925 | 11.1512 | 11.3889 |
| 85916, hillside rain | 09:01:09.219 | 8.0167 | 7.9635 |

A clock estimated from one light-vector ratio can shift several
environment terms together. Keep the nominal times for those four
baselines and retain the precise 142924 clock as a snow-day control.
Reproduction files: `render-shadow-clock-holdouts.ps1` and
`shadow-clock-holdouts/scored.json`.

#### Six-frame post-haze check

Use the same release build for all six frames in registered
mode with `-WarmPrecipitation -ObservedMoisture`. Keep the
paired town snapshot for 4188 and 12902. The regular regional
bake still places construction rocks across several façades.
Under otherwise identical inputs, that bake gives 18.01 and
15.18 RGB8 MAE for day and night. The paired snapshot restores
the town silhouette and gives the rows below.

| Frame | Full-frame RGB8 MAE | Pixel MAE P90 (RGB8 codes) |
| --- | ---: | ---: |
| 4188 | 13.341 | 30.33 |
| 12902 | 11.817 | 23.00 |
| 78333 | 15.285 | 31.33 |
| 85916 | 9.014 | 18.00 |
| 133790 | 14.708 | 26.00 |
| 142924 | 11.471 | 30.67 |

Run [`compare_presented_baselines.py`](../../tools/research/compare_presented_baselines.py)
with the original capture directory and the renderer PNG
directory. It writes a three-column contact sheet and scores
the full frame at source resolution. Its 160×90 cell ranking
skips the largest HUD clusters for triage. Some remaining
cells still contain the player and other unmatched entities.
Each pair still has obvious environment differences. The
snow-night row uses the normal baseline recipe. The separate
matched-haze experiment activates its diagnostic emitter
and cannot replace that row. Local artifacts are in
`baseline-after-haze-radial`.

The contact sheet shows broadly stronger orange or green slope
contrast in clear hillside, missing ground cover in both
snow frames and in the village, and missing localized
illumination in the village at night. Use stable slope
receivers in 78333 to isolate its color difference. The rain
near-particle coverage remains a separate local residual.

##### 78333 matched-terrain lighting split

Capture the current registered-moisture 78333 run, then export
both sides in [`validate_day_night_stages.py`](../../tools/research/validate_day_night_stages.py)
using `BOTW_STAGE_MATCH_FIELD=1`, `BOTW_STAGE_FIELD_LIGHTING=1`
and `BOTW_STAGE_MATCH_CORNER=0,0`. Use
`BOTW_STAGE_FIELD_STRIDE=1` during snapshot comparison to audit
every pixel in `[120,1160) × [100,660)`. The 2 cm depth
filter retains 24,371 terrain pixels. Of these, 4,145 also
match albedo, 303 match the G-buffer cohort, and 292 have
all four class-4 guide taps on both sides.

| Contribution on the same 292 pixels | Linear RGB MAE |
| --- | --- |
| Pre-Shading Diffuse inputs with native guide weights | (0.09269, 0.03488, 0.12567) |
| Changing only the guide weights on viewer Diffuse inputs | (0.00345, 0.00134, 0.00180) |
| Fog inputs with native guide weights | (0.00050, 0.00085, 0.00187) |
| Full composed HDR | (0.02552, 0.01889, 0.01046) |

On the 267 samples lit on both sides, the median Pre-Shading
Diffuse RGB difference, viewer minus original, is
`(-0.10112, -0.03953, +0.12079)`. Both sides bind their
own Pre-Shading Diffuse without a further change on this cohort.
The evidence directs this cohort's color audit upstream of
reconstruction and past a simple shadow-visibility explanation.
It is consistent with the earlier cubemap and shared-ambient
controls. The scene-wide attribution remains open.

Use `BOTW_STAGE_FIELD_ROI=480,230,1120,350` for the ridge
rectangle. This test finds one G-buffer match and zero with
valid guide taps. The diffuse measurements above cannot
explain this ridge without a matching geometry or depth cohort.
Local reports are `hillside-dense-full-field.json` and
`hillside-dense-ridge-field.json` in
`baseline-after-haze-radial/hillside-stages`.

##### 78333 terrain normal strength control

In the independent Vulkan capture, identify the full-resolution
terrain G-buffer writer at E21363 by its material-map texture
and fragment entry point. Translate the captured Shader
through GLSL and change only its near/far normal-bend
strengths. The unchanged translation has zero presented
drift, and restoring the Shader reproduces both stock
normal and display bytes. Compare the same 4,145 class-4
receivers from the depth-and-albedo filter within
`[120,1160) × [100,660)`.

| Near/far strength | Normal MAE, UNORM8 | Cohort display MAE, RGB8 | Full display MAE, RGB8 |
| --- | ---: | ---: | ---: |
| 0.50 / 0.25 (stock) | 7.0951 | 11.1159 | 15.2853 |
| 0.00 / 0.00 | 7.4665 | 11.4214 | 15.2805 |
| 0.25 / 0.125 | 7.1049 | 11.2446 | 15.2785 |
| 1.00 / 0.50 | 7.8386 | 11.0050 | 15.3211 |

A common strength change does not close the normal
or visible error. The larger region at the ridge has
29,359 pixels where native classification is 4, the
viewer classification is 0, and the two field-depth
readbacks agree within 2 cm. Those pixels lie outside
the shared terrain-material cohort.

##### 78333 matched-depth ridge routes through the object pass

Inspect the terrain G-buffer depth test by replacing only
the terrain fragment Shader's depth output with
`floatBitsToUint(depth) + offset` reinterpreted as float.
The reverse-Z offsets of 0, 1, 2, 4, 16 and 64 ULP leave
the depth attachment identical, since the pass disables
depth writes for terrain. At 64 ULP just 13 of the
29,359 ridge pixels switch to class 4. The full presented
error is unchanged at 15.2853 RGB8 MAE.

Read the renderer's 1280×720 R10G10B10A2 scene normal
prepass at E20740. Decode alpha and apply the fallback in
`classify_scene_half` to the corresponding full-resolution
samples. All 29,359 ridge samples have alpha zero and
nonzero RGB, which identifies them as field objects
(class 5) when selected by the half-resolution pass.
Across the full image, 147,837 of 147,843 pixels in this
matched-depth, native-class-4, viewer-RT0-zero cohort
have that tag. Their presented error is 19.283 RGB8
codes. The other six are tagged as leaf receivers.
Pixel history at four interior ridge points finds the same
viewer forward object shader, `ResourceId::34725`. The
corresponding native albedo writers are E3414 at (509, 235),
E3523 at (759, 289) and (811, 310), and E3276 at (1046, 331).
E3414 and E3523 use the same dual-UV fragment shader, but
E3523 binds a different secondary albedo and normal/gloss
pair. E3276 is a single-UV draw. The baker's `dual_uv_srt`
recognizer currently requires both texture pairs to match.
The viewer shader reuses the primary textures at the
secondary coordinates, which covers E3414's binding
pattern. Distinct secondary textures need a separate
bake-to-shader path.

Bypass the existing shared pre-shading in the viewer's
forward object shader, leaving the fallback directional
and ambient terms enabled. On the 27,508 ridge samples
covered by this writer, presented RGB8 MAE changes
from 11.599 to 11.397. Average movement is 1.260 RGB8
codes. On the full-frame covered cohort of 142,316
pixels, the error changes from 19.404 to 19.161.
Restoring the original shader reproduces the presented
image bit for bit and reproduces the opaque HDR values
exactly inside the measured cohort. This measures the
effect of switching the current viewer lighting branches.

The inputs already differ on the covered ridge. Mean
linear albedo RGB is (0.10069, 0.05899, 0.04270) in
the native G-buffer and (0.11650, 0.06688, 0.05236) in
the viewer material shader. Median decoded gloss is
0.07843 and 0.09802 respectively. These measurements
motivate testing broad material inputs before changing
the lighting branch. To size the missing path at E3523,
compare the native albedo and normal targets immediately
before and after that draw. The draw changes at least
20,947 pixels. Of these, 6,292 still match both target
values at E11584, before pre-shading. Within the
matched-depth class-5 cohort, 5,473 of those retained
pixels account for 0.415% of full-frame presented RGB8
absolute error. The equivalent E3414 subset accounts
for 0.605%. The before/after test misses writes that
leave identical values. Its aggregate error shares describe
the measured subsets, not the impact of implementing a
general dual-texture path. Keep distinct secondary
textures open as a material gap and prioritize inputs
shared across more of the frame.
Local evidence is in `hillside-terrain-normal-ab`.

##### 78333 full-frame error partition

The native class-4 region contains 552,788 pixels and
56.664% of the presented RGB8 absolute error. It includes
more than one geometry route. Partition by the renderer's
full-resolution G-buffer and normal prepass before
selecting a material or lighting experiment.

| Viewer receiver inside native class 4 | Depth within 2 cm | Depth difference above 2 cm |
| --- | ---: | ---: |
| Terrain, pixels / share of total frame error | 44,523 / 4.566% | 346,739 / 29.057% |
| Field object, pixels / share of total frame error | 147,837 / 20.236% | 7,039 / 1.096% |
| Leaf, pixels / share of total frame error | 6 / <0.002% | 6,644 / 1.707% |

Of the pixels tagged terrain by the viewer and class 4
in the original, 386,683 are less than 50 m away in the
native depth buffer. Their signed depth difference
(viewer minus original) is -0.046, +0.148 and +2.257 m
at P10, P50 and P90. For the near pixels outside the
2 cm gate, native packed-normal bit 0 clear and set
account for 13.188% and 15.481% of the full-frame
absolute error, respectively. The grass variants clear
that bit, but the bit alone does not establish a draw
identity. Identify the native last writers and isolate
grass depth/coverage from terrain depth before changing
the shading of either. The JSON distributions are
`native-frame-class-error.json`,
`native-class4-receiver-error.json`,
`native-class4-terrain-depth-distance.json`, and
`native-near-terrain-flag-error.json` under the same
local evidence directory.

For the native draw isolation, use the Cemu fragment
shader hashes `6ba4f2eacc2b28f0` (blade),
`e42ea266ae42732c` (cross) and `27505edff052f96b`
(cover) to identify the G-buffer programs. Replay each
replacement separately and then together, substituting
a fragment shader that discards every fragment. Read
RT0, RT1, RT3 and D32 at E11584, and the
`R10G10B10A2_UNORM` output at E16458. Removing the
replacements restores all five readbacks bit for bit.

The combined replay changes native G-buffer depth
at 136,742 pixels. In the near terrain-tagged cohort
with depth difference above 2 cm, 132,064 pixels with
native flag 0 change, accounting for 7.589% of the
baseline's full-frame RGB8 absolute error. The median
absolute depth difference for those pixels drops from
1.5035 to 0.1277 m, and 8,583 land inside 2 cm.
Blade-only removal changes 128,286 of the cohort,
cross-only 3,778 and cover-only zero. No native flag-1
pixel in the cohort changes depth. This isolates a grass
coverage difference and a remaining terrain-side depth
difference. The error share describes the original
affected pixels and does not measure how much a viewer
fix would recover.

Use [the grass coverage replay](../../tools/research/validate_native_grass_coverage.py)
to reproduce the native comparison. For the viewer,
run `render_fixed_baselines.ps1 -Frame 78333,85916
-ObservedMoisture -CaptureCubeFace 0` with the
recorded assets and once more with `-FieldGrassGbuffer`
to request the existing field geometry route.

| Frame | Forward grass RGB8 MAE | G-buffer grass RGB8 MAE |
| ---: | ---: | ---: |
| 78333 | 15.28533 | 15.28740 |
| 85916 | 8.93282 | 8.95934 |

On the native grass-removal mask in 78333, the
corresponding scores are 8.49363 and 8.51256. A separate
Vulkan capture reproduces the G-buffer grass PNG
bit for bit. The final field buffer class 4 with flag 0
covers 205,720 viewer pixels. The native grass-removal
mask identifies 136,742 pixels. Their intersection is
123,863 pixels (IoU 56.66%), of which 2,435 match depth
within 2 cm. The common median depth error is 0.470 m.
Of the 81,857 viewer-only grass pixels, 74,836 are within
15 m. This establishes a near-coverage difference across
many batches, independently of the final shading route.

Use `--grass-reach <scale>` to compare the viewer's grass
LOD distance scale, including the size transitions that
use those distances. The explicit value 1 produces the
same PNGs as the default. With field grass enabled:

| Grass reach scale | 78333 full RGB8 MAE | 78333 native grass mask RGB8 MAE | 85916 full RGB8 MAE |
| ---: | ---: | ---: | ---: |
| 0.75 | 15.14792 | 7.88284 | 8.93569 |
| 1.00 | 15.28740 | 8.51256 | 8.95934 |
| 1.25 | 15.45114 | 9.49421 | 9.08405 |

Shorter reach helps the clear frame, and has little impact
on the rain frame relative to forward grass (8.93282).
Keep the default at 1 for the visual baselines. Check blade
layout and deformation before fitting the distance scale.
The local reports are `native-grass-removal-metrics.json`
and `scores.json`, `live-grass-field-score.json` and
`grass-reach-scores.json` under `field-grass-weather-ab`.

The native terrain shader `583ea8604da62310` issues
41 G-buffer draws at E6809–E6925. Compare RT0/1/3
before and after this range and retain values still
present at E11584. This identifies 25,134 class-4
flag-1 pixels with measurable terrain writes, 24,258
of which the viewer also tags as terrain. The same-ray
depth difference at P10/P50/P90 is
−0.197/+0.072/+0.426 m. Reconstruct both hits with
the captured projection to get world-Y differences
of −0.029/+0.004/+0.096 m on the same rays.
For the nearby field-object control, 50,135 of 50,169
samples match depth within 2 cm, and P10/P50/P90
are −0.078/+0.099/+0.337 mm. A camera-wide
depth bias is inconsistent with this contrast.
The range mask misses unchanged writes. For the
139,992 remaining near class-4 flag-1 pixels tagged
as terrain by the viewer with depth outside 2 cm,
139,984 already match the end-of-geometry RT0, RT1,
RT3 and D32 bytes at both replay events 0 and 1.
All 15 stratified sample pixels have the same RT3
bytes at the earliest checkpoints. Pixel History
returned only one passed fragment writer across
those samples. The displayed snapshot includes
those values, but this capture does not assign the
initial bytes to a current-frame draw. This result
cannot identify whether the retention originates
in the game, Cemu or replay. For a larger positive
terrain attribution, compare a second capture where
those pixels visibly change, or reconstruct the
native terrain geometry from its decoded vertices.
Local reports are `native-terrain-receiver-score.json`,
`native-initial-terrain-receiver-score.json` and
`terrain-unknown-writers-with-copies.json`.

##### Hillside terrain height sampling across clear and rain

Rain frame 85916 confirms that the retained attachment
values are present at early replay there too. Of 394,091
native class-4 flag-1 pixels, 385,570 have final RT0/1/3
and D32 bytes already present at E1. The rain terrain
range writes 34,856 observable pixels retained at
E9272, including 21,797 whose final values in the clear
capture were already present at E1. The two captures
share 335,638 class-4 flag-1 pixels and 335,606 of these
match depth within 2 cm. All 20,092 shared pixels with
observable terrain writes in both captures meet that
depth tolerance. Use this static geometry across the
weather pair as a registration and reproduction control.

Unproject the retained native terrain depths with the
captured camera matrix. Predict the height at each
world XZ using the same baked `HGHT` tile as the viewer,
material-independent bilinear reads at grid vertices
and the viewer triangle diagonal. The stock viewer
control recovers its own LOD 7 terrain heights with
0.075 mm mean error across 24,258 pixels. Native
terrain fits better with texel-centered sampling
`clamp(256 * uv - 0.5, 0, 255)` and a finer grid.

| Quads per edge and height sampling | Clear native mean Y error (mm) | Rain native mean Y error (mm) |
| --- | ---: | ---: |
| 64, edge aligned | 34.296 | 37.356 |
| 64, texel centered | 21.995 | 23.237 |
| 128, texel centered | 8.549 | 9.040 |
| 256, texel centered | 5.861 | 6.112 |

These are vertical errors at the original ray hit's
XZ, rather than distances between triangle vertices.
The 128 grid reduces the mean Y error by roughly
75% in this cohort. This experiment supports a
different sampling convention and finer near mesh.
It does not establish the original triangulation or
which grid topology the game actually submits.
Local reports are `native-terrain-weather-score.json`
and `baked-terrain-surface-score.json`.

The prototype changes height reads at LOD 7/8 and
exposes the grid through `--terrain-centered-grid`
or the runner's `-TerrainCenteredGrid`. Use the same
asset bakes, observed moisture and cube-face phase 0.
In an initial control using local object lighting,
128 quads improve five of the six full-frame scores
but increase the snow-night error. The 256-quad
hillside control has only a small additional visual
effect in that lighting route.

| Frame | Edge-aligned RGB8 MAE | 64 centered | 128 centered | 256 centered |
| ---: | ---: | ---: | ---: | ---: |
| 4188 | 13.42050 | 13.38615 | 13.37497 | — |
| 12902 | 11.81144 | 11.79581 | 11.70956 | — |
| 78333 | 15.24706 | 15.20225 | 15.01882 | 14.98534 |
| 85916 | 11.40579 | 11.34655 | 11.35791 | 11.35971 |
| 133790 | 14.70272 | 14.96553 | 14.86549 | — |
| 142924 | 11.42428 | 11.36956 | 11.33488 | — |

The frame scores use the captured reference PNGs,
including actors and interface pixels. They cannot
establish visual acceptance. These shares and scores
use the local-object-lighting route for all variants in
each row. An empty PowerShell environment value
activated that route in the intended shared control.
The scene-HDR Pixel History check read the same
opaque fragment byte digest in both alternatives,
which invalidated the original lighting A/B. The
runner now removes the variable for the control
and the renderer requires the explicit value `1`.
Keep the terrain experiment
selectable until the snow-night lighting and geometry
interaction and the tessellation cost are measured.
The 64-quad centered control holds the quad count
constant and moves the same five scores in the same
direction. On snow night, the strongest local
regressions include 160×120 cells at (320, 0) and
(480, 0), with +0.92 and +0.88 RGB8 MAE on the
128 grid. Audit the scene's lighting, shadow and
sky buffers before attributing this coupling to the
directly visible terrain mesh. Local image scores
and snow-night tiles are in
`terrain-and-object-visual-scores.json` and
`terrain-grid-snow-night-tiles.json`.

The corrected edge-aligned lighting control tested the
full set at the same cube-face phase. True shared lighting
matters most in 85916. Switching all opaque objects to
their local fallback raises the rain RGB8 error from
8.93282 to 11.40579 and moves 240,995 pixels by more
than three 8-bit codes in at least one channel. The clear
hillside moves only 20,264 pixels at that threshold and
its full RGB8 error changes from 15.28533 to 15.24706.
The fallback remains an explicit diagnostic. Preserve
the shared route for the weather baseline.

With true shared lighting enabled, the geometry gains
remain in five of six frames.

| Frame | Edge-aligned RGB8 MAE | 64 centered | 128 centered | 256 centered |
| ---: | ---: | ---: | ---: | ---: |
| 4188 | 13.34080 | — | 13.29503 | — |
| 12902 | 11.81741 | — | 11.71507 | — |
| 78333 | 15.28533 | 15.24144 | 15.05792 | 15.02441 |
| 85916 | 8.93282 | 8.85960 | 8.88316 | 8.89434 |
| 133790 | 14.60523 | 14.86915 | 14.76946 | — |
| 142924 | 11.47071 | — | 11.38136 | — |

The 64-quad rain variant improves the display score
without increasing quad count. The 128-quad variant
removes more height error on the matched rain cohort
while changing some other shading inputs. Keep these
as separate diagnostics. The corrected report is
`true-shared-terrain-score.json`. The 78333 local
fallback repeat matched its previous PNG pixel for pixel.

The independent CPU fit can now be compared against
the actual native draws. In frame 78333, E6809, E6818,
E6830, E6842 and E6925 use a 62.5 m patch extent.
SPIR-V for E6818 reads the transition coefficients from
the remapped vertex UBO's vec4 5.zw, giving
`(8.53333378, -3.16666675)`. Both equations from the
[native transition setup](wiiu-field-shading.md#terrain-mesh-transitions-and-material-inputs)
give `N = 128` for the transition formula. Decoding
the actual pre-VS attributes and applying the vertex
transforms gives a median XZ step of 0.496032 m
in the sampled draws. The position scale corresponds
to `62.5 / 126`; use the decoded mapping for positions
and the nominal 128 in the transition formula. The
128 quads per 125 m baked viewer tile are coarser.

All five sample draws bind VS0 as a
1024×1024×8 `R16_UNORM` array with four mips.
The actual shader reads layer 7 mip 1 for the first
height and layer 7 mip 2 for the optional second.
For E6818 the translated shader reads the layer/mip
from vec4 0.xy and vec4 6.xy. Its second UV
uses vec4 7, and the second sample runs for
`w > 0.01`. The indexed draws sample partial
patches. Three submit 1,563 indices over 289
unique captured Post-VS vertices, while E6925 has
30 indices over 9 vertices. The CPU fit's regular
grid does not model these partial patches, their
world offsets or the native mip transition.
Local reports are `native-terrain-vertex-draws.json`
and the SPIR-V/GLSL export for E6818.

The capture exposes the required address mode. Reverse
the two source words from `attrDataSem0` and interpret
them as floats before applying the draw's affine
transform. Sample both height levels bilinearly with
repeat addressing, blend with the UBO's edge weight,
and project to captured clip space. The five draws
cover 1,148 unique position records. Their mean
component error is 0.00152–0.00188 in clip units.
In E6890 and E6902 the height atlas UV crosses 1.
Clamping raises mean clip error to 0.578 and 0.504.
Keeping repeat addressing but omitting mip blending
gives 0.00940 and 0.00614. Both operations are observable
in the captured vertices. E6925 also validates the
near-camera height term in four vertices. Let
`r` be horizontal distance from the camera and
`lo = min(height, camera_y - 0.2)`. The vertex shader
uses `mix(lo, height, clamp(2*(r*r - 0.1),0,1))`.
The reconstructed case uses captured atlas data for
diagnosis. The renderer's production texture must be
populated from streamed tiles. Local reports are
`native-terrain-morph.json` and
`native-height-vertex-validation.json`.

##### Near-ground depth on the registered hillside pair

Re-export the two viewer captures from the same registered
clipmap-height run. In `[480,800) × [540,630)`, keep pixels
with class 4 and terrain bit 1 on both sides, and decode both
D32 inputs into positive camera-axis depth. The native
projection uses a 1 m near plane and a 25,000 m far plane.
The viewer uses infinite reversed Z. A depth difference
measured along a view ray and a vertical height difference
measured at the same XZ are separate quantities.

| Same-run measurement | 78333 clear | 85916 rain |
| --- | ---: | ---: |
| Shared class 4, terrain bit 1 pixels | 16,173 | 16,502 |
| Within 2 cm camera-axis depth | 1,674 | 1,820 |
| Median viewer − native camera-axis depth | −13.51 cm | −13.40 cm |
| Mean viewer − native Y along matched rays | +7.45 mm | +7.34 mm |

The 78333 native grass-blade removal control changes D32 at
only six pixels in this crop. Its unmodified D32 is byte-identical
to the native stage snapshot at all 28,800 crop pixels.
This controls for the removed grass-blade family. The full
presentation crop also includes the native player. Use the
terrain cohort or the actor-free `[480,570) × [540,630)`
crop to evaluate ground color.
[Presented crop and depth difference](../../captures/research-figures/hillside-clear-rain-near-ground-depth.png)

Reconstruct the viewer's 64-quad LOD 7 grid from the baked
HGHT parent, integer child resample, mip reduction and
triangle diagonal. At the viewer's world-space hits it
matches the rendered Y to 0.074 mm MAE in both frames.
At the native hits, evaluate that same triangle surface at
the same XZ as the original. Replacing only the parent atlas
with the original slightly increases the vertical MAE. The
box-reduced original child mip 1 matches all 262,144 codes
in each original replay.

| CPU mesh evaluated at native XZ, Y MAE | 78333 | 85916 |
| --- | ---: | ---: |
| 64 quads, baked parent | 35.02 mm | 34.58 mm |
| 64 quads, original parent | 37.32 mm | 37.06 mm |
| 128 quads, baked parent | 11.47 mm | 11.55 mm |
| 256 quads, baked parent | 9.97 mm | 10.07 mm |

This control isolates the discretized triangle surface inside
the clipmap window. It supports a finer local grid before
changing parent-height generation. At fixed tile count, 128
quads increase the main terrain surface index count by 4×
and 256 by 16×. General geometry clipmaps address that
cost with nested windows and regular reusable patches.
That design is an engineering reference. The native patch
shape and transition in these frames come from the captured
vertex data above.
[Losasso and Hoppe, Geometry Clipmaps](https://hhoppe.com/geomclipmap.pdf)

For the same-build standalone A/B, keep the terrain clipmap,
registered wind, reduced-cloud state, observed moisture,
CubeMean terrain analyzer and cubemap face 0 in each arm.
The 128 and 256 arms select `--terrain-centered-grid`. That
option changes the grid density and the base sampling convention
on LOD 7/8. The common-XZ CPU comparison isolates density within
the active clipmap. It does not model the wider render changes
outside that window.

| Presented RGB8 MAE | 64 | 128 | 256 |
| --- | ---: | ---: | ---: |
| 78333 actor-free left crop | 9.395 | 8.510 | 7.843 |
| 78333 original terrain pixels in near crop | 12.810 | 12.013 | 11.760 |
| 78333 full image | 14.848 | 14.778 | 14.774 |
| 85916 actor-free left crop | 16.493 | 16.513 | 16.856 |
| 85916 original terrain pixels in near crop | 16.788 | 17.205 | 17.435 |
| 85916 full image | 8.177 | 8.229 | 8.242 |

Keep the finer grids opt-in. The small clear-frame improvement
and the rain regression leave a weather-dependent visual residual.
The geometry result is a separate acceptance check from the final
display comparison. The 128-quad RenderDoc capture did not reach a
saved frame in the bounded repeat. Its depth gain in this test
comes from the CPU triangle model and still needs a GPU readback.
[Same-build clear and rain image A/B](../../captures/research-figures/hillside-clear-rain-finer-grid-ab.png)

An independent check uses `[800,928) × [540,630)`, away from the
native player and HUD. There are 585 pixels where both conditions
share class 4 and match depth within 2 cm. On those rain pixels,
discarding the original E13504 `FieldHaze_Plus` draw lowers the
registered viewer's display error from 9.60 to 4.28 RGB8 MAE.
The native draw adds mean RGB `(6.94, 7.63, 7.33)` in RGB8
units. An earlier viewer capture has a same-capture draw-off
control. On the same mask its draw adds `(2.77, 2.73, 2.51)`.
That mask comes from the newer paired snapshots. Use this
result to locate a missing late contribution and confirm its
spatial extent on the same build before selecting a gain.

The local `hillside-ground-triage` reports include the paired
stage snapshots, the grass-removal intersection and the
common-XZ reconstruction. The old snapshots under different
renderer settings give different depth statistics. Keep
those comparisons labeled separately.

##### Snow-night centered grid and bloom

Capture both 133790 terrain variants at observed
moisture 80 and cube-face phase 0, with the same
frozen precipitation setup. The captures reproduce
the prior screenshots byte for byte. The top band
`[320,640) × [0,120)` has geometry depth on both
sides. The centered grid raises the mean RGB8 error
there by 0.9015. The signed pre-shading Diffuse
changes in the half-resolution sample grid are
`(+0.00627, +0.01219, +0.01282)` in linear RGB.
The mean absolute presentation change among
343,001 depth-identical pixels is 0.12153 RGB8.
It drops to 0.01214 when bloom is disabled on
both sides. The capture identifies a spread from
geometry through Diffuse and the bloom chain.

| Snow night control | Edge RGB8 MAE | Centered 128 RGB8 MAE | Difference |
| --- | ---: | ---: | ---: |
| Original viewer bloom | 14.60523 | 14.76946 | +0.16423 |
| `BOTW_NO_BLOOM=1` | 13.99948 | 13.97439 | −0.02509 |

Native E14172 exposes a 320×180 Bloom texture
allocation. The 160×90 active gather at E14085 and
its mip-1 copy are consistent with the
[verified bloom mip in 3830](wiiu-paired-tarrey-3830.md#same-input-display-curve-verification).
A size comparison must use the sampled mip.
The native mask E13931 UBO gives effective threshold
0.076276, clamped luminance 0.794664, and intensity
0.434310. The viewer mask gives 0.075, 0.75 and 0.4375.
The largest measured gather mismatch is in the
layer weights. The live native 40×22 gather at E14063
sets both the source multiplier and destination
blend constant to zero. E14074 uses zero source
multiplier and unit destination. E14085 uses a unit
source multiplier and 0.5 destination. The old
viewer uploaded a warm colour for the 1/32 layer
despite its `NoUse` flag.

All six native captures were checked. The first
gather uses the same colour for source and
destination, and the second uses that colour for
the source and unity for the destination. The last
uses source 1 and destination 0.5 in every case.
The first two gathers' shared variable colour is:

| Frame | Weights (RGBA) |
| ---: | --- |
| 4188 | (1.000, 0.651, 0.450, 1.000) |
| 12902 | (0.425, 0.800, 1.000, 1.000) |
| 78333 | (1.000, 0.889, 0.801, 1.000) |
| 85916 | (0, 0, 0, 0) |
| 133790 | (0, 0, 0, 0) |
| 142924 | (0.712, 0.795, 0.758, 0.899) |

The 4188 and 12902 RGB values exactly match the
authored `BgDifColor` values in the corresponding
field light palettes. Read the environment at Expand
from `uniformBlockPS6_var`. Set `I = env[4].w` and
`g = env[5].w / I`. The dynamic gather input is
`vec4((env[5].rgb / I) * g, g)` in every tested
frame, with maximum component error below 5e-8.
The measured gain is 1 in 4188, 12902 and 78333,
0 in 85916 and 133790, and 0.898941 in 142924.
Rain and snow still have positive directional RGB
in `env[5]`. Their zero gain comes from its alpha.
The field CPU notes identify `env[5]` as
`dir_main.DiffuseColor * Intensity` for all four
channels. The original JP v208 `normal.bwinfo`
contains 207 `BgDifColor` records, 83 with alpha 0
and 124 with alpha 1. The apparent continuous gain
comes from palette blending. The old bake wrote only
RGB, so the renderer had lost that control.

The new sky bake serializes the optional
`light_color_alpha` for each palette.
`EnvPalette::lerp` carries it through the same
time, weather and climate blends as RGB. For the
far 1/32 and 1/64 layers marked `NoUse`, the
field's gather now uses
`(light_color * light_feature * alpha, alpha)`
when this data is available. Authored colour
overrides still take their own weights. Older bakes
use the previous fallback. The option
`BOTW_ZERO_UNUSED_BLOOM=1` remains a diagnostic
for forcing the zero-weight variant on flagged
layers.

| Frame | Old bloom RGB8 MAE | Explicit zero-weight control |
| ---: | ---: | ---: |
| 4188 | 13.34080 | 13.42473 |
| 12902 | 11.81741 | 11.80018 |
| 78333 | 15.28533 | 15.28533 |
| 85916 | 8.93282 | 8.10743 |
| 133790 | 14.60523 | 13.01027 |
| 142924 | 11.47071 | 11.54438 |

The same snow-night control with 128 centered quads
has a score of 13.14428. It improves relative to the
old bloom, but retains a smaller grid-dependent
regression (0.13401). Reducing the erroneous far
glow removes much of the baseline error without
settling the upstream HDR mismatch.
Local evidence is in `snow-night-centered-stages`,
including `snow-grid-stage-scores.json`,
`snow-bloom-mask-report.json`,
`native-bloom-light-holdouts.json` and
`bloom-layer-fix-scores.json`.

Rebake just the sky with `bake --only sky` into a
fresh directory. Its 207 `light_color_alpha` fields
were the only content differences in `env_params.ron`
against the existing Tarrey and snow bakes. Use the new
file with the original assets and leave
`BOTW_ZERO_UNUSED_BLOOM` unset.

| Frame | Old bake RGB8 MAE | With palette alpha |
| ---: | ---: | ---: |
| 4188 | 13.34080 | 13.19431 |
| 12902 | 11.81741 | 11.73220 |
| 78333 | 15.28533 | 15.28533 |
| 85916 | 8.93282 | 8.10743 |
| 133790 | 14.60523 | 13.01027 |
| 142924 | 11.47071 | 11.43022 |

For 133790 the first batch produced a different
PNG with a score of 13.13241. Both the RenderDoc
repeat and the following standalone repeat match the
explicit zero-weight PNG byte for byte. The new
viewer capture reads zero for both far layers. A
repeat with an old bake matches the old 133790 PNG
byte for byte. Keep the first-run discrepancy as a
capture stability issue. The repeat with the 128
centered terrain grid scores 13.14428, so the
grid-dependent regression is still present. These
are sub-effect tests; the three-pair acceptance
status is unchanged. Local reports are
`bloom-layer-scores-dynamic-alpha-baselines.json`,
`bloom-layer-scores-dynamic-alpha-repeat.json` and
`dynamic-bloom-shadow-proof.json`.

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

Repeat the registered 85916 presented-image run with and without
this cover fixture. Keep the measured 50.63931% moisture,
`-RegisteredHillsideWind`, the reduced-cloud state, matched camera,
terrain clipmap and precipitation warmup in both arms. In the
actor-free `[725,800) × [540,630)` crop, RGB8 MAE moves from
15.783 to 14.979. Whole-frame MAE moves from 9.042 to 8.032.
The older composed candidate is 14.779 in the same crop and within
0.304 full-frame RGB8 MAE of the new cover arm. The fresh stock
run differs from the older candidate by 5.440 codes. The fixture
A/B establishes sensitivity with the new matched inputs. The
covered arm still leaves the visible dark patch, and the older
candidate's complete run context needs verification before using
it to measure an incremental gain.
[Local actor-free A/B and earlier control](../../captures/research-figures/rain-hillside-native-cover-across-current-and-earlier.png).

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

##### Rain near-ground wetness and Camera fog display controls

In the saved same-camera mip-verified A/B, the
`[480,800) × [540,630)` crop covers 7,200 half-resolution samples.
Of these, 4,603 share class 4 and match depth within 0.5 m or 2%.
Their displayed RGB8 MAE is 15.891 codes. The 2,595 samples
outside the common class have MAE 23.828. The 487 flag-disagreeing
matched receivers have 102.721 R8 wetness MAE and 10.749 RGB8
display MAE. The 4,116 flag-agreeing receivers have 14.202 R8
wetness MAE and 16.499 RGB8 display MAE. The stratified values
measure associations. Shader substitution measures the display
consequence of replacing wetness.

Take a fresh independent Vulkan capture at the registered rain
camera with Bevy temporal publication. Replay the two
`preshade` draws E16771 and E16772, changing only Shadow.G.
Paste the original 85916 E10343 wetness samples into the matching
half-resolution screen rectangle. The rest of pre-shading,
geometry, lighting and post-processing remain the captured inputs.
Native and viewer stock replays reproduce their saved PNGs
pixel-for-pixel. Unchanged shader round-trips and restoration agree
byte-for-byte. This substitution is diagnostic and uses the
existing viewer's coverage at that screen position.

| Display control | Near-ground RGB8 change from its own stock | Near-ground error against original stock |
| --- | ---: | ---: |
| Viewer stock | 0.000 | 18.728 |
| Viewer with native wetness crop | 0.508 | 18.936 |
| Viewer dry | 1.765 | 20.189 |
| Viewer saturated | 49.632 | 33.867 |
| Native dry | 1.223 | — |
| Native E13565 Camera fog discarded | 0.562 | — |
| Native E13504 FieldHaze_Plus discarded | 8.618 | — |

On the independent capture, replacement changes 942 of the
28,800 crop pixels by more than two codes in at least one channel.
The wetness substitution and Camera Fog01 dropout each change
the crop by less than one RGB8 code on average. E13565 changes the
original whole frame by 3.458 RGB8 codes MAE.

Replay [FieldHaze_Plus](../../tools/research/validate_field_haze_display.py)
separately at E13504. Its stock output equals the native PNG and
restoration is bitwise. The draw changes 26,809 of 28,800 pixels
in the crop above by more than two codes and raises mean R/G/B by
8.51/9.01/8.26 codes. Comparing the viewer against the native image
with that draw discarded lowers the crop MAE from 18.728 to 12.477.
The actor-free `[726,800) × [540,630)` crop moves from 14.635 to
7.788. This identifies a sizable missing lighting term in the
current rendered baseline. The separate live-emitter A/B measures
how much of that term the independent renderer recovers.
Reproduce the wetness and Camera fog A/B with
[`validate_rain_wetness_display.py`](../../tools/research/validate_rain_wetness_display.py).
Local replay data are in `rain-stage-density-current` and
`rain-cover-current`.
[Local replay and fixed crop comparison](../../captures/research-figures/hillside-rain-near-ground-attribution.png).

###### Independent FieldHaze_Plus rain control

Repeat frame 85916 with the same Vulkan build, temporal cubemap,
registered cascade, cloud and vegetation inputs, warm precipitation
and Camera VFog at 0.35 in both arms. The local asset overlay adds
the baked `Player_GameRom` ELink user to both arms and preserves the
existing environment. Its control differs from the prior registered
screenshot by 0.014 RGB8 MAE over the full frame.

The live arm uses the player's captured emitter root
`3185.60515,301.03839,-1651.15668,-86.072,0` and the
[established seed, phase and warm wind history](experiment-appendix.md#matching-the-particle-rng-before-comparing-advection).
Apply `--field-haze-warm-step 1 --field-haze-warm-time 198` and
`--field-haze-ground-projection`. Set `BOTW_FIELD_HAZE_REDUCED=1`,
`BOTW_FIELD_HAZE_SHADOW_TARGET=1`, `BOTW_FIELD_HAZE_WARM_COLLISION=off`,
`BOTW_FIELD_HAZE_LCG_SEED=1c6f2568` and the observed UV wind phase
`-207.39111328125,-399.78192138671875`. The matched warmup uses
three wind intervals fitted to captured motion at ticks 0, 29 and 139.
The renderer logs
40 live particles using the authored emitter.

| Region | Control RGB8 MAE | With live FieldHaze_Plus | Native draw effect, RGB8 MAE | Live draw effect, RGB8 MAE |
| --- | ---: | ---: | ---: | ---: |
| Full frame | 8.016 | 7.658 | 1.267 | 0.996 |
| Near ground `[480,800) × [540,630)` | 18.736 | 14.616 | 8.618 | 5.691 |
| Actor-free `[726,800) × [540,630)` | 14.737 | 13.642 | 10.449 | 1.267 |
| Sky holdout `[400,880) × [30,120)` | 3.674 | 3.674 | 0.000 | <0.001 |

The composite delivers the strongest improvement on the central
ground. On the actor-free strip, the independent contribution remains
9.206 RGB8 codes MAE from the native signed draw effect. Evaluate
support, summed alpha and linear RGB independently at the reduced
target before fitting a global intensity. The batch uses registered
warmup inputs. Live initial-state generation remains open.
Scores and the two ordinary Vulkan screenshots are under the local
`hillside-packed-cube-holdout/field-haze-ab` experiment.

At native E13504 and viewer E18968, both draws use
`SrcAlpha, One` for RGB. Replay with unit RGB and retain the
actual alpha. Subtract the same draw's dropout attachment to
measure the sum of source alpha contributions. Both readbacks use
the active 640×360 area. The native allocation has eight padded rows.

| Actor-free right strip, 1,665 half texels | Native | Viewer |
| --- | ---: | ---: |
| Texels within a projected mesh before depth and fragment tests | 1,665 | 1,665 |
| Mean number of projected meshes per texel | 3.828 | 3.624 |
| Texels with summed alpha greater than 0.01 | 1,603 | 0 |
| Mean summed alpha | 0.025010 | 0.002299 |

The 40 same-age particles share the exact LCG states and scales.
Mean XZ and Y center errors are 10.66 mm and 117.07 mm. The
projected mesh test conservatively ignores depth tests and material
cutoffs. The available geometry covers the strip in both replays.
The primary measured difference is effective opacity. On the
2,427 near-ground half texels where both sums exceed 0.01, the
viewer source is already slightly brighter in red and green.
[Local projected support and alpha](../../captures/research-figures/hillside-rain-fieldhaze-opacity-coverage.png).

###### Binding and opacity controls on the right strip

Both Vulkan draws have culling disabled. Their two alpha textures
match all eight mips byte-for-byte. Native uses linear minification
and magnification with point mip selection. The viewer used
linear interpolation between mips. Both agree on Repeat for
the 200² BC4 texture and ClampToEdge for the 128² BC3 texture.
Set `BOTW_FIELD_HAZE_POINT_MIPS=1` to select the measured state
for the verified VS/PS pair and two alpha slots. A new capture
confirms both point mip samplers. The right-strip summed alpha
is unchanged at 0.002299 on this frame. In a paired run of the
same executable, linear and point mip selection differ by
0.015 RGB8 codes over the whole frame. The right strip scores
13.605 and 13.625 against the original.

Replaying the viewer with the native alpha product
`color0.a * color1.a * texture0.a * texture1.a` gives exactly
the existing alpha attachment. The explicit second-texture UV
control also gives identical bytes. The corresponding right-strip
PostVS vertices agree in UV to 4.77e−7 and in the product of the
two material alphas to 1.57e−8. The fragment-level changes below
isolate the contribution of larger controls.

| Viewer opacity diagnostic, same crop | Mean accumulated alpha |
| --- | ---: |
| Stock | 0.002299 |
| Use original scene depth samples | 0.001919 |
| Remove the soft fade after depth testing | 0.003711 |
| Remove both depth discard and soft fade | 0.008139 |
| Set the vertex fade to one | 0.007346 |
| Native draw with original inputs | 0.025010 |

The native input is the PS4 normalized linear depth in the
registered original frame. These single-factor controls leave a
large opacity residual. Keep both measured sampler modes, and
compare admitted fragments and sampled alpha over the matched
triangles before changing runtime opacity.

###### FieldHaze vertical state and depth collision

Encode fragment count, texture 0 alpha and texture 1 alpha in
separate RGB components using unit source alpha. Subtract the
draw's dropout attachment before summing each component. Both
shader replacements reproduce and restore their stock attachments
byte for byte. The same right strip contains 1,665 half texels.

| Stage | Native fragments | Viewer fragments | Mean PS1 alpha, native | Mean PS1 alpha, viewer |
| --- | ---: | ---: | ---: | ---: |
| Before shader discards | 5,106 | 6,032 | 0.15408 | 0.02506 |
| With stock discards | 4,136 | 2,946 | 0.19022 | 0.03804 |

The two before-discard means weight different fragment footprints.
Match the birth RNG state and vertex UV. At ages 132 and 137 the
vertex UVs agree within 4.9e-7. The independent particle centers
are low by 0.575 and 0.778 m. The mesh centroids move down 49.8
and 66.0 half-resolution pixels, respectively. Clip W is positive
and projected depth stays in [0,1] at every vertex in both pairs.
The same pixels are covered by different triangles of each mesh.

The following controls keep the emitter seed, terrain birth
projection, wind history and renderer fixed. The camera-ray and
vertical arms both use the independent heightfield. Signed Y is
viewer minus native. Mean absolute Y covers all 40 particles.
Display errors use displayed RGB8 MAE.

| Warmup collision | Age 132 Y (m) | Age 137 Y (m) | Mean absolute Y (m) | Right strip | Near ground | Whole frame |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Off | −0.575 | −0.778 | 0.117 | 13.642 | 14.616 | 7.658 |
| Camera ray | +0.149 | −0.010 | 0.306 | 7.442 | 12.468 | 8.008 |
| Vertical | +0.149 | −0.010 | 0.636 | 7.442 | 12.471 | 8.002 |

Set BOTW_FIELD_HAZE_WARM_COLLISION=view-ray for the camera-ray
arm and unset it for the vertical arm. Both recover most of the
Y displacement of the two particles and improve the nearby
ground. At age 182 the offset moves from −0.346 to +1.054 m.
The whole-frame error increases. Keep collision off for the
registered baseline and use the original scene depth history to
investigate collision eligibility across all particle ages.

Replay the original E12526 full-resolution D32 using the three
fitted wind intervals in reverse chronological order for birth
recovery, then forward for collision. The recovered birth XZ
matches the original by 0.086 mm mean particle distance.
The older constant-wind inversion produces 325 mm. With the
same frozen original depth, whole-cohort Y MAE drops from
0.1171 to 0.0851 m. Age 132 finishes 0.038 m above the original.
Age 137 drops from −0.778 to −0.864 m after 14 calculated hits.
This diagnostic holds depth fixed throughout warmup and
estimates normals from neighboring pixels. The original
gathers depth in the stream-out simulation. E12526 uses five
component-0 gathers, keeps lanes 0, 2 and 3, and offsets the
footprints by three original pixels on each axis. Each UV has
a +0.0001 bias. The normal sign and reduction over those taps
still need verification before selecting a live collision normal.
The local script trace-rain-depth-collision-history.py
records each hit step and vertical normal component.

Local inputs, images and collision-score.json are in
hillside-packed-cube-holdout/field-haze-ab.
[Local collision comparison](../../captures/research-figures/hillside-rain-haze-collision.png).

###### FCSF collision sampler and the final native simulation tick

Replaying E12526 confirms point sampling and ClampToEdge at
VS6. The center depth tests the interval
`0 < particle_linear_z - scene_linear_z < 1 m`. Outside the
viewport the sampler clamps to the edge. After the gate,
gather at the center and ±3 pixels on each axis. Add
`(0.0001, 0.0001)` to all five coordinates and keep lanes x,
z and w. Reconstruct three view-space points per gather,
normalize each cross product and normalize the sum of the
five equal-weight normals. The shader then converts that
normal to world and emitter space. The active FCSF flags
are `0x2F`. Bit 0x20 selects the Y response
`p.y += 0.01 * n_local.y`, `v.y += 0.0005 * n_local.y`.
[Vulkan footprint and gather rules](https://docs.vulkan.org/spec/latest/chapters/textures.html#textures-gather)

The five fetch footprints change the depth values. All five
triangles use the original center UV and point offsets
`(0, 2/720)`, `(2/1280, 0)` and `(0, 0)` in x/z/w
lane order. For each point use
`linear_z * (−uv * U38.xy − U39.xy, 1)`. Compute
`normalize(cross(Px − Pw, Pz − Pw))`, sum the five unit
normals and set the view normal's axis signs to `(−,+,−)`
before world conversion. This form matches the translated
shader's register reduction on 100 synthetic depth vectors
within 1.9e−8 in double precision.

The GX2-to-Cemu constant mapping identifies bank 13 vec4
2.w as `cus1[0x02C]` (open) and vec4 1.z as `cus1[0x018]`
(sheltered). Bit 0x8 selects the sheltered value, which is
1.667714 at E12526. The earlier description of the Camera mask
constant-wind run interchanged these uniform names.

Read the previous positions and velocities at E12526 and
compare the updated data copied by E12530 and E12534. Both
1,632-byte copy ranges match their sources byte-for-byte.
Current positions and velocities are little-endian. Birth
data, matrices and random tuples are big-endian. Across 40
active slots, the CPU update identifies seven collisions
and produces XYZ MAE of 0.137, 0.110 and 0.142 µm.
The maximum component error is 0.821 µm. The velocity-Y
MAE is 2.0e−9 m per tick. The two particles at ages 132
and 137 match their captured Y step within 1 µm.

Run [the E12526 exporter](../../tools/research/export_field_haze_collision_tick.py)
with `BOTW_FCSF_CAPTURE` set to the original 85916 RDC and
`BOTW_FCSF_OUT` set to a new working directory. Use an existing
temporary directory for RenderDoc logs. Then run
[the CPU check](../../tools/research/validate_field_haze_collision_tick.py)
with the exported `native-e12526-verified-copy.json` path.
The exporter verifies the shader digest, emitter clock and
copy ranges. The CPU check reports the slot counts and errors
in meters and exits nonzero if the registered tolerance fails.

###### Collision history from frozen reference and viewer depth

Run the 40 matched births and the same fitted wind history
on one frozen depth. The five-gather solver on native D32
gives 50.7 mm mean absolute particle height error. Without
collisions the error is 117.1 mm and with the earlier
finite-difference normal it is 85.1 mm. The two tracked
particles at ages 132 and 137 end 16.1 mm and 1.4 mm high.
For the control using independent viewer D32 at Expand
E18944, convert reversed Z to the original sampler encoding.
The height MAE is 170.7 mm.

At the common starting point for the particle ending at age
182, the sampled scene depths are 15.459 m in the native frame
and 15.390 m in the viewer. The particle is at 15.398 m.
The viewer gate opens and the native gate stays shut. Both
input samples carry the terrain bit. Other trajectories pass
through pixels with the native terrain bit clear and the
viewer's set. Both simulation arms use a single depth
snapshot for every past tick.

In the display control, replay viewer E18968 and offset the
40 live mesh centers only in local Y by the CPU-predicted
deltas. The unchanged vertex compiler round trip and
restoration match the reduced attachment and final display
byte-for-byte. The sky holdout also stays unchanged. This
shader substitution is confined to the diagnostic replay.

Two additional saved viewer depth buffers include grass in the
G-buffer. They give 117.6 and 123.1 mm position MAE and reduce
the excess collisions on ages 177 and 182. Their runs differ
in other settings from the paired depth snapshot, so this is
a depth-source control. It motivates a fresh grass-only A/B.
Use the 117.6 mm depth source for the fourth vertex replay below.

| Displayed RGB8 MAE | Stock viewer | Frozen native depth | Frozen viewer depth | Viewer grass depth |
| --- | ---: | ---: | ---: | ---: |
| Actor-free right ground `[800,928) × [540,630)` | 10.981 | 5.640 | 5.946 | 5.933 |
| Near ground `[480,800) × [540,630)` | 14.562 | 10.629 | 12.593 | 12.568 |
| Full frame | 7.979 | 7.713 | 8.459 | 8.355 |

Both viewer-depth arms improve the right ground and increase
the full-image error. Keep the native five-gather formula as
a reference. The renderer still needs matching depth writers
and per-tick visibility for the live path. Local copy digests,
tick comparisons and simulation arms are under
`hillside-ground-triage/collision-math`.
[Frozen collision depth A/B](../../captures/research-figures/hillside-rain-fcsf-gather-collision-ab.png)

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

A new cutout capture verifies the receiver flag after live grass
submission. In viewer E19059, SPIR-V set 2 binding 1 maps to
`res108` (1280×720 RGBA8_UNORM). The shader decodes bit 0 of
the normal alpha. Compare this stock texture at (2x+1, 2y+1)
with the native flag on the same half-resolution pixel. Sampling
viewer depth at the same offset gives 57,362 matched class-4
pixels and 11,579 flag disagreements (20.19%). The native/viewer
0→1 count is 6,389 and 1→0 is 5,190. For the tight 2 cm cohort,
952 of 6,298 disagree (15.12%). The older (2x, 2y) depth offset
with the actual normal offset gives 20.72%. These cohorts do not
apply the packed receiver and cover bounds of the older gate MAE
test. See local `rain-gbuffer-85916-fresh/cpu-stock-rt3-status.md`
for the comparisons and extraction commands.

A 3×3 dilation of the opposite flag-clear coverage accounts for
only 1,249 of 6,389 native 0→viewer 1 samples and 3,227 of 5,190
native 1→viewer 0 samples. Across both directions, 61.34% remain
more than one half-resolution pixel from opposite flag-clear
coverage. The same counts hold with depth-matched neighbor
sources. See local `spatial-flag-audit` for the fixed 32×32
cell ranking. Bit 0 alone cannot identify a grass draw, so
this rejects a mostly one-pixel alignment error without
assigning the regional residual to a specific emitter or mesh.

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

#### Shared moisture in the terrain and sky passes

The 78333 native sky-dome draw E6933 reads
`cNormalFogCoeff = (4, 0.5, 0.3, 0.08682099)` and
`cNormalFogColor.rgb = (0.50099027, 0.43787989, 0.22804435)`.
The last coefficient matches native Pre-Shading e30.w.
The sky exponent 0.5 also matches e29.z. The sky uses the
same input with its directional fog equation. The coefficient
1.0 at `cAmplifierAdhoc` is local to the sky Shader. Display
exposure is applied later.

Repeat the independent hillside pair with the 759361d Vulkan
executable and `-WarmPrecipitation -TerrainClipmapHeight
-RegisteredHillsideWind -CaptureCubeFace 0`. Compare the
previous registered moisture arm from 3a972c9, whose intervening
renderer change only affects the disabled snow-turf option,
against the run with `-ObservedMoisture` omitted. Use the same
cameras, weather, assets and environment mask. The overrides
are 8.682099% in 78333 and 50.63931% in 85916.

| Frame and region | Observed moisture, RGB8 MAE | Live moisture, RGB8 MAE |
| --- | ---: | ---: |
| 78333 full frame | 14.701 | 11.999 |
| 78333 environment | 12.027 | 9.161 |
| 78333 sky | 11.648 | 5.167 |
| 78333 far cliff | 10.543 | 8.354 |
| 78333 right crown | 11.874 | 10.701 |
| 85916 full frame | 7.994 | 8.094 |
| 85916 environment | 5.991 | 6.146 |
| 85916 sky | 4.936 | 5.536 |
| 85916 far cliff | 5.333 | 5.438 |
| 85916 right crown | 7.607 | 7.271 |

Sky is `[160,1120) × [80,180)`, far cliff
`[800,1120) × [270,450)`, and right crown
`[1120,1280) × [180,270)`. All crop scores use the
environment mask. Live moisture happens to reduce clear-frame
display error while increasing the measured Pre-Shading
transmission error above. Rain slightly favors the observed
input in the sky and across the environment. Use the native
moisture value for the sky-stage comparison and follow the
LUT, linear HDR and post-composition outputs separately.
The prior LUT comparison yields inter-path RGB MAE
`(0.03045, 0.01798, 0.02923)` on 33,024 valid texels.
Local evidence is `sky-78333-audit` and
`six-frame-hillside-moisture-ab`.

Select the viewer's sky dome by the 6,624 indices of
`Sphere::uv(48, 24)`, the LookTexture binding and the
1280×720 RGBA16F output. This gives E24163 in both
viewer captures and the same fragment program hash.
The observed arm's bound `SkyHaze` coefficients match
the four native E6933 coefficients at float precision.
Viewer fog RGB is (0.48225, 0.42650, 0.22225);
native is (0.50099, 0.43788, 0.22804). Viewer light
direction is (0.97917, 0.13659, −0.15025) versus
native (0.97623, 0.14579, −0.16037).

Compare readbacks at the end of these two dome draws
on `[200,1000) × [80,166)`. Keep pixels with three
positive channels in both images (68,761 pixels).
Compare linear values directly, with no fitted gain.
The observed arm's MAE is (0.00543, 0.00731, 0.01720)
in linear HDR units, versus (0.03321, 0.01462, 0.03190)
with live moisture. Observed moisture improves all
three channels at the dome draw even though it worsens
the later displayed sky error. Trace the cloud layer,
late composition and tone mapping in sequence. The
readbacks constrain the dome stage without identifying
which later operation accounts for the final difference.
Local `hillside-sky-current-moisture-captures` contains
the two `sky-v3.json` reports and raw readbacks.

Track the same HDR attachment through native E15048,
E15830 and E16206. On the same 68,761 pixels, the
mean RGB stays at (0.15434, 0.24425, 0.36608) from
E6933 to E15048. At the Camera VolumeMask composite
E15830 it becomes (0.21879, 0.27151, 0.34038), and
the final writer E16206 leaves those means unchanged
to five decimal places. Viewer E24668, the last
writer of its dome attachment, reads (0.15048, 0.23639,
0.34587) with observed moisture. The mismatch is
already large in linear HDR, before the final display
transform. Local `target-trace-scores.json` records
the stage-specific values and masks.

Repeat the pair at `3ad20ee`, with observed moisture,
terrain clipmap height and registered hillside wind.
Share `-WarmPrecipitation -CaptureCubeFace 0` and the
registered Camera mask seed and warmup across arms.
Change only `BOTW_HAZE_LIVE` to 0.35 in the treatment.

| Frame | Environment MAE, off → on | Sky MAE, off → on | Right crown MAE, off → on |
| --- | ---: | ---: | ---: |
| 78333 clear | 12.027 → 10.329 | 11.648 → 6.128 | 11.874 → 18.483 |
| 85916 rain | 5.991 → 6.877 | 4.936 → 8.066 | 7.607 → 4.918 |

All scores are RGB8 codes on the same mask and crop
bounds above. The current reproduction needs different
spatial or weather inputs before promoting it. Leave the
registered moisture intact and investigate reduced-layer
RGB/alpha and the depth-guided composite at matched
regions. Local `hillside-volume-current-pair/scores.json`
and per-arm logs preserve the run.

##### Current cloud and VolumeMask interaction

In the 85916 upper sky (half resolution, x=[120,440),
y=[5,50)), the stock-cloud viewer at `1a1308a` carries
mean transmittance 0.86981 into VolumeMask at E21214.
Native E13562 carries 0.05024. The per-pixel incremental
Fog opacity, `1 - A_after/A_before`, averages 0.04846
in the viewer and 0.05434 in the native capture on the
14,400 pixels with input alpha above 0.001 on both sides.
The alpha mismatch precedes Fog01. Its smaller differences
in scattering or opacity cannot explain the upstream gap.

Repeat the same-build Vulkan comparison with
`-WarmPrecipitation -ObservedMoisture -TerrainClipmapHeight
-RegisteredHillsideWind -CaptureCubeFace 0`. Set
`BOTW_CAMERA_MASK_WARMUP` to `263,bbb57022` for 78333 and
`203,249e5586` for 85916. Independently toggle the matching
`-CloudCaptureState` fixture and `BOTW_HAZE_LIVE` (0 or
0.35). The renderer generates the dome, depth and all
render targets. The fixture supplies two layers of original
scalar and UV state.

| Frame and treatment | Environment MAE | HUD-free sky MAE | Right crown MAE |
| --- | ---: | ---: | ---: |
| 78333 stock clouds, VolumeMask on | 10.329 | 2.552 | 18.483 |
| 78333 registered clouds, VolumeMask off | 12.511 | 11.824 | 11.874 |
| 78333 registered clouds, VolumeMask on | 9.803 | 2.545 | 18.483 |
| 85916 stock clouds, VolumeMask on | 6.853 | 9.637 | 4.760 |
| 85916 registered clouds, VolumeMask off | 5.986 | 2.885 | 7.625 |
| 85916 registered clouds, VolumeMask on | 5.193 | 4.020 | 4.920 |

All scores are RGB8 codes. Use the environment exclusions
in `score_fixed_baselines.py`; the sky crop is
x=[240,880), y=[10,100), with the standard HUD rectangles
and x=[400,880), y=[10,100) excluded. With the cloud state
held fixed, VolumeMask improves the rain environment while
increasing its sky error. In clear weather it improves
the sky and increases the crown error substantially.
The clear crown score is identical with and without the
cloud-state fixture at VolumeMask 0.35, so it remains a
separate composite investigation. Local
`hillside-volume-current-pair/current-cloud-combined-scores.json`
and `current-fog-factorization.json` record the comparisons.

The clear crown's excess scattering is visible before the
depth-guided upscale. In the right-crown crop, native
E15830 adds (0.03368, 0.03775, 0.02586) on average to
linear HDR and viewer E24217 adds (0.06369, 0.07137,
0.04858). The corresponding reduced Fog01 source in the
same crop is (0.05221, 0.04349, 0.02937) native and
(0.09987, 0.08274, 0.05528) viewer. The local R16F mask
means are 0.814 and 1.656, and incremental opacity means
are 0.03349 and 0.06857. At the upper-left cliff the
linear RGB deltas instead agree to 0.00027 in each mean
channel. The native crown also starts darker before this
pass. Track spatial Camera mask generation and prior
surface shading as separate residuals. A global fog gain
would change the already close cliff contribution.

On the same build and assets, keep the registered clouds,
seed and VolumeMask 0.35. Change only
`BOTW_CAMERA_MASK_WIND_HISTORY` using the inputs in
[Camera mask births and shared wind history](#camera-mask-births-and-shared-wind-history).

| Frame and mask advection input | Environment MAE | HUD-free sky MAE | Right crown MAE |
| --- | ---: | ---: | ---: |
| 78333 default warmup wind | 9.803 | 2.545 | 18.483 |
| 78333 measured instantaneous wind | 8.618 | 2.041 | 13.393 |
| 78333 fitted steady wind | 8.497 | 1.612 | 13.578 |
| 85916 default warmup wind | 5.193 | 4.020 | 4.920 |
| 85916 three fitted intervals | 7.534 | 6.299 | 8.036 |

The measured clear-wind input recovers most of the
crown penalty compared with the VolumeMask-off arm.
Reuse that registered input for the clear comparison.
The earlier rain history improves a mask-only control
in a different registered configuration, but it worsens
all three display metrics here. Keep both rain arms
available; do not promote the history based on mask
agreement alone. Local `current-clear-mask-wind-scores.json`
and `current-rain-mask-wind-scores.json` preserve the results.

##### Current hillside material and rain effects controls

Combine the measured clear mask wind with registered clouds
in 78333, and retain the default mask warmup wind with
registered clouds in 85916. Test the terrain sampler, shorter
grass reach and CubeMean terrain analyzer as separate inputs.
The rain ELink asset overlay adds only the verified
`Player_GameRom` entry to the same asset root. Rendering the
overlay with the player haze probe disabled gives a PNG
with identical bytes to the ordinary rain control. With the
registered player root, the independent emitter builds 40
live FieldHaze_Plus particles over 198 ticks.

| Standalone diagnostic | 78333 environment MAE | 85916 environment MAE |
| --- | ---: | ---: |
| Registered atmosphere control | 8.618 | 5.193 |
| Native terrain samplers | 8.584 | 5.179 |
| CubeMean terrain analyzer | 8.653 | 5.412 |
| Grass reach 0.75 | 8.795 | 5.259 |
| Registered near-rain seed and wind warmup | — | 5.148 |
| Registered player haze | — | 5.073 |
| Native terrain samplers, near-rain seed and player haze | — | 5.015 |

All table scores are RGB8 codes on the same environment mask.
On the rain ground crops x=[160,480), y=[360,640) and
x=[804,935), y=[450,640), that combined control improves
6.142 to 5.690 and 9.228 to 8.773, respectively.
The renderer derives geometry and radiance from its own simulation
and assets. The reported registration supplies captured scalar
wind, phase and root state; free-running initialization remains
open. Local `hillside-volume-current-pair/latest-environment-controls.json`
and `environment-pixel-agreement.json` preserve the metrics.
The terrain sampler gain is modest and consistent in these
two frames. Shortening grass reach or enabling CubeMean specifically
in this strongest configuration increases the environment error.

##### Packed runtime turf template

Use `--grass-turf-probe` with and without
`BOTW_GRASS_TURF_PACKED=1` in the current hillside comparison.
The opt-in path generates the original clustered template from
its programmatically recovered seed. It takes 64 evenly spaced
records per candidate cell, decodes their root, phase and length,
and evaluates baked grass eligibility, height and material at
each world-space root. The existing G-buffer pass draws the
triangles. The explicit 64-record budget and tile-centred length
focus are diagnostic choices. This arm does not recover native
tile submission, Morton-bin counts, mow or wind deformation.

| Environment RGB8 MAE | No turf probe | Uniform roots | Packed roots |
| --- | ---: | ---: | ---: |
| 78333 clear | 8.584 | 8.594 | 8.589 |
| 85916 rain | 5.015 | 5.028 | 5.028 |

Both weather states draw 6,173 accepted blades across 132 tiles
for uniform roots and 6,124 across 134 tiles for packed roots.
The no-probe screenshots are byte-identical to the previous
build's corresponding captures. The fixed-budget template
substitution fails to improve either environment score against
the no-probe control. Leave it opt-in and recover the native
tile-density and submission rules before increasing coverage.
Local `hillside-volume-current-pair/turf-controls-metrics.json`
and `run-turf-controls.ps1` reproduce the comparison.

##### Object Pre-Shading residual on the upper cliff

In the current 78333 capture, E21536 writes terrain class 4
Pre-Shading and E21537 adds field-object class 5. Reuse
the archived 7,727-pixel upper-cliff cohort with matching
view depth. Read point taps to diagnose source resources
before the viewer's four-tap reconstruction.

| Mean linear Pre-Shading RGB | Native | Viewer |
| --- | --- | --- |
| Fog | (0.01333, 0.01797, 0.02648) | (0.01313, 0.01805, 0.02594) |
| Diffuse | (0.21672, 0.16967, 0.06527) | (0.24235, 0.17124, 0.11629) |

Per-channel Fog MAE is (0.00022, 0.00021, 0.00056).
Shadow red means are 0.33559 and 0.33508 with pointwise MAE
0.11343. The diffuse blue excess is already present in
Pre-Shading. Audit the ambient inputs and receiver reconstruction
before introducing another fog or sun gain.
Local `current-cliff-preshade-score.json` preserves the readbacks.

Re-run the two current no-turf baselines with each object
lighting control in isolation. Foliage Expand lighting yields
the same environment MAE in both frames. The separate late AO
filter changes 8.5844 → 8.5837 and 5.0150 → 5.0126. The local
object lighting fallback changes them to 8.6209 and 6.9379
and raises the rain cliff ROI from 12.1516 to 20.7396 RGB8
codes. Keep shared Pre-Shading for the next comparison.
Local `hillside-preshade-controls.json` stores the image scores.

##### Register cloud state for cubemap capture

Set `BOTW_CLOUD_CAPTURE_CUBE=1` with the existing
`--cloud-capture-state` fixture. The flag applies the
registered cloud scalars and offsets to the cubemap dome
after the live shadow parameters are published. The reduced
main-view pass still applies the same state to its own copy.
No cube faces, render targets, or geometry are imported.
The scalar fixture comes from the original main-view cloud
draws. Its applicability to the original cube-camera history
can be checked directly on faces refreshed in the capture.

The 78333 raw face 5 writer chain identifies native cloud
draws at E1533 and E1537. Export them by setting
`BOTW_CLOUD_ROUTE=cube` with
`tools/research/export_wiiu_cloud_state.py`. The resulting
JSON is byte-identical to the E15291/E15295 main-view
fixture. This verifies both layers' decoded parameters on
the face refreshed in this frame. Other faces can retain
earlier history. The 85916 capture contains no 1,656-index
cloud draw into a 64–256-pixel cubemap attachment, so its
viewer registration remains a sensitivity test.

Use the current no-turf hillside baselines. Toggle only the
flag, in the same Vulkan release executable, with the same
registered main-view clouds, Camera mask warmup, vegetation
wind and terrain samplers. The rain control also retains the
registered player haze and near-rain warmup.

| Environment RGB8 MAE | Live cube clouds | Registered cube clouds |
| --- | ---: | ---: |
| 78333 clear | 8.584 | 8.531 |
| 85916 rain | 5.015 | 4.966 |

The clear 78333 RenderDoc comparison confirms byte-exact
main-view reduced clouds at E23674 and byte-exact Shadow
and Fog at E21537. Diffuse changes. On the archived upper
cliff depth cohort, mean blue in Pre-Shading Diffuse moves
from 0.11636 to 0.10280, versus 0.06527 in the original.
Across all six 8×8 cube faces, the arithmetic mean
blue-to-red ratio moves from 0.5060 to 0.4829, versus
0.4096 in the original. This ratio cancels a uniform
exposure scale. Neither metric compares texels in matched
world directions. The same arithmetic ratio in viewer mip
0 moves from 0.5301 to 0.5025, which demonstrates that a
change is already present before filtering.

The first native PS7 sample at E12655 uses LOD 3 for the
64² source. The viewer helper uses LOD 5 for the 256²
source. Both sample nominally 8² faces. A second native
lookup uses `3 * (1 - 0.5 * normal.a)`; the earlier
shared-input replay found it did not affect the measured
Pre-Shading Diffuse cohort. Local
`cube-cloud-ab-stage-scores.json` and
`cube-cloud-ab-display.json` retain the data.

Starting with registered cube clouds, disable cube feedback
or use the diffuse-only terrain writer in separate standalone
runs. The clear/rain environment scores become 8.516/4.947
without feedback and 8.506/4.951 with diffuse-only terrain.
These additional gains are small. The clear cliff crop
changes from 14.631 to 14.650 and 14.657 respectively, so
neither additional toggle materially closes that ROI. Keep
the overrides opt-in for the cubemap producer investigation.

##### Matched native +Z raw face with registered clouds

Capture only the viewer's raw face with
`--cube-origin 3186.06434,302.83846,-1651.25449`,
`--capture-cube-face 5` and `BOTW_CLOUD_CAPTURE_CUBE=1`.
The current face is the raw 256² color attachment at
E11751, paired with its D32 attachment. The face-5 copy
into the persistent cube has yet to occur at the chosen
snapshot. The visible copy at E8651 publishes face 4.
The face camera UBO confirms the registered origin to
0.12 mm on any axis. Compare the raw viewer
attachment directly against native E1537 layer 5.

Box-reduce viewer color in 4×4 blocks and use the
central 2×2 depth samples for each 64² reference texel.
Use solid-angle weighting. Convert depth to forward
distance using the native 0.1/10,000 m projection and
viewer reverse-Z 0.1 m near plane. Depth-stable 4×4
blocks have spread at most max(0.20 m, 4% of native
depth). The tight geometry cohort also requires a
depth match within max(0.05 m, 2% of native depth),
with native depth below 30 m. The identity texel
orientation gives 2,021 matches; flipping X gives
209 and either Y-flipped orientation gives zero.

| Cohort on face 5 | Texels | Viewer minus native, weighted linear RGB |
| --- | ---: | --- |
| Native near geometry, below 30 m | 3,550 | (+0.03569, +0.02726, +0.02452) |
| Tight near-geometry depth match | 2,021 | (+0.04331, +0.03190, +0.02728) |
| Clear depth on both sides | 121 | (−0.00278, −0.00313, −0.00602) |

The tight geometry cohort's mean depth difference is
35.50 mm. The final cloud stages leave its color
unchanged on both sides. With registered clouds the
shared clear-depth regions agree much more closely than the
near-geometry regions.
The depth test identifies similar distances, not identical
normal maps or material inputs. Local
`matched-face5-scores.json` stores all orientation checks
and both clear/geometry coverage mismatch cohorts.

Repeat the native-origin viewer capture with only
`--cube-terrain-diffuse` changed. The 256² viewer depth
attachment is byte-identical across variants, and the
same 2,021 depth-matched texels are used in both rows.

| Viewer raw face 5 terrain | Signed linear RGB versus native | Linear RGB MAE |
| --- | --- | --- |
| Stock lighting | (+0.04331, +0.03190, +0.02728) | (0.05964, 0.04205, 0.03311) |
| Diffuse-only | (+0.01180, +0.00432, +0.00231) | (0.04382, 0.03047, 0.01936) |

The renderer-owned diffuse path removes 91.5% of the
signed blue excess on this face. The native E1297 terrain
pixel program has no specular term on this route.
Per-texel disagreement remains, and the earlier presented
image comparison shows a much smaller overall benefit.
The raw-face result supports this opt-in material route
for the measured capture; it does not establish the same
variant in every weather or pass. The readbacks, executable
command and metrics are in the local
`hillside-volume-current-pair` experiment.

##### Live grass depth before Field Expand

The existing `--field-grass-gbuffer` route writes class 4 and
material flag 0, and publishes the grass-updated D32 depth before
Field Expand. Class 4 uses `field_pixel()` and its custom G-buffer
normal in `lighting.wgsl`. The flag-0 variant skips the
normal-based receiver offset. The separate fallback path that
samples Bevy's prepass normal does not classify this grass.

Use the existing 78333 Blade/Cross/Cover knockout and restore
readbacks from `validate_native_grass_coverage.py`. Keep the
same main view, HUD/actor exclusions and original class 4.
Compare the D32 samples bound at Pre-Shading after decoding
native depth to metres with `25000 / (25000 - 24999 * d)`
and viewer reverse-Z depth with `1 / d`. A coverage change
requires a nearer hit by more than 1 mm. The cached forward
depth capture uses the matched native cube origin and face 5,
while the G-buffer arm uses face 0. The presented PNG A/B
keeps the cube settings fixed and changes only the grass flag.

| 78333 region | Pixels exposed by native Blade knockout | Median depth error, forward → G-buffer | Viewer nearer depth outside all three native knockout masks |
| --- | ---: | ---: | ---: |
| Left foreground, x=[160,480), y=[355,640) | 64,329 | 1.480 → 0.662 m | 12,746 |
| All selected native depths < 50 m | 120,238 | 1.240 → 0.509 m | 41,959 |
| Right slope, x=[800,1280), y=[355,640) | 4,479 | 1.271 → 0.613 m | 14,555 |

On the left, only 765 of the 64,329 native Blade samples are
within 2 cm in the G-buffer arm. The all-three knockout excludes
the selected draws only. A shallower viewer hit outside this mask
indicates a coverage mismatch for this experiment, with no
claim that the original has no other vegetation there.

The paired presented RGB8 environment MAE moves from
8.506 to 8.491 on 78333 and 4.951 to 4.944 on 85916.
The 78333 left crop remains 9.025 at three decimals.
The depth improvement is substantial on part of the vegetation
but the unchanged presented crop and excess right-slope coverage
keep this route opt-in. Further vegetation work should establish
the same footprint and depth on the affected screen region before
using the displayed error to tune color.

Local evidence in `hillside-volume-current-pair` includes
`current-field-grass-depth-comparison.json`,
`current-field-grass-scores.json`,
`field-grass-depth-coverage-panel.png` and the D32 and
Pre-Shading readbacks. One-code exact RGB8 agreement and
tolerance coverage are available from `score_fixed_baselines.py`
for the same presented masks.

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

##### Same-build snow effects with live geometry

Start from the 2026-12-03 registered snow pair. The live
FieldHaze arm adds the observed player emitter position
and warmup inputs to that same scene. The renderer
generates the particles and composites the reduced haze.
The 133790 arm uses seed 0x46a59775 at 199 ticks and the
142924 arm uses seed 0x92a01313 at 200 ticks. Both use
their registered wind values and sampled live depth. The
YFog arm additionally uses `BOTW_EXPERIMENT_HEIGHT_FOG_YFOG=rgba-range`.
Both arms use renderer-owned assets and render targets.
The scene-state overrides are captured inputs to this
comparison.

| Display RGB8 MAE | 133790 registered / haze / haze + YFog | 142924 registered / haze / haze + YFog |
| --- | ---: | ---: |
| Environment mask | 6.808 / 5.044 / 4.785 | 7.141 / 6.066 / 5.959 |
| Veil `[800,960) × [340,510)` | 25.193 / 5.919 / 6.238 | 7.362 / 5.322 / 5.553 |
| Right slope `[1120,1280) × [90,270)` | 9.823 / 9.826 / 7.648 | 3.935 / 3.935 / 4.073 |

The veil improves under both lighting states. The YFog
arm further improves the night slope while slightly
worsening the local veil score. Compare the shared mask
as well as the individual regions.
[Local FieldHaze comparison](../../captures/research-figures/six-frame-snow-live-field-haze.png).

With FieldHaze and YFog enabled, switching from Bevy's
environment filter to `--native-cubemap-filter` changes
the night right-slope MAE from 7.648 to 5.354 RGB8 codes
and the day slope from 4.073 to 3.909. The environment
score changes from 4.785 to 4.649 and from 5.959 to
6.069, respectively. The remaining day foreground and
night near-ground structure still differ at these poses.
The two arms keep each frame's independent cubemap source.
Local evidence is `six-frame-snow-packed-cube-ab/display-scores.json`.

In a separate single-variable comparison, adding only
`--snow-turf-probe` to the registered pair moves the
foreground rectangle `[245,559) × [470,689)` from
5.598 to 5.556 by night and from 8.019 to 8.143 by day.
The environment score increases from 6.808 to 6.955
and 7.141 to 7.217. The grass probe uses the existing
baked terrain samples and world-coordinate seeds.
It adds visible geometry without recovering the native
grass distribution.

The separate `BOTW_SNOW_TURF_LENGTH_PROFILE=1` arm applies the
procedural DrawTurf template's length bytes and the observed
0.2 m scale. It uses the native length falloff shape with a
tile-center focus as a diagnostic. The observed native focus
varies by tile in UNORM8 steps. It was constant for each of
the 18 tiles across the two frames at this camera. Its
runtime writer and the basis for the scene's dimensions
remain open.

The length A/B retains 11,964 blades across the same
197 tiles. Candidate positions, random-number consumption,
colors, orientation and the live wind path are shared. The
stock renders reproduce the earlier probe screenshots
pixel for pixel. Score `[245,559) × [470,689)` and threshold
the mean absolute per-pixel RGB delta against the turf-off
arm at five codes.

| Measurement | 133790 stock → length profile | 142924 stock → length profile |
| --- | ---: | ---: |
| Pixels over threshold in crop | 5,262 → 13,116 | 427 → 801 |
| Crop RGB8 MAE against reference | 5.556 → 5.783 | 8.143 → 8.250 |
| Environment RGB8 MAE | 6.955 → 7.236 | 7.217 → 7.304 |

Compare the night effect masks with the native DrawTurf
dropout. Mask IoU rises from 0.099 to 0.203 for the larger
crop while the final-image errors rise. The projected
coverage is sensitive to blade shape. The result leaves
submission, placement and shading of the added pixels
open. Keep this profile opt-in.

For the earlier 128-bin 142924 sample, test the full
homogeneous clip planes against three-dimensional
bounds. Use native height-summary samples around each
XZ bin and add a vertical margin for the blades.
At a margin of 0.564 m, this retains 63 of 65 submitted
bins and 12 of 63 omitted bins. The fixed-height
horizontal AABB test retains 54 and 16, respectively.
A 2 m vertical margin retains all 65 submitted bins
and 22 omitted bins. These controls test candidate
bounds against observed submission. They leave the
native bin-mask producer and the complete wind/height
bounds open.

Use zero false negatives as a hard gate on this same
128-bin sample. In the all-six-plane test, a fixed 250 m
height retains 34 submitted and 1 omitted bin. Using
the measured height-summary extrema retains 59 and 7.
Inflating those bounds in X, Y and Z by 0.69 m retains
65 and 29. The inflation is derived for the measured
Shader configuration. Normalized length peaks at 0.6 m
with the 0.2 m scale and the factor of three. The 1.1
distance factor gives at most 0.66 m of tip displacement.
Add the measured 0.03 m lateral bound. The uninflated
neighborhood still needs proof that it covers every
possible filtered height sample. Keep bins with unknown
support or a missing motion bound. Local
`turf-bin-envelope-hardgate.py` and its JSON record the
height-only and horizontal-only controls too.

The local run outputs are `six-frame-snow-haze-ab`,
`six-frame-snow-yfog-ab`, `six-frame-snow-turf-ab`
and `turf-bin-3d-cpu.json`.

#### Sparse daylight particles in the native HDR target

For frame 142924, select six isolated specks above the
foreground in the presented image. Run Pixel History on the
1280×720 R11G11B10F scene target `tex_f5c7b800_fmt0816`
at E13537. Inspect color-changing draws after opaque
composition E12672. The same draw, E13266, changes all
six samples. Across these points, blue increases from
about 0.34 to 5.125–45 in linear HDR units before tone mapping.
E13238 changes the underlying colors by about 0.02.

E13266 draws six indices with 260 instances. The Cemu
vertex and fragment shader keys are
`9f60ad8f915965c3_0000000000000000` and
`a6e8708e4c606557_00000000000000e1`. PS0 and PS4 bind
`tex_202f2000_fmt0034` and `tex_f4e91800_fmt0806`.
Export their full shader keys and raw PS0 payloads with RenderDoc.
The 64×64 BC4_UNORM PS0 matches all seven authored
`GameResident/6def0460.ktx2` mips byte for byte in both
142924 E13266 and 123839 E10370. The second draw has
three indices per instance and samples the cubemap at PS10.
The texture alone cannot distinguish their emitters.

Extract both GX2 stages by their full keys from the Cemu
FileCache v3 transferable cache. Match SHA-1 against the
Wii U JP v208 `Pack/Bootup.pack` entry
`Effect/GameResident.sesetlist`. E13266 matches VS 540
(`fba60c9213a1d906e6ccc398dd0986b28e8adce4`) and PS 300
(`60003dde7e45651eee5cd69702e1778693943021`), both selected
by `Test_Env_Snow/Emitter1_Copy1_Copy1`. The same binaries
are VS 536 and PS 297 in the base archive. E10370 matches
VS 61 and PS 53, selected together by
`FieldSnowHeavy/Flake_Near`.

In the authored ELink tree `Player_GameRom/MaterialEnv`,
`濃度:雨 < 0.1`, local `受ける風の強さ > 0.5` and
`プレイヤー滞空時間 < 5` lead to the material switch.
Its `近傍マテリアル` values `Snow` and `HeavySnow` both
select `Test_Env_Snow`. World wind speed drives alpha
from 0 to 1 over 0–1.5 and emission from 0 to 1
over 0–5.5, staying at 1 through 15. The local wind
value scales lifetime from 0.65 at 3 to 1 at 15.
Matrix mode 4 translates the effect by its source in
world axes. The native writers of the local wind
and nearby-material inputs still need confirmation.
The independent player controller currently runs
`FieldEnvEffect_Plus` without this `MaterialEnv` trigger.

Local `snow142924-native-snow-draw-trace/pixel-history-report.json`
records the six coordinates, before/after RGB and stage bindings.
An earlier candidate list required a three-index mesh and
excluded this writer. Start from changes to the target pixel
when permutations can use different mesh topology.
Local `flake-textures.json` in the same directory records
both draw keys and all mip hashes.

Replay E13266 with `capture_rain_billboards.py` to export
the 260 six-index quads. All have PostVS records. At the
native 1280×720 viewport, 166 have their projected centers
on screen and four positive clip-W values. Their median
axis-aligned extent is 2.02×2.01 px. This is a geometry
measure before depth testing, alpha testing and bloom.

For an independent diagnostic, bake the JP base and update
with `bake --only effects` in a separate asset directory.
Run the 142924 camera at 09:05, `bluesky`, and moisture 60.
Keep the registered cloud projector and the same FieldHaze
and YFog settings in both arms. On the treatment arm, set
`BOTW_AUTHORED_EFFECT_PROBE` to a placement-only fixture for
`GameResident/Test_Env_Snow` at the registered player-source
position, identity rotation, and 120 warmup ticks.
No sampled particle geometry enters the viewer.

The two off runs reproduce each other pixel for pixel.
On the environment mask, adding the live set changes
4,272 pixels by over five mean absolute RGB8 codes and
raises reference MAE from 5.759 to 5.838. The region
`[610,968) × [205,363)` goes from 4.024 to 4.106.
This prototype confirms live playback at fixed weather.
The treatment also changes a broad sky area, so the final
image difference cannot be interpreted as a flake mask.
Compare the billboard positions, linear HDR before and
after the draw, and downstream bloom separately before
implementing automatic activation. The local runs are
`snow142924-windblown-ab/off-1`, `on`, and `off-2`.

The on-arm capture E15521 samples the byte-identical BC4
mip and submits 3,072 indices to a 1280×720 RGBA16F target.
Of its 512 quad slots, 280 have a projected nonzero-area
quad fully inside the viewport. Exclude the viewer's
inactive vertex sentinel `(0,0,2,1)`. Native E13266 has
166 under the same visibility checks. At clip W in
[5,10), native and viewer median width/height ratios
are 1.001 and 0.587 (37 and 223 quads). At [10,20) they
are 0.999 and 0.765 (119 and 46 quads). The within-bin
depth and position distributions can still differ.

Read the previous actual viewer draw E15516, then E15521.
Replace the E15521 fragment Shader with a discard variant.
The prior HDR bytes stay identical through replacement.
The E15521 output changes, and removing the replacement
restores both readbacks byte for byte. Reading E15520
without checking the action boundary produced a false
zero delta.

For the native versus viewer draw, respectively, the
linear HDR pixel support is 214 versus 740 pixels.
The 90th percentile of the maximum absolute RGB channel
delta on that support is 13.518 versus 2.865. The
per-channel sums are (741.63, 806.77, 909.81) versus
(561.84, 772.38, 964.93). The broader viewer coverage
and smaller individual contributions persist even
though their integrated blue deltas are close. Use
the recorded draw data to inspect coverage, material
alpha and billboard basis separately. Local evidence
includes `viewer-dropout/dropout.json` and
`matched-depth-billboard-aspect.json`.

In a CPU projection control, divide each quad's clip XY
by its mean clip W. Reusing the measured camera and the
same eligible quads holds the perspective denominator
constant within each quad. Viewer median aspect moves
from 0.587 to 0.599 in [5,10) and stays at 0.765 in
[10,20). The large shape difference survives. Inspect
pre-projection size and basis for a matched sample.
Local `fixed-w-aspect.json` records all bins.

The live and native draws both have equal base X and Y
particle scales and zero X/Y rotation inputs. The live
size track has equal X and Y components at all three
keys. Its Shader applies a velocity-dependent vertex
offset when static byte offset `0x5f0` is nonzero.
Map the original GX2 program's uniform reads using
`cemu_uniform_map.py --stage VS --flat-order`. It matches
139 references through 146 ALU groups with channel-level
agreement. The original program does not read static
bank 7 index 95, which holds the `0x5f0` coefficient.
The live buffer has 1 there.

Remove only that offset expression from the viewer
vertex Shader at E15521. Require bit-exact geometry and
HDR on a GLSL round trip, bit-exact HDR after restoring
the original Shader, and an unchanged E15516 image
before the test draw. All these checks pass.

| E15521 measure | Original viewer | Velocity stretch removed |
| --- | ---: | ---: |
| On-screen quads | 280 | 280 |
| Median width × height, px | 3.58 × 5.82 | 2.86 × 2.88 |
| Median aspect, clip W [5,10) | 0.587 | 1.000 |
| Median aspect, clip W [10,20) | 0.765 | 1.001 |
| Pixels changed in the HDR draw | 740 | 433 |
| P90 maximum channel delta, linear HDR | 2.865 | 2.557 |

The geometry approaches the original shape while the
brightness distribution stays below the native draw.
Zero this coefficient in the upload for the verified
full VS SHA-1 only. Keep the authored asset and other
programs' static buffers intact. Local evidence is
`viewer-stretch-ab/checks.json` and `scores.json`.

On positive-W, nondegenerate quads fully inside the
screen, compare the captured vertex factor with
`saturate(clipW - 5)`. Native E13266 (Sem4.x) has 664
samples, with maximum absolute residual 0.00032.
Viewer E15521 (`factors.x`) has 1,120 samples and
zero residual. The viewer has 128 vertices in clip-W
[5,6) while the native draw has four. The different
near-fade distribution follows different depth
populations. It gives no evidence for changing the
fade formula in this comparison. Static bank 7 row 93
has a far interval in z/w unused by this native program;
no valid quad in the sampled cohort reaches that interval.

The fragment soft-depth ablation keeps the hardware depth
test, texture, vertex outputs, blend state and alpha test.
In native E13266 replace only the clamped soft-depth
operand with 1 in SPIR-V. The GLSL recompilation did not
reproduce the original attachment, so use the original
SPIR-V as the bit-exact replacement control. Native stays
byte-identical after bypass. In the captured viewer E15521
fragment shader, the GLSL round trip is byte-exact and
bypassing soft depth changes 57 pixels. The count of
affected pixels is 740 → 741 and the P90 maximum-channel HDR
delta rises from 2.865 to 3.129. Native stays at 214 pixels
and P90 13.518. These two replay captures use different
authored particle realizations, and E15521 precedes the
velocity-stretch correction. The ablation bounds the
effect in each captured draw and preserves the conclusion
that it cannot explain most of the brightness tail gap.
Local `fragment-soft-control/scores.json` and separate
round-trip and restore reports document the test.

Independent fixed-camera renders with the upload change
reproduce the original viewer's day effect-off control
and the registered snow-night image byte for byte.
The daytime authored-rate environment RGB8 MAE moves
from 5.838 to 5.834. The separate half-rate diagnostic
moves from 5.702 to 5.832. Keep the geometry correction
and treat the rate as an unverified input. No arm
passes the pair. Local `fixed-stretch-controls/scores.json`
records the whole image and speck-region results.

In the authored-effect fixture supply `emission_rate: 0.5`
to halve emission for this diagnostic. Keep the authored
alpha and lifetime. The absent fields `emission_rate`,
`alpha` and `life_scale` initialize to 1. The earlier
off and authored screenshots each reproduce pixel
for pixel with the new executable.

| 142924 arm | Environment RGB8 MAE | Speck-field RGB8 MAE | Environment pixels with draw-on display delta >5 RGB8 codes |
| --- | ---: | ---: | ---: |
| Off | 5.759 | 4.024 | 0 |
| Authored rate | 5.838 | 4.106 | 4,272 |
| Half authored rate | 5.702 | 4.052 | 4,065 |

The reduced rate improves the environment score while
retaining a slightly larger error in the speck field
than the off arm. The half-rate test is a sensitivity
control. Use measured ELink state before picking the
runtime rate. Local reproduction is
`snow142924-windblown-ab/run-emission-control.ps1`
and `emission-controls/scores.json`.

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

The Wii U EU v208 CPU trace identifies a source for that phase:
SkyMgr constructor/reset paths `FUN_0364f620` and `FUN_0364f324`
draw both offsets from `sead::GlobalRandom`. EnvMgr writes the
current offsets into the projector each frame. See the
[cloud-shadow CPU trace](wiiu-render-cpu.md#cloud-shadows-the-projection-shadow-cloudshadowonoff--proj_shadow_off) and
[SkyMgr random state](wiiu-sky-resources.md). The JP v208 captures
above support within-run persistence and drift. Capture ID and
environment assets do not specify the shared RNG state at reset,
so register the observed phase for fixed-frame comparisons and
report it as an input. Whether the phase is reset at a specific
stage transition still needs a before/after capture.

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
referenced vertex. The 75 draws use contiguous prefixes of
either a Morton bin or the unsorted template. E5158 uses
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

#### DrawCross and DrawTurf at the exact snow-day clock

For 142924, hold `--time 09:06:03.814`, all three live shadow
projections and the composed atmosphere fixed. Export DrawCross
with the same snow exporter and DrawTurf with the verified range
fixture. The fixtures supply draw-state parameters. The renderer
generates the two layers from its own templates, assets and terrain.

| Near-ground layer | Full RGB8 MAE | Foreground RGB8 MAE | After a 2 px box blur | After a 6 px box blur |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 8.4877 | 7.2970 | 5.6738 | 4.8817 |
| DrawCross | 8.7752 | 7.4748 | 5.6608 | 4.8021 |
| DrawTurf | 8.4918 | 8.0327 | 4.2534 | 2.5046 |
| DrawCross and DrawTurf | 8.7418 | 8.1920 | 4.2881 | 2.4643 |

All foreground scores use x=[140,545), y=[470,685).
Measure the blurred columns by applying the same square box
filter to both RGB8 crops before taking the mean absolute
difference. The unfiltered score responds to individual blade
positions. The blurred score is a coarse comparison of coverage
and brightness, and the side-by-side crop shows that DrawTurf
restores the visible snow-white blades. DrawCross mostly adds a
few warmer fragments and has a smaller effect in this region.
Track the morphological improvement alongside the pixel error.
Prioritize the 3 m DrawTurf grid and summary over the 10 m
DrawCross tint for this foreground.

[Snow-day vegetation layer comparison](../../captures/research-figures/snow-day-ground-layer-factorial.png).
The local reproducible runner is `render-snow-ground-layers.ps1`
and the score JSON is `snow-ground-layers/layer-scores-142924.json`.

#### Snow-night right slope material attribution

In 133790, compare x=[1120,1280), y=[90,270) at the registered
camera. The independent renderer shows diagonal brightness bands.
The latest registered image has 9.826 RGB8 MAE here and 6.636
over the full frame. The local switch tests retain the same turf
draw-state fixture and independent geometry.

| Independent renderer arm | Slope RGB8 MAE | Full RGB8 MAE |
| --- | ---: | ---: |
| Registered reference | 9.826 | 6.636 |
| CubeTerrainAnalyzer disabled | 5.685 | 11.751 |
| Near height clipmap disabled | 9.749 | 6.855 |
| Reduced FieldHaze disabled | 9.826 | 6.640 |
| Direction-derived clock 04:01:31.879 | 10.400 | 6.779 |
| Object shared Pre-Shading disabled | 9.883 | 6.734 |

The analyzer changes the slope's color but leaves the hard bands.
Switching off shared Pre-Shading changes this crop by 0.098 RGB8
MAE against the registered reference. The ReducedBuffer haze switch
leaves all 28,800 pixels unchanged.

The retained viewer RDC crop is within 0.00016 RGB8 MAE of the
no-analyzer screenshot. Its full prepass depths and the native D32
decode to the same 30.6–38.5 m interdecile range, with median relative
depth error 4.62e−6 and P90 1.19e−5. All visible native pixels have
full class 4. The independent geometry G-buffer is clear in this
crop, while its tagged normal prepass leads to internal half class 5.
Read the latter at viewer Expand E15745 and Pre-Shading E15846,
after the class-5 draws. The class-4 events just before each of these
leave the object buffers clear in the crop. Its final forward material
appears after the terrain-only Scene Compose E15871.

Native normal RT3 has substantial high-frequency variation across the
entire patch. The viewer's prepass normal bound at E15846 has the
smooth gradients of the model surface. The opaque `tma`/`tmc` family
in `uking_mat` uses `texture_array_index0` to select its albedo layer
and `texture_array_index1` to select the `MaterialCmb` normal/gloss
layer. The previous renderer consumed only the first array for that
family. This observation motivates the separate normal/gloss binding
and preserves the shader path and color changes as separate questions.

The normal/gloss-only A/B is available as
`BOTW_TERRAIN_OBJECT_NORMAL_GLOSS=1`. A targeted bake produced 67
model units and 204 `tmc` materials. The experimental overlay copies
only the authored normal-layer index into each original model's
metadata and preserves the original binary geometry. It uses the
existing `MaterialCmb` KTX2 mips. The current prepass and forward
material can read the same texture with its blue gloss channel.

| Frame | Comparison | Prior binding | Single normal/gloss layer |
| --- | --- | ---: | ---: |
| 133790 | Right slope RGB8 MAE | 9.826 | 10.577 |
| 133790 | Full RGB8 MAE | 6.636 | 6.733 |
| 142924 | Right slope RGB8 MAE | 4.183 | 4.852 |
| 142924 | Full RGB8 MAE | 8.492 | 8.607 |

The original stripes persist. The runtime switch stays off by default.
The authored index is retained in new bakes. Older model metadata and
assets without the normal array continue to use their previous path.
[`MaterialCmb` single-layer A/B](../../captures/research-figures/snow-rock-materialcmb-ab.png).

Three rays through the visible region locate two opaque shapes of
`FldObj_CliffSnowWall_D_20`. The baked LOD0 intersections agree with
the renderer D32 to 0.175–0.383 mm. The Wii U FMAT has two paired albedo
and normal/gloss lookups. Slots 0/1 use UV0 at layer 46 or 52. Slots
2/3 use UV1 and layer 52. Its albedo and gloss combiners select type 4
with channel 41, and the normal blend uses the same channel. Both
meshes have an authored `_c0.a` range of [0,1] and independent second
tangent/binormal attributes. The prior bake stripped UV1 and `_c0`
for this family. In an independent CPU sample of 113 depth-registered
snow-night pixels, linear `mix(secondary, primary, vertexAlpha)`
predicts native RT1 to 4.08 RGB8 MAE with fixed mip-0/1 controls.
The best single-layer and inverse-weight estimates score 15.01 and
15.73. The fixed mips and approximate CPU BC1 decode leave a
sampler residual. Trace the normal, tangent and gloss weights before
treating this as a full material reconstruction. The local point tests
are `local-rock-ray-points.json` and `rock-dual-layer-albedo-cpu.json`.

##### Dual terrain-array material in the independent renderer

The targeted model bake preserves UV1 and vertex alpha for the
matched opaque FMAT recipe. It records the albedo and normal/gloss
layer numbers independently. Positions, normals, primary tangents,
UV0 and the index arrays match byte-for-byte on all 54 replaced
models. The overlay adds the secondary UV and alpha inputs for 89
materials and reuses the existing KTX2 arrays and their mips.

At the same 113 sample sites, reconstructing both tangent-space
normals and blending them after the Z reconstruction gives 0.69°
median angular error with the renderer's existing tangent basis.
The single-layer CPU model gives 11.79°. Blending separately in
the two authored tangent frames gives 0.68° median, and mixing RG
before reconstructing Z gives 1.02°. These mip-0 controls support
the two-sample normal path. CPU bilinear filtering leaves a 7.47°
P90 in the selected runtime model. Keep the native TBN order and
per-fragment mip choice in the follow-up.

All rows below come from a single Vulkan release build and the same
rebaked model overlay. Only the material switches change. Fixed
cameras, the earlier cloud and effect controls, live snow-day
cascade projection and independent grass geometry remain in place.

| Frame | Material switches | Right slope RGB8 MAE | Full RGB8 MAE |
| --- | --- | ---: | ---: |
| 133790 | Both off | 9.826 | 6.636 |
| 133790 | Dual albedo | 6.969 | 6.504 |
| 133790 | Dual albedo and dual normal/gloss | 7.476 | 6.581 |
| 142924 | Both off | 4.183 | 8.492 |
| 142924 | Dual albedo | 3.219 | 8.140 |
| 142924 | Dual albedo and dual normal/gloss | 3.345 | 8.189 |

`BOTW_TERRAIN_OBJECT_BLEND=1` removes the large hard diagonals
through the middle of the right slope. A separate upper strip remains.
The daylight mountain crop improves from 8.556 to 6.114 RGB8 MAE.
At night the matching mountain crop increases from 5.525 to 6.442.
Keep the albedo control opt-in pending the cross-scene material audit.
Adding `BOTW_TERRAIN_OBJECT_NORMAL_GLOSS=1` recovers the two-layer
normal input but increases displayed error relative to dual albedo
alone on both frames. Use the normal switch for buffer diagnostics.
The independent object path still shades forward after the class-5
prepass whereas the original uses the full field G-buffer.

[Day/night dual-layer comparison](../../captures/research-figures/snow-rock-two-material-layers.png).

On the Intel transfer bake, retest only `BOTW_TERRAIN_OBJECT_BLEND=1`
with the same fixed camera, precise daytime clock, YFog and FieldHaze.
Leave the normal/gloss experiment disabled. The two-layer albedo
reduces environment RGB8 MAE from 4.934 to 4.394 at night and from
6.364 to 5.788 by day. The right-slope crop x=[1120,1280), y=[90,270)
improves from 7.586 to 4.002 and from 4.051 to 3.465. The foreground
x=[864,930), y=[672,720) remains at 10.443 and 16.316. The two-layer
material uses the bake's vertex colors and UV1, with the color-space
conventions documented in the [glTF 2.0 specification](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html#reference-material-pbrmetallicroughness).

Local reproduction: `render-snow-rock-material-blend.ps1`,
`score-rock-material-array-ab.py`, `snow-rock-full-material/`, and
`worker-cliff-normal-verify/report-bevy-basis.json`.

[Slope suppression tests](../../captures/research-figures/snow-night-right-slope-controls.png) ·
[Stage and depth readback](../../captures/research-figures/snow-night-right-slope-stages.png) ·
[Normal prepass comparison](../../captures/research-figures/snow-night-slope-normal-check.png) ·
[Original object variants](wiiu-field-shading.md).

##### Right-slope ownership from the original draw

At `[800,960) × [360,450)`, both snow-scene frames have 4,103 pixels
with native class 4 and a zero class in the viewer's independent field
G-buffer. Of these, 4,058 match camera-axis depth within 2 cm.
A zero raw RT0 can become class 5 after reading Bevy's normal
prepass. Class 5 contributes to Expand and Pre-Shading. The full HDR
Compose handles class 4, and the viewer lights class 5 objects in its
forward material.

In day frame 142924, native E3662 is the last depth writer at three
of five tracked sites. Compare attachment bytes before and after the
draw. An indirect draw's parent action can already include the draw
in the replay prefix, so `eventId − 1` needs verification.
The native 16-bit indices, viewer E11381 32-bit indices and the baked
LOD0 primitive indices are identical after decoding all 2,691 values.
The unique matching primitive among 838 baked GLBs is
`FldObj_CliffSnowLargeWall_D_02`, mesh 1, material
`Mt_Rock_LargeCliff_A_Bld02`. The raw depth is within 0.35 mm at four
class-mismatch sites. The other sites have different depth owners.

The observed native PS4 and PS5 array slice zero hashes match
`terrain/albedo.ktx2` and `terrain/normals.ktx2` mip 0 slice zero,
BC1 sRGB 1024² and BC1 UNORM 512² respectively. The viewer's PS
albedo hash matches baked albedo slice 52. The array slice a debugger
exports by default and the slice addressed by the shader can differ.
The baked primitive selects 52 for the primary pair and 46 for the
secondary pair.

E3662 samples both the albedo and normal/gloss arrays twice, at the
two UV pairs. The varyings provide the first-layer weight and the
albedo multiplier. It reconstructs each tangent-space normal's Z
before blending and transforms it through TBN. RT0.r is `4/255`,
RT1.a is zero, and RT3.a is `(4 * floor(63.75 * gloss) + 1) / 255`.
The opaque shader has no alpha discard. See the local ancestry,
compressed texture hashes and index readbacks in
`snow-fg-current/class-ownership-before-draw.json` and
`snow-fg-current/owner-geometry-scan.json`.

The Snow day foreground additionally contains a separate 6,519-index
`Mt_Cliff2` primitive and `Mt_Tree_Trunk` receivers. In the independent
Intel Vulkan renderer, `BOTW_OBJECT_FORWARD_PROBE` exports their linear
albedo or pre-haze lit RGB through the existing HDR screenshot readback.
Stock reproduces the previously captured image byte for byte. Both
diagnostic arms preserve D32, G-buffer, alpha and reduced haze exactly.
Across 13 rays per group, viewer albedo minus native E10403 RT1 averages
(+7.31,+7.62,+7.62) sRGB8 codes for the cliff and (+0.69,+0.77,+1.31)
for the trunk. The live uncertainty in the native forward haze remains
separate from these material measurements. See the live forward probe
procedure in [HANDOFF.md](../../HANDOFF.md#snow-day-live-forward-albedo-and-pre-haze-rgb).

For the 6,519-index `Mt_Cliff2` primitive, frame 142924 command chunk
11028 matches all 13 registered cliff depths. Its captured UVs match
the bake, and its fragment shader multiplies the blended albedo by
the red vertex-color component. Restoring the captured tint in the
CPU material control reduces native RT1 error from 7.69 to 0.97 sRGB8
MAE with the same baked texture and filtering. Using the captured
texture mips and nearest mip selection gives 0.33 sRGB8 MAE. See the
[native tint receipt procedure](../../HANDOFF.md#snow-day-native-cliff-vertex-tint).


The instrumented renderer moved this complete opaque dual-layer family
into RT0/RT1/RT3, then suppressed the corresponding forward draws
for views with prepared HDR Compose. Its separate G-buffer vertex
path initially used fixed-function D32 `Equal`. In the daylight
capture, it filled only 285 of the 4,058 registered cohort pixels.
The visible black triangles appeared wherever the G-buffer rejected
fragments while the viewer suppressed the whole mesh's forward draw.

A second implementation checked the copied prepass depth per fragment
with an approximately 2 mm camera-axis tolerance. It depends on the
registered perspective projection. The matched primitive wrote class 4
at three traced positions in E11957, and the full G-buffer covered
3,997 of the 4,058 cohort pixels. Narrow gaps remained at some edges.
This experiment duplicated mesh submission and disabled Bevy automatic
batching for the selected meshes. Its GPU frame cost was not measured.

| Displayed RGB8 MAE, sampled-depth experiment | Forward | Class-4 route |
| --- | ---: | ---: |
| 133790, registered right-slope cohort | 7.859 | 8.093 |
| 142924, registered right-slope cohort | 5.610 | 6.256 |
| 133790, whole image | 5.883 | 5.898 |
| 142924, whole image | 7.924 | 8.022 |

Both arms in this last table use the same executable, dual albedo and
normal/gloss arrays, YFog profile and packed cube filtering. The
fixed-function `Equal` trial raised the daylight cohort from 5.500 to
120.143 RGB8 MAE. The experiment retains the forward route. The
ownership result helps locate genuine material differences, while
this route by itself gives no visual improvement in these two frames.

[Day and night depth-route comparison](../../captures/research-figures/snow-slope-class4-depth-routing.png).
The local `snow-object-deferred-ab-v3` directory keeps the same-build
score, per-arm screenshots and archived code patch. The
`snow-object-deferred-trace-v2` and `-v3` directories keep direct
attachment reads, shader identifiers and matching index evidence.

##### Paired right-slope YFog control

Apply `BOTW_EXPERIMENT_HEIGHT_FOG_YFOG=rgba-range` to the current
dual-albedo and foliage Expand comparison. Keep the measured moisture,
fixed camera, terrain clipmap and wind/precipitation controls in both
frames. This uses the authored YFog profile and interval described in
the [height-fog controls](#snow-night-global-fog-and-height-fog-controls).

| Displayed RGB8 MAE | 133790 before → after | 142924 before → after |
| --- | ---: | ---: |
| Right slope `[1120,1280) × [90,270)` | 6.969 → 4.084 | 3.227 → 2.313 |
| Upper half `[1120,1280) × [90,180)` | 7.408 → 5.490 | 3.357 → 2.939 |
| Full frame | 6.504 → 6.172 | 8.125 → 8.041 |

At native E13247 and viewer E16973, before late atmosphere,
the stock renderer's median signed RGB difference in the slope
is `(+0.00305, +0.00800, +0.01563)` in decoded linear HDR.
With YFog it is `(−0.00049, +0.00110, +0.00903)`.
The blue difference grows slightly by the native display input E14172,
where the late native pass darkens the region. At viewer E16974 the HDR
changes by only 0.0000065 RGB MAE across the crop, and the tracked
pixel `(1215,108)` is unchanged. The blue excess is already present
before that pass.

The bright angular strip at the top is visible in both conditions.
The dual normal/gloss arm without YFog raises upper-strip MAE on
both frames, from 7.408 to 8.168 at night and 3.349 to 3.469 by day.
The residual still needs matched coverage, material and pre-late
lighting checks. The YFog opt-in stays scoped to this comparison.
The [six-frame holdout](#snow-night-global-fog-and-height-fog-controls)
records the existing Tarrey day regression.
[Local day/night comparison](../../captures/research-figures/snow-day-night-authored-yfog-pair.png).

##### Isolated snow-night ambient residual

E13238 is the actual native writer at the four tracked receivers.
It binds the same fragment SPIR-V as clear hillside E15039
(SHA-256 prefix `5640d0629fd8add8`). An initial E13247 shader
perturbation passed stock round-trip and restore but changed none
of the slope pixels. Reading attachment bytes at each writer
around the two full-screen draws establishes that E13238 owns
the crop.

Suppress PS10 layer 0, layer 1, PS8 reflection and PS13 fog RGB
separately and preserve Shadow.z. Independent renderer E16418 uses
the dual-layer forward material. A tagged replacement, read at
the E16973 opaque boundary, confirms its ownership on 28,683 of
the 28,800 slope pixels. Both replacements pass byte-exact stock
round-trip and restore. Compare the YFog arm on the 14,229 upper
pixels with that ownership and less than 5 mm depth difference.
The depth cohort uses the earlier registered D32 exports.

| Contribution | Median viewer minus native blue (linear HDR) |
| --- | ---: |
| Complete opaque HDR | +0.01324 |
| Ambient lighting after albedo and transmittance | +0.01117 |
| Environment reflection | +0.00146 |
| Fog RGB | +0.00055 |

Each row is a per-pixel difference followed by a median. Native
readback uses packed `R11G11B10_FLOAT`, so small lobes include
quantization. Direct light and the PS10 layer-1 substitutions have
zero median effect over this crop. At pixel `(1269,127)` the
linear ambient blue difference is +0.04724 against +0.04822
in total, and the albedo blue difference is −0.00037.

Native Pre-Shading E11964 binds PS7, the 64² environment
cubemap with four mips, and VS0, the 12×1 LightAnalyzer.
The 160×90 PS15 green channel is zero throughout the frame.
It gates the environment tint factor, so that factor is neutral
in this test. Compare the directional cube sample, analyzer
scale, normal, AO and the upsampled weights independently before
changing the runtime ambient formula.

All 28,683 tagged viewer pixels use the shared Pre-Shading result.
As a direction control, use the viewer's world-space normals
to sample both cubes with the native ray mapping `(x,y,-z)`.
For the native CPU bilinear sample, keep 12,258 upper-crop
directions whose complete footprints are inside a face. Median
`B−G` is −0.02695 in native PS7 mip 3 and −0.00073 in the
viewer shader sample. The dominant face is −Z (11,182 samples).

In viewer Pre-Shading E15858, substitute the native mip-3
texels for the directional cube sample only, the native analyzer
texels 1–3 only, and then both. Keep viewer surfaces, normals,
AO, visibility, and reconstruction fixed. The replay samples
the supplied native mip with clamped per-face bilinear filtering.
The bitwise round-trip and restore controls pass. Results below
use the same 14,229 upper-crop pixels as the preceding table.

| E16973 replacement | Linear HDR MAE R / G / B | Median blue error |
| --- | ---: | ---: |
| None | 0.00446 / 0.00608 / 0.01730 | +0.01324 |
| Directional cube only | 0.00606 / 0.00735 / 0.00461 | −0.00171 |
| LightAnalyzer only | 0.00587 / 0.00956 / 0.02209 | +0.01685 |
| Directional cube and LightAnalyzer | 0.00395 / 0.00470 / 0.00402 | +0.00122 |

The combined control reduces blue MAE by 76.8% in this cohort.
It identifies the directional cubemap as the primary input
difference. The LightAnalyzer values help once the two inputs
are paired. This comparison uses captured inputs. To reproduce
the effect independently, trace the raw −Z producer and
the published history and mip filter. Local results are in
`snow-night-slope-yfog-capture/ambient-source-factorial.json`.
[Local directional cube and analyzer comparison](../../captures/research-figures/snow-night-ambient-source-controls.png).

The native 133790 geometry attachment `tex_3ce3d800_fmt0816`
writes face 3 (−Y) at 186 events ending at E988. Its −Z face
and the published −Z face are unchanged during this interval.
At the 12,258 common directions, solid-angle box reduction
of the native raw or published mip 0 gives median B−G of
−0.00197 or −0.00452. The actual published mip 3 gives −0.02695.
The mip-0 controls leave most of the chromatic difference.
Use the actual directional filter and its history to explain
the remaining difference in the bound mip 3.

The measured [native-shaped angular filter](wiiu-deferred-shading.md#live-filter-targets-and-terrain-binding)
also runs offline from the independent renderer's six live raw
faces. Reduce the 256² input to 64² and apply 2/3/6 four-tap
passes for 32²/16²/8². In the same YFog replay with unchanged
analyzer parameters, the synthesized 8² bank gives blue HDR
MAE 0.01428, compared with stock 0.01730 and native mip-3
substitution 0.00461. This controls for raw face content. It
reproduces part of the gain and leaves most of the difference
for face shading and history. The PS7 mip-0 readback at E11964
is byte-identical to the earlier published resource on all faces.

The live `--native-cubemap-filter` arm and the Bevy-based
`--temporal-cubemap` arm use the same registered snow cameras,
dual albedo, YFog range and foliage Expand. Runtime feedback
allows the published cube to affect subsequent raw face draws
in both arms. The earlier captured-raw replay isolates the filter.

| Displayed RGB8 MAE | 133790 Bevy → angular | 142924 Bevy → angular |
| --- | ---: | ---: |
| Upper slope | 5.655 → 3.996 | 2.935 → 2.973 |
| Whole right slope | 4.163 → 3.059 | 2.310 → 2.306 |
| Full frame | 6.166 → 6.167 | 8.041 → 8.123 |

This opt-in control improves the broad night slope and has
mixed effects by day. The two regimes still have remaining
visible differences. [Local runtime A/B](../../captures/research-figures/snow-day-night-live-angular-filter.png).

In consecutive snow captures, the raw −Z face (world +Z) is
drawn at 133792 E274–E951 from the same cube origin as the
133790 downward face. The raw mean is
`(0.19183,0.22613,0.22511)`; the registered live viewer raw
mean is `(0.19504,0.23187,0.23253)`. The native raw
values at 133790 and 133792 differ by at most 0.00066
mean absolute linear error per channel. This is a face-mean
comparison. For the remaining direction-specific mismatch,
compare the actual published input on this short capture
sequence against the source and history at every mip.

##### Snow Pre-Shading inputs and LightAnalyzer reduction

Snow-night E11964 and snow-day E11337 use the same native PS112.
Read the resources at those events. The earlier padded Expand image
records a separate point in the frame. PS14 consumes a 640×360
`RGBA8_UNORM` copy at E11944/E11317 after additional writes to the
640×368 attachment. PS15 green is zero throughout both captures,
so the interior tint factor remains neutral.

The final Expand writers E11936/E11309 run as fullscreen draws
with blending disabled and only the blue write bit enabled.
They sample the 320×180 `R8_UNORM` texture
`tex_f5593000_fmt0001` with linear upsampling and square the result
before storing it. A CPU reconstruction at the output pixel centers
matches the full active 640×360 blue channel within one UNORM8
code, with mean errors of 0.02849 and 0.02887 codes. R, G and A
remain byte-identical. The subsequent copy preserves all four
channels in the active 360 rows, and the previous same-resource
writers E11895/E11268 update G, B and A with the three-tap filter.

The quarter texture is generated from the early half-resolution
Expand.B in the same frame. Follow the actual consumer resources
through each padded-to-active copy. The horizontal filter first
writes all four channels. E11881/E11254 bind the same target next,
with its bytes unchanged. The next vertical pass writes G/B/A
while keeping the original red channel. Both half-resolution
filters use normalized weights `(6, 5, 6) / 17` at offsets
`(-1.3636, 0, +1.3636)` active source texels, with linear clamp.

| Operation on AO | 133790 night | 142924 day | Output |
| --- | ---: | ---: | --- |
| Horizontal three-tap | E11878 | E11251 | 640×360 RGBA8 active region |
| Vertical three-tap | E11895 | E11268 | Expand.B in 640×360 active region |
| Bilinear downsample | E11906 | E11279 | 320×180 R8 active region |
| Horizontal two-tap | E11915 | E11288 | 320×180 R8 active region |
| Vertical two-tap | E11925 | E11298 | 320×180 R8 active region |
| Bilinear upsample and square | E11936 | E11309 | Expand.B in 640×360 active region |

The quarter horizontal and vertical passes take two equal-weight
linear samples at ±0.5 quarter texels, with offsets derived from
the reciprocal half-resolution dimensions. Independently apply
each pass to its real sampled input and quantize the result.
Across all active blue or R8 pixels, each reconstruction is within
one 8-bit code on both frames. Mean error across the individual
passes ranges from approximately 0.005 to 0.0575 codes. These
are per-stage controls using the sampled inputs at each draw.

Replay each original with only its final blue-channel writer
disabled. Stock shader round-trip and restore match both
Pre-Shading Diffuse and the presented buffer byte for byte.
The saved stock screenshots also match the registered native
references. The values below measure the change caused by
skipping that one draw in native replay.

| Display region | Night change (RGB8 MAE) | Day change (RGB8 MAE) |
| --- | ---: | ---: |
| Full frame | 0.724 | 0.157 |
| Near ground `[320,480) × [450,630)` | 3.007 | 0.470 |
| Lower left `[120,760) × [460,700)` | 1.974 | 0.362 |
| Right slope `[1120,1280) × [90,270)` | 0.022 | 0.013 |

The night crop shows the strongest broad response. These values
measure native sensitivity to one late AO draw. Viewer improvement
depends on its independently generated depth and the full AO
filtering chain.
[Local native presentation ablation](../../captures/research-figures/snow-native-final-ao-impact.png).

Instrument PS112 to export the sampled cubemap radiance, AO and
shadow openness, retaining the same fragment inputs and the original
render target format. Stock shader round-trip and restore reproduce
the saved Diffuse attachment byte for byte. After applying the
diagnostic target's R11 truncation, the measured AO equals the
same-index PS14 blue texel at all 7,200 positions in each crop.
Check ground class 4
with terrain bit 1 over the full-resolution rectangle
`[320,480) × [450,630)` at the corresponding half-resolution pixels.
The cubemap direction codes match those reconstructed from the
top-left G-buffer normal `(2x, 2y)` at every selected pixel. With the
native PS112 constants these directions are
`(dot(N, row8), dot(N, row5), -dot(N, row6))`. The samples use the
+Y face of the published 8×8 mip. CPU bilinear sampling and packed
truncation give approximately 0.00013 mean absolute RGB error
against the diagnostic readback.

| Native frame | Ground samples | Earlier to consumed Expand.B MAE (UNORM8 codes) | Diffuse RGB MAE with earlier AO (linear) | Diffuse RGB MAE with sampled AO (linear) |
| --- | ---: | ---: | --- | --- |
| 133790 night | 4,893 | 65.81 | 0.05412 / 0.07423 / 0.06546 | 0.00076 / 0.00131 / 0.00322 |
| 142924 day | 4,790 | 63.22 | 0.05129 / 0.08056 / 0.08445 | 0.00061 / 0.00164 / 0.00261 |

Both Diffuse columns keep the native sampled cube, shadow openness
and LightAnalyzer coefficients. Only the AO source changes. The
far hemisphere blend is zero on this cohort. These are native
shader reconstruction checks. The renderer needs its own equivalent
inputs before this result can predict a full-frame improvement.
[Local earlier and consumed AO comparison](../../captures/research-figures/snow-preshade-early-consumed-ao.png).

The 12×1 LightAnalyzer table read at VS0 comes from E11867/E11240.
The active 48 bytes of its output match VS0. Those draws read the
64² environment cube at PS0, a 1×1 `R11G11B10_FLOAT` mean at PS1
and a 2×2 `R16_FLOAT` exposure input at PS2. The PS1 writers
E11777/E11150 use the same fragment shader and sample the published
cube at LOD 3 in 14 directions. Six rays point along the axes and
eight along the cube diagonals. Each ray has weight `1/14`. Bilinear
face-center samples and three-face averages at the corners reproduce
all six recorded PS1 channel codes after packed truncation in these
captures. Apply `dot(rgb, (0.2989, 0.5866, 0.1144))` to the stored RGB.

| Frame | Native / viewer mean luminance (linear) | Native / viewer visibility exposure (0–1) | Native / viewer near-lobe scale |
| --- | --- | --- | --- |
| 133790 night | 0.17054 / 0.17494 | 0.002506 / 0.004204 | 3.6875 / 3.6372 |
| 142924 day | 0.60585 / 0.76870 | 0.643189 / 0.642090 | 1.21875 / 1.0261 |

Use the mean of the four PS2 texels for the native visibility
column. The viewer already uses the same 14-direction reduction,
with luminance retained in FP32. The 8² cubes independently
reproduce the two viewer luminance values within 0.00004. The
daytime gap is already present in the published cube, with a small
additional contribution from native mean quantization. The close
daytime exposure inputs direct the next comparison toward raw face
content and history. The absolute values here apply to this Wii U
JP v208 capture pair and current registered viewer build.

##### Live late AO filter in the independent renderer

`BOTW_FIELD_LATE_AO=1` runs the six-pass filter from the live
half-resolution Expand.B. Two half-resolution R8 intermediates
and two quarter-resolution R8 intermediates store the individual
8-bit results. LightAnalyzer reads the early red channel as before.
The final draw loads the existing Expand attachment and changes
only blue before Pre-Shading. The source sampler and destination
refer to separate textures. The disabled path allocates none of
these intermediates. At 1280×720, their unpadded footprint is
576,000 bytes. The six passes issue about 1.90 million bilinear
samples per frame at that resolution.

On Vulkan, captures of both snow states show all six passes with
the option enabled and zero when disabled. CPU reconstruction of
the actual inputs agrees with every stored value within one
UNORM8 code. Across passes, mean error ranges from 0.0040 to
0.0483 codes. The early and final red, green and alpha planes
are byte-identical in both captures.

Compare the same live capture with its final blue overwrite
enabled and skipped. The color shader round-trip and restore pass
byte for byte. Compare the saved display to the registered native
frame, minimizing the effect of unrelated simulation differences
between two runs.

| Display RGB8 MAE | 133790 early → filtered | 142924 early → filtered |
| --- | ---: | ---: |
| Full frame | 5.706 → 5.781 | 7.843 → 7.850 |
| Near ground `[320,480) × [450,630)` | 5.871 → 5.724 | 9.599 → 9.665 |
| Lower left `[120,760) × [460,700)` | 4.672 → 4.894 | 8.381 → 8.423 |
| Right slope `[1120,1280) × [90,270)` | 4.114 → 4.090 | 2.439 → 2.429 |

The snow-night patch improves slightly and both full-frame scores
increase. Keep the experiment opt-in. The filter now reproduces
the native transform on its own inputs. Remaining source differences
include the live G-buffer depth and early AO. Independent Vulkan
screenshot runs also produce mixed results. The same-capture
ablation makes their temporal drift visible in the snow slope colors.
[Local exact A/B sheet](../../captures/research-figures/snow-pair-live-late-ao-ab.png).

##### Snow-day probe origin and radiance

The native Field Expand constants in 142624 and 142924 give the
same reflection parallax center as 133790. Transform
`environment[31]` by rows `environment[43..45]` to get
`(-3677.65913, 252.10292, -2803.40287)` metres. The same calculation
matched the directly recovered 133790 geometry camera within 0.046 mm.
In 142924, E270/E276 read the persisted raw cube
`tex_3ce3d800_fmt0816` and publish to faces 4/5 of
`tex_3d1ee800_fmt0816`. The raw face camera draws are outside this
capture, so the day probe position is inferred from parallax.

Keep the registered main camera, 09:06:03.814 clock and both lighting
paths fixed. Move only the independent renderer's six probe cameras
by 6.718 m from the default main-view origin to the measured center.
Both captures use the same packed angular filter and read their
actual Pre-Shading inputs. The measured 14-ray luminance before
LightAnalyzer packing is as follows.

| Cubemap stage | Native | Viewer stock | Viewer at parallax center |
| --- | ---: | ---: | ---: |
| Raw | 0.72837 | 0.80335 | 0.82731 |
| Published 64² | 0.69496 | 0.76474 | 0.78668 |
| Published 8² | 0.61352 | 0.76866 | 0.77868 |

The viewer raw cube is 256². The 14 samples use the same six axes
and eight diagonals at each source resolution. They measure the
directions used in the reduction. Following the stored sources
through publication, the luminance gap grows from 0.075 to 0.155
with stock placement. The largest raw face-mean differences are on
faces 0, 4, 5, and 3. The corresponding images contain snow and
the color readbacks include partial sky. Compare depth and material
on a frame with a raw face write to attribute that difference.

The pinned run changes displayed full-frame RGB8 MAE from 7.872
to 7.957 codes and the upper slope from 2.328 to 2.553. The
near-ground crop goes from 9.621 to 9.572. Keep the default
probe placement for baseline runs. The persisted raw texture
represents one point in a longer history, so these three stages
cannot divide the measured gap exactly between shading, angular
filtering and history. At Pre-Shading the observed mean is 0.76870
for stock and 0.77869 pinned, with the same light visibility
exposure in both.
[Local raw and published cube comparison](../../captures/research-figures/snow-day-probe-origin-cubes.png).

The same raw texture in 142624 and 142924 has eight shader
reads (E270–E315) and no reported GPU write usage. Both frames
read earlier raw face contents. E270/E276 and E319–E339 write
the separate published resource. A source-stage diagnosis in
daylight needs a frame that includes a raw face write.

A same-capture intervention isolates only the LightAnalyzer mean
in the viewer's two field Pre-Shading draws (142924 E12367/E12368).
Replace the 1×1 texture's mean read with the native linear
luminance of 0.605849. It comes from native packed input RGB
(0.5390625, 0.6484375, 0.5625). Keep the captured directional
cube samples, light share, and existing intensity and exposure
multipliers. Stock, the unmodified GLSL round trip and restoration
match bitwise at the display target. The stock replay also exactly
matches the independently saved viewer screenshot.

| Display RGB8 MAE | Stock mean | Native mean only |
| --- | ---: | ---: |
| Full frame | 7.872 | 8.007 |
| Near ground `[320,480) × [450,630)` | 9.621 | 9.675 |
| Upper slope `[1120,1280) × [90,180)` | 2.328 | 2.994 |
| Right slope `[1120,1280) × [90,270)` | 1.856 | 2.300 |

The intervention moves 743,799 displayed pixels by a mean of
0.865 RGB8 codes across the full image. It darkens some areas
that already need more light. Keep the current runtime mean.
Treat directional radiance, its spatial sources and the
remaining Pre-Shading terms as separate controls.
[Local single-input ablation](../../captures/research-figures/snow-day-ambient-mean-only.png).

##### Paired snow control for packed cubemap precision

Native consecutive-frame readbacks establish
[per-pass truncation and the temporal recurrence](wiiu-deferred-shading.md#r11g11b10_float-storage-and-history).
The independent A/B compares the original FP16 angular experiment with
the same angular passes quantized after every stage and a packed
history attachment. The two controls use the same scene registration
and renderer options apart from the storage change.

| Displayed RGB8 MAE | 133790 Bevy / Angular FP16 / Angular packed | 142924 Bevy / Angular FP16 / Angular packed |
| --- | ---: | ---: |
| Upper slope `[1120,1280) × [90,180)` | 5.485 / 3.996 / 2.431 | 2.935 / 2.973 / 2.299 |
| Right slope `[1120,1280) × [90,270)` | 4.080 / 3.059 / 1.861 | 2.311 / 2.306 / 1.847 |
| Full frame | 6.171 / 6.167 / 6.043 | 8.042 / 8.123 / 7.933 |

The Bevy arm was rerendered for this comparison. Its night slope
differs by 0.083 RGB8 MAE from the earlier Bevy run, consistent
with a small change in temporal history. The packed arm saves
1.198 codes on the night slope and 0.459 by day against the original
angular filter. This control covers the registered snow pair.
[Local full-frame, crop and fixed-gain heatmaps](../../captures/research-figures/snow-day-night-packed-cube-history.png).

The clear/rain holdout repeats the two live publication modes at the
registered hillside camera with measured moisture, cloud state,
native cascade projection and vegetation wind.

| Displayed RGB8 MAE | 78333 Bevy → packed angular | 85916 Bevy → packed angular |
| --- | ---: | ---: |
| Full frame | 11.151 → 11.113 | 8.012 → 7.993 |
| Upper cliff `[0,160) × [210,270)` | 18.695 → 19.345 | 12.727 → 12.311 |
| Near ground `[480,800) × [540,630)` | 23.177 → 23.030 | 18.735 → 19.869 |

The full-frame changes are small and there are local regressions.
Keep the packed path opt-in while resolving the source-cube and
history state.
[Local hillside holdout comparison](../../captures/research-figures/hillside-clear-rain-packed-cubemap.png).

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

The two stationary three-frame sequences, rainy Hillside
85916–85918 and snowy night 133790–133792, preserve all four
channels of the consumer summary byte-for-byte within each
sequence. The camera eye is fixed. Each of the six frames
rasterizes four 16×16 rectangles. The three frames in each
sequence cover 3,072 distinct texels, all more than 40 m away
in Chebyshev distance from the camera's nearest wrapped copy.
Later draws switch their primary source to layer 6 mip 2,
with layer 5 mip 2 bound as the secondary. This identifies
which regions the current frames visit and confirms that
stationary views also receive partial updates. The central
64×64 m heights used by DrawCross are already present when
these sequences begin.

With the native frame numbers as scene names, run
[`compare_grass_summary_origins.py`](../../tools/research/compare_grass_summary_origins.py)
using `BOTW_SUMMARY_EXPORT_LIFETIME=1`. This mode requires only
RenderDoc and the captures. Then pass the output directory to
[`compare_summary_lifetime.py`](../../tools/research/compare_summary_lifetime.py)
to compare the buffer contents and adjacent writer footprints.
Frames 97432 and 100801 are 16.25 m apart and differ at 11,586
B texels, with 6,364 differing by more than one R16 code. These
captures are nonconsecutive, so the final byte difference cannot
assign those changes to the four draws in frame 100801.

The intervening consecutive sequence 97432–97434 supplies a
near-camera control. At 97432 there is no prior summary draw.
At 97433, after 0.100 m of movement, four update rectangles
cover 1,024 texels, with the nearest texel center 0.054 m
from the eye in wrapped X/Z Chebyshev distance. At 97434,
after another 0.050 m, the next four rectangles are disjoint
and the nearest center is 16.027 m away.

| Frame transition | Changed R | Changed G | Changed B | Changed A | Changes outside update bounds |
| --- | ---: | ---: | ---: | ---: | ---: |
| 97432 → 97433 | 712 | 664 | 0 | 583 | 0 |
| 97433 → 97434 | 821 | 823 | 0 | 522 | 0 |

The near-camera refresh changes normal channels and A while
preserving every height code. A near-camera update can revisit
existing heights. With `BOTW_SUMMARY_DEBUG_WRITERS=1`, 30 native
fragment traces on 97433 use layer 7 / mip 1 over a 62.5 m
primary source span. All 20 traces on 97434 use layer 7 / mip 2
over a 125 m span. Neither trace set enters the secondary
sampling branch. Recover the span from the slope of the local
UV within each rectangle, keeping pairs on the same side of a
wrap seam. Quantizing the shader-derived height agrees within
1.001 R16 codes in all 50 traces.

The shift from 62.5 m to 125 m comes with a different set of
update rectangles. The camera moves only another 0.050 m.
This is evidence for selecting the source per updated region,
and a counterexample to using the physical atlas layer index
alone as terrain LOD. The 16.25 m separation still lacks a
continuous history of the frames where the B codes changed.
Local reports are `summary-lifetime/motion/summary-lifetime-comparison.json`
and `summary-lifetime/motion/motion-near-writer-probes.json`.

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


#### Independent DrawCross baked source layout

Add `"summary_baked_layout": {"max_lod":7,"mip":1}` to a
DrawCross fixture to select a sample lattice from the local
bake. The LOD is a cap on available world tiles. The mip is
relative to the 256² baked tile. Each reduction applies
`(a + b + c + d + 2) // 4` to four raw R16 samples, then
the sampler filters at texel centers before quantizing the
1 m summary lattice. To isolate B, keep `summary_rgba16`
and `summary_use_baked_heights=true`. Omit the older
`summary_baked_height_texel_centers` option for this run.

The baked control has no resident atlas, so its mip value
does not label a native GPU subresource. At the tile boundary
it clamps within the sampled baked tile. Native material
height offsets, neighbor residency and child/parent blending
are outside this control.

On registered snow-day 142924, render 4,446 DrawCross cards
without tall turf. Keep the original R/G summary in all cases.
The presented metrics compare the native and independent
1280×720 outputs in 8-bit RGB code values. The ROI is
`[245,560) × [470,690)`.

| B source | Foreground MAE | Whole-frame MAE |
| --- | ---: | ---: |
| Existing baked texel-center control | 8.857 | 11.825 |
| Baked LOD cap 8, mip 0 | 8.857 | 11.825 |
| Baked LOD cap 7, mip 0 | 8.857 | 11.825 |
| Baked LOD cap 7, mip 1 | 8.853 | 11.831 |
| Baked LOD cap 6, mip 0 | 8.832 | 11.824 |
| Recorded B control | 8.696 | 11.666 |

The LOD 7 and LOD 8 mip-0 images are identical to each other.
The smaller error from LOD 6 reduces foreground MAE by 0.025
codes, while the recorded-B control reduces it by 0.161 codes.
Replaying that LOD 6 run with `validate_snow_cross_vertices.py`
gives 10.44 cm mean absolute root Y error and 13.67 px
screen Y error across the 42 matched cards. The earlier
texel-center control gives 10.27 cm and 13.43 px for those
cards. The LOD 6 depth footprint intersects 123 of 1,432
native pixels at 29.28 cm mean depth error on that intersection.
Archived depth controls with tall turf enabled provide separate
context because the occlusion can change the overlap mask.
Leave the LOD cap and mip exposed for controlled comparisons.
These results give no reason to change the default sampler.
Local commands, images, `presented-ab.json` and the two GPU
replay reports are in `worker-ground-cover-next/baked-layout-ab`.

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

Freeze the training fit and repeat on two additional scenes.
For 4188 E4621 and 85916 E3356, export the 160² RGBA16 summary
from vertex binding `textureUnitVS1`. Use training origins
(3933.5, −1628.5) and (3178.5, −1665.5) respectively.
The fit uses 24×24 height samples. The main holdout is the
64×64 m square excluding that patch. For a second holdout,
reuse the fitted offsets without refitting and sample the
384 texels with relative X in `[-28,-20)` and Z in
`[-12,36)` metres. This band is outside the main holdout.

| Scene | Atlas layer/mip | Span (m) | Training RMS (R16 codes) | Main holdout MAE (R16 codes) | Extra-band MAE (R16 codes) |
| --- | --- | ---: | ---: | ---: | ---: |
| Tarrey 4188 | 7/1 | 125 | 0.223 | 3.203 | 7.940 |
| Tarrey 4188 | 7/2 | 125 | 0.468 | 0.892 | 0.811 |
| Tarrey 4188 | 6/1 | 250 | 0.435 | 1.002 | 1.566 |
| Hillside 85916 | 7/1 | 125 | 0.679 | 0.576 | 0.552 |
| Hillside 85916 | 7/2 | 125 | 0.604 | 0.530 | 0.485 |
| Hillside 85916 | 6/1 | 250 | 0.681 | 0.576 | 0.523 |

In Tarrey, the lowest training RMS selects a candidate that
misses the independent band by 9.69 cm on average. Layer 7,
mip 2 leaves 0.99 cm there. Repeating the training with an
shift of (−8, +8) m in X/Z reproduces this ranking reversal.
In Hillside the 7/2 and 6/1 candidates are much closer and give
the same effective sample spacing. Together with the snow
result these comparisons support a scene-dependent source LOD.
Candidate fits alone leave the runtime layer and mip selection
rule open. Local reports are in `worker-ground-cover-next/local-atlas`.

Both scenes independently align the two equal-spacing candidates
at a raw offset of (+256, 0) texels, with less than 0.05 texel
fractional residual. Compare their R16 values after this integer
translation over a 131×131 texel window around the fit. Hillside
is 87.55% exact, 0.127 codes MAE and at most 4 codes apart.
Tarrey is 84.36% exact, 0.874 codes MAE and up to 267 codes
apart. Therefore the full-window score alone has little power to
identify a source for Hillside.

In Tarrey the candidates differ by more than two R16 codes at
223 of the 3,520 held-out summary locations. The largest gap
is at world XZ (3919.5, −1639.5) m, where the captured B code
is 18526 and the two predictions are 18446.00 and 18604.90.
On complementary 8 m columns of those 223 locations, a fixed
50/50 blend reduces MAE from 15.59/14.35 to 9.11 codes on
the smaller split, and from 7.01/9.47 to 5.50 on the larger.
Fitting a single blend weight on the opposite split estimates
0.386 and 0.551 for the coarse term and scores slightly worse
than 50/50 on both tests. The blend is a diagnostic candidate.
Trace the writer at these world coordinates before applying a
blend to live grass. The local reports are
`equal-spacing-atlas-texels.json`, `equal-spacing-summary-leverage.json`
and `equal-spacing-mix-holdout.json`.

Read the actual writer operands for both captures with
`BOTW_SUMMARY_RASTER_BOUNDS=1` and `BOTW_SUMMARY_DEBUG_WRITERS=1`.
The four partial draws in each capture yield 25 Tarrey and
20 Hillside fragment traces. The traced UVs agree with their
uniform-derived UVs within 2e−5, the layer and mip agree
exactly, and every predicted B value is within 1.09 R16 codes.
Tarrey reads layer 7 mip 1 and layer 7 mip 2. Hillside reads
layer 7 mip 2 and layer 6 mip 2, with seven traced fragments
having secondary weights strictly between 0.01 and 0.99.
The observed Hillside secondary is mip 2 even though the
equal-spacing layer 6 mip 1 candidate fits the cached summary
closely. The partial draw rectangles cover neither of the
largest-gap samples from the preceding test. The historical
writer of those samples remains unidentified.
See local `cross-scene-writer-probes.json` for the shader samples.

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

##### 78333 raw face 5 depth split

The render target at E1282 is the original 64² R11G11B10F
cube's raw layer 5. Follow its ColorTarget uses to E1537
and read its D32 attachment and mip 0 there. The final raw
face remains byte-identical through E12655. Compare it
with the published mip 0 bound at E12655 and the earlier
viewer origin-matched face, box-reduced from 256² to 64².
Weight by `(1 + u² + v²)^(-3/2)` with texel-centered
coordinates on `[-1,1]`. Depth categories use only the
native depth. They select angular regions, and these
metrics do not require agreement in viewer geometry.

| Angular region | Texels | Native raw RGB | Native bound RGB | Viewer bound RGB |
| --- | ---: | --- | --- | --- |
| Native depth under 30 m | 3,550 | (0.20747, 0.20598, 0.09563) | (0.19872, 0.19663, 0.08837) | (0.25231, 0.24246, 0.12302) |
| Native depth at least 30 m | 412 | (0.12131, 0.06323, 0.04519) | (0.11608, 0.06053, 0.04205) | (0.10530, 0.06614, 0.04110) |
| Native clear depth | 134 | (0.14007, 0.19957, 0.28277) | (0.13260, 0.19124, 0.25822) | (0.18068, 0.22912, 0.28221) |

Most of this face's blue excess is in directions with
native near-geometry depth. The clear-depth directions have
similar blue to the raw original. The difference between
original raw and original bound mip 0 contributes further.
This result applies to face 5 at this origin.

Between E1282 and E1297, terrain-like draws using
`shader_af8edee58970965a` change 2,473 texels. The mean
linear RGB moves from (0.12119, 0.06250, 0.04585) to
(0.19270, 0.18659, 0.09113), close to the final raw face
(0.19952, 0.19459, 0.09482). E1297's 60,996-byte fragment
program binds a 12×1 R11G11B10F color LUT at PS7, two
512² terrain arrays and 83-layer BC1 color/normal arrays.
There is no cubemap input on that pass. The Shader adds
the color LUT and a directional term from PS6[5].rgb,
then multiplies their sum by the material term.

Replay E1297–E1336 with each term zeroed independently.
Measure the change at E1336 with the same solid-angle
weights as above. Use the unchanged GLSL translation as
the control. Compared with stock, the unchanged translation
changes 40 of 4,096 texels, with per-channel linear RGB MAE
(0.0000191, 0.0000114, 0.0000064). Removing the LUT reduces
the mean by (0.05256, 0.06088, 0.02929), removing the
directional term by (0.10667, 0.11089, 0.04755), and removing
both by (0.15914, 0.17185, 0.07673). After removing the
replacement, replay restores the stock face byte for byte.
These interventions confirm what lights the original cube
terrain on this face. Explaining the remaining renderer
bias requires comparing the two terrain writers with matched
receivers and inputs.

The LUT is resource 32754. E1297 reads its frame-entry
contents. E12647 copies from resource 33049 and changes
only texels 5 and 11. E12655 binds the same texture as
`textureUnitVS0` after this copy. The terrain writer's
E1297 sample has normalized UV
`((6.5 + saturate(0.5 - 0.5 * dot(N, up))) / 12, 0)`,
where `up` comes from PS1[12].rgb. This addresses texels 6
and 7. Both decode to (0.953125, 0.953125, 0.953125) at
E1297, so this terrain ambient input is neutral on this
frame. PS6[5].rgb is (3.60440, 3.20261, 2.88551). A first
renderer A/B can therefore hold the face camera, material
and mip chain fixed while replacing the terrain writer's
ambient input with a neutral constant. Record a separate
control for any change to direct light. The resource
lifetime alone does not identify how texels 6 and 7 are
generated across weather and time of day.

A scan of the six baseline captures found the same terrain
fragment binary writing a 64² R11G11B10F cubemap in three.
Match by the full fragment Shader SHA-256 (prefix
`3799dbff`) and the PS7 LUT resource binding.

| Native frame | First matching draw | LUT texels 6 and 7, linear RGB |
| --- | ---: | --- |
| 4188 | E933 | both (0.953125, 0.953125, 0.953125) |
| 78333 | E1282 | both (0.953125, 0.953125, 0.953125) |
| 133790 | E440 | both (0.9375, 0.9375, 0.9375) |

The scan found no matching writer in 12902, 85916,
or 142924. The result supports testing a neutral ambient
term across the three observed scenes. The neutral input
varies in magnitude, and the scan does not establish what
other Shader variants or frame refresh schedules use.

Use the 78333 registered-moisture renderer configuration
with `--cube-origin 3186.06434,302.83846,-1651.25449` and
`--capture-cube-face 5`. The new capture option waits
for the requested face without changing the six-face
rotation. The renderer view UBO confirms +Z and the
specified origin. Read raw HDR and D32 at the final cube
scene draw E11734. Linearize native forward depth and
renderer reverse-Z depth as forward view distances. Use
the central 2×2 of each renderer 4×4 block to interpolate
depth at the native texel center and use its whole 4×4
block for solid-angle-weighted RGB. Accept stable blocks
with depth spread at most `max(0.20 m, 0.04 * nativeDepth)`.

| Native near-depth selection | Texels | Median depth error | Signed RGB, renderer minus original |
| --- | ---: | ---: | --- |
| All native under 30 m | 3,550 | 0.107 m | (+0.03814, +0.03013, +0.02642) |
| Stable, depth within max(0.20 m, 5%) | 2,244 | 0.070 m | (+0.04335, +0.03508, +0.02839) |
| Stable, depth within max(0.05 m, 2%) | 1,053 | 0.044 m | (+0.04261, +0.03419, +0.02589) |

The signed blue excess persists when depth agrees and
is still 31.3% of the native blue mean in the tight
cohort. Red and green are also high. This rules out
depth disagreement as a sufficient explanation for this
face. The comparison does not constrain material or
normal agreement. Hold the cube face, origin, and
matched-depth mask fixed for the terrain lighting A/B.
Local readbacks and the mask script are under
`field-ambient-78333/raw-inputs/viewer-face5`.

The renderer face's terrain writer is bound at E9975.
Replace only that fragment Shader and read the same raw
target at E11734 with the same tight depth mask. The GLSL
round trip has zero measured RGB drift. Removing the
replacement restores the unmodified buffer byte for byte.

| Renderer terrain replay | Signed RGB versus native | RGB channel MAE |
| --- | --- | --- |
| GLSL round trip | (+0.04261, +0.03419, +0.02589) | (0.07854, 0.05276, 0.03874) |
| Neutral ambient at preserved luminance | (+0.04533, +0.03397, +0.02254) | (0.08091, 0.05257, 0.03552) |
| Ambient zero | (+0.03511, +0.02142, +0.01712) | (0.07231, 0.04327, 0.03055) |
| Main light RGB zero | (−0.12546, −0.14353, −0.05148) | (0.18121, 0.17102, 0.06973) |

Neutralizing ambient explains about 13% of the signed
blue excess on this mask. Ambient removal still leaves
66% of that excess. The much larger response to main-light
removal is the combined diffuse and specular sensitivity,
not an attribution of the entire error to direct light.
Read the directional light from the renderer's PS view
and lights bindings at E9975. Its world-space direction
is (0.87553, 0.46411, −0.13434). PS6[23].xyz in the
native terrain Shader is the incoming direction
(−0.87412, −0.46400, +0.14360). The directions differ by
about 0.54° after accounting for the sign. Native PS6[5]
is slightly brighter than the renderer's corresponding
exposure-scaled light. Substituting the native uniforms
in the renderer Shader therefore increases the error.

| Renderer terrain replay | RGB channel MAE, tight depth mask |
| --- | --- |
| Stock | (0.07854, 0.05276, 0.03874) |
| Native main-light direction and RGB | (0.08390, 0.05889, 0.04276) |
| Direct GGX zero | (0.06574, 0.04170, 0.02636) |
| Environment specular zero | (0.07597, 0.05060, 0.03593) |
| Both specular terms zero | (0.06505, 0.04072, 0.02551) |

Removing both specular terms lowers the mean of the
three channel MAEs by 22.8% and removes 75.1% of the
signed blue excess on this face. The single-variable
comparisons identify direct GGX as the larger effect.
The observed original terrain writer combines the LUT
with a directional diffuse term and then applies material
color and fog. This supports testing a separate
diffuse-only terrain writer for the cubemap capture.
The reduction above measures the current raw cubemap
face. The filtered probe and final frame need an
independent runtime test.

##### Diffuse-only terrain capture in the independent renderer

`--cube-terrain-diffuse` selects the terrain material
variant on the cubemap RenderLayer. It reuses mesh and
texture assets, preserves the stock main-view terrain
material, and leaves cubemap resolution, placement,
rotation and filtering as configured. It removes both
specular terms during compilation of that variant.

Run `render_fixed_baselines.ps1 -ObservedMoisture` twice
from the same Release executable. Add `-CubeTerrainDiffuse`
to the second run. This comparison excludes the explicit
precipitation warm-up.

| Frame | Stock full RGB8 MAE | Diffuse-only full RGB8 MAE |
| --- | ---: | ---: |
| 4188 | 13.3408 | 13.3908 |
| 12902 | 11.8174 | 11.8059 |
| 78333 | 15.2853 | 15.3869 |
| 85916 | 8.9328 | 8.9325 |
| 133790 | 14.6052 | 14.8046 |
| 142924 | 11.4707 | 11.6095 |

The first unpinned snow-night candidate scored 12.8647
and differed from stock by 16.6301 RGB8 codes. Two more
unpinned candidate runs reproduced 14.8046 and were
pixel-identical to the candidate pinned to face 0 or 5.
The stock runs pinned to face 0 and 5 also match. Exclude
the first run as an unreproduced outlier with unknown
cause. The table uses the reproduced result.

For a separate `--warm-precipitation` test, pin the stock
and candidate to face 0. This follows the copy of face 5
into the complete cubemap before the main view preshades.
Verify the published probe in the Shader's actual
bindings, along with the full-resolution G-buffer.

For 133790 at preshade E15552/E15553, the main-view
D32, base color, normal and material buffers match byte
for byte, as do half-resolution shadow, fog and guide.
The cube mean falls from 0.091640 to 0.089286. The RGB
mean across the six mip 5 faces changes from
(0.05565, 0.10677, 0.10987) to
(0.05416, 0.10406, 0.10709). Preshaded diffuse changes.
The average difference between presented renderer images
is only 0.290 RGB8 codes. The warm pinned run increases
error against the original from 14.696 to 14.893 RGB8
MAE. The experimental path stays opt-in. The
raw-face improvement in the hillside test does not
generalize to an improvement in the final scene image.
Local stage readbacks are in `baseline-cube-diffuse-snow-pinned`.
Local raw buffers, draw signatures, GLSL, and region
metrics are in `field-ambient-78333/raw-inputs`.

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

##### Same-build YFog holdout with packed cubemap filtering

Hold `--native-cubemap-filter`, the dual terrain material,
live FieldHaze_Plus, foliage Expand and the registered
time and weather fixed. The daylight run also holds the
measured cascade splits and cloud phase. Switch only
`BOTW_EXPERIMENT_HEIGHT_FOG_YFOG=rgba-range`. This mode
reads the blended palette's YFog color and start and the
static YFog end. It uses the viewer's active palette
selection in both frames.

| Displayed RGB8 MAE | Night 133790 | Day 142924 |
| --- | ---: | ---: |
| Full frame | 12.526 → 5.951 | 7.868 → 7.915 |
| Environment mask | 10.892 → 4.035 | 5.022 → 5.067 |
| Near foreground `[320,480) × [450,540)` | 10.740 → 6.563 | 9.755 → 9.764 |
| Right slope `[840,1080) × [290,425)` | 13.259 → 4.379 | 4.460 → 4.753 |

The environment mask excludes the HUD and the player's
screen rectangles. The night foreground's signed green
error moves from −12.95 to −5.31 codes. The day foreground
holds a residual near 9.76 with signed RGB errors within
1.4 codes. This points to local coverage and lighting
variation for the daylight foreground follow-up. Keep
the paired holdout when evaluating a default across
weather and time. The two environment images still
require paired acceptance.

[Packed cubemap and YFog same-build holdout](../../captures/research-figures/snow-packed-yfog-paired-holdout.png).
The local `snow-yfog-packed-same-build` directory contains
the four screenshots and `score.json`. Its runner wraps the
packed-cube pair's existing camera, assets and cloud
controls.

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

##### Matched snow-night haze opacity

Native 133790 E13818 uses the same 19,224-byte fragment module
as rainy hillside E13504. The byte-verified SHA-256 is
`feef994b4a450ef8af9e2759ed522f75891960008e1a7629a811e24848e1ff4f`.
Set `BOTW_FIELD_HAZE_NATIVE_EVENT=13818` for
[`validate_haze_soft_alpha.py`](../../tools/research/validate_haze_soft_alpha.py).
Compare that native draw against independent E16784 from the
matched wind and ground-projection run. Both replays reproduce
their stock targets byte for byte after shader translation and
restoration. The native RGBA16F target has eight padding rows
beyond the 640×360 view.

Recover summed alpha from white RGB and dropout readbacks under
additive blending. Measure `[355,480) × [170,255)` in the half-resolution
target. The **full** column uses the original depth fade. The **pre-fade**
column bypasses the soft factor while preserving the discard.
The full ROI contains 10,625 pixels. The coverage union contains
10,585 pixels where either pre-fade alpha exceeds 0.005.

| Snow-night core ROI | Full | Pre-fade |
| --- | ---: | ---: |
| Native mean summed alpha | 0.077961 | 0.077964 |
| Independent mean summed alpha | 0.099348 | 0.099348 |
| Per-pixel MAE over the full ROI | 0.029267 | 0.029265 |
| Per-pixel MAE over the coverage union | 0.029370 | 0.029368 |

The viewer's mean opacity is approximately 27% higher on this ROI
before the soft factor. The soft factor explains very little of this
snow-night residual. This test preserves hard discards, so geometry,
material opacity and hard depth rejection remain candidates. The
rain control measured stronger soft fading on its own crop. Preserve
that separate example when testing a change to shared haze code.
The local readbacks, viewer shader and report `snow-alpha-ab.json`
are in `snow-haze-latest/alpha-matched`.
[Pixel comparison workflow](experiment-appendix.md#from-a-hotspot-to-a-reproducible-ab)

Repeat the A/B on both draws with constant source alpha 0.125
and white RGB. Under additive blending, multiply the RGB difference
from dropout by eight to estimate the number of fragments per pixel.
The first variant keeps each shader's discards. The second bypasses
shader discards for just this haze draw, retaining rasterization and
the fixed-function pipeline state. On the same 10,625 pixels:

| Measurement | Native | Independent |
| --- | ---: | ---: |
| Estimated fragments per pixel with discards | 3.465 | 4.119 |
| Estimated fragments per pixel with shader discards bypassed | 4.324 | 6.149 |
| Mean pre-fade alpha per surviving fragment | 0.02250 | 0.02412 |

The independent draw has about 19% more surviving fragments per pixel,
and about 7% more pre-fade alpha per surviving fragment. Bypassing
shader discards while restoring material opacity leaves the measured
mean pre-fade alpha unchanged in both images at RGBA16F precision.
The footprint difference is present before shader discards. Compare
projected quad edges and UV support before tuning material opacity.
The aggregate counts do not identify which matched particles produce
the excess coverage. The same local directory contains both replay
scripts and `snow-coverage-ab.json`.

Export indexed clip-space meshes with `BOTW_FIELD_HAZE_MESH_CLIP=1`
and particle slots with `BOTW_FIELD_HAZE_PARTICLES=1`. Match
particles by simulation age. Both draws use the 640×360 viewport
with inverted viewport Y. Rasterize the projected triangles at
pixel centers in the same ROI, accumulating one count for each
triangle covering a pixel. The result matches the GPU constant-alpha
count exactly after rounding to integer fragments: 45,940 native
and 65,333 independent.

At ages 58, 178 and 183, the native post-VS outputs collapse to
screen center and put clip Z beyond W. The viewer emits visible
geometry. Those three slots contribute 10,799 extra fragments in
the ROI, 55.7% of the net difference before shader discards.
The surviving native age-133 primitive is also narrower by about
51.5 half-resolution pixels and accounts for 2,096 additional
fragments in the viewer. The local indexed clips and per-age
counts are in `snow-post-vs-meshes.json` and
`snow-post-vs-comparison.json`.

The native vertex program reads the depth ramp from remapped
VS[50], with near ramp 3–5 m and far ramp 10–20 m in this draw.
It exports a clipped position when either ramp is zero. Export
the vertex program's linearized center-depth operand by temporarily
replacing a varying in the Post-VS diagnostic. The translated Shader
and the diagnostic preserve all sampled clip positions exactly,
and removing the replacement restores the original vertex data.
Across the 40 matched slots, all 12 native clipped slots and
all 28 surviving slots agree with the rule `z <= 3 || z >= 20`.
The three collapsed slots contributing excess ROI fragments
read 1.103, 22.428 and 20.016 m respectively.

Some surviving particles have similar clip W and different size
before division by W. For age 133, average W is 4.875 m native
and 4.837 m independent. The clip-space X/Y spans are
(4.0864, 3.4220) and (4.8130, 4.0298), an independent excess
of about 17.8% on both axes. This points to a separate size
term after aligning the center-depth clip rule. The Shader
digest, uniforms and 40-slot operand trace are in
`native-haze-vs.json`, `native-haze-vs-uniforms.json` and
`native-haze-vs-depth-ab.json`.

Apply that zero-fade clip to independent `FieldHaze_Plus` in
`particles.wgsl`. A fresh Vulkan capture matches the set of
12 clipped ages exactly. The remaining 28 continue to rasterize,
and the ROI triangle-fragment count falls from 65,333 to 54,534
against 45,940 original. The full presented PNG is RGB-identical
before and after, consistent with those primitives already having
zero blended alpha. The change removes work before rasterization.
The pixel diff and replay results are
`snow-vertex-cut-ab.json` and `snow-post-vs-cut-comparison.json`.

##### Radial camera offset and the surviving haze footprint

The native size operand trace exports the animated X scale before
the camera offset, with byte-identical clip coordinates throughout
translation and replacement. Divide the raw clip-space X span by
that scale. On the 28 visible matched ages the viewer's normalized
span is near 1.1145. The original varies from 0.9463 to 1.0707.
This is a footprint error before perspective division.

Recover the center in world coordinates from the captured birth SRT
and the particle's stream-out position. Let `d` be the distance from
that center to the eye and `x_size` the traced animated X size. The
ratio of native to viewer clip-space span is
`1 - (x_size * camera_offset / d)`, where the authored camera offset
is 0.25 in this emitter. This predicts the measured 28 ratios with
6.36e−5 mean absolute error and 1.36e−4 maximum error. In contrast,
using the alpha oscillator as a size multiplier gives correlation
−0.228 against the measured span ratios.

In the renderer move the center and contract its local geometry
by the same fraction, which is equivalent to moving each vertex
toward the eye by its original displacement times one common
factor. The center-depth gate continues to use the moved center.
Local operand and ratio reports are `native-haze-vs-size-ab.json`
and `snow-size-raw.json`.

The fresh 133790 Vulkan replay lowers the mean per-axis span
error across 28 particles from 8.48% to 0.036% relative to
native. The largest residual is 0.157%. In the same reduced
ROI, the projected fragment count moves from 54,534 to
44,890, compared with 45,940 native. Some mismatched
centers and individual particle footprints remain.

| Snow-night presented RGB8 MAE | Center-depth clip | Clip and radial geometry |
| --- | ---: | ---: |
| Low-haze core | 10.506 | 9.103 |
| Full frame | 14.736 | 14.378 |

The capture and geometry statistics are reproducible with
the earlier matched seed, world wind and ground projection.
The runtime check reports `eye-scale-geometry-ab.json`,
`snow-post-vs-eye-scale-comparison.json` and
`eye-scale-pixel-ab.json`.

On rainy hillside 85916, compare the same two builds with
the seeded direct emitter and the same constant wind on both
sides. The rain control uses the observed moisture, 198 ticks
of warmup, ground projection and an emission multiplier of
0.5. Over `[450,1050) × [360,560)` the presented RGB8 MAE
changes from 11.101 to 11.177 codes. The full-frame metric
changes from 8.971 to 8.961 codes. Keep this separate
negative ROI result with the snow improvement. This rain
control tests the visual effect of the same code change with
fixed inputs. Its advection and screen coverage remain open.

##### Current snow-night haze alpha and radiance

Reprocess native 133790 E13818 and viewer E17015 using
`validate_field_haze_display.py` with HDR, ALPHA, MESH_CLIP and
PARTICLES enabled. The viewer uses the retained live-ELink
capture with 40 particles, radial and zero-fade geometry fixes
and the optional current FCSF target. Both shader round trips and
restorations reproduce their stock display bytes. Save each arm in
its own directory; the native target has eight padding rows.

Subtract the dropout buffer from the white-RGB alpha A/B, then
average RGB to estimate the additive alpha sum. The current viewer
mean is 0.081796 across the 10,625-pixel core, versus 0.077961 native
(+4.9%), with 0.030636 alpha MAE. In the more visible half-resolution
hotspot `[400,480) × [180,225)` it is 0.107780 versus 0.124821
(−13.7%), with 0.041770 MAE and 99.03% support IoU at alpha > 0.005.
These opposite signs make a uniform opacity adjustment unsuitable.
The older pre-geometry 27%-high aggregate precedes this comparison.

On the 3,565 jointly covered hotspot pixels, divide the isolated HDR
effect by summed alpha to estimate effective RGB radiance. Reusing
viewer radiance with native alpha reduces mean linear HDR RGB error
from (0.03927, 0.03216, 0.02796) to (0.02735, 0.00880, 0.00502).
Keeping viewer alpha and using native radiance gives
(0.03218, 0.03225, 0.02845). This offline control isolates the larger
joint alpha error and leaves a red radiance residual. It does not
apply native values to live rendering. The next comparison should
check particle UV and alpha inputs at corresponding ages. Local
reports and the scoring script are in `snow-night-current-alpha`
and `compare-snow-night-current-alpha.py`.

On the 28 visible age-matched particles, PostVS UV1 agrees
within 4.77e−7. Every corresponding vertex has the same
UV0 offset (native minus viewer) within 1.1e−6 on each axis,
approximately (−9.74465562, +7.73785783). The native
`uf_remappedVS[53].zw` values are (1392.09362793, −1105.40820313).
Their product with `VS[24].w × VS[42].y`, and with
`VS[54].w` additionally for Y, reconstructs that offset.
The independent draw binds the same authored scales in
`static[0x2c4]` and CSDP but its frozen initial accumulators
are zero. This isolates a state input separately from the
particle UV formula.

Set `BOTW_FIELD_HAZE_UV_WIND=1392.0936279296875,-1105.408203125`
for a same-build 133790 screenshot A/B with the matched live
emitter and identical turf state. Moving only this wind phase
changes the displayed core MAE (x=710–959, y=340–509) from
9.624 to 8.946 RGB8 codes, the central hotspot from
9.675 to 8.760, and the full frame from 11.849 to 11.757.
No foreground or sky holdout pixel moves by more than two
codes in any channel. The measured state is for this frame.
The live wind history needed to generate it remains open.
The local varying exports, constants and presented scores are
in `snow-night-current-alpha` and `snow-night-viewer-turf-readback`.

The same state check in 142924 native E13207 reads
(3464.569580078125, −2849.905029296875) from `VS[53].zw`,
with the same authored multipliers. Keep the cloud phase,
volume haze at 0.35 and current FCSF target fixed. Re-registering
just this day's UV state improves the mountain crop from 9.493
to 8.553 RGB8 MAE and the full frame from 8.741 to 8.711.
Together, the current FCSF target and UV phase move the
mountain crop from 19.409 to 8.553 in the two measured
same-build comparisons. The local result is
`snow-day-uv-phase-scores-142924.json`.

Rain 85916 is a third state test. Reuse the previously verified
native cus2 pair (−207.39111328125, −399.78192138671875). Keep
the matched historical wind intervals, ELink, collision-off
control, near-rain warmup and current FCSF target fixed. Setting
only UV phase moves the haze crop from 10.081 to 10.000 RGB8
MAE and full-frame MAE from 8.603 to 8.578. Use each scene's
own measured input. The phase mapping is common across all
three tests, with a larger displayed effect in the two snow
captures. Local results are in `rain-uv-phase-scores-85916.json`.

##### Shadowed snow-night haze lighting lobes

Disable each RGB lighting term separately in the retained
133790 captures, preserving the texture samples and alpha.
The original uses E13818 Sem14 and the normal-directed cubemap.
The viewer E17015 reconstructs the ambient term in
`custom_light/effect_texel` and adds the separate cube contribution.
The GLSL round trip and restoration match each stock image.

| Mean effective linear RGB, 3,565 shared hotspot pixels | Native | Viewer |
| --- | --- | --- |
| Analyzer-derived ambient | (0.7633, 0.7613, 0.6684) | (0.5464, 0.6908, 0.6271) |
| Normal-directed cube | (0.0046, 0.0080, 0.0105) | (0.0058, 0.0102, 0.0134) |
| Combined | (0.7679, 0.7694, 0.6788) | (0.5522, 0.7010, 0.6404) |

Divide each isolated effect by its own summed alpha. The two
isolated HDR sums reconstruct the stock effect to within
0.000040 mean absolute error per channel on either side.
For this snow-night emitter state, most remaining red lighting
difference is already in the ambient lobe. For the earlier
snow-day hotspot, the visibility-weighted cube was the larger
difference. The ambient split determines the output family.
Its inputs and the per-vertex interpolation require a separate
comparison. The original binds a 12×1 R11G11B10 table at VS13.
Local report: `snow-night-current-alpha/isolated-light-scores.json`.

The native producer is E11867. Copy E11956 publishes its result
to the VS13 resource bound at E13818. E11867 reads the 64² HDR
environment cube, a 1×1 cube summary and a 2×2 exposure image.
For the 448 visible vertex records in 28 particles, reconstruct
Sem14 with `mix(T[8], T[9], sat(0.15 + 0.7*screen_v))`,
where `screen_v = Sem3.y / Sem3.w`. The maximum absolute
difference is below 0.00090 in each channel. The viewer uses
the same nominal ramp. Its measured cube-mean and exposure
inputs give a field normalization gain of 5.227, versus the
native table's packed 3.6875. The viewer's red term is lower
despite its higher gain. Check the directional cube color and
the analyzer inputs before tuning exposure globally.

A viewer replay inserts only the native two endpoint colors
into its ambient interpolation. The hotspot MAE improves
9.675 → 8.055 RGB8 codes and its signed red bias improves
−14.218 → −5.223. Whole-frame MAE increases 11.849 → 11.939.
The foreground holdout has zero pixels changing by more than
two codes. This control uses the zero-UV-phase viewer capture
and is separate from the registered UV-phase A/B above.
It isolates the contribution and stays outside the runtime.

A second guarded replay applies the measured UV0 offset first.
The phase-only replay scores 8.760 RGB8 codes in the hotspot
and 11.757 overall, matching the independent phase screenshot
to the quoted precision. With the same phase and the native
ambient endpoints, the hotspot improves to 6.666 and the
full-frame score moves to 11.774. The improvement is local.
This keeps the native endpoint substitution as an analysis
control rather than applying it to the viewer's live inputs.
`analyzer-phase-crossover-presented.json` records the comparison.

###### Snow-night environment cubemap source

RenderDoc pixel stepping at E11867 and E17015 confirms that both
analyzer lookups select the 8×8 face mip, LOD 3 on the native
64² cube and 5 on the viewer 256² cube. Both select faces +Y
and −Y. After dividing by the absolute Y component, the sampled
coordinates have lateral components of (+0.776298, +0.501932)
for the Cemu-translated lookup and (−0.776298, −0.501932) for the
viewer. Keep the physical orientation question open and compare
both UV conventions on both images. CPU bilinear sampling of
the bound faces reproduces the shader traces within 0.00005
linear RGB per channel.

| Bound 8×8 face, red channel | Native UV | Viewer UV |
| --- | ---: | ---: |
| Native +Y | 0.11618 | 0.09293 |
| Viewer +Y | 0.06026 | 0.07930 |
| Native −Y | 0.22067 | 0.19644 |
| Viewer −Y | 0.04220 | 0.05255 |

With equal-size 2×2 box downsample chains from mip 0, the −Y
red samples remain 0.247–0.249 in the original and 0.040–0.044
in the viewer. This isolates a source-content gap that survives
both direction and filtering controls. The native −Y face mip 0
mean is (0.24942, 0.25975, 0.26213) in linear RGB. The viewer
mean is (0.04180, 0.08891, 0.09162).

Replaying 133790 from E439 to E11867 changes only published
faces 0 and 1, at all four mip levels. E996 and E1002 write
mip 0. E11748–E11768 copy the three lower-resolution levels
for the same faces. The sampled +Y and −Y faces carry history.
The separate current-frame raw capture renders face 3, the
downward face, into `tex_3ce3d800_fmt0816`. Its final mip 0 at
E988 still has mean RGB (0.25888, 0.27420, 0.27146), close to
the historical published face. The difference between the
raw and published face is 0.00946/0.01444/0.00933 linear RGB
MAE. This favors a comparison of the raw capture writers over
warming the viewer's history or adjusting analyzer exposure.
Between E460 and E500, the raw face mean rises from
(0.11444, 0.17943, 0.17987) to (0.24989, 0.26577, 0.26319).
The draws in this range use the same terrain fragment SHA-256
prefix `3799dbff` as hillside E1297. At snow E500, PS6[5].rgb
is (0.33732, 0.60683, 0.89200), and PS6[23].xyz is
(−0.88539, −0.46483, 0.00459). The neutral PS7 LUT texels
6 and 7 and this directional input are independently observable
before lighting. The raw capture view at E500 points down from
(−3677.6591, 252.1030, −2803.4028) m. Its screen up is world −Z.
Use the same origin and downward projection for the viewer
comparison, then compare depth-matched terrain samples.
Local coordinate, resource and pixel reports are in
`snow-night-current-alpha/bound-snow-cube-crossover.json`,
`snow-cube-raw-producer.json`, `snow-cube-terrain-uniforms.json`
and `light-cube-coordinates-*.json`.

For the raw-face comparison, capture the viewer with
`--cube-origin "-3677.65913,252.10297,-2803.40285"` and
`--capture-cube-face 3`.
Read native E649 and viewer E5181 for D32 and color. At each
native pixel, compare forward-Z depth with the mean reverse-Z
depth of the central 2×2 texels in the matching viewer 4×4
block. With the near-depth tolerance of the hillside test,
all 4,096 texels match without a face rotation. Median depth
error is 0.0211 m and all native samples are within 30 m.
The solid-angle-weighted means are (0.25923, 0.27439, 0.27160)
and (0.04261, 0.09033, 0.09304), respectively.

The visible viewer terrain writer is the shader from E5097.
The later E5103–E5155 shader leaves this captured HDR target
unchanged. Replace just the E5097 shader and hold the same
face, material, geometry, exposure and camera. The unchanged
GLSL round trip and restored HDR buffers are byte-identical.
The test also preserves all depth bytes.

| Viewer cube-face terrain lighting control | Linear R MAE | Linear G MAE | Linear B MAE |
| --- | ---: | ---: | ---: |
| Stock | 0.21662 | 0.18406 | 0.17856 |
| Neutral stock ambient at equal luminance | 0.19722 | 0.18914 | 0.18476 |
| Live achromatic analyzer term | 0.01667 | 0.01039 | 0.00892 |
| Original T[6,7] value, other viewer terms unchanged | 0.00937 | 0.00464 | 0.00637 |
| Live analyzer term and directional diffuse only | 0.01939 | 0.01445 | 0.01200 |
| Original analyzer and directional inputs, diffuse only | 0.01154 | 0.00672 | 0.00663 |

The third control obtains ambient entirely from the viewer:
`cube_mean / (cube_mean + 0.01)`, following the
[LightAnalyzer texels 6 and 7 formula](wiiu-field-shading.md#lightanalyzer-field-texes-gsys_user4-13).
The captured 0.9375 endpoints are only a comparison control.
The improvement isolates the luminance difference in the
cube-terrain ambient model. Raw-face and final-view effects
require separate acceptance. The local results are
`down-cube-depth-matched.json` and `down-cube-lighting-scores.json`.

###### Independent cubemap terrain analyzer across the three pairs

`--cube-terrain-analyzer` specializes the terrain meshes used
by the cubemap cameras. It reconstructs the gray ambient term
from the renderer's own CubeMean and keeps the remaining stock
terrain lighting terms. The source and filtering remain live.
The stock main-view terrain material is shared by both arms.
Run `render_fixed_baselines.ps1` twice with the options of the
current six-frame reproduction. Add `-CubeTerrainAnalyzer`
only to the second run. Keep the default probe origin, face
feedback, and cubemap publication in both arms.

| Pair | Frame | Stock full RGB8 MAE | Analyzer full RGB8 MAE |
| --- | ---: | ---: | ---: |
| Tarrey | 4188 | 13.424 | 13.408 |
| Tarrey | 12902 | 11.915 | 11.878 |
| Hillside | 78333 | 15.244 | 15.023 |
| Hillside | 85916 | 8.992 | 9.153 |
| Snow | 133790 | 12.568 | 8.355 |
| Snow | 142924 | 9.936 | 9.784 |

On snow night the foreground rectangle [140,545) × [470,685)
improves from 17.744 to 5.222 RGB8 codes MAE. The hillside
rain crop regresses from 13.106 to 13.365. The snow-night
haze hotspot in this standard run has room for a separate
emitter-state comparison. Five stock frames are pixel-identical
to the preceding six-frame run. The snow-day control has a
small run-to-run difference. Compare both variants from the
same new build and configuration as reported in the table.
See the [six-frame comparison sheet](../../captures/research-figures/cube-terrain-analyzer-six-frames.png)
and the local `cube-analyzer-six.json`.

Repeat the snow pair with independently rendered live ELink
particles, the registered UV phase and the current FCSF target
in both arms. Keep both the native turf fixture and captured
custom-shader endpoints out of these renders. Only the
cubemap terrain analyzer option differs.

| Snow pair | Measure | Stock RGB8 MAE | Analyzer RGB8 MAE |
| --- | --- | ---: | ---: |
| 133790 night | Full frame | 11.685 | 6.658 |
| 133790 night | Haze hotspot | 8.760 | 6.002 |
| 133790 night | Foreground | 17.746 | 5.222 |
| 142924 day | Full frame | 8.711 | 8.684 |
| 142924 day | Mountain haze | 8.553 | 8.523 |
| 142924 day | Foreground | 7.430 | 7.477 |

The integrated night win survives the live particle test.
The remainder includes foreground grass coverage and snow and
cloud effects. The phase registration remains a measured
fixed-frame state. Keep the analyzer opt-in with the rain
regression still open. Overall acceptance remains 0/3.
Local paired results are in `snow-combined-cube-analyzer-ab.json`.
[Snow day and night comparison](../../captures/research-figures/snow-live-cube-terrain-analyzer.png).

The 85916 analyzer regression is spatially broader than the
native low-haze alpha mask. Use E13504's accumulated alpha
with a 0.005 cutoff and replicate the valid 640×360 pixels to
full resolution. In the Link-excluded crop, 38,084 pixels
outside the mask account for 65.0% of the increase in absolute
RGB error. The corresponding MAE is 6.735 to 7.137 outside
and 13.082 to 13.340 inside. This prioritizes the rain scene's
shared cubemap input over a new particle multiplier.
Local report: `cube-analyzer-rain-support.json`.

##### Snow-night low haze with dynamic bloom

With the updated sky bake and observed moisture 80,
the largest non-HUD 160×90 cell in the
`compare_presented_baselines.py` report starts at
(800, 360). It contains the low haze bank. Use the
seeded emitter recipe above and enable warm
precipitation in both variants.

| 133790 RGB8 MAE | Stock | Seeded live emitter | Authored ELink + frozen advection control |
| --- | ---: | ---: | ---: |
| Full frame | 13.07172 | 12.20164 | 12.22735 |
| Low-haze core [710,959) × [340,509) | 19.54355 | 9.18014 | 9.47421 |
| [800,960) × [360,450) | 29.56220 | 9.22313 | 9.73593 |

These controls use the updated sky bake. With ordinary precipitation,
one earlier startup PNG was 1.0924 RGB8 MAE from the no-bloom control
and 13.5717 from the repeated bloom-enabled PNG. The saved image
supports a post-process discrepancy, with the responsible stage open.

Refresh the JP v208 ELink bake with `bake --only elink` against the base
and update content. In `Player_GameRom/FieldEnvEffect_Plus`, the
`ヘブラ氷雪` branch reaches call 184 when the mean of the four world wind
speed samples exceeds 5. The generic Snow branch has a 04:30–07:30 time
condition, outside this frame's 04:00. Bevy's generic `Time` follows virtual
time, which is paused for the snapshot. Initialize the four samples
from the active climate and weather's settled wind speed while paused.

Replace the manual emitter origin and emission flags in the seeded
recipe with `--player-haze-root -3678.01881647,249.5296783,-2803.25252827,-54.328961774,0`.
ELink spawned the live emitter at (-3677.6707, 254.52968, -2803.5024)
with emission multiplier 0.500 and produced 40 particles after 199 ticks.
The seeded and authored outputs differ by 0.28216 RGB8 MAE across the
frame. Both still use the frozen advection control
`BOTW_FIELD_HAZE_WARM_WIND=2.72773071,2.72773071,-1,0`.
Dropping that control gives 15.41190 full-frame and 20.02403 low-haze
core MAE. The remaining wind problem is to reconstruct the filtered
speed and direction supplied to particle simulation at this scene state.
This A/B validates the authored trigger and placement with controlled
advection. Foreground snow cover remains a separate residual.

All six ordinary registered snapshots with the old ELink bake
retain identical PNG SHA-256 hashes after the trigger change.
The six existing render ELink tests pass.

The public [Switch world manager source](https://github.com/zeldaret/botw/blob/master/src/KingSystem/World/worldManager.cpp#L234-L275)
selects direction by climate and multiplies climate WindPower by its
runtime multiplier before overrides. Use it as a lead for world wind,
with the Wii U particle-manager filtering and captured wind state
verified independently.

For 133790, cross the two mapped speed settings with the two horizontal
wind directions. Keep seed, emitter, precipitation, camera, warmup and
display path fixed. Speeds are unitless outputs of the particle lookup
table, and directions are world XZ unit vectors.

| Mapped speed (both filters) | XZ direction | Full RGB8 MAE | Low-haze core MAE |
| ---: | --- | ---: | ---: |
| 2.72773 | (-1, 0) captured | 12.22735 | 9.47421 |
| 2.96000 | (-1, 0) captured | 12.40743 | 8.08377 |
| 2.72773 | (0, 1) viewer startup | 14.57578 | 18.88963 |
| 2.96000 | (0, 1) viewer startup | 14.52262 | 18.66839 |

The direction accounts for the larger visible error over these settings.
The nominal mapped speed improves the core and worsens full-frame MAE.
Keep the native direction as a registered control. Automatic
reconstruction of the historical climate wind direction remains open.
The public [Switch WindMgr declaration](https://github.com/zeldaret/botw/blob/master/src/KingSystem/World/worldWindMgr.h#L8-L17)
has no filter implementation to carry over to Wii U.

With the same updated bake, add only `--snow-turf-probe` at the default
64 candidate budget. In foreground ROI [245,559) × [470,689) it lowers
133790 RGB8 MAE from 17.82251 to 16.04822 and full-frame MAE from
12.22735 to 11.50466 with the authored haze and captured-wind control.
The 142924 registered day holdout uses moisture 60 and the registered
cloud shadow offset. Turf increases its ROI error from 8.61924 to 8.67205
and full-frame MAE from 11.43022 to 11.48161. Retain the opt-in flag.
Use the native DrawTurf tile selection and bin prefixes to explain
terrain coverage before changing the default candidate budget.


##### Snow-day DrawTurf submission and per-draw uniforms

For 142924, export E5107–E5329 with
[read_turf_draw_ranges.py](../../tools/research/read_turf_draw_ranges.py).
Use `BOTW_TURF_ANCHOR=5158` and `BOTW_TURF_RANGE=5107,5329`.
The raw RenderDoc vertex usage list reports each event twice. The
extractor deduplicates by event ID and exports 75 draws, 18 tiles
and 2,860 triangles. Ten tiles use one unsorted prefix each. Eight
tiles use 65 Morton bin draws. For each of the eight, the observed
prefixes admit a common tile ratio `r` where
`n = floor(r * bin_capacity)`. Of 63 unsubmitted bins in those
eight tiles, 50 would yield a nonzero prefix even at the lowest
compatible ratio. Submission therefore uses an additional spatial
selection step. Its criterion remains open. One counterexample to
monotone radial density is (-3678, -2808), whose ratio is about
0.0112 at 4.27 m camera-to-tile-centre XZ distance, followed by
(-3678, -2811) at about 0.1152 and 4.98 m.

Run `verify_turf_templates.py --draw-ranges <report>` to regenerate
the packed templates, check their digests and audit these intervals.
Cemu's public [v208 DrawDistance pack](https://github.com/cemu-project/cemu_graphic_packs/blob/master/src/BreathOfTheWild/Mods/DrawDistance/patch_DrawDistance.asm#L52-L54)
patches one grass parameter. The same address contains 1000.0 in
the local JP v208 RPX. This is a separate lead. The measured
per-tile ratios and the bin selection need their own CPU trace.

Use `make_turf_range_fixture.py <report> <fixture> --events 5107 5329`,
then supply `--turf-fixture <fixture>` to the registered day renderer.
The fixture uses the original draw ranges and uniforms as controls.
The viewer regenerates the vertex stream and samples its own terrain.
The fixture readout derived from fresh replay is byte-identical to
the readout derived from the earlier deduplicated report.
Set `--legacy-style` on fixture generation to use the former default
half-width 0.012 m and length scale 0.1. The authored replay uses
0.017 m and 0.2, plus per-draw base and tip colors.

Compare presented RGB8 against the original in ROI
[140,545) × [470,685). Compute turf effect masks independently on
each side by subtracting the corresponding no-turf image and testing
max abs RGB8 delta > 5. Use `snow-142924-without-turf.png` from the
native DrawTurf discard test for the Wii U subtraction.

| 142924 viewer setting | Full RGB8 MAE | ROI RGB8 MAE | Effect mask pixels | Effect mask IoU |
| --- | ---: | ---: | ---: | ---: |
| Registered without turf | 11.43022 | 8.41252 | 0 | 0 |
| Baked 64-candidate probe | 11.48161 | 8.46207 | 1,811 | 1.76% |
| Regenerated template, legacy style | 11.59538 | 9.05000 | 6,763 | 10.69% |
| Regenerated template, per-draw uniforms | 11.88405 | 9.99727 | 17,921 | 20.37% |

Native effect mask: 15,771 pixels at the same threshold. The per-draw
replay visibly restores the clump silhouette and improves mask
alignment. Its higher RGB8 MAE and limited overlap still require
tracing ground summary placement, the terrain under the blades and
the turf G-buffer output. Keep this diagnostic off in normal runs.
A diagnostic screen-space translation, scored before any change to the
registered camera, raises effect mask IoU from 20.37% to 39.08% at
(-1, -16) px. The independent no-turf comparison also favors an upward
translation, at (-4, -18) px, where its ROI MAE drops from 6.11858 to
5.22193. Both shifts use full-image shifted crops inside the ROI and
are fitted to the same frame. The common direction motivates tracing
terrain projection and height on both sides before fitting a blade
offset. The translated controls are excluded from baseline acceptance.
The Snow pair still awaits independent conformance.


##### Snow foreground camera and terrain height attribution

Use native D32 before turf (142924 E5106), after turf (E5329),
and at Field Expand in both snow frames. Resolve D32 from the
DrawTurf depth target. Native Expand itself binds the half-size R32
depth derivative. The original Vulkan viewport is (0,720,1280,-720).
The original uses forward depth with near 1 m and far 25,000 m, so
positive camera-axis distance is `25000 / (25000 - 24999 * D32)`.
The viewer uses reverse-Z with infinite far, giving `1 / D32`.
Apply the native DrawTurf view and projection uniforms to unproject
the original. Use the registered viewer pose and the 50° FOV to
project the same world points back.

Restrict the comparison to [140,545) × [470,685), day class 4,
RT3 alpha flag bit 0 set, distance below 50 m, equal end-of-geometry
depth across day/night within 0.02 m, and matching before/after
turf and final depth. In this cohort the 840 original depth values
are identical across day/night. Native Pixel History at four of five
initial, less restrictive sample points returned no current-frame
writer. The one attributed point was in native DrawCross and is
outside the final terrain-flag cohort. Use the final attachments as
an observation of the rendered surface. Direct writer attribution
for every pixel remains open.

The registered position differs from the inverse of the original
view matrix by 0.23 mm. The maximum basis-component difference is
9.69e-8. The native FOV recovered from the projection is 50.000005°.
Reprojecting the 840 near points into the viewer gives mean image
displacement 0.04264 px and absolute P90 0.05030 px. The shared
upward shift in the diagnostic images is much larger.

| Same pixel ray, 840 samples | Mean absolute depth difference | Mean absolute world-Y difference |
| --- | ---: | ---: |
| Native night vs native day | 0 mm | 0 mm |
| Viewer edge-aligned night vs native day | 273.2 mm | 165.8 mm |
| Viewer centered 128 night vs native day | 222.1 mm | 134.8 mm |

The viewer is lower on these rays. Evaluating its LOD7 heightfield
at the native hit XZ gives ~10 cm MAE for centered 128. An offline
XZ phase search and a constant Y offset both reduce that error
below 11 mm on two subregions of the same image. Those fits cannot
distinguish the mechanisms on this patch. Keep the camera and
terrain settings registered while checking the height inputs.

Sample native near-terrain draws E6242, E6266, E6323, E6328 and
E6331 to compare source heights. Their world patch span is 62.5 m.
The vertex shader reads mip 1 of layer 7 in the 1024² R16_UNORM
atlas and can sample mip 2 of layer 7 for geomorphing. Use the
observed per-draw transforms and bilinear repeat addressing.
Round the filtered height to an R16 code before scaling to 800 m
in the CPU check. The resulting world-Y MAE against native
post-VS is 0.04–0.44 mm in the measured near cohort, with a small
number of one-code differences. E6266 uses the secondary source
for 32 of its 272 vertices, with a maximum blend weight of 0.08413.
The other four samples use only the primary source. A shader
morph change cannot explain the common error on the unmorphed draws.

At those same world XZ positions, the native primary atlas sample
differs from the centered baked LOD7 source by **5.93–9.61 cm MAE**.
An XZ phase fit of (+0.1875,-0.0625) m trained on E6242/E6266
reduces the held-out E6323/E6328/E6331 errors to **1.86, 2.43 and
0.40 cm**, respectively. This fit is specific to the snow patch
and does not identify the atlas writer. Trace the layer-7 mip-1
population from terrain tiles and reproduce its coordinate transform
before using a corrective offset in the renderer. RenderDoc lists
1,228 VS and 12 PS reads of this atlas and no recorded write.
Both layer-7 mip digests are unchanged at E0, E1, E6242 and E6331.
Use the initial atlas as an oracle and match its texel contents to
the game's height resources. This recording cannot show how it was
populated before the frame.

Local evidence is in `snow-registration-geometry`, including
`native-depth-report.json`, `snow-terrain-surface-audit.json`,
`native-day-height-draws.json`, and `snow-terrain-atlas-vertices.json`.


##### Snow frozen-topology terrain depth replay

For Snow 133790 and 142924, replay the SHA-verified terrain mesh
exported from the selected viewer capture at all 2,395 foreground
and 65 holdout rays in the shared eroded, no-Turf class-4 cohort.
Use the recorded camera and interpolate reciprocal eye depth in
screen space. The submitted mesh reproduces viewer D32 within
2 mm at all rays (0.38 mm foreground and 0.51 mm holdout MAE).

With the submitted triangle indices and XZ coordinates frozen,
replace world Y by samples of the verified native day layer-7
atlas at the vertices. Mip 1 raises native eye-depth MAE from
16.67 to 36.48 mm in the foreground and 15.69 to 34.61 mm in
the holdout. Mips 0 and 2 also worsen both regions. Resampling
the viewer clipmap under the same control reproduces baseline
depth error within 0.15 mm MAE in both regions. This rejects a
height-only atlas swap on the submitted topology. The original
vertex placement and geomorph are separate questions.

Run local `score-snow-foreground-mesh-replay.py` in the startup
diagnostic workspace. It verifies mesh and height payloads,
checks an analytic sloped triangle, and emits
`snow-paired-foreground-mesh-replay.json`. The next comparison
uses depth-matched class-4 interiors to trace photometric error
through the G-buffer and Field Expand.

##### Snow lower-slope normal sensitivity

Snow day has 3,127 class-4 lower-slope samples with registered
pre-Bloom HDR, a 5 mm depth gate, and identical viewer G-buffer
material bytes across two archives. Albedo substitution as an
all-light scaling proxy changes opaque linear RGB MAE from 0.07778
to 0.07650. The analogous clamped Lambert cosine proxy gives 0.03245,
or 0.03768 at 50% strength. A spatially constant mean cosine ratio
worsens it to 0.09452. The underlying normal residual is spatially
structured. Isolate the direct diffuse term before predicting a
live normal correction. In the audited night cliff and upper snow
crops, matching depth reaches viewer class 0, which calls for a
forward material comparison. Use `score-snow-paired-material-transfer.py`
with the local stage archives and inspect the cohort counts first.

Cross-check the day cohort with the archived prior-height A/B using
`score-snow-normal-overlap-support.py`. The 668 matching rays in
the native DrawStone footprint account for 72.6% of the all-light
Lambert proxy gain. Their recorded HDR MAE falls from 0.20602 to
0.07931. The 2,313 rays more than two pixels outside the footprint
have zero prior coverage, unchanged normal RGB and about 0.04328
HDR MAE in both A/B arms. Use those rays as the no-overlap control
when testing terrain base and detail normals separately.

Use `score-snow-depth-normal-separation.py` to reproduce geometric
normal estimates in the no-overlap control. The native/viewer
finite-difference slopes differ by 0.44° median at three stencil
radii, while final RT3 differs by 2.20° at the one-pixel radius.
The measured slope substitution leaves 2.26° median. These
geometric estimates are distinct from interpolated vertex normals.
The verified native primary atlas itself differs from native final
RT3 by 2.80° median and 7.18° P90 there. Two fresh E10403 day
readbacks use disjoint crops chosen before seeing native normal
values. The slope-delta proxy improves the median RT3 angle
(3.04° to 1.99°, 3.16° to 2.47°), but worsens opaque RGB MAE
under the Lambert proxy. Using measured final native RT3 improves
both regions under the same proxy. Run
`select-snow-terrain-normal-holdouts.py`, export with
`Replay-NativeSoftware.ps1 -Frame 142924 -MemoryAdapted
-MeasureSnowRock -SnowTerrainNormalHoldouts`, then add
`--holdouts` to the scorer. Night lacks equivalent registered
class-4 support under the selection rule.

Run `Run-SnowFog01CadenceProbe.ps1 -FieldDirectAudit` for
`stock`, `only`, and `omit` to measure direct diffuse itself.
`score-snow-field-direct-audit.py` checks identical D32,
G-buffer, half-resolution lighting and late-composite inputs. It
subtracts late scatter from the isolated arm and checks closure
against stock minus omit. P99 error is below 0.000733 linear HDR
on each of the three dry terrain crops. Substituting native RT3
only in the cosine multiplier approximately halves display-input
HDR error on the discovery crop and cuts it by over two-thirds
on both holdouts. This quantifies a direct receiver correction
using native reference normals. A matching viewer-side normal
producer and broader day/night coverage remain unverified.

For the full-frame day control, add `-SnowFullFields -SnowFullNormals`
to the native rock replay and pass `--full-frame` to the direct
audit scorer. The full RT3 matches all verified crops. The measured
component closes on 14,747 qualifying pixels, with 0.04222 to
0.01842 pre-Bloom HDR MAE for its cosine substitution. Applying
only the modeled tone delta to the selected environment changes
RGB8 MAE from 4.80967 to 4.78278. Perfect color on the registered
cohort could remove at most 0.07366. Prioritize a larger receiver
family before changing the shared normal producer.

The shared forward-receiver ranking uses exact paired camera
depth and viewer lane across two readback archives. The resulting
25,576 Snow pixels are native class 4 and viewer class 0. On this
same support, substituting the native opaque HDR decreases
linear HDR MAE by 0.00815 in day and 0.00075 at night. Rebuilding
the native night E13868 composite from its recorded depth guides
closes to 0.000853. Night HDR MAE declines from 0.01011 to
0.00216 with only native scatter and barely moves with only
native transmittance. Use `rank-snow-paired-forward-support.py`
and `score-snow-ranked-night-composite.py` to reproduce.

The FieldHaze source/guide cross in
`score-snow-ranked-fieldhaze-factors.py` leaves top-tile scatter
MAE at 0.01503 after replacing the guide footprint and below
0.000008 after replacing the reduced source. A gain measured on
that tile worsens the rest of the matched footprint. Fragment
counts already agree on that tile, and substituting measured
per-fragment material opacity improves material-sum MAE from
0.01377 to 0.00162. The existing same-frame UV phase change
improves scatter in both archives but leaves about 0.01085 MAE.

The post-discard `-UvRamps` and `-NativeUvRamps` probes expose
fractional U, fractional V, and alpha per texture slot. On
1,643 registered Snow night single-fragment half pixels, the
baked mip-0 linear-repeat model predicts measured alpha deltas
from the two UVs with 0.00231 and 0.00144 MAE, against observed
slot-alpha differences of 0.03987 and 0.02221 MAE. The first
ranked tile only has matched overlapping fragments. Its mean
wrapped ramps require a per-particle follow-up. Reproduce with
`score-snow-fieldhaze-uv-ramps.py`.

##### Tarrey right-road tone and Bloom bracket

Use native `-MeasureTarreyTone` exports and the viewer's
`BOTW_CAPTURE_POSTFX_TONE=1` sidecar from `Run-TarreyMapleWind.ps1`.
The closure scorer `score-tarrey-road-postfx.py` compares the
actual curves, exposures and Bloom with a symmetric input
substitution. Night road overbrightness chiefly enters through
scene HDR, (+12.27,+9.01,+6.11) signed RGB8, with Bloom
(+3.49,-1.34,-0.96). Both runtimes use the same curve parameters
and the viewer exposure multiplier is 1. The brightest native
quartile drives the negative mean HDR residual. The darkest
quartile still displays +32.32/+27.48/+27.08 RGB8 when processed
with the native Bloom and curve. Continue with depth-matched
opaque and reduced composition on those pixels.

##### Tarrey right-road reduced composite bracket

The serial native `-MeasureTarreyReducedBracket` exports record scene
HDR immediately around reduced composite together with its scatter,
transmittance and depth guides. With 6,029 common registered road
pixels, a native pre-reduced RGB substitution lowers the measured
pre-tone error from 0.09018 to 0.01572 linear HDR MAE in day and from
0.07274 to 0.01862 in night. On the darkest native night quartile,
the native pre-reduced substitution lowers 0.04975 to 0.02293 and a
scatter substitution alone lowers it to 0.02731. The viewer input is
inferred; direct viewer captures are needed to locate the remaining
upstream error and evaluate its full-frame footprint. Reproduce with
`score-tarrey-road-reduced-bracket.py` and the `toneaudit` captures.

##### Tarrey measured opaque HDR

`BOTW_CAPTURE_OPAQUE_HDR=1` provides a same-run opaque RGBA16F/D32
boundary before transparent drawing. The native class-4, depth-matched
right-road residual is already present here, with linear HDR MAE
0.10481 day and 0.07423 night. The recovered viewer pre-reduced input
agrees with this opaque snapshot within 0.00032 MAE on both road cohorts.
A native opaque substitution through frozen viewer PostFX improves
the right road at both clocks. Full environment RGB8 MAE changes from
8.137 to 8.999 day and 5.511 to 3.452 night. This diagnostic selects no
implementation change. Check the final opaque writer on class-0 viewer
pixels and retain day and night full-frame holdouts.

##### Finest height clipmap layer from its parent

Use the complete resident atlas at replay event 1. The Switch port's
[terrain clipmap trace](https://github.com/Jamnrold/botwrecompandroid/blob/main/docs/BOTW-PORT.md#L360-L363)
reports finer layers initialized from the preceding layer, followed by
partial updates. Verify the Wii U relationship directly from the R16
contents. The dimensions are 1024² per layer. Layer 7 spans 125 m
and layer 6 spans 250 m. In the snow viewport cohort, the observed
terrain uniforms imply a parent coordinate of half the child texel
coordinate plus approximately (0.061, 512.057) base texels. Rounding
those offsets to (0,512) works exactly on the interior when the filter
result rounds half up.

Across the whole texture, each axis has one wrap seam. For a child
texel center `(i+0.5, j+0.5)`, divide by two and add an integer
parent offset. Add 512 on each axis when its child texel is on or
beyond that axis's seam. Apply modulo 1024 for parent repeat
addressing. The four bilinear weights are integer multiples of 1/16.
Add 8 to the uint32 weighted sum and divide by 16 using truncation.
Using ties-to-even misses 46,005 half-code values in the snow
control, whereas half-up matches every examined texel.

| Wii U pair | Parent offset at child texel (0,0) | Child X/Z seams | L7 M0 exact per frame |
| --- | --- | --- | ---: |
| Tarrey 4188 / 12902 | (0,512) | (61,597) | 1,048,576 / 1,048,576 |
| Hillside 78333 / 85916 | (0,512) | (28,289) | 1,048,576 / 1,048,576 |
| Snow 133790 / 142924 | (512,0) | (126,45) | 1,048,576 / 1,048,576 |

Use the first capture's seams and offsets unchanged in the second
capture of each pair. These are still fixed cameras. With the same
algorithm, the complete snow-day layer 6 is exact from layer 5 at
offset (512,512) and seams (827,274). Applying a simple parent model
to lower atlas layers leaves texel discrepancies, including 79.2%
exact for Tarrey layer 6 and 86.6% for Hillside layer 6 under the
tested seam model. These controls explain the finest layer, with
live seam selection and coarse-layer population still open.

The raw parent repro uses
[check_height_atlas_parent.py](../../tools/research/check_height_atlas_parent.py).
For snow, pass the layer-6 and layer-7 M0 exports in that order,
then `--source-offset 512 0 --wrap-at 126 45`.
The existing integer 2×2 mip reduction reproduces M1 onwards once
the M0 contents are correct. A single E1 layer-5 M0 input reproduces
layers 6 and 7 at the measured snow seams, and all 1,392,640 layer-7
texels across M0–M3 are exact. This test uses captured parent texels as
an oracle. The independent renderer still needs to synthesize the
parent layers from game data.

The direct [HGHT comparison](../../tools/research/compare_height_atlas_tile.py)
fits a source phase over a 10×10 m square and keeps it frozen for
the holdouts. In the snow L7 M0 near holdout the centered LOD7 source
scores 7.32 R16 codes MAE. A 255-interval source with fitted offsets
(+0.5,-0.125) source texels reaches 0.916 codes, then worsens to 14.90
codes at 27–50 m in the same tile. On hillside the same snow offsets
give 6.84 codes in the near holdout, versus 0.709 for the centered
source. Keep the phase fit as a local diagnostic. On alternating
4 m snow patches, an XZ-gradient-only model leaves 8.9 cm MAE on
low-slope holdouts. A three-material intercept model leaves 1.2 cm.
This establishes an additive residual on that cohort and leaves its
attribution open. The observed parent upsample gives an exact account
at layer 7 without requiring a per-material adjustment in that step.

Rerun the six ordinary registered snapshots with
`-TerrainCenteredGrid 64 -ObservedMoisture -CaptureCubeFace 0`
and the dynamic bloom bakes. Five full-frame RGB8 MAEs improve.
Snow night worsens from 13.01027 to 13.22711 and its foreground
ROI from 17.80844 to 18.31907. Snow day improves from 11.43022
to 11.37587 full-frame. Keep the geometry control explicit.
No pair has passed integrated visual acceptance on this evidence.

Local reports are `snow-registration-geometry/paired-atlas-parents/
paired-atlas-parent-results.json`, `clipmap-chain-seams.json`
and the six `*-wrapped-parent-match.json` files. The comparison with
one fixed parent quadrant is illustrated by `clipmap-parent-holdouts.png`.


##### Predicting the height clipmap window from the camera

In the near terrain VS draws with a 62.5 m patch, the secondary
layer-7/mip-2 transform addresses the complete 125 m window. Its
offset is `ufBlock_var[7].zw`. Use `floor(1024 * offset) mod 1024`
for the child seam. The parent quadrant at texture coordinate zero
comes from the world tile after the one containing the 125 m
window's lower bound. Per axis, let
`tile = floor((window_min + 8000) / span)`. The parent offset is
`((tile + 1) mod 2) * 512`. This predicts all 1,048,576 L7 M0
texels at the three fixed camera positions starting from the
resident layer 6.

For the 125 m near window, candidate updates use a world-space grid
step of `125 / 63` m. Starting with the 77229 window and changing
only eye XZ, snap the desired centre displacement to whole steps.
Advance the UV by one sixty-third per step. The four movement
holdouts 97432 and 100801–100803 match the full atlas. In 100801–100803
the eye moves but the window and seams stay fixed. A direct
eye-centred floor with 1023 intervals misses the observed seams.

The cross-scene lattice uses a constant world phase. The original
snow 125 m draw E6009 places both axes at a quarter-step before an
integer lattice point. E6080 (250 m) and E6234 (500 m) use the same
absolute displacement, an eighth and a sixteenth of their step.

```text
step = span / 63
field_origin = -8000 - 125 / (4 * 63)
index = round((eye_xz - span / 2 - field_origin) / step)
window_min = field_origin + index * step
window_uv = (window_min + 8000) / span + 0.5 / 1024
```

Apply the seam and quadrant formulas above. Use
`check_height_atlas_parent.py <parent> <child> --child-span 125
--infer-from-eye X Z`. No seed-frame uniforms or fitted per-frame
seams enter this mode. It verifies all 1,048,576 layer-7 M0 texels
per frame in 4188, 78333, 142924, 77229, 97432, 100801–100803,
46236, 53396, 123839 and 97433. The 250 m form also reconstructs
the complete layer 6 from layer 5 in 142924, including the seams
(827,274). Tie handling exactly on a half-step and the response
during an in-flight coarse-layer update are open.

To separate parent content from window selection, synthesize layer 6
from baked HGHT only. Map its wrapped texels back onto the world
using the 250 m inferred window and the 1023-interval endpoint
scale. Sample the LOD7 source, round to R16, then run the exact
layer-7 upsample. The same 255-interval source for all scenes gives
the following error in a 262² texel region around the eye.

| Frame | L7 M0 MAE (R16 codes) | Absolute P90 (codes) |
| --- | ---: | ---: |
| 4188 | 0.731 | 2 |
| 78333 | 2.629 | 6 |
| 142924 | 2.305 | 5 |

One R16 code represents about 1.22 cm. The 256-centred HGHT
alternative improves Tarrey to 0.476 codes and worsens Hillside to
7.502. Retain the common model as an independent control. These
scores measure the combined parent-content approximation and the
exact upsample, before actual terrain and grass rendering. The next
renderer A/B needs both consumers to share the rendered height
source, then separate post-VS/depth and final-image measurements.

Local reports are in `snow-registration-geometry/clipmap-origin-audit`,
including `origin-groups.json`, `seam-prediction-audit.json`,
`seeded-motion-holdouts.json`, `eye-only-window-holdouts.json`
and `assets-only-parent-seed-audit.json`.


##### Shared asset height in the independent renderer

Use `render_fixed_baselines.ps1 -TerrainClipmapHeight` with
the ordinary registered cameras, observed moisture, dynamic bloom
asset bakes, and cube-face phase 0. The viewer CLI equivalent is
`--terrain-clipmap-height` with a fixed camera and screenshot.
It uses the eye model above to construct the wrapped 250 m
parent from baked LOD7 or its closest available ancestor.
The source samples use 255 intervals. The renderer generates
layer-7 M0 by integer parent resampling, then the near M1 with
the verified R16 box reduction. The fixed snapshot is shared by
mesh positions, mesh slope normals, grass summary roots and the
water ground query. Physical height queries still use the baked
terrain. The last 4 m at the edge blend into the streamed mesh
as a diagnostic boundary treatment.

| Frame | Ordinary RGB8 MAE | Clipmap with original cover RGB8 MAE | Clipmap with shared cover RGB8 MAE |
| ---: | ---: | ---: | ---: |
| 4188 | 13.19431 | 13.27830 | 13.27695 |
| 12902 | 11.73220 | 11.83085 | 11.83017 |
| 78333 | 15.28533 | 15.26792 | 15.28480 |
| 85916 | 8.10743 | 8.05934 | 8.06674 |
| 133790 | 13.01027 | 13.71783 | 12.96051 |
| 142924 | 11.43022 | 11.20675 | 11.18232 |

Read the viewer's full D32 input at Expand E15446 for the
clipmap 133790 snapshot. The RenderDoc launch produced the same
PNG hash as the ordinary launch. For the same 840 native
terrain depth samples, mean absolute world-Y error drops from
165.8 to 21.0 mm, and camera-axis depth error drops from 273.2 to
34.8 mm. This is a geometric gain with a regression in the
unmasked presented image.

Keep the known per-draw DrawTurf fixture fixed to isolate height
on 142924. The grass effect-mask IoU increases from **20.37% to
33.24%**. Foreground ROI RGB8 MAE falls from 9.997 to 8.083 and
full-frame MAE from 11.884 to 11.343. The native fixture contains
draw metadata as before. Both geometry runs generate blades from
templates, with the new height built only from baked assets.
With no DrawTurf fixture, the same snow-day foreground falls
from 8.413 to 7.328.

For 133790 add the measured wind, precipitation warmup, the
authored haze trigger and the independent snow-turf probe.
Switching the shared height in that matched configuration
increases full-frame RGB8 MAE from 11.505 to 12.191 and the
[140,545) × [470,685) ROI from 15.836 to 17.539. The night
regression persists with both effects.

Read back the ordinary and clipmap-only renderer stages for 133790.
Within the same ROI, Expand and Direct Shadow are unchanged. Mean
PreShading Shadow.a (sky openness) increases by 0.05190 on a 0–1
scale, while the mean linear Diffuse RGB increases by
(0.00832, 0.01517, 0.01543). The mean Scene Compose RGB delta is
(0.00207, 0.00383, 0.00390). The brightness difference is already
present before HDR Compose. This comparison holds the renderer's
original sky-cover ground source fixed while changing the visible
surface. It does not measure the difference against native sky
openness.

The viewer's top-down sky-occlusion pass originally sampled the
baked terrain directly. It now samples the same blended visual
height as the near surface when the diagnostic is enabled.
With this single change, the 133790 foreground ROI goes from
19.599 to 17.744 RGB8 MAE (ordinary 17.808). The 142924 ROI
goes from 7.328 to 7.433 (ordinary 8.413). The remaining frames
move by less than 0.02 full-frame RGB8 MAE compared to the
clipmap-only run. The result supports keeping the same ground
source for both passes. Live atlas updates and the native
sky-cover reference position remain open. The clipmap remains
opt-in.

Repeat the 133790 warm comparison with the ELink rebake
(`snow-elink-alpha-assets`) and the same authored haze trigger,
wind control and 64-candidate snow turf. The shared cover lowers
full-frame RGB8 MAE from 12.191 to 11.430 and the same foreground
ROI from 17.539 to 15.790. The ordinary-height warm control with
haze and turf scores 11.505 and 15.836 respectively. The log for
each repeat confirms that Player_GameRom spawned FieldHaze_Plus.

For a diagnostic upper bound on the cover input, replace the
live quarter-depth texture and its corner with the native values.
RenderDoc verifies 96×96 R16_UNORM PS12 at E11964 (133790) and
E11337 (142924), matching both fixture files byte for byte. Both
use the measured XZ corner (−3774, −2898) m.
With the shared height active, native cover changes night ROI
RGB8 MAE from 17.744 to 17.337 and full-frame MAE from 12.961
to 12.782. On the same-camera daytime holdout the ROI changes
from 7.433 to 7.459 and full-frame MAE from 11.182 to 11.185.
The night gain is smaller than the original live height-source
correction. Keep this substitution as evidence and prioritize
the missing foreground effects over fitting the remaining cover
error on this pair.

Local evidence is in `snow-registration-geometry/live-height-clipmap-ab`,
including the six PNGs, `clipmap-snow-ab.png`,
`day-turf-height-ab.json` and `snow-night-haze-turf-height-ab.txt`.
The stage comparison is `stage-ab/snow-clipmap-stage-deltas.json`.
The shared-cover follow-up is in `shared-cover-six`.
The native-cover control and its bound-texture check are in
`native-cover`.
The six-frame image comparison and highest-error cells are in
`shared-cover-six/baseline-residuals.png` and
`shared-cover-six/baseline-residuals.json`.

##### Snow-day DrawTurf coverage and color

Use the same venue, height and sky cover for the no-turf screenshot,
the baked-snow turf probe, and `--turf-fixture day-replayed-fixture.json`.
At [140,545) × [470,685), the native DrawTurf discard A/B changes
15,771 pixels by more than 5 RGB8 codes in at least one channel.
The baked-snow probe changes 1,763 pixels and shares 352 with the
reference (2.05% mask IoU). Its mean effect on that overlap is
(−0.45, −2.31, −3.49) RGB8, while the native effect is
(15.19, 13.59, 13.59). The template with native draw ranges changes
16,258 pixels and shares 7,999 (33.29% IoU). Its brightening is
visible, with both missed and additional strands.

In the separate RenderDoc geometry comparison, the template writes
15,010 foreground depth pixels, versus 16,011 native, with 7,982 in
common (34.65% IoU). Within the overlap, 4,328 pixels agree in
camera-axis depth to 2 cm. Albedo MAE is 14.32 sRGB8 codes across
the overlap and 6.56 sRGB8 codes on the tighter depth cohort. The
overlap changes with the threshold and is not a blade-identity match.
Bring the projected blade coverage into agreement before tuning color
on the broader overlap.

The per-pixel presented effect residual contributes 3.69 RGB8 MAE
through the missed and additional mask pixels together. The shared
mask contributes 1.06 RGB8 MAE. Adding the original's display-space
on/off delta to the viewer base would reduce ROI MAE from 7.433 to
4.916. This last result is a display-space attribution control.
It uses original pixels and is excluded from acceptance.

Evidence is in `turf-shared-cover-followup`, including
`turf-attribution.png`, `turf-attribution.json` and
`snow-turf-ab.json`. The replay command uses
`validate_snow_turf.py` with `BOTW_SNOW_TURF_VIEWER` set to the
renderer capture filename. The independent probe needs a live
template selector and its size and material inputs before another
candidate-count sweep.

##### Snow-day near conifer residual

The upper-left 160×90 cell at (160, 0) contains both conifers and
some HUD hearts. Exclude the heart band y=[27,74) for the local
ranking. The cell remains the largest snow-day scene residual at
42.59 RGB8 MAE. Of the remaining 6,880 pixels, 5,995 have native
RT0 class 7. Their signed independent-minus-native RGB delta is
(−16.04, −10.42, −5.11). The 178 class-7 pixels whose camera-axis
depths agree within 5 cm retain 32.31 RGB8 MAE. This is a depth
cohort. Primitive identity has not been established.

At the registered camera, `BOTW_NO_FAR_TREES=1` changes no
pixel in the cell by more than 5 RGB8 codes. `BOTW_FAR_TREES_ONLY=1`
changes 13,958 of the full cell's 14,400 pixels at that threshold.
Those settings distinguish the viewer's near meshes from its
billboards. The viewer's class-7 attachment has no writes in the
cell because it shades object foliage through the hybrid path.
The D32 values and presented image still show the meshes.

Native RT1 Pixel History at five HUD-free class-7 pixels finds
E4260, E4287 and E4289. All use the same fragment SPIR-V
(SHA-256 `40555e3e6e8be955748e363ec1533df642f111c906960a0ada7d561b144ddbf0`).
The inputs are PS3 BC3_SRGB 512², PS4 BC1_UNORM 256² and
PS6 BC4_UNORM 512². The fragment reads PS6 for alpha discard
and writes class 7 with zero RT1 alpha. On E4260, the baked
snow-conifer albedo-plus-mask texture matches the captured mip 0
mask exactly at all 262,144 texels. Its decoded sRGB albedo
differs by 0.44 codes MAE using the CPU BC3 decode. Both full and
low snow-conifer asset families share the texture. Exact index
comparison resolves the mesh source to `Obj_TreeConiferous_A_Snow_01`.
E4260 matches the 630 indices of `B19__Mt_Treeleaf_00`.
E4287 and E4289 match the 696 indices of `A21__Mt_Treeleaf_02`.
The model also contains reindexed levels with the same connectivity.
The viewer actually submits both index sequences in its 142924
capture. The camera-pass candidates include E12879/E14560
(630 indices) and E12903/E14584 (696). Among the five native
checkpoints, depth Pixel History finds the 630-index draw at
(215,16) and the 696-index draw at (285,79) changing depth.
This identifies viewer replay events. It leaves instance and
primitive identity open for a matched shading comparison.

Use `turf-shared-cover-followup/tree-lod-ab.png`,
`native-tree-writers.json`, `tree-leaf-asset-comparison.jsonl`,
`tree-index-matches.json` and `viewer-tree-writers.json` for
the local readbacks.

##### Snow conifer vertex wind attribution

Pair the three draws by their full index sequences and compare
post-VS clip positions in triangle-index order. Read each viewer
instance separately with RenderDoc `GetPostVSData(instance, 0, VSOut)`.
The first argument selects the instance and the second selects the
view. Convert both native and viewer clips with their respective
viewport signs. Event IDs shift across viewer recaptures, so resolve
the viewer draws by index payload and viewport.

| Native event | Viewer event and instance in recapture | Mean projected vertex error | Mean view-space depth error |
| ---: | --- | ---: | ---: |
| 4260 | 12883, instance 2 | 16.53 px | 0.503 m |
| 4287 | 12891, instance 2 | 19.51 px | 0.614 m |
| 4289 | 12891, instance 0 | 22.72 px | 0.594 m |

Use the baked GLB positions at those same indices. Apply native
VS uniform rows 0, 5, 3 as the object-to-world transform and rows
6–8 as world-to-view. This static pose matches the viewer within
0.218, 0.230 and 0.216 mm mean Euclidean distance. The native
post-VS poses move 0.619, 0.746 and 0.725 m from that pose.
Estimating a single rigid transform left 0.285–0.355 m mean
residual on withheld unique vertices. The geometry residual is
per-vertex deformation.

Extract the two native VS variants and round-trip them with
SPIRV-Cross Vulkan semantics and glslang. The round-trip matches
the original presented RGB8 pixels and all three indexed
post-VS screen positions exactly. In a second replay replace
only `R9f.y = (-R1f.w) + 1.0` with `R9f.y = 0.0`, where
`R1f.w` is `attrDataSem12.a` decoded as UNORM8. With wind
suppressed in those two shader variants, the independent viewer's
HUD-free conifer crop drops from 42.594 to 16.613 RGB8 MAE against
the native control. Full-frame MAE drops from 11.182 to 10.151.
These are native replay controls; the regular native frame remains
the visual target.

The native vertex weight covers the full interval [0, 1].
The tree uses two directional LOD-0 samples of the 320×64
R16_FLOAT swell map. Its sampler uses U wrap, V mirror and linear
filtering. The baked leaf primitives currently omit the source
vertex color stream because their fragment color does not use it.
Carry the wind weight separately from `COLOR_0` so existing
materials and UV blend behavior can be preserved.

Run [verify_conifer_wind.py](../../tools/research/verify_conifer_wind.py)
with the local readback directory and baked models directory.
The CPU implementation matches the native deformed positions
within 0.232, 0.251 and 0.239 mm mean Euclidean distance on the
three draws. Form the seed with one float32 rounding after
`model_row0.x + 0.414213568 * model_row0.w` and before `fract`.
The bend amplitude combines `1 - color.a` with material gain
and procedural harmonics. Multiply each swell channel by its own
XZ direction before blending the horizontal offsets. Use the
blended scalar swell, before projecting it onto the direction
basis, for the vertical sag `-max(0.16 * bend³, 0)`.
Using the projected X displacement in that cubic term gives a
0.070–0.115 m residual. This sample verifies the shader math
with captured wind state. The renderer still needs the native
vertex weights and a live wind-state producer.

Inspect `Model/Obj_TreeConiferousSnow_A.sbfres` with
`botw-formats/examples/model_info.rs` and `ALL_OPTIONS=1`.
The native `Mt_Treeleaf_00/01/02` materials enable
`uking_enable_wind_vtx_transform`, select channel `41`, and
set `uking_wind_vtx_transform_intensity=0.15`, equal to the
captured uniform. Their coreinfo, normal lock, lie and height
flags are zero. Some trunk materials also enable channel `41`
with intensity 0.1. Use these authored conditions when selecting
the verified variant instead of filtering by the leaf name.
The constant values in VS rows 1 and 2 have the same layout as
`GrassWind::environment()` entries 32 and 33. Confirm their
native writer and the screenshot clock initialization before
using the registered day state as a holdout.

Local scripts and results are in `turf-shared-cover-followup`,
including `align-tree-draws.py`, `tree-rest-pose.json`,
`tree-clip-matches.json`, and `tree-wind-image-ab.txt`.
Reproduce the live bend before fitting sampled mip, normals or
lighting on the same leaves.

##### Independent render with the conifer wind vertex program

The bake retains channel-41 weights as `_WIND_WEIGHT` in the GLB
and the authored intensity in its material extras. The two
matched index sequences have exactly the original
`1 - attrDataSem12.a / 255` weights at all 630 and 696
indices. Their color attributes stay absent. Older GLBs omit
both wind fields and still load.

The opt-in renderer uses one wind deformation in the object
color, depth/prepass and shadow vertex paths. Material intensity
is static. The existing world wind sends the changing values
through the shared look texture, with separate high and low
half-float terms. The procedural swell texture is generated by
the viewer. The render does not consume native geometry or
native swell readbacks.

Use `BOTW_OBJECT_WIND=1` with the shared height and the ordinary
registered settings. Re-bake the two snow conifer model folders
only. For controls, set `BOTW_OBJECT_WIND_STATE` to the two
native VS vectors. Use the same image crop as above with the
hearts masked out:

| Frame | State source | Crop RGB8 MAE | Full RGB8 MAE |
| ---: | --- | ---: | ---: |
| 142924 | Wind vertex path off | 42.594 | 11.182 |
| 142924 | Viewer live wind at startup | 46.133 | 11.372 |
| 142924 | Captured state, independent GPU | 10.747 | 9.936 |
| 133790 | Wind vertex path off | 17.346 | 12.961 |
| 133790 | Viewer live wind at startup | 18.945 | 13.059 |
| 133790 | Captured state, independent GPU | 7.616 | 12.535 |

The snow-day control is
`1,-0.99999994,0,1.0557292,0,0.75404674,0.6568206,1`.
The snow-night same-camera holdout uses the native values from
the bound VS, with phase **1.1519792** and the other seven values
unchanged. These controls register the wind input for each
frame. The current live startup directions and clock do not
reproduce those historical inputs. The wind path remains opt-in.

The intermediate native frame 142624 provides a clock check.
Its wind clock is 4767.499924 ticks and 142924 is 5067.499924
ticks (phase times 4800), exactly 300 ticks apart. Using the
same anchor across the wrap at 9600, frame 133790 is about
4 ticks earlier than the frame-number prediction. The other
seven wind values match exactly across these three frames.
Use the relative-frame rule on the short interval. The
absolute startup offset and the four-tick discrepancy remain open.

In the pinned daytime RenderDoc replay, mean screen-position
error for the three indexed draws is 0.0070, 0.0072 and 0.0090 px.
The prepass and color pass clip positions are identical for
their matched instances. Mean camera-axis depth error is
0.151 mm or less. The `wind_vertex` entry also appears on
three 2048² D32 shadow draws using the same index sequences
(one example is E11370). The captured-launch PNG matches the plain
launch bitwise, and the off PNGs match the original asset bake
bitwise for both frames. All four registered non-snow views
also retain their exact PNGs with the feature enabled and old
bakes supplied.

The local `object-wind-first-render` directory holds the six
renderer PNGs, `day-wind-scores.json`, `night-wind-scores.json`
and `day-pinned-postvs.json`, with a crop montage
`snow-wind-ab.png`. Compare the pinned tree pixels
next for residual normal, albedo and lighting differences.

###### Snow-day conifer depth and radiance attribution

Re-capture the dual-layer albedo control with the registered
wind, exact 09:06:03.814 clock and the same DrawTurf fixture.
The captured and ordinary screenshots are pixel-identical.
The upper-left crop `[220,600) × [0,80)` contains 30,400
geometry pixels. The original hearts still reach this crop.
Exclude anything left of x=355 at y=[27,74). The 24,055
remaining pixels consist of 4,797 class-7 pixels with 12.744
displayed RGB8 MAE and 19,258 class-4 pixels with 4.633 MAE.
The first unmasked comparison reported 21.441 MAE for class 7.
The difference image exposed the HUD contamination through
the shapes of the hearts.

Compare native forward D32 from E10404 with the viewer's
reverse D32 from Expand E11926. Of the 4,797 unmasked leaf
pixels, 4,588 match camera-axis depth to within 5 mm. That
cohort retains 12.555 RGB8 MAE and 94.23% of the crop's
unmasked absolute class-7 color error. Median depth discrepancy
over all 4,797 class-7 pixels is 0.154 mm.
Decode the independent prepass normal from tagged octahedral
RG in R10G10B10A2 and rotate it to view space. Compare it with
the native RGB8 view normal. Median angular error is 2.221°,
P90 is 9.218°, and the cohort within 2° still has 13.665 RGB8
MAE. The [depth-cohort comparison](../../captures/research-figures/snow-day-conifer-depth-and-appearance.png)
shows where the color residual survives the geometry gate.

Native linear HDR at E13238 minus E13229 increases the median
by (0.05664, 0.05859, 0.04688) on the same cohort. At the
viewer's display input E14078, median signed differences from
the original after that composite are (+0.10400, +0.06860,
+0.05994). A light surplus therefore exists in the viewer
before display mapping. The viewer draws foliage after its
terrain Scene Compose, which leaves a zero median at those
pixels. Use the final forward scene HDR for the cross-renderer
comparison.

The matched snow-conifer FMAT in the independent bake has no
crown vector or translucency input. Those two approximations
in the shared leaf shader are inactive here. Native PS E4260
applies its grazing illumination term and vertex color red
to albedo. Red is 255 at all 630 indexed vertices of that
draw. The native half-resolution foliage class 1542 selects
1,228 samples outside the HUD in this crop. E10409 runs PS 120
(`9c0b7031078fba88`), and E11341 runs PS 108
(`fb2e18ae56397ca7`). Read after the foliage writes.
On those samples native Expand.R averages 158.60 out of 255
and viewer Expand.R averages 199.67. Native PreShading Shadow.R
averages 148.76 with the projector applied. The viewer computes
forward foliage lighting separately from its matching Expand
pass. The shared-visibility experiment used the existing
viewer Expand mask instead of its forward cascade sample,
with the same ambient and fog. The daytime depth-matched MAE
increases from 12.555 to 21.462 and the full image increases
from 8.140 to 8.392 RGB8 codes. The night full image changes
from 6.504 to 6.507. The rendering path keeps the original
forward calculation. The patch and A/B reference figures are
retained as diagnostic evidence.

Use the original PS 108 in the 142924 replay to measure how
the three half-resolution inputs affect the same pixels. Recompile
its SPIR-V through GLSL and require the E13229 HDR target to round
trip byte-for-byte. Then independently zero Shadow.R, zero the
primary Diffuse output, or zero Fog RGB and set its transmission
to one. Restore the shader and verify the original HDR bytes
after each arm. The measured change is original minus ablation,
in linear HDR.

| PS 108 intervention | Changed matched pixels | Median change (R, G, B) |
| --- | ---: | --- |
| Clear direct visibility | 3,484 / 4,588 | (+0.240, +0.316, +0.289) |
| Clear primary Diffuse | 4,577 / 4,588 | (+0.031, +0.070, +0.070) |
| Clear Fog and restore unit transmission | 4,578 / 4,588 | (−0.051, +0.000, +0.078) |

These interventions have different effects on the HDR image.
The direct-visibility arm can also change specular that shares
the visibility term. Fog simultaneously scatters light and
attenuates incident radiance. The values characterize this
native frame and do not establish the viewer's component errors.
[Native component isolation](../../captures/research-figures/snow-day-foliage-native-components.png).

The foliage receiver prepass previously packed offset bit 0 as
one for every leaf, following the translucent broadleaf example.
All 4,797 native class-7 pixels in this unmasked conifer crop have
RT1.A = 0 and RT3.A = 0. The renderer's corresponding authored FMAT
also disables transmission. PS 120 gates its one-metre displacement
along the mapped normal on RT1.A bit 1. Pack that bit from the
material's transmission setting instead of using the broadleaf
default. Tagged leaf receiver depth is byte-identical between
the two viewer captures.

With `BOTW_FOLIAGE_EXPAND_LIGHT=1`, opaque foliage uses native-shaped
Expand visibility and its class marker in the forward pass. The
read retains the existing ambient and fog calculations. Other
materials and translucent foliage retain their local sampling.
On 1,159 samples tagged as foliage on both sides, the mean
Expand.R values are 162.74 native, 206.73 with the old receiver flag
and 166.65 with the authored flag. The paired R8 MAE drops from
75.278 to 17.511 codes. Ordinary Vulkan screenshots give the
following result at the registered poses.

| Renderer arm | 142924 class-7 RGB8 MAE at matched depth | 142924 full RGB8 MAE | 133790 full RGB8 MAE |
| --- | ---: | ---: | ---: |
| Previous local shadow | 12.555 | 8.140 | 6.504 |
| Shared Expand with old flag | 21.462 | 8.392 | 6.507 |
| Authored flag, shared Expand | 10.219 | 8.125 | 6.504 |

The corrected replay's D32 agrees exactly with the first viewer
capture. Its displayed RGB8 differs from the ordinary corrected
screenshot by 0.316 codes MAE across the frame. Use the ordinary
screenshots for the image comparison and the replay pair
for intermediate-buffer measurements. Keep nearest half-resolution
sampling and the 17.511-code shadow residual as follow-up items.
The hillside 78333 and 85916 holdouts each change one displayed
pixel with the switch. The shared texture path remains opt-in.
All 252 asset-format, bake and render unit tests pass with six
ignored.

Source context for vegetation separates authored normals,
procedural wind, and lighting. See
[Nintendo's CEDEC 2017 layered scene summary](https://cedec.cesa.or.jp/2017/session/VA/s58eed7182c81b.html)
and [Tiago Sousa's vegetation rendering chapter](https://developer.nvidia.com/gpugems/gpugems3/part-iii-rendering/chapter-16-vegetation-procedural-animation-and-shading-crysis).
The local stage reads and commands are in
`snow-conifer-composed-turf`.

###### Expand.R sampling and same-settings screenshot repeats

In the native 142924 replay, Expand writes RGBA8 640 × 368
(`tex_f528a800_fmt001a`, RenderDoc resource 1551184).
E11154, E11272 and E11317 copy it into the active 640 × 360
texture (1551245). E11341 samples the generation written
at E11309 and copied at E11317. PS 108 at E11341 reads it as
`textureUnitPS14` (Vulkan binding 9). The combined sampler
uses linear minification and magnification, clamp-to-edge U/V,
zero LOD bias and a one-mip texture. The fragment instruction
samples the interpolated `passParameterSem0.xy` directly
and reads R and A. This is a half-resolution Pre-Shading read.
The local `native-expand-sampler-followup-142924.json` records
the binding, sampler and copy lineage.

E11341 uses a full-screen triangle, viewport (0, 360, 640, −360)
and active scissor 640 × 360. Post-VS tuples (clip XY, Sem0 XY)
are (−1, 1; 0, 0), (−1, −3; 0, 2) and (3, 1; 2, 0), each
with clip W = 1. So Sem0 equals fragment position divided
by (640, 360) across the active viewport. At (320.5, 180.5),
the texel-space sample position after subtracting 0.5 is
(320, 180). Within floating-point precision, the same-resolution
linear read selects the center texel, with no meaningful weight
on the neighbors. The viewer's integer fetch at half resolution
has the same footprint. The post-VS readback and raster state
are recorded in `native-expand-coordinate-142924.json`.

On 142924, switch only the viewer's forward foliage visibility
read from nearest to explicit texel-center bilinear. Continue
reading Expand.G (class) and A at the nearest sample. Both Vulkan
shots use the same clock, wind, turf fixture, pose and renderer
build. The 4,588-pixel cohort is taken from the archived depth
match and held fixed for scoring.

| 142924 metric | Nearest | Bilinear |
| --- | ---: | ---: |
| Depth-matched class-7 RGB8 MAE | 10.2193 | 9.9478 |
| HUD-excluded upper-left ROI RGB8 MAE | 5.7890 | 5.7333 |
| Standard environment RGB8 MAE | 5.4515 | 5.4564 |
| Standard environment exact RGB8 pixels | 0.08818% | 0.08880% |
| Standard environment all channels within four codes | 39.8155% | 39.8238% |

Bilinear changes 16,337 displayed pixels and 1,669 in the depth
cohort. In that cohort mean signed RGB8 changes from
(+12.805, +4.848, +2.984) to (+13.268, +5.242, +3.258).
The local MAE benefit is small and the mean bias increases.
This arm samples in full-resolution forward foliage and
therefore tests a different placement of the linear read.
Native half-resolution Pre-Shading and the later full-resolution
reconstruction need separate comparisons.

The snow-night and clear-hillside holdouts initially appeared to
improve by much more. A repeat with the original nearest setting
shows a whole-frame change, making those A/B deltas unsuitable
for attribution. The three variants are from the same binary.

| Frame | First nearest vs repeated nearest RGB8 MAE | Repeated nearest vs bilinear RGB8 MAE |
| --- | ---: | ---: |
| 133790 | 13.2845 (921,600 changed pixels) | 0.00080 (1,886 changed pixels) |
| 78333 | 1.8794 (636,934 changed pixels) | 0 (identical) |

The 85916 nearest and bilinear images differ at one displayed
pixel. The experiment keeps the previous default sampling.
Three further 133790 runs with the cube-terrain analyzer enabled
produce the same PNG as the repeated nearest run (environment
MAE 7.8647). Three runs without the analyzer also agree byte for
byte within their group (environment MAE 12.3567). This shows
the analyzer's effect on the stable output and does not reproduce
the intermittent first-run state under either setting.
Use `score_fixed_baselines.py --repeat-viewer FRAME=PNG` with
same-build, same-settings repeats to measure startup drift
alongside the native score. The earlier rain brightness split
used a different setup. Whether these repeats share its cause
is open. Local A/B inputs, patch, outputs and
`repeat-cli-audit.json` are in `snow-142924-expand-filter-2371439`.


##### Wind startup and six-frame holdout

The independent daytime Vulkan readback places
`(0.72168785, 0, 1, 0)` and `(0, 0, 1, 1)` in the two look
vectors consumed by the object VS. Compare this input to the
native 142924 control one group at a time. The figure below uses
x=[160,320), y=[0,90), excluding rows [27,74) occupied by hearts.

| Native strength | Native direction | Native phase | Tree crop RGB8 MAE (codes) |
| --- | --- | --- | ---: |
| no | no | no | 46.13 |
| no | no | yes | 44.28 |
| no | yes | no | 27.21 |
| no | yes | yes | 26.45 |
| yes | no | no | 47.70 |
| yes | no | yes | 44.22 |
| yes | yes | no | 21.94 |
| yes | yes | yes | 10.75 |

Direction contributes the largest single improvement at the
previous startup state. Strength contributes 15.70 codes once
direction and phase are registered. The signs and magnitudes
depend on the combination of inputs.

The renderer now initializes current and target wind power from
the active region when the climate map first settles. The
system runs after the current sky/climate state is resolved.
Normal transitions still use the existing smoothing. This fixes
the old initialization at the fallback region's strength, which
stayed frozen during a still capture. The new daytime startup
image matches the strength-only control in the crop. Historical
direction and absolute phase remain open. As separate supporting
evidence, the public Switch decompilation reads direction and
speed from the active climate in its wind calculation.
[Switch `WorldManager::updateWind` source](https://github.com/zeldaret/botw/blob/master/src/KingSystem/World/worldManager.cpp#L233-L275)

Run `render_fixed_baselines.ps1` in registered mode with
`-TerrainClipmapHeight -RegisteredSnowWind` and supply the snow
asset directory with the conifer rebake above. The runner applies
the observed phase only to the two snow frames and restores the
process environment after each launch. These are comparisons
using registered controls, with smaller improvements in the
non-snow frames measured against the earlier shared-cover run.

| Frame | Shared cover RGB8 MAE (codes) | Registered-wind run RGB8 MAE (codes) | HUD-excluded in new run (codes) |
| ---: | ---: | ---: | ---: |
| 4188 | 13.277 | 13.277 | 12.105 |
| 12902 | 11.830 | 11.830 | 10.443 |
| 78333 | 15.285 | 15.244 | 13.836 |
| 85916 | 8.067 | 8.059 | 7.084 |
| 133790 | 12.961 | 12.535 | 11.110 |
| 142924 | 11.182 | 9.936 | 7.803 |

##### Snow-night wind, field haze and turf combined

For 133790 repeat the authored `FieldHaze_Plus` and snow-turf
comparison above using the shared height and conifer bake. Use
the ELink effect files, the registered night wind vectors,
`--warm-precipitation`, the existing player haze root,
`--field-haze-warm-time 199 --field-haze-ground-projection`,
`BOTW_FIELD_HAZE_REDUCED=1`,
`BOTW_FIELD_HAZE_LCG_SEED=46a59775`, and
`BOTW_FIELD_HAZE_WARM_WIND=2.72773071,2.72773071,-1,0`.
Enable `--snow-turf-probe` for the turf rows. The haze crop is
x=[800,960), y=[360,450). The foreground is x=[140,545),
y=[470,685). All errors are RGB8 MAE in codes.

| 133790 configuration | Full | Haze crop | Tree crop | Foreground |
| --- | ---: | ---: | ---: | ---: |
| Shared height and cover | 12.96 | 29.66 | 17.35 | 17.74 |
| Registered tree wind | 12.54 | 29.66 | 7.62 | 17.74 |
| Authored haze and turf | 11.43 | 9.65 | 17.35 | 15.79 |
| Registered tree wind and authored haze | 11.77 | 9.68 | 7.62 | 17.75 |
| Registered tree wind, authored haze and turf | 11.01 | 9.65 | 7.62 | 15.79 |

Each combined run logs the independently spawned ELink emitter.
These A/B runs validate composition at the measured state. Live
initialization of the original emitter timing and wind phase,
remaining particle distribution, and overall visual acceptance
still require evidence. In the registered snow-day frame, the
largest residual cell shifts from the conifers to the 160×90 cell
at (320,180), 30.50 RGB8 codes MAE.

The local `object-wind-first-render` evidence includes
`wind-live-passes.json`, `wind-state-sensitivity.json`,
`registered-wind-six/baseline-residuals.json`, and
`night-composed-scores.json` with the associated PNGs and logs.

A same-build snow-pair check repeats the shared turf probe with
live Effect_Flat. The day control holds the registered cloud
phase and volume haze at 0.35. The night control holds its tree
wind, FieldHaze seed, precipitation warmup and measured moisture.
Only the turf probe changes between the two images within each
frame. The shared foreground crop is x=[140,545), y=[470,685).

| Frame | Full MAE, control → turf | Pixel error P90, control → turf | Foreground MAE, control → turf |
| --- | ---: | ---: | ---: |
| 142924 day | 9.047 → 9.147 | 22.00 → 22.67 | 7.433 → 7.566 |
| 133790 night | 11.775 → 11.017 | 21.33 → 19.67 | 17.745 → 15.790 |

All values are RGB8 codes. The night tile at (320, 540), size
160×90, improves from 21.269 to 20.251; the day mountain tile
stays at 19.409. This supports the foreground as a night target
and leaves the shared turf probe opt-in. The regression in the
day holdout and the remaining tile errors keep this pair open.
The local report is `snow-pair-turf-combined-scores.json`.

A CPU check of 128 sub-bins across eight native Morton tiles
separates submission from sample density. The horizontal
frustum test on bin centroids predicts 46 of 65 submitted bins
and adds 9 false positives. Clipping each bin's XZ bounds
against the horizontal frustum improves that to 54 of 65
with 16 false positives at the fixed 250 m height. An 8 m
distance cutoff produces 52 true positives and 54 false
positives. None reproduces native submission. These controls
leave the full 3D bounds and baked eligibility unresolved.
Local scripts and reports are `turf-bin-spatial-audit` and
`turf-bin-aabb-audit`.

The baked Grass chunk and merged hidden-grass bitmap do not
predict submission on those same 128 sub-bins. Every sampled
template root has zero baked grass height and an unhidden bit.
A positive height test rejects all 65 submitted bins, while the
hidden test retains all 63 omitted bins. This test covers eight
snowy Morton tiles. The local `turf-baked-gates` script and report
record the finest-tile sampling and parent fallback.

A same-build 2×2 experiment holds all 11,964 blade roots and
197 tile candidates fixed for each frame. It varies blade
orientation/shape (camera-facing width and normal-Y slope
fade) and tip albedo (0.8 from daylight U[8] as a diagnostic,
with the baked root color held). All arms use the same weather
and wind per frame and enable the FCSF current-frame target.

| Frame | Default turf | Facing and slope fade | Tip albedo | Both |
| --- | ---: | ---: | ---: | ---: |
| 142924 day | 7.564 / 8.839 | 7.602 / 8.883 | 7.976 / 9.110 | 8.215 / 9.294 |
| 133790 night | 15.790 / 11.017 | 15.159 / 10.685 | 16.898 / 11.699 | 16.679 / 11.689 |

Values are foreground / full-image MAE in RGB8 codes. Retain
`BOTW_SNOW_TURF_FACING=1` as an opt-in geometry control for
`--snow-turf-probe`. The brighter tip control worsens both
images and is excluded from the renderer. The local factorial
patch and screenshots preserve it as evidence. Under the
existing default turf day A/B, at a >5-code effect threshold,
the 1,407 viewer-only pixels contribute +0.038 MAE to the
fixed foreground ROI. The 352 common pixels contribute +0.007,
and subthreshold pixels contribute +0.056. These display-space
masks measure effects, with separately incomplete depth and
draw identity. The results favor tracing tile and sub-bin
selection before testing another global color or density change.

The stock snow-night export identifies 133790 E5682–E5904
(anchor E5793) by exact hashes of all four packed template
blocks. Day and night each submit 75 draws and 2,860 triangles.
All 75 match by tile origin, first vertex and triangle count.
U[8] tip and U[11] root colors match bit-for-bit on every draw;
the compared U[6] size/focus and U[7] wind-basis rows also
agree. This controls submission and the blade colors for this
pair. The per-frame wind phase still belongs to each fixture.
Use `read_turf_draw_ranges.py` with the night anchor and
interval, then `make_turf_range_fixture.py` with each frame's
own report. The experimental player/device baseline still
requires a renderer-owned submitter.

Render each of those regenerated fixtures in the same
independent build with the measured effects state, and compare
to a no-turf arm. Each fixture submits 2,860 blades. Day's
lower foreground x=[800,960), y=[630,720) improves from
13.083 to 7.572 codes MAE, while the separate fixed foreground
ROI goes from 7.431 to 8.148 and whole-image MAE from 8.741
to 8.874. Night's fixed foreground improves from 17.745 to
17.238 and its whole-image result goes from 11.775 to
11.849. The day mountain and night haze controls stay within
0.004 codes of their no-turf arms. Correct submission can
improve the lower foreground while leaving geometry,
material or lighting mismatches elsewhere. The comparison
uses native ranges and uniforms and is excluded from
independent pair acceptance.

The night stock replay matches the captured presented PNG at
every RGB8 pixel. In the same fixed foreground rectangle, the
night native DrawTurf discard changes 14,931 depth pixels and
4,770 albedo pixels. With a >5-code maximum-channel display
effect threshold, the native night mask has 36,965 pixels,
the regenerated fixture has 17,886, and 12,555 overlap
(IoU 29.68%). On the overlap the mean absolute RGB effect is
10.03 native and 10.83 viewer, and both darken. The day masks
have 15,771 and 16,257 pixels with 8,001 in common
(IoU 33.30%). Day overlap brightens in both paths, with mean
absolute RGB effect 17.58 native and 21.06 viewer. Prioritize
the spatial disagreement, and compare the night depth and
normal attachments before attributing the broader effect to
additional blades. The display masks include downstream
shading and post-processing.

The matching viewer night capture renders the same PNG as
the ordinary fixture run. Its 75 G-buffer draws span
E15636–E15710. The foreground depth effect covers 13,864
pixels, of which 6,603 coincide with native (IoU 29.75%).
The mean camera-axis depth discrepancy on that overlap is
0.1069 m. A 2 cm depth filter retains 3,251 samples and
lowers albedo MAE from 15.07 to 6.72 sRGB8 codes. Native and
viewer overlap median albedo are 176 and 179 codes respectively.
This supports an upstream placement/deformation comparison.
It does not match each overlapping pixel to the same blade.
Local report: `snow-night-viewer-turf-readback/snow-turf-ab.json`.

An independent Post-VS control unprojects both captures to the
same camera-relative world axes and uniquely pairs all 2,860
blade roots by XZ proximity. The median separation is 0.10 mm
and P90 is 0.23 mm. The viewer roots are 15.49 mm lower on
average, with P90 absolute Y error of 24.71 mm. Tip-minus-root
offset disagreement has median 0.078 mm in Y and 0.282 mm in
XZ. This separates a height-source discrepancy from the much
smaller tip error on the measured fixture. The match is a
geometric nearest-root assignment, not a captured particle or
draw identity. See local `postvs-root-pair.json` and the
`compare-turf-postvs.py` replay script.

The fixture accepts an optional `native.summary_baked_layout`
and `native.summary_sample_shift_m` for a B-only comparison.
These fields use the existing baked HeightSampler path. The
original normal reconstruction, positions in XZ and captured
draw ranges remain fixed. Every arm submits 2,860 blades.

| Frame | Existing summary | Baked L7/M1 | Baked L7/M1 + 0.245098 m X |
| --- | ---: | ---: | ---: |
| 142924 day | 8.148 / 8.874 | 8.672 / 9.077 | 8.748 / 9.145 |
| 133790 night | 17.238 / 11.849 | 18.476 / 12.099 | 15.739 / 11.526 |

Values are fixed foreground / full-image MAE in RGB8 codes.
Day's lower foreground is 7.572 with the existing summary,
12.475 with the baked layout and 10.156 with the shift.
The DrawCross shift is comparable to one suspected source mip
texel, but DrawTurf's 0.375 m consumer lattice is distinct.
These image results reject enabling either height variant for
both frames. They say nothing about the shifted root height
until its Post-VS positions are measured.

Stock VS bindings at E5158 and E5733 settle the summary
input for this pair. The 128² `R16G16B16A16_UNORM` VS2
subresource is byte-identical (131,072 bytes). VS1 and VS3
also agree. VS0 (the 256² two-channel small mow input)
differs. Treat the VS2 readback as an offline oracle when
comparing the baked terrain's address, reduction and
quantization. No time-of-day variant is needed for the
summary on these two frames.

The captured DrawTurf vertex shader at snow E5158 and E5733
has the same SPIR-V digest as hillside E6069. Its VS2 sampler
wraps X and Z, filters linearly and uses explicit LOD 0. From
packed root `q = Sem0.xy / 255` the shader forms
`uv = U2.zw + (2q − 0.5) * U2.xy`, reads summary B and multiplies
by 800 m. Across the 29 corresponding root midpoints in each
snow draw, raw floating-point bilinear B predicts Y to 3.27 mm
MAE, bilinear B rounded to UNORM16 predicts 0.53 mm, and nearest
predicts 47.59 mm. The SPIR-V has no explicit rounding here.
The integer-code model describes the captured Vulkan readback
and keeps the viewer's existing reconstruction step.

An independent source test maps the common native VS2 ring to
3 m held-out patches at 0.375 m texel centers. On 1,376 held-out
texels around the paired turf tiles, the direct LOD7, M0 baked
height path is 7.86 codes low on average. Its best restricted
phase fit has 1.34 codes MAE (about 16.3 mm). One median bias
from the separate training blocks yields 0.46 codes MAE
(about 5.6 mm). This path bypasses the viewer's near clipmap,
so the bias does not predict the current renderer root error.
The uneven atlas upload and material effects remain candidates.
The local `baked-summary-grid-compare.json` records all tested
LODs, mips, phases and the bias-only control.

The live writer trace exports each B code touched by DrawTurf before
bilinear filtering. Run the matched night fixture with
`BOTW_TURF_SUMMARY_TRACE=<json>` and compare its 955 grid coordinates
against the native 128² ring with modulo addressing. The current near
clipmap gives mean signed error −0.869 codes, MAE 0.953 codes
(11.6 mm), and 90th-percentile absolute error 2 codes. Disabling the
near clipmap raises MAE to 7.832 codes. The direct LOD7/M1 source with
no phase shift gives 7.642 codes; increasing the X phase by
0.245098 m gives 2.387 codes and reverses the sign of the mean
error. The corresponding phase trial also regresses the daytime
foreground image. Keep the active near clipmap for this baseline.
The four histograms are in the local `active-summary-texel-errors.json`
report. The captured codes are used only to compare the live writer.

##### DrawTurf summary temporal write

The extended `BOTW_TURF_SUMMARY_TRACE` also exports the source
height before the last UNORM16 conversion. The current near
clipmap has already placed all 955 values on integer height codes.
Floor, round and ceil give the same 294 exact samples and 0.953-code
MAE. This rules out the final conversion as the source of the
signed −0.869-code difference.

In JP v208 frame 142924, E95, E104 and E107 write the same 128²
summary later bound at E5158. Each draw submits a 6-index quad
with four wrapped instances. Pixel program `39f2299183ef…`
samples the 1024² R16_UNORM height atlas at layer 7. Its two
branches select mip 1 and mip 2. The coarse weight depends on
the maximum extent of the local coordinate about the window
center, and the coarse lookup runs when the weight exceeds 0.01.
All 768 texels covered inside the summary in this capture use
mip 1 alone. The same fragment outputs the encoded normal in
R/G and the height in B with a world scale of 800 m.

| Event | Summary pixel | Incoming B | Shader B | Stored B |
| --- | --- | ---: | ---: | ---: |
| E95 | (96, 40) | 20,270 | 20,270 | 20,270 |
| E104 | (80, 40) | 20,032 | 20,032 | 20,032 |
| E107 | (16, 88) | 20,984 | 20,983 | 20,984 |

PixelHistory shows these fragments passed. The captured color
blend state is `Add` with `FactorAlpha` and `InvFactorAlpha` and
a constant alpha of 0.30. The quantized sum of 30% shader result
and 70% earlier value matches the stored RGBA for all three
probes. E107 therefore leaves an identical stored B despite
producing a different code. Direct bilinear sampling reproduces
the stored B within one code for all 768 texels, with a signed
offset of −0.934 in E107. That comparison uses stored history as
its reference. It cannot by itself measure sampler precision.

The independent near-window mapping has a stable offset of
about (0.0645, 0.0606) mip-1 texels at the three probes. Preserve
it and the parent-atlas input as separate follow-ups. The
one-code error is small and the terrain and grass-patch checks
remain useful without a fitted global bias. Replay with
[`validate_turf_summary_history.py`](../../tools/research/validate_turf_summary_history.py),
using `BOTW_TURF_WRITERS_CAPTURE` for the original 142924 RDC and
`BOTW_TURF_WRITERS_OUT` for the local output directory. The audit
reports per-channel codes and the Vulkan blend constants.

##### DrawTurf native submission

The local RPX passes the JP v208 static checks for this routine.
The draw writer `0x0390934c` has an unbinned selector -1 and a branch for
selectors 4–19. That branch uses the selector minus 4 and
the object's 16-slot stride, then multiplies a table count by
the supplied prefix ratio and truncates before drawing. The
routine is referenced at the DrawTurf vtable's +0xf4 slot.
A compatible caller at 0x0390ab9c loops through all 20
selectors for each object. The virtual call and loop execute
for each selector. Its dynamic object type and the conditions
that suppress GPU draws still need verification.

Two other uses of the same slot separate adjacent selection
paths. The caller near 0x03909a9c passes selectors 0–3 from
a four-bit mask, while 0x0390aa24 passes -1. Neither is
evidence of a 16-bit Morton mask. The full loop can still
produce a sparse draw sequence if its callee suppresses
entries. The draw writer compares its ratio against 0.0 at
0x03909498. At 0x039299d4 the common draw helper tests
the final index count and skips GX2DrawIndexedEx2 when it
is zero. In the compatible full loop, the same saved float
and outer index are forwarded to all 20 calls. To test this
path against the observed sparse draw list, recover the actual
table at object +0x54 and confirm which object and index
drive the captured submissions.

A CPU-only interval test uses the generated template bin counts
as the provisional +0x54 table. All eight Morton tiles admit
one prefix ratio when considering only their submitted bins.
Adding the constraint `floor(binCount × ratio) = 0` for
each omitted bin leaves just one feasible tile. Of 63 omitted
bins, 50 must emit a nonzero prefix under the submitted counts.
The day and night captures contain the same 75 tile, start and
count tuples, so both yield this result. Either the runtime
table differs from these template counts or the true caller
further filters bins. The local audit is `day-prefix-audit.json`.

The allocation at `0x0390931c` stores the allocated pointer at
`+0x54`, the outer stride at `+0x4c` and 16 at `+0x50`.
The filler at `0x0390a5dc..0x0390a7c8` reads the packed atoms at
`+0x58` and uses X/Z thresholds `0x60`, `0x80`, `0xa0`. The draw
at `0x03909620..0x039096b8` loads the resulting count by bin and
outer instance. The separate 47×47 producer with stride 24 and
mask at `+0x12` is a candidate for fine selection. Its
`0x035bdb44` helper tests four planes. The upstream vector
transform near `0x035b1774` is located, with the plane space and
call mode still open. A coarse grouping alone cannot explain
the 50 omitted, nonzero prefixes. The observed trace includes
11 complete groups submitted as four individual fine draws.

##### Snow-day mountain depth split

The largest remaining snowy-day cell covers the snow edge and
background slope at x=[320,480), y=[180,270). The fresh
independent capture's PNG hashes identically to the ordinary
registered screenshot. Export the viewer's full-resolution D32
input at Expand E13444 and compare it to the stored 142924 Wii U
D32 at Expand E10404. Convert the two depths to camera-axis
metres with `z = 1 / D32` for the viewer and
`z = 25000 / (25000 - 24999 * D32)` for Wii U. The row
ordering matches the presented PNGs as saved. The native camera
was previously registered at this pose.

Use a depth tolerance of max(0.1 m, relative tolerance × z,
2e-7 m⁻¹ × z²) to allow increasing forward-depth quantization.
The split matches view distances and cannot by itself prove
identical triangle or material IDs.

| Relative tolerance | Depth-matched pixels | Matched RGB8 MAE (codes) | Unmatched RGB8 MAE (codes) |
| ---: | ---: | ---: | ---: |
| 0.5% | 10,501 / 14,400 | 34.45 | 19.86 |
| 1% | 12,301 / 14,400 | 32.28 | 20.09 |
| 2% | 14,098 / 14,400 | 30.25 | 42.17 |

At the 1% setting, depth-matched pixels account for 90.4% of
the crop's total absolute RGB8 error. Their signed viewer minus
Wii U RGB delta is (−42.84, −30.70, −20.70) codes. Both
depths are finite throughout. The mismatch visible at the
snow edge remains worth recording. For this crop, the larger
opportunity is the surface appearance at equal depths. Compare
material, Pre-Shading and atmosphere stages on the same cohort
before changing terrain tessellation or fitting a lighting gain.

The paired G-buffer audit uses the same rectangle and stride 2.
It checks terrain class 4 and the normal validity flag on both
sides, camera-axis depth within 0.02 m, albedo within 2 codes,
normal within 3 codes per channel, gloss within 1 code, exact
metal, and matching albedo flags. This leaves 21 samples in the
strict cohort. At those samples signed viewer-minus-native
Scene Compose HDR median is (−0.0103, −0.0059, +0.0215).
At the display HDR input the corresponding median is
(−0.3574, −0.3633, −0.2783). Both are linear HDR RGB values.
All 21 samples are sunlit in both replays with visibility
within 2 codes. The principal darkening of this cohort occurs
after Scene Compose, before display mapping. This identifies
the stage interval for the next write trace. The strict
cohort covers a small subset of the mountain cell.
`snow-day-mountain-stages.json` records the events, masks and
per-stage error decomposition.

Trace the HDR target from field composition to its display
consumer. In the native capture, E13238 is the only full-resolution
write group changing the six probes in this interval. It adds
(0.5625, 0.59375, 0.5) in linear HDR RGB at (440,236).
At the same coordinate the viewer changes only green by
−0.00098 after terrain compose. E13238 composites the
640×360 RGBA16F effect with 1280×720 R16F and 640×360 R32F
depth guides using RGB blend `One, SrcAlpha`. This is the same
pass signature as [the 3830 depth-guided composite](wiiu-paired-tarrey-3830.md#renderer-vulkan-replay-of-e13778).
E13229 copies the effect produced by E13225 (480 indices,
160×90 R16F mask input). Its first fragment vector is
(0.79200, 0.87766, 0.80951, 8.15746). E13207 adds the 66-index
field-haze draw to the same effect target earlier. The write
trace distinguishes the shared composite from either producer.

Measure the two producers on x=[160,240), y=[90,135) of the
half-resolution RGBA16F target, the corresponding 3,600 texels.
E13207 raises mean RGB by (0.3350, 0.3620, 0.3114) with
unchanged alpha. E13225 raises RGB by
(0.00850, 0.00950, 0.00893) and decreases mean alpha by
0.00774. Both touch all 3,600 texels. The 66-index
`FieldHaze_Plus` draw supplies most of the missing energy
at this mountain crop. Advancing the Camera volume-mask
simulation alone is an independent, smaller control for this ROI.

In the existing renderer, setting `BOTW_HAZE_LIVE=0.7` or 1
leaves the frozen mountain crop at 30.50 RGB8 codes MAE even
with `--warm-precipitation`. A paired unfrozen diagnostic with
0.7 reduces the crop from 35.75 to 27.11 codes, but those shots
allow other simulations to advance. Use them only to locate
the working route. The fixed comparison must also prepare the
Camera ELink VolumeMask emitters while virtual time is paused.
The native activation history and the 142924 reduced-mask
contents remain separate measurements.

The scratch `snow-day-depth` directory includes
`score-mountain.py`, `day-mountain-depth-split.json`, and
`depth-export.json`. The combined six-frame ranking and crops
are in `object-wind-first-render/composed-six-residuals.json`
and `composed-six-largest-crops.png`. The ranking masks HUD;
reference-only characters can still dominate the highest cell
in a frame. Inspect each leading crop before selecting a pass.

##### Independent snow-day field and volume haze controls

The Camera volume effect shares the existing paused-screenshot
warmup with the precipitation ELink branches. Rain seed and
wind-history overrides still apply only to precipitation. With
`BOTW_HAZE_LIVE=0.35`, the log records 200 ticks and 1 particle
for `VolumeMaskFog01`, and 200 ticks and 20 particles for
`VolumeMaskAdd01test`. Use `-WarmPrecipitation` in the baseline
runner to pass the warmup flag in clear weather when this
preview is enabled. At concentration 0.7 the mountain crop
gets closer but full-frame error rises to 10.75 RGB8 codes.
Keep the concentration as a comparison input.

Native E13207 has 40 live particles at ages 4–199 in five-tick
increments. Recover state `0x753c8bb2` from the oldest captured
four-component random sample, and rewind 15 LCG calls to
`0x92a01313`. The snow-night Player ELink root still starts
the correct emitter at half emission. A 200-tick warmup with
the day seed matches all 40 ages and all four random components
for each. The night wind gives 0.4501 m mean XZ particle error.
Fit displacement on alternating ages to get a westward
displacement ratio of 1.07098 or 1.07093, depending on the
training half. Below mapped speed 8, FCSF displacement
scales as speed to the power 2.5. The resulting mapped speed
is `2.80356404`. A fresh render measures 0.04695 m mean XZ error
and 0.07569 m mean absolute Y error. The fit establishes
a constant-wind control for this state.

Use the registered 142924 walk-through and the snow-night ELink
root with `--field-haze-warm-time 200
--field-haze-ground-projection`. Set `BOTW_FIELD_HAZE_REDUCED=1`,
`BOTW_FIELD_HAZE_LCG_SEED=92a01313`, and
`BOTW_FIELD_HAZE_WARM_WIND=2.80356404,2.80356404,-1,0`.
For the composed row add `BOTW_HAZE_LIVE=0.35` and
`--warm-precipitation`.

| Independent 142924 control | Mountain RGB8 MAE (codes) | Full RGB8 MAE (codes) |
| --- | ---: | ---: |
| Registered tree wind, haze off | 30.50 | 9.94 |
| Field haze, night seed and wind | 30.34 | 10.73 |
| Field haze, day seed and age, night wind | 24.61 | 9.69 |
| Field haze, day seed, age and fitted wind | 23.74 | 9.67 |
| Warmed volume haze only at 0.35 | 28.81 | 9.41 |
| Day field haze and warmed volume haze | 22.31 | 9.15 |

Removing E13207 in the native replay changes 14,399 of the
14,400 mountain pixels, by 21.31 RGB8 codes MAE between the
two native images. Compare that causal image delta to the
currently smaller independent contribution. The prioritised
residual is the haze draw's actual RGBA at matched particles:
projected footprint, soft alpha/texture sample, and linear
lighting response. The authored concentration writer,
historical seed and time evolution need live verification.
The local readbacks and images are
`snow-day-depth/day-field-haze-native.json`,
`mountain-reduced-producers.json`, and
`snowday-field-volume-comparison.json` / `.png`.

For the same reduced mountain rectangle, replace the fragment RGB
with white while retaining its existing alpha and discard. Both
captured draws use `SrcAlpha + One` RGB blending. Subtract the
draw-off readback from the white variant to measure accumulated
alpha. Subtract the same draw-off readback from stock to measure
the linear HDR contribution. The original-shader round trip and
restoration are checked against the stock capture.

| Half-resolution quantity | Wii U E13207 | Independent E14721 |
| --- | ---: | ---: |
| Texels with accumulated alpha > 0.001 | 3,600 | 3,600 |
| Mean accumulated alpha | 0.09718 | 0.08643 |
| Added linear HDR RGB | (0.33498, 0.36196, 0.31142) | (0.07338, 0.08659, 0.08438) |
| Alpha-weighted source RGB | (3.4469, 3.7245, 3.2044) | (0.8490, 1.0019, 0.9762) |

The independent source RGB is low by a factor of 3.28 to 4.06,
while accumulated alpha is about 11.1% lower. This prioritizes
the lighting and color terms. The native PS uses the texture
product, depth fade and `Sem4.x` for alpha. RGB uses
`Sem0.rgb × Sem7.rgb × (Sem14.rgb + cube.rgb ×
(1 - Sem15.w) × PS[3].y × PS[0].w)`; the console-translated
shader samples a 16×16 R11G11B10F cube at LOD `PS[0].x`.
The value 2.83898 in PS[0].z is unused by this fragment program.
The independent path samples a 256×256 environment cube and
reconstructs the analyzer ambient from its cube. The local
`haze-light-alpha-split.json` and `pixel-split-*` folders hold
the measurement.

For pixels where both passes emit, decompose the signed linear
RGB difference using midpoint products. Let A be summed alpha,
C be the added RGB divided by A, and Δ denote independent
minus Wii U. Then Δ(A·C) = ΔA·mean(C) + mean(A)·ΔC. Exclude
pixels with A <= 0.001 on either side from the division and
report their coverage separately. Decode the FP16 attachments
before subtracting the common background. That preserves the
identity within floating-point precision, while the original
FP16 blend quantization can still affect low-alpha estimates.

For the 3,600 jointly covered mountain texels the alpha term
is (−0.02300, −0.02532, −0.02240) and the per-alpha RGB term
is (−0.23860, −0.25005, −0.20464), in linear HDR RGB. About
91% of the signed red deficit comes from the RGB term. Both
terms sum back to the observed deficit on this crop.

Disable either RGB term independently while preserving all
other fragment operations. The no-op round trip and restoration
match the stock target on both sides.

| Added mean linear HDR RGB | Wii U E13207 | Independent E14721 |
| --- | ---: | ---: |
| Analyzer ambient only | (0.07938, 0.08156, 0.07162) | (0.06688, 0.07786, 0.07613) |
| Cubemap term only | (0.25549, 0.28036, 0.23973) | (0.00649, 0.00873, 0.00825) |

Native VS13 binds the 12×1 R11G11B10F LightAnalyzer table.
Native PS10 binds a separate 16×16 two-mip R11G11B10F cube.
All six mip-0 faces in 142924 carry the same RGB
(4.8125, 5.375, 5.125). The corresponding face-0 values in
133790 and 85916 are (0.26953, 0.48438, 0.70313) and
(1.5, 2.1875, 2.0625), respectively. Keep scene color and
particle cubemap inputs distinct when tracing the producer.

In the independent replay, first replace only the sampled cube
RGB with the measured snow-day uniform color. Then isolate the
effect of the visibility multiplier on that cube term. Keep
the shader's alpha, textures, rasterization, emitter state and
ambient unchanged. Restoration is byte-identical.

| Independent replay control | Mountain RGB8 MAE (codes) | Full RGB8 MAE (codes) |
| --- | ---: | ---: |
| Live cube, live particle visibility | 23.74 | 9.67 |
| Measured effect cube RGB, live particle visibility | 20.72 | 9.56 |
| Live cube, set particle visibility to 1 | 21.75 | 9.60 |
| Measured effect cube RGB, set particle visibility to 1 | 10.27 | 9.24 |

Replacing the independent cube coefficient with the native 0.5
in addition to changing RGB produces identical output in this
capture. The light source and per-particle visibility both
matter. A visibility of 1 is a diagnostic control. Across-scene
validation requires recreating the source update and measuring
the native visibility term. The local evidence includes
`haze-both-lobe-scores.json`, `effect-cube-copy-chain.json`,
and `viewer-effect-cube-ab.json`.

A white-RGB instrument that emits `1 - Sem15.w` with the
same native alpha measures an alpha-weighted mean visibility of
1.0000 in this crop. The independent shader's corresponding
value is 0.2008. The CPU FCSF approximation currently writes a
near-unit fractional state when no shadow lookup is performed.
Keep the measured weighting as a capture result. The original
FCSF update rule and any night/rain differences are open.

For the next session, the first copy into the 142924 effect cube
is E12833. Follow its 32×16 R11G11B10F source back to indexed
draw E197; E204 supplies the second mip's copy source. E197 binds
128×32 R8_UNORM and 16×16 RGBA16F inputs. The same program and
input formats occur at 133790 E167 and 85916 E197. Decode that
shader and validate the runtime inputs in both holdout states
before replacing the current scene-cube approximation. Local
evidence is in `snow-day-depth/effect-cube-native-writer.json`
and `cube-writer-*-haze-ps-bindings.json`.
Three-pair visual acceptance is still 0/3.

##### Effect_Flat light map and particle visibility

In the three audited captures the producer binds a 16×16
RGBA16F unit-direction table and a 128×32 R8_UNORM response LUT.
For each face, the shader remaps the direction-table vector to
that face and calculates `u = 0.5 − 0.5·dot(direction, L)`.
It reads two LUT values and sums their RGB interpolations.
For these draws both rows are 10, sampled at y=10.5/32. All
128 bytes in that row equal 255. The baked `common.bagllmap`
also lists the constant-one `Effect_flat` curve in slot 10.
Both authored `Effect_Flat` mip inputs name `dir_main` and
have an effect multiplier of 0.8.

The sum of the shader's two high RGB endpoints agrees with
0.8 × the same-frame Pre-Shading environment main-light
RGB within 1e-6 in all six draw checks. Truncating to
R11G11B10_FLOAT reproduces all six faces of the active
16×16 region and all six 8×8 faces for each of 142924,
133790 and 85916, **5,760 / 5,760 texels**. Use
`tools/research/validate_effect_light_map.py` under RenderDoc
with `BOTW_NATIVE_BASELINES` and `BOTW_EFFECT_CUBE_REPORT`
to reproduce. For this flat response a live renderer can
supply the resulting RGB directly to the particle pass.

A first live renderer candidate obtains the flat RGB from the
authored map, sky palette and climate/weather light feature. It
leaves particle visibility and the existing PS light weight in
place. In a fresh matched Vulkan A/B using the frozen emitter
controls, the snow-day crop goes from 23.74 to 20.71 RGB8 codes
MAE (full 9.67 to 9.55). Snow-night core stays at 9.68 codes
(full 11.77 to 11.78). The rain crop x=[450,1050), y=[360,560)
regresses from 12.31 to 15.15 codes (full 9.80 to 9.62).
A conservative rectangle excluding Link leaves 70,000 ROI
pixels and shifts MAE from 11.03 to 14.40 codes. Their mean
signed after-minus-before change is (+12.74,+9.02,+4.75)
RGB8 codes, with the largest error increases at x=810–899,
y=440–479. This spatial test still includes scene and effect
color. It does not isolate the affected pass.
That first rain A/B used synthetic wind and particle coverage.
A retest pinned the 198-tick FieldHaze_Plus warmup to three
measured wind intervals, locked UV wind and RNG seeds, disabled
warmup collision, and matched the near-rain wind and final update.
The two FieldHaze_Plus warmup reports matched byte for byte.
The reports do not include FieldRain01 particle states.
Full-frame MAE went from 8.587 to 8.578 RGB8 codes. The same rain
ROI went from 10.024 to 10.000, or 7.873 to 7.812 with the Link
rectangle excluded. The latter mean signed RGB shift was
(+0.089, +0.093, +0.102) codes. Over the 70,000 eligible pixels,
0 pixels changed by more than two codes in any channel, versus
64,781 under the first controls. With 32×32 tiles fixed to the
ROI origin, the largest tile MAE increase was 0.074 codes
in the retest and 15.791 in the first test. The large rain regression did not
reproduce at this particle state. Multiple controls changed between
tests, so this does not isolate the cause. The result supports
retaining the candidate for further capture-specific validation.
The renderer builds, and 194 Rust tests pass with 4 ignored.

At 142924 with registered cloud phase and both field and
volume haze present, the live Effect_Flat input improves the
mountain crop x=[320,480), y=[180,270) from 22.314 to 19.409
RGB8 codes MAE. Full-frame MAE moves from 9.154 to 9.047.
The pair holds volume haze concentration at 0.35 and uses
the same 200-tick warmup. The logs show 40 FieldHaze_Plus,
1 VolumeMaskFog01 and 20 VolumeMaskAdd01test particles in
each run. This is a matched, live light-source A/B with
conditioned emitter state. The current visibility term remains
in place and the crop has a signed mean error of
(−23.10, −17.20, −11.41) codes after the change.

An E13504 support mask localizes the A/B changes. Use red from
the isolated alpha-contribution replay, because attachment
alpha is preserved by the blend state. Ignore the eight padding
rows of the 640×368 attachment and map each presented pixel to
its half-resolution texel by integer division. With a 0.005
support threshold, the mean absolute A/B RGB change inside
and outside native haze support is 5.973 and 11.241 codes for
the first control, versus 0.2002 and 0.0080 for the matched
control. The two masks contain 31,916 and 38,084 pixels after
the Link exclusion. The original A/B moves pixels outside
the native haze mask. Those pixels do not identify a specific
emitter. See local `rain-mask-attribution.json`.

The native packed position's fractional channel and the
corresponding VS gain give separate evidence for visibility.

| Frame | Live particles | Zero fractions | Mean fraction | Native PS cube gain |
| ---: | ---: | ---: | ---: | ---: |
| 142924 | 40 | 21 | 0.437 | 0.500 |
| 133790 | 40 | 10 | 0.740 | 0.077 |
| 85916 | 40 | 33 | 0.032 | 0.100 |

The vertex gain is 0.8 in all three frames. The mean over
all particles differs from the alpha-weighted visibility at
the selected mountain pixels. Trace the native VS 956
stream-out shader and its binding of the shadow array
and second texture for a live producer. A fixed visibility
override remains a diagnostic.

In 142924, E12563 is the verified writer for E13207's
`attrDataSem3` position stream. E12567 copies 1,632 bytes
from resource 619 offset 4,412,928 to resource 682 offset
20,729,600. The bytes after E12563 match E13207 exactly.
Compared with E12562, 1,581 bytes change. The scratch range
is reused, so its previous contents do not represent the same
particles' prior state. The writer binds a 360×360×3 D16
shadow array at VS12, a 1024×1024 11-mip BC4 texture at VS7,
a 32³ RGBA8 texture at VS5 and 1280×720 D32 depth at VS6.
The local `snow-day-depth/fcsf-writer/verification.json`
records the copy and resource signatures. The next check is
to isolate the contribution of VS7 and VS12 to the packed
position's fractional component.

In the translated vertex shader, the FCSF branch computes
`target = 1 + (1 − s)·t·U[28].y − t·U[28].y`, where s is
the cascaded VS12 comparison sample and t is the VS7
projected lookup at LOD 0. It takes that target at birth
and moves the previous fraction 5% toward it on later ticks.
Before writing, it clamps the fraction to [0, 0.999] and
adds the original w truncated to an integer. Precision and
sampler semantics still need operand-level replay. The
local `fcsf-writer/w-formula.md` records the indexed
cascade matrices and lookup coordinates. E12563 uses linear
min/mag filtering and wrapping on VS7, with point mip selection.
VS12 uses linear comparison filtering with LessEqual, clamp
to border in U and V, and clamp to edge for the layer coordinate.
The border color and explicit comparison taps remain to be verified.
U[28].y is 1 in this snapshot. The local `e12563-state.json`
contains the bound sampler state.

VS7 is the same cloud projection mask used by Pre-Shading in
142924. Its 524,288-byte BC4 mip 0 matches the baked KTX2 payload
of `shadow_p_shadow_clouds.ktx2` and the E11337 texture hash
(`f8720f23054066fe4205bf850e433733549ae5c9ca190978d719b6226540a5b1`).
The E12563 uniform vectors U[55], U[56] and U[54] equal the
E11337 U, V and W projection rows in all 12 float lanes. Reuse
the live cloud projector for the particle source, sampling LOD 0
as the writer does. The Pre-Shading receiver helper instead uses
a depth-dependent mip and applies the cloud strength separately.

Two stock runs gave matching per-subresource hashes at E12562
and E12563 across forced replay, cached reads and rewind.
The Vulkan SPIR-V round trip and its removal each reproduced
all 1,632 output bytes and the input hashes. Two global VS7=0
replacements gave the same perturbation: 14 input subresources
changed before the writer, and 24 output W values changed with
XYZ intact. The upstream changes prevent assigning this result
to the E12563 sampler alone. Use stock readbacks to verify
operands before accepting a perturbation. Local repeat artifacts
are in `fcsf-writer/parity-control` and `fcsf-writer/frontier-control`.

Stock RenderDoc DebugVertex then confirmed the recurrence without
shader replacement. Instances 0, 1, 2, 10, 25, 50, 75 and 101
all produced the exact captured W bit pattern. Independent CPU
float32 interpolation, clamping and addition also matched all eight
records when given the traced target, prior fraction and integer
part. The sampled targets included 0 and 1. Instance 0 used
s=0, t=1 and prior fraction 0.9680756330490112, then wrote
0.9696718454360962. See the local `fcsf-writer/debug-samples`
report and script. CPU sampling from separate stock readbacks
also matched all eight BC4 samples and all seven in-bounds D16
comparison samples. Instance 75 sampled entirely outside the
shadow map with reference depth 0 and returned 1. Each BC4
footprint had four taps of 1, and each in-bounds comparison
footprint had four equal comparison results. These plateaus
leave mixed-tap weights and border color unverified. See local
`fcsf-writer/stock-textures/cpu-samples.json`. Coverage of the full
102-instance draw and the mapping to the 40 visible particles
remain open.

`BOTW_FIELD_HAZE_SHADOW_TARGET=1` is a current-frame comparison
for the ReducedFieldHaze route with `--terrain-deferred`. It
evaluates the cloud projection at LOD 0 and the main-light
shadow comparison at the pre-eye-pull particle center. A flat
varying carries the center to the fragment, where Bevy's
directional shadow bindings are visible. A first vertex
sampling attempt failed pipeline validation on that visibility.
The working shader samples the Bevy cascades and uses current
projector scroll plus U[28].y=1 as the tested uniform value.
It evaluates the clamped target directly, before the existing
0.8 multiplier. The simulation still stores its previous
approximation. The native history and native cascade inputs
remain separate implementation tasks.

On the 142924 same-build test, both arms use the registered
cloud phase, field warmup and volume haze at 0.35. Switching
only this diagnostic changes mountain RGB8 MAE from 19.409
to 9.493 codes and full MAE from 9.047 to 8.741 codes. Signed
mountain bias falls in each channel to (−7.025, −5.239, −2.823)
codes. This isolates the value of the two live inputs on that
image with a current-frame target. See local
`compare-fcsf-shadow-target.ps1` and `fcsf-target-scores-142924.json`.

Independent shell processes isolate each holdout arm from
the other scene's warmup environment. In 133790 both images
are pixel-identical (full 11.775 and haze crop 9.675 codes
MAE). At 85916 full MAE stays 8.578 and haze crop stays
10.000 codes, with zero pixels moving more than two codes
per channel. An earlier interleaved run inherited the rain
wind history in the snow-night arm and is excluded. These
snapshots establish the daytime benefit and two no-regression
controls within their tested inputs. They leave the option
off by default until the live state and broader cases are verified.

### Hillside daylight Expand red crossover

On 78333, match half-resolution pixels classified as terrain
(D16 code 1028 in both renders) in (x=20–619, y=20–339).
Reject depth pairs whose difference exceeds 0.5 m or 2% of native
depth, whichever is larger. The saved stage exports use the measured
moisture and the viewer's existing projection. On the 50,741 matched
samples under 20 m, Expand red differs by 13.064 R8 codes MAE.
Pre-Shading red differs by 13.496 codes. Recover the effective viewer
cloud multiplier from the saved Pre-Shading red divided by viewer
Expand red. Keep that multiplier, substitute native Expand red, and
quantize to R8. The Pre-Shading error then falls to 0.434 codes.
Repeating with the other tested full-resolution depth tap gives
13.357 to 0.424 codes across 51,130 samples with nonzero viewer
Expand red. The local script and metrics are
`hillside-moisture-78333/crossover-expand-shadow-78333.cjs` and
`crossover-expand-shadow-78333.json`.

The substitution is an offline A/B. It locates the main near-field
disagreement at or before Expand red on this geometry cohort.
Identify the native shadow-map writers before adjusting cascade math
or bias. A downstream final HDR or display gain has not been measured
in this A/B.

Terra’s independent localization uses both depth/class checks and
a viewer-minus-native threshold of 32 R8 codes. Two hand-drawn
ground rectangles near the visible characters contain 2,907 of
the 2,940 affected samples. The rectangles are half-resolution
`[270,400) × [270,340)` and `[500,620) × [240,340)`.
The second, independent material snapshot gives 15.245 codes on
flag-agreeing samples under 20 m and 15.261 on flag-mismatching
samples. Receiver flag disagreement does not explain the concentrated
misses.

Original E11585 binds a 720² D16, three-layer shadow array. The
receiver split distances from the original constants are 6.341,
23.390 and 120 m. Copies E11565, E11569 and E11573 populate the
three corresponding layers. For eight separated severe receiver taps
in each rectangle, use the recorded projection to estimate the
un-offset center map pixel and run Pixel History on the matching
source layer before the copy. The first depth writer crosses the approximate visibility cutoff at
six of eight centers in the Link rectangle and seven of eight in the
right rectangle. These are center tests, so they do not reproduce the
receiver's PCF and geometric offset.

E7261 is a near-cascade skinned draw with 2,653 vertices; it
blocks three tested centers in the Link rectangle and projects
to full-resolution X=595–697, Y=447–581 on Link at 4.45–4.87 m.
E7301 and E8044 also use skinning and project onto the same actor.
In the right rectangle, E8075 blocks four tested centers and
projects its 1,422 skinned vertices to X=1166–1311, Y=364–473,
over the right-hand character. E8095 and E8156 also project over
that character. This confirms skinned caster coverage at the
sampled centers. Keep the two character regions in the whole-image
residual ledger and exclude them from static shadow tuning while
Link rendering is paused. The local replay artifacts are
`worker-resume-20261201/hillside-native-cascade.json`,
`hillside-caster-writers.json` and `hillside-caster-bounds.json`.

#### Static receiver and measured-matrix control

The independent renderer uses the three live native-shaped
projections in the 78333 control. A second render uses the original
measured matrices via `--shadow-fixture`, with the same three split
distances, camera, clock, wind, cloud and moisture. Full-frame RGB8
MAE moves from 11.151 to 11.142. The right ground crop, with the
same HUD and subject exclusions, moves from 30.585 to 30.581
across 25,600 displayed pixels.

A separate comparison uses the saved near-terrain stage readbacks
above. Exclude both measured actor shadow rectangles and the screen
bounds of the two sampled actor casters. Remaining Expand.R error
is 0.225 R8 codes MAE for the (0,0) depth tap over 35,865 samples,
and 0.245 for the (1,1) tap over 36,294. Only 37 and 32 samples
respectively retain an excess greater than 32 codes. On the
same-class, depth-matched static right crop, near Expand.R error is
0.694 and 0.157 codes on 634 and 616 samples respectively. This
matched subset covers a small share of the displayed crop. The
[full-resolution material IDs](#hillside-right-slope-short-grass-color-control)
establish the separate actor surface coverage discrepancy.

These controls leave specific static edge and mid-cascade errors
open. They deprioritize general CSM tuning for the broad ground color
difference in the registered clear image. The local reports are
`shadow-fixture-78333-ab/out/fixture/score.json` and
`shadow-fixture-78333-ab/matched-static-visibility.json`.

#### Tarrey daytime ground-cover comparison

An additional CPU control holds the 19 partial-density tile
origins fixed. Sampling the four baked corner elevations at
256 endpoint scale recovers 18/19 distance codes, compared
with 17/19 at 255 endpoint scale. The remaining tile has
origin (3950, −1600) and produces 1496 versus reference 1497.
This score uses the reference code inverted from fixture
density. It does not validate tile eligibility or live
submission. The local `drawcross-audit/run-audit.ps1` runs the
comparison and writes per-origin `distance-audit.json`.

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

##### Paired Tarrey DrawCross coverage

`BOTW_CROSS_CARD_SCENE=night` verifies the 12902 draw interval
E3398–E3962 with E3440 as the full-template anchor. The vertex
shader digest is identical to daytime E4588. Both original frames
have 1 full draw, 188 Morton-bin draws and 22 tile origins.
Every paired tile has equal density, corner heights, template
selection and Morton mask. The wind phase and power differ.
The night capture confirms both 576-card templates, both Morton
orders and all nine authored atlas mips.

With the current renderer, observed moisture, the terrain clipmap
and fixed cube face 0, replay each frame with and without its own
`--cross-card-fixture`. The latest linear-emission rebake is held
out of both arms to isolate ground cover. The crops below avoid
the on-screen actor and the primary light sources.

| Crop (exclusive end) | 4188 before → after | 12902 before → after |
| --- | ---: | ---: |
| Full frame | 13.424 → 13.264 | 11.915 → 11.838 |
| Left foreground `[0,470) × [525,720)` | 10.840 → 10.353 | 10.522 → 10.414 |
| Near path `[740,962) × [455,565)` | 11.244 → 9.289 | 14.684 → 13.373 |
| Far path `[280,581) × [450,525)` | 7.688 → 6.944 | 7.011 → 6.576 |

Values are displayed RGB8 MAE. This comparison establishes a
visible paired benefit with captured tile records. Runtime tile
eligibility, color generation and near depth remain open.
The original 4188 MRT and AO audit used a captured viewer frame.
The present 12902 A/B compares screenshots and has no viewer
depth/RT1 readback. Keep the fixture opt-in.
Local evidence is in `night-native-cross-input.json`,
`drawcross-audit/cross-fixture-12902.json` and
`tarrey-cross-pair/presented-score.json`.

##### Forward DrawCross overwrite after Scene Compose

JP v208 frame 4188 uses deferred class 4 for these ground receivers.
In the independent Vulkan capture before this fix, Scene Compose E22558
produces linear HDR `(0.64746, 0.60742, 0.15771)` at pixel `(838,472)`.
Pixel History shows an unblended 28,608-index draw at E24108 replacing
it with `(0.52100, 0.36792, 0.07355)`. Its fragment shader and
256×128 BC3 atlas identify `CrossMaterial`. Five tested receivers
retain the same D32 depth. The late fog blend changes red by at most
0.00049 at those points. The two rendering routes shade coincident
coverage and the second one wins.

`CrossMaterial` uses `AlphaMode::Mask`, so Bevy 0.19.1 queues its
fallback in `AlphaMask3d`. The field G-buffer includes the fixture
without `--field-grass-gbuffer`. Enabling that flag submits batches
of live grass, while the three tested Tarrey path crops remain
pixel-identical. The draw guard now applies to both `Opaque3d` and
`AlphaMask3d`. It skips a registered field entity's forward draw
only in a view with prepared deferred composition. Prepass and
shadow phases retain their own draw functions.

The corrected Vulkan replay has byte-identical D32, RT1, RT3, Expand
and Scene Compose readbacks. At the same five receivers, Pixel
History shows the later fog and alpha writes. The unblended
overwrite is gone. At `(838,472)` the HDR display input is now
`(0.64697, 0.60742, 0.15771)`.

Repeat both cameras with the 12-tick authored fire, the frame 27/7
FSHU overlays and the existing `--cross-card-fixture` inputs. Use
the light-off day arm and the complete scene-occlusion night arm
of the [fire factorial](#factorial-test-for-emission-and-locational-lighting).
Both arms use the same camera and lighting controls before and after
the code change. The right-path bounds are `[745,950) × [460,565)`.

| Displayed RGB8 MAE | 4188 before → after | 12902 before → after |
| --- | ---: | ---: |
| Right-path rectangle | 9.99 → 7.97 | 11.27 → 9.27 |
| Same class, depth, albedo and normal in the right path | 12.66 → 4.97 | — |
| Full frame | 12.407 → 12.176 | 11.515 → 11.328 |

The tighter 4188 cohort retains 3,116 class-4 pixels with depth
within 5 mm, albedo within 4 RGB8 codes per channel and normal
within 4°. Its mean displayed signed RGB error changes from
`(-5.48, -10.36, -9.57)` to `(+0.63, +4.62, +5.09)` codes.
The residual includes a positive cyan bias and spatial coverage
differences. The selected 12902 probe at `(838,472)` is unchanged,
even as the surrounding right-path rectangle improves.
[Comparison and Pixel History method](experiment-appendix.md#drawcross-forward-overwrite).

##### Tarrey paired road HDR and reduced fog

Use the same 624 class-4 terrain pixels in the daylight and night
captures and in the four independent-renderer arms. Match the native
and viewer G-buffers within 5 mm of camera-axis depth, 4 RGB8 albedo
codes per channel and 4° of normal angle. Intersect both capture times
so a changing surface cannot masquerade as a lighting response.
The primary rectangle is `[720,960) × [420,480)`. The adjacent
`[745,950) × [480,565)` holdout retains 137 pixels. The two viewer
light configurations share the camera and scene state within each
frame. The off arm has no authored local lights. The on arm uses
`--authored-local-lights --local-light-occlusion-bake`.

| Native stage | 4188 | 12902 | Extent |
| --- | ---: | ---: | --- |
| PreShading | E11389 | E9763 | 640×360 in a 640×368 allocation |
| Main Scene Compose | E12911 | E11236 | 1280×720 |
| Reduced-effect upsample and blend | E13390 | E11757 | 1280×720 |
| Display HDR consumer | E13867 | E12258 | 1280×720 |

At main Scene Compose, PS10 reads the two-layer R11G11B10F
light buffer. PS6 and PS7 supply reduced depth and normal guides.
The viewer with authored lights enabled is already dark in the
night cohort. The median viewer-minus-native linear HDR at Scene
Compose is `(-0.0400, -0.0238, -0.0052)`. It reaches
`(-0.0611, -0.0800, -0.0757)` at the display input. The only
measured native HDR write in that interval that changes these
624 pixels is the reduced-effect composite. Its mean RGB addition
is `(0.02333, 0.02608, 0.00906)` by day and
`(0.00631, 0.03450, 0.04994)` at night. The neighboring
night holdout changes by less than 0.0007 in each mean channel.

Both composite draws use PS0 RGBA16F effect, PS1 full R16F
depth and PS2 half R32F depth. On the matching half-resolution
samples, native 12902 E11636 (24 indices) raises the effect RGB
by `(0.02941, 0.05238, 0.05963)` and lowers alpha by 0.11349.
The subsequent E11744 Fog01 changes the same values by
`(-0.00001, 0.00347, 0.00276, -0.01341)`. The two writers
also occur in the day frame as E13330 and E13377. In daylight
the 24-index draw has much less influence. These are before and
after attachment values at nearest half texels. Final HDR uses the
depth-guided sample and the effect alpha transmittance.

The two standard camera masks both contain 38 native draws.
| Frame | Update draw range | Copy to Fog01 input | Mask mean before → after | Earliest matching warmup |
| --- | --- | --- | --- | --- |
| 4188 | E11123–E11197 | E13363 | 1.45578 → 0.93854 | `240,6a69a5b8` |
| 12902 | E9473–E9547 | E11640 | 1.43632 → 1.04696 | `218,59bbc398` |

The published active masks match the 160×90 writer rectangles
byte for byte. Each warmup reproduces all the active ages and
random states. Additional clock/seed pairs fit the same records
91 ticks apart. Stream-out E6201 and E5136 provide the sampled
wind. A static warmup control holds the observed current wind
for all ticks. The previous wind history remains unknown.

| Displayed RGB8 MAE | 4188 | 12902 |
| --- | ---: | ---: |
| Shared right-path cohort, authored lights on / camera fog off | 14.03 | 40.93 |
| Same configuration with live Fog01, VFog 0.35 | 13.43 | 38.72 |
| Live Fog01 plus matching phase and constant measured wind | 13.30 | 39.93 |
| Adjacent holdout, fog off → live Fog01 | 8.45 → 9.37 | 3.61 → 3.98 |
| Full frame, fog off → live Fog01 | 12.25 → 14.76 | 11.32 → 10.14 |

The matching phase uses `BOTW_CAMERA_MASK_WARMUP`,
`BOTW_CAMERA_MASK_WIND_HISTORY` and `--warm-precipitation`.
The light-on control reduces the cross-time RGB8 response
error from 32.45 to 31.05 codes in the main cohort. The live
Fog01 control leaves the renderer defaults in place. The 24-index
effect and the earlier Scene Compose residual require separate
attribution.

For the 24-index effect, the mip 0 payloads in PS0, PS1 and PS2
match GameResident textures `98373450`, `6419935c` and
`eba3e940` respectively. The exact two GX2 programs distinguish
the close layer from the distant emitters that share these textures.
Cemu transferable-cache entries
`5c0a3a203ac0be14_0000000000000000` and
`9d6a5c4960d67aa2_000000000001c24b` decode to SHA-1
`01516f62f96a0794cdb78069a22145de4d8043d1` and
`020916ca4d1175e8281259c4d9b69c2cd2cdeb89`. Both match the baked
`GameResident::FieldHaze_Lv01/Haze_30` emitter. The native draw
contains six instances by day and seven at night. The fragment
program also reads reduced depth and a cube-array view.

###### Live near FieldHaze draw

Remove the native E11636 fragment output and repeat the view.
On 12902, the presented target recovers its original
bytes after the shader is restored. Removing the draw changes
23,708 presented pixels. Its absolute contribution is 13.19
RGB8 codes across the shared cohort, with on-minus-off means
of `(5.21, 11.81, 20.25)`. Daylight restoration failed the
byte comparison. Use the direct readbacks for day attribution.

[Native selective dropout](../../captures/research-figures/tarrey-night-near-field-haze-native-ab.png).

The native layer blends RGB with SrcAlpha, InvSrcAlpha
and alpha with Zero, InvSrcAlpha. It tests depth and leaves
the stored depth intact. Add the runtime layer to the half-size
RGBA16F effect target ahead of live Fog01. Generate the 24-index
meshes from the baked primitive and particle simulation, then
use the reduced depth and ordinary depth-guided composition.

The pixel program warps slot 1 UV by slot 0 red and alpha.
The offset is `(2·t0.ra−1)·warpScale·Sem4.y` with the
authored `warpScale=(0.1,0.1)`. The RGB interpolation weight
is the squared warped slot 1 RGB. Opacity multiplies slot 1
and slot 2 alpha with vertex alpha, subtracts the first color
alpha and applies a saturated slope of four. The result is
weighted by the second color alpha, emitter alpha and
`saturate((sceneZ−particleZ)/3 m)`. Scene depth is the
half-resolution normalized linear depth.

The native vertex program outputs the sampled LightAnalyzer
ambient, sky LUT fog and the other fog weights. Both captures
have zero height fog in the close emitter's saved vertices.
The runtime uses its existing cube-derived effect lighting
and atmospheric lookup while those vertex terms are being
matched. For this diagnostic enable `BOTW_FIELD_HAZE=1`,
`BOTW_NEAR_FIELD_HAZE=1` and `--warm-precipitation` on
the frozen registered views. The Camera ELink tree selects
the authored near asset. The explicit unset nearby material
now compares as distinct from each named enum entry. The old
numeric fallback collided with the unresolved Stone and Sand
labels and prevented the clear near branch from playing.

The first live control produced three particles for 4188 and
four for 12902. Its shortened PS hash sent the emitters through
the ordinary particle path. The night full-frame change
11.319 → 11.272 RGB8 codes belongs to that forward control.
Both locator metadata arms below use that forward control.

With the full digest, the renderer records the near draw in
the 640×360 RGBA16F target. The night Vulkan replay identifies
E24625 by its three texture inputs, reduced depth and native
RGB and alpha blend state. The draw submits 384 indices.
The mesh reserves 16 primitive slots, of which four are live
in this run.

| 12902 isolated reduced attachment | Original | Viewer E24625 |
| --- | ---: | ---: |
| Texels with transmission decrease above 0.001 | 4,319 | 16,718 |
| Mean transmission decrease on the shared road samples | 0.11349 | 0.21228 |
| Mean RGB change on the shared road samples | `(0.02941, 0.05238, 0.05963)` | `(0.06689, 0.08827, 0.07590)` |

The two coverage masks have intersection-over-union 0.222.
In the same-build screenshot pair with the repaired lamp
metadata, enabling the reduced layer moves night road cohort
MAE from 18.584 to 17.364 RGB8 codes and night full-frame
MAE from 11.253 to 12.333. The measured day cohort stays at
7.205 while day full-frame MAE moves from 12.237 to 12.343.
The RenderDoc night run has a different near particle
appearance from the standalone run. Use its paired
attachment readback for pass attribution and keep the
same-build standalone scores for the display comparison.

The alpha blend changes transmittance by multiplication.
For a destination transmittance `T_before > 0`, the
draw's equivalent opacity is `1 - T_after / T_before`.
This factors out any attenuation already in the target.
On 12902 read the active 640×360 region from the original
E11636 attachment (368 stored rows) and viewer E24625.
All active texels pass a common `T_before >= 0.125` gate.
With equivalent opacity above 0.01, original support is
4,066 texels and viewer support is 16,203, with IoU 0.219.
Their opacity-weighted centroids are (429.9, 223.4) and
(374.8, 199.6) in reduced-buffer pixels. On shared support,
the viewer centroid is (428.9, 218.3). About 73% of the
viewer's opacity mass above that threshold lies outside
the original support. A zero-padded binary cross-correlation
tests all integer translations of the viewer support,
counting texels outside the original image in the union.
The best shift (+17, +19) raises the intersection from
3,648 to 3,926 and the IoU from 0.219 to 0.240, close to
the 0.251 ceiling set by the support sizes. Translating
the current footprint alone leaves the excess coverage.
It does not by itself distinguish more live particles from
larger projected primitives or excessive opacity per particle.
See `near-12902-normalized-opacity.json`,
`near-12902-translation-control.json` and the paired
attachment figure in local `tarrey-paired-hdr`.

Post-VS data separates the two visible lobes. Only one of
seven native instances has a primitive inside the clip
depth volume. Two of the viewer's four live particles reach
that volume; the other two are behind the camera. The viewer's
extra left primitive covers the only opacity support left of
reduced x=160, accounting for 4,342 texels and 252.54 opacity
units. The right region still has 11,861 viewer texels and
1,967.33 opacity units, versus 4,066 and 435.88 native.
The right viewer primitive's projected vertex bounds are
x=290–547 and y=114–319. The native bounds are x=310–597
and y=158–393 before viewport clipping. The viewer's
right bounds are smaller and higher in screen space even
though its effective opacity covers more of the image.
These measurements point to placement, depth intersection
or opacity on the right in addition to the extra left mesh.
The viewer's four active particle ages are 10, 31, 41 and 62
ticks. The native attribute decoder used for `FieldHaze_Plus`
cannot read age at E11636 because this draw lacks its
`attrDataSem7` binding. See `near-12902-particle-inputs.json`
for the clip-space evidence.

Both draws sample a 640×360 R32_FLOAT normalized linear
depth texture. On E11636 the perspective-interpolated
`Sem3.xy / Sem3.w` lands at the center of each active texel,
so point and bilinear center lookups agree in this replay.
Decode scene depth as `1 + 24999 * NLD` and original
particle depth as `25000 / (25000 - 24999 * Sem3.z / Sem3.w)`.
E24625 loads the texel by integer coordinates and interpolates
view-axis depth from the vertex `factors.z`. Both fades use a
3 m range.

On 3,648 right-lobe texels with one triangle from each
renderer and opacity above 0.01 in both, median scene
depth is 16.246 m original and 16.250 m viewer. The particle
is at 12.550 m and 13.848 m respectively. Substituting only
original scene depth into the viewer calculation changes
opacity MAE from 0.07823 to 0.07778. Using the complete
original fade increases it to 0.09676. The viewer's fade is
already stronger, averaging 0.734 versus 0.936 original.

GLSL and SPIR-V stock round trips and restoration are
byte-exact for both reduced attachments. The diagnostic
fragment shaders emit the sampled detail alpha, mask alpha
and post-threshold material term before depth and vertex
fades. Combining them with the Post-VS data reconstructs
observed alpha to mean absolute errors of 0.000128 original
and 0.000079 viewer on the shared cohort.

| Cohort | Detail texture alpha, original / viewer | Mask texture alpha | Pre-fade material opacity |
| --- | ---: | ---: | ---: |
| 3,648 shared opacity texels | 0.530 / 0.966 | 0.833 / 0.896 | 0.162 / 0.225 |
| 5,332 shared-geometry texels with viewer-only opacity > 0.01 | 0.040 / 0.683 | 0.332 / 0.739 | 0.00035 / 0.18747 |

On the shared opacity cohort, replacing the viewer's
vertex fade alone gives opacity MAE 0.05652. Replacing only
the pre-fade material term gives 0.03050. On the second
cohort where the viewer adds visible opacity, the
pre-fade substitution reduces opacity MAE from 0.18091
to 0.000045. The three bound compressed mip chains match
byte for byte across all uploaded levels (8 / 9 / 8).
The warped detail UVs already differ, so the next control
must hold texture data fixed and target UV generation,
sampler state or component selection. These substitutions
are single-capture diagnostic controls.

Local readbacks and scripts are under
`tarrey-paired-hdr/near-soft-fade`, including
`soft-fade-cpu.json`, `gpu-alpha-report.json`,
`gpu-alpha-cohorts.json` and
`textures-and-vertex-inputs-v2.json`.

Two vertex replay controls test which difference is worth
porting. First force the viewer's existing authored-UV
branch for U only, V only, or both rather than using
primitive XY. All three increase right-side opacity MAE.
Second, match the nine vertex indices of the visible
right primitive and substitute only the original UV or
`Sem4.x` values at those vertices. Keep the viewer
clip positions, particle depth, texture chain, samplers and
all other draws. This mixes an original varying with the
viewer geometry for attribution.

| Viewer E24625 diagnostic arm | Right opacity MAE | Original-support opacity MAE | Right presented RGB8 MAE | Environment RGB8 MAE |
| --- | ---: | ---: | ---: | ---: |
| Stock replay | 0.009659 | 0.07474 | 12.153 | 9.958 |
| Original detail UV | 0.011397 | 0.07474 | 13.518 | 10.165 |
| Original mask UV | 0.010507 | 0.07486 | 12.264 | 9.972 |
| Original UVs on all three slots | 0.012171 | 0.07486 | 13.514 | 10.139 |
| Original vertex fade | 0.006891 | 0.05488 | 11.112 | 9.804 |
| Original UVs and vertex fade | 0.008756 | 0.05568 | 11.952 | 9.916 |

In this replay the stock final E25449 color target matches
the PNG byte for byte in RGB. Presented right MAE is the
fixed environment mask restricted to x=[640,1195), y=[350,590).
The vertex fade changes 49,031 presented pixels and leaves
the reduced opacity of the other, left-hand lobe identical.
The stock shader round trip and restoration match.
The original vertex fade is the stronger implementation
candidate. It is independent of the fragment depth fade;
separately, the current right primitive's placement and left
primitive's appearance still need reconstruction. Use the
original near shader branch when deriving the vertex fade.
The `FieldHaze_Plus` oscillator is a separate program.

See `viewer-authored-uv-scores.json`,
`viewer-near-native-uv-scores.json`,
`viewer-near-final-display-scores.json` and
`tarrey-near-right-alpha-ab.png` in the local experiment.

###### Live NearFieldHaze vertex attenuation

The 4188 E13330 and 12902 E11636 draws use byte-identical
vertex SPIR-V. Stock GLSL round trip, restored vertices and
the clip positions of the instrumented vertex shader are
byte-identical on both captures. The nonzero, visible haze
has nine vertices per frame.

Use the expanded vertex world position `P`, its rotated
normal `N`, eye position `C` and particle-centre view-axis
depth `z_c`. Define `H(a,b,x) = saturate((x-a)/(b-a))`.
The measured near program computes the following multiplier
on the emitter's alpha:

`t = H(0.7, 1, abs(dot(N, normalize(P-C))))`

`distance = H(4, 10, z_c) * (1-H(25, 35, z_c))`

`phase = random.x + age / 130`

`alphaMultiplier = t²*(3-2*t) * distance * (1-0.3*(0.5+0.5*cos(2π*phase)))`

The angular thresholds, distance intervals and oscillator
parameters are read from the baked material's static block
(0x5c8, 0x5d0, 0x5d8, and 0xe0–0xfc).
The traced oscillator is 0.997949 at age 11 in 4188 and
0.845656 at age 42 in 12902. The distance ramps are both
fully open on these visible original particles. The
reconstruction matches all 18 visible nonzero
`Sem4.x` values within 3.1e-7. The fragment fade remains
`saturate((sceneZ-particleZ)/3 m)`. The volume selection
and lifecycle still influence which particle appears.

The independent renderer now calls this branch only for
the identified `NearFieldHaze` pipeline under the existing
near-effect opt-in. The same standalone recipe uses frozen
animation and the repaired light locators, live baked
particles, 50° projection, and clear 17:30 and 22:20
lighting. It supplies no sampled per-vertex values from
either reference capture.

| RGB8 MAE, standalone renderer | 4188 before → after | 12902 before → after |
| --- | ---: | ---: |
| Whole environment | 10.596 → 10.531 | 10.296 → 9.966 |
| Right region | 13.347 → 13.001 | 14.846 → 12.890 |
| Shared road cohort | 7.199 → 7.232 | 7.604 → 8.944 |

The full environment and right-region changes improve in
both conditions. The small road cohort degrades. The new
night RenderDoc draw E24609 independently confirms
nonconstant factors from 0.7471 to 0.9461 across its nine
visible vertices at age 31. The CPU expression using the
same vertex data matches within 2.3e-7. This newer readback
has a different visible particle position from the older
E24625 capture. Use the paired standalone images for the
ablation and a same-capture shader control for stage
attribution.

On E24609, replacing only the vertex multiplier with 1
keeps the geometry and inputs fixed. The live multiplier
reduces summed opacity from 1562.91 to 1435.08 and support
above 0.01 from 9,571 to 9,537 texels. No texel gains
opacity, and the centroid moves about 1 px. The GLSL
round trip and restoration are byte-exact. In this capture
the live opacity centroid is about (264,199), while the
original night draw is about (430,223), in reduced-buffer
pixels. This bounds the fade's contribution and leaves the
particle placement as a separate discrepancy.

Local evidence is in `tarrey-paired-hdr/near-soft-fade/native-fade-live-path`:
`independent-fade-model.json`, `live-final-score.json`,
the before/after PNGs, and the E24609 Post-VS report.

The original particle lifetimes are 170.79–194.04 ticks by
day and 91.79–119.39 at night. Warmup uses the active
ELink rate and LifeScale at initialization. Reproduce the
birth and wind history before aligning the remaining
coverage. Keep the reduced control opt-in.

###### Near haze birth and stream-out chronology

The captured Camera birth matrices for `FieldHaze_Lv01`
are level in both 4188 and 12902. Preserve their translation
and yaw and remove camera pitch from this asset's
placement. The independent renderer's other Camera
asset matrix modes still use their existing source.

Recover the u32 LCG state from four consecutive particle
random floats and rewind one step to recover the random
lifetime reduction in [0,30). All 13 native particles
give a unique state. With a base lifetime of 250 ticks, the
implied birth LifeScale ranges are 0.923–0.936 for 4188
and 0.460–0.502 for 12902. The renderer's unmatched night
warmup uses 0.350. Inverting the baked `風の強さ` LifeScale
curve gives equivalents of 2.44–2.92 and 7.74–8.34 in the
original, and 10.0 in the renderer. These are the ELink
property values at birth; the mapped, sheltered wind used
in stream-out is a separate value.

The earlier two LCG samples predict the XZ birth point
with the existing circle-fill radius and angle to about
0.71 mm RMS over the 13 particles. Slot values
`Sem5` and `Sem6` are CPU-written big-endian birth data;
`Sem3` and `Sem4` are GPU-written little-endian current
position and velocity. Read them accordingly even when
the replay presents all vertex attributes as UINT.

Find the producer before the 24-index render draw by
matching the exact destination byte ranges of its two
particle streams. E12487 in 4188 writes 96 bytes per
stream, copied at E12491 and E12495. E10873 in 12902
writes 112 bytes per stream, copied at E10877 and
E10881. Each captured stream-out result matches the
subsequent copy byte for byte. The two producer shaders
have identical SPIR-V. The existing FieldHaze Plus FCSF
single-tick equations, supplied with these draws' own
uniforms, positions and projection, reproduce all 13
updates to within 0.84 µm in position and 1.5e-9 m/tick
in velocity. No depth-collision hit occurs among
these particular 13 updates.

The existing emission accumulator and 9-tick base
interval generate the observed 10, 21 and 32 tick
birth separations. Rewinds across emitted particles
recover 13, 14 and 15 LCG steps respectively for
these single-particle intervals. Calibrate a frozen
warmup from the captured ages and recovered states.
The day diagnostic uses 194 ticks, LCG seed
`80317d1f`, and LifeScale 0.930. The night diagnostic
uses 210 ticks, seed `8e54d009`, and LifeScale 0.4873.
Rounded scales here are for description; use the
local JSON values for the recorded scores.

Apply the inputs through `BOTW_NEAR_FIELD_HAZE_WARMUP`
as `ticks,hexSeed,lifeScale` under `--warm-precipitation`
and the existing near-haze opt-in. This selects ordinary
simulation births. At a frozen snapshot, sample the last
Calc clock for the draw and `BOTW_NEAR_FIELD_HAZE_WARM_REPORT`.
The original six day and seven night particles all match
the real renderer's ages and random states. The day
renderer retains two additional particles. Uniform
LifeScale and the recovered phase do not specify the
original's full history.

| RGB8 MAE, fixed camera | 4188 | 12902 |
| --- | ---: | ---: |
| Environment, level basis only | 10.550 | 9.915 |
| Environment, registered near warmup | 10.540 | 9.666 |
| Right region, level basis only | 13.057 | 12.725 |
| Right region, registered near warmup | 12.979 | 11.318 |
| Shared road, level basis only | 7.199 | 10.812 |
| Shared road, registered near warmup | 7.249 | 11.002 |

The matched age-42 night particle still has a
1.34 m vertical position difference and roughly
2.55 m horizontal difference against the original
when warmed with the viewer's starting wind. An
independent control can hold the final captured
mapped wind over the warmup using
`BOTW_NEAR_FIELD_HAZE_WARM_WIND=open,sheltered,x,z`.
Keep this separate from the emitter birth LifeScale.

The 4188 stream-out uses mapped open/sheltered speeds
1.612/1.694 and XZ direction (−0.7071,+0.7071). The
12902 values are 2.596/2.600 and (−0.6082,+0.7938).
Holding these terminal samples through warmup reduces
the matched visible particles' horizontal errors from
0.233 m to 0.011 m (4188 age 11), and from 2.552 m to
0.273 m (12902 age 42). Their vertical errors remain
1.656 m and 1.336 m. The night right-region error
increases from 11.318 to 11.932 at the same time that
its small road error falls from 11.002 to 9.886.
The wind values at capture constrain one tick while
their longer history remains open.

The native visible particles are already born below
the Camera emitter origin. For age 11 and 42 respectively,
the world birth heights are 233.4706 m and 233.4485 m.
Project each point into its native stream-out's D32 input
and reconstruct the height at that pixel's scene depth.
Along those two rays the scene heights are 233.4738 m
and 233.4372 m. This supports testing the viewer's
existing heightfield projection at birth and does not
establish which original scene-surface query was used.

In the registered warmup, `BOTW_NEAR_FIELD_HAZE_WARM_GROUND=1`
uses that heightfield for births. With the observed-wind
control also active, vertical position errors of the
matched visible particles fall to 2.35 cm in 4188 and
1.93 cm in 12902. On 12902 the right-region MAE falls
from 11.932 (wind alone) to 11.472, while the road cohort
regresses from 9.886 to 15.062. Near-haze position parity
and road brightness therefore need separate verification.
The setting is explicit in the registered diagnostic
and ordinary runs keep their existing birth placement.

Artifacts in `tarrey-paired-hdr/near-soft-fade/native-fade-live-path`
include `near-birth-rng-resolved.json`,
`near-birth-warmup-prediction.json`,
`near-last-calc-live-scores.json`,
`near-producer-draw-validation.json` and
`near-streamout-tick-model.json`. See
`near-observed-wind-live-scores.json` and
`warmup-ground-wind-scores.json` for the controls.

###### Tarrey paired class-4 albedo substitution

The same camera's near-left crop has a static color difference
in both 4188 and 12902. Use the current independent renderer
with 42 authored local lights and 42 baked occlusion matches
in both frames. At 612 common pixels in
`[310,350) × [610,680)`, both captures on both sides have class 4
and the native-to-viewer camera-axis depth difference is at most
5 mm. Class 4 identifies the deferred material class. The original
draw sequence is resolved in the material-overlap trace below.

Substitute only the native RT1 RGB at those pixels in the
viewer composition fragment shader. Decode the stored
`R8G8B8A8_SRGB` codes to linear color and preserve viewer
alpha and the other lighting inputs. The native albedo code MAE
on the patch is 34.03 by day and 34.11 by night. The affected
composition targets are viewer E22822 and E22733. The corresponding
native target readbacks are E12911 and E11245. The full attachment
and offscreen display round-trip and restoration match byte for byte.

| Error on the matched patch | 4188 stock → substitution | 12902 stock → substitution |
| --- | ---: | ---: |
| Linear composition HDR MAE | 0.12320 → 0.03878 | 0.03333 → 0.01137 |
| Display RGB8 MAE | 21.723 → 7.705 | 18.365 → 6.499 |
| Adjacent 625-pixel holdout display RGB8 MAE | 8.139 → 8.139 | 4.501 → 4.501 |

Of the 612 patch pixels, 610 and 612 change in the composition
attachment, with zero changes outside. The measured color
improvement isolates the albedo contribution under both
lighting conditions. This replay replaces a sparse set of
inputs for attribution.
[Local paired patch comparison](../../captures/research-figures/tarrey-paired-albedo-substitution.png).

###### Native object-to-terrain material blending in Tarrey

The captured Spring pavement triangle has identical baked positions
and ordered indices to the mesh used by Wii U E3362. Its daytime viewer
counterpart is E20540 in the normal prepass and E23168 in forward
rendering. In the main projection the three vertices of primitive
398 agree within 0.062 px. Its viewer forward draw changes zero
HDR pixels in the inspected frame. The scene depth is closer than
the mesh at the three measured pavement positions.

On native Wii U, E3362 by day and E2214 by night initially write
the Spring's material and its hardware depth. After the depth
update to the nearer ground, read the same RT1 and D32 again.
The writer is E5934 by day and E4763 by night. Both use the same
fragment program as [Hateno E5681](wiiu-field-shading.md#live-terrain-material-sample-in-frame-3830).
PS0 and PS1 supply the previous albedo and encoded normal. PS3
supplies the corresponding linearized scene depth. The draw writes
the blended material and the closer terrain's depth. Color and
depth identify different stages of this surface's construction.
Direct prefix readback finds the later writer even when Pixel
History omits it.

| Daytime pixel | Closer terrain offset (mm) | Fresh terrain weight | Prior / fresh / blended RT1 RGB (sRGB8) |
| --- | ---: | ---: | --- |
| (338, 618) | 50.80 | 0.26548 | (136,115,89) / (45,54,33) / (120,103,79) |
| (349, 621) | 59.54 | 0.31659 | (148,125,99) / (45,45,31) / (127,108,84) |
| (315, 611) | 17.30 | 0.09558 | (123,101,82) / (42,43,27) / (118,97,79) |

Save the final mix weight to RG8 and inspect the fresh terrain
albedo in a separate shader replacement. Stock round-trip and
restore match all five attachments, including hardware and
linear depth. The weight replacement changes only RT0. The
fresh RGB replacement changes only RT1.

These draws cover 527 of the 612 matched pixels. The median
weight is 0.21323 by day and 0.21375 by night. Decode the previous
and fresh RT1 from sRGB, interpolate in linear space with that
weight and encode to sRGB8. The reconstructed RGB agrees within
one code at every measured pixel in both captures. Mean error
is 0.0734 and 0.0715 codes, respectively. The native old material
mode that disables its contribution is clear at the three sample
points. The observed view scale is `C[17].y = tan(25°)` for the
registered 50° vertical field of view.

The depth, material and blend branches explain the large paired
albedo difference without a mesh placement change. The runtime
counterpart needs a separately rendered prior object material and
depth, followed by terrain's conditional blend. Terrain's existing
nearest-depth prepass can remain the depth source for downstream
lighting. [Local prior, fresh, blended and weight readbacks](../../captures/research-figures/tarrey-native-object-terrain-blend.png).

###### Live object-to-terrain material blend

`BOTW_FIELD_TERRAIN_OVERLAP=1` independently rasterizes supported
visible static opaque meshes into an sRGB8 albedo target, an
RGBA8 normal target, a positive view-space eye-depth texture and
an independent reverse-Z depth attachment. This pass uses the
existing meshes, textures, placements and camera. The terrain
G-buffer reads these separate targets where terrain is nearer
and the blend weight is below one. The existing scene-depth
prepass and ordinary forward objects retain their roles.

The initial implementation accepts single-UV textured materials
with identity UV transforms and back-face culling. It uses
mesh normals and a material gloss fallback for the prior objects.
It also uses the terrain's geometric normal in place of the
original terrain normal atlas. The view factor and depth
difference use the original formula with the current camera.
The four additional 1280×720 targets use 14,745,600 unpadded
bytes per view (14.06 MiB). Both Tarrey captures submit 1,741
indexed draws and 736,866 indices to the prior pass. They
store positive prior eye depth at 79.66% of screen pixels.
Disabling the terrain shader's consumption changes actual
G-buffer albedo at approximately 3.80% of screen pixels.
The output difference measures the consumer's response.
GPU timing, overdraw and memory traffic need independent
measurements before changing the pass's scheduling.

| Display RGB8 MAE in separate 42-light runs | 4188 off → on | 12902 off → on |
| --- | ---: | ---: |
| Common 612-pixel pavement patch | 21.723 → 13.218 | 18.365 → 10.897 |
| Left-ground rectangle `[150,470) × [540,680)` | 12.967 → 12.104 | 10.197 → 9.099 |
| Adjacent 625-pixel holdout | 8.139 → 8.139 | 4.501 → 4.503 |
| Full frame | 12.325 → 12.255 | 11.330 → 11.217 |

The displayed gain now comes from independent geometry and
materials. To separate the effect from frame history, repeat both
arms in each overlap-on capture. Locate the terrain fragment by
its three prior-material bindings and replace the group 2
binding 2 depth fetch with zero. This invalidates prior material
for the blend while preserving the earlier pass and the rest
of the frame. Stock, unchanged shader round trip and restored
replay give bitwise-identical G-buffer albedo and display bytes.
The stock and ablated displays also match the corresponding
separate overlap-on and overlap-off screenshots at all pixels.
The G-buffer albedo changes at 35,049 pixels for 4188 and
35,040 for 12902. Display RGB changes at 34,494 and 54,436 pixels.

The Spring pavement's eleven albedo mips match the original BC1
payloads. The native draw uses linear minification/magnification,
point mip selection and no anisotropy. The viewer inherits
linear mip selection and up to 8× anisotropy from the default
object sampler. At three registered pixels on triangle 398,
CPU reconstruction from the baked mips and perspective-corrected
UV gives isotropic LOD 1.12–1.26. Switching from point mip to
isotropic trilinear filtering changes at most 1.5 RGB8 codes before
terrain blending. The estimate leaves anisotropic filtering,
the prior normal/gloss and the terrain atlas contribution open.
[Local independent rendering comparison](../../captures/research-figures/tarrey-live-object-terrain-blend.png).

Read the prior pass at 4188 E27403 and 12902 E27314 and the
last terrain draw at E27840 and E27751, respectively. The
three prior attachment IDs match the terrain bindings in
both frames. All 612 common samples have positive prior eye
depth. Fit the weight to prior albedo, the same-capture
unblended terrain, and the final albedo in linear RGB.
The fitted medians are 0.21078 and 0.20936. The median
absolute component residuals of the fit are 0.000433 and
0.000428 in linear RGB. Fourteen common pixels store exactly
the unblended RGB8 in both frames.

| Pixel | Viewer t, day / night | Native t, day / night | Fresh viewer minus native, day / night (RGB8 codes) |
| --- | --- | --- | --- |
| (338,618) | 0.2552 / 0.2577 | 0.2655 / 0.2659 | (−14, −20, −12) / (−14, −18, −12) |
| (349,621) | 0.3125 / 0.3132 | 0.3166 / 0.3169 | (−3, −6, −5) / (−3, −6, −5) |
| (315,611) | 0.1141 / 0.1142 | 0.0956 / 0.0960 | (−5, −7, −5) / (−5, −7, −4) |

Here `fresh` means the terrain color before the prior-object
material is included. Prior albedo is within six RGB8 codes
per component of the native prior values at these six samples.
Start the next material comparison at the fresh terrain atlas
inputs. The cause of the remaining weight difference requires
the viewer's per-fragment depth and normal.

###### MaterialCmb weight remap before object overlap

In the native E5934/E4763 terrain shader, PS7 supplies the
two material IDs. PS8.B supplies the initial weight `b`,
including a parent sample when `Sem0.w > 0.5`. For the
two sampled MaterialCmb blue values `c0` and `c1`, compute
`h = b * (0.9*c1 + 0.05) / (0.9*mix(c0,c1,b) + 0.05)`.
The shader uses `mix(h, b, saturate(Sem0.w + 8 - PS12[7].z))`
as its final weight. It blends the PS9 albedos before applying
object overlap. This is a separate blend from the prior-object
depth-based weight above.

Replace the native fragment export in separate replay arms.
Store material IDs in RG8, source and final weights as
two UNORM16 values in RGBA8, and each sampled PS9 color
in the existing sRGB target. The stock round trip and restoration
are bitwise equal across the checked attachments. Each arm
checks that attachments outside its output are bitwise unchanged.
Of the 612 registered points, 527 are shaded by the chosen
terrain draw. On those points, there are 308 pairs of IDs (24,0)
and 219 pairs of (24,11) in each lighting state. At (338,618),
the recorded weight changes from 0.13857 to 0.30338 in daylight
and from 0.13861 to 0.30106 at night.

| Reconstruction of native fresh RGB8, 527 points | Day MAE | Night MAE |
| --- | ---: | ---: |
| Two PS9 samples and source weight | 3.052 | 3.056 |
| Same samples and final weight | 0.478 | 0.485 |

Re-encoding the already quantized PS9 samples leaves a maximum
error of three codes in the final-weight arm. The isolated
source-weight arm differs by up to 18 codes. The match
verifies the effective blend and its contribution at these
samples. It leaves the CPU construction of the PS7/PS8
atlas and the exact source-coordinate correspondence open.

On the viewer's overlap-on captures, apply only `h` inside
each of the four existing .mate taps. Keep the original tap
filter, material samples, overlap pass and all subsequent
passes. In the same-capture replay, round trip and restoration
agree bitwise before and after this change.

| Display RGB8 MAE | 4188 stock → tap remap | 12902 stock → tap remap |
| --- | ---: | ---: |
| 612-pixel patch | 13.218 → 13.398 | 10.897 → 11.036 |
| Adjacent holdout | 8.139 → 8.998 | 4.503 → 4.891 |
| Full frame | 12.255 → 12.394 | 11.217 → 11.269 |

The tap remap worsens both frames and the holdout. Keep the
current renderer. Normalizing each tap and then filtering
changes the effective material weights when the tap
denominators vary. The original path selects two layers from
a separate atlas, so the viewer's four independent texel
pairs need their own attribution before using this formula.

###### Atlas data and authored BC1 mips

Native PS7 and PS8 each bind a 512², eight-slice RGBA8
atlas. The two draws read identical slice-7 bytes in day
and night. PS7 uses point filtering and PS8 uses linear
minification/magnification. Neither selected atlas has
a reported GPU write before its consumer.

Compare slice 7 at `[256,512) × [0,256)` with the
`MATE` section of baked tile `5800006D7D.tile`.
All 131,072 PS7 R/G bytes match the two material IDs
and all 65,536 PS8 B bytes match the blend field.
The viewer's three marked samples use the same LOD8
tile at grid (191,102), with a 62.5 m edge, and choose
IDs (24,11) in each of their four taps. The native atlas
coordinates and CPU sampling reproduce the measured
source weights within 5.3e−5 at these samples. The
viewer coordinates lie roughly 0.47 and 0.45 source
texels farther along X and Z. Applying the current
half-texel and scale hypothesis leaves about 0.05–0.08
texels of signed residual. The tested portion proves a
source correspondence; tile borders and other LODs
still need their own validation.

Sample one material pair instead of four in a second
viewer replay. Choose the IDs with point sampling,
interpolate the blend field, then apply the MaterialCmb
remap once. On the existing tile coordinates, this arm
has the same patch scores as the per-tap remap above
to the reported precision. The three checked pixels
choose the same material IDs in every tap, which
reduces the leverage of changing the ID sampling order
inside that patch.

The material table values for IDs 0, 11 and 24 match
the baked UV scale and texture layer. At E5934, native
PS9 samples the 1024² BC1 sRGB `MaterialAlb` array
with linear filtering, point mip selection and no
anisotropy. PS10 samples the 512² linear BC1
`MaterialCmb` with 2× anisotropy. The previous bake
reconstructed all smaller MaterialAlb mips from level
0. The Tarrey asset overlay also held an older
MaterialCmb array.

A targeted `bake --only terrain-textures` now reads
MaterialAlb and MaterialCmb level 0 from Terrain.Tex1
and their authored levels from Terrain.Tex2 in TitleBG.
The old MaterialAlb reconstruction remains the
fallback when the authored chain is missing or incomplete.
For layers 0, 11 and 24, the new KTX2 payloads match
33/33 PS9 and 30/30 PS10 subresources byte for byte at
E5934. The earlier overlay matched 3/33 and 4/30.
The matched terrain texture bake in this run took
0.5 seconds, compared with 4.2 seconds with MaterialAlb
mip regeneration.

Keep the same terrain, objects, lighting and overlap
variant in the Vulkan runs. Replace only MaterialCmb
first, then also MaterialAlb. Both arms still use the
same viewer sampler settings.

| Display RGB8 MAE | 4188 stale / Cmb / both | 12902 stale / Cmb / both |
| --- | ---: | ---: |
| 612-pixel patch | 13.218 / 13.219 / 13.216 | 10.897 / 10.896 / 10.895 |
| Full frame | 12.255 / 12.255 / 12.259 | 11.193 / 11.193 / 11.193 |

The corrected assets remove a verified input mismatch.
Their visual effect at this camera is small with the
current sampler state. These are independent runs, and
the night control differs slightly from the earlier
same-capture ablation outside the patch.

`BOTW_TERRAIN_NATIVE_SAMPLERS=1` sets linear minification
and magnification with nearest mip selection for MaterialAlb.
It requests 2× anisotropy for MaterialCmb through WGPU.
The unchanged route uses trilinear sampling and up to
16× anisotropy for both arrays. The new option matches the
measured filter mode and anisotropy settings. The exact
footprint also depends on the GPU and texture derivatives.

Use both authored KTX2 arrays in the sampler A/B. In 4188
and 12902, the 612-pixel patch moves from 13.216 to 13.217
and 10.895 to 10.894 RGB8 MAE. The full frames move
from 12.259 to 12.244 and 11.193 to 11.174, respectively.
The samples change the look of the materials farther from
the patch. The target area's remaining visible error
still needs a separate explanation. Keep this path opt-in.

###### Native local light contribution

Read the primary packed light attachment across individual native
volume draws. At the chosen half-texels, the two leading variant-102
lights are 4188 E12706/E12716 and 12902 E11040/E11050. The day
draws contribute 0.464 and 0.761 mean linear red. The night draws
contribute 0.581 and 0.699. The current light-on viewer keeps its
median primary increment at zero in this cohort. In daylight a
separate fullscreen pre-shading class draw (E11397) writes after
E11389. Exclude that write when summing local-light increments.

###### Recovering missing model light locators

The viewer's night capture has 22 authored LightPrePass draws.
Read each draw's 128-byte uniform block, RGB increment and
scissor. The primary red increments sum to 0.02914 across the
same 624 receivers. The accepted light nearest to the native
E11050 center is 4.062 m away. A current
`--locational-light-audit` export contains 37 resolved locators,
all with profiles. It contains zero A_06 locators.

The I-3 map tile contains both expected A_06 placement records,
with hashes 1836201597 and 2604287636. Both use the A_06 model
in the actor index. Its `IC_Po_OrangeRamp_E_00` locator survives
in the earlier point-light bake. The FSHU 27 and 7 overlays were
built from a base that had already lost that metadata. Compare
the three relevant GLBs with the earlier local bake. A_01, A_02
and A_06 lack `extras.pointLightLocators` while their BIN chunks
are byte-identical to their donor files.

Restore just those locator rows into each FSHU overlay. The
other GLB JSON values, BIN chunks, existing material animation
frames and map transforms remain identical in this control.
Both viewer runs then submit 42 lights with 42 baked occlusion
matches. Repeat the same executable, views, weather, effect and
light flags.

| Displayed RGB8 MAE | 4188, 22 → 42 lights | 12902, 22 → 42 lights |
| --- | ---: | ---: |
| Same 624 class-4 receivers | 14.029 → 7.205 | 40.978 → 18.603 |
| Entire right-path rectangle | 11.544 → 10.625 | 25.632 → 21.407 |
| Full frame | 12.257 → 12.244 | 11.272 → 11.206 |

[Corrected locator comparison](../../captures/research-figures/tarrey-locator-metadata-ab.png).
The current model bake exports `extras.pointLightLocators`
and the renderer reads those extras. For a fresh bake, use
the same base and v208 update with `bake --only sky,models`.
Inspect the locator metadata when mixing model outputs from
several bake runs. The original and restored file hashes,
backup copies and per-frame screenshots are under
`tarrey-paired-hdr` in the local research scratch directory.

[Reference and live Fog01 crop comparison](../../captures/research-figures/tarrey-road-deferred-and-camera-fog.png).
[Replay export](../../tools/research/export_tarrey_lighting_stages.py) reads
linear HDR, the reduced inputs and each fullscreen draw in the
late interval with `BOTW_TARREY_LATE_STAGES=1`.
[The cohort scorer](../../tools/research/score_tarrey_lighting_stages.py)
uses the original G-buffer exports from the local
`tarrey-ground-stage-readback` directory. The complete stage sets,
cohort scores and reduced-target ancestry are under local
`tarrey-paired-hdr`. Keep the reference images and raw buffers
with those local captures.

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

##### Linear-light emission masks

Pixel History in 12902 identifies E1906 as the writer of the three
lit window samples in G-buffer slot 5. The unmodified replay and
restoration match the stock R11G11B10F values. Its shader multiplies
two separate texture samples from PS5 (64² BC1 sRGB) and PS7
(128² BC1 sRGB) by `6(1 - exposure) * (1, 0.7, 0.4)`.
At (630,247), the sampled linear red inputs are 0.376953 and
0.341309 with exposure 0. The product is 0.771944 before packing,
and the stored red value is 0.765625. The captured UVs are
(0.18627, 0.23157) and (0.29061, 0.37539). PS7 reads the secondary
UV with a view-dependent shift from the PS6 height texture.

The runtime UV distinction is visible in a single-operand replay.
Changing only PS7's UV leaves the sampled prefix unchanged. The
GLSL round trip and restoration preserve all three sampled stock
values.

| Window pixel | Original R | PS7 without view-dependent shift | PS7 on primary UV |
| --- | ---: | ---: | ---: |
| (630,247) | 0.765625 | 0.664063 | 1.187500 |
| (744,254) | 0.953125 | 0.773438 | 1.078125 |
| (740,252) | 0.355469 | 0.386719 | 0.367188 |

The bake was multiplying the encoded RGB components and storing the
result in a linear RGBA8 texture. It now decodes sRGB components from
each source format before compounding them and writes the linear
product. Alpha and non-sRGB inputs remain linear. The packed map
still resamples the second source on the first map's grid and makes
its own mip chain. Separate native filtering, secondary UV and
parallax remain visible sources of error. Re-bake the model
textures for the change to take effect.

The targeted bake uses JP base, v208 and DLC v80 in that order.
Only the two `em_Glass_IchikaraHouse_A_Emm*–Emm` masks from the
re-baked A_03/A_05 model folder replace files in a copy of the
paired scene assets. GLBs, other material maps, render executable,
observed moisture, and cubemap face stay fixed. In 12902, the
window and wall crop `[590,774) × [220,301)` improves from 11.717
to 8.531 RGB8 MAE; full-frame MAE moves from 11.915 to 11.757.
The lamp-pool ROI moves 24.685 to 24.692, with no pixel changing
by more than two codes in a channel. At 4188, the two presented
PNGs have identical SHA-256. This targeted overlay verifies
those masks and the two camera views. Broad scene-material
coverage after a full rebake remains open.

The reproduction commands and per-ROI statistics are preserved
locally under `tarrey-linear-emission` and `score-linear-emission.py`.
[Window comparison](../../captures/research-figures/tarrey-night-linear-emission.png)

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

A direct Scene Compose to display-HDR trace in 12902 confirms
the same stage split. At (1030,469), linear HDR is approximately
(0.8672, 0.0801, 0.0100) after the depth-guided composite E11757
and (14.75, 1.2656, 0.2422) after the 360-index particle draws
E11814–E11822. At (1042,480) the draws leave HDR unchanged.
Use the shared emitter program and its trigger as the test target.
The localized effect and the nearby opaque local-light response
have independent rendering paths. The local readback is
`snow-day-depth/village-fire-trace.json`.

Local evidence under the `fire` run includes
`native-fire-pixel-history.json`, `fire-material-readback.json`,
`fire-effect-texture-matches.json`, `fire-native-emitter-inputs.json`,
`fire-day-night-draws.json`, `fire-emitter-uniform-matches.json` and
`cookset-material-ab.json`.

##### Independent authored cooking-fire playback

The JP v208 ELink entry `Item_CookSet/Chemical_Fire` resolves to
`Chemical_Fire_CookSet` in `Effect/Item_CookSet.sesetlist`.
The three `Fire_Front*` emitters use custom shader 3, switches
`(0,16)`, primitive `eb1d07ed` and the same `fe827e34` and
`7f730a68` textures found in the native draws above. This
asset path and the measured translation identify a reproducible
source for independent playback. The exact native emitter-to-draw
order and particle simulation age remain open.

Bake effects with the normal `bake effects` path to include the
additional authored file. Set `BOTW_AUTHORED_EFFECT_PROBE` to a
JSON file under the ignored research-fixture directory with
`file: "Item_CookSet"`, `set: "Chemical_Fire_CookSet"`,
`translation: [3946.687,233.66858,-1603.1757]` and
`warm_ticks: 12`. Use `--freeze-animation` with each
registered Tarrey camera. The fixture gives the set, location
and tick count. The live effect system simulates particles,
generates their geometry and composites them in the scene.
An automatic ignition lifecycle requires the actor's state.

| Frame | Fire body stock / 6 / 12 / 20 ticks | Ground stock / 12 ticks | Whole frame stock / 12 ticks |
| --- | ---: | ---: | ---: |
| 4188 day | 36.528 / 27.889 / 26.261 / 28.469 | 11.758 / 10.422 | 12.505 / 12.411 |
| 12902 night | 51.437 / 36.034 / 34.142 / 41.343 | 14.793 / 12.816 | 11.808 / 11.649 |

The units are displayed RGB8 codes of mean absolute error.
The body crop is `[998,1075) × [424,486)` and the ground crop
is `[972,1120) × [486,530)` in the 1,280 × 720 frames.
The 12-tick control reduces the missing orange silhouette at
both times. The native body remains brighter and its contour differs.
The [phase comparison](../../captures/research-figures/tarrey-cooking-fire-authored-phases.png)
includes the original, no-emitter arm and all three simulated phases.

The authored `Spotlight` emitter has a CADP payload, an EAC0
animation and no bound primitive or textures. Native LightPrePass
12902 E10950 separately illuminates the ground crop. At its
half-resolution sample (525,244), from full-resolution (1050,489),
the primary R11G11B10 red channel increases from 0.04199
to 0.57031 in that draw and is unchanged through the final additive
draw E11161. The secondary layer after E10950 stores red 0.01294
at the same location. E11040 adds zero to all ten pot-neighborhood
samples checked. E10950's center is within 0.77 mm of
`TwnObj_Village_IchikaraLamp_B_01/IC_Po_OrangeRamp_I_00`, a
streetlamp locator with authored intensity 40. Its center is
4.47 m from the cooking `Spotlight`. The latter's CADP binding
remains open. The sampled HDR after Scene Compose also contains
warm radiance on the pot itself before the particle draws.

Source validation identifies the missing opaque mask. In
`Obj_CookSet_A.Tex1.sbfres`, `CookSet_A_Emm` is BC4 UNORM,
128 × 128, with eight mips. Its untiled level 0 matches the
bound 12902 PS6 mip byte-for-byte. The same-named Tex2 level 0
has a different payload. The `CookSet_A/Mt_Body` FMAT enables
emission and selects combiner 203. Color3 type 9 evaluates
`_e0.r × const_color0.rgb × const_value0`. The source assigns
black to `const_color0` and one to `const_value0`. The baker
currently drops a statically black emission term and its mask.
The original model contains two FSHU clips that animate
`Mt_Body.const_color0`. `FireWood_On_Wait` gives
`(30,2.5,0)` at frame 0 and `(20,1.5,0)` at frame 30.
`FireWood_On_to_Off` goes from `(30,2.5,0)` to zero
over 120 frames. Decoding the FSHU components resolves the
otherwise unexplained dynamic color at both times.

| Original draw | Pixel shader `const_color0.rgb` | Matching `FireWood_On_Wait` frames |
| --- | --- | --- |
| 4188 E4069 | (15.6350002, 1.0634999, 0) | 13, 27 |
| 12902 E2921 | (24.3650055, 1.9365000, 0) | 7, 33 |

The rising and falling portions of the loop give the same
matching color. The day and night controls use frames 27
and 7, respectively. In `bake`, pass
`--only models --out <existing-bake>` with
`--material-frame Obj_CookSet_A FireWood_On_Wait <frame> <new-out>`.
This samples the authored shader parameters from each relevant
BFRES part before the usual material bake and writes two GLBs
and five textures. Replace only `models/Obj_CookSet_A/` in an
isolated render asset overlay. The ordinary objects and models
bake stays compatible with existing assets. The fixed sampling
supplies no ignition state or animated material updates to a
live playthrough.

##### Factorial test for emission and locational lighting

Freeze the authored particle set at 12 ticks in both registered
views. Compare the FSHU frame and locational LightPrePass as
independent switches and combine them in the fourth arm. The
asset overlay adds point-light metadata to six GLBs and installs
the locational profile table. All other village models, their
textures and the cloud inputs remain present. With LightPrePass
off and static emission, flame and ground scores match the
original particle-only arm.

| Case | 4188 flame | 4188 ground | 12902 flame | 12902 ground |
| --- | ---: | ---: | ---: | ---: |
| Live particles only | 26.261 | 10.422 | 34.142 | 12.816 |
| Add locational LightPrePass | 26.273 | 11.004 | 33.836 | 8.816 |
| Add FSHU emission | 25.557 | 10.393 | 30.941 | 12.350 |
| Add both | 25.569 | 10.977 | 30.654 | 8.480 |

All values are displayed RGB8 MAE. The Vulkan run submits 22
visible authored locators with 22 collision-bake matches.
The night frame improves in both regions. The same LightPrePass
inputs increase the ground error by about 0.58 codes by day.
The day holdout preserves a question about light activation or
radiance. The largest remaining flame difference is in the
forward effect. Its shader key includes the custom-3 switch
`(0,16)`. The original PS mixes the two interpolated colors
using `tex1.r + tex1.a²` and applies screen-depth and
view-dependent factors to alpha. The current generic branch
also applies its own lighting and haze. Trace the original
interpolants before changing the fragment lighting.

A first locational run logged zero sources. After adding the
profiles and replacing two complete model folders with partial
model bakes, the asset audit found 33 absent GLBs. The no-light
arm then exceeded the particle-only screenshot by 6.09 RGB8
MAE on day and 5.83 at night. Merging the six locator GLBs into
complete copies of the two folders restored the matched control.
Check the list of loaded sources, asset coverage and the no-light
control before attributing a difference to the pass.

[Day and night factorial comparison](../../captures/research-figures/tarrey-fire-material-light-factorial.png).
The reproduction logs and score JSON are in the local
`tarrey-cooking-fire` run. The final targeted bake regenerated
both overlay folders byte-for-byte. A missing clip returned an
error before creating its output directory.

Local run files are `render-tarrey-fire-control.ps1`,
`score-tarrey-fire-phases.py`, `tarrey-cooking-fire/screenshots/tarrey-fire-ab-scores.json`
and `tarrey-cooking-fire/native-pool-stage.json`. The 252
asset-format, bake and render unit tests pass, with six ignored.

##### Distorted two-texture particle material

Cemu v1.26.2f's transferable cache for JP v208 contains the
E11818 VS key 0a97c84d6aa69830_0000000000000000 and PS key
a959c1a210b5294e_0000000000000709. The recovered 6,592-byte
GX2 VS and 832-byte GX2 PS have SHA1 digests
605aea28394d377780d2f82f938014e22ccc23fe and
3df8378c3bc0363ba7331bd25525ea08ef8a6252, respectively.
Both match the program digests recorded by the Item_CookSet
Fire_Front_In/Sub bake. Use the full keys in
[the transferable cache matcher](../../tools/research/match_cemu_transferable.cjs).
The cache and decoded bytecode stay local.

Read six PostVS outputs at E13450/E13454/E13458 (day) and
E11814/E11818/E11822 (night). Each draw has 78 unique vertices.
All six use color0=(20, 2.22222, 0.4, 1), color1=(10, 0.4, 0.1, 1),
emitter alpha 1 and distortion 0.6. Distortion follows the
authored parameter track at static offset 0x680, whose keys
have equal values for this example. The two UV pairs change
between the day and night draws.

The viewer's fragment-only capture has three draws with the
same 78 active vertices each. At E25068/E25071/E25074 it
exports alpha 0.018–0.092 because the generic VS applies
the authored near fade at 10–30 m. The matched native VS
exports the emitter alpha directly. Viewer RGB is 5.05×
higher at 12 warmup ticks. The static multiplier is 20 in
both GX2 and the bake. The extra gain comes from EAC0/EAC1,
which animate from 10 to 1 over the first 20 ticks in the
baked effect. Native E11818 has both dynamic colors at one.

The source UVs at E11818 come from vertex input Sem11.xy.
For the first primitive, the four output components are
(4*u−1.76335, 0.6*v+649.42185, 8*u−3.5, v). The UVs retain
their authored V direction. Texture 0 uses independent
particle random X and Y in the offset. Both inputs are
specialized by the verified program pair in the live branch.
The absolute UV phase and emitter animation still depend
on the time history.

For the verified shader pair and custom switches (0,16),
enable BOTW_PARTICLE_DISTORTED_ALPHA=1 with a depth prepass.
Sample texture 0 .g and the unshifted texture 1 .b. Their signed
product with the parameter track offsets texture 1's V. Mix
color1 toward color0 by the shifted texture 1 .r + .a².
The fragment alpha multiplies the color-track alpha coverage,
scene-depth fade and a cubic smoothstep of the absolute
view-normal dot product. The independent candidate uses the
runtime's view-space depth and rotated mesh normal. Its normal
basis and vertex UV source still require paired runtime readback.

Use the day frame-27 FSHU with local lighting off, and the night
frame-7 FSHU with the complete occluded locational lights. The
body crop is [998,1075) × [424,486) and the ground crop is
[972,1120) × [486,530). All display errors use RGB8 MAE.

| Live particle configuration | 4188 body | 12902 body | 4188 ground | 12902 ground | Whole frame, day / night |
| --- | ---: | ---: | ---: | ---: | ---: |
| Generic at 12 ticks | 25.531 | 30.575 | 10.307 | 8.147 | 12.176 / 11.328 |
| Distorted fragment only at 12 ticks | 27.922 | 35.723 | 10.207 | 7.635 | 12.187 / 11.349 |
| Also correct emitter alpha at 12 ticks | 24.741 | 30.054 | 11.467 | 7.646 | 12.199 / 11.341 |
| Also correct UV input at 12 ticks | 58.725 | 30.655 | 26.835 | 9.060 | 12.733 / 11.422 |
| Generic at 22 ticks | 28.503 | 37.075 | 11.317 | 8.822 | 12.215 / 11.376 |
| Same branch at 22 ticks | 16.725 | 18.186 | 6.734 | 7.519 | 12.101 / 11.319 |

The same-executable generic pair preserves the prior crop
scores. Its sky crop is byte-identical to the fragment-only
arm. With both arms warmed 22 ticks, the specialized inputs reduce
body error by 11.78 RGB8 codes by day and 18.89 at night.
Twelve ticks still admit the large activation gain, which
is especially visible in daylight after switching to the
authored UVs. The generic path remains the default. The 22-tick
arm uses live simulation and the baked tracks. Identifying the
original trigger and simulation phase for arbitrary frames
remains open.

Locally, tarrey-forward-family-varyings contains the PostVS
readback and vertex-fade-score.json.
[Fragment-only comparison](../../captures/research-figures/tarrey-distorted-alpha-holdout.png) ·
[Vertex and activation phase comparison](../../captures/research-figures/tarrey-distorted-material-phase.png).

#### Combined Tarrey moisture and ground-cover controls

Rebuild and score the paired story-flag bake after the emission
and foliage changes. Compare live moisture and observed moisture
with the exact same camera, projection and cube path. In 4188 the
live value gives lower RGB8 MAE on the sky (3.806 versus 7.978)
and ridge (10.566 versus 16.373). In 12902 the observed value gives
the lower sky (8.379 versus 19.067) and ridge (8.416 versus 24.343)
error. Hold day live and night observed for the following ground
A/B. Out-of-the-box moisture initialization is still a separate
runtime comparison.

| Frame | Control | Foreground path RGB8 MAE | Full-frame RGB8 MAE |
| --- | --- | ---: | ---: |
| 4188 | Ground baseline | 21.239 | 12.640 |
| 4188 | Registered DrawCross | 19.217 | 12.505 |
| 4188 | DrawCross and baked grass turf probe | 19.381 | 12.518 |
| 12902 | Ground baseline | 15.133 | 11.878 |
| 12902 | Registered DrawCross | 13.970 | 11.808 |
| 12902 | DrawCross and baked grass turf probe | 14.108 | 11.838 |

The foreground path is x=[470,780), y=[430,540). Extra turf
hurts both shots under these inputs. Keep the automatic turf probe
diagnostic and trace native tile selection for the missing coverage.
Local evidence is `tarrey-moisture-stock-current/scored.json` and
`composed-current-scored.json`. These comparisons retain the reference HUD and player.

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


##### Camera haze layers over the Tarrey skyline

Native Compose E13390 in 4188 and E11757 in 12902 read a
640×360 RGBA16F texture. At the draw, PS0 contains a copy of the
active 640×360 area of the 640×368 reduced effect target. The
final writer's active area and the copy match across all 921,600
16-bit components in each frame. PS1 and PS2 hold the 1280×720
R16F and 640×360 R32F depth inputs. A usage list for PS0 itself
begins at CopyDst. Trace the source attachment to find the original
draws.

The full-resolution rectangle `[960,1120) × [90,180)`
maps to 3,600 half-resolution pixels. Before and after attachment
reads give these means over that same region. RGB is linear HDR.
Alpha is accumulated transmittance.

| Frame | Draw and effect | ΔR | ΔG | ΔB | Δα |
| --- | --- | ---: | ---: | ---: | ---: |
| 4188 | E13169, Camera distant FieldHaze | +0.09489 | +0.06754 | +0.04258 | −0.03900 |
| 4188 | E13377, VolumeMaskFog01 | +0.04272 | +0.04599 | +0.01756 | −0.01704 |
| 12902 | E11531, Camera distant FieldHaze | +0.00156 | +0.00315 | +0.00356 | −0.00978 |
| 12902 | E11744, VolumeMaskFog01 | +0.00219 | +0.02290 | +0.01959 | −0.03918 |

Haze_30 leaves this rectangle unchanged in both original frames. The
listed deltas quantify native contributions before the final
Composite. They do not estimate a renderer's display error directly.

The 15-index native far draw uses 14 instances in 4188 and 13 in
12902. Byte-exact Cemu transferable extraction gives GX2 VS SHA-1
`54e8848934daeac14a29ac57222ffd8dc7734fe5` and PS SHA-1
`9498454f270201fbaaa5d5874ff630192e08b36f`. The packed
`GameResident` recipes for FieldHaze_Lv04–06 reference this pair.
All three mip-0 texture hashes, BC5 `6c2bd315`,
BC5 `6419935c` and BC4 `eba3e940`, match Lv04/Haze_500.
Lv05 and Lv06 use different first textures. That distinguishes
the Lv04 draw from the other recipes in the baked pack.

The far fragment program uses the same warp, detail and coverage
structure as the near Camera haze. Its linear depth fades over 70 m.
It adds a directional cube lobe to the VS13 LightAnalyzer term
before three fog color blends. Original RGB blending is
`SrcAlpha + InvSrcAlpha` and alpha blending is
`Zero + InvSrcAlpha` on all four draws above.

The 480-index draws use GX2 VS SHA-1
`cc92776e0a11f5e53284fcb6aba69b88339a3203` and PS SHA-1
`e76f4107e1bc19f3d533a49b85bc71b471a63af9`, the
VolumeMaskFog01 `Haze_Far_simple_new` pair. PS9 is a
160×90 R16F texture that matches the captured Camera mask copy
byte for byte on both frames. Fragments combine the projected
mask with the emitter's interpolated alpha and vertex factors.

The same renderer build with 42 local lights also tested a day-only
moisture input of 16.20297. The sky rectangle `[390,950) × [8,124)`
increased from 3.803 to 7.973 displayed RGB8 MAE. The ridge rectangle
`[180,555) × [165,244)` increased from 9.734 to 15.971.
The current moisture control drives both sky and surface fog. The
older isolated Pre-Shading experiment measured a surface improvement
and this full-view test still needs an independent sky control.

Local evidence is in `tarrey-cloud-boundary`, including the native
copy, separate shade and blend reports, and `day-moisture-ab`.
The source attachment reads are under `tarrey-paired-hdr/reduced-ancestry`.


Decode the native calc1 instance attributes as big-endian floats.
Sem3 supplies the emitter-local position and lifetime, Sem4.w the
birth tick, Sem7 four consecutive LCG outputs, and Sem0–2 the
emitter's transform rows. The rows at birth carry a yaw-only
rotation and a translation within centimeters of the registered
camera. Apply those rows to each center and sample the matching
finest resident terrain tile with bilinear height interpolation.
The median absolute vertical difference is 0.048 m across 14
day centers and 0.076 m across 13 night centers. The maxima are
0.895 m and 0.246 m. This supports terrain projection at emission
and keeps the held camera's world placement separate from
the vertical origin of each particle.

Every captured Sem7 has a unique emitter LCG candidate under
the game's 32-bit recurrence. Ordering by Sem4.w gives day gaps
25/38 ticks with one 63-tick gap, and night gaps 12/25 ticks.
The 63-tick gap also contains a longer LCG transition, consistent
with an unobserved earlier birth. These records determine the
local RNG phase at the visible births. A global session seed and
the preceding wind and ELink history remain unknown.

The first runtime experiment used the authored emitter and primitive,
a paused 480-tick simulation warmup and the same 42 lights in both
A/B arms. Both frames submitted the new Distant FieldHaze pipeline,
but the target sky crop was byte-identical across each A/B. The
day Lv04 population was 4 versus 14 native. The night population
was 8 versus 13. Renderer positions in this experiment lacked the
terrain projection identified above. See `native-instances` and
`live-distant-ab` under `tarrey-cloud-boundary` for instance bytes,
scores and logs.


The independent renderer's opt-in `BOTW_DISTANT_FIELD_HAZE=1`
adds Lv04–06 to the reduced effect chain before the near Camera
layer and projected Fog01. It requires the existing
`BOTW_FIELD_HAZE=1` selector. For frozen screenshots,
`--warm-precipitation` advances those authored emitters using the
ordinary particle simulation. Its second experiment applies the
existing terrain height query to the birth position. No captured
mesh or particle buffer feeds the draw.

The shader shares the near shader's distortion and coverage
math, reads each emitter's authored depth interval, and uses
the existing analyzer estimate and cubemap. For distant particles
the current atmosphere helper approximates the native sequence
of three color mixes. Preceding wind history and particle
population remain different from the reference.

| Displayed RGB8 MAE, terrain-projected A/B | Control | Live distant haze |
| --- | ---: | ---: |
| 4188, right sky rectangle | 16.251 | 16.225 |
| 12902, right sky rectangle | 13.157 | 13.157 |
| 4188, whole image | 12.325 | 12.325 |
| 12902, whole image | 11.306 | 11.360 |

In 4188 the grounded arm changes 1,346 displayed pixels in the
target rectangle. The first arm without terrain projection
changed zero there. The 12902 route still changes the road and
has no effect in the target sky rectangle. Keep the route opt-in.
The local `live-distant-ground-ab` directory records the paired
screenshots and logs. The current results do not establish the
original's temporal state or a pair-level visual pass.


For a fixed-camera daytime diagnostic,
`BOTW_DISTANT_FIELD_HAZE_WARMUP=481,910ea197,0.93`
sets the first Lv04 emitter's warmup, initial LCG, and
lifetime multiplier. It leaves live ELink updates and the
other emitters' warmup unchanged. The CPU recurrence matches
all 14 captured birth ages and random states for this candidate.
Rewinding the random state by six and five steps gives the
angle and radius samples. The ordinary trigonometric functions
and authored 500 m radius reproduce local XZ with a mean
distance error of 0.0197 m. Nearby random-call offsets give
mean errors of hundreds of meters.

The frozen renderer draws 15 Lv04 particles with this phase,
versus four in the regular warmup. Of the 17 modeled births,
the current renderer keeps one more particle than the original
draw's 14 instances. The native lifetime ratios range from
0.91996 to 0.94342 under the current random-draw model. The
0.93 override is a diagnostic constant. With the same build,
right-sky RGB8 MAE moves from 16.225 to 16.343 and full-frame
MAE from 12.325 to 12.337.

At night the authored 22:20 fixed rate found no matching
initial-state candidate across ticks 250–1,000. One fitted
rate of 0.60475 gives a candidate phase at 541 ticks. It
does not establish the original ELink rate. Two of the 13
original draw records have ages greater than the stored
lifetimes. Draw record count and live particle count
therefore require separate comparisons.

[Daylight phase and terrain projection comparison](../../captures/research-figures/tarrey-distant-field-haze-phase-ab.png).
The local `live-distant-phase-4188` and
`cross-eligibility-static/haze500-*-candidates.json` hold the
display test and backsolved candidates.


##### Isolating the live Fog01 mask

A fresh same-build `BOTW_HAZE_LIVE=0.35` A/B keeps all 42
authored lights, the fire warmup and the registered cameras.
Both the near and distant FieldHaze switches are off.
The `0.35` value is an ELink VFog input. It is not the mask
value read by the shader.

| Displayed RGB8 MAE | 4188 control → Fog01 | 12902 control → Fog01 |
| --- | ---: | ---: |
| Full frame | 12.325 → 13.965 | 11.306 → 10.059 |
| Inner sky | 3.803 → 7.065 | 8.377 → 4.017 |
| Right middle sky | 16.251 → 18.682 | 13.157 → 9.271 |
| Right top sky | 13.041 → 26.543 | 15.405 → 9.495 |

To measure the pass independently of display mapping, read the
RGBA16F target immediately before and after the actual Fog01 draw.
The blend is `RGB_after = C * a + RGB_before * (1 - a)`
and `T_after = T_before * (1 - a)`. This gives an effective
opacity `a = 1 - T_after / T_before` and source color
`C = (RGB_after - RGB_before * (1 - a)) / a`.
Avoid estimating the source color on near-zero opacity, where
half-float rounding is amplified. The common cohorts below
require opacity above 0.005 on both sides.

At 4188 the right-middle sky median effective source RGB is
`(2.377, 2.523, 0.984)` native and `(2.375, 2.521, 0.983)`
in the renderer. At 12902 it is `(0.054, 0.541, 0.465)` and
`(0.054, 0.540, 0.464)`. The baked Tarm Plain climate
multiplier 1.25 gives the native palette intensities 3.5 and
0.75 from the authored values 2.8 and 0.6.

The mask uses bilinear sampling at the matching screen
coordinates and `saturate(mask / 2)`. Preserve the renderer's
effective opacity divided by this term, then multiply by the
native mask term. This offline substitution uses the renderer's
emitter and primitive coefficients. It yields:

| Right-middle sky opacity MAE | Live mask | Native mask substitution |
| --- | ---: | ---: |
| 4188 | 0.009957 | 0.000159 |
| 12902 | 0.014274 | 0.000230 |

The base masks before the particle update have MAE 0.04408
and 0.04426 across the active 160×90 pixels. After the update those
values become 0.34174 and 0.29121. Preserving the live base and
applying the native after/before ratio reduces final mask MAE to
0.03524 and 0.03727. Keeping the native base with the live
ratio gives 0.35173 and 0.29477. This separates the particle
update from the base mask, palette and the later Fog01 composite.

[Day and night displayed A/B](../../captures/research-figures/tarrey-volume-fog01-paired-ab.png).
[Mask and effective opacity comparison](../../captures/research-figures/tarrey-volume-fog01-spatial-mask.png).
The local `current-volumemaskfog-stage` directory has both
renderer events (4188 E24741 and 12902 E24652), the exact masks, the
producer report and the two substitutions. The full-frame
comparison is in `current-volumemaskfog-ab`. The substitution
does not feed a captured mask into the live renderer.

##### Matching Camera mask particle state

At E6201 and E5136, the native stream-out updater writes each
particle's current local position and life to a 16-byte record.
The copy to the draw's Sem3 buffer matches the byte range and
SHA-256. Read the current positions as little-endian float32.
The source attributes, including the birth matrix, are
big-endian. Match particles using the four LCG floats as a
128-bit key and check their ages separately.

With the registered camera warmups, all 20 active particles at
4188 and all 19 at 12902 match the native age and random tuple.
`BOTW_CAMERA_MASK_WARM_REPORT` saves the renderer's particle
attributes when an output path is supplied for the frozen run.
The constant-wind control reused the measured current
direction and held the open-speed uniform in the renderer's
sheltered slot throughout warmup.
Live-to-native local position mean distance is 1.246 m at 4188
and 5.433 m at 12902. Transforming both sets by their respective
birth matrices gives 1.248 m and 5.443 m in world space.

| Same-mode captured comparison | 4188 unseeded → registered phase | 12902 unseeded → registered phase |
| --- | ---: | ---: |
| Active R16F mask MAE | 0.34174 → 0.18778 | 0.29121 → 0.26837 |
| Full-frame RGB8 MAE | 14.884 → 13.978 | 10.255 → 10.156 |
| Inner sky RGB8 MAE | 11.856 → 6.481 | 3.100 → 4.089 |
| Right top sky RGB8 MAE | 23.932 → 23.627 | 10.583 → 8.678 |

The R16F mask values are linear and are reported in mask units.
The display errors use 8-bit channel values. These numbers use
two Vulkan capture arms. The standalone A/B above is a separate
run. [Mask and display comparison](../../captures/research-figures/tarrey-camera-mask-phase-wind-ab.png)

The authored FCSF flags `0x19` select wind, the sheltered speed,
and curl perturbation. The displacement coefficient is 0.8,
the wind-velocity coefficient is zero, the random reduction is
0.3 and the gain grows over the first tick. The acceleration
from gravity is zero. The CPU forward simulation with the
renderer sampler and fitted constant inputs reproduces the
renderer local positions with median errors below 0.00001 m
in both captures. This checks the implementation used for the
fit. Native curl Z filtering still needs an independent check.

For the two native frames, fit only alternating particles in
age order. The held-out median distance at 4188 is 0.089 m
with one wind interval and 0.068 m with two. At 12902 it is
1.888 m with one interval, 0.514 m with two and 0.214 m with
three. The fit lets the horizontal direction components vary
independently and shares the capture with the holdout. Treat
the result as an effective warmup input for this experiment.
The history of the native wind is still unknown.

For the captured comparison above, keep `BOTW_HAZE_LIVE=0.35`
and `--warm-precipitation`. Set the registered phase and replace
the constant-wind control with these warmup inputs. Each interval
is `ticks_before_capture:open,sheltered,x,z`. This emitter only
reads sheltered speed.

| Frame | `BOTW_CAMERA_MASK_WARMUP` | `BOTW_CAMERA_MASK_WIND_HISTORY` |
| --- | --- | --- |
| 4188 | `240,6a69a5b8` | `0:1.809,1.809,-0.65028,0.65507;100:1.6955,1.6955,-0.81538,0.81120` |
| 12902 | `218,59bbc398` | `0:2.80035,2.80035,-0.44145,0.76967;65:2.60684,2.60684,-0.18423,1.06044;130:2.55260,2.55260,0.15258,1.02434` |

The registered constant-wind controls fed open speeds 1.611838
and 2.595810 with XZ directions (−0.707107, 0.707107) and
(−0.608216, 0.793771). The later bank-13 operand map verifies
the sheltered inputs as 1.693724 and 2.600464. Correcting that
one input gives 0.583 m mean local position error in a fresh
4188 capture, and 5.431 m in the 12902 CPU model.
The corrected 4188 active mask MAE is 0.10916, down from
0.18778 in the earlier constant-wind capture. Full-frame
RGB8 MAE is 13.810 and right-top sky MAE is 20.782.
This constant measured input gives a lower whole-frame error
than the fitted history, whose mask is closer. The main
tabulated run retains the first constant-wind arm for comparison.
Both fit arms use the renderer's own particle vertices,
textures, and FCSF simulation. The live CPU report confirms
0.071 m and 0.214 m mean position distances, and 0.069 m and
0.289 m held-out median distances for 4188 and 12902.

| Registered phase, constant → fitted wind | 4188 | 12902 |
| --- | ---: | ---: |
| Active R16F mask MAE | 0.18778 → 0.05633 | 0.26837 → 0.04643 |
| Full-frame RGB8 MAE | 13.978 → 14.006 | 10.156 → 9.890 |
| Inner sky RGB8 MAE | 6.481 → 7.745 | 4.089 → 2.123 |
| Right top sky RGB8 MAE | 23.627 → 19.419 | 8.678 → 8.619 |

The mask is close to the 0.03524 and 0.03727 native-update
substitution controls. The daytime residual still spreads
outside this pass. Keep the fitted wind as a fixed-camera
diagnostic and repeat on held-out frames before changing
the runtime weather model.
[Native and three live arms](../../captures/research-figures/tarrey-camera-mask-fitted-wind-ab.png)

The local `camera-mask-wind-fit` directory has the forward
model and the train/holdout results. The render, position,
and attachment reports are in `fitted-camera-mask-captures`
and `fitted-camera-mask-stage`.

The observed active native draws in both captures are strictly
ordered by descending projected birth depth, consistent with
the authored sort mode 2. The renderer uploads particles in
slot order. Since the measured birth matrices are effectively
common within each capture, these samples do not distinguish
local from world-space sorting when the emitter moves.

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

##### Authored locational lights in the independent renderer

`--terrain-deferred --authored-local-lights` uses the baked
model locators and locational light profiles directly.
The renderer projects the supported point lights into the
active camera, regenerates 3×3 R8 cubes and volume bounds
from terrain ray tests, and shares a generated sphere
LUT. It derives the color, radial range and screen
attenuation from the profiles and the active view. This
path loads no fixture JSON, captured light constants or
captured textures. It uses static authored intensity and
a 20 m default cap. It omits native flicker, conditional
light variants and non-terrain collision. Profile/radius
variants beyond the validated sphere LUT remain outside
this opt-in path.

Use the `locational-light-scene` bake with updated lamp
and sign locators. The registered 12902 pose finds 42
visible authored light records. At the two-lamp crop
`[762,976) × [393,453)`, full RGB8 MAE reduces from
24.6793 to 20.7145 and the full-frame score from 11.8174
to 11.5401. The lamps visibly light the ground beside the
stone wall. Their cropped average remains darker than
the original by (23.29, 16.38, 11.17) RGB8 codes.

The batched deferred path draws all selected lights in
one additive two-target render pass, using a conservative
scissor for each. The outer radius bounds the primary
term, and its projected box also contains the
secondary screen attenuation disk. At the tested pose,
the final image matches both the original per-light
pass sequence and the batched full-screen control
(`BOTW_AUTHORED_LIGHT_FULL_SCREEN=1`) pixel for pixel.
One run of 300 frames measured 30.55 ms batched and
30.68 ms stock, versus 33.15 ms on the earlier separate
passes. These are end-to-end means on the local system.
Repeat across camera motion and GPU types before
attributing a general GPU timing improvement. Local
artifacts are in `authored-local-lights-first` and
`authored-local-lights-batched`.

With `render_fixed_baselines.ps1 -ObservedMoisture
-WarmPrecipitation -AuthoredLocalLights`, all six views
render with the opt-in path. Against the six-frame
post-haze checkpoint, the other five whole-frame
scores change by −0.003 to +0.133 RGB8 codes. Report
these as cross-checkpoint observations. The direct
same-executable A/B and scissor controls above establish
the 12902 change. No pair reaches visual acceptance yet.

##### Collision held out on both night lamps

For 12902 E11040 and E11050, run the same decoded
Wii U terrain collision tile and I-3-1 static compound
query at the fixture centers. Pass the three previously
verified actor exclusions and 21739027, which is present
in the unfiltered actor cell and absent from the live
locational-light scene. Use `--exclude-actor-hash` once
per excluded placement. This leaves one R8 code residual
at E11040 (ray 13, 73 vs 72) and gives 54/54 agreement at
E11050. Without the exclusions, both fixtures have
seven mismatches. The tool emits the unquantized bounds
of the 54 endpoints. The independent interactive path
still uses heightfield rays. Apply matching story-state
filtering to collision data before using this recovery
in the live renderer.

The fourth exclusion is supported by scene inclusion and
the E11050 holdout readback. Its exact conditional
Delete link is a separate question. CPU reports with and
without exclusions are under
`authored-local-lights-batched/collision-compare`.

Replace P1/P2 and the R8 cube in both light fixtures
with the derived collision outputs. Keep the existing
P0/P3/P5/P6 control and use `--local-light-generated-lut`
on both lanes. The reconstructed collision test differs
from the captured-collision lane by one code in one
display pixel. The lamp-pool rectangle matches pixel
for pixel. This verifies the aggregate output of the
decoded collision geometries and the story-state
exclusions for these two lights. The prospective baked
or runtime collision provider can be tested independently
of the remaining intensity and visibility differences.

##### Applying the collision bake to authored lights

Export the resolved locators with `--locational-light-audit`.
The export includes placement HashId, model folder,
model name, locator name and the world-space transform.
Use [`bake_locational_light_occlusion.py`](../../tools/research/bake_locational_light_occlusion.py)
with that audit, the local MainField terrain collision
directory, each relevant `--compound` shard and paired
`--before-story-cell` / `--active-story-cell` placement
files. The tool derives exclusions from the set difference
and traces the actor-validated 54 directions across the
overlapping terrain tiles and static compounds. Keep
the generated JSON with the same resolved placement
layout. It contains only probe centers, codes, endpoint
bounds, placement keys and the exclusions.

For Tarrey, compare the unfiltered and active I-3 actor
cells and pass the four I-3 compound shards. The active
cell is a strict subset, with 36 placements absent. The
audit bakes 80 supported locators. At the two night
lamp positions near E11040 and E11050, the resulting
live-center cubes are both 54/54 code-identical to the
native reads. The small center offsets are 0.655 mm and
0.521 mm. These are two validated probes among the 80.

Give the baked JSON to the renderer with
`--authored-local-lights --local-light-occlusion-bake <json>`
or run the fixed baseline script with
`-AuthoredLocalLights -LocalLightOcclusionBake <json>`.
The runtime requires the placement hash, model folder,
model and locator to match, and checks the transformed
center within 1 cm. Unmatched lights use the heightfield
path. Both Tarrey views reported 42/42 bake matches.
The two lanes use the same Release build and
`--capture-cube-face 0`.

| Frame | Heightfield full RGB8 MAE | Baked full RGB8 MAE | A/B difference MAE |
| --- | ---: | ---: | ---: |
| 4188 | 13.3485 | 13.3508 | 0.0134 |
| 12902 | 11.5401 | 11.5506 | 0.0388 |

The night lamp-pool MAE moves from 20.7145 to 20.7549.
Some edges change by up to 28 RGB8 codes, but these are
localized. The bake reproduces verified ray inputs and
does not materially close the final scene gap. Static
authored lamp intensity, differences in receiver
materials, and the missing environmental emitters
remain separate. Local artifacts are in
`authored-local-light-collision-bake`.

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

##### Reconstructing the sphere-light LUT from area-light irradiance

Native E11040 and E11050 in 12902 and the day control in
4188 bind byte-identical 64×64 R16F sphere-light textures.
Model the table as the projected solid angle of a spherical
light, divided by π. For column `i`, let the aperture radius
ratio be `10 / (i + 10)`. For row `j`, use
`μ = 2j / 63 − 1` as the cosine between the surface normal
and the direction to the light center. With polar cosine
`u`, the integrand is the positive part of
`μu + sqrt(1 − μ²) * sqrt(1 − u²) * cos(φ)`. Integrate
analytically over azimuth and apply Gauss–Legendre
quadrature over `u` within the light cap.
[Projected solid angle and irradiance](https://pbr-book.org/4ed/Radiometry%2C_Spectra%2C_and_Color/Working_with_Radiometric_Integrals)

Fit one gain using only row 63, columns 32–63. The gain
is 0.948677. With the observed lamp radius of 0.01 m,
`q >= 0.001` in the Shader bounds the minimum normalized
sample coordinate `uTex`. With linear filtering, column
20 is the first reachable column. Over all 2,772
reachable holdout texels (rows 0–62), the FP16 table's
MAE is 0.00001993 and the largest deviation is 0.00036621.
The whole-table peak is 0.10620 in the near regime.
Larger authored sphere radii can reach that regime.
This is a fitted irradiance model of the observed input
range. The native generator remains unidentified.

Run [`fit_sphere_light_lut.py`](../../tools/research/fit_sphere_light_lut.py)
with a local `sphere_light_r16f.bin` reference and an output
JSON path. It reports fit/holdout errors and writes a
generated FP16 table beside the report.

For the 12902 two-lamp runtime A/B, use the same Release
executable, registered camera, and `--capture-cube-face 0`.
Make local copies of the two fixtures and replace only
their `sphere_light_r16f.bin` with the generated table.
Keep the captured cube and point parameters fixed. The
generated LUT changes 85 presented pixels, each by at
most one RGB8 code. Mean absolute A/B error is
0.000031 RGB8 codes over the whole frame and 0.00114
in the lamp pool. The lamp-pool MAE against the original
is 21.06205 with the capture LUT and 21.06282 with the
generated LUT. This supports using the generated texture
for the observed 0.01 m lamp configuration.

`--local-light-generated-lut` now generates one shared
texture at startup, using 512 midpoint samples for the
polar integral in the partially clipped case. The fixture
validation checks the measured lookup transform and bounds
the allowed radius to 0.01 m. A Release Vulkan run loaded
both fixtures from directories containing the JSON and
ray cube only. Its presented pixels match the offline
quadrature A/B image exactly. Captured ray cubes and
point uniforms remain inputs for this validation. Local
evidence is in `sphere-light-lut-analysis`.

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

## RTX 4080 deterministic capture, VolumeMaskColor parity, and Snow/Tarrey controls (2026-12-08)

Verified on NVIDIA GeForce RTX 4080 Laptop GPU (driver `616.92`, Vulkan,
1280×720, ~13–20 s/frame) on branch `rendering_deep_dive`.

### Tarrey opaque HDR writer attribution and occlusion negative control

- **Exact `PickPixel` writer attribution**: On fresh RTX 4080 RenderDoc
  captures of Tarrey `12902` (night) and `4188` (day), binary search via
  `PickPixel` against `opaque-hdr.rgba16f-d32.bin` (`40/40 hdr_exact`)
  confirms that `16/16` depth-matched native-class-4 / viewer-class-0
  right-road `[864,384,960,480)` pixels in both clocks are written by
  forward `ObjectMaterial` (`object_material.wgsl`, `13/16` by the
  396-index × 2-instance draw, SPIR-V `1f702809...`), whereas `4/4`
  viewer-class-4 controls are written by deferred `compose`.
  *(Note: RenderDoc `PixelHistory` exhibited a Y-axis flip relative to
  `PickPixel` on this Vulkan driver; use `PickPixel` binary search for
  exact final-writer verification.)*
- **Single-lamp diffuse split**: Splitting `half_diffuse` before/after
  `authored_local_lights` isolates a single lamp draw
  (`TwnObj_Village_IchikaraLamp_B_01/IC_Po_OrangeRamp_I_00`,
  `(3945.89, 238.10, -1601.98)`, intensity 40) adding
  `+[0.21–0.38, +0.16–0.30, +0.08–0.15]` diffuse onto the road in both
  night and 17:30 day.
- **Static-mesh occlusion negative control**: Opt-in
  `BOTW_LOCAL_LIGHT_OBJECT_OCCLUSION=1` (54-ray static-mesh occlusion in
  `local_light_occlusion.rs`, 6/6 unit tests) produces exact D32 on both
  clocks and moves 12902 env MAE `6.58285 → 6.58190` (road
  `17.147 → 17.200`), 4188 env MAE `9.07466 → 9.07460` (road
  `11.575 → 11.588`), bit-identical on the 8 lamp-lit road pixels. This
  falsifies indoor light bleeding through a front-facing opaque wall;
  keep opt-in only.

### Snow deterministic cubemap warm-up (`BOTW_DETERMINISTIC_CAPTURE=1`)

Two consecutive identical `--freeze-animation --native-cubemap-filter`
runs of Snow night `133790` drifted by `0.8499` env RGB8 MAE across
`538,318` pixels (`max_diff = 5`) because default cubemap `face_feedback`
and 20/80 temporal publication accumulated across variable async startup
frames. `CubeWarmup` (`crates/render/src/cubemap.rs`, `temporal.rs`,
`capture.rs`) holds the cubemap and temporal accumulator at zero until
`WorldReady` settles, then runs a fixed `CUBE_WARMUP_FILTERS = 100`
schedule ending on the requested face. Consecutive Snow `133790` A/A
runs now agree to **`0.00000` env MAE** (9 of 649,800 pixels differ by 1
code; 99.9986% bit-exact).

### Snow `VolumeMaskColorNoUse` + `F` parity and `YFog + mip1` paired controls

- **Native vs viewer `VolumeMaskFog01` UBO**: Native Snow day `142924`
  `E13225` PS `ufBlock_var[0]` is `(0.792000, 0.877656, 0.809512, 8.157458)`;
  viewer `EID 14756` `haze_palette` was `(1.000000, 0.805356, 0.455053, 8.157455)`.
  `.w` matches to 6 digits, while `.rgb` lacked the `VolumeMaskColorNoUse`
  (`+0x3cc`) fallback to `BgDifColor` and row-0 multiplication by `F`
  (`sky.light_feature`, `(0.792, 0.9658, 1.32)` in Hebra;
  [light shafts](light-shafts.md#the-palette-colour-volumemaskcolor-volumemaskintencity)).
- **Zero-drift RTX 4080 paired results** (649,800-px environment mask,
  `sky/cloud_noise_mips.ron`, phase-aligned Turf fixture
  `summary_sample_shift_m = [0.01575, 0.01481]` extracted from native
  `frame142924.rdc` E5107–E5329, `BOTW_FIELD_BLACK_FAR_AMBIENT=1`,
  `BOTW_DETERMINISTIC_CAPTURE=1`):

| Frame and control | Env RGB8 MAE | `<=4` code | `p90` | Key ROI MAE |
| --- | ---: | ---: | ---: | --- |
| 133790 night (no YFog, `vmlight=1`) | **3.7375** | **56.32%** | **9.0** | `fg_crop` 4.326 |
| 133790 night (`YFog=rgba-range`, `mip1=1`) | 4.2582 | 50.04% | 11.0 | `right_cliff` 1.939 (from 3.994) |
| 142924 day (`vmlight=0`, no YFog) | 4.9916 | 47.02% | 13.0 | `upper_left` +16.4 R bias |
| 142924 day (`vmlight=1`, no YFog) | 4.9110 | 53.45% | 12.0 | `canyon_gap` 6.791 |
| 142924 day (`vmlight=1`, `YFog=rgba-range`, `mip1=0`) | 4.8256 | 53.68% | 12.0 | `canyon_gap` 3.875 |
| 142924 day (`vmlight=1`, `YFog=rgba-range`, `mip1=1`) | **4.6103** | **57.17%** | **12.0** | `right_cliff` **0.915**, `canyon_gap` **2.563** |

- **Open Snow night color-balance item**: In `133790` (`3.7375` MAE),
  full-frame visual review and signed RGB8 telemetry agree on a uniform
  cool/blue shift (`viewer − native = [-1.514, -0.709, +2.133]`,
  `B − R ≈ +2.7..+3.8` across all regions, most noticeable on the left
  snow slope). `--cube-no-feedback` is cleanly falsified (`3.750 → 7.591`).
  Resolve this night warm/cool balance and promote per-palette
  `VolumeMaskColorNoUse` parsing in `crates/botw-formats/src/env.rs`
  before closing Snow `1/3` acceptance.
