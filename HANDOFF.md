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

## Intel Windows continuation, 2026-12-05

Intel Iris Xe `8086:9a49` with Windows driver `27.20.100.8935`
runs the independent renderer on Vulkan. Set
`DISABLE_LAYER_NV_OPTIMUS_1=1` and `WGPU_ADAPTER_NAME=Iris` for the
renderer process. A 960×540 Hateno startup and all six 1280×720
registered frames completed. The locked release suite records 196
passed and four ignored for the renderer. The asset-format and bake
suites add 31 and 27 passing tests, with one ignored in each.
The local `wgpu-startup-check/` directory
next to the checkout contains the commands, reports, and comparisons.
For a slow startup run, `BOTW_CAPTURE_READY_TIMEOUT_SECS=360`
extends the initial capture readiness wait. It still requires
every readiness signal and the 30 consecutive settled frames.

The current six-frame checkpoint is
`six-frame-intel-registered-94b216f/tarrey-cliff-snow-yfog-selected-comparison/`.
It scores 8.769/5.939 for Tarrey, 8.373/5.085 for Hillside,
and 3.911/4.857 for Snow. The six-frame mean is 6.155 RGB8 MAE
on the 649,800-pixel environment mask, compared with 6.158 for
the preceding Snow YFog checkpoint. The manifest
`tarrey-cliff-snow-yfog-selected.json` changes only frame 4188
from `snow-yfog-far-black-selected.json`. The other five frame
scores, viewer PNGs, heatmaps and comparison PNGs are identical.
The paired full images, heatmaps, environment MAE and all four
pixel-tolerance levels are present. Overall acceptance is still 0/3.

The Tarrey checkpoint keeps `BOTW_RENDERER_WETNESS_MIPS=1` and
`BOTW_FIELD_HEIGHT_FOG_MIP1=1` and selects
`BOTW_FIELD_BLACK_FAR_AMBIENT=1`. On the matched 4188/12902
controls, the far ambient switch improves environment RGB8 MAE
from 8.830/5.995 to 8.783/5.939 with bit-identical D32 and
Pre-Shading Fog. The selected 4188 sampler overlay changes only
the primary texture sampler metadata for `Mt_Rock_DeathMt_Wall`
in cliff units C_08 and D_10. Fresh Intel Vulkan control and
candidate runs retain bit-identical D32 and score 8.785 and 8.769
environment RGB8 MAE. Native HDR red-channel MAE improved by
0.00541 and 0.00586 in the two depth-matched cliff crops.
The disjoint right-edge house/fence holdout changes by less than
0.000001 HDR MAE per channel. Low-pass environment MAE improves
from 5.98192 to 5.98117. The broad daylight color residual
remains open. Frame 12902 retains its prior selected render.
See `tarrey-cliff-sampler-4188-score.json` and use
`Run-TarreyCliffSamplerControl.ps1 -CheckOnly` before rerunning.
In the transfer workspace, set
`PYTHONPATH` to `wgpu-startup-check/score-python` and run
`python -B wgpu-startup-check/score-six-intel-frames.py --inputs wgpu-startup-check/tarrey-cliff-snow-yfog-selected.json`.

RenderDoc 1.47 replays a capture made by the viewer on this Intel
adapter. The transferred Tarrey 4188 capture fails on Intel because
`VK_EXT_depth_range_unrestricted` is unavailable. The MX450 with
driver 462.30 fails on both 4188 and 85916 because
`VK_KHR_synchronization2` is unavailable.
Lavapipe 26.3.1 provides those extensions and geometry shaders
through a process-scoped ICD. The unchanged 12902 RDC reaches
the Vulkan memory allocation check and fails because capture
memory types 1–3 do not exist in the one-type CPU device.
The separate transfer-workspace `adapted.rdc` rewrites only the
13 `vkAllocateMemory` type indices to the universal type 0.
RenderDoc then reaches E11757 with the 1280×720 R11G11B10F
target. Preserve the original RDC and validate readbacks
against known original statistics before treating adapted
software replay as a reference. No installed ICD was changed.

Native Snow rock draw ownership was retained at the
final G-buffer in both adapted replays. For the left rock,
999 of its 1,320 owned pixels match the viewer eye-space
depth within 2 cm. For the central boulder, 6,165 of
6,184 match. In the selected day profile the central
cohort has a signed input HDR difference of
(-.02201,-.03671,-.01683), viewer minus native, while
the original late effect composite adds about
(+.00828,+.00783,+.00475). The earlier night shadow
diagnostic remains the paired readback for the report
`snow-native-rock-matched-stage-comparison.json`.
A later night capture has identical D32 and HDR MAE
below 0.00018 per channel against that diagnostic, yet
changes the presented screenshot by about 10.47 RGB8
MAE against the selected night image. Trace Bloom and
display checkpoints before choosing a night candidate.

The 133790 viewer RenderDoc replay identifies the
post-processing difference at Bloom level 1. The
same-input CPU curve agrees with the viewer's tone
output within 0.00007 linear RGB MAE per channel, and
native tone and pre-UI RGB10 match on the retained
rock pixels. The dark viewer output used fallback
Bloom threshold/intensity 0.15/0.35. The authored snow
influences specify multipliers 0.5/1.25, giving
0.075/0.4375. The async environment load could finish
after the first moisture update. A frozen virtual
clock would then hold the fallback factors. The
moisture system now initializes after environment
loading and has a headless regression test.

The scratch `snow-night-bloom-weather-cpu.json` reproduces
the Intel Bloom mip within 0.000005 linear RGB MAE per
channel. Changing only threshold and intensity predicts
0.915 RGB8 MAE against the selected Snow night image
on the canonical environment mask. This CPU predictor
is a separate check before the Intel recapture.

Two Intel recaptures of the fix score 3.911 and 4.192
environment RGB8 MAE against the original, including
the RenderDoc-instrumented run. Their mutual MAE is
0.928 RGB8 on the canonical mask. The instrumented UBO
confirms threshold 0.075 and intensity 0.4375. The
plain recapture remains within 0.161 RGB8 MAE of the
previous selected frame, and is now the published
Snow night frame. The earlier dark repeat scored 12.286.
See `snow-133790-bloom-stable-rdc.json`.

### Snow height fog and far ambient checkpoint

The current 142924 uses the precise 09:06:03.814 clock, two-layer
terrain-object albedo and normal/gloss, the phase-aligned turf fixture,
CameraFog, the FieldHaze shadow target and the existing `rgba-range`
YFog palette. The local Snow bake initially lacked
`sky/cloud_noise_mips.ron`. The Snow, Tarrey and Hillside base
`cloud_noise.ron` files are byte-identical. Copying the unchanged
six-level mip file from the local Tarrey bake into the local Snow
bake gives SHA-256
`f395266b0b464a7ca8385b237346ede6273b6e135269fcdc5a027a4825da65d4`
and six authored mips in the renderer log. Without that file the
first Snow mip-0 control reproduces the old selected environment
pixels exactly at 5.043 RGB8 MAE.

In each fresh Intel Vulkan process use the current release
executable, `BOTW_CAPTURE_READY_TIMEOUT_SECS=360`,
`BOTW_RENDERER_WETNESS_MIPS=1` and `BOTW_FIELD_HAZE_SHADOW_TARGET=1`.
Run `run-intel-snow-haze-yfog.ps1 -Frame 142924 -PreciseDay
-TerrainObjectBlend -TerrainObjectNormalGloss -CameraFog
-TurfFixturePath wgpu-startup-check/snow-turf-atlas-phase-142924.json`
with a fresh `-OutputTag`. The local tags are
`day-hm0-authored-ab`, `day-hm1-authored-ab` and
`day-hm1-black-ab`. Toggle `BOTW_FIELD_HEIGHT_FOG_MIP1` for the
first pair, then hold it at 1 and enable
`BOTW_FIELD_BLACK_FAR_AMBIENT` only for the black arm.
Leave the separate native range override off.

| 142924 arm | Environment RGB8 MAE | Central rock RGB8 MAE | Sky RGB8 MAE |
|---|---:|---:|---:|
| Previous selection, no authored mip file | 5.043 | 4.957 | 5.056 |
| Authored mip file, deferred fog mip 0 | 4.964 | 4.957 | 5.305 |
| Authored mip file, deferred fog mip 1 | 4.911 | 4.478 | 5.322 |
| Deferred fog mip 1, black far ambient | 4.857 | 4.623 | 4.967 |

Original Snow PS112 binds an all-zero 4×1 RGBA8 PS17
fallback at E11337 for day and E11964 for night. In the
structured 142924/133790 captures its resource is image 670,
view 673, without a preceding writer. The day black arm improves
the overall environment while slightly worsening the central rock
versus mip 1 with hemispheric ambient. For night, run
`Run-SnowBloomVerification.ps1` with authored wetness mips and
deferred fog mip 1, then isolate black far ambient in a second
process. The matched night arms score 3.936 and 3.982. Keep the
stable night screenshot at 3.911. Local one-frame reports are
`snow-142924-yfog-black-comparison.json` and
`snow-133790-yfog-black-comparison.json`.

Inspect the full 1280×720 Snow `comparison-133790.png` and
`comparison-142924.png` panels in the checkpoint. Full-image
RGB8 MAE is 5.781 at night and 7.561 by day. Only 54.97% and
45.06% of environment pixels are within four codes in every
channel. Turf distribution, night haze distribution and the
day snow shadow boundary remain visible. The day left-rock
crop also worsens from 8.832 to 9.257. The next day diagnostic
tracks bright snow and its opaque control through native
FieldHaze E13207, Fog01 E13225, the E13238 late HDR composite,
and the E13537 display input before changing another renderer
setting.

Snow day shadow softness is deferred until the three pairs pass.
At six registered ground lanes, the median horizontal 10–90%
width in the green channel is 10.24 pixels for the original and
6.51 for the selected viewer. The read uses a three-row mean,
a [¼, ½, ¼] horizontal filter and separate local plateaus.
The maximum midpoint displacement is 2.20 pixels. Median green
plateau contrast is 68.65 codes native and 62.15 viewer.
The present `BOTW_FIELD_PCF_720` branch reaches leaf and
character `expand_shadow`. Class 4 terrain and class 5 objects
use `field_expand_visibility` and `field_surface_shadow`, whose
tap size follows the actual shadow texture dimensions. The
archived native E10404 PS128 uses four half-texel offsets on
a 720-wide map. The live viewer's allocation has yet to be
verified for this checkpoint.

Snow day native E13225 Fog01 uses a dynamic PS9 mask. The serialized
RDC records the initial R16F image and its later live raster and copy;
the initial bytes predate the draw's input. Two retained native
before/after crop pairs isolate Fog01 despite that gap. On left rock and
archived mountain, the native source has a slight green bias while the
selected viewer source is red-biased. Its mean opacity is also higher
than native. The upper bright tile has no isolated native E13225 crop in
the transferred or locally exported evidence. A scratch Intel palette
diagnostic recovers native Fog01 source chromaticity to about .0006 per
normalized channel in both archived crops. Stock/chroma environment MAE
is 4.935/4.766 and D32 and both pre-Fog planes match exactly. The opacity
guard fails after Fog01, with 87,622 changed half-resolution alpha samples,
so the selected frame stays at 4.857. A CPU same-alpha reconstruction
isolates the color contribution and validates the depth-guided projection
against measured HDR changes. See
`wgpu-startup-check/snow-142924-fog01-provenance.md` for capture lineage,
crop scores, projection and the next same-mask paired stage test.

All six main-view cloud
states were recovered from structured RDC exports with
[the offline cloud extractor](tools/research/recover_cloud_state_offline.py)
and restored under `captures/research-fixtures/`. Export each original
capture with `renderdoccmd convert -f <capture.rdc> -i rdc -o <capture.zip.xml> -c zip.xml`.
Run the extractor with `--frame`, the XML path, and a fresh output
path. It verifies both SPIR-V uniform bindings and the last mapped
buffer write before submission. The transfer runner's rain amount+wind
control now scores 5.148 environment and 9.077 crop MAE. Its image
differs from the archived viewer image by 0.266 RGB8 MAE.

The [Hillside depth investigation](docs/research/wiiu-fixed-camera-baselines.md#hillside-drawblade-root-height-and-amount)
identifies the terrain prepass and the stone-template mismatch
independently. With the same rain camera and 1% grass reach, turning
off the experimental terrain clipmap reduces eye-depth MAE against the
native no-stone pass from 0.185 to 0.016 m at the 147 stone pixels. Only
five viewer pixels remain closer than native stone, down from 147.
The isolated clustered fixture without the clipmap recovers 140 of
147 native stone pixels and adds 176 others. Preserve the occlusion
boundary and broad terrain holdouts for the next height change.

An adapted 85916 software replay isolates the terrain depth
writer at five stone probes: removing stone E3970 exposes
the terminal terrain depth within 21.4 mm of the archived
hardware knockout. Disabling E5334 as well retains all five
terminal values. Disabling E5331 instead removes the nearer
write at all five points, pushing opaque eye-space depth
back by approximately 5.5 to 5.8 m. E5331 used the packed
terrain pipeline with 1467 indices, base vertex 2380 and
first instance 27. This identifies the original draw at
the probes. The viewer terrain height path remains under
investigation. The separate replay reports use the
`native-85916-lavapipe-stone-*` scratch prefix.

A five-ray CPU test of the viewer's LOD7 quadrant reproduces
the Intel clipmap-off depth to 0.236 mm maximum error.
With unchanged triangles, edge-aligned sampling scores
26.0 mm MAE against the archived hardware knockout;
texel-centered sampling scores 160.5 mm. Four tested
half-texel translations also regress. The 32- and
128-quad grids and the flipped diagonal at 64 quads
all increase error at fixed phase. See the scratch
`hillside-e5331-five-rays.json`. The shader's secondary mip
weight depends on patch-local edge distance. The five
rays hit approximately 8 m from the patch center, inside
the 23.2 m threshold for positive mip 2 weight. Check
patch placement and triangles before testing edge morph.

The 96-by-96 E10343 terminal readback compares stone-only
dropout with stone-plus-E5331 dropout. Disabling E5331
moves 139 of the 147 archived stone pixels more than 1 m
farther away, by a median of 5.708 m among those changed.
The other eight remain bit-identical. Outside the stone
mask it moves 5,017 of 9,069 pixels more than 1 m.
The stone-only software replay differs from archived
hardware by 23.5 mm eye-space MAE within the mask.
See `native-85916-e5331-crop-comparison.json`.

The Intel control `--terrain-clipmap-exclude 5700001B49:2`
feathers to the authored tile heights over four metres
and retains stock height and normal at shared vertices.
The clear/rain environment MAEs move from 8.333/5.109
to 8.274/5.068 within the same build. The 85916 stone
fixture changes depth on four of the 147 archive pixels
and 197 other pixels in the crop. The selected Hillside
profile keeps the original clipmap. See the transfer
`hillside-clipmap-exclusion-depth-comparison.json`.

The six-frame registered environment MAE is 11.709/9.968 for Tarrey,
12.081/5.962 for Hillside, and 12.974/7.173 for Snow. Those runs use the
documented 2026-12-03 registered flags with the local transfer bake.
The candidate comparison adds the distorted fire and live day moisture
or night Fog01 for Tarrey, recovered clouds and grass amount/wind for
Hillside, and registered FieldHaze with YFog for Snow. The environment
MAEs become 10.577/8.501, 8.540/5.148, and 4.934/6.513. The Snow night
right-slope crop regresses from 5.035 to 7.586. The largest remaining
shared Tarrey tiles include the sky and lamp canopy at x=1056. Start
from the known authored opaque receiver and recovered cloud controls.
The per-frame input paths, full-scale panels, and tolerance scores are
under `six-frame-intel-registered-94b216f/candidate-comparison/`.

The latest comparison includes the authored Tarrey light receivers,
the recovered cloud state and night camera-mask pre-roll, terrain and
object depth overlap, and the recovered Tarrey DrawCross cards.
[The offline DrawCross extractor](tools/research/recover_drawcross_offline.py)
reproduces the same 22 tiles and 36,864 vertex-buffer bytes at both
times, with per-frame wind. With overlap already enabled, adding the
cards cuts environment MAE from 10.205/7.573 to 9.962/7.405 and
the right path-edge crop (x 740–962, y 455–565) from 11.545/11.949
to 8.576/9.368. Using the captured Snow day clock at 09:06:03.814
reduces that frame's environment MAE from 6.513 to 6.364.
The resulting six panels and tolerance scores are under
`six-frame-intel-registered-94b216f/latest-comparison/`.

The 4188 main cloud layers independently imply 17:29:39.957 from
their incoming sun vector. Running that clock with DrawCross changes
environment MAE only from 9.962 to 9.959, so the latest comparison
retains the nominal time. At Snow night, the combined cube-origin,
analyzer-diffuse and upper-left field tap first scored 14.433 and then
4.879 on repeat. The two presented images differ by 13.119 RGB8 MAE.
Changing only the origin, only the analyzer or only the field tap
scores 4.909, 4.898 and 4.953. Each isolated control and the stable
combined repeat have the same FieldHaze warm report SHA-256 as the
base repeat. Keep the combined result out of the six-frame comparison
until its startup variance is understood.

The recovered Snow clouds produce identical PNG hashes, with
and without the capture state, under the same corresponding
clock and haze inputs. Removing only the player FieldHaze and
retaining YFog at night increases environment MAE from 4.934 to
7.173 and the veil crop MAE from 7.843 to 28.062. The right slope
remains at 7.586. The earlier combined-cube outlier is darker
than the haze-off control, indicating an additional contribution
to the startup variance.

The same-build Snow night cubemap filter comparison locks the
original measured origin, diffuse analyzer, upper-left field tap,
camera, YFog and FieldHaze. Changing temporal Bevy sampling to
the angular filter lowers environment MAE from 4.895 to 4.726 and
right-slope MAE from 7.251 to 5.115. The intervals for this crop
are x=[1120,1280), y=[90,270). This reproduces the direction of
the earlier right-slope result on the Intel transfer bake.

Keep the Snow two-layer albedo in the current candidate. It lowers
night/day environment MAE to 4.394/5.788 and the right slope
to 4.002/3.465. The six panels and tolerance scores for that
candidate are under `six-frame-intel-registered-94b216f/snow-material-comparison/`.
[The offline DrawTurf extractor](tools/research/recover_drawturf_offline.py)
recovers the same 75 draw ranges across 18 tiles and 2,860 blades
in both Snow frames, and verifies every submitted vertex against
the generated template. The per-draw vertex uniform differs only
in wind phase. Pass the corresponding JSON to `--turf-fixture` and
score it as a native submission diagnostic. With the two-layer
albedo enabled, the turf improves the right foreground
x=[864,930), y=[672,720) from 10.443/16.316 to 6.846/6.735.
The left foreground x=[140,545), y=[470,685) rises from
5.191/7.179 to 5.779/7.987, and the environment MAE rises from
4.394/5.788 to 4.476/5.829. Preserve both crops for the next
terrain-summary and scatter comparison.

The Snow primary DrawCross extractor now validates 166 original
draws, 20 tiles and 4,446 cards per clock. It verifies the same
template packing and prefix topology as Tarrey. The separate
atlas group is outside these fixtures. The fixture inputs contain
the registered draw state, and card positions still use the
viewer terrain. The unshifted primary cards give 4.456/5.911
environment MAE from 4.394/5.788 without the cards. With two-layer
albedo, the Snow night angular cube arm gives 4.093 environment
and 2.094 right-slope MAE. The short-path repeat gives 4.099,
with 51.56% of environment pixels within four codes in all
channels. Snow daytime camera fog at 0.35 reduces environment
MAE from 5.788 to 5.569 and right-slope MAE from 3.465 to 2.260.
The new paired captures are in
`six-frame-intel-registered-94b216f/snow-lighting-comparison/`.

For the next Snow turf height audit, the night DrawTurf VS2
readback is recoverable from initial image contents (chunk 6139,
ZIP member 000475). Its SHA-256 is
`c38f1967ab0a4a591130c24faa8383f80304000d2ef262053b1665b33b9cb5d3`.
The corresponding day initial bytes match. Four earlier draws
write that day image, so use the existing paired draw-time replay
evidence when comparing the two frames. Use the readback as the
offline reference for the independent `BOTW_TURF_SUMMARY_TRACE`.
The Intel trace reproduces the prior 955 touched texels,
0.953-code MAE (11.6 mm), signed mean −0.869 code and P90
of two codes.
Using the archived near-window phase difference of
(0.0645,0.0606) source texels and the decoded atlas pitch gives
a local (+0.01575,+0.01481) m XZ source sample shift. In the
actual Intel DrawTurf trace this lowers B MAE from 0.953 to
0.674 codes (11.63 to 8.23 mm) and the signed mean magnitude
from 0.869 to 0.186 code. The shift changes the height lookup
only. Its presented-image holdout is a separate measurement.
With the two-layer albedo and recorded turf ranges fixed, the
shift lowers night/day environment MAE from 4.476/5.829 to
4.371/5.456, and the x=[140,545), y=[470,685) crop from
5.779/7.987 to 5.392/6.464. The day trace reproduces the same
955 B-code differences against the paired original summary.
Combining the shifted turf with the current lighting candidate
gives 4.056/5.237 environment MAE. In the daytime six-lane
shadow check the green edge readout moves from mean absolute
2.667 px to 1.333 px, and the RGB8 strip from 8.723 to 8.317.
The added blades can affect that detector. The cascade-split
control holds the shifted turf and precise clock fixed.
Both original captures use splits of 8.97452, 25.62834 and 120 m.
The paired daytime control at those splits retains the 1.333 px
mean edge offset, with strip MAE 8.404 and environment 5.277.
The same night split change moves environment MAE from 4.05638
to 4.05562, within the measured repeat variance.
The current daytime candidate retains the earlier settings
pending a separate shadow-resolution control.
Bevy validates directional shadow-map resolutions as powers
of two. The local `BOTW_FIELD_PCF_720=1` control changes the
four Expand comparison offsets to the native half-texel UV
spacing while keeping the viewer's shadow maps and projection
fixed. This isolates the footprint; it leaves the raster grid
at the viewer's resolution.
With observed splits and the selected Snow material inputs,
the 720-spacing test leaves the six detected edges identical.
Strip RGB8 MAE is 8.44081/8.44093 and environment MAE is
5.24845/5.24856 for the default/720-spacing arms. The shader
compiles and renders on the Intel adapter with either setting.
With the best lighting and shifted turf held fixed, the Snow
two-layer normal/gloss control reduces night/day environment
MAE from 4.056/5.237 to 3.958/5.200. The left crop
x=[288,384), y=[192,288) moves from 8.978/14.991 to 8.406/15.679.
The right slope goes from 1.987/2.261 to 2.077/2.221. Keep
this regional tradeoff visible in both presented comparisons.
The Snow terrain material audit confirms nearest mip
selection for both original arrays and 2× anisotropy only for
MaterialCmb. The transferred arrays match all 83 layers at
mip 0, while each full mip chain has later differences.
`snow-terrain-material-oracle.json` records the captured
samplers, source IDs and decoded differences for the snow
and rock layers. The existing authored-mip bake path reads
the separate Terrain.Tex2 source when available.
The sampler-only Intel holdout changes night/day environment
MAE from 4.099/5.569 to 4.087/5.680. In the left tiles
x=[288,384), y=[192,288), MAE changes from 8.806/14.994
to 8.838/15.054. Preserve the existing sampler in the paired
lighting comparison and keep this result as a source-led
negative control for the default switch.

The fresh 142924 FieldHaze_Plus on/off A/B preserves every
D32 pixel. With haze on, environment MAE is 5.340 versus
5.687 off. The left rock [288,384)×[192,288) improves from
21.562 to 15.160 and gains (+.08946,+.09964,+.09193) linear
HDR RGB. In the historical mountain rectangle x=[320,480),
y=[180,270), viewer gain is (+.11631,+.12783,+.11631) in the
full-size postfx input. The original measurements are from
the reduced effect attachment, so the two deltas cannot be
treated as a direct parity comparison. The fresh haze-on run
differs from the scored checkpoint by 0.47318 RGB8 environment
MAE, so the checkpoint retains the previous haze-on image.
The adapted 142924 replay reproduces the archived E13207
mountain-crop reduced RGB delta within 0.003 per channel.
E13207 adds (+.29795,+.32142,+.27654) reduced RGB over the
left rock, while E13225 Fog01 adds (+.00701,+.00783,+.00738).
The native E13238 full-size effect adds
(+.29161,+.31304,+.25995) there versus the viewer FieldHaze_Plus
on/off delta (+.08946,+.09964,+.09193). The native blend
includes both producers and other reduced-effect input.
Use the same-rectangle stage readbacks to isolate the
FieldHaze_Plus contribution before changing strength.
The same reduced left-rock rectangle has 2,297 shared
FieldHaze_Plus RGB-support texels out of 2,304, and the
archived mountain rectangle has 3,600 of 3,600. On their
shared support, median viewer/native RGB ratios are
(.296,.305,.327) and (.344,.355,.380), respectively.
E10404 D32 was recovered by archived resource ID 1502286.
Comparing native forward-Z and viewer reverse-Z in eye
depth, 2,614/9,216 left-rock pixels agree within 2 cm and
the median difference is 12.34 cm. In the wider mountain
rectangle, 7,478/14,400 meet the 2 cm threshold and the
median difference is 0.99 cm. The RGB support audit refers
to the effect attachment rather than geometric parity.
Requiring all four full-resolution depths under each reduced
texel to agree within 2 cm leaves 564 left-rock texels.
Their viewer/native FieldHaze_Plus RGB means are
(.12842,.14307,.13185) and (.43163,.46576,.40073).
In the archived mountain region the 1,722 strict texels
give (.11506,.12827,.11826) and (.32415,.34982,.30098).
The radiance gap therefore persists among depth-matched
texels.
`BOTW_FIELD_HAZE_SHADOW_TARGET=1` evaluates the existing
current-frame cloud and shadow target for the 142924
FieldHaze_Plus cubemap term. It raises the left-rock reduced
RGB increment from (.08908,.09907,.09123) to
(.23251,.25641,.22573), toward native diagnostic
(.29795,.32142,.27654). In the archived mountain rectangle
the same increment moves to (.29652,.32706,.28794) versus
native (.33321,.35948,.30928). Across the viewer arms the
incoming ReducedBuffer, outgoing alpha and D32 all match
bit for bit. The left-rock presented MAE moves 15.206→8.387
and environment MAE 5.250→5.043. The previous night candidate
retains 3.958 versus 3.968 in the shadow-target holdout.
The checkpoint uses this control only for 142924.

At Tarrey the temporal and angular filters were compared with
the same rgba16f publication format and both fire warmups at
88 particles. The angular filter reduces environment MAE from
10.016/7.400 to 9.835/7.112 and right-edge MAE from
13.917/10.767 to 13.445/9.337. The central daytime facade
survives as a separate material residual.
The latest material, cloud and near-haze controls also verify
`BOTW_FIELD_UPPER_LEFT=1` on both Tarrey frames. Environment
MAE falls from 9.5263/6.8635 to 9.4419/6.7291. The right-edge
holdout moves from 13.295/8.950 to 13.334/8.781. Both same-camera
D32 diagnostics are pixel-identical. The checkpoint adopts
the upper-left guide for both Tarrey frames.
With that guide held fixed, the measured day cube origin and
analyzer-diffuse terrain producer reduce environment MAE from
9.442/6.729 to 9.375/6.039. The right-edge holdout moves from
13.334/8.781 to 13.196/5.193. D32 is bit-identical for both.
At night, the raw mip-0 solid-angle-weighted mean RGB moves
from (.07417,.14075,.12200) to (.05309,.09485,.08108).
The exact archived raw cube feeding the native filter averages
(.05141,.07873,.06612). The day origin is a night sensitivity
input because 12902 does not expose the raw producer pose.
Both changes remain combined in this checkpoint; their
individual contributions are separate controls.
At the live night probe origin, analyzer diffuse alone scores
6.636 and changes raw mip-0 RGB to (.06960,.13175,.11155).
Holding analyzer diffuse fixed and applying the registered
day origin then gives 6.039 and the raw values above.
All three night D32 buffers agree bit for bit.

`BOTW_FIELD_ADHOC_CAPTURE_4188=1` supplies the captured
ad hoc amplitude 0.1620297 and vertical attenuation exponent
0.7777424 only in deferred surface Pre-Shading and its
full-resolution fallback. The 4188 environment MAE improves
from 9.375 to 9.119, and the ground holdout from 10.490 to
9.713. The sky ROI x=[390,950), y=[8,124) is byte-identical,
as is D32. The ridge ROI x=[180,555), y=[165,244) moves from
10.284 to 10.393. The fixed-camera manifest adopts this
control for 4188.

The Tarrey house albedo residual has a direct sampler cross-check.
On identical central facade polygons, authored UVs straddle
integer U boundaries and the viewed colors diverge only on the
reflected intervals. The transferred BC1 mip 0 bytes for the
A–D wood panels are identical to both original captures.
Their sampled Vulkan resources use mirrored U/V addressing,
linear min/mag, nearest mip, LOD 0–13 and zero bias. The I trim
uses repeat. Keep these materials separate when testing the
albedo sampler and leave the clock and cubemap inputs fixed.
The fixed-camera authored effect probe accepts an optional
`random_seed` to keep the cooking-fire warmup reproducible.
The seed is a viewer control chosen from its default runtime
initialization. The legacy fixture continues to use the shared
generator.
With the seed set to 1588396033, two Intel runs at 4188 each
produce 38 warm particles. Repeat RGB8 MAE is 0.00242 over
the full frame and 0.00075 over the fire crop.

The first GPU sampler comparison changes only four wood albedo
samplers on each of House A01, A03 and A05. At 4188, central
facade MAE falls from 13.453 to 9.964 and the left facade from
14.042 to 10.797. Environment MAE falls from 9.779 to 9.609.
At (532,307), original RGB8 (217,135,84) is closer to the
mirrored viewer (222,137,86) than the repeat viewer (170,172,107).
The fire holdout changes by 0.002 MAE. The transfer workspace has
`tarrey-wood-sampler-provenance.json` for exact texture and Vulkan
descriptor evidence and `prepare-tarrey-sampler-overlay.py` for
the three-material-group overlay.

The two native captures also bind mirrored U/V for the matching
packed normal/gloss. The three reference chains decompose into
the transferred BC5 and BC4 mips byte-for-byte under the current
bake. The native VS exports raw UV and independent tangent
varyings, and the PS samples the raw UV directly. Test an ordinary
mirrored normal sampler while holding the albedo fix constant.
The matched GPU test confirms that the normal address correction
has a small presented effect. With the stone fixture held fixed,
environment MAE is 9.526/6.907 versus 9.529/6.913 without it.
The daytime left facade moves from 10.797 to 10.671 and the
nighttime left facade remains at 20.85. Keep the unmodified
normal-map orientation and investigate the nighttime Fog01
mask and pre-Fog lighting for the remaining broad difference.

The matched 12902 Fog01 trilogy keeps all D32 values identical.
The registered phase, default phase, and disabled states score
6.907, 7.247, and 8.661 environment MAE. The left facade
x=[160,210), y=[190,380) moves 13.216 → 12.001 → 10.684.
The corresponding signed blue excess drops 15.377 → 13.395
→ 7.521. The right-road MAE stays near current at
8.818 → 8.765 → 8.867. Keep registered phase for the full
comparison. Radiance readbacks for the three controls remain
in the transfer workspace.
The 4188 effective far-bloom alpha control uses 1.0 for the
fixed shot, without changing the authored RGB values. In the
current candidate, the sky crop x=[450,900), y=[0,138) improves
from 2.626 to 2.543 and environment MAE rises from 9.526 to 9.571.
The transfer runner keeps this palette overlay as a diagnostic.

The 12902 Fog01 sampled R16F image is overwritten in the
original frame by a 160×90 copy from the mask attachment.
The original writer has two fullscreen base passes and 38
particle draws. Last mapped buffer span 19217 covers their
uniforms. The initial mask bytes have mean 1.04507 rather
than the measured draw-time 1.04696. See
`tarrey-12902-fog01-mask-provenance.md` in the transfer
workspace for the writer/consumer proof.
The native birth buffers recover all 38 records and identify
19 live ages in the 200-tick interval. The live viewer warmup
also logs 19 particles. The native stream-out overwrites the
later position inputs, so initial projected centers are a
separate diagnostic from final mask coverage.
The fresh viewer report at tick 217 matches all 19 native
display-time ages exactly and all four random lanes for each
matched particle. The unresolved spatial difference is
downstream of that birth phase and seed.
The offline stream-out step was checked against neighboring
native position buffers to within 0.727 mm on any axis.
The viewer's 19 world centers differ from the reconstructed
current native centers by 0.242 m RMS and at most 0.419 m.
The Intel RenderDoc viewer readback identifies the 160×90
mask copied at E30316, updated at E30330 and sampled at E30345.
The facade and road mean values are 1.791 and 0.577 after
the particle draw. The whole mask mean is 1.028 versus the
historical native current-frame mean of 1.047. The archived
native initial mask cannot establish current-frame crop values.

Independently enabling the near-field haze with its measured
wind and 210-tick warmup holds facade error effectively fixed
and lowers the 12902 right-road crop from 8.818 to 6.502.
Environment MAE rises from 6.907 to 7.047. The corresponding
HDR readback agrees on every D32 sample.
Adding the existing birth-ground projection with the same
seed and wind gives 7.753 right-road MAE and 6.864 environment
MAE. Compared with the base, the signed green and blue road
errors move from −2.422/−2.890 to −1.012/−1.410. The left
facade and every D32 sample remain within repeat variance.
The day holdout with its measured wind, 194 ticks and ground
projection scores 9.5260 versus 9.5263, within repeat variance.
The six-frame checkpoint adopts the night result and retains
the day baseline.

`BOTW_CAPTURE_REDUCED_HAZE=1` reads three same-frame RGBA16F
ReducedBuffer planes directly from wgpu, before Camera near haze,
after Camera near haze, and after Fog01. The 12902 readback
reproduces the RenderDoc Fog01 skyline delta in all four channels.
The 3,600-texel shared-road rectangle has near-haze mean RGB
delta (+.01134,+.01998,+.01634) and Fog01 mean RGB delta
(+.00021,+.00341,+.00294). The near-haze draw changes alpha on
2,340 of those texels. The documented native delta uses a
G-buffer-matched subset of the rectangle, so the averages
are not a direct error measure. The direct readback repeat
keeps D32 bit-identical and changes presented RGB8 by 0.00471 MAE.
The transfer workspace's `score-reduced-haze-planes.py`
reproduces the attachment summary without RenderDoc.
The adapted native replay measures the same road rectangle.
E11636 adds (+.02856,+.04985,+.05577) linear RGB and changes
2,974 alpha texels, versus the viewer's
(+.01134,+.01998,+.01634) and 2,340 texels. The subsequent
Fog01 facade delta matches the viewer to within 0.00009 per
RGB channel. The adapted native Fog01 skyline alpha delta
is −0.03877 versus the archived −0.03918, and its E11640
global mask mean is 1.02751 versus archived 1.04696.
Use the software replay to distinguish stages with these
measured deviations from the reference hardware.
At 4188, the adapted software Fog01 mask mean is 0.92070
versus the archived hardware value 0.93854. Its skyline
RGBA delta is (+.04236,+.04561,+.01741,−.01715).
The viewer warmup `240,6a69a5b8` with the final native
constant wind gives (+.05120,+.05430,+.02110,−.02053).
Enabling it on the current day checkpoint increases
environment MAE 9.119→10.991 and low-pass MAE 6.421→8.818.
This arm remains an intermediate stage diagnostic.
The 4188 software readback at E12911 and E13867 compares
the four broad residual regions on depth within 2 cm.
In the upper-right rectangle x=[960,1056), y=[192,288),
7,201 of 9,216 pixels meet that threshold. The selected
viewer display HDR is brighter than the native display HDR
by (+.09183,+.11086,+.04706) linear RGB. The native interval
from Scene Compose to display adds (+.03015,+.03561,+.01189),
so the missing late haze cannot explain the sign of the
remaining residual. Use matched Pre-Shading and material
input readbacks before altering this region's lighting.
The independent Near Field Haze directional cube footprint
control `BOTW_NEAR_HAZE_CUBE_MIP16=1` changes the registered
night environment MAE from 6.03935 to 6.02964. Primary-road
linear RGB addition increases from
(.00781,.01393,.01166) to (.00919,.01598,.01459).
The incoming ReducedBuffer and post-draw alpha are bit-exact
across the two arms, with D32 unchanged. Keep the small
improvement as an opt-in stage diagnostic.
Using a perspective-interpolated vertex analyzer weight
instead of the per-fragment weight moves 6.03935→6.03957.
The primary-road RGB deltas change by less than .000004
per channel, with the same incoming attachment, alpha and
D32. Keep the current fragment evaluation in the checkpoint.

The 4188 cloud projector's recorded U/V translation gives
`--cloud-shadow-offset 0.2304761962890625,0.6817845458984375`
on the frozen viewer. The authored BC4 shadow map matches
all 11 native mips byte-for-byte. On 146 right-upper
Pre-Shading samples matching within 2 cm eye depth and
one normal-guide code, Shadow.R MAE falls from 17.185
to 1.288 codes. D32, the guide, and Fog RGB remain
bit-identical between Intel arms. Environment MAE falls
from 9.119 to 9.005, while the left-ground crop moves
from 9.713 to 9.723. The selected day profile uses the
recorded offset.

E11389's right-upper and right-lower Diffuse crops contain
468 and 1,420 exponent-31 packed words under Lavapipe.
The right-upper crop otherwise contains only zeros. Its
previous-frame stored layer 0 contains finite values at
nearly all affected positions. The score script withholds
Diffuse color deltas for those crops. The E12911 and E13867
HDR crops contain neither special nor all-black words
there. E11389's bound LightAnalyzer hemisphere texels 2 and 3
are finite and nonzero. At E12911, PS10 layer 0 contains
468 finite nonzero words and 1,836 zeros in the right-upper
crop, and 1,449 finite nonzero words in the right-lower
crop. Both have zero exponent-31 words. The transfer
report is `native-4188-lavapipe-ambient-input-crops.json`.
Use class and ownership to compare ambient inputs at the
two pass boundaries.

The 4188 pre-Expand comparison attributes 1,786 common
right-upper and 716 common right-lower native class-4
half samples to viewer forward class 5, with zeroed
viewer field RT0. Their D32 is within 2 cm. In the
actual E12911 Diffuse binding, layer 1 is zero across
both regions and layer 0 is zero at all far native
class-4 samples there. Foreground native class 4 has
nonzero layer 0. Replays and CPU model queries tie the
far receiver to `FldObj_CliffDeathMt_C_08` and
`FldObj_CliffDeathMt_D_10`. Use the precise masks
in `tarrey-4188-gbuffer-comparison.json` to compare
forward and native lighting contributions rather than
treating the blank viewer RT0 as a material color.

The Tarrey additive Furikake draws are E13483 and E11853
in the two adapted replays. Both sampled BC4 textures
match the authored eight-mip chains. The 96-by-96 shared
firebox records nine changed native HDR pixels by day
and two at night. The viewer draws 13/15 changes of at
least 0.1 linear RGB in that crop. Mean additive red is
0.078/0.007 native and 0.083/0.080 viewer. The registered
day and night A/B keeps D32 bit-identical and removing
the viewer draw reduces the firebox MAE from 13.90/15.52
to 13.44/14.46. The native draw is active in both frames,
so use the removal as attribution and investigate its
footprint and phase. See `tarrey-furikake-draw-comparison.json`.

For 4188 near-ground Fog RGB and Shadow.B, native PS112
requests explicit LOD 0 and its sampler clamps at mip 1.
All seven authored BC4 mips match the native captures.
Matched-ray CPU sampling estimates the mip 1 height noise
raises the sampled 4188 left-ground height by 14.15 m.
At fixed remaining haze terms it increases transmission
by 1.66 to 3.50 codes across tested strengths. The 146
right-upper matched samples have zero predicted height
fog at either mip. The Intel A/B loads the same six
authored smaller levels in both arms and changes only
the deferred surface H mip. Day/night environment MAE
moves from 9.005/6.039 to 8.830/5.995 with bit-identical
D32. The day near-left Shadow.B deficit moves from
6.579 to 3.090 codes, and the right-upper matched
Fog RGB is bit-identical. The selected pair uses mip 1.
Both native live PS112 UBOs also encode a 20 to 160 m
height interval. Evaluate that interval at fixed mip 1
and palette in a separate control.

At 12902, mirroring lowers environment MAE from 7.113 to 7.019
and the central facade from 10.198 to 10.007. The left facade
increases from 20.351 to 20.858. Both times retain the
verified paint layout, while the nighttime left lighting residual
remains. The new six-frame candidate uses these two renders,
the Hillside clear radial/turf and rain sampler controls, and
the Snow lighting pair. Full panels and scores are under
`six-frame-intel-registered-94b216f/sampler-continuation-comparison/`.

The Tarrey DrawStone fixture was recovered independently from
both structured captures. The 35 cells agree exactly in
position, block count and material inputs. The single clustered
prefix is at (3945, −1617), with five submitted blocks verified
byte-for-byte. All remaining cells use the default stream.
The transfer workspace contains `recover-tarrey-drawstone.py`
and the shared `tarrey-drawstone-cells.json`.
Adding those cells to the paired mirrored-albedo renders reduces
environment MAE from 9.609/7.019 to 9.529/6.913. In the foreground
x=[225,440), y=[604,720), MAE falls from 10.652/9.150 to
9.189/7.518. The central facade remains within 0.002 RGB8 codes
of its earlier regional MAE.
The independent placement audit confirms that a local lattice
coverage maximum bounds the measured counts, but also admits
all nearby unsubmitted cells. The baked profile carries
`density_type`. Its distinct `distribution_type` comes from
`geo_set_NNN/info` in the original `vege.bvege` and is absent
from the transfer. Keep the current fixed-camera fixture
explicit until the source selector and live culling are verified.

The Snow day writer's four 16×16 rectangles consume the
same L7/M1 source preserved in both captures. Source mip 1
and mip 2 were recovered with identical bytes across the pair.
CPU bilinear sampling from the four recorded transforms matches
initial B within one code over 1,024 pixels. The 0.30 blend
predicts zero changed B codes there. The native active-window
offsets and terrain atlas construction remain the next
independent height inputs to measure.

On clear Hillside, changing only the registered camera fog leaves
all D32 pixels bit-identical. Enabling it lowers the environment
MAE from 12.504 to 8.540 and raises the right-crown MAE from 11.622
to 13.220. In that crown, the full HDR readback increment is
(0.03332, 0.03756, 0.02559) on this Intel run. The corresponding
full-frame increment alone does not explain the remaining color
error. Keep fog enabled in the registered comparison.

The radial foliage normal control on the translucent maples
keeps D32 bit-identical in both frames. It reduces the clear crown
MAE from 13.220 to 12.487 and environment from 8.540 to 8.452.
The rain crown rises from 4.995 to 5.596 and its environment from
5.148 to 5.183. Keep the clear-only arm available and preserve the
rain stock normal as the holdout.
The Hillside DrawTurf offline fixture confirms 17 draws across
seven tiles and 3,903 blades per frame. The clear run keeps the
radial foliage control fixed. The registered turf lowers
environment MAE from 8.452 to 8.392 and the midground crop
x=[804,935), y=[450,640) from 10.413 to 9.496.
On rain the same fixture takes environment MAE from 5.148 to
5.176 and that crop from 9.688 to 9.759.
The measured rain wind, final Calc phase and LCG produce 5.131.
Adding native terrain sampler mode gives 5.110, with the left
ground crop x=[160,480), y=[360,640) improving from 5.543 to 5.495.
The clear frame's largest low-pass tiles straddle the native
right-side NPC. Excluding the rectangle x=[1150,1280),
y=[350,650) as a diagnostic gives environment MAE 7.409 over
625,100 pixels. The removed 24,700 environment pixels include
the NPC and surrounding terrain and have MAE 33.286.
The scored canonical mask remains at 649,800 pixels and 8.392.

The Hillside cliff audit distinguishes the native combined
2D material from the Snow terrain-array material. Matching
all indices locates A05, A06 and E14 in both main passes.
The near E14 Wall uses one DeathMt texture pair at two UV
transforms. The far A05/A06 red material uses a second AkkareMt
pair. The transfer bake's relevant primitives lack COLOR_0
and the dual-UV metadata. The baked DeathMt primary albedo
matches the native data at all 11 mips. Retain the native
secondary payloads as audit sources for an independently
baked material comparison.
The E14 fragment program is byte-identical to the documented
D10 dual-UV program. Its captured VS uniform applies
`(8u, 8v - 7)` to the secondary sample. Vertex alpha weights
the primary contribution to albedo, normal and gloss.
Both near LODs of transferred E14, D10
and D11 lack `COLOR_0` and `dual_uv_srt`; the corresponding
far stand-ins lack them as well. The general bake/runtime path
already exists and requires the authorized authored source
mesh and material to populate the missing channels.
The primary samplers for E14 and A05/A06 were checked
independently by index-matched draws. All three use repeat
U/V, clamp W, linear min/mag, nearest mip and no anisotropy.
The transfer workspace's `prepare-hillside-cliff-sampler-overlay.py`
sets those states while preserving the GLB vertex and index bytes.
The clear-frame overlay run keeps D32 bit-identical and
changes environment MAE from 8.39265 to 8.37255 against the
same-build control. The older and same-build controls differ
by 0.00482 RGB8 MAE and no pixel differs by two codes.
Among the
10,634 environment pixels that change by at least four RGB8
codes in a channel, MAE moves from 8.449 to 7.204. This group
is selected by treatment response and does not measure the
whole cliff. In the independent fixed rectangle
x=[802,938), y=[211,368), MAE moves from 7.011 to 6.855.
The rain holdout also keeps D32 identical. Its environment
MAE moves from 5.10979 to 5.08465 and the same far-ridge
crop moves from 6.331 to 6.185. The current six-frame report
uses the sampler overlay in both Hillside frames.
The decoded mip-0 scan over the transferred KTX2 archives
finds no matching AkkareMt secondary albedo or native packed
normal/gloss alias. The existing dual-UV bake recognizes one
texture pair reused at two coordinates. The distinct-map path
requires additional bindings and the original authored bake inputs.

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
