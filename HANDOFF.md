# BOTW renderer research handoff

Work in the **botw-renderer** repository on `rendering_deep_dive`. The
goal is to reproduce the Wii U rendering pipeline and image as closely as the
evidence allows, measure the cost of the resulting passes, and keep the
research reproducible. Use the [visual priority queue](docs/research/README.md#current-visual-priorities)
to select the next high-impact difference. The 3D map
project and the Unity port are downstream work. Read [CLAUDE.md](CLAUDE.md)
for repository rules and [README.md](README.md) for general setup. Begin
each module with the [research index](docs/research/README.md) and its
[source catalog](docs/research/sources.md).

Follow [the parallel work and model budget rules](AGENTS.md#parallel-work-and-model-budget)
at the start of each research batch. Use `$multi-model-workers` where
available and record the workers that actually ran and what was accepted.

Start with [the seven-item progress and remaining work table](docs/research/README.md#seven-item-progress-and-remaining-work).
Use the [experiment appendix](docs/research/experiment-appendix.md) for
comparison figures, failed hypotheses and the tests that resolved them.
Its figure links point to the ignored local `captures/research-figures/`
folder, which travels separately from the Git checkout.
For shader-only questions, start with the
[verified offline SPIR-V cache lookup](docs/research/wiiu-cemu-sessions.md#windows-vulkan-cache-cross-check).
Frame 85916 E13504 has both shader stages verified byte-for-byte.
The three target pairs are Tarrey day/night, hillside clear/rain and snow
night/day. End-to-end acceptance remains 0/3.

## Pause checkpoint, 2026-12-04

Start with the [Hillside DrawBlade writer and DrawStone diagnostics](docs/research/wiiu-fixed-camera-baselines.md#hillside-drawblade-root-height-and-amount).
The asset-only grass-amount writer and registered wind reduce the
96 × 96 Hillside crop RGB8 MAE from 12.336 to 11.905 in clear
and from 11.521 to 9.005 in rain. Keep the blade controls opt-in
until they pass the other pairs. The scope is the shared terrain
summary path used by foliage across scenes.

The latest DrawStone controls use both measured and asset-derived
material profiles. The foreground remains occluded at the native
stone pixels in the tiny-grass control. Rain Post-VS exports for
all 37 native stone draws are available in the local transfer pack.
Compare the native projected footprint to the corresponding runtime
draw and identify the nearer surface. The native fragment shader
has no fragment-discard instruction in this capture, so begin with
position, depth order and terrain coverage.

For Intel integrated graphics, follow the separate transfer pack's
Intel checklist. Validate the adapter and driver with a regular
renderer screenshot before attempting Vulkan replay. Six original
PNGs and selected raw readbacks support CPU-only investigations if
NVIDIA captures cannot replay on the Intel driver. RenderDoc 1.38
was used on the source machine.

## Pause checkpoint, 2026-12-03

Use the [same-build six-frame checkpoint](docs/research/README.md#same-build-visual-checkpoint-2026-12-03)
to compare where visible work remains. Its figures and raw captures
are local. The live terrain overlap, authored terrain mips, optional late
AO, and portable image scorer are on this branch. The recent turf
length option increases native-mask overlap on the snow night crop
but raises both final-image errors. Keep it optional.

- **Snow night/day** is the closest pair. The [shared FieldHaze and YFog control](docs/research/wiiu-fixed-camera-baselines.md#same-build-snow-effects-with-live-geometry)
  gives 4.785 and 5.959 RGB8 environment MAE. The [daylight particle trace](docs/research/wiiu-fixed-camera-baselines.md#sparse-daylight-particles-in-the-native-hdr-target)
  finds E13266 by Pixel History. Both GX2 programs and all seven
  flake texture mips identify `Test_Env_Snow`. The player ELink
  starts it through `MaterialEnv` based on nearby snow, wind, low
  precipitation and airtime. The first independent fixed-weather
  playback draws the flakes and slightly raises display MAE.
  Compare the on-screen quads and linear HDR. Keep native grass
  coverage as a separate control.
- **Hillside clear/rain** has a measured moisture tradeoff. Native
  78333 shares the same coefficient in sky E6933 and Pre-Shading.
  Two new viewer captures reproduce the two earlier 78333 PNGs
  pixel for pixel. The 6,624-index dome selector identifies viewer
  E24163. The observed moisture matches the original sky coefficients
  and improves the linear dome comparison in every RGB channel.
  The final display goes in the opposite direction. Check the cloud
  and later composition passes before changing the sky shader.
- **Tarrey day/night** has an independent terrain/object blend with
  shader readbacks. The foreground terrain color and night local
  lighting remain separate visible residuals. Test them on both views.

The local `worker-resume-20261201` checkpoint contains the new runs
under `hillside-sky-current-moisture-captures`,
`six-frame-hillside-moisture-ab` and `snow142924-native-snow-draw-trace`.
No live capture is needed to resume these checks.

## Earlier validated controls

In Tarrey, the
[object emission units fix](docs/research/wiiu-fixed-camera-baselines.md#tarrey-static-model-emission-units)
reduces HDR window clipping. Combining it with the measured 12902
[moisture control](docs/research/wiiu-fixed-camera-baselines.md#tarrey-night-ad-hoc-fog-input)
reduces whole presented error from 17.57 to 11.82 RGB codes. The
daylight moisture control worsens the sky and the runtime baseline
keeps its existing moisture selection.
The [cooking-fire control](docs/research/wiiu-fixed-camera-baselines.md#independent-authored-cooking-fire-playback)
reuses the authored ELink set in the live particle runtime. Its 12-tick
start reduces the flame crop RGB8 MAE from 36.53 to 26.26 by day and
51.44 to 34.14 at night. In frame 12902 a nearby streetlamp contributes
the measured ground lighting at E10950 in LightPrePass. Opaque emission
and the particle shader brighten the pot itself. The source BC4 mask
matches the native texture. `FireWood_On_Wait` supplies the observed
colors at frames 27 and 7 in the day and night controls. The
[factorial test](docs/research/wiiu-fixed-camera-baselines.md#factorial-test-for-emission-and-locational-lighting)
records 22 active locators and isolates the improvement in night ground
lighting from the effect of the FSHU emission. Keep the day regression
as a holdout for runtime light intensity.
The [distorted particle material](docs/research/wiiu-fixed-camera-baselines.md#distorted-two-texture-particle-material)
is opt-in. Both GX2 program hashes match the authored bake.
PostVS identifies the generic alpha fade, primitive UV and
activation color as separate inputs. With the verified vertex
route and 22 live ticks, day/night body RGB8 MAE improves from
25.53/30.58 to 16.73/18.19. The 12-tick branch overexposes
daylight. Derive the actor's activation lifecycle before
enabling the variant by default.
The [paired road HDR trace](docs/research/wiiu-fixed-camera-baselines.md#tarrey-paired-road-hdr-and-reduced-fog)
locates two separate night-road deficits. The dominant local
sphere lights are E11040/E11050 in 12902. The late blue haze is
mostly `FieldHaze_Lv01/Haze_30` in the reduced-effect target.
The three texture payloads and both GX2 shader hashes match.
The Camera Fog01 control raises the full day error even as the
night image improves, so keep it as a paired comparison.
The [live near layer](docs/research/wiiu-fixed-camera-baselines.md#live-near-fieldhaze-draw)
uses `BOTW_FIELD_HAZE=1`, `BOTW_NEAR_FIELD_HAZE=1` and
`--warm-precipitation`. The corrected Vulkan stage is verified.
The night draw covers about 3.9 times the native texels above
the same alpha threshold. Match the emission history and
coverage before changing the default. The
[model metadata repair](docs/research/wiiu-fixed-camera-baselines.md#recovering-missing-model-light-locators)
restores 20 visible lights in both views. Use the repaired
local FSHU overlays for the paired verification. The shared
night road improves from 40.98 to 18.60 RGB8 codes MAE.
The [snow-day conifer controls](docs/research/wiiu-fixed-camera-baselines.md#snow-day-conifer-depth-and-radiance-attribution)
trace a broader lighting residual at matched leaf depth. Authored
transmission now drives the PS 120 receiver offset bit. The optional
`BOTW_FOLIAGE_EXPAND_LIGHT=1` takes the packed visibility for opaque
leaves. The registered day crop improves from 12.56 to 10.22 RGB8
MAE. Match remaining visibility and atmospheric inputs with the
HUD exclusion preserved.
The [paired snow YFog control](docs/research/wiiu-fixed-camera-baselines.md#paired-right-slope-yfog-control)
improves the visible right slope in both frames with the authored
YFog profile and interval. The remaining blue angular strip first
appears before late atmosphere. Use HDR attachment readbacks at
pass boundaries when indirect-draw Pixel History disagrees.
The [ambient input isolation](docs/research/wiiu-fixed-camera-baselines.md#isolated-snow-night-ambient-residual)
traces the remaining blue error to the directional cubemap. A
captured-input control reduces blue HDR MAE by 76.8% on 14,229
upper-slope pixels. Trace live −Z capture, publication history
and filtering with the recorded shader replay as a reference.
The [optional angular cubemap filter](docs/research/wiiu-deferred-shading.md#temporal-cubemap-publication-in-the-independent-renderer)
now runs on the independent renderer's live faces via
`--native-cubemap-filter`. Three consecutive native captures
verify 32,576 packed history texels against the truncating 20/80
recurrence. The Vulkan viewer verifies 10,880 texels in the four
angular mips. The registered snow-night right-slope RGB8 MAE moves
from 3.06 with FP16 angular filtering to 1.86 after matching packed
precision. Snow day moves from 2.31 to 1.85. Keep the filter opt-in
while checking cold-start history, recentering and the clear/rain holdout.
The [paired Tarrey DrawCross A/B](docs/research/wiiu-fixed-camera-baselines.md#paired-tarrey-drawcross-coverage)
validates the night 12902 draw sequence as well as daytime. Each
camera selects the same 22 terrain tiles. DrawCross reduces the
near-path error on both frames when given these tile parameters.
The [forward-overwrite fix](docs/research/wiiu-fixed-camera-baselines.md#forward-drawcross-overwrite-after-scene-compose)
adds the deferred draw guard for Bevy's `AlphaMask3d` phase. The
right-path RGB8 MAE is 7.97 by day and 9.27 at night in the paired
fire and lighting control. Keep the remaining coverage and color
differences in the baseline comparison.
The [RPX tile-record audit](docs/research/wiiu-deferred-shading.md#jp-v208-cpu-cross-card-templates)
now verifies the `0x02` corner flag. The raw baked height codes
recover at most three of 22 tiles with the tested standalone gate.
Trace the grid writer before connecting a live selector.

The [hillside Camera VolumeMask A/B](docs/research/wiiu-fixed-camera-baselines.md#late-camera-volumemask-on-the-hillside-cliff)
explains most of the light missing from the 78333 upper cliff.
The [live Camera mask initialization](docs/research/wiiu-fixed-camera-baselines.md#camera-mask-births-and-shared-wind-history)
matches 20 births in 85916. Reusing FieldHaze wind brings the
R16F error from 0.376 to 0.043 and whole-frame RGB8 MAE from
7.98 to 7.20. The clear-frame holdout improves the cliff from
18.70 to 14.51 with a fitted steady wind. The registered
controls still supply weather and initialization history.
The [reduced-cloud comparison](docs/research/wiiu-fixed-camera-baselines.md#reduced-cloud-transmittance-before-volumemask)
explains the dominant 85916 sky transmittance difference. The renderer
uses its own pass with `-CloudCaptureState` and the measured scalar
inputs exported by [the RenderDoc replay script](tools/research/export_wiiu_cloud_state.py).
The [rain near-ground display A/B](docs/research/wiiu-fixed-camera-baselines.md#rain-near-ground-wetness-and-camera-fog-display-controls)
isolates screen-space wetness and two haze paths on the same crop.
Native Shadow.G replacement and Camera Fog01 dropout each change
the crop by less than one RGB8 code on average. Native FieldHaze_Plus
adds about nine codes. The live registered emitter reduces near-ground
RGB8 MAE from 18.736 to 14.616 and full-frame MAE from 8.016 to 7.658.
The [vertical collision control](docs/research/wiiu-fixed-camera-baselines.md#fieldhaze-vertical-state-and-depth-collision)
recovers the right-strip RGB8 MAE from 13.642 to 7.442 with a
camera-ray heightfield and increases full-frame MAE from 7.658
to 8.008. Two matched particles had vertical center errors of
0.575 and 0.778 m. Extend the original scene-depth collision
comparison to the 40 matched particles before using the terrain
approximation as a baseline.
Keep the JSON fixtures under the ignored `captures/research-fixtures/` directory.
Keep the registered phase control available while tracing live SkyMgr
init and progression. Continue to compare terrain, vegetation and
shadow after accounting for the atmosphere.

The [hillside crown comparison](docs/research/wiiu-fixed-camera-baselines.md#maple-crown-coverage-across-the-hillside-pair)
re-bakes the seven `Obj_TreeMaple_A` model units and registers
two vectors of native wind state using `-RegisteredHillsideWind`.
It matches the selected near-crown instance's projection in
both weather frames within 0.002 px, with lower visual error.
The [live foliage weather term](docs/research/wiiu-fixed-camera-baselines.md#live-weather-visibility-in-foliage)
reproduces the attenuation measured in `Expand.A`. The rain crown
crop improves from 18.9045 to 4.9833 RGB8 MAE. The snow-night full
image improves from 14.4223 to 9.2167 under the registered controls.
Four dry frames are bitwise unchanged. Continue tracing spatial
Expand filtering and distinguish the snow-night main-view and cube
contributions before adopting the full resolve.

The [composed snow environment](docs/research/wiiu-fixed-camera-baselines.md#composed-snow-environment-and-turf-holdout)
is the closest current pair. HUD-region-excluded RGB8 MAE is
5.156 and 6.543. Added turf recovers visible near blades but
worsens the foreground pixel score. The [142924 projection A/B](docs/research/wiiu-fixed-camera-baselines.md#snow-day-cascade-projection-control)
reduces the selected boundary displacement from 9.333 to 2.167 px.
The [live cascade builder](docs/research/wiiu-deferred-shading.md#live-perspective-middle-and-far-cascades)
reprojects all 18 measured cascades within 2.68e−5 UV/depth in the CPU control.
Use `--native-shadow-projection` with the matched split inputs.
The [snow-day clock A/B](docs/research/wiiu-fixed-camera-baselines.md#snow-day-clock-precision-and-the-live-shadow-projection)
shows that 09:05 misaligns the light direction. The precise
09:06:03.814 live arm matches the six integer edge offsets of
the matrix control and gives 6.3978 RGB8 MAE with HUD regions excluded.
The [foreground layer A/B](docs/research/wiiu-fixed-camera-baselines.md#drawcross-and-drawturf-at-the-exact-snow-day-clock)
selects DrawTurf as the main near-ground coverage target. It
lowers six-pixel-blurred foreground RGB8 MAE from 4.88 to 2.50.
The [summary history probe](docs/research/wiiu-fixed-camera-baselines.md#drawturf-summary-temporal-write)
verifies a 30% current-frame update and rules out the viewer's final
quantizer as the source of the 0.953-code height error. The 3 m tile
and Morton selector remains the larger ground-cover question. Keep the
texture phase, summary history and shadow filtering errors as follow-ups.
The [snow-night right slope study](docs/research/wiiu-fixed-camera-baselines.md#snow-night-right-slope-material-attribution)
finds sub-millimetre depth agreement and a missing `tma`/`tmc` material
blend. The single-layer `BOTW_TERRAIN_OBJECT_NORMAL_GLOSS=1` A/B
regresses both images. Native FMAT and a 113-point RT1 control support
the `UV0`, `UV1` and vertex-alpha blend.
The [dual-layer result](docs/research/wiiu-fixed-camera-baselines.md#dual-terrain-array-material-in-the-independent-renderer)
uses `BOTW_TERRAIN_OBJECT_BLEND=1` with a targeted model rebake.
It removes most of the right-slope bands in both snow frames.
The normal/gloss switch remains a separate diagnostic because the
final RGB8 score is best with the albedo blend alone.

The Tarrey [linear-light emission bake](docs/research/wiiu-fixed-camera-baselines.md#linear-light-emission-masks)
requires re-baking model masks. A targeted two-texture replacement
improves the night window region and preserves the daytime image
byte-for-byte. Secondary UV/parallax and separate texture filtering
remain visible differences.

The [terrain-summary control](docs/research/wiiu-fixed-camera-baselines.md#independent-terrain-summary-depth-control)
rebuilds the E6069 depth blocker within 6.53 mm using the viewer's bake.
Both 6,400-triangle templates, in their unsorted and Morton orders,
match the captured payload digests. Expanding the control to seven tiles
adds false-positive AO, so retain the probe and trace the depth coverage
and material input before enabling it. Near-rain seed and turning wind
match all 250 age-valid RNG states and bring the median projected centre
error to 0.21 px. Inspect its fragment and depth coverage. The latest
snow-night viewer readback confirms the wind-based ad hoc fog fix and validates the baked
YFog interval in the controlled run. Keep the YFog flag opt-in because
the Tarrey controls show a different height component. Use the
[snow-night fog controls](docs/research/wiiu-fixed-camera-baselines.md#snow-night-global-fog-and-height-fog-controls)
to trace that input alongside the remaining local mist and foreground
grass differences. A native shader dropout and exact asset fingerprint
identify the [low mist as FieldHaze_Plus](docs/research/wiiu-fixed-camera-baselines.md#snow-night-localized-fieldhaze_plus).
The separate baked turf probe supplies 4,335 foreground depth pixels.
The per-bin turf fixture reaches 15,145 versus 16,011 original pixels,
with 3,369 in common. Use the [spatial coverage control](docs/research/wiiu-fixed-camera-baselines.md#spatial-coverage-and-the-shorter-scatter-layer)
to compare blade placement and terrain inputs.

The [Effect_Flat comparison](docs/research/wiiu-fixed-camera-baselines.md#effect_flat-light-map-and-particle-visibility)
validates 5,760 native cubemap texels and tests a live particle input.
The initial rain regression disappears when wind, UV phase, warmup
collision and near-rain state are controlled together. Stock vertex
debugging can inspect the FCSF sampler operands and temporal recurrence
without a global shader replacement. Follow the capture-side recurrence
before adding the live per-particle visibility history.

The opt-in `BOTW_FIELD_HAZE_SHADOW_TARGET=1` uses the existing
cloud projector at LOD 0 and Bevy main-light cascades in ReducedFieldHaze.
Its current-frame target reduces the snow-day mountain MAE from 19.409
to 9.493 RGB8 codes, while matched snow-night and rain images are
essentially unchanged. Keep the per-tick native history as a separate
task. Run each weather A/B in a separate process so warmup environment
variables cannot carry over.

The [haze UV phase A/B](docs/research/wiiu-fixed-camera-baselines.md#current-snow-night-haze-alpha-and-radiance)
identifies the common UV0 uniform chain in snow-night E13818
and snow-day E13207. Use each capture's `VS[53].zw` inputs for
the opt-in fixed-frame registrations. Phase matching improves
the snow-night hotspot from 9.675 to 8.760 RGB8 MAE, the snow-day
mountain crop from 9.493 to 8.553 with the current FCSF target,
and the rain haze crop from 10.081 to 10.000. Keep runtime
wind history and residual effect RGB as separate comparisons.

The [cube-terrain analyzer A/B](docs/research/wiiu-fixed-camera-baselines.md#independent-cubemap-terrain-analyzer-across-the-three-pairs)
matches the raw snow-night −Y depth before attributing its
radiance gap. The opt-in `--cube-terrain-analyzer` reconstructs
the achromatic cube-terrain ambient term from the live cube mean.
The 133790 full frame improves from 12.568 to 8.355 RGB8 codes
MAE. The 85916 rain control regresses from 8.992 to 9.153.
With registered live haze, 133790 full-frame MAE is 6.658
and the hotspot is 6.002. Keep the experiment opt-in and
compare the rain holdout before changing the default.

Prioritize the snow day/night pair. On the same renderer build, the
turf probe improves the night foreground (17.745 to 15.790 RGB8 MAE
in codes) but increases the daylight foreground error (7.433 to 7.566).
Keep it opt-in. The paired DrawTurf readback finds the same
75 draw ranges and root/tip values at 142924 and 133790.
`BOTW_SNOW_TURF_FACING=1` is an optional camera-facing/slope
control. A brighter trial tip regressed both frames and was removed.
Use the paired native-dropout masks and the viewer render controls
to locate geometry and light disagreements, then trace the runtime
submission before enabling the probe. Fixed-height tests fail to reproduce all
65 submitted Morton sub-bins. The rain cutout retest already has a fresh
local viewer capture. Use its preshade normal input, not the output RT0,
to check material flags before modifying receiver classification.

Use the [hillside daylight Expand red crossover](docs/research/wiiu-fixed-camera-baselines.md#hillside-daylight-expand-red-crossover)
to separate static shadow error from missing actor coverage. At 78333,
98.9% of the severe near terrain samples fall near two visible actors.
The native shadow-map Pixel History and projected PostVS bounds identify
skinned caster draws at both locations. Keep those differences in the
whole-image ledger while actor rendering stays paused.

The hillside rain [wetness readback](docs/research/wiiu-fixed-camera-baselines.md#rain-terrain-cover-and-the-wetness-residual)
separates the depth-of-sky quarter map, cover gate and noise pulse.
The native PS0 mip chain comes from the Tex2 image pointer. Re-run
`bake --only sky` before the opt-in `BOTW_RENDERER_WETNESS_MIPS=1`
control. Use separate native and viewer replay processes for large
captures and compare their stage snapshots offline. Both sky-cover
resolutions are live. Airborne precipitation uses the 192² unblurred
producer and wetness uses the 96² receiver map. The new separable
receiver filter is checked against separate original rain and snow maps.
For fixed-time screenshots, air moisture tracks the resolved weather
inputs as the world loads. The hillside clear and rain repeats are
stable in the tested settings. See the
[sky-cover and repeatability audit](docs/research/wiiu-fixed-camera-baselines.md#sky-cover-impact-on-the-rain-final-image)
before comparing final images. The sky-cover centre, source terrain LOD
and low rain haze remain open. The
[FieldHaze_Plus display dropout](docs/research/experiment-appendix.md#a7-precipitation-warmup-and-low-haze)
shows that matching the 40 native ages is insufficient. The native
haze uses the depth-aware ReducedBuffer composite at E13578. The
viewer reproduces the reduced route for the controlled probe with
`BOTW_FIELD_HAZE_REDUCED=1`. The matched A/B shows that its missing
near-camera coverage remains mismatched. The ELink bake and
`--player-haze-root` now exercise the authored
`Player_GameRom::FieldEnvEffect_Plus` trigger, including speed-driven
placement, emission and life. Unit-step warmup reproduces the 40 native
ages and about 91% of mean crop influence at 85916. Its thresholded
coverage IoU is 0.475 and the native hotspot is still missing. The
fixed-pose control inverts the emitter offset. A scoped LCG seed
now matches all 40 particle random vectors and scales. The matching
particles differ by 4.90 m in current XZ without wind. The measured
endpoint wind reduces that to 3.17 m, and a fitted equivalent
historical wind gives 0.33 m and restores the main hotspot. The
[three-interval wind and fragment-alpha controls](docs/research/experiment-appendix.md#combined-rain-control-and-a-tighter-advection-test)
reduce XZ error to 1.07 cm in the viewer without improving the whole
screenshot. On the same-fragment replay the native soft-depth factor
removes 25.62% of crop alpha and the three-interval viewer removes
42.69%. The depth-independent footprint also differs. The localized
cube-light formula and native UV operations are connected. Both hillside
frames match all 40 haze RNG and age records in the CPU report. The rain collision
A/B reduces mean Y error from 0.644 to 0.117 m when the per-step
collision is disabled, with the crop RGB MAE falling from 16.17
to 10.78. View-ray terrain gating improves Y but has little image
impact. The native gate uses the full scene depth at stream-out
E12526 VS6. The same offline gate reaches 0.080 m mean Y
error on native D32, versus 0.170 m on viewer D32 and 0.147 m
with live-grass depth. Work on shared depth coverage before
making that gate live. The clear AO audit identifies a class-4
DrawTurf-signature blocker at E6069 and a separate class-10
foreground mesh at E2614. The bottom 240 rows still need a controlled
coverage replay with the current rain controls.

The hillside [clear/rain checkpoint](docs/research/wiiu-fixed-camera-baselines.md#hillside-clear-far-fog-control)
isolates ad hoc fog B as the clear far-distance transmission
error. The measured B inputs reduce far-cohort MAE from 20.09
to 1.56 UNORM8 codes. Match native humidity history before
making this a runtime change. `--field-grass-gbuffer` writes live
vegetation and its depth to the class-4 field passes. Its first
common-cohort test improved wet coverage counts and increased
pixelwise wetness and AO errors. Keep it opt-in while matching
placement. Add `--warm-precipitation` to frozen weather shots.

Item 6 has a two-attachment Vulkan viewer test and a guarded
[reconstruction of both RGB lobes](docs/research/wiiu-fixed-camera-baselines.md#reconstructed-primary-and-secondary-local-light-outputs)
in native E12706. The independent Vulkan fixture writes both lobes
from the viewer's depth and normal, and both reach field HDR. The
renderer uses its own reconstruction footprint. The bake preserves
model-space `IC_Po_` locators and authored `LocationalLightRig` data.
The live viewer locator audit matches all 64 native variant-102
draw records in each Tarrey frame to within 1 mm, from 62
distinct authored locators. It also validates the capped screen
range and radial attenuation relationship against all 128 records.
Continue with record generation, far/near coverage and the runtime
intensity path. Item 1's native cascade matrix writer is
`0x03b0f8d8`. Use the six-view
[projection comparison](docs/research/wiiu-deferred-shading.md#cascade-projections-in-the-two-original-frames)
when validating an independent builder.

## Start on a second machine

Clone the branch and build it with the locked dependencies.

```sh
git clone --branch rendering_deep_dive https://github.com/zhumj1231/botw-renderer.git
cd botw-renderer
git rev-parse HEAD
cargo fetch --locked
cargo build --release --locked -p render
cargo test --release --locked -p render
```

The branch uses Bevy 0.19.1 from `Cargo.lock`. See the README for Rust and
platform toolchain requirements. Windows needs the MSVC C++ toolchain and
Windows SDK. Use a graphical session with compatible GPU drivers for visual
validation.

If the user has the existing Hateno baked assets on the second machine, use
the extracted asset directory directly via `--assets`. Point the flag at
the directory containing `places.ron`. Otherwise, use the user's own
extracted Wii U dump and the README's `renderer.toml` configuration for base
and v208 update layers, plus DLC if available. A regional bake is enough to
start.

```sh
cargo bake --region hateno --radius 1000 --out assets-hateno
```

On an existing bake, check for `light/solar_irradiation.ktx2`. The
class-8 far-shadow comparison needs that resource. If it is missing, use
the user's original base and v208 update roots and re-bake only lighting.

```powershell
cargo bake --game $base --game $update --only light --out $assets
```

The renderer only needs the baked assets. Cemu is needed only for new
original-game captures. Keep the dump, asset bundles, local configuration,
shader dumps and RenderDoc captures outside tracked files.

## Reproduce the verified renderer paths

The earlier terrain checkpoint ran all three paths with Vulkan on Windows and an
RTX 4080 Laptop GPU. On Windows PowerShell, select the same backend with
`$env:WGPU_BACKEND = 'vulkan'`. Create the local `captures` directory before
running the screenshot commands below.

```sh
cargo render --assets assets-hateno --place hateno --time 10:00 --weather bluesky --screenshot captures/hateno-forward.png
cargo render --assets assets-hateno --place hateno --time 10:00 --weather bluesky --terrain-gbuffer --screenshot captures/hateno-gbuffer.png
cargo render --assets assets-hateno --place hateno --time 10:00 --weather bluesky --terrain-deferred --screenshot captures/hateno-deferred.png
```

- `b8de2d1` introduced direct terrain writes to RT0, RT1 and RT3. The
  diagnostic shows albedo, encoded normal, half-resolution D16 classification
  and full-resolution `Equal` coverage.
- `dc95369` added the opt-in terrain lighting path. It reuses the current
  field and haze equations to pre-shade at 800×450 for a 1600×900 view.
  Full-resolution class 4 composition writes to the view's HDR target
  before transparency. The test run recorded 177 passed, 4 ignored.
- In the previous renderer capture, the shader entry points `preshade` and
  `compose` ran at EIDs 45245 and 45270. The preceding draw at EID 45256
  still had the forward terrain in HDR. Across 778,282 class-4 pixels, the
  mean absolute difference was 0.0118 per linear RGB channel before tone
  mapping. This measures the renderer's own migration. Treat new capture
  EIDs and exact pixel counts as frame-specific.
- At `4333fb9`, the main view began skipping redundant forward terrain
  once deferred geometry and lighting are ready. It still has a forward
  loading fallback. The older same-frame comparison above was recorded
  while both draws were present.
- At `aebec37`, separate foliage and opaque character filters feed
  visibility into Expand and LightAnalyzer. Foliage was checked with a
  Vulkan replay. The Link Vulkan/RenderDoc run on the GTX 1660 SUPER did
  not produce a replay. Character verification used DX12 staging readback.
  See the [case settings and limits](docs/research/wiiu-character-shading.md#expand-visibility-for-foliage-and-opaque-characters).
- Independent screenshots are for inspection. Cloud shadows can move
  between runs even with a fixed time of day and weather. Use the
  [research workflow](docs/research/README.md#baseline-for-repeated-comparison)
  when making a numerical comparison.

The original reference is Wii U JPN v208 in Cemu 1.26.2f with Vulkan and
zero graphics packs, frame 3830 at 17:40 in Tarrey Town. The
[paired scene recipe](docs/research/wiiu-paired-tarrey-3830.md) records
the camera and HDR extraction. Keep its observations separate from the
renderer A/B. The checked-in [deferred pipeline notes](docs/research/wiiu-deferred-shading.md)
contain the original event map, attachment formats, measurements and
approximations. The [field shader notes](docs/research/wiiu-field-shading.md)
trace the lighting terms. The raw Wii U replay and the previous renderer
replay are local evidence on the previous machine. An existing capture can
be privately transferred if needed, or a fresh zero-pack frame can be used
with the event map as a reference for matching pipeline state.

### Private capture bundle for another Windows machine

Start with the six original JP v208 Vulkan captures for
`4188`, `12902`, `78333`, `85916`, `133790`, and
`142924` (4.36 GB total as of 2026-11-30). Include
their `.presented.png` images for offline viewing,
plus `142624` if reproducing the snow cloud-phase
holdout. Preserve the capture filenames for the
existing scripts. Bring the Tarrey and Dungeon087
regional bakes separately to generate new viewer
frames.

On a different NVIDIA GPU, start by opening 4188
(319 MiB) and reading its event list and RT3. Then
try 142924 (863 MiB). Use the same RenderDoc version
first. Vulkan replay depends on compatible GPU and
driver features plus memory. Treat a renderer or
original capture as portable for a machine only
after it successfully replays there. If replay
fails, use the staged PNGs and readbacks and create a
local zero-pack capture when needed.
[RenderDoc Vulkan portability](https://github.com/baldurk/renderdoc/blob/v1.x/docs/behind_scenes/vulkan_support.rst)

## Continue here

Prioritize scene-scale mismatches and missing effects in the fixed-camera
and motion baselines. The
[registered snow-day comparison](docs/research/wiiu-fixed-camera-baselines.md#snow-day-cloud-projector-and-wind-driven-fog)
now reproduces native cloud placement with `--cloud-shadow-offset` and
uses the wind-driven fog route. Matched field HDR MAE is 0.14270
(control 0.55268). The
[3 m procedural turf fixture](docs/research/wiiu-fixed-camera-baselines.md#independent-live-turf)
now writes live G-buffer depth and color. Using per-bin counts reduces
the foreground 16×16 cell coverage MAE from 47.44 to 41.33 pixels.
The shorter DrawCross layer runs in the live snow baseline with
4,446 generated cards. For 42 first-tile foreground cards, the
renderer root height is initially 13.10 cm low. A local half-sample
+X lookup reduces the height MAE to 0.98 cm and raises the full
layer's shared foreground depth coverage from 108 to 604 pixels.
The shift is opt-in. On the first full tile, matched fragments
show geometry-driven UV differences at the same pixels. The
projected footprint or projection-only swap explains 2,234 of
2,253 modeled cut-out disagreements. The bound atlas and filters
agree. The original summary writer's coordinate, atlas layer,
and explicit mip are verified in the
[cross-scene audit](docs/research/wiiu-fixed-camera-baselines.md#cross-scene-terrain-summary-origin-and-native-writer).
The snow half-sample shift worsens a second baked LOD7 scene.
Hateno night mixes the 125 m source with its 250 m parent
at the same GPU mip. Movement frame 100803 E195 reads two adjacent
baked tiles from different UV regions of layer 6 at mip 2.
Track residency per subresource and UV region across camera updates.
Post-VS scope confirms four 16×16 update quads per consecutive
frame; their covered regions advance even when B is byte-identical.
The [recorded-summary DrawCross control](docs/research/wiiu-fixed-camera-baselines.md#recorded-summary-ab-for-snow-drawcross)
recovers 1,103 of 1,432 native foreground depth pixels. The fixture
accepts local RGBA16 input for replay control. The
[snow atlas holdout](docs/research/wiiu-fixed-camera-baselines.md#snow-summary-partial-updates)
favors the 125 m source at layer 7/mip 1 in the inner summary.
Using baked B with the local phase reaches 854 common depth pixels
and 0.66 cm root Y MAE. Recover the native atlas upload and residency
mapping instead of applying the fitted phase to every camera.
The
[short-card HDR audit](docs/research/wiiu-fixed-camera-baselines.md#short-grass-warmth-before-display-mapping)
finds warmth in 431 of 704 matched viewer pixels and zero
native pixels before tone mapping. All 704 use four-guide
depth- and normal-guided upsampling in the viewer, with
weighted blue diffuse 0.483. A 30-pixel matched flagged-field
control shows no biased warm samples. Keep the grass case as a
regression and benchmark shared full-resolution lighting terms
on stable terrain and rock in the fixed-camera pairs.
Recover the live source selector without the recorded summary.
Keep the distinct E4967 layer lower priority for this view. Both
checks use local captures without a running emulator or mounted game dump.
Record smaller discrepancies at their module checkpoints for later parity work.

The first matched visual pair is in
[the Tarrey Town checkpoint](docs/research/wiiu-paired-tarrey-3830.md).
Use the five documented map flags for the post-construction object
snapshot. The far-slope shadow fix and the cascade split A/B are
verified in the paired camera. The object material now consumes the
pre-shaded sun term. Frame 3830 establishes the E13765 geometry draw,
its 160×90 mask input, and the depth-guided E13778 HDR composite. The
full-frame CPU comparison and E13765 A/B are verified. The renderer-side
HDR composite is also verified on Vulkan in `BOTW_OVERLAY_REPLAY` mode
with the four original inputs. The 160×90 mask draws match
`VolumeMaskAdd01test/Haze_Far` and their shader swizzle, blend and
downstream contribution are verified. E13765's mesh matches
`Haze_Far_simple_new`. Replacement fragment shaders reproduce
both captured targets exactly. The renderer's independent indexed
Vulkan passes also reproduce both active targets exactly with
`BOTW_HAZE_RASTER` and the exported post-VS input. Connect the live
emitter state to these passes with `BOTW_HAZE_LIVE=0.7`. The
capture-free path is verified in clear sunset and cloudy night
frames, including live palette changes and both target writes.
The numeric setting supplies VFog concentration until the
native activation writer is traced. For scene parity, trace
that writer and compare a controlled native sequence against the
live path. The fixture replay remains available for exact
shader and raster comparisons.
The same-input display curve is verified at the sampled points.
The weather replays are additional validation scenes.

The new [fixed-camera day and night renderer comparison](docs/research/wiiu-deferred-shading.md#independent-renderer-comparison-of-the-fixed-camera-pair)
contains the near-night shadow control (light direction and split distances),
the AO replay using each image's own depth, and the shared reduced target
from cloud and live haze through HDR composition. The representative
same-input AO equation agrees within one code; contact parity still
depends on the field depth writers. Start from
`BOTW_COMPARE_EXPAND_INPUTS=1` and use `BOTW_RENDERER_AO_CORNER=0,0` for
builds with the corrected upper-left sample. `BOTW_HAZE_LIVE=0.378`
matches native haze vertex alpha at the tested time. The near shadow cascade is orthographic; the remaining two native
cascades have a light-space perspective warp. Trace the runtime projection
writer before replacing the Bevy shadow maps in the normal route.
The opt-in `--shadow-fixture` diagnostic already supplies recorded
matrices to both Vulkan caster and receiver views. In frame 12902
the near-shadow discrepancy persists after the projection A/B.
Native caster E5599 projects over the player, omitted in the renderer
baseline. Considering eleven confirmed skinned draws at the player
location and excluding their three-texel receiver candidates reduces
near-cascade Expand red mean absolute error from 23.35 to 1.21 codes
on the audited subset. Use residual candidates for subsequent caster
and filter comparisons. The grass depth experiment
(`BOTW_GRASS_PREPASS=1`) puts deformed blades and alpha-cut tuft
cards in the live camera prepass. The A/B changed 1,157 full-depth
pixels but left (492, 442) unchanged. Native E4621 submits 64 grass
quads using the same `GrassCrossAlb` alpha with a +0.2 bias and
a measured 10 m tile transform. A native shader A/B verifies that
this bias allows E4621 to write 19.443 m at the blocker and affects
Expand AO. For the live renderer cards, bias and a full cut-out
bypass both leave the blocker at 20.928 m. A post-VS audit finds
six native triangles at the blocker pixel and no viewer card
triangle there. The writer is the separate `TeraFlower/DrawCross`
layer. Both CPU templates and their stable Morton-bin copies
match byte for byte. All 188 sliced draws match density-scaled
bin prefixes. With `--cross-card-fixture`, the viewer generates
4,768 cards from seeds and its own baked terrain. The authored
BC3 mips reduce the 13×13 depth MAE from 0.717 m to 0.151 m,
with a remaining central miss. Drawing depth and RT0/1/3 together
restores class 4 across the 169-sample AO receiver patch. Its
Expand B MAE is 2.071 codes (control 3.178). The exact receiver
remains blue 255 (native 0). Both versions sample authored mip 2 at
the blocking fragment. A UV shift yields alpha 0.297246 in the viewer
against 0.321904 in the game and straddles the 0.5 test after the
0.2 bias. Keep that point for the final parity pass. The fixture still
supplies tile selection and density.
[DrawCross depth A/B](docs/research/wiiu-deferred-shading.md#independent-drawcross-camera-depth-ab)
Native captures are 4188 and 12902.

1. **Close the outdoor clear-day baseline.** Use frame 3830 for the
   [terrain shadow and SSAO readbacks](docs/research/wiiu-deferred-shading.md#clear-day-terrain-expand-at-eid-9949).
   Use the same capture to check the AO silhouette and the reconstructed
   ambient output. Compare `guide_texel` to original EID 12855 across the
   same material boundaries.
2. **Measure outdoor ambient and atmosphere.** The clear-day
   [LightAnalyzer readback](docs/research/wiiu-character-shading.md#clear-day-lightanalyzer-readback-in-frame-3830)
   and the [clear-day atmosphere samples](docs/research/wiiu-deferred-shading.md#clear-day-atmosphere-in-frame-3830)
   are verified. The [Tarrey Town day/night pair](docs/research/wiiu-deferred-shading.md#fixed-camera-clear-day-and-night-in-tarrey-town)
   provides matched camera, terrain fog, LightAnalyzer and display samples.
   Reuse the audited clear/rain and snowy night/day poses in the
   [fixed-camera baseline set](docs/research/wiiu-fixed-camera-baselines.md).
3. **Trace remaining material paths.** Frame 3830 establishes the
   [terrain overlap weights](docs/research/wiiu-field-shading.md#live-terrain-material-sample-in-frame-3830)
   and the [foliage route](docs/research/wiiu-character-shading.md#live-class-7-foliage-in-frame-3830).
   Link skin, cloth and equipment are paused at the user's request.
   Match the native terrain permutation and verify prior-buffer access
   before scheduling the independent blend. Verify the second shared
   pre-shading layer used by water.

Start code review in [terrain_gbuffer.rs](crates/render/src/terrain_gbuffer.rs)
for scheduling, target allocation and D16 classification,
[geometry.rs](crates/render/src/terrain_gbuffer/geometry.rs) for terrain MRTs,
and [lighting.rs](crates/render/src/terrain_gbuffer/lighting.rs) for the
half/full-resolution pass bindings. Shared lighting math lives in
[deferred_light.wgsl](crates/render/src/deferred_light.wgsl).
