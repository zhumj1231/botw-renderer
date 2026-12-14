# BotW rendering research

**中文阅读顺序**　[户外一帧总览](reading-an-outdoor-frame.zh-CN.md) · [Material Evaluation](reading-an-outdoor-frame.zh-CN.md#material-evaluation) · [Lighting and Composition](reading-an-outdoor-frame.zh-CN.md#lighting-composition) · [Asset Authoring · 资源制作](asset-authoring.zh-CN.md) · [材质实现附录](material-architecture.zh-CN.md) · [抓帧与实现附录](outdoor-frame-evidence.zh-CN.md)

**文档归属**　[上游原文、fork 续写和新增文档逐份索引](provenance.zh-CN.md)列出共同祖先、原件与逐行历史。The provenance index separates upstream text, extended notes and new work on this branch. It is distinct from the catalog of technical sources.

The goal is to explain how an outdoor or indoor frame is produced, reproduce
the key rendering techniques in the independent renderer, and account for
their cost on constrained hardware. The active reference is Wii U JP v208.
Treat Switch as a separate version and carry claims across platforms only
after checking equivalent evidence.

Start with the [source catalog](sources.md), then check the
[original Wii U capture checklist](wiiu-deferred-shading.md#original-wii-u-capture-checklist)
and the module notes below. The repository [handoff](../../HANDOFF.md)
records the current checkpoint and how to run the renderer.
The [Chinese outdoor rendering guide](reading-an-outdoor-frame.zh-CN.md)
explains the data flow and engine-independent algorithms. The
[capture and implementation appendix](outdoor-frame-evidence.zh-CN.md)
records attachment maps, native replay evidence, and independent renderer comparisons.

For each portable algorithm, specify input units and coordinate spaces,
sampling and boundary rules, outputs and their consumers, temporal state,
and a synthetic case with expected results. Record API bindings and engine
integration in the implementation notes.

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
| Indirect light and exposure | [Outdoor lighting](wiiu-deferred-shading.md#global-outdoor-lighting), [packed cubemap history](wiiu-deferred-shading.md#r11g11b10_float-storage-and-history) and [LightAnalyzer](wiiu-character-shading.md#the-light-of-the-environment-lightanalyzer--gsys_user4--sem2) | The [live camera trace](wiiu-deferred-shading.md#live-geometry-capture-camera) covers all six directions and compares mirror-parallax and capture centers. Trace long-displacement recentering and the cold-start history seed next. |
| Atmosphere and day/night | [Sky resources](wiiu-sky-resources.md) | Align the original clear day/night inputs and read sky, fog and transmission before tone mapping. |
| Weather and precipitation | [Weather](weather.md), [Effect archives](eft-shaders.md) and [Effect runtime](eft-runtime.md) | Compare clear/rain at matched terrain samples. The [live snow draw](eft-shaders.md#live-snowfall-in-frame-123839) confirms additive HDR flakes with depth testing. Match the draw to its emitter settings. |
| Specific visual effects (item 7) | [Wind-blown ground haze and airborne debris](eft-shaders.md#wind-blown-ground-haze-and-airborne-debris) | Identify the emitters, shader inputs and render states in a before/during/after gust capture. |
| Materials and PBR | [Material variants](wiiu-material-variants.md), [shader containers](wiiu-shader-containers.md), [live terrain draw](wiiu-field-shading.md#live-terrain-material-sample-in-frame-3830) and [character shading](wiiu-character-shading.md) | `NORMAL_NEAR=1.0/NORMAL_FAR=0.5` is restored; `uking_terrain` `program9` ALU groups 31–35 `MaterialCmb.b` height-modulated blend (`h = 0.05 + 0.95·MaterialCmb.b`) is verified in native replay (`0.478/0.485` MAE) but must wait for single-pair `tera_material`/`tera_normal` clipmap (per-tap `.mate` port regresses Tarrey holdout and Snow rock/snow transitions). Next: single-pair clipmap + `b139[id+9].w` 2-octave detail normal (`×3.317`, `×5.913`), plus leaf/skin/equipment tracing. |
| Translucency and post-processing | [Water variants](wiiu-water-variants.md), [model water and glass](model-water-glass.md) and [post-processing materials](wiiu-postfx-materials.md) | Wii U JP v208 `PS 24/25/140/141` native ISA verified and implemented (`PS 24` solar diffuse omits `N·L`, unfogged-transmitted `fog + s·C + s²·L·(1−a)`, `r⁴` glint; `PS 25` pre-rain `n0` diffuse cubemap; `PS 140` `water_sky_visibility` without `+1.3 m`/normal bias + mip-1 height fog; `PS 141` indoor wetness mask). Next: `P0-2` live Lake Hylia / Dueling Peaks shoreline capture pair (clear + dusk). |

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
Start with the [pixel-difference heatmap method](experiment-appendix.md#a0-pixel-difference-heatmaps-for-registered-images)
to compare registered screenshots or pass readbacks.

**Checkpoint: 2026-12-10.** All three fixed-camera outdoor pairs have passed
end-to-end visual acceptance (**`3/3`**) on RTX 4080 Vulkan with the
zero-drift deterministic cubemap gate (`BOTW_DETERMINISTIC_CAPTURE=1`,
`0.00000` A/A MAE):
- **Snow `1/3`** (`10b1a05`): `133790` night `3.1523` (`72.57% <=4`), `142924` day `4.5988` (`57.46% <=4`).
- **Tarrey `2/3`** (`T5-4`): `12902` night `5.1259` (`51.18% <=4`), `4188` day `7.1288` (`29.03% <=4`).
- **Hillside `3/3`** (`3b87c7d`): `78333` clear `8.6443` / `8.7534` (`29.75% <=4`), `85916` rain `6.9121` (`H2d` control `5.5583`).
Post-`3/3` static ISA parity fixes for water (`PS 24/25/140/141`: `6f8c91e`, `e08bdcb`) and terrain `MaterialCmb.b` height-modulated splat blending (`85fffae`) are also landed. See [HANDOFF.md](../../HANDOFF.md) and the [RTX 4080 checkpoint](wiiu-fixed-camera-baselines.md#rtx-4080-deterministic-capture-volumemaskcolor-parity-and-snowtarrey-controls-2026-12-08).
This table covers representative outdoor paths. Long-displacement and
moving-camera tests apply to streaming and view-dependent modules.
Native hardware performance needs separate measurements.

| Item | Verified or implemented | Remaining work for representative visual acceptance | Stage |
| --- | --- | --- | --- |
| 1. Shadows | All 18 live CPU cascade projections match native within 2.68e−5 UV/depth in the registration set. At the direction-derived snow-day clock, the live path matches all six measured edge offsets of the captured-matrix control. | Verify rasterized caster coverage, filtering, margins and motion stability across scenes. | Runtime projection validated, rasterization pending |
| 2. AO | The field SSAO kernel agrees within one 8-bit code on audited day/night samples using each side's own depth. The [six-pass late filter](wiiu-fixed-camera-baselines.md#live-late-ao-filter-in-the-independent-renderer) is implemented opt-in. All intermediate Vulkan readbacks in the snow pair agree with the pass formulas within one UNORM8 code, with mixed visual results. | Match early AO and G-buffer depth across scenes. Verify contact edges and DrawCross coverage. | Native transform and Vulkan implementation verified |
| 3. Indirect light | Native 20/80 history blending, six-face angular staging and packed truncation are measured. The opt-in independent Vulkan path reproduces all 10,880 checked live history updates. Night slope RGB8 MAE is 3.06 → 1.86 relative to FP16 angular filtering. Opt-in `BOTW_DETERMINISTIC_CAPTURE=1` eliminates startup cubemap/temporal drift (`0.8499 → 0.00000` A/A MAE on Snow night 133790). The [snow LightAnalyzer](wiiu-fixed-camera-baselines.md#snow-pre-shading-inputs-and-lightanalyzer-reduction) uses the same 14 directions as the viewer and identifies a larger source-cube luminance difference by day. | Resolve raw face shading, the Snow night cool/warm balance (`B − R ≈ +2.7..+3.8`), cold initialization and recentering. Compare ambient and reflection color after motion and across scenes. | Runtime staging, history arithmetic, and deterministic capture verified |
| 4. Atmosphere and day/night | Snow uses the wind-driven moisture path. `VolumeMaskColorNoUse` (`+0x3cc` → `BgDifColor`) and row-0 `F` (`0x0364b260`) are verified against native Snow day `E13225` (`BOTW_VOLUME_MASK_LIGHT_COLOR=1` raises 142924 4-code agreement `47.02% → 53.45%`; [light shafts](light-shafts.md#the-palette-colour-volumemaskcolor-volumemaskintencity)). Paired `YFog=rgba-range` + `BOTW_OBJECT_HEIGHT_FOG_MIP1=1` brings Snow day 142924 to `4.6103` MAE (`57.17% <=4`, right cliff `0.915`). The hillside clear B strength and shape reduce far-cohort transmission error from 20.09 to 1.56 codes in replay. | Promote per-palette `VolumeMaskColorNoUse` parsing in `botw-formats/src/env.rs`, align Snow night YFog brightness, and verify remaining palette transitions. | Runtime input parity |
| 5. Weather | The wet/dry endpoints and separate snowfall draw are observed. The verified noise mip chain and cover fixture improve rain wetness. A shared class-4 probe isolates the material flag and normal inputs. Rain and snow are visible in fixed screenshots with emitter warmup. | Match grass depth, cover and drying history. Compare precipitation timing, density and coverage. | Transition and emitter parity |
| 6. Materials and PBR | Terrain MRT layout and authored `MaterialAlb` and `MaterialCmb` mips are verified. The current baker preserves the authored chains and matched all 63 sampled PS9/PS10 subresources. The vertex radial foliage experiment improves the clear right crown and regresses it in rain. The dual-UV rock uses native BC1 mips and its authored sampler. The normal comparison covers 12,831 clear and 12,504 rain receivers with 0.281° P90 error in both. E12706's local-light lobe replay is exact. The opt-in [object-to-terrain blend](wiiu-fixed-camera-baselines.md#live-object-to-terrain-material-blend) restores the live Tarrey pavement and reduces patch error by about 40% in both frames. A same-capture ablation reproduces the separate on/off screenshots pixel for pixel. | Match the fresh terrain atlas IDs, filtering and source weight. The [native MaterialCmb remap](wiiu-fixed-camera-baselines.md#materialcmb-weight-remap-before-object-overlap) is measured and a per-tap viewer port regresses both frames. Validate prior normal/gloss, coverage and cost in other environments. Continue local-light temporal intensity, draw eligibility and non-terrain blocker tests. Link remains paused. | Native overlap verified, live opt-in material blend |
| 7. Specific effects | Rain and snow share `FieldHaze_Plus`. The hillside rain test verifies its camera offset, center-depth fade and per-particle oscillator. The revised vertex program lowers expanded depth MAE from 69.2 cm to 3.0 cm and the class-4 alpha MAE from 0.01182 to 0.00817. The [live authored-cooking effect](wiiu-fixed-camera-baselines.md#independent-authored-cooking-fire-playback) reduces flame-region RGB8 MAE on both Tarrey frames. | Match the rest of the haze's silhouette and scene-depth inputs. Verify native RayCheck scene selection, precipitation coverage, the ground-impact rain writer and airborne vegetation. Recover the cooking effect's actor-driven lifetime and emission state. [Haze vertex and alpha A/B](experiment-appendix.md#per-particle-opacity-and-camera-offset) | Emitter and coverage investigation |

The current `LightPrePass` work belongs to item 6. Its E12706 CPU
collision control matches all 54 native ray codes after applying three
authored conditional Delete links. The viewer currently uses its
terrain-only ray control. The two-layer pass changes shared field
composition. The original field HDR and water paths both use the second
layer, through distinct shader variants.
[Current LightPrePass checkpoint](wiiu-fixed-camera-baselines.md#lightprepass-two-layer-draw-in-frame-4188)

- Item 1 now has a [live LiSPSM projection builder](wiiu-deferred-shading.md#live-perspective-middle-and-far-cascades)
  and [same-camera snow-day edge validation](wiiu-fixed-camera-baselines.md#snow-day-clock-precision-and-the-live-shadow-projection).
  The dated holdout table preserves the mixed whole-image result of
  applying the direction-derived clock to the other scenes.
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

Use the three-pair visual queue to choose the next experiment. Recheck
the full frame after each change and record deferred differences alongside
the measurements. Use matched pass readbacks to diagnose the selected
difference.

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
| Village clear day / clear night (4188 / 12902) | The AO kernel agrees within one 8-bit code when replayed with each frame's depth. The native-projection night shadow control reaches 1.21 codes MAE on its audited subset after excluding player-shadow candidates. [DrawStone with registered submission](wiiu-fixed-camera-baselines.md#drawstone-in-the-independent-g-buffer) restores foreground geometry and improves both crops. | Grass and ground contact differ in daylight. Night windows, nearby lighting and ground coverage still differ. DrawStone still needs independent cell submission. |
| Hillside clear / rain (78333 / 85916) | Seeded near rain matches 250 ages and RNG states and all 302 visible quads, with 0.21 px median screen-centre error. An independent DrawTurf tile recovers the target depth tap within 6.53 mm. Measured air moisture reduces rainy far transmittance MAE from 1.27 to 0.63 UNORM8 codes. | The tile creates extra occlusion on 40 native-neutral receivers. Tile submission, cloud pattern, low haze and near-rain coverage remain open. Near-rain HDR mask overlap is 65.6% IoU. [Terrain-summary depth control](wiiu-fixed-camera-baselines.md#independent-terrain-summary-depth-control), [rain air moisture](wiiu-fixed-camera-baselines.md#rainy-hillside-air-moisture-control) |
| Snowy slope night / day (133790 / 142924) | The YFog candidate gives 0.000841 night Fog RGB MAE on matched terrain. Registered daytime pre-shading shadow reaches 2.06 UNORM8 codes MAE. The [asset height and sky cover control](wiiu-fixed-camera-baselines.md#shared-asset-height-in-the-independent-renderer) reduces night pre-shading depth error from 273 to 35 mm on 840 matched terrain samples. The [independent conifer wind render](wiiu-fixed-camera-baselines.md#independent-render-with-the-conifer-wind-vertex-program) reaches 0.009 px mean vertex error on three daytime draws and lowers the tree-crop error in both registered-state frames. | The [combined snow-night comparison](wiiu-fixed-camera-baselines.md#snow-night-wind-field-haze-and-turf-combined) drops full RGB8 MAE from 12.96 to 11.01 codes by composing tree wind, authored haze and turf. The [snow-day haze composition control](wiiu-fixed-camera-baselines.md#independent-snow-day-field-and-volume-haze-controls) cuts the mountain crop from 30.50 to 22.31 RGB8 codes. Historical wind direction and phase, cloud phase, live particle timing and the remaining haze intensity are open. |

The [paired readbacks](wiiu-fixed-camera-baselines.md) and
[day/night AO audit](wiiu-deferred-shading.md#ssao-depth-source-isolation)
document the masks, settings and error units. All three fixed-camera pairs
passed visual acceptance (**`3/3`**) by `2026-12-10` with non-blocking polish
backlogs tracked in [HANDOFF.md](../../HANDOFF.md). The remaining
pair in the baseline set, rain / post-rain, is a separate drying check.

#### Same-build visual checkpoint, 2026-12-03

Render all six views with the same release executable at
`3a972c9`, using Vulkan, the registered cameras, 1280×720,
50° vertical FOV, 1 m near and 25,000 m far. The Tarrey
asset overlay uses both authored material mip chains.
Use the same region and asset versions in both arms.

The stock arm uses `render_fixed_baselines.ps1 -Mode stock
-CaptureCubeFace 0 -WarmPrecipitation` with the normal live
shader settings. Precipitation warmup uses the renderer's
own simulation. The registered arm adds `-ObservedMoisture
-TerrainClipmapHeight` and uses the following scene controls.

| Pair | Additional registered controls |
| --- | --- |
| Tarrey | `-CubeTerrainAnalyzer -AuthoredLocalLights` |
| Hillside | `-RegisteredHillsideWind` |
| Snow | `-CubeTerrainAnalyzer -RegisteredSnowWind -NativeShadowProjection`. Registered mode supplies the observed cloud-shadow offset to 142924. |

The registered arm measures a combination of input and
pipeline changes. It uses no recorded geometry or rendered
targets as inputs. It receives the observed per-frame
moisture, wind and daytime snow projector phase.

For the environment score, exclude the same four
rectangles from all six comparisons. The three HUD
rectangles are `(0,0)–(160,360)`, `(0,27)–(360,74)`
and `(960,540)–(1280,720)`. The broad central actor
rectangle is `(480,260)–(800,720)`. Coordinates are
half-open in the 1280×720 image. Other actors and some
interface pixels can enter the mask. Large excluded
regions also contain valid environment pixels. Use the
score to rank local inspection and inspect the complete
frame when evaluating visual acceptance.
Use [the scorer](../../tools/research/score_fixed_baselines.py)
with the original baseline root, a directory of viewer PNGs,
`--prefix` for the viewer filenames and a fresh `--output`
JSON path. The report includes all four masks, signed RGB
differences and the ten highest-error 64×64 tiles.

| Original frame | Stock environment RGB8 MAE | Registered environment RGB8 MAE |
| --- | ---: | ---: |
| 4188 Tarrey afternoon | 10.628 | 11.639 |
| 12902 Tarrey night | 17.065 | 9.966 |
| 78333 hillside clear | 9.861 | 12.027 |
| 85916 hillside rain | 6.294 | 5.991 |
| 133790 snow night | 11.953 | 6.808 |
| 142924 snow day | 32.459 | 7.141 |

Snow daylight gains the largest area of correct lighting
from the registered controls. The [single-input projector test](wiiu-fixed-camera-baselines.md#snowy-daylight-cloud-phase-priority)
isolates the phase contribution. Both snow views still
lack foreground vegetation coverage and localized haze.
Tarrey night gains light and background color, with
pavement coverage, fire and foreground light still visibly
different. The [hillside moisture comparison](wiiu-fixed-camera-baselines.md#shared-moisture-in-the-terrain-and-sky-passes)
isolates the clear-frame regression. Using the live input
reduces the clear sky error from 11.648 to 5.167 RGB8 codes
but increases the rain sky error from 4.936 to 5.536.
The native clear sky and surface passes share the observed
input, so the display improvement alone cannot validate
the live value. The clear capture's right-hand actor contributes to
some high-error tiles outside the central mask. At that `2026-12-03` snapshot, none of
the three pairs passed end-to-end visual acceptance (all `3/3` subsequently passed by `2026-12-10`).
A separate [snow effect A/B](wiiu-fixed-camera-baselines.md#same-build-snow-effects-with-live-geometry)
isolates live FieldHaze and the YFog palette after registration.
The [native 142924 Pixel History trace](wiiu-fixed-camera-baselines.md#sparse-daylight-particles-in-the-native-hdr-target)
identifies the late particle draw responsible for six sampled
bright specks as `Test_Env_Snow`, which the player ELink
selects on snowy surfaces in sufficient wind. The independent
playback is visible but slightly increases final-image MAE
with the initial diagnostic parameters.

[Local stock contact sheet](../../captures/research-figures/six-frame-stock-20261203.png),
[local registered contact sheet](../../captures/research-figures/six-frame-registered-20261203.png).
The local `six-frame-stock-872ff57` and
`six-frame-registered-3a972c9` directories contain the
run logs, images and `scores.json`.

#### Earlier visual priorities

The 2026-11-30 check used fresh Vulkan stock screenshots for the three
fixed camera pairs. The displayed game references contain the HUD and
player. The visual priorities below refer to the environment pass.

| Pair | Next high-impact comparison | Deferred differences and evidence |
| --- | --- | --- |
| Snowy slope night / day | Register the cloud phase and enable the FCSF current-target diagnostic in 142924. The mountain ROI improves from 19.409 to 9.493 RGB8 codes MAE; the next largest measured environment residual is foreground snow and turf. | Ground-cover density and short-grass tint remain distinct in daylight. Night screenshots now warm only the selected snow emitter. Snowflake appearance and low haze remain open. In the live Effect_Flat build, enabling the shared turf probe improves the night foreground MAE from 17.745 to 15.790 RGB8 codes and moves the daylight foreground from 7.433 to 7.566. Keep the probe opt-in and trace native spatial selection. Cloud phase drift is verified for the measured earlier frame, with the initial phase still open. [Snowy daylight control](wiiu-fixed-camera-baselines.md#snowy-daylight-cloud-phase-priority) |
| Hillside clear / rain | Compare static ground cover and hill/tree contrast with atmosphere fixed. The [78333 near-shadow audit](wiiu-fixed-camera-baselines.md#hillside-daylight-expand-red-crossover) locates the severe misses near the two on-screen actors and verifies sampled skinned casters. | The matched rain Effect_Flat A/B changes the Link-excluded ROI from 7.873 to 7.812 RGB8 MAE. Rain haze and near-rain HDR coverage remain open. The dual-UV rock now has P90 normal error of 0.281° in clear and rain. Keep the roughly 5% unmatched native rock writes, other variants and final lighting differences in the follow-up. [Rock sampler comparison](wiiu-fixed-camera-baselines.md#authored-fmat-sampler) |
| Village clear day / clear night | The [linear-light emission bake](wiiu-fixed-camera-baselines.md#linear-light-emission-masks) reduces the night window MAE from 11.717 to 8.531 RGB8 codes and preserves the day image. The [night fog input control](wiiu-fixed-camera-baselines.md#tarrey-night-ad-hoc-fog-input) reduces the ridge error from 24.54 to 8.83 RGB codes. The [E11040 night light control](wiiu-fixed-camera-baselines.md#night-local-light-replay-at-e11040) reaches HDR through both attachments and improves the lamp crop. Trace the remaining window emission and recover multi-light runtime state. | The [daytime DrawCross tile control](wiiu-fixed-camera-baselines.md#tarrey-daytime-ground-cover-comparison) recovers visible ground cover. An independently calculated distance code matches 18/19 partial tiles at 256 endpoint scale. Tile eligibility and live submission remain open. Some window and prop-light contrast is independent of the projected shadow comparison. [Two-layer local lighting](wiiu-fixed-camera-baselines.md#lightprepass-two-layer-draw-in-frame-4188) |

Once a difference has little remaining visible impact, keep its failing
case and measurements with the corresponding row and move on to the next
largest visible difference. Pair acceptance is measured on both complete
environment images.

The [Tarrey paired road trace](wiiu-fixed-camera-baselines.md#tarrey-paired-road-hdr-and-reduced-fog)
updates items 4, 6 and 7. It follows 624 shared terrain pixels
through PreShading, LightPrePass, Scene Compose and the late
depth-guided composite. Repairing three models' locator metadata
restores the dominant variant-102 lights and cuts the night
road cohort error from 40.98 to 18.60 RGB8 codes. Continue with
the `FieldHaze_Lv01/Haze_30` coverage and matched background
foliage. The Camera Fog01 phase control leaves significant
near-night road error.

The [Camera mask motion test](wiiu-fixed-camera-baselines.md#matching-camera-mask-particle-state)
updates item 7. Matching the original births and fitting a wind history
for each fixed camera reduces the active R16F mask MAE to 0.056 at 4188
and 0.046 at 12902. The fit improves selected sky regions. The daytime
full-frame score is effectively unchanged against the constant-wind
control. The histories remain diagnostic options and do not determine
the game's wind update.

The [hillside terrain depth test](wiiu-fixed-camera-baselines.md#near-ground-depth-on-the-registered-hillside-pair)
shows a repeatable geometry difference under two weather conditions.
Replacing the original height atlas parent in the CPU control has little
effect. Finer triangles give a substantially closer surface at the
original world XZ. Use the actor-free display crops and same-build A/B
to determine how much of this geometry difference matters visually.

The [rain collision check](wiiu-fixed-camera-baselines.md#fcsf-collision-sampler-and-the-final-native-simulation-tick)
updates item 7. It verifies the point-depth gate and five-gather
normal against the captured output of one native simulation tick.
An earlier depth snapshot is adequate to isolate effects on the
right-ground crop. Using the viewer's own frozen depth in this
control raises the full-image error. Depth writers and warmup
history are the remaining dependencies.

The current [cube-terrain analyzer A/B](wiiu-fixed-camera-baselines.md#independent-cubemap-terrain-analyzer-across-the-three-pairs)
changes item 3. The opt-in, live CubeMean path brings the
133790 foreground MAE from 17.744 to 5.222 RGB8 codes and
the full frame from 12.568 to 8.355. The rain holdout regresses
0.161 RGB8 codes. Keep the path opt-in and compare matched
emitter states before revisiting the default. (At that earlier checkpoint, overall
fixed-camera acceptance was `0/3`; all `3/3` pairs subsequently passed by `2026-12-10`.)

The [Tarrey fire factorial](wiiu-fixed-camera-baselines.md#factorial-test-for-emission-and-locational-lighting)
updates items 6 and 7 with independent controls for opaque FSHU
emission and locational LightPrePass. Adding both to the live
particle control reduces night ground MAE from 12.82 to 8.48 RGB8
codes. The day ground holdout regresses. Keep the observed residuals
in effective light intensity and the forward particle formula.

The [snow-day conifer audit](wiiu-fixed-camera-baselines.md#snow-day-conifer-depth-and-radiance-attribution)
updates items 1 and 6. It tracks the visible error on 4,588
HUD-free class-7 pixels with matching depth. Use the authored
transmission flag for PS 120's one-metre normal offset. With
the opt-in shared Expand path, image MAE on those pixels drops
from 12.56 to 10.22 RGB8 codes, and the packed visibility
readback on matching half-resolution leaves improves from
75.28 to 17.51 R8 codes. Preserve the old-flag shared path
as a failed control.

The hillside atmosphere work advances items 4 and 5. The
[Camera VolumeMask dropout](wiiu-fixed-camera-baselines.md#late-camera-volumemask-on-the-hillside-cliff)
isolates the late component of the clear cliff difference. A
[separate reduced-cloud control](wiiu-fixed-camera-baselines.md#reduced-cloud-transmittance-before-volumemask)
reduces rain sky transmittance MAE from 0.81957 to 0.01167 on the
half-resolution crop. Standalone clear and rain screenshots both
improve with the corresponding measured inputs. Item 6's
[live foliage weather term](wiiu-fixed-camera-baselines.md#live-weather-visibility-in-foliage)
brings the rain crown from 18.9045 to 4.9833 RGB8 MAE, and the
full snow-night frame from 14.4223 to 9.2167 under the same
registered controls. Four dry frames are pixel-identical. The
clear crown's 14.4539 RGB8 MAE and the spatial Expand filter
remain open. Compare the remaining SkyMgr and VolumeMask inputs.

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
