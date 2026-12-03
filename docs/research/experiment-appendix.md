# Experimental comparisons and rejected hypotheses

The [research index](README.md) tracks the current pipeline and the seven
research items. This appendix records the comparisons that changed those
conclusions. A replay that replaces captured inputs isolates a cause. A
fixed-camera renderer run tests whether that cause is reproduced independently.
Check the sample cohort and whether a comparison uses either form of control
before comparing error values.

The figures below are local study artifacts under `captures/research-figures/`.
The Git checkout carries this appendix, the capture identifiers and the
comparison code. Original captures and figure PNGs come from the local
evidence set and can be carried separately to another machine.

## A0. Pixel-difference heatmaps for registered images

A heatmap answers where two renders differ. The reference and candidate
should have the same camera pose, projection, viewport, resolution,
exposure and color encoding when those inputs are held fixed. Check the
original-size images before downsampling the comparison sheet. A small
camera or viewport offset lights up object outlines even when their
shading agrees.

For two presented RGB8 images, compute the signed difference
`candidate − reference` in a signed type. Average the absolute RGB
differences at each pixel to get a scalar error in 8-bit codes. The
Tarrey figure displays that scalar as `(clamp(4e), clamp(2e), 0)`,
with each channel clamped to 0–255. This palette makes small differences
visible. Large errors saturate, so use the same palette and gain when
comparing heatmaps. Use the original numeric differences for statistics.

```python
import numpy as np
from PIL import Image

def read_rgb(path):
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.int16)

reference = read_rgb("reference.png")
candidate = read_rgb("candidate.png")
if reference.shape != candidate.shape:
    raise ValueError("Compare images at the same resolution")
delta = candidate - reference
error = np.abs(delta).mean(axis=2)
heat = np.stack((4 * error, 2 * error, np.zeros_like(error)), axis=2)
Image.fromarray(np.clip(heat, 0, 255).astype(np.uint8)).save("difference.png")
print("RGB MAE (8-bit codes)", error.mean())
print("Signed RGB bias (8-bit codes)", delta.mean(axis=(0, 1)))
print("Pixel mean error P90 (8-bit codes)", np.percentile(error, 90))
```

Use the full image to find hotspots, then measure fixed rectangles or
masks with pixel counts. Select corresponding receivers for shader
comparisons by intersecting depth and material class masks. Exclude HUD,
moving characters, and disocclusions where the question is shading
agreement. Keep such differences visible in a whole-frame map when
the question is final appearance. For an A/B, reuse the same mask and
report the signed bias alongside MAE to distinguish darker and lighter
regions. Presented RGB8 error measures displayed differences in code
values. For pass-level HDR comparisons, decode each target to the same
linear color space and report errors in those linear units.

For a localized effect, rank fixed tiles by candidate-minus-control
MAE against the same reference. Report the worst tile with its origin,
extent and eligible pixel count. A small effect can regress locally
even when global MAE decreases. Lock animation phase, seeds and
simulation history. If identical rerenders diverge, quantify the
repeat-run error before judging a similarly sized A/B difference.
A count above a small code-value threshold describes the extent of an
image change. Perceptual acceptance still requires inspecting the scene.
If an effect alpha target is available, compare the coverage first
and compare effect color over common coverage.

For cubemaps, compare the same face basis and probe origin.
Reduce a higher-resolution face in linear RGB using solid-angle
weights. The texel-center weight is proportional to
`(1 + u² + v²)^(-3/2)`. For exact rectangular texel weights,
take the signed four-corner difference of
`atan2(u * v, sqrt(1 + u² + v²))`. Sum one face to check
`2π/3` steradians, and check that each coarse texel equals the
sum of its fine texels. The center approximation differs by
at most 0.0244% per texel at 64². For surface comparisons,
linearize the depth in both renders and reject ranges with
depth discontinuities. A mask made from reference depth
alone selects directions and can include different receivers
in the two renders. Matching depth still permits coincident
surfaces or material differences. Report the accepted sample
count and add normal or material agreement when available.

In Tarrey night 12902, the source image is top left, the viewer with
observed moisture is top right, and the absolute difference is bottom
left. HUD and player produce bright shapes. Among scene features, the
embers region has 48.56 RGB8 MAE and the lamp pool has 24.68, compared
with 8.38 in the open-sky rectangle. The lamp pool's signed RGB bias is
`(-30.45, -20.73, -13.44)`, which directs the next render-pass audit
toward missing or weaker local illumination. A heatmap locates the
effect. Pass readbacks and controlled input changes establish its cause.

[Local Tarrey comparison](../../captures/research-figures/tarrey-night-observed-moisture-heatmap.png) ·
[Fixed-camera inputs and A/B results](wiiu-fixed-camera-baselines.md#registered-presented-image-checkpoint)

### From a hotspot to a reproducible A/B

1. **Register the inputs.** Record the capture/frame and renderer commit,
   camera matrices, viewport and scissor, target format and mip, and
   animation time, RNG seed and temporal jitter when applicable. For
   pass-level readbacks verify row orientation, valid viewport and padding.
   Check registration against stable depth or geometry edges before
   attributing a thin outline in the heatmap to shading.
2. **Choose a fixed measurement region.** Save the ROI bounds or the
   mask-generation rule and the number of included pixels. Keep a
   whole-frame score alongside the ROI. If a change moves particles or
   geometry, measure error over the union of their coverage and use the
   intersection for a separate same-surface shading comparison.
3. **Change one input at a time.** Save stock output, a dropout with the
   pass or draw removed, and the isolated variant. For shader
   replacements, verify that a stock shader round trip and restoration
   reproduce the stock readback. Compare the signed A/B against the same
   reference, mask and encoding. Use the first differing pass readback
   to decide what to audit next.
4. **Test a holdout.** Keep an untouched region, frame or camera for
   validation when fitting parameters. Save the reference, candidate,
   fixed-scale heatmap and numerical report together with the command
   line. A single ROI improvement establishes the result for that
   comparison. Holdouts show how far it generalizes.

For example, the snow-night haze comparison measures the same
`[710,959) × [340,509)` rectangle in every variant. Matching wind and
ground projection drops the ROI MAE from 16.374 to 10.506 RGB8 codes.
Whole-frame MAE changes from 14.708 to 14.736 codes. Both numbers are
needed to interpret the change. [Snow-night inputs and results](wiiu-fixed-camera-baselines.md#matched-snow-night-particle-cohort-and-wind)

To isolate opacity inside a pass, replace the draw's source RGB with
white and keep its original source alpha, blend state and coverage.
For ordinary source-over blending over the same destination, recover
the effective accumulated alpha per channel as
`(white_readback - dropout) / (1 - dropout)`. Use a linear normalized
color space and exclude channels with a near-zero denominator. With
`SrcAlpha + One` additive RGB, the difference
`white_readback - dropout` gives the sum of source alphas in the
absence of clamping and up to target rounding.
An additional variant that bypasses only the soft-depth alpha factor
separates material opacity from depth fading if it keeps the same
fragment coverage. The rain experiment below applies this to
`FieldHaze_Plus`. [Soft-depth and material opacity A/B](#combined-rain-control-and-a-tighter-advection-test)

Under the same additive blend, replace source alpha with a small
constant to estimate the number of surviving fragments per pixel.
Repeat with the draw's shader discards bypassed to isolate the effect
of those discards. Fixed-function depth and stencil tests still apply.
Verify both variants use the original viewport and target format, and
check that the target has enough range for the accumulated count.
[Snow-night coverage A/B](wiiu-fixed-camera-baselines.md#matched-snow-night-haze-opacity)

### DrawCross forward overwrite

The 4188 right-path heatmap shows dark areas near the grass. Compare the
same pixel after Scene Compose and before the display transform. Here
the viewer starts slightly brighter than the original at a matched
receiver, then ends darker. Pixel History on the HDR attachment lists
successful writes between those two events. At E24108, blend is
disabled and the fragment shader matches the viewer's DrawCross
fallback. The selected depths agree before and after the draw.

The first A/B enabled live grass in the field G-buffer with
`--field-grass-gbuffer`. All three path crops stayed pixel-identical.
The fixture was already in the G-buffer. Inspecting its material
showed that Bevy scheduled its other draw in `AlphaMask3d`, outside
the existing guard for `Opaque3d`. Applying the guard at the second
phase removed the duplicate while keeping the same fixed-camera
inputs. Use the same workflow whenever HDR changes sign between
composite and display or when a later draw could replace a correct
intermediate. Depth alone cannot distinguish coincident writes.

[Local day/night A/B figure](../../captures/research-figures/tarrey-alphamask-ownership-ab.png) ·
[Fixed-camera inputs and results](wiiu-fixed-camera-baselines.md#forward-drawcross-overwrite-after-scene-compose)

For an indirect multi-draw, confirm apparent Pixel History writes
with direct texture readback at pass boundaries. On snow-night
133790, the history for `(1215,108)` shows an apparent later sky
draw that would increase HDR blue from 0.0974 to 0.2448. The direct
readback on both sides of the sky draw is 0.17737, and the display
input retains 0.17737. The pre/post atmosphere readback confirms
that the blue difference is already present with the shaded surface
and its fog. [Snowy-slope YFog A/B](wiiu-fixed-camera-baselines.md#paired-right-slope-yfog-control)

## A1. Shadow cascades and the depth interval

The first projection check assumed that the two outer cascades cover all
camera frustum corners from the nearest plane to each split's far plane.
Projecting the corners for all six Wii U fixed views showed that every
cascade covers its own disjoint interval. In three views the outer
projections leave four cumulative corners outside. In frame 12902 the
minimum cumulative V is −0.314 for the middle cascade and −0.279 for the
outer cascade. The disjoint intervals are the working model. The native
warp and caster margins are still open. Uncut LiSPSM reconstructions
had 1.22–11.30 m of residual W offset in four views.

[Projection evidence](wiiu-deferred-shading.md#cascade-projections-in-the-two-original-frames) ·
[`compare_cascade_crop.cjs`](../../tools/research/compare_cascade_crop.cjs)

## A2. AO and DrawCross depth

The early field controls isolated ambient environment color, CSM visibility
and depth-guided reconstruction. The [four-way replay comparison](../../captures/research-figures/causal-visibility-and-environment.png)
shows the capture baseline, zero environment sample, grayscale environment
sample and forced-visible CSM depth. The AO kernel subsequently matched to
within one 8-bit code for 113,307 samples when fed each renderer's own depth.
This shifted the investigation to the camera-depth writers.

The snow-day DrawCross A/B in frame 142924 then tested whether the foreground
error was driven by summary-map normals or height. Of 1,432 native
foreground pixels, the recorded-summary control overlapped 1,103. Using
baked normals and recorded height retained 1,110 pixels at 0.20 cm
depth MAE. Using recorded normals and baked height retained 107 at
34.99 cm. The coverage counts differ, so the depth MAEs also describe
different populations. Correcting the height is the promising direction.

[AO source isolation](wiiu-deferred-shading.md#ssao-depth-source-isolation) ·
[DrawCross summary texture A/B](wiiu-fixed-camera-baselines.md#recorded-summary-ab-for-snow-drawcross)

The visible snow summary updates cover the outer ring, while it is the
cached inner region that supplies the foreground cards. In the inner
64 m patch, a fitted atlas UV on layer 7/mip 1 predicts the held-out
height texels to 0.79 cm MAE. A separate B image from the baked height
tile gives 0.66 cm root-height MAE for 42 matching cards and 854 common
cutout-depth pixels, against 107 for the archived unshifted baked B.
The fitted phase, captured normals and tile selection are controls.
The atlas's generation and selection rules are the remaining dependencies.

[Snow DrawCross height comparison](../../captures/research-figures/snow-drawcross-height-source.png) ·
[Snow summary update and holdout evidence](wiiu-fixed-camera-baselines.md#snow-summary-partial-updates)

## A3. Indirect light and cubemap history

One working model was that the refreshed cubemap faces start from an empty
target. The pre-draw cubemap snapshots in frames 85917, 97433 and 100803
instead matched the preceding published raw contents for 18 selected
face/mip probes. The native update blends 20% new values with 80%
retained history on two faces across four mip levels. The
independent runtime publisher has nine mips and a Vulkan readback
control. First fill, recentering and seam behavior need separate
observations.

[Native live face updates](wiiu-deferred-shading.md#live-face-refresh-across-consecutive-wii-u-frames) ·
[`trace_cubemap_refresh_destination.py`](../../tools/research/trace_cubemap_refresh_destination.py)

### Isolating a blue ambient residual

After the snow-night height fog correction, separate the effective
ambient, environment reflection and fog contributions with shader
replacements on the same receivers. Check ownership with a tagged
output and preserve coverage and depth. At matched slope pixels,
the ambient term explains most of the remaining excess blue.
Hold surface inputs and reconstruction fixed while crossing
the directional cubemap and LightAnalyzer parameters. The local
figure shows the stronger effect of the cubemap substitution and
the regression from an analyzer-only swap.

Then hold the live raw cube constant and switch its filter.
The four-sample angular chain corrects part of the measured
residual. The first experiment kept FP16 staging and publication.
The next test held the directions fixed and changed only the storage
model. Comparison at the first reduction discriminates truncation
from round-to-nearest. Comparison at publication uses the actual
prior value and incoming mip for every readable subresource.
The runtime A/B shows where the resulting improvement is visible
in the final frame. The filter and full-frame images answer
different questions.
[Native inputs, directional filter and measured results](wiiu-fixed-camera-baselines.md#isolated-snow-night-ambient-residual) ·
[Local HDR and signed blue error figure](../../captures/research-figures/snow-night-ambient-source-controls.png) ·
[Native storage comparison](wiiu-deferred-shading.md#r11g11b10_float-storage-and-history) ·
[Local packed precision A/B and heatmaps](../../captures/research-figures/snow-day-night-packed-cube-history.png)

## A4. Hillside far fog and humidity

Clear frame 78333 initially pointed to authored YFog or scatter A. Swapping
the YFog terms in replay left a 20.09-code transmission error over 788
matched pixels beyond 120 m. Scatter A alone increased it to 21.15 codes.
Changing scatter B strength and shape lowered it to 1.56. The Wii U
`TempMgr → ENV_UpdateWeatherPalettes → SKY_SetAdhocFogParams` path
then supplied a reason for the difference. The exponent is bounded below
by 0.5 and receives the scaled humidity ratio.

An independent viewer run with an explicit recorded humidity input
lowered the far transmission MAE from 22.08 to 6.40 codes over a
separate common cohort of 733 pixels. That comparison changes the viewer's
live atmosphere input. The isolated replay changes individual shader
terms. Nearby ground haze and the original humidity history remain open.

[Clear/rain side by side](../../captures/research-figures/hillside-clear-rain.png) ·
[Clear humidity A/B](../../captures/research-figures/hillside-moisture.png) ·
[Far-fog controls and reproduction](wiiu-fixed-camera-baselines.md#hillside-clear-far-fog-control)

## A5. Wetness mips and grass coverage

Rain frame 85916 showed a mismatch that a single base-level noise image
could not explain. The native BC4 bank has seven mips. The first attempt
used the standard mip pointer for every level and increased wetness MAE
to 48.16 8-bit codes. The small levels come from the Tex2 image payload.
After assembling them from that payload, 1,365 small texels matched the
native readback and the fixture MAE fell to 27.26 codes.

Live blades and cards then moved wet-pixel coverage from 43,682 to 35,436
against 35,183 native wet pixels over the same 44,339-sample cohort.
Wetness intensity MAE rose from 27.73 to 30.34 codes and AO MAE from
21.07 to 27.32. Correct per-pixel placement and material inputs therefore
remain more informative than the overall count.

[Wrong mip assembly](../../captures/research-figures/wetness-wrong-mip.png) ·
[Corrected mip assembly](../../captures/research-figures/wetness-authored-mips.png) ·
[Live grass control](../../captures/research-figures/rain-live-grass.png) ·
[`validate_native_wetness_inputs.py`](../../tools/research/validate_native_wetness_inputs.py)

An early final-image A/B attributed the bright state to the original
quarter texture. Independent repeated screenshots with the same
executable and arguments produced both brightness states. The same
observation with air moisture held fixed reduces the quarter-texture
delta to 1.55 display codes MAE. Keep the initial images as evidence of
the confound rather than as an improvement over stock.
[Initial confounded A/B](../../captures/research-figures/rain-quarter-cover-final.png) ·
[Controlled rain cover comparison](wiiu-fixed-camera-baselines.md#sky-cover-impact-on-the-rain-final-image)

## A6. Material texture encoding and local-light occlusion

The terrain `MaterialCmb` BC1 resource carries normal slopes and gloss.
Frame 3830 uses the linear `BC1_UNORM` view. The viewer previously
applied the sRGB transfer through its image format. Correcting the GPU
format removed that conversion before investigating remaining gloss and
normal differences.

The Tarrey light audit illustrates a second distinction. Authored
radiance was recovered from game data, but an authored intensity of 13
covered more pixels than the effective intensity inferred for the fixed
capture (10.821503). Collision replay then explained a separate error in
the occlusion cubemap. Terrain and front-face Ground/GroundSmooth static
triangles produced 47 exact R8 values out of 54 for E12706. A two-sided
test caused the owner geometry to block all rays and matched only seven.
The seven remaining one-sided mismatches came from three authored
placements; all three have conditional Delete links in `I-3_Static.smubin`.
Applying those links in an in-memory diagnostic matched 54/54. Runtime
evaluation of the links and an independent match at a second light
remain open.

[Effective intensity control](../../captures/research-figures/tarrey-locator-matched-intensity.png) ·
[Authored intensity control](../../captures/research-figures/tarrey-locator-authored-intensity.png) ·
[LightPrePass evidence](wiiu-fixed-camera-baselines.md#lightprepass-two-layer-draw-in-frame-4188) ·
[`validate_terrain_collision_rays.py`](../../tools/research/validate_terrain_collision_rays.py)

### Albedo substitution in a matched surface cohort

Choose pixels that retain the same material class and similar
camera-axis depth in both states of the pair. A nearby low-error
patch gives a check on the locality of the edit. Replace only the
linear RGB decoded from the native sRGB attachment in the viewer
composition shader. Save the untouched capture, the replacement
and the restored state. A stock round-trip checks the shader
translation. Use the renderer's offscreen screenshot texture for
display measurements and the preceding HDR attachment for
lighting measurements. The host's present surface may show a
different image.
[RenderDoc replacement shader API](https://github.com/baldurk/renderdoc/blob/v1.x/renderdoc/api/replay/renderdoc_replay.h).

The [Tarrey example](wiiu-fixed-camera-baselines.md#tarrey-paired-class-4-albedo-substitution)
keeps 612 common pixels. The yellow box in the
[local figure](../../captures/research-figures/tarrey-paired-albedo-substitution.png)
marks the possible intervention area. The right-hand panels show
the absolute display difference from stock at 4× gain, revealing
the sparse common-pixel mask. This experiment identifies a
specific input difference for the next writer trace.

### Separate the depth and material writes

The [native Tarrey readback](../../captures/research-figures/tarrey-native-object-terrain-blend.png)
shows the previous object material, the fresh terrain material,
the stored mix and the fresh terrain weight. In this case the
albedo history initially highlighted a prior object. The depth
buffer showed there was also a later terrain write. Read the
attachment at successive draw prefixes to verify which draw
changes the values. Then instrument the shader to export the
blend inputs without changing the other attachments.
[Draws, weights and reconstruction](wiiu-fixed-camera-baselines.md#native-object-to-terrain-material-blending-in-tarrey).

### Emission masking in linear light

Trace the sRGB sampler formats and each source coordinate at the
writing draw before adjusting the emitted intensity. At Tarrey
12902 E1906 the two emissive sources are independently sampled in
linear light. A single-UV bake merged their encoded RGB values and
then read the result as linear, raising the output. Decoding both
inputs before multiplication improves the targeted window crop
from 11.717 to 8.531 RGB8 codes. The native DebugPixel table and
PS7 sampling-only A/B preserve the remaining secondary-UV and
parallax differences.

[Window crop before and after](../../captures/research-figures/tarrey-night-linear-emission.png) ·
[Shader and replay measurements](wiiu-fixed-camera-baselines.md#linear-light-emission-masks)

## A7. Precipitation warmup and low haze

The camera and world-clock freeze left `Time<Virtual>` stopped before
the precipitation accumulated. Thawing time produced visible rain and
snow. A separate control then warmed only the camera-attached emitters
using their maximum authored lifetimes with the camera and world clock
held fixed. Native uniform comparisons revealed that successive rain
draws reuse particle records with distinct wrap offsets. These tests
explain visibility at screenshot time. Ground impacts, low-haze
coverage and the outdoor trigger still need independent matches.

A second comparison addresses the rain low-haze layer. The viewer drew
100 live particles at the measured anchor, versus 102 native instances.
Whole-frame screenshots also differ elsewhere because each launches a
separate simulation. Reading the attachment immediately before and
after native E13504 showed changes to 66,144 pixels in a 640×368 HDR
allocation. The same direct readback around the viewer draw E22732 was
inconclusive: even a solid shader replacement that visibly wrote in
Pixel History gave identical immediate attachment reads. Pixel History
confirms that viewer fragments passed depth testing and blended small
amounts at sampled pixels. Native and viewer use different target grids.
Use per-fragment alpha and blend readbacks to localize the difference
before counting coverage on a common grid.

The first alpha A/B targeted the cloud program. Forcing its color and
soft-depth factors left all 12 passing fragments unchanged. The generic
combiner was active. Forcing its `color0.a` to 1 raised peak alpha from
0.03538 to 0.42482 across those same fragments. Forcing `color1.a` to
1 reduced the peak to 0.01685, and forcing generic soft depth to 1
left it unchanged. This isolates `color0.a` for further study. The
forced value is a diagnostic. The [offline cache match](wiiu-cemu-sessions.md#windows-vulkan-cache-cross-check)
now supplies a byte-verified native module for tracing the original
alpha program.

The byte-verified shader gives the native alpha calculation below.
`S#` denotes the interpolated `passParameterSem#`, `Tn` a sampled
PS texture, and `U[n]` a float reinterpretation of a remapped PS
constant. The perspective-divided coordinates come from `S3`.

```text
uvDepth = S3.xy / S3.w
z = S3.z / S3.w
separation = U[2].w * T4(uvDepth).x + U[2].x
             + U[2].z / (U[2].w * z - U[2].y)
alpha = S4.x * saturate(S0.w * S1.w * T0(S8.xy).a * T1(S8.zw).a)
             * saturate(separation / U[1].y)
pass if alpha > uf_alphaTestRef
```

This establishes the fragment calculation for the observed variant.
At (276,234) one native fragment reports `S0.w = 0.1768421`,
`S1.w = 2.10`, `S4.x = 0.7822162`, PS0/PS1 alpha
0.8272069/0.4459602 and saturated soft depth. The expression above
predicts 0.10716224 against the shader's 0.10716224. The static bank's
constant alpha1 key is 2.10. The alpha0 key interpolation between
0.8 at normalized age 0.23 and 1.0 at 0.42, multiplied by the
authored base alpha 0.2, explains 0.1768421 at age 62 of 200.

The visible population has a larger discrepancy than the draw
counts suggested. E13504 submits 102 instances, each with lifetime 200.
Its original vertex shader rejects ages outside `[0, life)`. The
uploaded tick is 1835 and the birth clocks are spaced by five ticks.
Only 40 of the 102 submitted instances are alive. The viewer probe
reports 100 uploaded particles after 200 unit steps. The independent
`--field-haze-warm-step 5` control uploads 40 particles, while
camera-attached rain remains at 460 in both runs. Direct buffer
inspection shows viewer ages 5–200, with age 200 rejected by the VS.
Native ages are 2–197 and all 40 pass the lifetime gate. The bright streak
in the native foreground still does not appear in the same crop.
Use the five-tick control to trace placement and contribution on
matched screen locations before adjusting the material.

The same native VS uses a separate illumination table branch. The
bound VS13 texture is 12×1 `R11G11B10_FLOAT`. It uses normalized
U `(8.5 + t) / 12` with `t = 1 − saturate(0.7 × (1 − screen_v)
+ 0.15)` on the projected vertex. At the fourth fragment sample
row (y = 218, 360-line viewport), this gives approximately
(0.69433, 0.76698, 0.49981), matching the shader output
(0.69424, 0.76699, 0.49986). The stock viewer mapped this program
to the sky texels 2 and 3, whose captured values are about
(0.145, 0.172, 0.088) and (0.162, 0.197, 0.070). This explains an
illumination input difference independent of alpha and coverage.

The viewer now routes this vertex program to its effect-light
approximation. In viewer E19781, forcing only the old sky-texture
route on the same draw changes mean shader RGB over 11 passing
fragments from (0.840, 0.999, 0.531) to (0.340, 0.450, 0.172).
Alpha is unchanged in that A/B. At the matched location (552,468)
visible haze is still weak because the viewer has one passing
fragment with alpha 0.000269. At (276,234) in the native half viewport,
two overlapping fragments have alpha 0.08247 and 0.10716. The lighting
correction and the alpha/placement residual can be tested independently.

The viewer fragment at (552,468) has `color0.a = 0.007353`,
`color1.a = 2.10`, the two texture alphas 0.52753 and 0.03308,
and saturated soft depth. Its color0 alpha matches the last
interval of the authored track at age 195. The native high-alpha
fragments at the corresponding location match ages 62 and 72.
The independent renderer is therefore showing a different particle
population at the same location even under comparable lighting.

To test the cause, transform the native Sem6 birth position using the
three recorded emitter matrix rows and compare its world Y with the
independent baked terrain height at world XZ. All 40 alive records
give 0.0531 m MAE and +0.0326 m mean bias against the baked height.
The authored emission type is a filled XZ circle with zero position
randomness. The independent emitter's 40 uploaded particles have
post-simulation local Y in [−3.50, 0.00] m, while the native birth
positions already span [−7.58, +2.08] m. The viewer probe now offers
`--field-haze-ground-projection` to project each birth onto the
baked terrain before simulation. The same-camera rain crop shows a
localized change along the slope. It still lacks the native bright
streak at the same screen location.

The Wii U shader-3 callback at `0x0387225c` confirms the behavior.
The emission routine calls its `+0x1c` table entry at `0x03b6f23c`.
The `0x40000` flag checks whether the birth position is rejected.
The `0x8000` branch uses a world-space RayCheck at `0x03872d60`
or `0x038730c0`. Its selected height replaces world Y before the
inverse emitter transform and a write back to the per-particle
buffer. Both arms add CSDP[14] for this shader, and the Haze
resource records 0.0. The once-per-birth baked terrain projection
approximates this path. The scene-dependent ray branch and collision
surfaces other than terrain remain outside that control.

For 85916, freeze the hillside pose and weather and add
`--field-haze-plus-probe 3186.03271484,306.03839111,-1651.18603516,-86.072`
with `--field-haze-warm-step 5 --field-haze-ground-projection`.
Compare `--field-haze-warm-time 200` and `197`. The new duration
control reproduces the original age phase without changing the batch
size. Use [`validate_field_haze_display.py`](../../tools/research/validate_field_haze_display.py)
to isolate the effect in each existing frame. It replaces the original
FieldHaze_Plus fragment module and, for the viewer, masks only the
effect's particle shader branch. Viewer GLSL round trips and all
restorations are byte-identical to the corresponding stock readbacks.
The stock viewer display readbacks also match the screenshots.
This method avoids random differences between independently started
rain simulations.

| 85916 effect-only measure | Wii U | Viewer 200 ticks | Viewer 197 ticks |
| --- | ---: | ---: | ---: |
| Ages accepted by the Vertex Shader | 40 | 39 | 40 |
| Mean absolute RGB delta in 700×180 foreground crop (display codes) | 6.493 | 0.207 | 0.229 |
| Crop pixels with any channel changing by ≥2 codes | 93,788 | 5,625 | 6,132 |
| Mesh bounds intersecting the crop before depth test | 11 | 7 | 7 |
| Mesh bounds intersecting the bright 10×9 region | 5 | 1 | 1 |
| Peak contribution in that region (display codes) | 56 | 1 | 1 |

The GPU buffer confirms that 197 ticks gives exactly ages 2–197 in
five-tick increments, matching the native shader's accepted ages.
The age correction has a small effect on the isolated rendered haze.
The projected bounds are based on vertices inside the clip depth
range, before any scene-depth test. The crop's median per-mesh clip W
is 9.72 m on Wii U and 12.95 m with the corrected viewer phase.
[Effect-only display comparison](../../captures/research-figures/hillside-haze-isolated-display.png)

Native E13504 writes additive RGB and preserves destination alpha in the
active 640×360 reduced-color buffer (640×368 allocation). E13569
copies the attachment to the sampled view and E13578 reconstructs it
into full-resolution R11G11B10 HDR. Its PS `b4a729584b6188ea` uses
the full and reduced normalized depth buffers to adjust the bilinear
sample position, then blends `C_reduced + A_reduced * C_scene`.
This is the same [ReducedBuffer composite](wiiu-sky-resources.md)
already identified for clouds.

Set `BOTW_FIELD_HAZE_REDUCED=1` for the 197-tick probe to route its
existing particle draw into that buffer. The Vulkan capture reports
640×360 RGBA16F at viewer E18788, RGB `SrcAlpha + One` and alpha
`Zero + One`. The depth test and soft range read the existing half
NLD. The fragment shader still uses the main view's PBR textures,
LightAnalyzer approximation and atmosphere. The ages and post-VS
mesh intersection counts are unchanged. The reduced and forward
outputs are byte-identical with the probe's fragments discarded.
With haze enabled, the reduced route gives 0.209 display codes MAE
and 6,105 pixels changing by at least two codes in the crop, versus
0.229 and 6,132 for the forward route. The hotspot remains at one
code in both, while the original reaches 56. The half-resolution
route is verified as a structural match and does not account for
the missing dense haze in this crop.
[Forward and reduced display contribution](../../captures/research-figures/hillside-haze-reduced-display.png)

The authored owner is `Player_GameRom` (CRC32 `0xa0fceb75`). The raw Wii U
v208 ELink property trigger selects root call 27, `FieldEnvEffect_Plus`,
when global `シーンタイプ` equals `オープンワールド`. This is separate
from the camera's `FieldEnvEffect`. The root checks ecosystem area,
Blood Moon, spores and indoor state before selecting climate and weather
leaves. Eleven leaves resolve to `GameResident/FieldHaze_Plus`
(the resident set at zero-based index 270).

All eleven use `Matrix=1`, `Root`, `RotateSource=0` and local
`(0, +5 m, z)`. The local horizontal-speed property `水平速度`
drives the linear curves. The `z` endpoints are `(-0.01, -1)` and
`(0.27, 15)`, emission rate is `(0.05, 0.5)` to `(0.27, 1)`, and
life scale is `(0.05, 1)` to `(0.27, 0.4)`. A fresh local ELink
bake verifies the root, trigger and eleven resolved resident leaves.

### Player ELink and fixed-step emission

Use an asset directory with the updated ELink bake and the registered
85916 hillside rain pose. Set `BOTW_FIELD_HAZE_REDUCED=1` and add:

```text
--player-haze-root 3185.60515,301.03839,-1651.15668,-86.072,0
--freeze-animation --warm-precipitation --field-haze-ground-projection
--field-haze-warm-step 1 --field-haze-warm-time 198
```

The input is a placement control. Its Root translation was inferred by
inverting the authored speed-zero offset from the observed emitter
origin. The runtime recovers the origin within 0.2 mm, with an emission
multiplier of 0.5 and a life multiplier of 1. At a speed input of 0.27,
the same Root gives the expected local `z=15`, emission of 1 and life of
0.4. At 09:00 clear weather, the same explicit Root does not activate the
haze. The free camera has no player-controller source for these inputs.

E1035 (tunic), E969 (arm), E1022 (boots) and E1128 (cap) match the
`Armor_005` BFRES index counts. The four draws bind VS blocks 1, 2 and 8.
Block 2 has world-space skinned transforms. The first three body draws
share its first transform, with translation (3185.5054, 300.9810,
−1651.1515). The head draw differs. BFRES declares the identity-bound
Root as bone 0 and omits it from these smooth palettes. These transforms
cross-check the general placement and cannot identify the exact Root or
its previous motion.

For speed zero, the warmup step changes the result even at the same
197-tick clock. A five-tick step produces 13 live particles with
15-tick age spacing, and a unit step produces 40 with five-tick
spacing. Advancing the unit-step run to 198 yields all 40 native ages
(2–197). This is consistent with one emission attempt per calculation
and fractional carry in the existing simulator. It reproduces the
measured age histogram without forcing the emission multiplier to 1.

For the crop `x=[300,1000), y=[420,600)`, the dropout changes below
use absolute display RGB codes. Coverage uses the maximum channel
delta per pixel with a threshold of two codes. IoU compares the
thresholded coverage to the original. Signed-delta MAE compares each
viewer stock-minus-dropout RGB directly to the native delta.

| 85916 haze route | Crop MAE | Covered pixels | Coverage IoU | Signed-delta MAE vs native | Hotspot peak |
|---|---:|---:|---:|---:|---:|
| Wii U | 6.493 | 93,788 | 1.000 | 0.000 | 56 |
| Manual reduced control, 5-tick steps | 0.209 | 6,105 | 0.038 | 6.460 | 1 |
| Player ELink, 5-tick steps | 0.000 | 0 | 0.000 | 6.493 | 0 |
| Player ELink, 1-tick steps | 5.939 | 78,705 | 0.475 | 8.744 | 2 |

The native and 198-tick runs respectively project 5 and 2 mesh
bounds across the hotspot. The recovered average haze strength
coexists with a larger signed error because the stronger viewer
patterns land in different pixels. The remaining targets are birth
placement and particle random state, then final-frame acceptance.
[Player ELink cadence and display dropout](../../captures/research-figures/hillside-haze-player-cadence.png)

### Matching the particle RNG before comparing advection

At E13504, Sem6 is birth position and lifetime, Sem7 is initial
velocity and birth tick, Sem10 is the four consecutive emitter LCG
output floats, Sem11 is scale, and Sem0–2 are the birth SRT.
Decode these CPU writes as big-endian. Sem3–4 hold stream-out position
and velocity as little-endian float32 in the translated capture.
Native initial velocity is zero across the live cohort. The current
position is displaced from birth by a median 4.81 m in XZ and up
to 10.90 m. Final position differences can therefore remain after
birth placement and age match.

Both native and viewer store the LCG conversion as
`float32(state / 2^32)`. Enumerate states that can round to the
first component and retain those whose next three states round to
the remaining components. On both 40-particle cohorts, every
particle identifies a unique state and all 39 adjacent births
advance by exactly 14 states. The oldest native live particle's
state is `0x30de027b`; the viewer's is `0xeb849fee`. The first
state refers to Sem10.x, after the calls used to generate the
particle, so it cannot be substituted directly for the emitter seed.

For the native cohort, reverse the LCG using
`prev = (state - 0x3039) * 0xeeb9eb65 mod 2^32`. The states six
and five calls before Sem10.x give the disk's angle and radius
randoms. With a full sweep and the authored 15 m radius,
`(sin(2πu−π), cos(2πu−π)) * 15√v` matches all 40 native birth
XZ offsets within 0.97 mm. The random three calls before Sem10.x
also reproduces scale X via `4.6 * (1 − 0.4r)` within 5e−7.
This gives a checkpoint for reproducing the cohort in the independent
simulator without importing the original particle vertices. Compare
the seeded birth distribution first, then trace the FCSF motion and
terrain interaction from matched starting positions.

Set `BOTW_FIELD_HAZE_LCG_SEED=1c6f2568` with the 198-tick player
control above. This rewinds the oldest native live state by the 15
calls the viewer makes before its first random vector. The setting
changes the first emitter's LCG only and applies to frozen haze
warmup. Generate two reports with
`BOTW_FIELD_HAZE_PARTICLES=1` in the dropout tool, then run
[`compare_field_haze_particles.py`](../../tools/research/compare_field_haze_particles.py)
with the native and viewer report paths. It reads local runtime
buffers and compares the age-matched cohorts.

| 85916 control | Matched RNG states | Max scale error | Mean current XZ error | Coverage IoU | Hotspot peak |
|---|---:|---:|---:|---:|---:|
| Viewer default particle seed | 0/40 | 1.738 | 14.01 m | 0.475 | 2 |
| Viewer matched particle seed | 40/40 | 0 | 4.90 m | 0.508 | 9 |

The seeded control generates the same 40 random vectors and scales
from the authored emitter. Its current XZ error nearly equals the
native birth-to-current displacement, 4.8985 m on average. The
viewer particle XZ positions track the native birth positions
instead of their advected positions. The remaining signed dropout
error is 8.189 display codes in the crop. Trace the stream-out wind
input and warmup before altering the shading.

The 85916 stream-out draw at E12526 uses point topology and 102
instances. Its emitter tick (1835), SRT and per-instance attribute
layout match E13504. The translated VS SPIR-V starts with SHA-256
`b3559536d27a8e55`; the original program is GameResident VS 956
(`12a043b6effc` SHA-1 prefix). The SPIR-V wind branch reads
`uf_remappedVS[27].xz` as world direction
`(0.98472655, 0.17410791)`, 27.w as open wind speed
`1.51217198`, and 28.z as sheltered speed `1.66771424`.
`FCSF=0x2f` selects the sheltered branch. The corresponding
positional coefficient is 0.25, the velocity coefficient is zero
and the age ramp spans 16 ticks. These inputs describe the current
simulation step. The age-dependent position residual contains
the preceding wind history as well.

### Wind warmup and the remaining light contribution

Keep the exact 40-particle age and RNG cohort. Supply the captured
endpoint with `BOTW_FIELD_HAZE_WARM_WIND=1.51217198,1.66771424,0.98472655,0.17410791`.
The control takes mapped open and sheltered speeds followed by world
direction XZ. It applies during the selected haze emitter's warmup.
An additional diagnostic uses the least-squares constant wind
`1.51217198,2.537589,0.999932,0.011660`.

| 85916 control | Mean XZ error | Mean Y error | Crop RGB influence | Coverage IoU | Hotspot peak | Whole-frame RGB MAE |
|---|---:|---:|---:|---:|---:|---:|
| Native effect influence | — | — | 6.493 | 1.000 | 56 | — |
| Matched cohort, no warm wind | 4.898 m | 1.358 m | 5.044 | 0.508 | 9 | 9.575 |
| Captured endpoint constant | 3.174 m | 1.115 m | 7.795 | 0.668 | 25 | 9.622 |
| Equivalent historical constant | 0.327 m | 0.644 m | 15.602 | 0.780 | 59 | 9.402 |

Crop influence is the mean absolute display RGB delta versus the
same replay with haze discarded. Whole-frame MAE compares stock
display RGB with the original presented screenshot, including
HUD and actors. The three viewer frames all give approximately
9.179 codes with haze discarded. More accurate motion recovers
the hotspot but the effect is now too strong across the crop.
[Wind warmup A/B](../../captures/research-figures/hillside-haze-wind-controls.png)

For offline wind estimation, the local XZ offset is accumulated
from the world increment `β = 0.125*s*min((s/8)^1.5,1)*direction`
at each tick. Each increment is rotated into the birth basis and
weighted by `(1−0.05*Random.x) / |SRT column Y|` and by the 16-tick
age ramp. Holding the endpoint wind over the lifetime predicts a
3.156 m error and predicts the youngest native particle's motion
within about 22 µm. Fitting two or three constant segments to
alternating particle ages and testing on the other ages gives
0.070–0.074 m and 0.0116–0.0121 m planar error, respectively. On
all samples the three fitted breakpoints measured backwards from
capture are 0, 29 and 139 ticks. The world-X-relative direction
angles are +6.62°, approximately zero and approximately zero,
with equivalent sheltered speeds 1.845, 2.716 and 2.535. These
parameters summarize one capture's history.

`BOTW_FIELD_HAZE_HDR=1` saves the RGBA16F stock and dropout draws.
In matching half-resolution crop `[150,500) × [210,300)`, average
linear RGB contribution is (0.01421, 0.01632, 0.01035) in native
E13504 and (0.03322, 0.03866, 0.02118) with equivalent viewer wind.
The alpha attachment is unchanged in both replays. The brightness
excess is therefore present before upsampling and tone mapping. At
half-pixel (276,234), however, mean linear RGB contribution is 0.1685
native and 0.1524 viewer. A global light scale would also dim a
location whose magnitude is already close.

`BOTW_FIELD_HAZE_ALPHA=1` also replays with an instrumented fragment
shader that preserves alpha, discard and depth, and outputs white
RGB for the haze draw. With `SrcAlpha + One` blending, subtracting
the dropout attachment gives the accumulated fragment alpha. The
compiled GLSL round trip is pixel-identical in both replays. Mean
sum alpha in the crop is 0.01538 (native) versus 0.03936 (viewer).
For the 12,169 pixels where both summed alphas exceed 0.01, the
viewer-to-native ratio of effective RGB per unit alpha is
(0.918, 0.932, 0.802) by RGB. The haze is too extensive and opaque
even though its RGB per unit alpha is lower.

| Half pixel | Native and viewer sum alpha | Native and viewer mean linear RGB contribution |
|---|---|---|
| (276,234) | 0.18982 / 0.19946 | 0.16850 / 0.15245 |
| (296,236) | 0.00002 / 0.17603 | 0.00002 / 0.13471 |
| (405,245) | 0.00821 / 0.13928 | 0.00729 / 0.11373 |
| (357,229) | 0.09534 / 0.03799 | 0.08460 / 0.02896 |

The native localized haze PS302 uses analyzer light plus the PS10
cubemap, with no fog color lerp in this pass. The viewer now
multiplies by primitive vertex RGB, applies the weather shadow ratio,
and scales the cube lobe by `1−0.8·fract(stream_out_position.w)`.
It uses the live viewer cubemap at LOD 0. The CPU stream-out shadow
fraction is still an approximation: 33 of 40 native fractions are
zero, versus approximately 0.999 for all 40 in this viewer control.
The Vulkan A/B shows unchanged summed alpha and only a small
half-HDR RGB MAE change (0.02176 to 0.02155).

Two native UV operations still absent in the generic viewer path
can move alpha spatially. UV1 rotates the centered primitive UV
by `−2π·Random.x` before applying the 1.1 scale. UV0 uses different
random components for U and V and adds the emitter's wind-history
translation. At E13504 that translation is (+1.45174, +2.79847)
before wrapping. `cus2[0x008/0x00C]` accumulates crosswind and
away-wind over the emitter lifetime with the `0.05·step` update.
See [custom block 2](eft-custom-blocks.md#5-cus2-0x020-bytes-f).
The 198-tick age match does not reconstruct that longer UV history.

A second independent alpha-placement discrepancy is vertical
motion. With the matched wind, current Y differs by 0.644 m
on average. From each native birth Y, integrating
`y += v; v = 0.97*v − 0.0006` for `age+1` ticks predicts a
2.2 µm median absolute native Y error. Only 7 native particles
deviate by more than 0.15 m, versus 26 in the viewer. This suggests
the viewer's height-field approximation is activating its per-step
collision more often. Birth projection and the stream-out collision
test should be controlled independently.

### Particle UV and the clear-weather holdout

The byte-verified E13504 vertex program exports UV0 with
per-axis `Random.xy`, and exports UV1 as a centered rotation of
primitive UV. On the 640 live native vertices, the decoded UV0
centers agree within 2.03e−7. The UV1 rotation agrees within
8.67e−7 across 1,280 scalar components. The reserved and custom
banks map the UV0 wind increment to
`static[0x2c4] · CSDP[0x02c] · cus2[0x008/0x00c]`, with the
additional V multiplier `CSDP[0x03c]`. The renderer integrates the
raw smoothed WindMgr speed projected onto camera-right XZ while
the set runs. The frozen baseline can supply the measured final
cus2 state using
`BOTW_FIELD_HAZE_UV_WIND=-207.39111328125,-399.78192138671875`.
Without that override, frozen warmup starts from zero UV phase.

The 85916 Vulkan A/B uses identical particle states and the
equivalent historical wind from the prior positional test.

| Shader control | Mean accumulated alpha | Alpha MAE vs native | Alpha MAE on depth-matched pixels |
|---|---:|---:|---:|
| Native | 0.01538 | — | — |
| Localized RGB, generic UV | 0.03936 | 0.02858 | 0.01927 |
| Native UV math, zero wind phase | 0.04449 | 0.03252 | 0.02466 |
| Native UV math, measured wind phase | 0.04931 | 0.03664 | 0.02719 |

The common depth cohort contains 5,832 pixels where the two bound
R32 NLD inputs differ by less than 5 cm. At half-pixel (296,236)
the receiver depth is approximately 9.54 m nearer in the original.
That mismatch can strongly affect local visibility, but the
residual grows even on the common depth cohort. The modeled UV
operations improve some points, including (357,229), and do not
resolve the aggregate excess. Use the already-matched particle
cohort to isolate the vertical collision gate and test alpha on
common fragments before considering any opacity adjustment.
[Display and accumulated alpha A/B](../../captures/research-figures/hillside-haze-alpha-controls.png)

The 78333 clear frame contains an independent native holdout.
E15763 submits 102 instances of the same 66-index mesh to
ReducedBuffer. The VS bytes and the 19,224-byte PS SHA-256 match
rain E13504. It has 40 live ages
3–198 in five-tick steps and the same newest emitter anchor.
The oldest live LCG state is `0x34cb9f02` and all 39 adjacent
births are separated by 14 LCG advances. This predicts a viewer
seed of `0x8c8e4823` at a 199-tick unit-step warmup. The clear
viewer control spawned and warmed 40 particles, and saved a
screenshot and Vulkan capture. Replay did not return its
particle buffer report. The later CPU verification is recorded below.
The isolated native mean crop alpha is 0.00375. The original
clear-vs-rain haze difference can now be validated with the same
tool by setting `BOTW_FIELD_HAZE_NATIVE_EVENT=15763` for 78333.

The frozen rain controls verify both zero and explicitly imported
cus2 states. A separate live capture was saved with no phase
override, but its replay did not yield a buffer report. Live cus2
accumulation is implemented and still needs runtime readback.

### Particle collision in camera depth

Native stream-out draw E12526 binds the 1280×720 D32 scene at VS6.
Its gate is `0 < particle_view_depth − surface_view_depth < 1 m`.
In this projection both depths come from
`25000 / (25000 − 24999 · d)`, where `d` is the corresponding
hardware depth. The shader gathers nearby depth after the gate
to estimate the normal. FieldHaze_Plus uses FCSF flags `0x2f`,
which select the Y-only response. At a hit the simulation adds
`0.01·normal.y` to Y position and `0.0005·normal.y` to Y velocity.
The view-axis gap controls eligibility.

The existing viewer approximates the gate with the vertical
difference between terrain and particle. With the seeded rain
UV and wind control above, set `BOTW_FIELD_HAZE_WARM_COLLISION=off`
to disable the per-step response or `view-ray` to check a
one-metre camera-depth segment in the viewer terrain and sample
its normal at the hit. The terrain ray shares the same birth
projection. It does not include earlier screen occluders, props,
or the native depth gather. Both switches are scoped to frozen
haze warmup.

`BOTW_FIELD_HAZE_WARM_REPORT=<path.json>` writes the live particle
records directly after CPU warmup using the comparison tool's
schema. Use it with `compare_field_haze_particles.py` against a
native report. This checks positions and seeds when RenderDoc
cannot replay that viewer capture. Screenshots from the same run
still need comparison for the final image.

The report is written after the frozen draw updates the emitter
clock. Reading immediately after warmup gives frame 197 rather
than the frame 198 published by the draw. The earlier and later
reports have identical positions. The adjusted CPU report matches
all fields of the 40 saved GPU particle records exactly.

The three 85916 runs share the same 40 RNG states, birth conditions,
historical-equivalent wind, UV phase and 0.327 m mean XZ error.
Final RGB MAE uses the original presented PNG. The depth-matched
crop retains the 5,832 half pixels with at most 5 cm depth error
and scores their four corresponding full-resolution pixels.

| Per-step collision | Mean Y error | Whole RGB MAE | Crop RGB MAE | Depth-matched crop RGB MAE |
|---|---:|---:|---:|---:|
| Vertical heightfield | 0.644 m | 9.568 | 16.165 | 12.499 |
| Off | 0.117 m | 8.860 | 10.782 | 9.503 |
| Terrain view-ray segment | 0.339 m | 9.567 | 16.162 | 12.498 |

Disabling collision is a causal control for the visual error.
The terrain view ray lowers the position error without materially
improving this image. The paired reference still calls for
screen-depth semantics, including camera visibility and the
closest opaque surface. [Collision A/B](../../captures/research-figures/hillside-haze-collision-controls.png)

The 78333 clear CPU report verifies that `0x8c8e4823` and a
199-tick unit-step warmup match all 40 original age and RNG records.
Without a clear-weather wind or collision calibration its mean
position errors are still 1.376 m in XZ and 1.321 m in Y.
This checks the cross-weather particle cohort.

#### Replay against the closest rasterized surface

[`compare_field_haze_depth_collision.py`](../../tools/research/compare_field_haze_depth_collision.py)
uses the same 40 independently generated collision-off positions,
the E12526 camera projection and the equivalent wind above. It
inverts the known wind and gravity displacement to recover each
viewer birth, then reintegrates with four depth controls. The
inputs are the native particle report, the viewer collision-off
warmup report, the raw E12526 vertex uniform block, the raw VS6
1280×720 D32, the viewer 640×360 linear NLD, and the viewer
stage snapshot containing the full reverse-Z D32. The snapshot
with live grass can replace the last input for a coverage control.

| Frozen depth input | Particles hitting | Total hit steps | Mean Y error |
|---|---:|---:|---:|
| Collision off | 0 | 0 | 0.117 m |
| Original E12526 VS6 D32 | 11 | 288 | 0.080 m |
| Viewer half-resolution NLD | 12 | 335 | 0.129 m |
| Viewer full-resolution D32 | 14 | 356 | 0.170 m |
| Viewer full-resolution D32 with live-grass depth | 14 | 353 | 0.147 m |

The model uses a frozen depth map for the entire history and
reconstructs a normal from depth differences. The controls isolate
depth provenance with the same gate. Finer viewer sampling alone
does not reproduce the original collision result. The shared
scene-depth coverage differences should be addressed before
enabling this gate in live simulation.

#### Combined rain control and a tighter advection test

At the 85916 pose, combine the measured `--air-moisture 50.63931`,
the near-rain seed, endpoint wind and turn controls, and the
198-tick `FieldHaze_Plus` ReducedBuffer control with the measured UV
phase and `BOTW_FIELD_HAZE_WARM_COLLISION=off`. Use the player ELink
asset bake and warmup recipe above. Full presented RGB MAE falls
from 9.1627 on stock to 8.6689 UNORM8 codes in this combined run.
Over the lateral foreground crop `[80,530) × [480,660)` the
MAE falls from 7.2854 to 6.7561. The stock and combined screenshots
are local outputs. RenderDoc replay of this combined capture did
not produce an alpha report, so the image A/B alone does not
attribute the gain to a particular effect.

Keep those settings and replace the haze's constant warmup wind
with three piecewise constant intervals. Set
`BOTW_FIELD_HAZE_WARM_WIND_HISTORY` to the following single line,
using a unit-tick warmup. Each entry is
`ticks_before_capture:open,sheltered,x,z`:

```text
0:1.51217198,1.905541637,0.994192401,0.107617238;29:1.51217198,2.716800286,0.999999975,-0.000223369;139:1.51217198,2.529755113,0.999999978,0.000211249
```

The fit subtracts the constant-wind displacement from the
independent collision-off positions, then fits the native minus
viewer residual from the derived births. For each particle and
interval, sum `min(age/16, 1)` over that interval's covered ticks,
rotate the wind into the local birth basis and weight by
`(1 - 0.05*Random.x) / length(birth_basis.y)`. Fit each interval's
two horizontal increments by least squares. Fit on alternating
ages and score the other half. The two holdouts give 10.34 and
10.89 mm mean XZ error under this fixed interval schedule.

The independent runtime confirms 40 exact RNG matches, and all
ages stay aligned. Mean horizontal position error drops from
0.32659 m to 0.01066 m. Mean Y error stays at 0.11707 m. Presented
RGB MAE changes only from 8.6689 to 8.6900. Keep this fit as a
motion isolation tool. It gives the renderer independent particle
positions for studying residual texture alpha and scene-depth
coverage. It is not an observation of the original WindMgr's full
history. [Local step-wind control](../../captures/research-figures/hillside-rain-segmented-ab.png)

The E13504 fragment module was retrieved offline from the Cemu
cache using its byte-verified SHA-256. The draw bindings give
`soft_range = 3 m` and the following coverage expression. Names
`SemN` are vertex outputs. `a0` and `a1` are texture opacity
samples at the separate UVs:

```text
sceneZ = 1 + 24999 * sample(halfNLD, Sem3.xy / Sem3.w)
particleZ = 25000 / (25000 - 24999 * Sem3.z / Sem3.w)
alpha = Sem4.x * saturate(Sem1.w * Sem0.w * a0 * a1)
        * saturate((sceneZ - particleZ) / 3)
```

Compare those two alpha factors independently using common
fragments. The surface depth here is the ReducedBuffer half
NLD. The FCSF collision pass above reads a separate full
camera-depth buffer.

The native alpha-only replay preserves the original fragment
discard and writes white RGB. The second variant removes the
soft factor from the exported alpha after that same discard.
Use [the alpha decomposition tool](../../tools/research/validate_haze_soft_alpha.py)
with the disassembled, byte-verified `field-haze-ps302.glsl`.
Subtracting the haze dropout from each variant measures the
two accumulated alpha fields under the unchanged blend state.
The color target is 640×368 RGBA16F, including eight padding
rows beyond the 640×360 view. The depth input is 640×360.
The unmodified GLSL round trip and restored output match
byte for byte. The full-alpha image also matches the earlier
E13504 export byte for byte.

In the main crop, full summed alpha averages 0.015376.
Removing the soft factor on the same fragments raises it
to 0.020671. The fade therefore removes 25.62% of their alpha.
Among 18,119 pixels above 0.005 summed alpha, 8,513 lose
more than 5%. At half pixel (276,234) the value stays 0.18982.
At (405,245) it rises from 0.00821 to 0.00845. Thus the
recovered depth fade varies strongly across the effect. The
weighted alpha estimates retain FP16 accumulation rounding.
[Native alpha decomposition](../../captures/research-figures/hillside-native-haze-soft-alpha.png)

The short replay of independent E18788 recovers the same two
fields for the combined control with constant wind and collision
off. Its unmodified GLSL round trip and restoration also match
byte for byte. This experiment uses the same viewport crop as
the original. On 7,645 shared pixels with both accumulated
alphas above 0.005, MAE is 0.01509 with the depth fade and
0.01667 with both fades removed. The removal yields 0.02067
mean alpha for the original and 0.01640 for the viewer. The
viewer fade removes 36.68% of the viewer's same-fragment
alpha, compared with 25.62% for the original.
[Native and independent alpha decomposition](../../captures/research-figures/hillside-haze-alpha-factor-ab.png)

Repeat the decomposition with the three fitted wind intervals.
It gives 0.008085 mean full alpha, 0.014108 before the depth
fade and 42.69% removal. Full and depthless alpha MAE on the
7,237 shared active pixels are 0.01893 and 0.01788. Better
horizontal motion does not improve either field here. The
remaining mismatch includes the depth-independent footprint
and the depth factor. [Segmented-wind alpha decomposition](../../captures/research-figures/hillside-haze-alpha-factor-segmented.png)

A separate offline control compares all four half-resolution
decimation corners from the viewer's full D32 against the
native NLD bound at E13504. On 31,500 crop samples, the
current upper-left corner gives the most matches within 5 cm
(7,070 versus 5,797–6,197 for the other corners). Viewer
depth lies over 3 m behind native at 4,578 pixels, versus
4,406–4,730 for all four corner and min/max controls.
At half pixel (296,236), all controls leave a 9.44–9.56 m
gap. Check the underlying depth writers before changing the
half-resolution reduction.

The native NLD reaches E13504 through E11490's copy from
producer E11481. The full-resolution pixel (592,472) ends
at 4.76226 m in D32, which agrees with the half-resolution
NLD read to within 0.002 mm. PixelHistory identifies its
last writer as E1111, primitive 876 in a 4,476-index draw.
It is class 10, on the foreground character in the original
presented image. The class-4 probe (810,490) reproduces
12.84317 m but yields no PixelHistory entries in this replay.

Cross-check the full crop against the native class readback.
Of the 4,578 pixels with viewer depth more than 3 m behind
native, 4,093 are in classes 8/10/12/14 selected by native
`preshading_shadow_chara`. Class 4 accounts for 460 of
the mismatches over 25,992 samples. These are diagnostic
cohorts. The whole-image checkpoint still uses the full frame.
In the same class-4 cohort, the three-interval viewer's mean
alpha is 0.00629 versus 0.01798 native, and the depthless
values are 0.01135 versus 0.02236. This isolates a substantial
field alpha deficit even without the character-class depth
outliers. Compare native and viewer vertex varyings before
changing the soft-depth factor.

#### Per-particle opacity and camera offset

Extract E13504 and the three-interval viewer's post-VS
vertices. Pair 40 meshes by their UV1 rotation. Across all
640 paired vertices, UV0 and UV1 component errors are each
below 4.77e−7. Color0 Alpha differs by at most 7.45e−9 and
Color1 Alpha is exact. The unmodified viewer still differs
by 0.17449 MAE in the emitter alpha factor across 320
matched vertices in front of both cameras.

The native vertex program offsets the particle center
toward the camera before projecting it or applying the
distance fade. It also evaluates a per-particle oscillator.
The archived static input offsets are verified against the
native shader's 284 uniform uses and the authored blocks:

```text
center += normalize(eye - center) * animatedSizeX * Static[0xd8]
phase = Random.x * Static[0xf0] + (age + Static[0xf8]) / Static[0xe8]
osc = 1 - Static[0xe0] * (0.5 + 0.5 * cos(2*pi*phase))
fade = saturate((centerZ - 3) / 2) * (1 - saturate((centerZ - 10) / 10))
Sem4.x = emitterAlpha * fade * osc
```

In this capture the offset is 0.25, the oscillator depth is
0.3, its period is 80 ticks, the random multiplier is 1
and the age offset is 0. The view-depth ranges in the
static block are `(3,5)` and `(10,20)` m. Expanded vertex
depth still feeds the per-fragment soft fade.

The scoped vertex shader now uses the authored shift and
oscillator with the center-depth fade. A fresh independent
Vulkan capture uses the same 40 particles and three wind
intervals. Both alpha comparisons below use the same class-4
mask from the original. Vertex errors use paired vertices
in front of both views.

| 85916 measurement | Before | After |
| --- | ---: | ---: |
| Expanded vertex view-depth MAE, m | 0.69159 | 0.03018 |
| Emitter alpha factor MAE | 0.17449 | 0.00684 |
| Class-4 accumulated alpha MAE | 0.01182 | 0.00817 |
| Class-4 pixels with alpha above 0.005 in both views | 6,471 | 13,165 |
| Class-4 mean accumulated alpha (native 0.01798) | 0.00629 | 0.01716 |
| Full presented RGB MAE, UNORM8 codes | 8.690 | 8.410 |

Color and UV errors remain at their earlier values. The
class-4 mean before the soft factor is 0.02320, versus
0.02236 native. The full crop gains alpha on character-class
pixels where the viewer lacks the foreground occluder. The
full-crop alpha MAE changes from 0.01246 to 0.01347.
Screen captures also have a small distant-image delta
outside the effect. Use the vertex and reduced-buffer
measurements for attribution.
[Presented image comparison](../../captures/research-figures/hillside-rain-eye-offset-ab.png) ·
[Alpha decomposition](../../captures/research-figures/hillside-haze-alpha-factor-eye-offset.png)

The independent 78333 clear holdout keeps the 199-tick
warmup and clear seed `0x8c8e4823`, with its default wind
and collision. It still matches all 40 native ages and RNG
states, with 1.376 m mean planar error and 1.321 m mean
vertical error. Its prior and revised screenshots score
12.594 and 12.601 UNORM8 RGB MAE. The upper sky band is
pixel-identical between the two independent renders.
The rain-frame visibility gain does not close the clear
condition's broader terrain and foreground mismatch.
[Clear holdout](../../captures/research-figures/hillside-clear-haze-holdout-ab.png)

[Cold and warmed fixed-camera comparison](../../captures/research-figures/precipitation-warmup.png) ·
[Rain haze, three-view contact sheet](../../captures/research-figures/hillside-haze-comparison.png) ·
[Rain haze, lifetime and simulation cadence A/B](../../captures/research-figures/hillside-haze-cadence.png) ·
[Rain haze, LightAnalyzer route A/B](../../captures/research-figures/hillside-haze-light-analyzer.png) ·
[Rain haze, birth projection A/B](../../captures/research-figures/hillside-haze-ground-projection.png) ·
[Effect and draw analysis](eft-shaders.md) ·
[`trace_precipitation_draws.py`](../../tools/research/trace_precipitation_draws.py)

## Latest composed environment comparisons

- [Six registered frames, 2026-12-03](../../captures/research-figures/six-registered-environment-comparison-20261203.png)
  combines the Tarrey effect and FSHU controls, the prior hillside
  controls, and the snow albedo and foliage receiver updates.
  Full-resolution RGB8 MAE outside the common rectangles is
  10.65 / 9.89 for Tarrey day/night, 9.66 / 6.43 for hillside
  clear/rain and 4.59 / 5.11 for snow night/day. The image
  and heatmap still show player and HUD pixels. Use the scene
  controls for attribution and the six presented views for
  end-to-end visual review. No pair has passed that review.
  Local recipes are `rank-registered-after-foliage.py`,
  `registered-six-post-foliage.json` and
  `plot-registered-six-current.py`.
- [Six registered frames](../../captures/research-figures/six-frame-current-controls.png)
  compare native, independent and absolute displayed RGB8 difference.
  Locate high-error areas in the third column, then compare the first
  two columns to identify the visible cause. The reference retains the
  player and HUD, so use scene-class and depth masks for causal analysis.
- [Rain foliage weather A/B](../../captures/research-figures/hillside-live-foliage-weather.png)
  keeps wind and atmosphere fixed. The clear row is a dry holdout.
- [Composed snow night/day and near turf](../../captures/research-figures/snow-composed-foliage-haze-turf.png)
  compares the live atmosphere and an independent close grass path.
  The added blades improve visible coverage but increase the daylight
  foreground pixel error because individual blades are displaced.
- [Snow daylight cascade projection A/B](../../captures/research-figures/snow-day-cascade-projection-ab.png)
  uses the same fixed camera on JP v208 frame 142924 and the same
  environment in three viewer arms. Read across measured splits, live
  near crop and all measured matrices to see why matching the distance
  thresholds and the near projection leaves the main slope edge in place.
  The original player remains shown for orientation and is omitted from
  the six measured scanlines. See [the experiment table and score method](wiiu-fixed-camera-baselines.md#snow-day-cascade-projection-control).
- [Snow-day clock precision and live cascades](../../captures/research-figures/snow-day-clock-and-live-cascades.png)
  holds the live matrix builder, camera and split values fixed while
  choosing three timestamps. Keep this follow-up with the earlier
  matrix crossover figure. It resolves the competing light-direction
  explanation for the same visible edge. The [clock study](wiiu-fixed-camera-baselines.md#snow-day-clock-precision-and-the-live-shadow-projection)
  records the native and viewer event IDs, six edge samples, and
  exact clock needed to rebuild the viewer variant.
- [Snow daylight near-ground vegetation layers](../../captures/research-figures/snow-day-ground-layer-factorial.png)
  keeps the camera, exact time and three live cascade projections
  fixed, then adds DrawCross and DrawTurf in isolation and together.
  At native resolution the shifted blade locations increase MAE.
  At six-pixel blur radius the DrawTurf crop drops from 4.88 to
  2.50 RGB8 MAE, consistent with the observed return of the white
  blades. The [full measurement](wiiu-fixed-camera-baselines.md#drawcross-and-drawturf-at-the-exact-snow-day-clock)
  keeps the two scores side by side.
  - The [height write follow-up](wiiu-fixed-camera-baselines.md#drawturf-summary-temporal-write)
    shows how PixelHistory separates a fragment result from the
    value stored in a UNORM16 attachment. Keep the hypothesis about
    floor, round and ceil with the test that ruled it out. The remaining
    height error is roughly 11.6 mm MAE on the active summary texels.
- [Snow pair residual crops](../../captures/research-figures/snow-current-residual-priority.png)
  show the right-hand slope at night, the displaced blades
  in the day DrawTurf arm and the lower-right shadow in the day
  no-turf arm. The heatmap uses mean absolute RGB8 error per pixel,
  with a 30-code ceiling shared by all three rows. The daytime
  shadow crop still contains part of the original HUD. The top
  row isolates a clear polygonal boundary in the independent
  image that remains after the snow-night environment changes.
- [Earlier and consumed AO in snow](../../captures/research-figures/snow-preshade-early-consumed-ao.png)
  shows how a valid earlier snapshot can produce the wrong lighting
  attribution. Resolve the texture bound by the consumer at its draw,
  follow the copy back to the last writer and compare the actual
  sampled value. The first two panels use grayscale for AO. The
  remaining panels use the same 2× linear display gain for native
  and reconstructed Diffuse. Pixels outside the shared class and
  material-flag selection are masked.
  [Stage, crop and numeric results](wiiu-fixed-camera-baselines.md#snow-pre-shading-inputs-and-lightanalyzer-reduction).
- [Native late AO presentation ablation](../../captures/research-figures/snow-native-final-ao-impact.png)
  traces one target write through to the final image. Use a
  stock round-trip to verify the replay shader and restore the
  original after the test. This sheet shows both the full frame
  and the lower-left crop. The absolute RGB8 difference panels
  use the same 8× gain for snow night and day.
- [Live late AO in the independent renderer](../../captures/research-figures/snow-pair-live-late-ao-ab.png)
  compares the same viewer replay before and after the final AO
  write. The six-pass filter matches every GPU intermediate
  within one UNORM8 code on its actual inputs. The final images
  record the remaining input gap and the decision to keep the
  filter opt-in.
  [Runtime controls and scores](wiiu-fixed-camera-baselines.md#live-late-ao-filter-in-the-independent-renderer).
- [Snow-day probe origin A/B](../../captures/research-figures/snow-day-probe-origin-cubes.png)
  records an unsuccessful correction. Matching the measured
  reflection center increases the 14-direction luminance in the
  independent renderer. Separate the raw, published 64² and published
  8² faces to see where the remaining color and luminance change.
  The thumbnails use a clipped 2.2 display gamma. The luminance
  values come from the unclipped linear buffers.
  [Probe position, formats and image error](wiiu-fixed-camera-baselines.md#snow-day-probe-origin-and-radiance).
- [Snow-night right slope controls](../../captures/research-figures/snow-night-right-slope-controls.png),
  [stage readbacks](../../captures/research-figures/snow-night-right-slope-stages.png)
  and [normal comparison](../../captures/research-figures/snow-night-slope-normal-check.png)
  preserve three steps of the same attribution. The local switches
  preserve the bands. Matching camera-axis depth rules out a displaced
  silhouette in this patch. The object prepass normal lacks the original's
  texture detail. The [measurement notes](wiiu-fixed-camera-baselines.md#snow-night-right-slope-material-attribution)
  explain why the class-5 readback needs one more draw than a terrain-only
  investigation and why lowering a single crop MAE can hurt the rest of
  the frame.
  - The [single-layer MaterialCmb A/B](../../captures/research-figures/snow-rock-materialcmb-ab.png)
    preserves the partial reconstruction that still shows the bands.
    The authored pair of UVs and vertex alpha explain the next missing
    material input. Compare the source buffer before judging the final
    HDR color.
  - The [dual-layer material A/B](../../captures/research-figures/snow-rock-two-material-layers.png)
    follows the FMAT recipe through the same day and night camera.
    Column three shows the large diagonal bands removed by the albedo
    blend. Column four also samples the two normal/gloss layers.
    The [stage measurements](wiiu-fixed-camera-baselines.md#dual-terrain-array-material-in-the-independent-renderer)
    retain the improved input-normal comparison and the higher final
    RGB8 error of that normal/gloss variant side by side.
- [Tarrey cooking-fire phases, day and night](../../captures/research-figures/tarrey-cooking-fire-authored-phases.png)
  shows how an effect recovered from its original authored parameters
  looks at three simulation ages. Read the reference and no-emitter
  columns first to locate the gap, then scan the 6-, 12- and 20-tick
  images to see which parts move with the fire. The table gives separate
  scores for the flame and adjacent ground. The [playback and LightPrePass trace](wiiu-fixed-camera-baselines.md#independent-authored-cooking-fire-playback)
  separates the recovered particle work from the incomplete opaque
  emission and local-light inputs.
  - [Tarrey Emission and LightPrePass factorial](../../captures/research-figures/tarrey-fire-material-light-factorial.png)
    adds the two inputs independently. Compare the flame and the ground
    within each row. Night ground error falls from 12.82 to 8.48 RGB8
    codes with both switches. The day ground holdout gets worse.
    The [experiment notes](wiiu-fixed-camera-baselines.md#factorial-test-for-emission-and-locational-lighting)
    include a rejected A/B whose no-light arm lost buildings when an
    incomplete model directory overlaid a full one.
- [Tarrey road and Camera Fog01](../../captures/research-figures/tarrey-road-deferred-and-camera-fog.png)
  starts with the same receiver cohort in both frames. A final-color
  difference can come from the light accumulated before Scene Compose
  or from a later alpha-weighted composite. Read the same HDR attachment
  before and after each write. Then follow the reduced input back to
  its individual producer draws. This isolates the near FieldHaze
  layer that the Camera Fog01 control leaves out. The
  [paired stage table](wiiu-fixed-camera-baselines.md#tarrey-paired-road-hdr-and-reduced-fog)
  retains the daytime regression and the adjacent holdout.
  - [Near FieldHaze dropout](../../captures/research-figures/tarrey-night-near-field-haze-native-ab.png)
    isolates the night effect before the final blend. It shows
    where the draw contributes blue. The replay restores the
    original presented bytes after removing the replacement.
  - [GLB locator recovery](../../captures/research-figures/tarrey-locator-metadata-ab.png)
    restores the light pools on the same geometry. The metadata
    comparison and GPU draw records explain why intensity fitting
    alone left these pixels dark.
- [Live object-to-terrain material blend](../../captures/research-figures/tarrey-live-object-terrain-blend.png)
  shows the Tarrey pavement in both registered lighting states.
  A separate [native buffer sheet](../../captures/research-figures/tarrey-native-object-terrain-blend.png)
  shows the source materials, blend weight and result. For the
  independent ablation, keep the prior-pass renders in the capture and
  disable their consumption at the terrain fragment's single depth
  fetch. This controls for frame history. The [readbacks and scores](wiiu-fixed-camera-baselines.md#live-object-to-terrain-material-blend)
  record the round-trip and restoration checks and an adjacent holdout.
- [Hillside vertex radial normal](../../captures/research-figures/hillside-foliage-vertex-radial-ab.png)
  shows the clear and rain crop with one lighting-path switch.
  The signed error-change column preserves the areas helped
  in clear and the regression in the rain. The [shared inputs and scores](wiiu-fixed-camera-baselines.md#vertex-radial-normal-in-the-independent-foliage-draw)
  distinguish the live shader A/B from earlier native normal probes.
- [Native terrain material weight remap](../../captures/research-figures/tarrey-native-material-layer-remap.png)
  shows two sampled albedos, the source and remapped weights, and
  the corresponding fresh terrain colors. These inputs precede
  object overlap. The [paired experiment](wiiu-fixed-camera-baselines.md#materialcmb-weight-remap-before-object-overlap)
  compares the two weight images against the native fresh color.
  It also preserves the viewer regression after applying the
  formula separately to four terrain taps.
- [Same-build six-frame stock comparison](../../captures/research-figures/six-frame-stock-20261203.png)
  and [registered comparison](../../captures/research-figures/six-frame-registered-20261203.png)
  show a consistent view of the three pairs. The absolute error
  panel uses the same HUD and actor exclusions in every row.
  The [benchmark notes](README.md#same-build-visual-checkpoint-2026-12-03)
  list the input overrides, fixed masks and live pipeline options.
- [Hillside moisture control](../../captures/research-figures/hillside-moisture-single-variable.png)
  shows why a shared input should be validated before tuning
  against the final image. Red in the last column marks higher
  RGB8 error after supplying observed moisture. Blue marks lower
  error. The [paired measurements](wiiu-fixed-camera-baselines.md#shared-moisture-in-the-terrain-and-sky-passes)
  show why the clear-frame improvement from live moisture
  still leaves the sky and Pre-Shading comparison open.
- [Snow FieldHaze comparison](../../captures/research-figures/six-frame-snow-live-field-haze.png)
  shows haze off and on at the same poses. The error-change
  panels reveal an improvement around the veil.
  The [emitter conditions and scores](wiiu-fixed-camera-baselines.md#same-build-snow-effects-with-live-geometry)
  include the YFog and grass controls.
- [Snow-day windblown flakes](../../captures/research-figures/snow-day-windblown-effect-ab.png)
  compares a fixed clear-weather pose with and without the
  recovered `Test_Env_Snow` emitter. Fine points on the dark
  rock are visible in the live arm. The display delta also shows
  broader changes around the left trees, so use separate HDR
  readbacks before treating that delta as a particle mask.
  The [native draw and live control](wiiu-fixed-camera-baselines.md#sparse-daylight-particles-in-the-native-hdr-target)
  trace the effect through Pixel History, two GX2 stages and
  its ELink switch.
- [Snow daylight ambient mean](../../captures/research-figures/snow-day-ambient-mean-only.png)
  changes only the scalar mean read by the viewer's Pre-Shading
  shader. The signed error-change panel uses orange for regression
  and cyan for improvement. The native reference includes the HUD
  and Link. Use the upper and right slope ROIs in the
  [single-input scores](wiiu-fixed-camera-baselines.md#snow-day-probe-origin-and-radiance)
  for the actor-free comparison. The scalar correction worsens
  both slopes. Preserve negative controls alongside the successful
  sub-pass reproductions.
- [Snow-day conifer depth and appearance](../../captures/research-figures/snow-day-conifer-depth-and-appearance.png)
  puts the native material mask under the screenshot. Teal marks
  class-7 pixels whose camera-axis depths agree within 5 mm. Red
  marks the remaining class-7 pixels. The comparison uses warm colors
  on the matched pixels to reveal residual error at the same visible
  surfaces. The [stage notes](wiiu-fixed-camera-baselines.md#snow-day-conifer-depth-and-radiance-attribution)
  follow the residual into half-resolution Expand, the material prepass
  and the linear HDR image. The first heatmap showed heart shapes,
  which exposed the HUD pixels in the initial score. The shaded
  rectangle is the corrected exclusion shared by all three panels.
  The fourth panel uses the authored receiver flag. Compare it
  with the adjacent Expand arm to isolate the one-metre offset
  from the change in where the forward pass samples visibility.
  - [Native foliage lighting component isolation](../../captures/research-figures/snow-day-foliage-native-components.png)
    compares three one-input ablations using the same diagnostic
    tone curve. Shadow.R affects the balance between lit and shaded
    needles. The Fog arm removes scattering and attenuation together.
    Read the signed, linear HDR values below each image. Confirm
    a bitwise round-trip before trusting a shader replacement.
