# BotW rendering research

The goal is to explain how an outdoor or indoor frame is produced, reproduce
the key rendering techniques in the independent renderer, and account for
their cost on constrained hardware. The active reference is Wii U JP v208.
Treat Switch as a separate version and carry claims across platforms only
after checking equivalent evidence.

Start with the [source catalog](sources.md), then check the
[original Wii U capture checklist](wiiu-deferred-shading.md#original-wii-u-capture-checklist)
and the module notes below. The repository [handoff](../../HANDOFF.md)
records the current checkpoint and how to run the renderer.
For a walkthrough of the outdoor frame and the seven study topics,
read the [Chinese field guide](reading-an-outdoor-frame.zh-CN.md).

## Terminology

Use standard English graphics terms in all research notes, including
Chinese-language explanations. Copy capture labels, shader identifiers,
resource names, and attachment channels verbatim and preserve their case.
Use the exact API or replay format identifier where format matters.
When a pass has no verified native name, give it a descriptive name and
identify it as such on first use. Expand abbreviations on first use where
helpful. For example, use `screen-space ambient occlusion (SSAO)`,
`depth- and normal-guided upsampling`, and `four-tap footprint`
for the respective algorithm, operation, and sample footprint.

## Visual parity priorities

Use the fixed-camera pairs and representative motion to prioritize
visible differences. Missing effects and differences visible at normal
viewing scale take precedence. For a path that is already visually close,
keep its remaining discrepancies in the module notes with the capture,
reproduction steps, measured error and a discriminating experiment.
Resume those cases after the larger gaps have been addressed.

## Before researching a module

1. Read the module notes and search for work already done. Search by visible
   effect, native symbols, shader options and resource names. Follow citations
   to the authors' original work. Search across languages and publication dates,
   including Japanese conference archives, developer interviews, implementation
   and decompilation repositories, shader and frame analyses, format tools,
   and graphics papers. Record the search terms and checked date for findings
   that matter to the module.
2. Adopt a prior result within its evidence scope. Record the platform, game
   region and revision, and which scene, shader variant or resource it covers.
   Track emulator and graphics-pack behavior separately. Mirrors and reports
   derived from the same capture or translation share one evidence source.
3. Test the most consequential unknown. Cross-check a capture against the
   shader or CPU path and the resource bytes wherever possible. Match passes
   by attachments, bindings, state and shader identity across frames. Event IDs
   identify draws within a particular capture.
4. Update the module note and its checklist row at the milestone. Keep source
   links, evidence locations, commands, results, and unresolved cases in Git.
   Keep raw captures, extracted assets, shaders, and dumps local. Record enough
   metadata to identify or regenerate evidence on a second machine.

## How to record a claim

| Evidence state | What to record |
| --- | --- |
| Developer stated | The source and timestamp or section, what the author actually describes, and the design context. |
| Observed in a game capture | Game version, capture ID and EID, active graphics packs, host backend, relevant viewport, resource formats and state. Distinguish Cemu-translated behavior from a hardware capture. |
| Traced in code or data | Executable or archive revision, symbols or offsets, shader variant or program hash, bound resource, and the operations that support the result. State which branches or inputs were checked. |
| Verified in the independent renderer | Commit, reproduction command, scene and adapter, GPU output or readback, comparison method and measured discrepancy. |
| Inference or open question | The evidence so far, alternative explanations that still fit, and the smallest experiment that can distinguish them. |

For each implemented effect, trace the inputs from CPU state and assets
through the shader variant, render passes, attachment and channel formats,
blend and depth state, and downstream consumers. Record equations with
coordinate spaces and units. For a representative material, identify other
materials that exercise the same shader variant before generalizing.

Separate observed design intent from engineering inference. Explain a
tradeoff using a stated design goal, a measured consequence, or a clearly
labeled inference. For performance, report per-pass CPU/GPU time, work
dimensions or samples, logical storage, and bandwidth measurements where
available. A half-width, half-height pass covers one quarter of the pixel
positions. Whole-frame savings and hardware traffic require measurement.

## Module index

| Module | Evidence and implementation notes | Next discriminating check |
| --- | --- | --- |
| Frame pipeline and reconstruction | [Deferred frame chain](wiiu-deferred-shading.md) | Match the four-tap guide and downstream composition across depth breaks and material classes. |
| Dynamic and baked shadows | [Field shadows](wiiu-field-shading.md#ps-128-shadows-and-ssao--expand) and [foliage and character Expand visibility](wiiu-character-shading.md#expand-visibility-for-foliage-and-opaque-characters) | Trace the orthographic near cascade and the two light-space perspective projections back to the CPU builder. In the fixed night frame, control for [player shadow coverage](wiiu-deferred-shading.md#night-shadow-inputs) before comparing static casters. |
| SSAO | [Field Expand](wiiu-field-shading.md#ps-128-shadows-and-ssao--expand) and [DrawCross depth and material A/B](wiiu-deferred-shading.md#independent-drawcross-camera-depth-ab) | The local blocker is sensitive to a small UV and coverage discrepancy on mip 2. Keep its reproduction as a regression. Trace the live tile-record writer when arbitrary-camera ground-cover parity is in scope. |
| Indirect light and exposure | [Outdoor lighting](wiiu-deferred-shading.md#global-outdoor-lighting) and [LightAnalyzer](wiiu-character-shading.md#the-light-of-the-environment-lightanalyzer--gsys_user4--sem2) | The [live camera trace](wiiu-deferred-shading.md#live-geometry-capture-camera) covers all six directions and compares mirror-parallax and capture centers. Trace long-displacement recentering and smaller mip target initialization next. |
| Atmosphere and day/night | [Sky resources](wiiu-sky-resources.md) | Align the original clear day/night inputs and read sky, fog and transmission before tone mapping. |
| Weather and precipitation | [Weather](weather.md), [Effect archives](eft-shaders.md) and [Effect runtime](eft-runtime.md) | Compare clear/rain at matched terrain samples. The [live snow draw](eft-shaders.md#live-snowfall-in-frame-123839) confirms additive HDR flakes with depth testing. Match the draw to its emitter settings. |
| Specific visual effects (item 7) | [Wind-blown ground haze and airborne debris](eft-shaders.md#wind-blown-ground-haze-and-airborne-debris) | Identify the emitters, shader inputs and render states in a before/during/after gust capture. |
| Materials and PBR | [Material variants](wiiu-material-variants.md), [shader containers](wiiu-shader-containers.md), [live terrain draw](wiiu-field-shading.md#live-terrain-material-sample-in-frame-3830) and [character shading](wiiu-character-shading.md) | Resolve the terrain blend weight and original material key. Trace a leaf, skin and equipment from texture channels through shader selection, G-buffer encoding and HDR output. |
| Translucency and post-processing | [Water variants](wiiu-water-variants.md), [model water and glass](model-water-glass.md) and [post-processing materials](wiiu-postfx-materials.md) | Confirm the second pre-shading layer and readers at a water or glass depth discontinuity. |

For visual prioritization, the strongest current closeout is the
[field AO kernel replayed with the actual inputs](wiiu-deferred-shading.md#ssao-depth-source-isolation):
113,307 tested day and night output samples agree to within one
8-bit code with the four-tap formula using each renderer's own depth.
Vegetation writes that feed AO remain separate, with the known
[DrawCross residual](wiiu-deferred-shading.md#independent-drawcross-camera-depth-ab)
kept as a check. The native-projection near-shadow result after
masking the absent player and the rain-controlled Expand red
comparison also have low fixed-camera errors. Those conditions do not
establish a whole-module visual score.

### Seven-item progress and remaining work

The [experiment appendix](experiment-appendix.md) maps comparison figures,
rejected hypotheses and reproduction notes to the seven research items.

**Checkpoint: 2026-11-29.** None of the three fixed-camera pairs below has
met end-to-end visual acceptance. This table covers representative outdoor
paths. Long-displacement and moving-camera tests apply to streaming and
view-dependent modules. Native hardware performance needs separate measurements.

| Item | Verified or implemented | Remaining work for representative visual acceptance | Stage |
| --- | --- | --- | --- |
| 1. Shadows | Six Wii U frames support disjoint camera depth intervals. Captured projections drive a viewer control. The native live matrix writer is located. | Decode the writer's outer warp and caster margins. Verify coverage and stability during camera motion. | Runtime integration |
| 2. AO | The field SSAO kernel agrees within one 8-bit code on audited day/night samples using each side's own depth. DrawCross summary height affects foreground coverage. Live blade/card G-buffer depth now reaches Expand, but does not improve the common hillside AO cohort. | Match native DrawCross scatter placement and summary heights. Verify contact edges and Expand.B with live ground-cover depth. | Input parity |
| 3. Indirect light | Three stock Wii U frames confirm per-mip history blending. The viewer's opt-in two-face publisher passes an offscreen Vulkan readback and feeds CubeMean. | Resolve native cold initialization, recentering and mip filtering. Compare ambient and reflection color after motion and across scenes. | Lifecycle and color parity |
| 4. Atmosphere and day/night | Snow uses the wind-driven moisture path. A snow-night A/B verifies the YFog inputs. The hillside clear B strength and shape reduce far-cohort transmission error from 20.09 to 1.56 codes in replay. | Match the humidity state and transitions. Verify nearby projected haze and the remaining palette transitions. | Runtime input parity |
| 5. Weather | The wet/dry endpoints and separate snowfall draw are observed. The verified noise mip chain and cover fixture improve rain wetness. A shared class-4 probe isolates the material flag and normal inputs. Rain and snow are visible in fixed screenshots with emitter warmup. | Match grass depth, cover and drying history. Compare precipitation timing, density and coverage. | Transition and emitter parity |
| 6. Materials and PBR | Terrain MRT layout and authored `MaterialCmb` mips are verified. The native E12706 lobe replay is exact. The two Tarrey locator audits each match 64 variant-102 records. Hybrid Vulkan controls use live locators, authored radiance and terrain ray checks in both HDR lobes. | Restore temporal intensity and runtime draw eligibility. Add non-terrain blockers, the sphere LUT source and remaining light variants. Link remains paused. | Runtime light-record investigation |
| 7. Specific effects | The shared `FieldHaze_Plus` emitter is identified in snow and rain. In the rain checkpoint the original projects births to ground and uses effect texels 8 and 9. The independent viewer uses the verified analyzer interpolation and has a baked-terrain projection control. Rain and snow appear in fixed-camera warmup controls. | Match the low haze's alpha coverage and trigger, native RayCheck scene selection and precipitation coverage. Identify the ground-impact rain writer and airborne vegetation. | Emitter and coverage investigation |

The current `LightPrePass` work belongs to item 6. Its E12706 CPU
collision control matches all 54 native ray codes after applying three
authored conditional Delete links. The viewer currently uses its
terrain-only ray control. The two-layer pass changes shared field
composition. The original field HDR and water paths both use the second
layer, through distinct shader variants.
[Current LightPrePass checkpoint](wiiu-fixed-camera-baselines.md#lightprepass-two-layer-draw-in-frame-4188)

- Item 1 now has complete projection rows and a corner-coverage check.
  All six baseline views cover disjoint split corners. Three reject
  cumulative-frustum coverage in the two outer cascades. Next resolve
  warp parameters and edge margins for the live builder.
  [Cascade projection data](wiiu-deferred-shading.md#cascade-projections-in-the-two-original-frames)
- Item 2 now has a channel A/B on the recorded 160×160 summary.
  Flattening R/G with B/A unchanged reduces shared DrawCross depth
  coverage from 1,103 to 304 pixels. Baked terrain normals at recorded
  heights retain 1,110 shared pixels. Replacing only the height
  drops overlap to 107 pixels. Trace the runtime B (height)
  source and phase in this snow view.
- Item 3 existing motion triplets measure the partial face updates
  and a stable capture center over centimetre-scale motion. Longer
  displacement recording is needed to check recentering and can wait
  while work continues on the current captures.
- Item 4 has separate controls for the ad hoc fog and height fog.
  Matching the snow-night height-fog RGBA and interval reduces Fog RGB
  MAE from 0.006248 to 0.000841 on the matched terrain cohort, with
  ad hoc fog held fixed. The remaining scene-scale differences include
  localized haze and precipitation.
  [Snow-night fog readbacks](wiiu-fixed-camera-baselines.md#snow-night-global-fog-and-height-fog-controls)
- Item 5 has wet and dry endpoints at the same camera. Measuring
  the decay curve also requires intermediate samples and the start
  of drying. Existing endpoint reads remain usable for validation.
  In rain frame 85916, substituting the measured depth-of-sky field
  reduces wetness error from 36.29 to 28.88 UNORM8 codes. Separate
  factor controls identify the cover gate and pulse as the next
  inputs to reproduce. The native sampler has seven authored mips.
  [Rain terrain wetness readbacks](wiiu-fixed-camera-baselines.md#rain-terrain-cover-and-the-wetness-residual)
  [Snow DrawCross control](wiiu-fixed-camera-baselines.md#recorded-summary-ab-for-snow-drawcross)
- Item 6 reproduces both output equations for E12706, KSys
  `lightprepass_point` variant 102. A secondary-only replay A/B changes
  class-4 HDR in the original. The independent fixture confirms the
  same dependency with its own geometry and normal inputs. Each of the
  two Tarrey captures maps all 64 variant-102 draw centers to live
  authored locators. The native range and radiance equations have
  been traced through the point-light uniform writer. Runtime phase,
  eligible volumes and wider variant coverage remain open.
  [Paired LightPrePass readbacks](wiiu-fixed-camera-baselines.md#lightprepass-two-layer-draw-in-frame-4188)

Prioritize shared field lighting in item 6 and the live inputs affecting
shadows and AO in items 1 and 2. Follow with the visible night-fog, rain,
and snow differences in items 4 and 5. Schedule the item 3 lifecycle work
using the size of ambient-color and motion differences. Keep item 7
focused on representative effects.

Update this table at each milestone. In progress updates, give the item
number, verified change, outstanding acceptance condition, and next step.
Keep per-draw details and texture measurements in the linked evidence notes.

The [snow-day ground-cover comparison](wiiu-fixed-camera-baselines.md#recorded-summary-ab-for-snow-drawcross)
is the current fully local visual test. The recorded terrain summary
raises the short-grass depth overlap from 604 to 1,103 of 1,432
native pixels. The [matched HDR audit](wiiu-fixed-camera-baselines.md#short-grass-warmth-before-display-mapping)
finds warmth in 431 of 704 comparable viewer pixels and zero native
pixels. Prioritize full-resolution lighting and broad tall-grass
coverage over sub-pixel matches on individual blades.

### Three-pair visual checkpoint

These are three original-game condition pairs at fixed poses. Inspect
each original frame against the corresponding viewer output before
using the pair to judge whether the change in conditions is reproduced.
The latest available comparisons include controlled inputs for some
passes. A close controlled pass is evidence for that pass and setup.

| Pair | Closest verified result | Visible differences in the available viewer images |
| --- | --- | --- |
| Village clear day / clear night (4188 / 12902) | The AO kernel agrees within one 8-bit code when replayed with each frame's depth. The native-projection night shadow control reaches 1.21 codes MAE on its audited subset after excluding player-shadow candidates. | Grass and ground contact differ in daylight. Night windows, nearby lighting and ground coverage still differ. |
| Hillside clear / rain (78333 / 85916) | Frozen shots repeat within each condition. The near/far rain draw order is verified, and far rain reaches 2,517 vs 2,568 native HDR pixels at the shared delta threshold. Swapping native and viewer 192² sky-cover maps leaves both bottom-row particle centre counts unchanged. The rain haze diagnostic matches 40 native particle ages and RNG records, with 0.33 m mean XZ error under the equivalent wind. | Near-rain post-wrap placement still differs after matching the age histogram. The clear DrawTurf A/B misses the traced contact blocker. Its native tile submits a full-template prefix. Low haze alpha and scene-depth interaction still differ, and cloud pattern and far fog remain visible gaps. [Hillside readbacks](wiiu-fixed-camera-baselines.md#rain-terrain-cover-and-the-wetness-residual) |
| Snowy slope night / day (133790 / 142924) | The YFog candidate gives 0.000841 night Fog RGB MAE on matched terrain. Registered daytime pre-shading shadow reaches 2.06 UNORM8 codes MAE. | Low night haze and particles remain distinct. The daytime cloud phase still needs a live producer, and ground-cover density and color differ. |

The [paired readbacks](wiiu-fixed-camera-baselines.md) and
[day/night AO audit](wiiu-deferred-shading.md#ssao-depth-source-isolation)
document the masks, settings and error units. In the existing final-image
comparisons, all three pairs still have visible differences. The remaining
pair in the baseline set, rain / post-rain, is a separate drying check.

## Baseline for repeated comparison

The [fixed-camera baseline set](wiiu-fixed-camera-baselines.md) includes
clear day/night, clear/rain, snowy night/day and rain/post-rain.

The shared frame reference is Wii U JP v208, Cemu 1.26.2f Vulkan, RenderDoc
1.38, zero active graphics packs, frame 3830 in Tarrey Town. The
[paired-camera setup](wiiu-paired-tarrey-3830.md) records the exact
reference pose and projection. The capture records 1280×720
geometry and 640×360 pre-shading. The observed three color attachments use
10 logical bytes per pixel, or 14 with camera D32. That describes attachment
storage. The reference has no controlled performance comparison. Use the
[event and format table](wiiu-deferred-shading.md#hateno-terrain-buffer-diagnostic)
and the [Cemu session notes](wiiu-cemu-sessions.md) to locate corresponding
passes in new captures.

For a paired sample, record scene and camera, game clock and weather, run
duration or animation state, viewport, graphics settings, and asset revision.
Use the same capture for before/after comparisons when dynamic inputs would
otherwise drift. Keep independent renderer validation distinct from
original-game validation and native hardware performance.
