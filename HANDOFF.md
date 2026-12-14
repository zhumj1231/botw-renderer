# BOTW renderer research handoff

**2026-12-15 · Open follow-up W1-CS.** [Lake cloud-shadow edge audit](docs/research/water1-sky-reflection.md#w1-cs). Screen 9648 and 10525 first. Conditional capture only. No new replay, gate or Phase 4 change.

**2026-12-14 · Asset authoring.** [New fork chapter](docs/research/asset-authoring.zh-CN.md) compares community model replacement, selective Wii U material copying, existing leaf state evidence and independent Bake. [Primary references](docs/research/asset-authoring.zh-CN.md#references) pin five wiki revisions and source lines. Documentation only. Experiments proposed, no new replay or phase change.

**2026-12-14 · Documentation only.** The outdoor guide now covers [Material Evaluation](docs/research/reading-an-outdoor-frame.zh-CN.md#material-evaluation) and [Lighting and Composition](docs/research/reading-an-outdoor-frame.zh-CN.md#lighting-composition). See the [implementation appendix](docs/research/material-architecture.zh-CN.md) for BFRES, capture evidence and Rust. The [provenance index](docs/research/provenance.zh-CN.md) compares upstream 656ceeb with fork snapshot 72e13f7. Frame 3830 writer identities and partial-shadow PCF remain open. The city bake section is an interface audit only. No new replay, visual gate, renderer change or Phase 4 change.

## Current checkpoint • 2026-12-13 • **Phase 3 Core Done (`Desert ✓` · `Shelter ✓` · `KorokForest ✓` · `Volcano v1-8` · `Fire/Thunder` gaps logged → Phase 4)**

Use the tip of `rendering_deep_dive` (9 local commits ahead of `4095759`, `render` 211/211 + `bake` 28/28 + `botw-formats` 20/20 unit tests passing):
- **Phase 3 Accepted Suites**:
  - **Gerudo Desert** (`desert1` 3 frames + `desert2` 3 frames + native `postfx/heat_haze.{rs,wgsl}` Heat Haze Mirage): **✓ ACCEPTED**.
  - **Shelter** (`riversidehatago` 4 frames `194151 / 205282 / 211667 / 221507`, `FOV = 55°`, `uking_inner_material == "1"` indoor mask filter + generalized `_Po_`/`_Li_` point-light locator bake): **`11.59 / 11.10 / 11.48 / 9.45` MAE — ✓ ACCEPTED**.
  - **KorokForest** (`cokiri` 3 frames `122257 / 125149 / 127821`, full-game `DifUse` fixed light direction `palette_set_light_dirs` wired in `asset-format`/`botw-formats`/`daynight.rs`): **`14.05 / 10.70 / 12.35` MAE — ✓ ACCEPTED**.
- **Volcano (`remainsfire` `8554 / 27761 / 35432`, `volcano-v1-8`)**:
  - Native `XluKind::Lava` shader (`model_water.wgsl`), opaque emissive cubemap proxy for `XluKind::Lava` (`models.rs`), `EldinClimateLv1/2 → "濃度:火粉"` + `EnvFireArea_*` warmup (`elink.rs`), and `particles.wgsl` `F1 & 0x240` emissive fire/sparks skip diffuse light: **`20.72 / 19.64 / 22.03` MAE** (`35432 <=4: 12.58%`, `rock_peak 14.69`).
  - Remaining gaps explicitly logged for **Phase 4**: half-res `640×360` particle buffer (`SI-EFX-38` — sharper ember edges & weaker `EnvFireArea_Lv2 Fire` smoke veil on `35432` peak), `lava_pool` `x=780` seam, `RemainsFire` runtime quest visibility (`SI-WLD-06`).
- **Fire (`dungeon102` `112649 / 112780`) & Thunder (`riversidehatago` `176464 / 177360`) — Mechanisms Verified, Visual Gaps Logged for Phase 4 (`SI-EFX-37` / `SI-EFX-38`)**:
  - Added `--fire-probe`, `--lightning-flash`, `--lightning-strike` debug triggers (`thunder` MAE `80.23/74.61 → 36.42/36.13`; `fire 112649` `13.99 → 13.64`).
  - Explicitly marked **not visually passed**: `Chemical_Fire_Grass` (`0x8040`) noise UV erosion, `Lightning_1..6` branching bolt rendering, and thunderstorm low-altitude rain mist (`FieldHaze`) are queued in **Phase 4**.

Older checkpoints below describe prior work.

## Prior checkpoint • 2026-12-12 • **Phase 2 ALL ACCEPTED (`3/3`)!** · Water 1 (`3/3`) · Water 2 (`3/3`) · Faron Sunset (`3/3`)

Use the tip of `rendering_deep_dive` (`b44fc32` + Phase 2 `3/3` acceptance).
Phase 1 passed its three historical pairs (`3/3`). **Phase 2 has now passed all three new field suites (`3/3` — Faron Sunset + Water 1 + Water 2 all visually accepted on RTX 4080!)** with 209/209 `render` unit tests passing.
- **2026-12-13 Default Consolidation & GPU Profile**:
  - Defaulted 7 universally verified native flags ON (`!= Some("0")`, keeping `=0` for A/B bisects): `BOTW_FIELD_UPPER_LEFT`, `BOTW_FIELD_HEIGHT_FOG_MIP1`, `BOTW_OBJECT_HEIGHT_FOG_MIP1`, `BOTW_FIELD_BLACK_FAR_AMBIENT`, `BOTW_TERRAIN_NATIVE_SAMPLERS`, `BOTW_FOLIAGE_TRANSMITTING_CASCADES`, `BOTW_FOLIAGE_RADIAL_NORMAL` (`209/209` `render` tests passing; bare-env `18691` hits **`6.1841` MAE / `54.29% <=4`** with zero `BOTW_*` shader flags).
  - Profiled `frame9648.rdc` (`1280×720` Lake Hylia) via RenderDoc `EventGPUDuration` on RTX 4080 (`6.31 ms` total across 174 passes) and recorded the 12-stage GPU timing & bandwidth breakdown in `docs/research/outdoor-frame-evidence.zh-CN.md`.
Older checkpoints below describe prior work.
Read [the live roadmap](docs/research/research_roadmap.md),
[widget](docs/research/roadmap_widget.html) and
[Water 1 experiment and reproduction](docs/research/water1-sky-reflection.md).

### Lane 3 — Faron Sunset (`64593` RainSunset / `67728` RainDusk — **✓ ACCEPTED · Phase 2 1/3**)
- **2026-12-12 `F1-2d` (Bevy 0.19 `VERTEX_TANGENTS` double-sided back-face normal fix in `normal_map.wgsl` + `object_material.wgsl`)**:
  - Root cause of the silver-white glare on the lower palm fronds (`64593` `x=760..900, y=260..380`, Native `EID 14138` `N.L = 0.000`, `Shadow.y = 0.0`, `Shadow.w = 0.0`): Bevy 0.19's `prepare_world_normal` guards double-sided back-face inversion behind `#ifndef VERTEX_TANGENTS` + `#ifndef STANDARD_MATERIAL_NORMAL_MAP`, assuming any mesh with `TANGENT` attributes will flip inside `apply_normal_mapping`. Normal-mapless double-sided foliage with tangents (`Mt_Plant_PalmJungle_A_Leaf_01`, `Mt_Treeleaf_00/01`) therefore kept unflipped `+Y` normals on back-faces (`N.L = +0.725` instead of `0.0`), blowing up GGX sun specular. Also bypassed `LOAD_PREPASS_NORMALS` when `!STANDARD_MATERIAL_NORMAL_MAP` (since leaves/characters pack octahedral normals + Expand bits into the normal prepass target) and removed the redundant `dot(world_normal, N) < 0` flip in `object_material.wgsl`.
  - Result (209/209 `render` unit tests passing):
    - Palm frond underside `(830,310)`: `[219,200,160] → ` **`[178,160,107]`** (Native `[182,165,109]`); `(810,340)`: `[221,200,159] → ` **`[185,164,108]`** (Native `[183,162,105]`).
    - **`64593` RainSunset `18:54`**: `wet_trunk 11.93 → ` **`8.84`**, `<=4: 38.07%`, silver-white frond glare completely gone.
    - **`67728` RainDusk `20:39`**: **`8.8299` MAE** (new all-time best!, `<=4: 42.90%`, `wet_trunk 3.72`, `palm_frond 8.73`).
- **2026-12-12 `F1-2c` (Dual-texture `_a1`/`_n1` alpha-masked moss blend + `uking_transparency_color = 300` vertex-alpha blend)**:
  - Native `frame64593.rdc` (`EID 4421 / 4606 / 4731` `PS ResourceId::1110` + `EID 8390` `Mt_Plant_Palm_A_Bark_04`) & `Obj_TreePalmJungle_A.sbfres` proved two root causes on the Faron palm trunk (`x=960..1080, y=380..460`):
    1. **Hard horizontal band seam (`Mt_Plant_Palm_A_Bark_04`, `EID 8390`)**: `render_state.mode = 3` (`AlphaMode::Blend`) with `uking_transparency_color = 300` (vertex alpha `_c0.a`) had its `COLOR_0` stripped by `bake`, causing it to render at `alpha = 1.0` instead of fading smoothly across the crown-to-trunk transition. Preserving `COLOR_0` (with `color[..3]` set to vertex AO `color[0]` when `uking_ao_color == "300"`, else `1.0`) completely eliminates the hard horizontal seam (`4x |Diff|` pitch black on the palm trunk in both `64593` and `67728`).
    2. **Two-stage alpha-masked `_a1`/`_n1` moss blending (`Mt_Plant_Palm_A_Bark_02/05`, `Mt_Tree_Trunk`, `Obj_TreeTropical_A`, ruins, etc.)**: Implemented exact native `uking_mat` `color0..4` combiner (`w = clamp(2*a, 0, 1) * mix(_a1.a, 1, clamp(2*a - 1, 0, 1))`, vertex AO `color[0]` tint, packed BC1 normal/gloss blend) across `asset-format`, `bake`, and `render` (`dual_uv_x.w = 2.0` reusing `@texture(116)/(117)`).
  - Re-baked `../local-evidence/assets/faron` (`--only models`), verified 27/27 `bake` + 209/209 `render` unit tests passing, and re-scored `64593` (`15.7192`, `<=4: 35.26%`, palm trunk seam gone) and `67728` (`9.3897`, `<=4: 40.46%`, palm trunk seam gone).
  - Lower hanging palm frond pale washout in `64593` (`x 760..900, y 260..420`) was previously traced (`BOTW_NO_BLOOM=1` + Native `EID 14893`) to 4-layer Bloom bleed from the unoccluded `HDR ≈ 2.5` sunset core where Link stands in Native (not dropped pixels).
  - Batch execution note: solo batch (serial RenderDoc replay + `bake`/`render` integration on a tightly coupled 4-file change).
- **2026-12-12 `F1-2b` (`sky_haze.wgsl` + `object_material.wgsl`)**:
  - Removed synthetic `SI-SKY-03` (`HALO_WIDE + HALO_CORE`) from main-view `sky_haze.wgsl` when baked `SkyLut` (`brightness > 0`) is active, and flipped double-sided back-face normal-mapped normals in `object_material.wgsl` (`PREPASS_FRAGMENT` + `fragment`).
  - Result (209/209 unit tests passing):
    - **`64593` RainSunset `18:54`**: `15.36 → ` **`14.9502` MAE**, **`<=4: 26.99% → 38.50%` (`+11.5%`)**, `sky_glow 7.02 → 5.96`, `far_cliff 7.77 → 7.36`, `wet_trunk 9.02`.
    - **`67728` RainDusk `20:39`**: `9.73 → ` **`8.9214` MAE**, **`<=4: 22.57% → 43.21%` (`+20.6%`)**, `sky_glow 5.18 → 3.46`, `far_cliff 6.84 → 4.38`, `wet_trunk 4.18`, `palm_frond 8.59`.
- **2026-12-12 `F1-2a`**: the earlier Faron runs did not use the full recipe env. Adding the Water-1/2 recipe (`BOTW_FIELD_UPPER_LEFT=1`, `BOTW_FIELD_HEIGHT_FOG_MIP1=1`, `BOTW_OBJECT_HEIGHT_FOG_MIP1=1`, `BOTW_RENDERER_WETNESS_MIPS=1`, `BOTW_TERRAIN_NATIVE_SAMPLERS=1`, `BOTW_FOLIAGE_TRANSMITTING_CASCADES=1`, `BOTW_FOLIAGE_RADIAL_NORMAL=1`, **`BOTW_HAZE_LIVE=0.35`**, `BOTW_TERRAIN_DETAIL=1`, `BOTW_FIELD_BLACK_FAR_AMBIENT=1`, `BOTW_VOLUME_MASK_LIGHT_COLOR=0`) gives `64593` **`19.63 → 15.3646`** (`<=4: 21.99% → 26.99%`) and `67728` **`10.99 → 9.7258`** (`<=4: 22.57%`).
- Single-flag bisect on `64593`: only `BOTW_HAZE_LIVE` matters (live camera haze emitter particles; `0` → `18.90`, `wet_trunk 9.12 → 20.99`). It is what restores the golden diagonal god-ray on the right trunk (`wet_trunk 24.29 → 9.12`). `RADIAL_NORMAL`, `TRANSMITTING_CASCADES`, `NATIVE_SAMPLERS` change `64593` by `<0.01`. `BOTW_VOLUME_MASK_LIGHT_COLOR=1` is worse (`15.97`, `<=4: 7.76%`).
- Remaining `64593`: `fg_grass 26.31` (`+21/+27/+23`, Viewer grass is flat: ROI std `11` vs Native `26`, p5 `124` vs `82`, i.e. no dark blade bases/wet-dark blades), `palm_frond 20.17`, missing far-left fern (`x 0–160`, Native `86` vs Viewer `158`) and plants near Link (`x 800–960`).
- Faron runner (not committed): `scratch/run_faron_one.ps1 -Id <64593|67728> -Out <dir> [-EnvStr 'K=V;K2=V2']`, camera/time/moisture as in the F1-1 entry plus `--cloud-capture-state wiiu-cloud-state-<id>.json`, `--weather blueskyrain --warm-precipitation --temporal-cubemap --native-cubemap-filter --cube-no-feedback --cube-terrain-analyzer-diffuse --native-shadow-projection --field-grass-gbuffer --terrain-deferred`.

### Lane 3 (previous entry) — Faron Sunset (`64593` RainSunset / `67728` RainDusk — `F1-0 / F1-1` completed, 65%)
- Extracted exact cameras (`--projection 50,1,25000`, nearest place `tower14` at `74.6 m`), sun-inverted clocks, `Look 16.w` `air_moisture`, and `wiiu-cloud-state` (noting dynamic-res `640×368` padded Pre-Shading height in Faron rainforest), and baked `../local-evidence/assets/faron` (`tower14`, radius `1200 m`, 1106 tiles, 454 models, 134.8 s).
- **Key discovery**: Both `64593` (`18:54:29`, `air_moisture 36.4404%`) and `67728` (`20:38:57`, `air_moisture 42.5886%`) have `rain = 1.0` AND `cloud_ratio = 1.0` (`SKY_CLEAR`) — i.e., BotW's **`blueskyrain` (`BLUESKY_RAIN` sunshower, `FieldRain01BlueSky`)** weather, NOT overcast `rain`!
- RTX 4080 progression (`rain` → `bluesky` → **`blueskyrain --warm-precipitation`**):
  - **`64593` RainSunset `18:54:29`**: `49.05 → 22.33 → ` **`19.6348` MAE** (`<=4: 0.00% → 21.99%`, `sky_glow 8.33`, `far_cliff 6.74`, `palm_frond 24.68`, `wet_trunk 24.29`, `fg_grass 22.99`). Sky/clouds/cliffs match seamlessly; main remaining diffs are golden god-ray/Bloom spill on `wet_trunk` (`-28.5/-23.0/-16.3`), backlit `fg_grass` tips (`+14.6/+20.7/+18.7`), and one far-left fern plant.
  - **`67728` RainDusk `20:38:57`**: `31.18 → 14.02 → ` **`10.9958` MAE** (`<=4: 10.61%`, `sky_glow 6.42`, `palm_frond 9.68`, `wet_trunk 6.63`, `far_cliff 8.47`, `fg_grass 19.62`).

### Verified fixes landed in working tree (2026-12-12)
1. **Cubemap `SI-SKY-03` sun halo removal (`crates/render/src/fog.rs`)**:
   - Band-by-band comparison of `9648` `64×64` cubemap faces (`nativeSky.json.22944.64` vs `viewerTrace.json.401.64`)
     revealed 100% of the `-X / -Z / +Y` brightness excess (`1.48×–1.67×`) was our synthetic `SI-SKY-03` sun halo
     (`HALO_WIDE + HALO_CORE`) being rendered into cubemap faces because `spawn_sky_haze` only split
     `environment_capture` when `BOTW_CUBE_SKY_AMPLIFIER=1`.
   - Always split main-view (`layer(0)`) and cubemap (`CUBE_LAYER`) `SkyHazeDome`s and zero `params.halo` on
     `environment_capture`. Result: `13531` `16.00 → 15.44` (`water_R 27.70 → 26.00`), `10525` `11.26 → 11.07`.
2. **Oak tree canopy chalkiness (`crates/render/src/object_material.wgsl` + `BOTW_FOLIAGE_TRANSMITTING_CASCADES=1`)**:
   - Native `frame18691.rdc` (`EID 3999` G-buffer + `EID 9880` `field_leaf` PS 28) proved two root causes:
     (a) Viewer skipped cascade self-shadowing on transmitting foliage (`deferred_light.wgsl:261`), exposing the underside
     to unshadowed `S = 1.0` direct specular (`[69,88,66]` → `[31,57,24]` vs Native `[43,71,33]` with `BOTW_FOLIAGE_TRANSMITTING_CASCADES=1`);
     (b) `object_material.wgsl:510` left `albedo *= 1.0 + through + sheen` unclamped whereas Native `RT1` (`R8G8B8A8_SRGB`) clamps to `[0, 1]`.
   - Combined with cubemap halo fix + `BOTW_FOLIAGE_TRANSMITTING_CASCADES=1`:
     - **`18691` Night `21:30`**: **`6.4024` MAE** (`<=4: 52.04%`, signed `[-0.59, -0.07, 0.00]`, `left_hill 9.50 → 7.73`).
     - **`13531` Sunset `18:41:26`**: **`15.1423` MAE** (`sky 7.43`, `bridge 7.82`, `left_hill 18.00 → 16.57`, `water_L 13.71`, `water_R 26.02`).
     - **`31913` DawnRain `04:50`**: **`6.5199` MAE** (`<=4: 31.76%`).
   - **2026-12-12 `W2-4b` (`PS 28` translucent foliage `through` & transmission 2× factor fix in `crates/render/src/deferred_light.wgsl`)**:
     - Root cause of the remaining chalky white-gray sheet on backlit oak canopy (`18691` Night `21:30` `(210,20)`, `(276,18)`, `(317,97)`, `(217,83)`): Native `EID 9880` (`PS 28`, `field_leaf`) extracts bit 1 of `albedo.a * 255` (`R9i.y & 2` ∈ `{0, 2}`) and divides by `2.0` (`R127i.x = float(R9i.y & 2) / 2.0` ∈ `{0.0, 1.0}`), then multiplies both `spec` and `env` by `1.0 - R127i.x` (zeroing them on translucent foliage) and uses `0.15 * R127i.x` for shadowed/backlit transmission. `deferred_light.wgsl` previously had `1.0 - 0.5 * s.translucent` and `0.075 * s.translucent`, leaking 50% of grazing backlit moon specular (`F_L ≈ 0.34–0.50`) onto the lit upper canopy. With the exact `PS 28` factors, Native `(210, 20)` matches `HDR_out` to `0.0001` (`[0.0377, 0.1215, 0.0215]` vs `[0.0376, 0.1211, 0.0215]`).
     - Result (209/209 `render` unit tests passing, zero regression on Faron `64593`):
       - **`18691` Night `21:30`**: **`6.0432` MAE** (new all-time best!, `<=4: 55.31%`, `left_hill 7.57 → 6.22` with `signed = [-1.3, -0.5, +0.2]`, chalky canopy completely gone).
       - **`13531` Sunset `18:41:26`**: **`14.5982` MAE** (new all-time best!, `left_hill 12.31 → 11.55`, `sky 6.40`).
       - **`31913` DawnRain `04:50`**: **`6.6835` MAE** (new all-time best!, `<=4: 30.47%`).
        - **Water 1 (`--cube-terrain-analyzer-diffuse` + `--shadow-cascades 3,20,120 --native-shadow-projection` + `PS 28` fix — ✓ ACCEPTED · Phase 2 `2/3`)**: **`8699` `6.9769`** (`open_water 8.03`, `shallow_shore 5.93`, `fg_grass 5.45`), **`9648` `11.3798`** (`shallow_shore 9.00 → 8.29`, `open_water_L` delta halved to `+3.2/+5.1/+3.5`), **`10525` `10.9322`** (all-time best, first time `< 11.0`; switching from Viewer's default `32,64,200` ortho cascades to Wii U's `3,20,120` LiSPSM cascades eliminated ~85% of the grazing-slope shadow breakup in the top-left hillside, `17.166 → 16.975`).
        - **Water 2 (`PS 28` fix — ✓ ACCEPTED · Phase 2 `3/3`)**: **`13531` `14.5982`**, **`18691` `6.0432`** (`<=4: 55.31%`, oak canopy white-out gone), **`31913` `6.6835`**.
      - Batch execution note: solo batch (tight 2-line shader fix + Wii U `3,20,120` LiSPSM shadow verification on local RTX 4080).

3. **`8699` ThunderRain water rain-ripple normal steepening (`crates/render/src/look.wgsl` + `crates/render/src/fog.rs`)**:
   - Native `frame8699.rdc` (`EID 7769` `PS 141` + `EID 7783` `Shadow.y`) proved `scene_material[1].w = rain_ratio = 0.7775` and 9/9 lake pixels have `Shadow.y ∈ [0.537, 0.686]` (mean `0.583`, `wet_n ∈ [0.075, 0.373]`), actively steepening waves in `PS 25`.
   - `cloud_noise` mip 0 row 0 has 32 zeros (`u ∈ [0.5, 1.0)`), whereas authored mip 1 (`cloud_noise_mips.ron`, `32×32`) has no zeros (mean ~`0.48`). Previously `water_wetness_at` hardcoded mip 0 (`noise_at`) and `fog.rs` gated `cloud_noise_mips.ron` behind `BOTW_RENDERER_WETNESS_MIPS=1`, leaving `wet_n = 0` on >90% of the lake ("dead water").
   - Updated `water_wetness_at` to sample `noise_at_level` with `first_mip = min(1, last_mip)` and half-res 2× derivative footprint + `bias = 0.25` (matching Native `640×368` `PS 141`), and enabled `cloud_noise_mips.ron` by default in `fog.rs`.
   - Result on `8699` water (`x=400..1200, y=220..560`): `grad_y 1.26 → 2.04` (Native `2.38`), `grad_x 0.64 → 1.38` (Native `1.59`), `std [6.02, 6.66, 5.68] → [7.66, 8.33, 6.51]` (Native `[12.02, 12.52, 9.70]`). `cargo test --release --locked --offline -p render --bin render`: 209 passed, 0 failed.

### Next steps
1. **Active (`W1-4e`) — Fix overcast/rainy cubemap cloud coverage (`PS 449` vs `clouds.wgsl`)**:
   - Native `frame8699.rdc` `gsys_cube_map` (`rid 22944`) vs Viewer `published.cube0` proved why `8699` `open_water` is `[+4.0, +7.4, +6.6]` RGB8 too light: Native `face 2 (+Y)` is `[0.0573, 0.0831, 0.0581]` (`max 0.248`, 100% solid dark storm cloud cover) and `face 4 (+Z) top` is `[0.0913, 0.1330, 0.0797]` (`max 0.410`), whereas Viewer `face 2` is `[0.0930, 0.1339, 0.0889]` (`+63%`, dropping to `[0.0762, 0.1110, 0.0764]` / `+33%` with `BOTW_CLOUD_CAPTURE_CUBE=1`) and `face 4` leaks a `0.844` sun peak through cloud gaps. Same root cause as Hillside `85916` rain `+Y` cubemap excess.
   - Audit Native `frame8699.rdc` `PS 449` cloud draws (bound textures, `cDensity`/`cAlphaMul`/`cAlphaThreshold`, `texture_blend`, `scroll`, cubemap vs main-view) against `clouds.rs` / `clouds.wgsl`, fix, verify on `8699` + `85916`, then present for **Water 1 (`P2 1/3`)** + **Water 2 (`P2 2/3`)** acceptance.
   - **Findings so far (2026-12-12, `W1-4e`)**: (a) Native `8699` main-view cloud uniforms (`EID 8198/8202`: `alpha_threshold 0.8385`, `alpha_mul 5.669 = 0.9154/(1-0.8385)`, `density 0.5635`) match `clouds.wgsl:443`, so the cloud formula is not the bug. (b) This frame has **no cloud draw into the cubemap**: `EID 284–309` only write `rid 169686` (64×64 raw capture) with 6-index quads, and `EID 1345/1351` write only faces 0/1 of `rid 22944` — Native's cubemap is temporal and faces 2–5 (clouds, sun gaps) come from **earlier frames not in the capture**. So exact cloud phase in the cubemap cannot be audited from `frame8699.rdc` alone; compare against a capture that includes a full cube refresh (`frame123839.rdc` style) instead. (c) Raw cube Native vs Viewer: ground faces `0/3/5` Native G `0.183/0.170/0.171` vs Viewer `0.129/0.144/0.139` (Viewer ~25% **darker**), sky face `4 (+Z)` Native `max 0.37` vs Viewer `max 0.85` (sun peak through cloud gaps), face `2 (+Y)` Native `[0.065,0.094,0.070]` vs Viewer `[0.076,0.111,0.077]`. (d) `BOTW_CLOUD_CAPTURE_CUBE=1` applies `--cloud-capture-state` to the cubemap clouds: `8699` MAE `9.21 → 8.88`, still `open_water` `[+4.0,+7.4,+6.6]`; removing `--cube-no-feedback` worsens it to `10.88`. Not yet validated on `9648/10525/85916`, so it stays opt-in.
   - Scripts used (scratch, not committed): `inspect_8699_ps25_cube.py`, `dump_8699_native_cube.py`, `dump_8699_native_rawcube.py`, `inspect_8699_cloud_ps449.py`, `list_cubepass.py`.
2. Finish **Lane 3 (`Faron Sunset` `F1-2`)**: diagnose `64593` diagonal golden god-ray / Bloom on `wet_trunk` and `fg_grass` backlit tips, target `P2 3/3`.

Batch execution note: Dispatched `Foliage Shader Auditor` (`research` subagent) in parallel with RenderDoc `18691` canopy replay and `9648` cubemap face band analysis; no external workers used; no captures/assets shared externally.

Work in the **botw-renderer** repository on `rendering_deep_dive`. The
goal is to reproduce the Wii U rendering pipeline and image as closely as the
evidence allows, measure the cost of the resulting passes, and keep the
research reproducible. Use the [visual priority queue](docs/research/README.md#visual-parity-priorities)
to select the next high-impact difference. The 3D map
project and the Unity port are downstream work. Read [CLAUDE.md](CLAUDE.md)
for repository rules and [README.md](README.md) for general setup. Begin
each module with the [research index](docs/research/README.md) and its
[source catalog](docs/research/sources.md).

Follow [the parallel work and model budget rules](AGENTS.md#parallel-work-and-model-budget)
at the start of each research batch. Use `$multi-model-workers` where
available and record the workers that actually ran and what was accepted.

For optional external review use at most Neon Medium or Hydrogen High.
Never use Carbon. Earlier high-tier reviews are historical. Share only
the approved, anonymized summary. Record the observed result, selected
next test, pivot condition, and actual provider usage. Continue any
independent verification already in progress during the review.

Start with [the seven-item progress and remaining work table](docs/research/README.md#seven-item-progress-and-remaining-work).
Use the [experiment appendix](docs/research/experiment-appendix.md) for
comparison figures, failed hypotheses and the tests that resolved them.
Its figure links point to the ignored local `captures/research-figures/`
folder, which travels separately from the Git checkout.
For shader-only questions, start with the
[verified offline SPIR-V cache lookup](docs/research/wiiu-cemu-sessions.md#windows-vulkan-cache-cross-check).
Frame 85916 E13504 has both shader stages verified byte-for-byte.
The three target pairs are Tarrey day/night, hillside clear/rain and snow
night/day. **End-to-end acceptance is `3/3` (Snow passed 2026-12-09; Tarrey passed 2026-12-09; Hillside passed 2026-12-10)**.

## RTX 4080 Laptop Vulkan continuation, 2026-12-07 / 2026-12-08

NVIDIA GeForce RTX 4080 Laptop GPU (driver `616.92`, Vulkan, 12 GB VRAM,
i9-13900HX, 31.7 GiB RAM) runs the release renderer at ~13–20 s per
1280×720 frame with zero TDR or OOM events.

### Tarrey opaque writer attribution and occlusion negative control

- `tools/research/trace_tarrey_opaque_writers.py` and exact `PickPixel`
  binary search against `opaque-hdr.rgba16f-d32.bin` (`40/40 hdr_exact`)
  on fresh RTX 4080 RenderDoc captures confirm that 16/16 depth-matched
  native-class-4 / viewer-class-0 right-road `[864,384,960,480)` pixels
  in both 12902 night and 4188 day are written by forward
  `ObjectMaterial` (`object_material.wgsl`, 13/16 by the 396-index ×
  2-instance draw, SPIR-V `1f702809...`), while 4/4 viewer-class-4
  controls are written by deferred `compose`.
- Splitting `half_diffuse` before/after `authored_local_lights` isolates
  a single lamp draw (`TwnObj_Village_IchikaraLamp_B_01/IC_Po_OrangeRamp_I_00`,
  `(3945.89, 238.10, -1601.98)`, intensity 40) adding
  `+[0.21–0.38, +0.16–0.30, +0.08–0.15]` diffuse onto the road in both
  night and 17:30 day.
- Opt-in `BOTW_LOCAL_LIGHT_OBJECT_OCCLUSION=1`
  (`crates/render/src/local_light_occlusion.rs`, `local_light_fixture.rs`,
  `models.rs`; 6/6 unit tests passing) tests static-mesh 54-ray occlusion
  against the same build with exact D32: 12902 env MAE `6.58285 → 6.58190`
  (road `17.147 → 17.200`), 4188 env MAE `9.07466 → 9.07460` (road
  `11.575 → 11.588`), bit-identical on the 8 lamp-lit road pixels. This
  rules out indoor light bleeding through a front-facing opaque wall;
  keep opt-in only.
- `BOTW_AUTHORED_LIGHT_OBJECT_RECEIVERS=0` moves 12902 env `6.583 → 6.875`
  (road `17.147 → 16.113`) and 4188 env `9.075 → 9.268` (road
  `11.575 → 11.407`). Whole-frame 64×64 ranking of
  `tarrey-opaque-hdr-diagnostic/*-frozen-opaque-swap.png` shows night's
  largest gains at `[768,576)-(960,640)` (`13.0 → 2.5`) and
  `[128,256)-(192,320)` (`17.0 → 3.8`), while day's swap regression
  (`8.137 → 8.999`) is isolated to bottom-left `[0,576)-(128,720)`.

### Snow deterministic capture gate, VolumeMaskColor fix, and YFog+mip1

- **Deterministic cubemap warm-up (`BOTW_DETERMINISTIC_CAPTURE=1`)**:
  Two consecutive identical RTX 4080 runs of Snow night 133790 drifted by
  `0.8499` env RGB8 MAE across 538,318 pixels (`max_diff = 5`) because
  default cubemap `face_feedback` and `--native-cubemap-filter` temporal
  publication accumulated across variable async startup frames.
  `CubeWarmup` (`crates/render/src/cubemap.rs`, `cubemap/temporal.rs`,
  `capture.rs`) holds the cubemap and temporal accumulator at zero until
  `WorldReady` settles, then runs a fixed `CUBE_WARMUP_FILTERS = 100`
  filter schedule ending on the requested face (`cube_warmup_draws(face)`).
  Consecutive Snow 133790 A/A runs now agree to **`0.00000` env MAE**
  (9 of 649,800 pixels differ by 1 code; 99.9986% bit-exact).
- **Wii U `VolumeMaskColorNoUse` + `F` chromaticity bug**:
  Comparing native Wii U Snow day 142924 `E13225` (`VolumeMaskFog01`)
  PS `ufBlock_var[0] = (0.792000, 0.877656, 0.809512, 8.157458)` against
  viewer `EID 14756` `haze_palette = (1.000000, 0.805356, 0.455053, 8.157455)`
  showed exact 6-digit `.w` parity with a severe orange-red `.rgb` error
  causing `+16.4 R` upper-left bias. Per `docs/research/wiiu-render-cpu.md`
  (`0x0364b260`, `+0x3cc`), `VolumeMaskColorNoUse` falls back to
  `BgDifColor` (`light_color`) and row 0 multiplies by `F`
  (`sky.light_feature`, `(0.792, 0.9658, 1.32)` in Hebra). Opt-in
  `BOTW_VOLUME_MASK_LIGHT_COLOR=1` (`crates/render/src/postfx.rs`) removes
  the upper-left red bias and lifts 142924 4-code agreement from `47.02%`
  to `53.45%` (`+6.43%`, `p90: 13 → 12`, `MAE: 4.992 → 4.911`), with zero
  night regression. Follow-up: parse `VolumeMaskColorNoUse` per palette in
  `crates/botw-formats/src/env.rs` and always apply `sky.light_feature`.
- **Zero-drift paired Snow results** (using `sky/cloud_noise_mips.ron`,
  phase-aligned Turf fixture `summary_sample_shift_m = [0.01575, 0.01481]`
  from native `frame142924.rdc` E5107–E5329, `BOTW_FIELD_BLACK_FAR_AMBIENT=1`,
  `BOTW_VOLUME_MASK_LIGHT_COLOR=1`, `BOTW_DETERMINISTIC_CAPTURE=1`):
  - **Snow night `133790`** (without YFog): **`3.7375` env MAE** (previous
    selected `3.9111`, `-0.174`), `<=4` agreement **`56.32%`** (`+1.35%`),
    `p90 = 9.0`. Signed bias `[-1.514, -0.709, +2.133]` (`B - R ≈ +2.7..+3.8`
    cooler/bluer than native across all regions, visually noticeable on the
    left snow slope — primary open item before 1/3 acceptance).
  - **Snow day `142924`** (with `BOTW_EXPERIMENT_HEIGHT_FOG_YFOG=rgba-range`
    and `BOTW_OBJECT_HEIGHT_FOG_MIP1=1`): **`4.6103` env MAE** (previous
    selected `4.8097`, `-0.199`), `<=4` agreement **`57.17%`** (`+8.94%`),
    `p90 = 12.0`, right cliff **`0.915` MAE**, canyon gap **`2.563` MAE**.
  - On 133790, `YFog=rgba-range` + `mip1` also cuts right cliff `3.994 → 1.939`
    (`mip1` alone `-0.02914`), but shifts full-frame night `-2.5` codes darker
    (`4.258`). `--cube-no-feedback` is cleanly falsified on Snow night
    (`3.750 → 7.591`). Acceptance remains 0/3 pending Snow night cool/warm
    color-balance resolution.

### Active checkpoint (2026-12-08 23:35): S4 + S5 complete, ready for S6

- **Working tree state (2026-12-09 00:41)**: Branch `rendering_deep_dive` (HEAD `2b35676`). Two
  uncommitted, verified production fixes:
  1. `crates/render/src/sky_lut.rs`: Wii U `cEffectiveBelowHorizon = 0.0` below-horizon clamping (6/6 `sky_lut` release unit tests pass).
  2. `crates/render/src/clouds.wgsl`: World-origin-centered cloud dome ray-frustum intersection (`dome_hit(eye, dir, ...)` + `depth = dot(world - view.world_position, ...)`), matching Native Wii U `cScaleMat` (zero world translation, proved via `EID 984/988` in `frame133790.rdc` and `EID 960/964` in `frame123839.rdc`).
  - `target/release/render.exe` is rebuilt with both fixes.
- **Local Windows toolchain & paths** (for immediate continuation by any agent):
  - Rust toolchain: `C:/Users/111/.codex/visualizations/2026/10/31/01a191ab-5402-7f72-b578-e7fd843cee60/_toolchains/rust`
    (`RUSTUP_HOME=$rust/rustup`, `CARGO_HOME=$rust/cargo`, `PATH=$rust/cargo/bin;$PATH`).
  - Shared release target cache (fast ~15–30 s incremental release test/build;
    use `--release` for `cargo test` too so Bevy does not cold-compile debug):
    `CARGO_TARGET_DIR=C:/Users/111/.codex/visualizations/2026/10/31/01a191ab-5402-7f72-b578-e7fd843cee60/botw-renderer-deep-dive/target`;
    copy `$cache/release/render.exe` to `target/release/render.exe`.
  - Python: `C:/Users/111/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe`.
  - Snow assets: `..\local-evidence\assets\snow`; baselines:
    `..\local-evidence\reference\baselines\cemu-rain-followup-2026-11-27T16-08-33Z\*frame{133790,142924}.presented.png`.
  - RenderDoc replay wrapper: `.\tools\research\run_renderdoc_replay.ps1 -RenderDoc 'C:\Program Files\RenderDoc\qrenderdoc.exe' ...`.
- **S4 (Snow `133790` full-chain attribution — complete)**:
  - Native `EID 978` exact clock is **`04:01:31.871`** (with `BOTW_CAPTURE_CUBE_WITHOUT_CLOUDS=1`
    + `BOTW_EXPERIMENT_HEIGHT_FOG_YFOG=rgba-range` + `BOTW_OBJECT_HEIGHT_FOG_MIP1=1`,
    Snow `133790` reaches **`3.5593` env MAE / `63.98% <=4` / `p90 = 9.0`**,
    signed `[-2.297, -2.162, +0.517]`, `B-R = +2.814`).
  - Cleared: Native Bloom chain (`EID 14063/14074/14085` gather weights identical
    to Viewer `PostFx::blend_constants()`) and `LightAnalyzer` (`11964_vs`
    `textureUnitVS0[1] = [3.6875, 0.5, 0.7969]` vs Viewer `[3.652, 0.5, 0.8]`, `<1%`).
  - Three isolated divergences:
    1. `sky_lut.rs` below-horizon (`sy < 128`): Native `EID 145` has
       `cEffectiveBelowHorizon = 0.0` (clamps Bruneton lookup to `mu_horizon`
       upper-sky branch while keeping `alpha = 0` and unclamped `g`), whereas
       Viewer took the ground branch (200–398× too dark in R).
    2. Cubemap `face2 (+Y)` opaque zenith cloud hole: Viewer `res101 mip5_8x8`
       `[0.0513, 0.0859, 0.0801]` vs Native `PS7 mip3_8x8` `[0.0889, 0.1289, 0.1191]`,
       directly causing `-21%..-24% R` `PreShading` diffuse deficit on `left_slope`
       and `lower_snow` (`43%` of frame).
    3. Right ridge `[896,192,960,320]` (#1/#3 worst tiles, `MAE 9.33`,
       `signed [-13.9, -7.6, -5.7]`): Native `EID 13805` (`VolumeMaskAdd01test`,
       `24x20` particles -> `ResourceId::1551598` -> `EID 13868`) adds warm haze
       `[0.1168, 0.1445, 0.1378]`, whereas Viewer `EID 16788` outputs `[0, 0, 0, 1]`.
- **S5 (`sky_lut.rs` below-horizon fix + 4-arm RTX 4080 A/B — complete)**:
  - Fixed `Lookup::at` in `crates/render/src/sky_lut.rs` to match Wii U
    `cEffectiveBelowHorizon = 0.0` (unit test `below_horizon_clamps_to_upper_sky_horizon_with_zero_alpha`
    added, 6/6 pass).
  - RTX 4080 4-arm A/B (`yfog=rgba-range` + `object_mip1=1`, `04:01:31.871` / `09:06:03.814`):
    - `133790` clouds: `MAE 3.95491`, `<=4 56.33%`, `p90 10.0`, `signed [-2.683, -3.023, -0.412]`, `B-R +2.271`.
    - `133790` noclouds: `MAE 3.56021`, `<=4 63.95%`, `p90 9.0`, `signed [-2.298, -2.163, +0.531]`, `B-R +2.829`
      (pre-fix `3.55926 / 63.98%`; `sky_top` alone is `signed [-1.928, -1.345, +0.874]`, `B-R +2.801`).
    - `142924` clouds: `MAE 4.61029`, `<=4 57.17%`, `p90 12.0` (bit-exact, zero regression).
    - `142924` noclouds: `MAE 4.63321`, `<=4 56.28%`, `p90 12.0`.
  - **Key takeaway**: `sky_lut.rs` fix is faithful to Wii U with zero regression,
    and cleanly **falsifies** below-horizon LUT darkening as the cause of the
    global `B-R ≈ +2.8` cool shift on `133790` (even `sky_top` above the horizon
    carries `B-R = +2.801`).
- **Next step — S6 (in progress; Stage A RenderDoc diff complete 2026-12-09 00:04)**:
  - **Completed S6-A (`s6-native-133790.json` vs fresh `04:01:31.871 + noclouds + yfog=rgba-range` `viewer-133790-s6_capture.rdc` -> `s6-viewer-133790.json`)**:
    - **Bit-exact / ~1% cleared**: `PS13` fog (`low_snow` `[0.023438, 0.040527, 0.039062]` exact to 6 digits; `L1` `[0.027100, 0.046387, 0.044922]` vs `0.045898`), `look_row0` (`YFog`, `adhoc` fog, `sun_dir` exact), `sky_R` (`[0.1121, 0.1920, 0.1899]` vs `[0.1113, 0.1895, 0.1875]`), `sky_M` pre-puff (`[0.0970, 0.1686, 0.1648]` vs `[0.0996, 0.1699, 0.1641]`), `face0/1/3/4/5` of cubemap, `display` (`ufBlock_var[0] = [0.99, 0.18, 0.875, 0.0625]`, no 3D LUT), and `low_snow` `compose` Blue channel (`0.084045` vs `0.083984`).
    - **Only 2 real discrepancies remain on Snow `133790`**:
      1. **`face2 (+Y)` zenith irradiance**: Native `ResourceId::33964` `face2 mip0 (32,32)` = `[0.0820, 0.1406, 0.1406]` (`mip3_8x8` = `[0.0889, 0.1289, 0.1191]`), whereas Viewer `noclouds` `mip0 (128,128)` = `[0.0405, 0.0723, 0.0723]` (`0.50×`, `mip5_8x8` = `[0.0576, 0.0967, 0.0898]`) and Viewer `with clouds` `mip0 (128,128)` = `[0.0139, 0.0227, 0.0254]` (`0.17×`, because `clouds.wgsl:234` `depth = dot(world, -view_forward)` spikes on `+Y` and `clouds.wgsl:424` `adhoc` fog drops to `0` at `up = 1.0`). Via `deferred_light.wgsl:512` (`c_sat` amplification), this single `face2` deficit explains the entire `PS10` diffuse R/G shortfall (`low_snow` `[0.0444, 0.1777, 0.1523]` vs `[0.0537, 0.2012, 0.1523]`; `L1` `[0.1465, 0.3203, 0.2891]` vs `[0.1875, 0.3750, 0.3125]`).
      2. **`r_ridge [896,192,960,320]` (`MAE 9.33`, `-13.9 R`)**: Native `EID 13805` is a reduced-buffer **wind-blown `FieldHaze_Plus` / snow haze emitter** (`na=35..45 m, fa=90..110 m`, 20 instances -> `ResourceId::1551598` `[0.1162, 0.1442, 0.1377, 0.5991]`), NOT `VolumeMaskAdd01test`.
  - **Completed S6-B (world-origin-centered cloud dome fix — MAJOR BREAKTHROUGH 2026-12-09 00:41)**:
    - Live `face2 (+Y)` RenderDoc trace on `frame123839.rdc` (`EID 954/960/964`, `face2-tail-123839.json`, `face2-clouds-123839.json`) plus `EID 984` vertex/index buffer inspection (`dome-rings-984.json`) proved that Native Wii U's cloud dome is **fixed at world origin `(0, 0, 0)`** (`ModelView` translation = `-camera_pos`), NOT centered on the camera (`wiiu-sky-resources.md:363` had noted "camera position, not checked").
    - In Hebra (`4.62 km` NW of origin), looking straight up hits the dome's side (`n.y ≈ 0.726` on lower layer -> `f = 0.566` adhoc fog -> `[0.078, 0.134, 0.133]`, matching Native `face2 (32,32) = [0.083, 0.141, 0.141]` and the NW→SE gradient), whereas Viewer's camera-centered dome hit the apex (`n.y = 1.0`, `f = 0.0`, `[0.0139, 0.0227, 0.0254]`).
    - Fixed `dome_hit` and `dome_vertex` in `crates/render/src/clouds.wgsl` (`scratch\snow-rtx4080-world-dome\`):
      - **Snow Night `133790` (WITH stock cubemap clouds, NO `noclouds` workaround!)**:
        - **MAE: `3.9549 → 3.1523` (`-0.8026`)** (beats `noclouds` `3.5589` by `-0.4066`!).
        - **`<=4` agreement: `56.33% → 72.57%` (`+16.24%`!)**, `p90 = 9.0`, `signed = [-1.212, -0.274, +1.817]`.
        - Regions: `sky_top` `2.009` (`87.09% <=4`), `left_slope` `5.285 → 3.316` (`27.43% → 69.08%`), `lower_snow` `5.936 → 4.645` (`28.91% → 56.10%`, `signed R = -0.216`), `right_cliff` `2.675` (`76.69%`).
      - **Snow Day `142924` (WITH stock cubemap clouds, `09:06:03.814`)**:
        - **MAE: `4.6103 → 4.5988` (`-0.0115`)**, **`<=4`: `57.17% → 57.46%` (`+0.29%`)**, `p90 = 12.0` (both frames improved, zero regression!).
  - **Committed & pushed milestone (`10b1a05` on `rendering_deep_dive`, 2026-12-09 00:45) — Snow `1/3` ACCEPTED**:
    - Snow `133790` (`3.1523` / `72.57%`) and `142924` (`4.5988` / `57.46%`) passed visual review ("肉眼难辨", **1/3 accepted**).
    - **Snow polish backlog (logged for future refinement, non-blocking for 1/3)**:
      - `133790` night: small global `+1.82 B` cool residual (`signed = [-1.21, -0.27, +1.82]`) and `r_ridge [896,192,960,320]` stochastic `FieldHaze_Plus` puff (`EID 13805`).
      - `142924` day: `p90 = 12.0` (remaining small foliage/shadow/haze residuals).
- **Active phase — Tarrey `T5` (RTX 4080 breakthrough 2026-12-09 01:20)**:
  - **T5-1 (`VolumeMaskColorNoUse` + `F`)**: Implemented per-palette `VolumeMaskColorNoUse` parsing in `crates/botw-formats/src/env.rs` (zero schema change to `env_params.ron`) and unconditional `sky.light_feature` (`F`) multiply in `crates/render/src/postfx.rs` (`4/4` `postfx` release tests pass).
  - **Official Tarrey RTX 4080 recipe**: Restored the full official Tarrey recipe (`Run-TarreyMapleWind.ps1` + `cross-fixture-{4188,12902}.json` + `--cube-origin` + `--cube-terrain-analyzer-diffuse` + `--native-cubemap-filter` + `BOTW_OBJECT_WIND=1` + `BOTW_FIELD_UPPER_LEFT=1`), dropping the RTX Tarrey baseline from `6.561 / 9.098` to `5.674 / 8.280`.
  - **T5-2 (`object_material` `v_cls=0` vs `terrain_gbuffer` `v_cls=4` parity + `4188` `VolumeMaskFog01`)**:
    - G-buffer class breakdown proved `42.1%` (`273,246` px) of Tarrey renders through forward `object_material.wgsl` (`v_cls=0`) matching Native `n_cls=4` deferred surfaces, and `object_material.rs`/`.wgsl` was missing both `FIELD_ADHOC_CAPTURE_4188` and `FIELD_BLACK_FAR_AMBIENT` (and `BOTW_OBJECT_HEIGHT_FOG_MIP1=1` was unset).
    - Wiring `FIELD_ADHOC_CAPTURE_4188` + `FIELD_BLACK_FAR_AMBIENT` into `object_material.rs`/`.wgsl` **cut `4188` Day `v_cls=0` opaque linear HDR MAE nearly in half** (`0.0804 → 0.0418` at `120–250m`, `0.0746 → 0.0363` at `250–1000m`, `0.0742 → 0.0541` at `20–50m`; `right_window` `V/N` `1.74x → 1.22x`), eliminating the `+15 G` cyan wash across cliffs, houses, and fences.
    - Fixing object adhoc fog unmasked that `4188` Day had post-opaque `VolumeMaskFog01` completely OFF (`[0, 0, 0]` vs Native `[+0.073, +0.085, +0.032]` on `cliff_384_192`). Enabling `BOTW_HAZE_LIVE=0.35` + `BOTW_CAMERA_MASK_WARMUP=240,6a69a5b8` + `BOTW_CAMERA_MASK_WIND_HISTORY=0:1.61183834,1.69372356,-0.707106769,0.707106709` + `BOTW_OBJECT_HEIGHT_FOG_MIP1=1` together with `object_material` parity dropped **`4188` Day to `8.0157` env MAE** (`<=4: 18.67%`, `p90: 25.0`, new all-time best, beating Intel `8.1373` even without `wiiu-cloud-state-4188.json`!) and improved **`12902` Night to `5.5920` env MAE** (`<=4: 47.25%`, `p90: 18.0`).
  - **Next actions for Tarrey `T5-3`**:
    1. **12902 Night (`5.5920`)**: Top 2 worst tiles are `right_window [1152,288,1248,384]` (`MAE 13.41`, `V_op/N_op = [1.95, 1.50, 1.34]`, window emission + lamp) and `right_road [864,384,960,480]` (`MAE 12.21`, `road_v_cls0` `+16.56 R` cooking-pot local light vs `road_v_cls4` exact match `V/N = [0.975, 1.015, 1.033]`).
    2. **4188 Day (`8.0157`)**: Uniform `+3.29 R, +4.97 G, +2.77 B` (`postfx-input` `V/N = [1.049, 1.071, 1.049]`, `VolumeMaskFog01` `1.16x` vs Native) — inspect Native `frame4188.rdc` `VolumeMaskFog01` intensity and `v_cls0` `+6%` opaque HDR offset.
  - **Batch delegation note**: Solo batch (tight serial RTX 4080 GPU render + local private HDR readback loop).

### Tarrey `T5-3a` (GTX 1660 SUPER Vulkan continuation, 2026-12-09)

- **Environment & tooling**: NVIDIA GeForce GTX 1660 SUPER (driver `576.52`, Vulkan, 6 GB VRAM) renders 1280×720 Tarrey frames in ~38–42 s with zero OOM/TDR. Updated `tools/research/run_renderdoc_replay.ps1` for Windows PowerShell 5.1 compatibility (`.Arguments` / `taskkill /T /F` fallback alongside PS 7+).
- **Parallel delegation**: Dispatched read-only `Shader Parity Auditor` subagent (`research`) to audit `object_material.wgsl` (`v_cls0`) vs `terrain_gbuffer/lighting.wgsl` (`v_cls4`) and `VolumeMaskFog01` (`particles.wgsl` + `postfx.rs`) while staging Tarrey data and compiling release `render.exe`. Accepted findings: no local-light double-counting in `object_material.wgsl`; confirmed `local_lights(...)` is zero in Tarrey; isolated `em_Glass_IchikaraHouse_A_Emm*` sRGB/linear mismatch and `haze_palette` chain.
- **12902 Night (`T5-3a` — linear-light window emission resolved)**:
  - Reproducing T5-2 on GTX 1660 SUPER (without `cross-fixture` / `BOTW_OBJECT_WIND`): `12902` env MAE `5.9743` (`<=4: 46.72%`, `signed = [+1.381, +0.852, +2.600]`). Three of the top 5 worst 64×64 tiles (`#3 [704,256]`, `#4 [128,256]`, `#5 [1152,256]`, `MAE 16.0–17.6`) were the Tarrey house windows (`V/N = 2.60×–3.39×` in linear HDR, causing massive bloom onto the surrounding blue wall while wall pixel `(1160,340)` was already exact `0.1137` vs `0.1152`).
  - Root cause: `assets/tarrey/models/TwnObj_Village_Ichikara_A/em_Glass_IchikaraHouse_A_Emm{2,3}-rgb_Glass_IchikaraHouse_A_Emm-rgb.ktx2` in `botw-tarrey-private-data.zip` still carried pre-fix sRGB-encoded products in `vkFormat=37` (`R8G8B8A8_UNORM`). Patching those two KTX2 headers to `vkFormat=43` (`R8G8B8A8_SRGB`) in an isolated overlay (`winlin12902`) drops **12902 env MAE `5.9743 → 5.7124` (`-0.2619`)**, lifts **`<=4: 46.72% → 48.79%` (`+2.07%`)**, cuts signed R bias in half (`+1.381 → +0.692`), drops all three window tiles out of the Top 8, and brings window HDR `V/N` from `2.60–3.39×` to `1.16–1.46×` (zero 4188 day regression since `exposure = 1.0`).
  - Remaining #1 non-wind tile on 12902 is the fountain stone pedestal `[896,384,960,448)` (`MAE 19.832`, `signed [+22.05, +13.27, +11.71]`): `BOTW_LOCAL_LIGHT_OBJECT_OCCLUSION=1` is a no-op (`5.9743 → 5.9728`, pedestal `19.769`), while `BOTW_AUTHORED_LIGHT_OBJECT_RECEIVERS=0` drops pedestal R bias `+22.05 → +6.11` (`MAE 14.529`) at the cost of darkening the lamp canopy `[1088,64,1152,128)` (`MAE 29.961`). Next: trace why native `E10950` (`IC_Po_OrangeRamp_I_00`) does not add `+0.0495 R` onto pedestal `(920,435)` while still lighting the canopy.
- **4188 Day (`T5-3b` — `VolumeMaskFog01` cleared; near cubemap ambient excess isolated)**:
  - Fresh `baseline2/4188.reduced-haze.rgba16f` vs `native-4188-lavapipe-road-reduced-bracket/reduced.bin` clears `VolumeMaskFog01` after `774ece1`: viewer full mean `[0.0555, 0.0597, 0.0245]` vs native `[0.0639, 0.0671, 0.0291]` (chromaticity within 2%, slightly *below* native).
  - Splitting depth-matched `opaque-hdr` by native luminance and depth band proves sunlit `v_cls=0` (`bright >= 0.4`, 67,847 px) is exact (`V/N = [1.008, 1.000, 1.001]`) and far `z >= 120 m` is exact (`V/N = [1.020, 1.019, 1.035]`), whereas **shadowed pixels (`dark < 0.15`) inside `z < 120 m`** carry an identical **`+[0.033 R, +0.026 G, +0.011 B]` (`+22–35%`)** excess on **both** `v_cls=0` (`78,697 px`) and `v_cls=4` (`42,520 px`).
  - Matches `4188.raw.cube0` being `1.31×–1.41×` brighter than native (`[0.4168, 0.3561, 0.2043]` with `--cube-no-feedback` vs native `[0.3179, 0.2754, 0.1635]`); `--cube-no-feedback` only moves 4188 `8.8718 → 8.7751` (`-0.097`) and 12902 `5.7124 → 5.7349`. Next: inspect why unshadowed cubemap face shading (`cubemap.rs` `shadow_maps_enabled: false` / sky+sun in `face1 (-X) = [0.594, 0.489, 0.263]`) over-brightens `4188.raw.cube0` by ~`1.31×`.
- **Engine-wide cubemap rim-light bug fix (`T5-3c`, `crates/render/src/deferred_light.wgsl`)**:
  - `Cubemap & LocalLight Auditor` (`research` subagent) found that `edge()` in `deferred_light.wgsl:202` lacked a `#ifdef DEPTH_PREPASS` guard (unlike `field_ssao()` right below it). Because the 6 cubemap face cameras have no `DepthPrepass`, `scene_depth()` returned `0.0` → `scene_position()` projected to infinity → `saturate(0.029 * fovy * e) = 1.0`, forcing `rim = 1.0 + 2.0 * (N·L)^2` (up to `3.0×` diffuse!) on **every terrain and object pixel in all 6 cubemap faces**.
  - Guarding `edge()` to return `0.0` when `DEPTH_PREPASS` is undefined (with regression test `rim_edge_requires_depth_prepass` in `crates/render/src/cubemap.rs`) improves **both** Tarrey clocks immediately (GTX 1660 SUPER, `BOTW_DETERMINISTIC_CAPTURE=1`):
    - **4188 Day**: env MAE **`8.8718 → 8.6145` (`-0.2573`)**, `<=4: 17.98% → 19.38%` (`+1.40%`), signed `[+3.268, +4.274, +3.236] → [+1.822, +3.689, +2.983]`; `raw.cube0` drops `[0.4504, 0.3879, 0.2234]` (stock) → **`[0.3770, 0.3430, 0.1982]`** (`face0` `-20%`, `face3` `-19%`, `face5` `-22%`); shadowed `v_cls=0` excess drops `+0.0324 → +0.0244`, while sunlit `v_cls=0` is **`V/N = [1.003, 0.997, 0.999]`**.
    - **12902 Night** (stacked on `winlin12902`): env MAE **`5.7124 → 5.6179` (`-0.0945`; `-0.3564` total from `5.9743`)**, `<=4: 48.79% → 49.42%`, signed **`[-0.034, -0.126, +1.981]`** (R & G biases zeroed); `raw.cube0` blue mean reaches **`0.0620`** vs native **`0.0616`** (`0.6%` exact); pedestal `[896,384,960,448)` drops `19.832 → 18.482`.
  - **Next (`T5-3d`)**: (1) Test `BOTW_HAZE_LIVE=0.30` vs `0.35` on 4188 (uniform `sky` & `right_wall` `1-A` ratio is `1.16–1.18×`) + inspect remaining `4188.raw.cube0` (`0.377` vs `0.318`, unshadowed sun / object cubemap path); (2) trace 12902 pedestal `(3949.31, 233.89, -1598.71)` (`6.33 m` from `IC_Po_OrangeRamp_I_00`) local-light gate/intensity.
- **Tarrey `T5-3d` controlled falsifications & regional breakdown (GTX 1660 SUPER, 2026-12-09)**:
  - `BOTW_HAZE_LIVE=0.30` is bit-identical to `0.35` on 4188 (`8.6145`; ELink `"濃度:VFog"` is a threshold trigger, not a linear scale); `BOTW_HAZE_LIVE=off` regresses 4188 `8.6145 → 9.4857` (`-0.8712` net gain from `VolumeMaskFog01`). On uniform regions of 4188 `reduced-haze`, `1-A` is `1.187×` on `sky` (`0.2543` vs `0.2142`) and `1.145×` on `right_wall` (`0.0269` vs `0.0235`), pointing to unit-0 `volume_mask` amplitude rather than `BOTW_HAZE_LIVE`.
  - Exact clock `17:29:39.957` moves 4188 `8.6145 → 8.6086` (`-0.006`).
  - `BOTW_CUBE_OBJECT_ANALYZER_DIFFUSE=1` (falsified & reverted): 4188 `8.6145 → 8.6415`, 12902 `5.6179 → 5.6239`.
  - `BOTW_CUBE_SKY_AMPLIFIER=1` (falsified): 4188 `8.6145 → 9.3921`, 12902 `5.6179 → 5.6995`.
  - Regional breakdown of `edgefix` (without `cross-fixture` / `BOTW_OBJECT_WIND`):
    - **12902 (`5.6179`)**: `sky_top` `1.99` (`82.5% <=4`), `far_cliffs` `2.42` (`77.3%`), `center_houses` `4.33` (`56.4%`), `right_house` `5.03` (`51.1%`), `left_house` `5.61` (`46.6%`); remaining outliers are `planter_ped` (`14.88`, `2.58 m` from `E12706` / `6.33 m` from `E10950`; `y=430` scan shows `dR = +0.035..+0.042` on `x=920..960` at `z=16.0 m` vs native `N_R ≈ 0.010`, while `x=900` & `x=980` match) and missing `cross-fixture` grass (`fg_ground` `7.84 / 8.72`).
    - **4188 (`8.6145`)**: `VolumeMask Amplitude Auditor` (`research` subagent) verified `volume_mask.rs`/`volume_mask.wgsl` and `live_haze_mask`/`live_haze_effect` match Wii U (`0.000159` opacity MAE with native mask); the `1.15–1.19×` `1-A` excess on uniform `sky`/`right_wall` is `VolumeMaskAdd01test` mask-attenuation history, not a shader bug. Remaining 4188 gap is `raw.cube0` (`0.377` vs `0.318`, unshadowed sun in cubemap) + missing `cross-fixture` grass & maple wind (`MAE 19–21` on 5 tiles).
  - **Handoff to RTX 4080 machine — COMPLETED (2026-12-09 23:05, `HEAD = 1739494`)**:
    1. **Full RTX 4080 Tarrey recipe on `HEAD` (`a700325` `edge()` cubemap fix + `em_Glass_IchikaraHouse_A_Emm{2,3}` `vkFormat 37→43` overlay + `cross-fixture-{4188,12902}.json` + `BOTW_OBJECT_WIND=1` + `VolumeMaskFog01` + `BOTW_DETERMINISTIC_CAPTURE=1`) — NEW ALL-TIME RECORDS**:
       - **Tarrey Night `12902`**: **`5.1751` env MAE** (`5.5920 → 5.1751`, `-0.4169`), **`<=4`: `50.92%`** (broke 50%!), `p90 = 18.0`, **`signed = [+0.048, +0.401, +1.843]`** (R bias zeroed; `v_cls0_n_cls4` = `4.59` MAE / `54.8% <=4`, `v_cls0_n_other` = `4.00` MAE / `60.6% <=4`, `right_window` cleared out of top 6).
       - **Tarrey Day `4188`**: **`7.7307` env MAE** (`8.0157 → 7.7307`, `-0.2850`, broke 8.0 for the first time!), **`<=4`: `20.13%`**, `p90 = 25.0`, `signed = [+1.874, +4.410, +2.508]` (`v_cls0_n_cls4` = `6.90` MAE / `27.0% <=4`, `v_cls0_n_other` sky/foliage = `9.19` MAE).
       - Visual quads generated (`tarrey_12902_t5_3_head_quad.png`, `tarrey_4188_t5_3_head_quad.png`) and presented for `2/3` visual review.
    2. **Native `frame12902.rdc` `E10950` (`IC_Po_OrangeRamp_I_00`) RenderDoc audit (`audit-12902-e10950.json`)**:
       - Confirmed `E10950` adds `0.0000` to pedestal `(460, 217)` (`[0.01978, 0.09570, 0.02637]` unchanged) while lighting lamp canopy `(560, 48)` (`[0.106, 0.154, 0.060] → [6.5625, 5.3125, 2.625]`).
       - Native `E10950` `textureUnitPS2` (`ray_cube`, 3×3×6 `R8_UNORM`, `cap = 20 m`) shows `face 3 (-Y)` all `<= 6.27 m` (`[6.2, 0.39, 0.24 / 5.33, 3.14, 5.57 / 5.96, 5.25, 6.27]`) and `0.16–0.39 m` self-housing hits on all 6 faces; testing two-sided `trace_triangles(..., false, ...)` with `BOTW_LOCAL_LIGHT_OBJECT_OCCLUSION=1` moved 12902 only `5.1751 → 5.1731` (pedestal `signed R: 8.65 → 8.21`, reverted), confirming the remaining pedestal glow needs `ray_cube` / `CookSet` light-source attribution rather than `backface_cull`.
    3. **Tarrey `T5-4` — BOTH remaining targets resolved (2026-12-09 23:31)**:
       - **Parallel delegation**: Dispatched read-only `Cubemap & LocalLight Parity Auditor` (`research`) to audit `cubemap.rs` + `local_light_fixture.rs` + `lighting.wgsl`; confirmed `ray_cube` WGSL formula matches Native variant 102 bitwise (built-in `+2.0 m` bias means `0.24 m` lamp housing hit occludes `6.33 m` pedestal while `6.27 m` terrain hit does not) and identified `in_cube_map()` / `square-viewport` interactions.
       - **Fix 1 — `4188` Day `ObservedMoisture=true` (`--air-moisture 16.20297`)**: Native `frame4188.rdc` cubemap RenderDoc dump (`audit-4188-cube.json`, `ResourceId::12343`, `all_mean = [0.3175, 0.2794, 0.1662]`) revealed that leaving `ObservedMoisture = false` on `4188` flooded the sky and all 6 `256×256` cubemap faces with high default moisture (`face 2 +Y` `1.30×`, `face 1 -X top` `1.23×`). Enabling `--air-moisture 16.20297` dropped `4188.raw.cube0` `[0.3770, 0.3430, 0.1983] → [0.3620, 0.3136, 0.1934]` (`face 5 -Z` 1% exact, `face 4 bot` 1.4% exact; `far v_cls0` 0.2% exact, `sunlit v_cls0` 1% exact) and cut **`4188` Day env MAE `7.7307 → 7.1395` (`-0.5912`, `<=4: 20.13% → 28.93%`)**.
       - **Fix 2 — `local_light_fixture.rs` `RenderLayers` occlusion bug (`BOTW_LOCAL_LIGHT_OBJECT_OCCLUSION=1`)**: `build_blocker_meshes` queried `Without<RenderLayers>`, which accidentally excluded 100% of `in_cube_map()` Tarrey houses, lamp posts, and stone planter walls (`RenderLayers::from_layers(&[0, 1])`). Replacing `Without<RenderLayers>` with `Option<&RenderLayers>` (keeping layer-0 entities, preserving `front_only = true` so bulbs inside lantern cages still light upward canopies) improved **both** Tarrey frames on RTX 4080 (`BOTW_DETERMINISTIC_CAPTURE=1`):
         - **Tarrey Night `12902`**: **`5.1259` env MAE** (`5.1751 → 5.1259`, new all-time best!), **`<=4`: `51.18%`**, `p90 = 18.0`, `signed = [-0.265, +0.261, +1.797]`; pedestal `road [864:960,384:480]` dropped **`14.476 → 12.288` (`-2.19`)** with `signed R: +8.653 → -1.053` (orange pedestal glow eliminated while preserving lamp canopy).
         - **Tarrey Day `4188`**: **`7.1288` env MAE** (`7.7307 → 7.1288`, `-0.6019`, new all-time best!), **`<=4`: `29.03%`** (`+8.90%`), `p90 = 25.0`, `signed = [-0.344, +1.448, +2.673]`; `road [864:960,384:480]` dropped **`11.097 → 10.674`** (`signed R = -0.020`).
       - **Tarrey `2/3` ACCEPTED (2026-12-09 23:48) + `terrain_material.wgsl` `NORMAL_NEAR = 1.0 / NORMAL_FAR = 0.5`**:
         - User visual review caught flatter foreground road relief in `4188` `[740..950, 550..710]`. Native `frame4188.rdc` G-buffer export (`audit-4188-fg-gb`) proved albedo std matched (`7.31` vs `7.53`, `corr=0.69` at `dy=+2`), while bare-terrain `RT3 Normal` was `1.54×` weaker in std and `2.27×` weaker in gradient (`1.79` vs `4.06`) because `terrain_material.wgsl` hardcoded `NORMAL_NEAR = 0.5 / NORMAL_FAR = 0.25` (`SI-LGT-20`).
         - Restoring `NORMAL_NEAR = 1.0 / NORMAL_FAR = 0.5` lifted bare-terrain `RT3 Normal` grad `1.79 → 3.62` (vs Native `4.06`) and foreground road grad `2.23 → 2.44` (vs Native `2.55`), visually confirmed on `tarrey_4188_fg_road_nrm_compare.png` (`12902: 5.2063 / 50.90%`, `4188: 7.1570 / 28.81%`).
         - **Tarrey polish backlog (logged, non-blocking for `2/3`)**: (1) runtime `DrawStone` scatter (5 embedded foreground stones missing from `tarrey-drawstone-cells.json`); (2) native `tera_material` + `tera_normal` splat blend sharpness (`RT1 Albedo std G: 9.82` vs `10.68`); (3) `4188` `wiiu-cloud-state-4188.json` sky clouds + unshadowed ground in `face 3 (-Y)`.
       - **Hillside `3/3` ACCEPTED (2026-12-10 01:10) — ALL 3/3 FIXED-CAMERA PAIRS PASSED VISUAL ACCEPTANCE!**
         - **Solo batch rationale**: Serial RTX 4080 capture & native `frame85916.rdc`/`frame78333.rdc` RenderDoc replay loop (tightly coupled to live GPU captures and targeted shader fixes).
         - **Native `frame85916.rdc` RenderDoc audit (`audit-85916-vmask3.json`, `audit-85916-clouds-vs.json`) + `frame78333.rdc` (`audit-78333-vmask2.json`, `audit-78333-gb-stats.json`)**:
           1. **`VolumeMaskFog01` `haze_palette` 6-digit parity**: Native `85916` `E13565` binds `ufBlock_var[0] = (0.420515, 0.614000, 0.576527, 0.870193)`, matching `BgDifColor (0.800, 1.000, 0.791) × F (0.525, 0.614, 0.729)` (`VolumeMaskColorNoUse = true`) to 6 digits; Native `78333` `E15817` binds `(1.000000, 0.832989, 0.562583, 2.005503)`.
           2. **Main-camera vs cubemap cloud dome center (`crates/render/src/clouds.wgsl`, `e906852`)**: Native `frame85916.rdc` `E13005` main-camera `ModelView` translation is `(0.0, -293.846558, +69.028809) = R · (0, -301.85, 0)` (centred at `(camera.x, 0, camera.z)`), whereas Native `frame123839.rdc` `EID 960` cubemap `face2` `ModelView` translation is `-camera_pos` (centred at `(0, 0, 0)`). Reconciled `clouds.wgsl` so `REDUCED_BUFFER` (main camera) uses `eye = vec3(0.0, view.world_position.y, 0.0)` and `fragment` (cubemap) uses `eye = view.world_position`.
           3. **Foliage crown lighting & height fog (`crates/render/src/object_material.wgsl`, `43b6941`)**: Removed the non-game `CROWN_CORE_LIGHT = 0.4` (`SI-LGT-18`) darkening and enabled `authored_height_fog_look` on leaves, paired with `BOTW_TERRAIN_NATIVE_SAMPLERS=1` + `BOTW_FOLIAGE_TRANSMITTING_CASCADES=1` + `BOTW_FOLIAGE_RADIAL_NORMAL=1`.
         - **Accepted RTX 4080 Hillside results (`H4b/H4c`)**:
           - **Hillside Clear `78333`**: **`8.6443` env MAE** (`<=4: 29.74%`, `H4b`; **`8.7534` / `29.75%`** with `H4c` self-shadowed foliage contrast, `SKY = [-0.8, 0.0, +1.3]`, `BLUE_TREE` crown contrast restored; right-edge `[1152..1280, 384..480]` `+66 G` is unmasked Beedle NPC in Native `78333`).
           - **Hillside Rain `85916`**: **`6.9121` env MAE** (`H4c` with world-origin cubemap, `hillside_right_ground = 6.81`; `H2d` control with `(0, y, 0)` cubemap reached **`5.5583` / `23.66% <=4`**).
           - Visual quads (`hillside_78333_h4c_foliage_quad.png`, `hillside_85916_h4c_foliage_quad.png`) passed user visual acceptance (**`3/3` complete!**).
         - **Hillside polish backlog (logged, non-blocking for `3/3`)**: (1) `78333` `23 m` leaf `apply_haze` blue veil (`0.0517` vs Native `0.0323` linear HDR); (2) `78333` `DrawCross` road grass fixture; (3) `118 m` terrain cliff LOD / `tera_material` clipmap blend (`SI-LGT-20`); (4) `85916` rain raw cubemap `+Y` radiance/gain excess (`HANDOFF.md:3316-3359`).
       - **Next-phase outdoor capture expansion plan (post-`3/3`, prioritized by uncovered subsystems; see `docs/research/outdoor-frame-evidence.zh-CN.md`)**:
         - **P0**: Water shoreline pair (Lake Hylia / Dueling Peaks river, clear + dusk) — Class 22→6 `TeraWater`/`field_water`, Pre-Shading Layer 1 underwater color, refraction, absorption, cubemap reflection.
         - **P1**: Thunderstorm steady vs lightning-flash pair (`lightning ratio`, saturated rain `wetness`, strong `FieldHaze_Plus`) + Gerudo Desert clear/sandstorm or Eldin Volcano lava (extreme `FeatureFogColor`, 4-layer Bloom).
         - **P2**: Dense forest morning light shafts (non-`row 0` forest climate gate, stacked `field_leaf`, `VolumeMask` god rays) + semi-indoor/cave/shrine threshold (`hemi_inner`, `top-down occlusion`, cubemap probe switching).
       - **Phase 2 `P0-1` — Water (`TeraWater` / `field_water` / `preshading_field_water`) native R700 ISA audit & parity fixes (GTX 1660 SUPER, 2026-12-10)**:
         - **Parallel delegation**: Dispatched `P0 Water Parity Auditor` (`research` subagent) to audit `docs/research/wiiu-water-variants.md`, `wiiu-deferred-shading.md`, `model-water-glass.md`, `water_material.{rs,wgsl}`, `field_water.wgsl`, and `model_water.wgsl`; on the main path disassembled Wii U JP v208 `uking_sys_v208/model001-program00024-ps.code` (`field_water`) and `model001-program00140-ps.code` (`preshading_field_water`) via `disassemble_gx2.exe`.
         - **Native R700 ISA findings (recorded in `docs/research/wiiu-deferred-shading.md`)**:
           1. Confirmed `PS 24` solar diffuse genuinely omits `N·L` (`saturate(shadow.x·shadow.w + 0.25) · (1 − (1 − L·H)⁵)`, groups 49.w/57.y/60.x/61–62) and `TeraWater` PS 9 `_t0` indirect foam distortion is raw `[0,1]` without `unpack_normal()` (`wiiu-water-variants.md:520`).
           2. **Fixed double-fogging & double-aerial-perspective on `pixel.transmitted` (`crates/render/src/field_water.wgsl`, `water_material.wgsl`, `model_water.wgsl`)**: Native `PS 24` (groups 66–67) outputs `fog + s·surface` with alpha `s²` blended over unfogged `L·(1−a)`. Previously `field_water.wgsl` applied both `aerial_perspective` (`SI-WAT-03`) and `apply_haze` onto already-hazed `pixel.transmitted` (`behind = fog + s·L`), doubling fog in shallow water. Now `aerial_perspective` applies only to `surface`, and `unfogged_transmitted = max(pixel.transmitted - haze.scattering * pixel.transmitted_weight, 0)` recovers exact `fog + s·surface + s²·L·(1−a)`.
           3. **Wired `uking_dynamic_base_light_change_ratio` (`look.light[0].y`) in `field_water.wgsl`**: Matches native `PS 24` groups 44–61 (`L` & `H` scaled by `r`, glint scaled by `r⁴`).
           4. **Enabled `authored_height_fog_look` (mip-1 height-fog noise) in `water_material.wgsl` & `model_water.wgsl`**: Matches native `PS 140` group 91 (`SAMPLE_LZ`, `min_lod = 1`).
         - **Verification**: Added `water_material::tests::field_water_avoids_double_fog_and_uses_native_ps24_ps140_terms`; `cargo test --release --locked --offline --target x86_64-pc-windows-msvc -p render` (`205 passed, 0 failed, 4 ignored`) + `node tools/research/check_web_experiments.cjs`.
         - **Next (`P0-2`)**: Capture Lake Hylia / Dueling Peaks river shoreline pair (clear + dusk) on Cemu Wii U and verify live `TeraWater`/`field_water` refraction, absorption, reflection, and `Shadow.w` (`sky_visibility`) parity.
       - **Polish & Docs batch — Chinese guides (`2602ffa`) + Hillside `78333` `23 m` leaf blue-veil audit (GTX 1660 SUPER, 2026-12-10)**:
         - **Parallel delegation**: Dispatched `Leaf Haze Parity Auditor` (`research`) on `78333` `23 m` leaf `apply_haze` (`0.0517` vs `0.0323`) and `Chinese Docs Parity Reviewer` (`research`) on `reading-an-outdoor-frame.zh-CN.md` + `outdoor-frame-evidence.zh-CN.md`; on the main path disassembled Wii U JP v208 `PS 108` (`preshading_field_leaf`) & `PS 28` (`field_leaf`), applied 14 doc polish edits (`2602ffa`, 122/122 links verified), and ran controlled `78333` A/Bs on GTX 1660 SUPER.
         - **Hillside `78333` `23 m` leaf blue-veil findings**:
           1. Native R700 ISA of `uking_sys_v208/model001-program00108-ps.code` (`PS 108`) confirms its 3-layer fog (`A`, `B`, `H`) and `VolumeMask` (`u2.x`) formula is identical to `PS 112` (rules out a foliage-specific fog formula).
           2. Stage clarification (`HANDOFF.md:1704-1713`): viewer `+0.05172` included post-opaque `VolumeMaskFog01`, whereas native `+0.03225` was Pre-Shading `Fog` alone (native `VolumeMaskFog01` adds `+0.02710` blue).
           3. Controlled GTX 1660 SUPER A/Bs on `78333` (`--air-moisture 8.682099`, `H4c` flags): `BOTW_EXPERIMENT_HEIGHT_FOG_YFOG=rgba-range` is a no-op (`FULL 15.406 → 15.406`, `BLUE_TREE 18.888 → 18.886`, falsifying height fog); `BOTW_VOLUME_MASK_LIGHT_COLOR=1` regresses Clear `78333` (`BLUE_TREE` `signed B: +10.70 → +17.29`, confirming `VolumeMaskColorNoUse = false` on clear dawn); **`BOTW_FOLIAGE_AIR_PROBE=zero`** directly measured pure `apply_haze` on 25,870 `BLUE_TREE` leaf pixels as **`linear [0.0151, 0.0212, 0.0310]`**, matching Native `PS 108` `Fog [0.0167, 0.0223, 0.0323]` within `0.001` (exonerating `apply_haze`!). The actual `BLUE_TREE` / `MAPLE_LEFT` / `SKY_TOP` residual is a uniform dawn `-R / +B` tint (`BLUE_TREE h4c - native = [-6.52, +0.75, +11.03]`, `MAPLE_LEFT = [-7.58, -0.54, +11.80]`).
         - **Water `PS 140` `Shadow.w` & `PS 25` rain ISA fixes (`Water PS 140/25 ISA Auditor` + `field_water.wgsl`, `water_material.wgsl`, `model_water.wgsl`, `look.wgsl`)**:
           1. Wired native `PS 140` `water_sky_visibility(cover, world.y, z)` (no `+1.3 m` or normal/flag bias) into `field_water.wgsl::sun_share` (`vis = Shadow.x * Shadow.w`, matching `PS 24` group 45.z / `PS 25` group 23.t).
           2. Preserved unperturbed pre-rain normal `n0` for diffuse cubemap `cube_at(n0, 3.0)` in `field_water.wgsl` (matching `PS 25` lines 222–237, 299).
           3. Multiplied `look.wgsl::water_wetness_at` by `(1.0 - look.at_pixel.y)` indoor mask (matching native `PS 141`).
           4. Expanded `water_material::tests::field_water_avoids_double_fog_and_uses_native_ps24_ps140_terms` and verified `cargo test --release --locked --offline -p render` (205 passed, 0 failed).
         - **Hillside `78333` clock & `85916` Rain cubemap `+Y` audit (GTX 1660 SUPER, 2026-12-10)**:
           - **Parallel delegation**: Dispatched `Rain Cubemap +Y Auditor` (`research`) to audit `HANDOFF.md:3316-3393`, `cubemap.rs`, `clouds.wgsl`, `sky_haze.wgsl`, and `deferred_light.wgsl`.
           - **Findings**: (1) `78333` `--time 04:48:07.925` vs `04:45` brightens all 3 channels (`FULL 11.644 → 12.830`, `BLUE_TREE` `signed B: +10.70 → +15.38`), falsifying clock offset as the `+B` cause; (2) `H2d` (`5.5583`) vs `H4c` (`6.9121`) on `85916` is accidental error cancellation (`H2d`'s `5.5×` zenith dark hole `0.049` vs `0.278` masked `1.10×–1.36×` outer `+Y` / `−Y` raw-cube brightness excess), confirming `e906852` should be kept; (3) `--cube-no-feedback` improves foliage/terrain on both frames (`78333` `MAPLE_LEFT 8.275 → 7.139`; `85916` `MAPLE_LEFT 9.574 → 9.373`, `HILLSIDE_MID 10.441 → 10.144`); (4) `Rain Cloud PS 449 Auditor` (`research`) verified `clouds.rs`/`clouds.wgsl` match Wii U JP v208 `PS 449`, confirmed `85916` `SKY_TOP` (`[+12.77, +8.94, +5.62]`) is caused by stock capture missing `--cloud-capture-state` (`87%` vs native `5%` transmittance), and caught a real `noise_offset` swizzle bug `(1Y, 2X, 2Y, 1X) → (1X, 1Y, 2X, 2Y)` in both `tools/research/export_wiiu_cloud_state.py:74` and `tools/research/recover_cloud_state_offline.py:257` (fixed).
         - **Tarrey terrain splat blend sharpness & `DrawStone` audit (2026-12-10)**:
           - **Parallel delegation**: Dispatched `Terrain Splat & DrawStone Auditor` (`research`) against Wii U JP v208 `uking_terrain` `program9-ps.txt` (`v208-terrain-ps-9.gx2asm`) and `crates/render/src/grass/stone.rs`.
           - **Reverted per-tap `MaterialCmb.b` remap in `terrain_material.wgsl` (`85fffae` regression caught on visual quad review)**: Applying `program9` ALU groups 31–35 height-modulated weight `w = (w0 * h1) / ((1 - w0) * h0 + w0 * h1)` inside the viewer's 4-tap `.mate` bilinear blend distorts snow/rock bluff transitions on Snow `133790` (and was previously shown to regress Tarrey holdout `8.139 → 8.998`, `wiiu-fixed-camera-baselines.md:11648-11665`). Reverted `sample_blend` to linear `f32(m.z) / 255.0` with a regression test until native single-pair `tera_material`/`tera_normal` clipmap is wired.
           - **Logged next terrain/stone steps**: (1) Verify `materials.ron` `unknown[0]` against native `b139[id+9].w` to enable the native 2-octave `MaterialCmb` detail normal (`×3.317`, `×5.913`) + `micro` albedo/gloss contrast multiplier (`program9` groups 38–61); (2) `DrawStone` runtime scatter requires baking `distribution_type` from `vege.bvege` and runtime cell admission (`StoneFixture` currently only loads explicit JSON cell lists).
        - **Terrain `program9` 2-octave `MaterialCmb` detail normal & `micro` contrast (RTX 4080, 2026-12-10)**:
          - **Parallel delegation**: Dispatched `Terrain Program9 ISA Auditor` (`research`) on `native-writer-5934.ps.glsl` (SHA-256 `25a5cd5b53bc72ed53fe470a5f86ec9ad8642dd9a94b41fba9710f3efb44feac`) and `.tscb` → `materials.ron` pipeline; on the main path verified live `native-writer-5934.ps-uniform-2.bin` (`uf_blockPS11` = `b139`) and `ps-uniform-3.bin` (`uf_blockPS12`) directly against all 88 materials.
          - **Native Wii U `b139` & `PS12` verification (`88/88` exact match, `0` mismatches)**:
            1. `b139[id+9].w = floor(unknown[1] * 4096.0) + min(unknown[0], 0.999)` (`max_frac_err = 0.000195`, `max_int_err = 0.0`). Because `program9` reads `fract(b139[id+9].w)`, clamping `1.0 → 0.999` is essential so rock/soil materials with `unknown[0] == 1.0` do not evaluate `fract(1.0) = 0.0`.
            2. `PS12[0].x = 62.5 m`, `PS12[7].z = 8.0`, `PS12[8].zw = (8.53333, -3.16667)`: `fade = saturate(max(|dx|, |dz|) / 62.5 * 8.533333 - 3.166667)` holds `0.0` inside `23.2 m` Chebyshev distance from the camera and ramps linearly to `1.0` at `30.5 m` (finest clipmap ring 7).
          - **Implementation (`crates/render/src/terrain_material.{rs,wgsl}`)**: Packed `material.unknown[0].clamp(0.0, 0.999)` into `MaterialTable::entries[m].w` (default ON; `BOTW_TERRAIN_DETAIL=0` escape hatch), added `decode_slope`, `detail_fade`, dominant-material (`w > 0.5`) 2-octave `MaterialCmb.rg` (`×3.317`, `×5.913`) `det = 0.5*base_slope + 0.75*s1 + s2`, `s.slope += detail_strength * det`, and `micro = 2.0 * saturate(0.25 * detail_strength * (det.x + det.y) + 0.5)` applied to `albedo` and `gloss` with unit tests.
          - **RTX 4080 6-frame A/B results**:
            - **Tarrey `4188` foreground dirt road `[740..950, 550..710]`**: MAE flat `5.897 → 5.898`, luma `std 7.27 → 7.97` (toward Native `9.72`), luma `grad 2.74 → 3.25` (**+18.6%**, halfway to Native `3.79`); full frame `7.7307 → 7.7928` (`<=4: 20.13% → 20.35%`).
            - **Tarrey `12902` controlled HEAD (`detail=0` vs `detail=1`)**: `5.4071 → 5.4702` (`+0.0631`, `<=4: 48.01% → 47.79%`).
            - **Hillside `78333` foreground ground `[500..960, 480..710]`**: luma `std 7.65 → 8.47`, `grad 2.41 → 2.93` (**+21.6%**); full frame `8.7534 → 8.7820`; `85916` `6.9121 → 6.9254`.
            - **Snow non-regression**: `133790` `6.6111 → 6.5807` (`-0.0304`), `142924` `6.7971 → 6.8091` (`+0.0120`).
          - **Next**: Await user's new outdoor Cemu RenderDoc captures (Lake Hylia shoreline / desert / thunderstorm / forest) or tackle `DrawStone` runtime scatter (`vege.bvege` `distribution_type`).
        - **Phase 2 (new outdoor capture sets) — `Water 1` first RTX 4080 baseline (2026-12-11, checkpoint for machine hand-off)**:
          - **Status**: Phase 1 stays `3/3` accepted. Phase 2 has three capture sets recorded by the user (all Cemu Vulkan, zero graphic packs, local only, never commit): `renderdoc_captures/water1` (`8699` thunder-rain PM 04:00, `9648` clear PM 04:30, `10525` dusk PM 05:00; keep these three, `9121` is redundant), `water2` (`13531` sunset, `18691` night, `31913` dawn rain; `12493` has lens-flare, optional), `sunset_in_Faron_region` (`64593` rain sunset, `67728` rain dusk; keep both). Only `water1` has been rendered so far; `water2` assets are already baked (same `lake_hylia` bake), `Faron` still needs its own camera extraction and bake.
          - **Native camera of `water1` (all three frames share it)**: world position `(376.5504, 94.7299, 2830.9815)`, renderer `--camera` yaw `76.218`, pitch `-27.359`, `--projection 50,1,25000`, Hylia lake east shore, `428 m` from `tower09`. Source: RenderDoc Pre-Shading draws `E6583` (`8699`), `E6057` (`9648`), `E6103` (`10525`), constant block `ufBlock_var`. **Pitfall that cost one render**: the 3×4 rows in that block are laid out so the translation column reads `(2830.98, 376.55, 94.73)`; the matrix that looks like the inverse view `(…, 2659.79, 393.87, -967.26)` is *not* the world position (it rendered Death Mountain). A first render with the wrong pose scored `47–107` MAE, which is the signature of a wrong location, not of a shading error.
          - **Bake recipe**: `bake.exe --game <BotW1/content> --game <mlc01/usr/title/00050000/101C9300/content> --region tower09 --radius 1500 --out local-evidence/assets/lake_hylia` (80 s, 2005 terrain tiles, covers `water1` and `water2`).
          - **Native sun, from the capture** (field_water / field_hybrid `ufBlock_var`): `9648` sun colour `(7.93254, 6.164754, 4.67563)`, `10525` `(7.0, 4.55686, 3.15)`. Inverting the sun direction with the game's sun path (slope `-1.1000` fits both) gives exact clocks `9648 = 16:32:01.546`, `10525 = 17:01:15.077`; the HUD only shows `16:30` / `17:00`. Using the exact clocks changed the score by less than `0.2` (`20.3187 → 20.1373`, `17.1003 → 17.0348`), so the clock is **not** the dominant error.
          - **RTX 4080 baseline** (`--terrain-deferred --terrain-clipmap-height --cube-terrain-analyzer --native-cubemap-filter --capture-cube-face 0 --cloud-capture-state water1_meta/wiiu-cloud-state-<frame>.json --warm-precipitation --freeze-animation`, same env block as the Hillside `H4c` recipe plus `BOTW_TERRAIN_DETAIL=1`): `8699` `12.0893`, `9648` `20.3187`, `10525` `17.1003` (RGB8 MAE on the shared HUD/actor mask; native reference is the 1280×720 RenderDoc thumbnail of the frame).
          - **Controlled A/Bs on `8699`** (one change at a time): weather `thunderstorm` **`27.49`** vs `thunderrain` **`12.09`**, so the native frame is `thunderrain`; `--cube-no-feedback` `12.0893 → 10.1386` (same direction as Hillside `85916`, keep it); `BOTW_FIELD_BLACK_FAR_AMBIENT` has no effect in rain. `--air-moisture` sweep on top of `--cube-no-feedback`: `30` → `8.3316`, `50.63931` → `19.1657`, `80` → `35.9279`; on `9648` clear: `8.68` → `20.34`, `16.20` → `19.33`, `30` → `18.21`. Moisture is clearly a first-order lever for both rain and clear, but **these values were found by sweeping, not read from the capture, so they are not accepted**. The accepted way (as for `85916 = 50.63931`) is `100 × Look 16.w`, the ad hoc fog strength in the native Pre-Shading uniforms; dumping that from `E6583`/`E6057`/`E6103` was the next step and has not been done yet (the last RenderDoc replay request was declined, so ask before running it).
          - **Residuals that survive the clock and moisture checks (`9648`/`10525`)**: (1) the sun glint is much smaller than native: pixels brighter than 200 in the glint region `35864` native vs `14318` ours (`9648`), `24158` vs `14680` (`10525`); native `HDR` at `(1080, 420)` is `(11.0, 8.625, 6.5)` and peaks at `y=460` `(70.0, 54.5, 41.0)` with continuous streak `y=140..540`, whereas Viewer `9648` (`viewer_9648_capture.rdc`) peaks at `(1052, 372)` with `[1316.0, 1023.0, 775.5]` and only `7,073` px `r>2.0` (`y=380..440`), vanishing at `y=200..360`; (2) the near-water band (`open_water` `(800, 320)`) is too bright (`[0.2125, 0.2708, 0.2494]` after water / `[0.1840, 0.2400, 0.2185]` after post vs Native `[0.1309, 0.1973, 0.1797]`); (3) shore `shallow_shore` `(250, 300)` has `+16 R` (`[0.1771, 0.2367, 0.1399]` after water vs Native `[0.1367, 0.2129, 0.1289]`).
          - **W1-3 RenderDoc Audit Findings (2026-12-11, ready for `dsh` CLI / next AI)**:
            - **Exact `Look 16.w` (`air_moisture`) extracted** from Native Pre-Shading (`E6583`/`E6057`/`E6103`, verified via `Look 18.x = 4.8 * moisture`): `8699 = 31.6891%`, `9648 = 31.5205%`, `10525 = 27.9205%`. With exact clock + exact moisture + `--cube-no-feedback`: `8699 = 9.5090 MAE` (`<=4: 15.34%`), `9648 = 20.3584 MAE` (`<=4: 3.95%`), `10525 = 18.7312 MAE` (`<=4: 4.16%`).
            - **Ruled out**: `BOTW_WATER=0.0` (`20.1373 -> 20.1156`, no-op) and replacing `camera_up` normal frame with `world (x, z, y)` (`20.1373 -> 22.2319`, reverted).
            - **Native `9648` `EID 6285` (`TeraWater`) + `EID 7427` (`field_water`) vs Viewer**:
              1. `EID 7427` PS SPIR-V matches `field_water.wgsl` (`0x3c23d70a`, `0x3f895ef0`, `0xba0a8ec8`) and uses `blend0: One * src + SrcAlpha * dst`. `slot_0` (`Albedo` sRGB) = `[0.01176, 0.0902, 0.10588, 0.00392]` (`kind 0`), `slot_1` (`Normal+Gloss`) `gloss = 0.98824` (`252/255`).
              2. **Cubemap `mip0` & `--cube-terrain-analyzer-diffuse` (`v9648-cubediff`, 2026-12-11)**:
                 - Enabling `--cube-terrain-analyzer-diffuse` (matching Tarrey/Hillside official recipe) almost completely eliminated the `cube0` terrain-half excess: `face4 (+Z) bot` dropped `0.556 (+115%) -> 0.300` (Native `0.259`), `face1 (-X) bot` dropped `0.583 (+96%) -> 0.344` (Native `0.298`), `face3 (-Y)` dropped `0.527/0.499 -> 0.331/0.343` (Native `0.287/0.381`). On `9648`, `shallow_shore` improved `+19/+13/+6 -> +11/+6/+2`, `fg_grass` `+5/+6/+7 -> +3/+5/+6`, `far_hill` `+34/+19/+13 -> +25/+10/+5`.
                 - Region breakdown of `v9648-cubediff` (`MAE = 20.8361`, `signed = [-11.84, -7.95, -5.14]`): **`glint_R` `[150:540, 900:1260]` is #1 (`MAE = 43.97`, `signed = [-41.61, -27.13, -24.71]`)**, `far_hills = 19.02`, `sky = 18.35` (`[-18.25, -9.90, -5.34]`), `open_water_L = 15.81` (`[+11.34, +12.92, +12.47]`), `shallow_L = 14.42` (`[+13.36, +11.69, +5.72]`), `fg_grass = 12.56`. Note `face4 top` (`1.053` vs Native `0.757`, `+39%`) and `face1 top` (`0.757` vs `0.591`, `+28%`) remain bright, and `v9648-noair` still leaves `open_water` `+21/+15/+19` (exonerating `aerial_perspective`).
              3. **Glint & Normal verification (`native_9648_glint_stats.json`, 2026-12-11)**:
                 - Native `EID 7427` (BEFORE Bloom) has `max_rgb = [1616.0, 1248.0, 944.0]` (matching Viewer `1316.0`), `est_full_px_r_gt_2 = 12,216` (vs Viewer `7,073`), `est_full_px_r_gt_5 = 7,740` (vs Viewer `3,432`), `mean_rgb = [4.358, 3.484, 2.638]`. Native 4-layer Bloom expands those `12,216` `r>2` px `3.8x` to `46,798` px `>200` RGB8, whereas Viewer `7,073` `r>2` px only yield `5,889` px `>200` RGB8 after `EID 8996` (`PostFx`: `threshold = 1.233`, `clamped = 26.8`, `intensity = 0.11334`).
                 - Verified `sun_dir` flat-mirror reflection pixel is identical (`(1080.0, 544.5)` Native vs `(1080.1, 544.5)` Viewer), `field_water.wgsl:232` world-up `lean` matches `EID 7427`, AND Native `water_n_view_std = [0.0191, 0.0877, 0.0691]` matches `water_material.wgsl:293` (`camera_up` projection) to **4 decimal places** (`0.0190, 0.0876, 0.0690` for `std(tangent_n) = 0.080`). Visual quad inspection of `v9648-cubediff` shows Viewer water has large sharp green/blue-gray horizon-reflection blobs and glint stuck at `y=550..650` (missing `y=140..480`), whereas Native has fine horizontal ripples and a continuous vertical glint column `y=140..540`.
          - **W1-4 Clean Rebuild & Glint Root-Cause Closure (2026-12-12)**:
            - Caught stale `target/release/render.exe` (still held reverted `world (x,z,y)` water-normal experiment) and cleanly rebuilt `render.exe` (`2026-12-11 23:38:22`). Re-ran all 3 `Water 1` frames (`water1-w1-4-clean`) with `--cube-terrain-analyzer-diffuse` + exact `Look 16.w` moisture:
              - **`8699` (ThunderRain `16:00`)**: **`8.7733` MAE** (`<=4: 16.14%`, signed `[+3.05, +6.23, +5.55]`; `fg_grass 5.67`, `sky 7.00`, `open_water_L 8.59`; visually very close to Native).
              - **`9648` (Clear `16:32:01.546`)**: **`18.0352` MAE** (`<=4: 4.28%`, `-2.32` vs `w1-3-exact`; `sky 16.11 [-13.9,-11.0,-4.7]`, `fg_grass 11.29 [-9.3,-8.4,-1.8]`, `open_water_L 12.62 [+10.1,+10.0,+8.0]`, `glint_R_top 31.25`, `glint_R_mid 33.27`).
              - **`10525` (Dusk `17:01:15.077`)**: **`16.2678` MAE** (`<=4: 5.11%`, `-2.46` vs `w1-3-exact`; `open_water_L 12.43`, `fg_grass 10.15`).
            - **Closed `9648` `y=260..360` glint collapse (`native_9648_glint_bands.json`, `viewer_9648_glint_bands.json`, `native_9648_waternrm.json`, `viewer_9648_water_debug.json`, `native_9648_glint_peaks.json`)**:
              1. Verified byte/math parity of `WaterNrm` `mip0..3` (`0.055..0.048` vs `0.057..0.047`), all 6 `VSOut` UV scales (`base 0.0125`, `sec 0.0375`, `pri 0.0625`, `foam 0.05`, `third 0.0025`, `dist 0.005`), `kind=0`, `camera_up` normal frame (`water_material.wgsl:293`), `lean` (`field_water.wgsl:232`), `gloss=0.98824`, and peak pixel `(1062, 318)` (`hdr_7427=[1616,1248,944]`, `dot(N_view_u, H_view) = 0.999999`). Ruled out `cloud_shadow` (`--cloud-shadow-offset 0.5,0.5`: `412 -> 412`).
              2. Root cause of `y=260..360` glint hole (`120` vs `3,020` pre-Bloom `r>2` px): water at `(1050, 300)` is `world.y = 89.99 m`, only `11.9 m` from camera (`depth = 3.45 m`, `flow = 0`). Native `EID 6285` `VSOut` scrolls `primary/secondary/third` UVs with `environment[37]` even when `flow = 0` (`sec (-0.424,-2.425)`, `pri (-0.654,+2.594)`, `thi (0,+0.942)`), whereas `water_material.wgsl` has zero scroll when `flow = 0` — freezing the 400 m `third` wave at `det.x = -0.117` (tilted away from sun!). Averaging over random wave phases jumps `y=260..360` `12.5x` (`120 -> 1,494` px).
          - **Executable TODO Plan for `dsh` CLI / Next AI (`W1-4c`, 85% Water 1 / 32% Phase 2)**:
            1. **W1-4c-1 (`water_material.{rs,wgsl}`)**: Trace Native `EID 6285` VS UV clock scroll on `flow = 0` still lakes (`environment[37]` -> `primary/secondary/third` UV translation) and add `--water-phase` CLI option for frozen-frame parity verification.
            2. **W1-4c-2 (`9648` color/reflection residual)**: Diagnose `9648` `sky` (`[-13.9,-11.0,-4.7]`) & `fg_grass` (`[-9.3,-8.4,-1.8]`) cool-dark bias (check `exposure`, `BgDifColor`, `--cube-focus-distance`) and `open_water_L` (`[+10.1,+10.0,+8.0]`, `face4/face1 top` `+28..+39%`, `published.cube0` mip 0 hard horizon edge).
            3. **W1-4c-3**: Land verified fix(es) + `cargo test --release --locked --offline --target x86_64-pc-windows-msvc -p render`, verify Phase 1 6-frame non-regression, and present final `Water 1` quads for `P2 1/3` acceptance.
            4. **W2 (`Water 2` `13531`/`18691`/`31913`)**: Reuse existing `local-evidence/assets/lake_hylia` bake; extract camera/sun/moisture/cloud state from `F:\Games\Zelda_BOTW\srdhyzx2\renderdoc_captures\water2\botw-zero-packs-*_frame{13531,18691,31913}.rdc`; run RTX 4080 baseline.
            5. **Faron (`64593`/`67728`)**: Extract camera/region/sun/moisture/cloud state from `F:\Games\Zelda_BOTW\srdhyzx2\renderdoc_captures\sunset_in_Faron_region\`; bake Faron region via `bake.exe`; run RTX 4080 baseline.
          - **Scripts**: the per-frame extraction, runner and scoring scripts live in `C:\Users\111\.gemini\antigravity\brain\da836b4f-0631-44db-bd6c-5a4f5127470e\scratch\water1_meta\` and `scratch\water1_9648_viewer_rdc\` (not in the repo; scoring uses `tools/research/score_fixed_baselines.py` with `valid(HUD+ACTOR)` mask). Note actual `.rdc` filenames on `F:\` are prefixed `botw-zero-packs-YYYYMMDD-HHMMSS_frame<N>.rdc`.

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

The preceding six-frame checkpoint is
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

### December 6 device and effect-loading checks

The standard release and the Tarrey probe both initialized Iris Xe Vulkan
but logged `DeviceLost` on frame 4188. Windows Error Reporting logged
contemporaneous LiveKernelEvent 141 entries. The same standard release
completed a fresh Snow 133790 frame, with exact D32 versus the selected
image but 6.458 environment RGB8 MAE instead of 3.911. Its log contains
the FieldHaze spawn without a warmup completion. Retain the selected frame.

An effect request before the async effect index is ready used to cache a
permanent failure. The corrected library defers the lookup until the
index exists. The release renderer suite passed 200 tests with four
ignored, including the regression check. This establishes the code fix.
The fixed binary then restored the 199-tick, 40-particle FieldHaze
warmup in 133790. Its warmup JSON is byte-identical to the selected
capture, and D32 is exact. The environment MAE recovers from 6.458 to
4.187 and central-rock MAE from 30.084 to 6.893. The selected shot
still scores better overall at 3.911. Keep the selected frame and
`snow-133790-effect-index-fix.json` as the verified runtime comparison.

The Snow day same-frame Fog01 audit draws the two RGB variants with one
mask and one pre-Fog01 input. Alpha is bit-identical across the entire
640×360 target. Its stock capture and all original audit planes are
bit-identical to the prior stock run. The active source luminance
error at p99 is 0.000046. The full display candidate passes the exact
stock-input, stock Fog01, paired Fog01, post-FieldHaze alpha and D32
checks. Compared with its same-settings stock, environment MAE goes
from 4.935 to 4.813. The upper-mountain crop improves 6.353 to 4.932
and the right-slope control is unchanged. The whole environment gets
less red and more blue, so this does not resolve the overall Snow match.

The current six-frame checkpoint is
`six-frame-intel-registered-94b216f/snow-fog01-paired-candidate-comparison/`.
`snow-fog01-paired-candidate.json` changes only 142924. Compared with the
preceding selection, its full RGB8 MAE is 7.556 versus 7.561 and masked
MAE is 4.813 versus 4.857. Masked pixel agreement at 0/1/2/4 code is
0.353% / 6.132% / 18.153% / 48.221%, versus
0.333% / 6.147% / 17.491% / 45.064%. The other five inputs are unchanged.
Foreground Turf distribution is still visibly different.
Acceptance remains 0/3.

Reproduce with the optional local
`snow-142924-fog01-paired.unapplied.patch` on a separate renderer build.
Use `Run-SnowFog01Chroma.ps1 -Arm paired` for the stock presentation
and `-Arm paired-visible -OutputTag fog01-visible-fixed` for the candidate.
Pass those two output directories and `--paired-visible` to
`score-snow-fog01-chroma.py`. The strict result is
`snow-142924-fog01-paired-visible.json`.

### Snow night FieldHaze stage bracket

Replay native E13818 on the 640×360 active reduced target and compare
it with the pinned and effect-index-fixed Intel captures. Their D32
and three reduced planes before FieldHaze are identical. The pinned
FieldHaze positive-luminance centroid is (905.4, 418.7), versus
(904.4, 406.2) native in full-resolution pixel coordinates. Both passes
add RGB with unchanged target alpha. The large pre-Bloom RGB drift
between the viewer captures extends outside the FieldHaze footprint.

Applying only the recorded `BOTW_FIELD_HAZE_UV_WIND` phase preserves
D32, warmup and the three earlier planes. The mean linear contribution
in the plume moves from 0.06362 to 0.05984, versus 0.05919 native. The
plume appears closer (6.858 to 5.245 RGB8 MAE), but the separate-run
comparison has 499,230 changed pre-Bloom pixels outside the plume and
its immediate sampling neighborhood. Its environment MAE is 4.102,
versus 3.969 in the new pinned control and 3.911 in the selected frame.
Retain the selected frame and isolate the phase in one frame or one
replay before judging the global result. Local evidence is
`snow-133790-fieldhaze-stage-comparison.json` and
`native-133790-lavapipe-fieldhaze-native/report.json`.

The same-capture UV phase replay uses E17059, with exact GLSL
round-trip and restoration through the E17958 display target.
Pre-FieldHaze RGBA16F and tone constants match byte for byte. All
503,648 off-footprint pre-Bloom pixels match exactly. After Bloom,
the same holdout differs by 0.00654 RGB8 MAE. The phase improves
environment MAE from 4.192 to 4.107 and plume MAE from 6.690 to
5.265. It leaves zero changed reduced alpha pixels. The experiment
confirms UV phase independently of the large drift between separate
viewer startups. Keep the ordinary selected 3.911 frame and audit the
environment cubemap publication and scene lighting for that drift.
See `snow-133790-fieldhaze-same-frame-phase.scores.json` and the
full A/B under `snow-fieldhaze-phase-replay-comparison/`.

The holdout Intel capture with Pre-Shading diagnostics also passes
round-trip and restoration. Its replay preserves all 503,648
off-footprint pre-Bloom pixels. At display, the off-footprint MAE
between both arms is 0.00617 RGB8. Plume MAE falls 6.623→5.170 and
environment MAE 4.21111→4.13080. The saved selected frame scores
3.91105 and has no matching replay capture in the three audited
local Snow night recordings. Keep it as the selected reference
for the independent viewer until a repeatable runtime run improves it.
Use `Run-SnowFieldHazePhaseHoldout.ps1 -Capture preshade-cube` and
`score-snow-night-same-frame-phase.py --receipt` with the new receipt.

The new same-binary stock cold runs reach environment MAE near
4.175–4.177. Runs A and C complete with exact D32 and warmup. Their
off-plume RGB difference within 5 m is below 0.000013 in each mean
channel. The blue mean in that cohort is about 0.00498 lower than
the archived selection. Guides, Shadow and Fog are identical across
the stock readbacks; diffuse, ambient and LightAnalyzer have small
differences. Run B produced the readbacks used for diagnosis but
exited after an audit readback timeout. Retain the independent
selected frame and compare gains against the repeated stock state.
See `snow-133790-cold-plume-envelope.json`.

The same-binary live emitter run with its measured UV wind setting
completes at 4.09299 environment MAE. Its isolated plume footprint
improves from 4.95177 to 4.60214 versus cold stock A. D32, warmup,
guides, Shadow, Fog and the first three reduced planes are exact.
The diffuse and ambient readbacks differ slightly between starts, so
the two same-capture replays remain the attribution controls. Preserve
the measured phase as a validated scene input and keep the archived
3.91107 frame in the selected manifest while the background is tracked.

The six steady-state cubemap positions each use the same independent
runtime phase and at least 300 measured frames after readiness. D32 and
particle warmup match across all positions. Relative to face 0, the
largest signed raw +Y blue change is 0.0000344 and the largest published
signed change is 0.001305. On matched near 0–5 m scene samples, the full
range of mean signed blue across positions is about 0.000136. All six
environment MAEs lie between 4.09170 and 4.10238. This bounds the steady
capture position effect and leaves any native historical source state
open. See `snow-night-plume-cube-face-cycle-scores.json`.

The Snow day receiver tiles use the verified native E10404 depth and
class. The high-error left conifer/rock crop x=[288,384), y=[192,288)
has 78.86% of its RGB8 absolute error at unmatched coverage or depth
differences above 5 cm, with 49.94% still unmatched at 20 cm. The right
terrain x=[864,960), y=[288,384) instead has 80.7% of its error on
depth-matched class 4. Use `snow-day-receiver-tiles.json` to distinguish
the geometry and surface paths in follow-up.

The left crop depth audit brackets nine native pixels before and after
their final D32 writes. Three native-in-front pixels were written by
terrain E6296. At two viewer-in-front pixels, the native writer is rock
E4086. Its 1,506 indices and placement transform agree with the existing
`Obj_RockSetSnow_A_03.glb` placement 485391714. The independent rock ray
intersections agree within 0.16 mm at the five audited native rock hits.
Taking the nearer intersection of the independent terrain and rock
meshes predicts the nine independent D32 depths within 1.31 mm. The
independent terrain exposes the rock behind the three native terrain
hits and occludes it at the two native rock hits above. The three
depth-matched rock holdouts already have independent terrain 5–13 mm
in front. Keep the rock placement fixed when testing terrain changes.
See `snow-day-rock-terrain-orders.json` and the native
`native-142924-lavapipe-conifer-depth-writers/report.json`.

The independent Vulkan replay directly brackets E12769, a 1,506-index
rock draw, at the three native-in-front pixels. The six other points
match the selected depth exactly. The terrain G-buffer draws leave D32
unchanged, as expected from the viewer's read-only terrain depth state.
The submitted terrain mesh intersections supply the terrain attribution.

For the Snow day right crop, separately gate depth and renderer lanes.
Within 5 cm, 6,613 native class-4 pixels match independent depth. Of
those, 6,345 have independent full class zero and half class 5, the
object lane. They score 6.063 RGB8 MAE. Only 216 match class 4 at both
independent resolutions, at 1.948 MAE. The nonoverlapping right-slope
holdout has 1,879 object-lane pixels at 5.042 MAE, alongside 2,361
class-4 pixels at 4.171. The upper-left crop has 4,280 object-lane
pixels at 4.340 and no full class-4 matches in this depth cohort. These
measurements use the screenshot from the same viewer capture. Read
`snow-day-viewer-gbuffer.json` and `snow-day-class4-albedo.json`.
Investigate the actual object receiver before changing terrain albedo.

The independent Vulkan D32 replay brackets E12591 at nine smooth
object-lane samples across the right crop, right-slope holdout and
upper-left holdout. The 2,691-index primitive is the baked
`FldObj_CliffSnowLargeWall_D_02` mesh with material
`Mt_Rock_LargeCliff_A_Bld02`. It was submitted with four instances.
An offline triangle intersection with the registered camera selects
placement 655250352 uniquely at all nine points. Its camera depth
agrees within 0.73 mm with independent D32 and within 0.78 mm with
native D32. The right samples are darker and the upper-left samples
are brighter on the same placed mesh. Keep placement and mesh fixed.
The native writer replay was stopped during memory cleanup. The older
native E3662 index digest independently verifies the same primitive in
the right-slope region. See `snow-day-viewer-object-lane-writers.json`
and `snow-day-cliff-receivers.json`.

The offline cliff material control samples the baked dual BC1 arrays
at the ray-interpolated UVs, using the placed TBN and derivative-based
mips. In a separate 8-pixel grid of 26 right-slope sites, native E3662
owns the pixels, the viewer uses object class 5, and the depths agree
within 5 mm. The dual normal median error is 1.00 degrees against the
native RT3, versus 6.54 with tangent Y flipped and 6.64 with one layer.
CPU albedo is brighter by (+3.23,+3.27,+2.50) sRGB8 code on average,
while the displayed residual is (-6.54,-6.88,-1.92) RGB8. The three
selected right-slope pixels have 3.93 degrees median normal error.
The six selected right/upper-left points are outside the archived
native normal crop. Use `snow-day-cliff-material-cpu.json` to isolate
the next right-slope lighting test from the material controls.

For all 29 native E3662 material points, the independent postfx sidecar
matches the viewer replay D32 exactly. Undo the sampled viewer reduced
composite with its stored RGB and transmittance, then compare against
native E13237 before the late HDR effect. On the 26-point grid, the
linear RGB residual is (-.01919,-.03643,-.01885) before the composite
and (-.02401,-.04147,-.01802) at display HDR input. Most of the right
slope residual already exists before the reduced composite. This bracket
still includes material-integrated fog. The three hand-picked right
slope points have a larger reduced-effect shortfall, so preserve both
cohorts. See `snow-day-cliff-hdr-stages.json`.

All 29 day points survive a 5 mm day-to-night viewer depth check and
native E4228 ownership in frame 133790. On the same 26-point grid,
the estimated night pre-composite residual against native E13247 is
(+.00178,+.00321,+.00666) linear RGB. At display HDR input it is
(-.02102,-.01698,-.00993). The native change after E13247 is
(+.07888,+.07861,+.06851), versus the independent reduced contribution
(+.05608,+.05842,+.05193). The right slope has a pre-composite shortfall
by day and a late-composite shortfall by night. Keep these as separate
controls for any forward-lighting or haze candidate. See
`snow-night-cliff-hdr-stages.json`.

On that 26-point grid (56.9–76.4 m), the daylight pre-composite
residual has a mean of -0.02482 linear HDR across RGB. Spatially held
out mean absolute error is 0.00459 with an intercept, 0.00483 with
depth, 0.00500 with estimated daylight N·L, and 0.00521 with both.
The five disjoint depth pairs at matched N·L and nine N·L pairs at
matched depth have mixed daylight signs. The day-minus-night delta
has stronger depth dependence, which does not predict daylight alone.
The depth range does not constrain behavior near the camera. This
control uses the authored light direction, with no shadow visibility.
Keep the material haze and forward-lighting hypotheses open. See
`snow-cliff-incidence.json`.

On these spatial holdouts, describing the day residual as an RGB
offset, per-channel gain, or excess haze with scalar transmittance and
nonnegative RGB scatter gives 0.00480, 0.00497, and 0.00512 linear HDR
MAE. All three increase the night holdout error from 0.00630 unchanged
to at least 0.00868. These fitted terms diagnose ambiguity and stay out
of the renderer. Isolate a measured contribution in the forward path.

The CPU Pre-Shading gather keeps all 26 right-slope grid points with
exact archived viewer D32 in both day sky-amplifier arms and the night
stock capture. None falls back. Direct visibility is zero at every
weighted tap. Substituting the native normal for the CPU dual normal
changes ambient by at most 0.0016 per channel on average in the day
archive and 0.00054 at night. Nearest-depth taps instead change the day
ambient by about 0.006–0.010 per channel on average. Day archive HDR
differs from the selected replay by roughly 0.004–0.008 per channel,
so only the depth is exact for that comparison.

All active night taps match native class 4 and register within 2 cm
of the viewer guide. Using the same viewer weights on native E11964,
independent diffuse ambient is higher by (+.02520,+.04241,+.06317).
The excess is present in both the independent Pre-Shading buffer and
the resolved diffuse input consumed by the forward path. This separates
the upstream night ambient excess from the later full-frame effect
shortfall. See `snow-cliff-forward-taps.json`.

An ambient-only decrease has the wrong direction at 18 red, 20
green, and 18 blue samples whose night display HDR is already below
native. It remains a diagnostic for pre-composite lighting. Treat the
late effect deficit separately before proposing a combined change.

The guarded single-process replay of native day E11337 saved Shadow,
Fog, Diffuse, and the bound Expand input for the right cliff and upper
left. All 26 grid points pass the 2 cm native/viewer top-left geometry
gate. The archived independent guides use bottom-right depth, so using
them directly against native top-left rejects all points. The mean
absolute depth difference between those phases is 0.172 m. Keep the
same half-resolution coordinate comparison and record the phase.

Day direct visibility is zero on both sides. Viewer-minus-native ambient
is (+.13828,+.21777,+.30874), while native-minus-viewer guided Fog is
(+.02768,+.05071,+.04183) and transmission is -.02814. A diffuse-only
CPU reconstruction has .00630/.00896 linear HDR MAE against the native
and viewer opaque checkpoints. Replacing the measured fog pair alone
in the algebraic diagnostic changes the pre-composite MAE from .02482
to .01380. Replacing measured ambient and fog together gives .00416.
The CPU result approximates forward fog with the guided field term.
At night the ambient-only proxy changes opaque MAE from .00630 to
.00597 and worsens display-input HDR MAE from .02931 to .03025.
Keep daylight fog and ambient paired for evaluation, and retain late
night effects as a holdout. See the two budget sections of
`snow-cliff-forward-taps.json`.

The recorded Fog RGB and transmission gaps exceed the full range of
the four existing valid independent taps at all 26 right-slope points,
for each RGB channel and transmission. Reweighting the stored field
therefore cannot close those gaps. A separate Pre-Shading experiment
re-evaluates the Fog producer at the top-left depth tap with
`BOTW_FIELD_FOG_UPPER_LEFT=1`. It changes Fog RGB and Shadow.B in the
1280×720 Pre-Shading view. The fog position selects the local Look and
height-noise sample. Diffuse, direct visibility, wetness, guides, and
the full-resolution fallback use their existing positions. The forward
object still calls its own `apply_haze`; this producer experiment tests
the source field and the deferred terrain holdout. The registered night
runner already selects the top-left field tap, making the night test a
no-op control. `Run-SnowFogTapAB.ps1 -PrepareOnly` verifies both arm
plans without starting a renderer. `score-snow-fog-tap-ab.py` checks
the isolated field writes and scores the unmodified environment mask.

A separate ad hoc Fog control uses the native 142924 surface color
(.39711,.80952,.88356) and adjusts only its strength enough to match
measured native transmission at each of the 26 matched points. Holding
distance and height fog fixed, the affine `haze_terms` composition
reduces the Fog MAE from .04007 to .01630. The remaining RGB offset
is (+.01390,+.02289,+.01211) in native-minus-viewer units. Both day
sky-amplifier archives give the same Fog result. The strength control
does not yet isolate the remaining distance and height contributions.
See `snow-day-adhoc-transmission-budget.json`.

Six separately placed-ray-verified object hits give a spatial control
on the same cliff and material. The three right samples at 54.0–56.5 m
and 12.2–13.5 m below the capped camera height have native-minus-viewer
Fog green +.0238 to +.0281, and the viewer transmission is higher by
.0128–.0157. The three upper-left hits at 47.2–48.2 m and -0.5 to
2.5 m drop have exact gathered Shadow.B transmission and Fog green
and blue in the two half fields. Visibility is zero in both right
arms and one in both upper-left arms. Depth, vertical drop and light
regime covary in these six points. Preserve the upper-left samples as
a holdout for any Fog producer change. The per-point data are under
`day_other_object_regions` in `snow-cliff-forward-taps.json`.

`recover-snow-native-preshade-uniforms.py` resolves the native fragment
UBO without reopening a capture. It identifies the framebuffers by
the Shadow/Fog/Diffuse views, verifies the Expand view in the bound
descriptor set, and reads the last mapped memory write covering each
dynamic offset before queue submission. All three material variants
have identical Fog terms within each frame, after mapping the layouts.
Day draw chunks 18395/18399/18403 use write 18515, ZIP member 001641,
and submit 18519. The height ramp is 20–160 m below a camera height
capped at 250 m in both frames. Native height-fog RGB and strength are
(.94409,1.68929,1.26894,.48989) by day and
(.08329,.21816,.18806,.40510) by night. Native ad hoc strength is .6
by day and .8 by night. `snow-native-preshade-uniforms.json` preserves
the offsets, shader IDs and buffer digests. The existing night Look
archive binds the same 20–160 m height ramp and height strength about
.39990. The corresponding selected day Look readback is pending.

The matching day Look readback now confirms the native 20–160 m ramp,
height RGB and strength, and ad hoc RGB, strength and inverse range
within half-float quantization. The single-build Fog tap A/B uses the
current day atmosphere settings. D32, warmup, guides, ambient, both
diffuse buffers and the non-transmission Shadow channels are identical.
The top-left arm changes 97,619 half-resolution Fog samples and 30,848
transmission samples. Its environment MAE is 4.86183 versus 4.85691
control, and right slope is 4.29905 versus 4.27736. Do not promote.
At the 26 matched rays, transmission error falls .000790 to .000151,
while Fog RGB errors increase from (.000280,.001694,.005212) to
(.000606,.002294,.005596). Report and panels are
`snow-142924-fog-tap-ab.json` and `snow-142924-fog-tap-ab-panels.png`.
The experiment is archived as `snow-fog-tap-never-promoted.patch`.
The source tree uses the original Fog path. The tested binary SHA-256
starts `02079957` and can reproduce the opt-in test.

This current control does not reproduce the large Fog deficit in the
older sky-amplifier archive. The current runner sets height-noise
mip 1 and black far ambient. Keep the older budget as evidence for its
profile only. In the new control the same 26 points still have viewer
diffuse ambient excess (+.06989,+.12893,+.21166) against native E11337.
The current Pre-Shading Fog is close to native, and the cliff remains
in the separate forward object route. Measure the actual forward
fragment's `lit`, transmission and scattering before changing its
material or lighting.

The existing day Intel Vulkan capture isolates forward color E14291.
Its 2,691-index draw changes the HDR target at all six traced points
while their depths agree within 5 mm. The shader SHA and resource
bindings are recorded in `snow-day-viewer-cliff-forward-color.json`.
The unmodified SPIR-V identifies the actual affine Fog operation and
its input/result IDs. Validate debugger values by reconstructing the
captured RGB before attempting a forward-path counterfactual.

The Intel pixel debugger was unavailable. The archived forward color
probes in `snow-day-viewer-cliff-forward-color-probe.json` verified
stock GLSL round-trip, restore, D32, alpha, and off-sample RGB. Four
`lit * transmission + scattering` results reconstruct archived HDR
with maximum error .000271. This isolates the actual forward material
as a consumer of mip-0 height-fog noise even though the current
Pre-Shading path samples mip 1.

`snow-day-viewer-cliff-forward-mip1-ab.json` changes only the height
noise input at the final forward Fog calculation on those pixels.
The two upper-left points are byte-exact. The two dark right pixels
brighten in linear HDR by (.01233,.02246,.01660) and
(.01514,.02734,.02026). Against native guided Fog terms with identical
lit RGB, MAE is .01756 to .00091 and .01971 to .00120. Depth, alpha,
and all off-sample RGB are exact. The first offline trial incorrectly
attenuated preceding scatter when increasing height Fog. Accumulating
the added height scatter over remaining transmission reproduces the
replay delta within .000063 per channel. See
`snow-day-forward-height-noise.json`.

The live opt-in `BOTW_OBJECT_HEIGHT_FOG_MIP1=1` shares the existing
authored mip-1 sampler with Pre-Shading. It applies at the registered
main view only for opaque or masked non-leaf forward receivers. The
guarded single-job build and serial Snow day/night arms use
`Run-SnowFogTapAB.ps1 -Experiment forward-height-mip1`. The Intel Iris
Xe Vulkan executable SHA-256 is
`b2ed1d85496c1539f2f18372d5cc5748cbd19482527011bcfcd3050cd8cf6997`.

| Frame | Environment RGB8 MAE | Environment ≤4 codes | Right slope MAE | Upper-left MAE |
| --- | ---: | ---: | ---: | ---: |
| 142924 day | 4.93456 → 4.77342 | 42.787% → 46.599% | 4.27736 → 3.17164 | 7.62446 → 7.62446 |
| 133790 night | 4.14639 → 4.17094 | 53.011% → 52.430% | 6.39336 → 6.41613 | 5.93106 → 5.96900 |

Day right terrain improves from 5.26197 to 2.98868. The 12,118
archival depth-matched class-4 right holdouts remain within 0.0001 MAE.
Night plume MAE increases from 4.60379 to 4.63900, and outside the plume
from 4.01366 to 4.03511. Both pairs of A/B arms have exact D32, guides,
shadow, field Fog and transmission, and warmup. Night ambient and
two diffuse sidecars differ between independent process launches, so
these measurements do not isolate the cause of the night regression.
Retain the opt-in and selected archive. The full-size A/B and candidate
delta heatmaps are `snow-{frame}-forward-height-mip1-ab-*.png`.
The corresponding JSON records exact and 1/2/4-code agreement. Pair
acceptance remains 0/3 after visual review of both full-size sheets.

The selected Snow night and day archives have the same highest-MAE
64×64 tile at x=[320,384), y=[192,256). In
`snow-shared-peak-archive.json`, depth disagreements above 5 cm
account for 85.6% and 86.6% of the RGB8 L1 error, with zero missing
depth. In both lighting states 2,880 pixels disagree in the same depth
order. Day native D32 is bit-exact for all 4,096 pixels between E10403
and the independent E10404 export of the same depth resource. The
verified rock ownership mask accounts for 17.0% and 24.2% of error
and its signed residual has the opposite sign from the tile mean.
Depth-matched interior pixels have MAE 4.69 and 5.49. These numbers
prioritize the depth-order cohorts for attribution and leave room for
shading error on the matched surface. The live height-fog correction
leaves the shared tile essentially unchanged in day.

Gemini 4 Neon (High) reviewed the archived depth attribution and the
completed live A/B in two separate turns. First isolate the night
forward fog change in one archived capture with fixed ambient/diffuse.
Require an exact stock shader round-trip and exact D32 and off-forward
RGB. Compare the full-size output and plume before promoting the opt-in,
and require a visual gain over the selected day archive. Then extend the
native terrain writer audit over the common signed depth-order cohorts.
The geometry change must improve the complete pair beyond this tile.

The archived 133790 replay inventories 75 main-scene draws sharing
the selected cliff fragment module between E16276 and E16533. The old
Look has zero authored noise mips at its mip-count texel. An unmodified
mip-gated shader replacement is therefore a no-op. The new live capture
was terminated by the 3 GiB process-tree guard before its RDC was valid.
The fallback replay checks all 4,096 packed half-float base noise texels
against the current authored asset, then uses the matching authored
32×32 mip 1 only in forward optical height Fog. It preserves the old
capture's lighting, depth and downstream inputs other than the changed
forward HDR contribution. The coverage-marker replay finds 253,952
owned pixels, and stock GLSL round-trip and restoration are byte-exact.

`snow-night-forward-height-authored-ab.scores.json` places the same-frame
environment MAE at 4.211115 → 4.183473, plume at 5.030471 → 4.978258,
and masked forward coverage at 2.625064 → 2.557131. No off-forward
pre-compose HDR pixel changes. Of the final display, 20,008 pixels
outside forward coverage change by at most one code after PostFX.
The improvement belongs to this fixed older capture and the verified
module; keep the opt-in and selected six-frame checkpoint pending a
stronger full-pair result. The paired terrain audit has 12 native-nearer,
12 viewer-nearer and 14 depth-matched rays sampled across spatial strata
in `snow-shared-peak-archive.json`.

After the verified replay, Gemini 4 Neon (High) agreed to retain the
opt-in and switch to terrain ownership using existing captures. Trace
the stratified rays first. A general authored draw, LOD, or sampling
rule should explain at least half of the 2,880 shared depth-order rays
when expanded to that cohort, and hold on disjoint terrain in both
frames. Otherwise pivot to class-7 foliage. The replay holds the
older Look fixed, so it does not by itself quantify current live
lighting drift.

The next paired audit verified all 38 stratified pre-Expand depth
writers in each original capture. Six bracketed draws per frame
cover 4,035 of 4,096 pixels in the shared tile. The native terrain
height-atlas writers are E6290/E6296 by day and E6865/E6871 by night.
The 1,506-index rock is E4086/E4742. Across 2,880 shared rays with
the same signed depth disagreement above 5 cm, the independently
submitted mesh and verified rock reproduce viewer D32 within 5 mm
at 2,727 rays that can be assigned to those surfaces in both renderers.
Of these, 1,882 are terrain in both, 542 are native terrain with
viewer rock, and 303 are native rock with viewer terrain. The viewer
ray tracing checks depth before assigning a surface; 448 pixels of
the complete 4,096-pixel tile remain unassigned by the two-mesh model.
Read `snow-paired-terrain-writer-attribution.json` and
`snow-paired-viewer-rock-terrain-rays.json` for the measured cohorts.

Gemini 4 Neon (High) selected an offline factorial comparison using
the current baked assets and fixed rock. Compare mesh topology at
fixed height sampling, and compare height sampling on the stock mesh.
Validate exported native triangles against native D32 first. Apply
the same signed depth and surface-order criteria to the paired tile
and disjoint holds. Advance a general rule only if it recovers at
least half of the shared depth errors with preserved holdouts. If the
factorial result cannot meet that bar, pivot to class-7 foliage.

The four native Post-VS terrain draws per frame are exported in
`snow-{frame}-paired-terrain-vs.json` and its clip-space sidecars.
The two writers in the common tile reproduce all 2,792 night and
2,782 day terrain D32 samples, with maximum absolute normalized
depth error 1.275e-7. The other two draws have no bracketed ownership
in the common tile and are available for disjoint checks. See
`snow-paired-native-terrain-triangle-validation.json`.

The offline terrain factorial `snow-terrain-factorial.json` uses
2,837 of the 2,880 common rays after the stock 5 mm viewer-D32 gate,
and 3,828 disjoint native terrain holdout rays. Flipping 4,096 quad
diagonals recovers 382 common rays to within 5 cm on both frames,
but raises the disjoint depth MAE from 19.76 to 26.80 cm. The strongest
count among alternative baked samplers is the LOD7 box mip and flipped
diagonals at 533 common rays. It restores the native rock/depth result
on 252 of the 303 native-rock swaps, none of the 542 native-terrain
swaps, and raises holdout MAE to 77.96 cm. The diagnostic native
surface heights on stock vertices recover 272 and raise holdout MAE
to 22.93 cm. Retain the existing mesh and height sampler.

Gemini 4 Neon (High) reviewed the failed terrain acceptance gate and
selected class-7 foliage. Compare D32-matched 3×3-eroded interiors
against matched ring and unmatched pixels in registered day/night
crops. Compare the error already present at display-input HDR against
the presented RGB8 difference. Coverage or transport attribution
still requires an appropriate stage A/B. Use the stricter 5 mm depth
gate as a sensitivity check alongside 5 cm.

The pinned native class, D32, albedo and display-input HDR readbacks
verify against the earlier crop hashes in both frames. Against the
selected viewer archives on the frozen environment mask, 3×3-eroded
interiors of native class 7 at the 5 mm depth gate account for 58.9%
of class-7 presented RGB8 L1 error by day and 65.1% by night. At the
5 cm gate those shares are 62.1% and 69.6%. The viewer-minus-native
mean display-input linear HDR difference in the stricter interior is
(+.0717,+.0779,+.1200) by day and (−.0155,−.0220,−.0072) by night.
Depth-matched non-class-7 controls measure (+.0470,+.0570,+.0738)
and (−.0013,+.0017,+.0068). This places a coherent interior error
before the display pass. Native class and matched depth do not by
themselves establish the viewer material or pass. Follow actual viewer
draw ownership before changing its lighting. See
`snow-paired-foliage-cohorts.json`.

Gemini 4 Neon (High) reviewed the foliage cohorts and selected a
viewer material/Expand lane audit with depth registration before
the stage-by-stage transport comparison. The archived viewer day
and night captures will supply full-size material IDs and half-size
Expand lanes in the same crops. Only use cropped samples whose
viewer D32 matches the selected capture and native depth gate.
Track the class-7 bias relative to depth-matched non-class-7 controls
before selecting the first divergent material, ambient or visibility
stage. Keep the selected six-frame checkpoint.

The viewer readbacks at Expand E13679 (day) and E15781 (night)
match selected viewer D32 bit-for-bit at all 10,121 day and 9,066
night strict-interior pixels. Every checked pixel has full class 0
and half lane 6, the viewer's leaf specialization. The next stage
should compare the inputs consumed by that lane and its first HDR
output. The result gives no reason to reroute these interiors.

The paired leaf stage work uses six spatially selected leaf rays per
frame, chosen without presented-color ranking, from 7,735 shared
strict interiors. The native RT1 alpha flags are zero on all those
interiors. Across 1,531 fully covered half-resolution cells, native
PS108 Shadow.R and viewer leaf Expand min(R,A) are both zero at
night. Their daytime means are 148.34 and 158.30 in UNORM8 codes.
The viewer leaf draw is E13681/E15783, two events after the class-4
Expand anchor. The class-4 output at that earlier event is not a
valid leaf control. Native PS108 is E11341/E11968 and PS28 is
E12668/E13243. Shadow, Fog and Diffuse crops are byte-identical at
the native producer and the actual bound PS28 inputs in both frames.

At the six verified viewer points in each frame, the archived day
writers bind the leaf Expand texture and the archived night writers
do not. The night forward direct visibility is exactly zero. Same-capture
probes reproduce stock and restored HDR, registered D32, alpha and
off-probe RGB. `lit * transmission + Fog` closes within .000125 at
night and .000985 by day. At night the viewer minus native Main HDR
mean is (−.02001,−.03179,−.02078); pre-Fog lit contributes
(−.01884,−.03120,−.02058). Nearest and bilinear native half taps
give the same ordering of terms. The symmetric unfogged
`Albedo × Diffuse` decomposition assigns (−.02823,−.04639,−.03233)
to Diffuse, (+.00005,−.00184,−.00103) to Albedo, and
(+.00062,+.00257,+.00324) to the remainder. The day blue difference
also enters mostly before Fog, with varying diffuse across the
six samples. See `snow-leaf-lighting-stage-scores.json` and
`snow-forward-leaf-term-attribution.json`. The fixed captures
establish the sampled inputs and do not authorize an all-scene gain.

After the affine probes, Gemini 4 Neon (High) selected a night
directional environment counterfactual with the same un-tuned day
check. Source inspection shows the viewer leaf path already samples
the cube in the `normalize(N + up)` direction. Trace the actual cube
producer, selected mip and normalization before changing leaf math.
The two night forward writers both bind ResourceId::415, matching
the archived viewer Pre-Shading cube receipt. The existing viewer
cube mip 5 readback is 8×8 per face. Verify the actual native PS108
cube binding and leaf direction independently before comparing it
with those faces. Keep off-leaf HDR and holdout regions exact.

The native night PS108 cube is `textureUnitPS7`, ResourceId::32623,
64×64 base with mip 3 at 8×8 per face. Its mip bytes match the
earlier native PS112 export exactly. Use
`snow-133790-native-leaf-cube-source.json` and the viewer ResourceId::415
readback to separate source radiance from normal direction and from
the ambient normalization. The completed serial replay left no
renderer or replay process running.

The same-capture night cube probe verified actual PS108 LOD 3 and
viewer LOD 5 at the six registered rays, both with 8×8 face inputs
and all six bilinear footprints interior to +Y. The viewer
bilinear cube reproduction closes within .000075 linear RGB. At
the same captured native cube, changing native directions to the
viewer directions changes mean absolute RGB by only
(.00103,.00020,.00057). Viewer raw and exposure-normalized samples
are equal. Its analyzer texel captured mean .1704893 and light
share .0042291 reproduce the stock ambient without fitting within
.000248 at the six points. Source radiance is the leading cause
for this cohort.

The scoped GPU crossover feeds same-direction native +Y radiance
through unchanged viewer ambient transfer and reproduces the CPU
prediction within .000112. Main HDR MAE versus native changes from
(.02001,.03179,.02078) to (.00409,.00644,.00518), with exact stock
round-trip, restoration, D32, alpha and off-probe RGB. This use of
native radiance is diagnostic. It establishes a target for the
independent producer. See `snow-night-leaf-cube-cross.json`.
Gemini 4 Neon (High) selected a same-capture full-frame proof
comparing +Y with all face interiors, followed by a paired source
and mip audit. Do not reintroduce the shared sky amplifier as a
general correction because its existing day holdout regressed.

The original multi-variant full-frame replay hit the 3 GiB memory
reserve. Four short sequential replays of the same capture use the
verified opaque pass interval E15924–16990 and stock/fixed-SPIR-V
round-trip controls. They verify exact pre-forward input, D32,
off-leaf opaque RGB and alpha. The +Y interior crossover changes
34,034 owned opaque pixels and reduces environment RGB8 MAE
4.21111 → 4.10523, and the 7,735 registered leaf interiors
7.69545 → 2.80646. The 0–5 m holdout stays exact in its metric.
The plume moves 5.03047 → 5.03129 after PostFX. All-face interiors
change 36,988 owned pixels and reach 4.10508, so +Y explains nearly
all of the observed whole-frame gain. The historical selected night
still scores 3.91107. See `snow-night-leaf-cube-split-verified.scores.json`
and `snow-night-leaf-cube-all-split-verified.scores.json`.

The actual archived night cube is R11G11B10 at ResourceId::415.
The older day archive's cube is RGBA16F at ResourceId::1543 and has
no writer before the leaf draws. At common +Y directions the night
viewer-minus-native raw source gap is (−.03715,−.05912,−.05571)
and the mip residual partly offsets it. Day's published mip0 gap
is (+.01505,+.03575,+.08066), and its final mip residual adds
(+.01618,+.05162,+.14154). The older day figure does not isolate
viewer raw publication. See `snow-paired-leaf-cube-producer-scores.json`.

The day `paired-visible` and foliage Expand control did not pass
`--native-cubemap-filter`. Enabling the existing angular path on
the same release reduces whole environment MAE 4.93124 → 4.74909
and strict conifer MAE 9.30170 → 7.64854, while right cliff MAE
worsens 5.26197 → 5.92835. D32 and warmup are exact. The angular
repeat is 4.81604 global, 8.92724 conifer and 5.95551 right cliff.
The same angular path plus forward height-fog mip1 is 4.65684
global (51.010% within 4 codes), 8.99608 conifer and 3.04760
right cliff. Its D32, particle warmup, shadow, field Fog and
guides are exact against original angular. Ambient, diffuse and
cube bytes differ, as they do in the repeat with mip1 disabled.
Store the new best day MAE as a candidate without replacing the
selected Snow pair. See `snow-day-cube-path-ab.json`,
`snow-day-cube-path-joint.json` and `snow-day-cube-path-repeat.json`.

An active +Y angular night screenshot misses the same raw radiance
as the historic viewer archive at the six +Y directions. CPU
emulation of the angular kernel from that archive's published mip0
agrees with the captured bound mip within .00136 linear RGB; from
its raw mip0 the maximum difference is .00781. The current day and
night source predictions use that published-mip0 diagnostic and
are not live bound-mip measurements. See
`snow-angular-cube-path-reconstruction.json`.

The 640×360 night diagnostic failed the active +Y raw-cubemap
byte-equivalence gate against the 1280×720 run. The reduced viewport
RenderDoc capture was skipped. The comparison is recorded in
`snow-night-low-res-cube-equivalence.json`. The resolution change and
run-to-run lighting variation have yet to be isolated. The raw +Y
face differs at 2,084 of 65,536 RGB texels (mean absolute linear
RGB deltas 5.05e-7, 3.82e-7, 2.12e-6). The published +Y mip 0
differs at 8,835 texels. Samples in the six existing +Y directions
are exact in both textures. See `snow-night-low-res-plus-y-quantified.json`.
Across all six faces the night raw differences produce exactly the
same CPU angular mip 5. The published mip 0 proxy produces a maximum
delta of .00390625. In the separate same-resolution daytime repeat,
the raw and published mip 0 inputs yield maximum CPU mip 5 deltas
of .015625 and .03125, respectively. Those are predictions. See
`snow-cube-full-face-repeat-predictions.json`.

The full-resolution cube audit now copies the published mip 5 after
temporal publication and before the main render. The sidecar has six
8×8 faces, each stored as eight 256-byte rows in texture array order.
`score-snow-live-cube-mip.py` strips the per-row padding before scoring
the packed HDR sidecar. Cubemap mip 0 is read by the existing capture
path. The two readbacks describe the renderer state at the screenshot;
the latest raw mip 0 can be newer than the input used to publish mip 5.
For repeat comparisons, gate all six input faces before attributing
changes in mip 5 to the filter. The angular filter reads the raw cube
when the six-face cycle completes. The publisher blends that result
into its own history two faces per frame. A later audit can capture
those actual filter input and pre-blend output states separately if
the full-resolution run leaves a material residual.

The Intel Iris Xe Vulkan release with direct mip 5 readback is
`8BC75F98051CFD179B01156B969EC578835B668BB3723706BB977BE9C492293D`.
Two 1280×720 Snow night captures at active +Y produced valid 12,288-byte
sidecars. Only three of 384 RGB texels in published mip 5 differ
between the runs (all on −X blue, max .00390625). The +Y face is exact.
At the six +Y directions, the measured viewer-minus-native mip 5
delta is (−.03253, −.03854, −.03064) in both runs. The CPU estimate
from latest raw mip 0 is brighter than measured by (.00195, .00393,
.00771). The published mip 0 proxy is within .00073 mean absolute
per channel across both runs. The scene D32 is exact between repeats
and versus the prior full-resolution run. Registered full-image
environment MAE is 4.18729 and 4.18786 on 649,800 pixels. See
`snow-live-mip5-night-scores.json`, `snow-live-mip5-night-display.json`
and `snow-live-mip5-night-ab.png`. The selected night remains 3.91107.

Using the same CPU angular kernel on native and viewer raw inputs
accounts for 78%, 90%, and 101% of the measured directional R/G/B gap
in both night runs. The native raw faces are 64×64, expanded by exact
4×4 replication before the CPU box seed so their values are preserved.
Native CPU versus native GPU residual channel MAE is .00513/.00122/.00788.
The archived raw and published cubes can have different frame history.
See `snow-night-native-raw-angular-counterfactual.json`.

The full-resolution day joint candidate also ran twice on this binary.
Both reproduce the lower scene error with exact D32 and warmup versus
the prior joint run. Global environment MAE is 4.60802/4.60581, right
cliff is 3.04029/3.03845 and strict conifer is 8.92988/8.92754.
The fractions within 4 codes are 52.045% and 52.123%. Day mip 5 blue
is +.05317 against native at the six +Y directions in both captures.
Elsewhere on the same face, 29 of 64 texels change between repeats
(maximum channel delta .0625). The stage candidate is retained;
paired acceptance remains 0/3. See `snow-live-mip5-day-scores.json`,
`snow-live-mip5-day-display.json`, `snow-live-mip5-day-ab.png` and
`snow-live-mip5-day-repeat-heat.png`.

An offline stratification of the archived cloud-state A/B ranks 64×64
+Y cells by their sensitivity to enabling the captured cloud state in
cube views. The most sensitive quartile accounts for only 17.4%, 21.3%,
and 20.1% of the whole-face R/G/B deficit; in the central 32×32 it
accounts for 12.6%, 12.2%, and 11.7%. This ranks sensitivity to the
existing intervention. Establish clear-sky and cloud masks from actual
layer data before attributing the rest of the deficit. See
`snow-night-plus-y-cloud-sensitivity-strata.json`.

The registered Snow main camera cannot directly sample the +Y face.
It has pitch −22.417° and 50° vertical FOV, so its highest ray is
+2.583° above the horizon. The lowest +Y cube corner is at +35.264°.
Use the main view as a control for cloud and shadow state rather
than a radiance reference for the inherited native +Y. See
`snow-night-upper-cube-main-view-overlap.json`.

`BOTW_CAPTURE_CUBE_WITHOUT_CLOUDS=1` removes the CloudDome entity
from cube view layers and keeps its material available to the reduced
main view and cloud shadow projector. This diagnostic measures the
net change to HDR radiance, which includes the foreground contribution
and its attenuation of the background. For frame 133790, run the
stock capture and two cloud-disabled repeats at active +Y, then run
`score-snow-cloud-dome.py`. The scorer compares the repeat noise,
the native inherited raw face and the six measured mip 5 directions.

On release `E2B1EC132040F31F48579A187962530907F41CC868F246A7BDF679C576CBA478`,
the 1280×720 cloud-dome A/B preserved D32, the first three reduced
planes and field shadow exactly across stock and both cloud-disabled
runs. Environment MAE dropped from 4.18797 to 3.79809/3.79985;
4-code coverage rose from 53.287% to 59.358%/59.365%. Exact-match
coverage fell from .0486% to .0385%/.0402%. The selected night had
MAE 3.91107. The day joint holdout with the same cube diagnostic had
exact D32, first three reduced planes and field shadow, with MAE
4.60607 → 4.63122. Keep the authored cloud pipeline for both clocks
and retain the night results as diagnostic targets. See
`snow-night-cloud-dome-scores.json`, `snow-night-cloud-dome-ab.png`,
`snow-night-cloud-dome-delta-heat.png` and `snow-cube-cloud-dome-all-faces.json`.

At night the +Y raw face mean-absolute net cloud effect is
.00209/.00471/.00505 linear RGB; the maximum side-face signed blue
mean change is .00051. The six-direction +Y mip 5 deficit falls
from (.03253,.03854,.03064) to (.02851,.02982,.02201) in both
cloud-disabled repeats. At 85–90° elevation the cloud-disabled raw
blue residual remains −.055 to −.064 across azimuth sectors.
See `snow-night-cloud-off-angular-profile.json`. Bevy's cube mesh
pipeline selects premultiplied blending for `CloudMaterial` and the
manual reduced color blend uses the same factors. Measure the
actual transmittance with two cube sky-dome backgrounds before
attributing the remaining difference to blending.

The two-background check uses the existing cube-only authored sky
amplifier (`BOTW_CUBE_SKY_AMPLIFIER=1` for amplitude 2). Read each
background with clouds disabled, then with the same cloud draw enabled.
`score-snow-cloud-transmittance.py` estimates `T` from the largest RGB
background change and checks that the other two channels predict the
measured change within half-float precision and repeat noise. All
37,746 conditioned +Y texels pass the bounds and held-out-channel
checks; the held-out p95 absolute residual is .0000654. At elevation
≥65°, the median `T` is .173 over 10,884 supported texels. In 9,679
sufficiently opaque texels there, the recovered cloud color is darker
than its background by median (.00837,.01902,.02035). This validates
the viewer's HDR blend and measures its cloud color and transmittance.
Native transmittance on the inherited +Y face is still unobserved.
D32, the first three reduced planes and field shadow are exact.
With amplifier 2 the whole-image MAE is 4.09805 with clouds drawn
and 3.69902 with clouds disabled. The latter is a diagnostic result.
See `snow-night-cloud-transmittance.json`.

The recorded native −Y sky callback cloud draws E984/E988 and the
native main reduced cloud draws were compared using their actual
19-row vertex and pixel uniform blocks. Pixel rows 0–17 match exactly
for both layers. Row 18 is the viewport, 64×64 for the native cube and
640×360 for the reduced view. Vertex differences are limited to the
view and projection rows; both recovered layer parameter sets match
the main-view fixture. This observation is specific to those −Y draws.
See `snow-night-native-cube-main-cloud-uniform-parity.json`.
The same native −Y and main cloud draws also bind the same ordered
image resources and identical sampler descriptors per corresponding
layer: nearest mip, zero bias, LOD range 0–14. The mip chain can be
sampled in both native views, so the remaining nominal footprint
difference follows from projection and viewport size. See
`snow-night-native-main-vs-cube-cloud-textures.json` and
`snow-night-native-cloud-sampler-parity.json`.

The independent renderer's cube faces are 256×256 and its cloud base
and noise samples use implicit texture gradients and nearest mip
selection. The three Snow cloud textures used by the recorded draws
are 512×512 with 10 levels. At an otherwise identical projected
position, 256 versus 64 pixels changes the nominal footprint by two
mip levels. The next parity test should perturb only the cube-view
cloud sampling footprint and verify both Snow clocks with clouds on.
See `snow-night-cloud-texture-footprint.json`.

The cloud-dome audit release passed the locked renderer test suite
(200 passed, 4 ignored). `BOTW_CUBE_CLOUD_NATIVE_FOOTPRINT=1` adds a
two-level mip bias to the cube cloud draw's base and noise textures.
The reduced main cloud shader keeps its regular sampling. Test both
registered Snow frames with and without this switch on one release,
using the existing readbacks for D32, reduced planes, shadow and the
raw and published cubemaps. Retain clouds in every footprint arm.

Footprint release `08F0AF9DF5E57CBC6BBB93CA53EB43A4712DCC8A6A5DB30C9A98418954CD9FBA`
produced the first stock and bias night screenshots, but the bias
process received nine duplicate readback completions before deferred
despawn and did not log successful capture finalization. The stored
screenshots are preliminary (environment MAE 4.17450 → 4.17575 and
4-code 53.367% → 53.733%). Fix `read_attachment` to account for each
observer completion once, and rerun both clocks with `-oneshot` in
the output tags before evaluating the footprint change.
The original bias run exited with `capture readback failed or timed out`
and status 1. The rerun scorer requires the successful capture log for
every arm and records the 300-frame mean timing. If the clean display
and mip 5 results remain within repeat variability, compare cloud and
sky UBO inputs and UV projection across the native main, viewer main,
and viewer cube paths. The recorded native −Y inputs can anchor the
input comparison without assigning them to the inherited +Y face.
Both native main-view cloud UBOs are now extracted for both clocks
from the exact descriptor bindings and last writes in the structured
captures. Their reconstructed cloud-state parameters match the checked
fixtures. See `snow-native-cloud-ubo-main-day-night.json`. The registered
night main viewport has zero clear-depth samples in either actual D32
buffer. Use its underlying UBOs for input parity; this viewport supplies
no unobstructed measurements of main-view sky radiance. See
`snow-night-main-cloud-sky-support.json`.

On readback-deduplicated release
`945555EFC428419573BEC5F3A8D31D597E2A1594D95DB9ECE22176156DB235E4`,
all four footprint captures finalized without duplicate despawns or
timeouts. Night MAE is 4.18577 → 4.17029 and the six measured +Y
published mip 5 samples are exact between arms; D32, warmup, field
shadow, and the first three reduced planes agree exactly. Day MAE is
4.54194 → 4.61319, with exact D32, warmup, field shadow and first two
reduced planes. Its third plane changes at 118,828 pixels. The day bias
third plane matches three earlier stock runs exactly, while this new
stock third plane differs from all three by those same 118,828 pixels.
The day visual regression therefore cannot be attributed to the mip bias.
Retain this footprint test as a diagnostic. See `snow-cloud-lod-scores.json`,
the day/night A/B PNGs, and `snow-cloud-lod-day-fog01-repeat-envelope.json`.

The day wrapper's `paired-visible` arguments are diagnostic inputs for
the separate Fog01 chroma patch. This release is built from the active
worktree, which has no `BOTW_SNOW_142924_FOG01_*` handling. The differing
third-plane state starts at Fog01 in the ordinary pass. Track it separately
from the cloud footprint experiment.

Both day Fog01 states modify the same 119,548 reduced pixels. On
79,450 conditioned pixels the weaker state's opacity divided by the
common state's has p05/median/p95 of .459/.850/1.143, while inferred
source RGB channel medians agree within .009. Fog01 draws in both
states and the opacity change is spatially variable. The weaker state
is the only audited run that warmed `FieldHaze_Plus` before
`VolumeMaskFog01` and `VolumeMaskAdd01test`. Six runs in the common
state warm the two mask sets first. `run_sets` consumes shared SEAD
words when each asset becomes ready, so warm order is a candidate
input dependency. Compare the two sets' actual particle data or masks
before treating it as causal. See `snow-day-fog01-two-state-classification.json`,
`snow-day-fog01-opacity-and-source-diagnostic.json` and
`snow-day-fog01-warmup-order.json`.
The weaker opacity state improves against the native Fog01 stage in
two sampled regions: foreground opacity MAE .01286 → .00086 and left
rock .01078 → .00078. The upper mountain region worsens .00844 → .01332.
The three regions use actual stage readbacks before and after native
Fog01. Favor tracing spatial variation in the producer mask over a
global opacity multiplier. See `snow-day-fog01-two-state-native-opacity.json`.

`BOTW_CAPTURE_CLOUD_INPUTS=1` requests a JSON sidecar at screenshot
extraction with the current cube cloud material, actual reduced pass
material after its optional overrides, and sky haze and Look inputs.
These are renderer-side material parameters before GPU upload. Pair them
with `export-snow-native-cloud-ubos.py` and the measured HDR stage outputs.

The cloud-input sidecars from release
`06E09466E9828E6CBCAA00A1C79B269018DB234B6EEBF5DB99050CF3911685DD`
match exactly between the actual viewer cube and reduced cloud material
for both clocks. Viewer scroll, noise offsets and texture blend are zero
at the frozen time; the native main UBOs have nonzero values. Night
upper-layer height is 8,750 versus 8,174.931 m, base texture scale
1.875 versus 1.50130 and alpha threshold .817 versus .837345. Day lower
layer threshold is .675 versus .826464. See `snow-cloud-input-parity.json`.

The live viewer's sky fog coefficients are exact against the recorded
native −Y sky-dome constants. Under those coefficients the observed
fog color difference contributes at most .00209/.00167/.00145 RGB at
elevations ≥65°. The native LUT alpha is 1 throughout that band. The
bound covers these observed constants from −Y. It cannot identify the
state used to write the inherited +Y. See `snow-night-sky-input-fog-bound.json`.
The observed native −Y shader at E978 uses LUT RGB multiplier **1.0**
from its actual uniform block. Its SPIR-V adds ground alpha **1.0** to
the LUT alpha and then saturates. In the measured zenith LUT band, the
LUT alpha already equals 1, so the ground alpha difference against the
viewer has no effect there under this shader. The observed constants
remain specific to −Y. See `snow-night-native-sky-dome-shader-parity.json`.
On 708 rays at elevations ≥65°, the CPU viewer sky-dome model matches
the cloud-disabled live viewer readback to .000015/.000027/.000027 RGB
p95. Substituting only the measured native LUT changes mean RGB by
(.000023,.000218,.000564). Substituting the observed native E978 LUT
and dome uniforms gives a mean change of (.00179,.00163,.00179), while
the inherited native +Y raw cube is brighter than that model by
(.02664,.04172,.03736). These are measurements of archived inputs and
a high-elevation counterfactual for a recorded −Y writer. The known
LUT and dome uniform differences are too small to account for the
inherited +Y residual. See `snow-night-clear-sky-writer-counterfactual.json`.
Across the four upper-face seams, paired samples 1/64 to either side
show native mean absolute RGB jumps of .0010–.0048. The residual against
the E978 counterfactual is usually negative near those seams on both
sides, while the high-elevation +Y interior is brighter. The sign change
and seam continuity do not support an isolated +Y face jump or a single
global gain. They also do not identify the shared history of the faces.
See `snow-night-native-upper-cube-seams.json`.

`prepare-snow-cloud-input-fixtures.py` creates identity, native shape,
and native phase interventions from the verified inputs. The night A/B
uses the same audited binary, applies the requested fields to both cloud
views, and checks the renderer material inputs in their sidecars.
Use `score-snow-cloud-fixture-arms.py` to require successful capture
finalization and compare display, D32, field shadow and +Y mip 5.

In the night split, stock/identity/shape/phase score
4.18894/4.32377/4.07559/4.46838 at exact D32, field shadow and first
three reduced planes. The identity fixture matches all recorded base
fields but clears the sway amplitudes in `CloudCaptureState::apply`.
Treat shape and phase as contrasts against that common fixture state.
Shape improves 4-code coverage 51.624% → 55.004%, while its mean
six-direction +Y mip 5 gain is below .00080 per RGB channel. Phase
worsens both display and the directional gap. The day identity/shape
holdout scores 4.57744/4.62418 with identical Fog01 plane hashes.
Keep the split arms as diagnostics. See `snow-cloud-fixture-arms-night.json`
and `snow-cloud-fixture-arms-day.json`.

In the night split, shape improves the 0–5 m environment region from
5.819 to 5.243 RGB8 MAE and the matched eroded conifer region from
6.436 to 6.243. It lifts mean field diffuse RGB by
(.00198,.00508,.00447) and mean field ambient by (.00080,.00176,.00160)
relative to the same no-sway identity. Phase reduces both inputs.
Field Fog, guides and shadow are exact across all three arms. See
`snow-cloud-fixture-arms-night-region-scores.json` and
`snow-cloud-fixture-night-field-readbacks.json`.

The next audit adds CPU evaluation of the WGSL sway formula to the
sidecar, for an identity fixture based on the effective inputs.
`BOTW_TRACE_FOG01_WARMUP=1` logs the random source and SEAD words before
and after construction of FieldHaze, Fog01, and the mask producer.
The old warm report produced no producer files during the day holdout;
camera mask reports now also collect multiple visible emitters and can
target both producer and consumer. First reproduce each Fog01 state
with the trace, then separate warm order from SEAD state by replaying
the measured input on the same startup order.
`GameResident.ron` gives all three relevant sets one mode-0 root emitter.
The runtime consumes three shared words per set initialization: the set
word, the emitter seed, and the child stream seed. Warm ticks then run on
the corresponding local simulation state. The trace scorer checks the
observed word advances, reports positions within the fixed shared stream,
and classifies the Fog01 plane against archived hashes. See
`snow-fog01-sead-expected-advances.json` and
`score-snow-fog01-sead-traces.py`.

Release `7C95BFEDE04F17A591EAB3D7E49AD2E0E98DD40338315F17B08C95D725B9EA20`
records both base and effective cloud shape. At frozen Snow night the
viewer upper layer changes 8750→7500 m and the lower layer 5500→5000 m
after sway; both densities change .53250→.47519. The effective identity
has identical six-direction mip 5 values and changes whole-face +Y raw
RGB mean absolute by at most .00000487, with exact D32, field shadow,
and first three reduced planes. Environment MAE is 4.18411 stock,
4.18488 identity and 4.07173 shape. The shape intervention still leaves
directional +Y residual RGB (−.02966,−.03265,−.02544). Keep both the
cloud-shape diagnostic and the clear-sky radiance question open. See
`snow-cloud-post-sway-input-parity.json` and `snow-cloud-post-sway-night-scores.json`.

Two day SEAD traces reproduce the common Fog01 plane and identical
producer/consumer particle reports. The three sets' positions in the
shared fixed-seed stream are 245 (Fog01), 248 (mask particles) and 251
(FieldHaze), each consuming three consecutive words. Swapping the order
with the same initial position predicts Fog01 at 248 and mask at 251.
The weaker archived launch did not record these states. Treat them as
counterfactual inputs and check whether producer-only, consumer-only, or
both reproduces the weaker state, with the ordinary constructor still
advancing the shared stream. See `snow-fog01-sead-trace-comparison.json`
and `snow-fog01-sead-counterfactual.json`.

A phase-aware grid extends the same placed cliff to 204 samples.
Both independent phases hit the imported triangle within 5 mm, and
the native top-left depth agrees within 5 mm. The 185 right-cliff
points need a median effective added scatter RGB of
(.65737,1.23516,1.13086) at the measured transmission difference.
None of the 19 upper-left points differs by two transmission codes.
For six disjoint pairs at nearly equal depth and matched visibility,
raising the vertical drop by at least 5 m raises the mean native-minus-viewer
green gap by .00651. For nine pairs at nearly equal vertical drop,
increasing distance by at least 8 m reduces it by .00564. The limited
pairs support checking the height-fog inputs before changing distance
falloff. See `snow-cliff-fog-depth-height.json`.

The original selected frame and its instrumented replay used
`render-bloom-fixed-2201.exe` (SHA-256 starts `2E6F0EB5`). The later
`render-pre-effect-index-fix.exe` starts `B5EAD51C`. The original binary
with scene, cube and field readbacks still scores 4.189 at stock and
4.091 with the measured phase. D32, warmup, the earlier reduced planes
and reduced alpha match. The mean pre-Bloom on the indirect holdout
differs slightly, so the exact replay remains the isolation check.
The current-build and later pinned cube controls score 4.183 and 4.189.
Raw cube solid-angle RGB deltas stay below 0.00001 per face; published
mip 0 differs up to 0.00191 in blue. Both captures are in the lower-blue
state seen in the 4.192 instrumented baseline. Same-build readbacks
match Fog, guides and Shadow, while diffuse, ambient and LightAnalyzer
mean vary. These runs bound small lighting variation without explaining
the larger bright-versus-dark difference. See `snow-night-cubemap-drift.json`,
`snow-night-field-drift.json`, and `snow-night-archive-cube-phase.json`.

With the original screenshot command and no additional cube, field or
reduced readbacks, the original binary scores 4.181 stock and 4.099
with phase. The archived 3.911 remains best. Exact D32 against that
frame lets us group pre-Bloom drift by camera-axis depth. At 0–5 m,
the new stock has mean blue lower by 0.00505 and best-fit RGB gains
(0.9842, 0.9846, 0.9556). Above 100 m all three gains are within
0.0011 of one. The difference is strongest on near lit surfaces,
which does not fit a uniform display exposure change. See
`snow-night-plain-archive-scores.json`, `snow-night-depth-bands.json`,
and the signed blue diagnostic `snow-night-stable-archive-prebloom-blue.png`.

The Snow night feedback control uses the original binary and the
same diagnostics, adding only `-CubeNoFeedback`. D32, Fog, guides
and Shadow match. The published mip-0 blue falls on all six faces
and LightAnalyzer mean drops from 0.17091 to 0.06138, while foreground
terrain blue HDR increases by 0.03466. Environment MAE rises from
4.189 to 7.582 and the repeat scores 7.515. This rejects disabling
feedback as a startup or parity fix. Separate the directional cube
sample from normalization in the near-surfaces comparison. See
`snow-night-cube-feedback-ab.json` and `snow-night-cube-feedback-repeat.json`.

The stock LightAnalyzer near-lobe gain reconstructed from its own
mean and visibility is 3.69130, matching the half-float audit within
one storage code. The original packed coefficient is 3.6875. In
32,295 near 0–5 m Pre-Shading samples, swapping just that scalar
changes mean diffuse blue by −0.000252 before albedo and fog.
Feedback-off increases the gain to 6.19639. On the same samples the
gain-only counterfactual raises diffuse blue by 0.16568, while
rescaling the feedback-off diffuse with the stock gain lowers it
by 0.01358. The actual feedback-off delta is +0.14289. Keep the
measured stock normalization. The small native gain correction cannot
account for the larger blue drift. See `snow-night-lightanalyzer-gain.json`.

The E11964 native Diffuse export and E11006 geometry readback retain
19,658 class-4 samples at 0–5 m with native and viewer depth within
20 mm. Current viewer-minus-native signed diffuse RGB is
(−0.01393, −0.03576, −0.00890). Applying the original gain only shifts
blue MAE 0.03731 to 0.03737 in this cohort. At 20–50 m, the blue bias
has the opposite sign (+0.02025). This rules out a shared scalar as a
correction and motivates the near-cohort directional sample comparison.
Use `Run-SnowNativeBrightDay.ps1 -Frame 133790 -NightAmbient
-Tag preshade-ambient-native-depth` and `score-snow-night-native-preshade.py`.

The native PS112 direction rows and its bound PS7 mip 3 are recovered
for 133790. Excluding the footprint of each cube-face edge retains
19,653 of the 19,658 near depth/class matches. Every retained native
direction selects +Y. The viewer's audited directional sample is
lower than the bilinear native sample there by
(0.02001, 0.02111, 0.01492) linear RGB on average. At 20–50 m,
+Y still reads too dark, while +X and +Z read too blue. This comparison
uses the native normals for native lookup and the viewer's actual
sample, so compare both bound cube mips at the same normals before
assigning the entire difference to source radiance. Use
`-NightAmbient -Tag preshade-direction-confirmed` and
`score-snow-night-directional-cube.py`.

The viewer Pre-Shading capture binds set 1, binding 1, mip 5 of
resource 415. The independent 8×8 bilinear sampler reproduces the
near directional audit within 0.000076 at p95 with matched D32.
At the same native normals, the bound viewer mip is lower by
(0.02086, 0.02292, 0.01669) linear RGB across 19,653 near samples.
Using viewer normals instead adds only (0.00087, 0.00184, 0.00180).
The common-direction source difference dominates the near cohort.
The distant cohort includes samples whose viewer geometry/normal input
does not reproduce the audit; exclude them from the source attribution.
Run `Run-SnowDirectionalReplay.ps1 -Tag bound-mips` and
`score-snow-night-common-direction.py`. Compare native and viewer
published mip 0 and raw face sources before changing runtime lighting.

The 133790 +Y shortfall is already in the raw cube. Using exact solid
angles for a shared 8×8 reduction at the 19,653 near directions,
viewer-minus-native blue is −0.05510 at the raw source. Publication
at mip 0 offsets +0.00656 and the bound mip relative to the box
controls offsets another +0.03186, leaving −0.01669. This partitions
the recorded difference without prescribing a filter change. The
viewer published mip 0 is byte-identical in replay and sidecar. The
native raw faces at the last recorded raw writer E988 match the later
PS112 observation. Inspect the cube sky and cloud state rather than
changing the angular filter or gain. Evidence is
`snow-night-cube-source-history-scores.json` and `snow-night-raw-up-cubemap-ab.png`.

In the Snow night cloud A/B, both arms use the same recorded cloud
state in the main view. Enabling `BOTW_CLOUD_CAPTURE_CUBE=1` only in
the cube arm preserves the first three reduced planes and the lower
raw cube face within about 0.00005 RGB. The near +Y blue raw deficit
worsens from −0.05510 to −0.05894. Environment MAE rises from 4.182
to 4.384. Retain the live cube cloud state. The native `sky_postfx_sky`
dome uses `cAmplifierAdhoc=1` for the main view and reads the authored
`amplifier_for_envmap` for environment capture. The baked Snow field
value is 2.0; the viewer dome currently uses the same LUT scale for
both views. Test the authored amplifier before fog mixing on cube
views only. See `snow-night-cube-cloud-state-scores.json` and
`snow-night-cube-cloud-state-full.json`.

`BOTW_CUBE_SKY_AMPLIFIER=1` applies the baked environment sky amplifier
only to the cube-layer dome, before the ground and fog mix. The same
release build completes both night arms. Near +Y raw blue MAE improves
0.05510 to 0.05103 and night environment MAE improves 4.188 to 4.095.
D32, warmup, and the first three reduced planes are exact. The day
holdout worsens 5.250 to 5.671 at exact D32. The day renderer does not
publish the temporal cube handle required by the extra cube audit,
so its holdout uses scene, field and reduced buffers. Keep the switch
opt-in and the current six-frame checkpoint. Release tests pass 200
with four ignored. Reproduce with `Run-SnowCubeSkyAmplifier.ps1` and
`-Enabled` for each frame. See `snow-night-cube-amp-zenith.json`,
`snow-night-cube-amp-full.json`, and `snow-day-cube-amp-scores.json`.

Read back the Snow night baked sky LUT directly from native E11964
PS11 and viewer E15883 set 2 binding 2. The viewer sky region is
256×256 starting at Look row 65. Both RGBA16F alpha planes are exact,
including the horizon transition. On rows 237–255 the viewer-minus-native
mean RGB is (−0.000248, −0.000805, −0.001378) in LUT units. At
dot(light, view) = 0 and v = 1, the bilinear blue difference is −0.000886.
The native E978 dome confirms the same PS0 LUT binding. E973, E978,
E984 and E988 all target raw cube mip 0 slice 3 (−Y), and their six-slice
readbacks match byte for byte. Frame 133790 therefore cannot attribute
the larger +Y raw radiance difference to a live +Y dome or cloud draw.
The +Y content is inherited in this capture. See
`snow-night-bound-sky-lut-scores.json` and the
`native-133790-lavapipe-bound-sky-writer-views/report.json` attachment records.

The December 6 QRenderDoc startup probe succeeded, and the adapted
software Vulkan replays exported the actual DrawTurf D32 target from
E5106/E5329 (142924) and E5681/E5904 (133790). In the foreground
[140,545)×[470,685), native/viewer Turf support is 16,040/15,783
pixels by day and 14,876/14,584 by night. Support IoU is 56.46% and
51.52%. The lower-right holdout reaches 89.90% and 84.50%. The
depth-supported counts are within 2%, so the large foreground
disagreement is spatial. A diagnostic shift of one viewer pixel
left improves foreground IoU in both clocks but reduces holdout
IoU by more than 20 percentage points. Leave the registered camera
and placement unchanged. Compare the projected roots and tips in
the failing area and holdout before changing blade deformation.
The local reports are `snow-142924-turf-native-footprint.json`,
`snow-133790-turf-native-footprint.json`, and
`snow-turf-pair-axis-registration.json`.

The recovered 142924 replay also exported E13225 Fog01 for the two
bright regions and the left-rock control. Effective native/viewer
opacity is 1.389%/2.675% for the bright foreground, 2.046%/2.890%
for the upper mountain, and 0.720%/1.798% on left rock. The ratios
differ by region. Compare the live mask sampling and projector
weights on supported pixels before changing opacity. Do not use
a global multiplier derived from those three means. Local evidence
is `snow-142924-fog01-bright-native-comparison.json`.

The actual 160×90 PS9 binding and viewer producer mask are now
available. On each of the three supported reduced crops, dividing
measured Fog01 opacity by its sampled mask gives effective
projector factors within 0.00042 (absolute) between the two paths.
The viewer's larger mask term explains the higher opacity. The mask
readback reproduced the selected day PNG byte-for-byte.
The native producer's 38 draws reduce its full mask mean from
0.90556 to 0.61193. The last producer output matches PS9 byte-for-byte.
Use `snow-142924-fog01-live-mask-comparison.json` for the sampled
regions and `native-142924-lavapipe-fog01-mask-producer/report.json`
for the native producer bracket. The matched viewer producer audit
finds mean base masks within 0.028 in the three supported crops.
At the upper mountain, the native particle pass removes 1.087 mask
units and the viewer removes 0.570. In the foreground and left-rock
control the particle-pass deltas are within 0.05 units. This viewer
audit used the alternate async warm order and produced a different
screenshot. Keep it as a producer diagnosis, not a new selection.
Local result: `snow-142924-fog01-producer-comparison.json`.
The native 38 mask draws submit one instance each, with firstInstance
a permutation of 0–37 and byte-identical per-draw vertex and fragment
uniforms. Do not equate submitted slots with live particles. Recover
draw-time birth/life data before deciding whether the viewer's 20
warm particles are a count problem or a phase/position problem.

The adapted 142924 replay also exported all 75 original DrawTurf
Post-VS submissions. It validates each live draw identity against
the archived origin, first vertex and triangle count. The foreground
projected-root cohort contains 220 roots, with E5155 and E5170
accounting for 105. The lower-right holdout has eight roots. These
counts describe root centers rather than per-pixel blade coverage.
The viewer trace now joins all 75 ranges by origin, prefix start,
Morton flag and count. With both paths projected through the native
camera and Vulkan's remapped clip Z excluded from unprojection,
foreground roots are 7.42 mm lower (median) and project 1.07 px
down. The tip-relative error is (+0.025,+0.026) px. The lower-right
holdout roots are 9.59 mm lower and their tip-relative error is
(-0.214,-0.086) px. Keep blade orientation and wind fixed and audit
the summary height producer. Do not substitute a global screen shift.
Local result: `snow-142924-turf-projected-root-tip.json`.
The current viewer summary B trace predicts these measured root
heights within 0.011 mm in the foreground. Replacing only the B
oracle in the offline calculation predicts the observed signed
root-height difference with 2.80 mm MAE. This attributes the
height discrepancy to summary sampling / producer values,
with no evidence for changing wind or blade orientation.

For Snow day, rasterizing all 2,860 matched triangles from the original
Post-VS data against its pre-Turf D32 recovers 16,039 of 16,040 foreground
coverage pixels (99.97% IoU) and all 1,862 lower-right holdout pixels.
With the same depth and viewport, the viewer geometry gives
56.99% / 89.26% IoU. Moving only each blade's root Y to its measured
native Y gives 95.34% / 92.02%. Moving root X and Z as well gives
95.44% / 91.83%. Substituting only the native summary B in the sampler
gives 79.77% / 90.87%. These offline controls preserve the shape of
each viewer blade. The native height data is used only for scoring.
Recover the B producer and compare the sampled per-blade values with
the shader's actual sampling before promoting a runtime change.
See `score-snow-turf-raster-controls.py` and
`snow-142924-turf-summary-raster-controls.json`.

The adapted lavapipe replay now reads the day VS2 directly at E5158
and confirms E95/E104/E107/E116 as its preceding writers. E116
matches the readback byte for byte. Relative to the serialized
frame-entry grid, 140 B codes change, with zero changes in the 955
summary taps used by the registered Turf run. Continuous bilinear B
predicts all 2,860 adapted Post-VS root heights to 0.073 mm MAE
(2,854 within 0.25 mm). Rounding the bilinear result to UNORM16
raises MAE to 3.109 mm. This is a result from the adapted replay
backend. Earlier stock replay on a different Vulkan device favored
rounding for its sampled draw.

On a common pre-Turf depth plane the native B plus continuous
interpolation yields 95.34% / 92.02% foreground / holdout IoU.
Removing rounding with the existing viewer B alone gives
56.13% / 89.98% versus 56.99% / 89.26%. The two corrections must be
tested together before changing the runtime. The writer PS1 transform
for the four live quads has the same scale as the independent near
clipmap but a median offset of (−0.06451, −0.06055) mip-1 texels for
the same world-space centers. This supplies a source-derived
phase control (about −0.01576, −0.01481 m) opposite the shift in
the registered fixture. See `snow-142924-turf-sampler-precision-live.json`,
`snow-142924-turf-summary-precision-raster.json`, and
`native-142924-lavapipe-turf-summary-producer/report.json`.

Run the same Intel release build at positive, zero, and writer-derived
phase with `Run-SnowTurfWriterPhase.ps1`. The 955 pre-filter B-code
MAEs are 0.674, 0.953 and 1.571. The corresponding foreground coverage
IoUs are 56.99%, 34.64% and 26.82%, with day environment RGB8 MAEs
5.250, 5.622 and 5.755 under the same non-Fog01 release configuration.
Retain the registered positive phase. Recover the independent layer-7
mip-1 input before applying the original writer transform. See
`snow-142924-turf-writer-phase-image-scores.json`.

`score-snow-height-atlas-lineage.py` independently regenerates the
renderer clipmap and reproduces all 955 runtime B codes in each of
the three tested phase arms. The captured layer-5 parent reproduces
layer 6, layer 7 and its mip 1 exactly. Among 2,379 mip-1 texels
sampled by the zero-phase Turf summary, the current baked layer-6
seed has 1.489 code MAE and the baked layer-5 seed has 5.129. A
captured layer-4 parent propagated forward gives 0.196 and layer 3
gives 0.672. With the writer phase and native layer-7 mip 1, the
summary B error is 0.061 code MAE. Replacing only the native atlas
with the current independent source gives 1.571 codes. The atlas
input dominates this comparison.

The inverse-window seed increases the active-tap error for all
three tested parent spans. On alternating 3 m blocks, a fitted
constant and slope gives 0.566 code MAE on the 474-tap holdout
versus 1.673 uncorrected. Adding the only material with sufficient
support gives 0.518. This does not identify a material-specific
offset. Keep both the source and phase unchanged. See
`snow-142924-height-atlas-lineage-residual-models.json`.

The subsequent authored LOD check changes only the seed source in
the independent atlas reconstruction. LOD 6 at a 500 m parent gives
3.890 B-code MAE in its best phase arm. All other coarser sources are
worse. The current LOD 7 at 250 m keeps 0.674 with the registered
phase, with 0.682 and 0.667 on the separate 3 m blocks. Preserve the
current source for further root height and coverage comparisons.
See `snow-142924-authored-lod-height-controls.json`.

An offline world-Y displacement of +7.42 mm, fixed from the day
foreground root median before checking night, moves foreground
coverage IoU 56.99%→71.40% by day and 52.09%→67.65% by night.
The lower-right holdout moves 89.26%→91.23% and 84.03%→84.49%.
Replaying with each recorded root Y gives 95.34% and 93.43%
foreground IoU. The native self-raster exceeds 99.9% in both.
The shift is a diagnosis using the same pre-Turf D32 and paired
triangle data. Use the offline `snow-{frame}-frozen-root-height-control.json`
reports before considering an independent rendering candidate.

Sampling Y from four submitted independent terrain patches instead
of the current Turf root drops foreground IoU 56.99%→54.29% by day
and 52.09%→49.59% by night. All 2,860 roots in each frame find a
nearby valid terrain triangle. The lower-right holdouts improve to
91.43% and 84.53%. The CPU reconstruction of the authored 64-quad
tile mesh is within 0.03 percentage points across all four cases.
The exact patch capture was at night and supplies a stationary
terrain surface for the day test. See `snow-{frame}-submitted-mesh-raster.json`
and `snow-night-viewer-preshade-cube-turf-terrain-mesh.json`.

The day/night root sampler audit evaluates the registered, zero and
writer-sign atlas phases with rounded and continuous final height.
Wrapped packed-template and independent world UV coordinates agree
to a p95 of (0.109, 0.084) mm. The registered rounded CPU calculation
matches the viewer's 2,860 roots within 0.0164 mm MAE. Both disjoint
3 m blocks favor the registered atlas phase. Continuous final sampling
with that phase lowers root height MAE by about 0.5 mm, but foreground
coverage drops 56.99%→56.12% and 52.09%→51.21% by day/night. Keep the
current Turf setup and focus next on the independently verified night
FieldHaze phase and the startup diffuse drift. See
`snow-{frame}-root-sampling-controls.json`.

Snow day Fog01 uses 20 live particles out of 38 submitted native
slots. The selected viewer repeat also has 20 live particles and
reproduces the selected screenshot byte-for-byte. Its sorted age
distribution is a median five ticks younger; adding five ticks
offline reduces age MAE from 4.6 to 0.4 ticks. This identifies a
timing control to test. It does not validate the resulting mask
or permit replacing the baseline before image comparison.
Local result: `snow-142924-fog01-particle-age-comparison.json`.
The first +5-tick diagnostic reaches the predicted age distribution
and scores 4.771 versus 4.813 on environment RGB8 MAE. The two
pre-Fog planes and base mask match exactly, but the startup order
and birth coordinates differ. Upper-mountain opacity also rises
from 2.89% to 3.37% against 2.05% native. Keep it diagnostic.
The native/world birth comparison confirms that a timing alignment
alone cannot account for spatial particle positions.
The follow-up held the viewer SEAD state fixed across 200 and 205
ticks. All 20 birth positions, birth matrices, random lanes and
lifetimes matched, and all ages advanced exactly five ticks.
D32, pre-Fog01 and the base mask also matched. Mask MAE against
native worsens from 0.18053 to 0.18184, and environment RGB8 MAE
from 4.81314 to 4.82066. Retain 200. The earlier gain from an
unmatched +5-tick run cannot be attributed to age.

### Snow conifer lighting control

Switch only `BOTW_FOLIAGE_EXPAND_LIGHT=1` in the selected day
`paired-visible` run with `-OutputTag conifer-expand-day`. The
warmup, D32 and all five reduced Fog planes match exactly. Original
E10404 class-7 samples within 5 mm of the viewer depth retain 4,263
pixels after excluding hearts. Their presented RGB8 MAE improves
11.033 to 10.081. The 14,400-pixel right-slope holdout is unchanged.
Use `Run-SnowNativeBrightDay.ps1 -Conifer -Tag foliage-class-current`
and `score-snow-conifer-expand.py` to reproduce the class and depth
cohort from the adapted replay.

The day-only `snow-conifer-candidate.json` supersedes the Fog01
checkpoint. Its full and masked environment MAE is 7.556/4.810, with
0/1/2/4-code agreement at 0.353% / 6.138% / 18.168% / 48.234%.
The other five images are unchanged. Full A/B and heatmaps are in
`six-frame-intel-registered-94b216f/snow-conifer-candidate-comparison/`.
The paired review still shows foreground Turf distribution and night
FieldHaze differences. Snow acceptance remains open.

Night's switch run scores 3.938, the two same-build switch-off runs
score 4.187 and 4.186, and the selected older night scores 3.911.
Night warmup and D32 match, but even the right-slope control changes.
Keep the selected older night and do not attribute the night change
to conifer lighting. See `snow-conifer-expand-night-repeat-scores.json`.

### Hillside maple native pair

The restored software Vulkan replays completed the 78333/85916
maple brackets. Strict native transmitting 2×2 cohorts contain
1,451 and 1,385 half-resolution texels and consume mean PS108
Expand alpha 0.974 and 0.184, respectively. Of the cross-frame
retained native owner pixels, 137 meet a 2 cm depth gate. Their
viewer-minus-reference displayed blue bias is +17.07 codes clear
and -0.09 rain. This supports a clock-specific stage check.

For clear 78333, matching native maple ownership and viewer depth
within 2 cm retains 8,250 responding leaf pixels. The viewer is
already +0.02653 blue in linear HDR against native output after
the selected late overlay. Native late-overlay blue contribution
is +0.02710, and the earlier viewer effective air diagnostic is
+0.05172. Those are distinct stages and cannot be directly
substituted. The local reports are
`hillside-maple-native-pair-recovered.json` and
`hillside-78333-native-viewer-same-depth-leaf-air.json`.
On the strict native-owned half-texel subgroup, 5,569 matching
viewer pixels have effective transmission 0.829; the corresponding
native Pre-Shading Shadow.B mean is 0.857. Native Fog RGB means
are (0.01673, 0.02234, 0.03225). The native Shadow and Fog data
were individually validated against their E12659 resource IDs,
formats, lengths and hashes. An optional Guide export had the
wrong slot and was excluded. The transmission comparison is
directional evidence because the viewer probe includes later
stages and the native values precede full-resolution gathering.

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

The E5331 Post-VS rasterization reproduces terminal software D32 on
all 5,156 crop pixels changed by the E5331 knockout, at 0.0030 mm
camera-axis MAE. For the 139 pixels in the native stone cohort the
error is 0.0048 mm. RenderDoc reports a zero viewport at the isolated
event, and the immediate D32 snapshots are identical. Use the signed
native geometry viewport validated against the terminal knockout.
Within this 139-pixel cohort, the viewer clipmap is in front of the
archived stone on every pixel. The clustered fixture writes 134 of
those pixels with the clipmap disabled, and zero with it enabled.
See `hillside-e5331-native-postvs.json` and `hillside-e5331-postvs-cohorts.json`.

Unprojected E5331 vertices occupy a 0.496 m XZ lattice. On those
positions, the authored tile's texel-centered B height has 5.05 mm
MAE against the software vertices, compared with 43.87 mm for the
edge-aligned sampler. Keeping E5331 triangles and replacing only
their heights with texel-centered samples retains all 139 stone-ray
terrain wins. Yet it raises terrain depth MAE against archived
hardware from 13.49 to 23.87 mm there and increases the count closer
than the archived stone from 21 to 54. Keep this diagnostic and the
registered Hillside profile. The local replay payload is
`trace-hillside-native-stone-depth.py` with `BOTW_E5331_POSTVS=1` on the
stone-only dropout. The offline substitution is
`score-hillside-e5331-height-source.py`.

The Intel control `--terrain-clipmap-exclude 5700001B49:2`
feathers to the authored tile heights over four metres
and retains stock height and normal at shared vertices.
The clear/rain environment MAEs move from 8.333/5.109
to 8.274/5.068 within the same build. The 85916 stone
fixture changes depth on four of the 147 archive pixels
and 197 other pixels in the crop. The selected Hillside
profile keeps the original clipmap. See the transfer
`hillside-clipmap-exclusion-depth-comparison.json`.

The earlier isolated exclusion run used the default stone template.
With the same clustered fixture as the full clipmap-off control,
quadrant 2 exclusion restores 138 of the 147 archived stone pixels
while the full clipmap-off control restores 140. The three terrain
MAEs against hardware no-stone depth in the 139 E5331-owned pixels are
184.60 mm (stock clipmap), 16.19 mm (local exclusion), and 15.67 mm
(clipmap off). The 4,052-pixel outside-draw non-stone holdout regresses
from 192.82 to 296.70 mm with exclusion. Keep the registered profile.
Reproduce with `run-hillside-depth-control.ps1 -ClipmapExclusion 5700001B49:2`
with and without `-Clustered`. See `hillside-85916-clustered-exclusion-scores.json`.

Keeping the viewer tile origin fixed, cross 64 and 252 quads with
edge-aligned and texel-centered height sampling. The offline 64-quad
edge-aligned control reproduces viewer clipmap-off depth within
0.224 mm at p95 on the E5331 stone cohort. The 252-quad centered arm
improves the E5331 non-stone cohort against hardware from 74.90 to
34.96 mm, but raises the stone-cohort error from 15.58 to 23.87 mm
and increases early terrain occlusion from 5 to 54 of 139 pixels.
Both other arms exceed 164 mm over the stone cohort. See
`hillside-85916-authored-grid-factorial.json`.

Rasterizing the original E3970 front faces without depth testing
finds 430 covered pixels in the registered crop. All 147 archived
visible pixels match the corresponding projected depth within 1 mm.
Among the 175 extra clustered writes with quadrant exclusion, 108
fall inside the original footprint and are occluded by original
no-stone terrain. Another six are depth ties there. Of the 61 outside
the footprint, 57 lie within one pixel of it. Substituting only the
original no-stone depth would suppress 72 of the 108 inside and
occluded samples. The viewer stone is a median 14.02 mm nearer than
the projected original there. Preserve both terrain and stone geometry
as separate sources of depth error. See `hillside-85916-extra-stone-writes.json`.

The Intel clustered capture records E19179 with all 48 blocks and
576 vertices matched in native index order. Pre-depth footprint IoU
is 74.59% and covers all 147 original visible pixels. The CPU raster
reproduces 317 of 319 captured depth writes within 1 mm. Centroid
X/Z MAE is 0.053/0.025 mm, versus 5.10 mm in Y. After subtracting
each centroid translation, residual Y MAE is 2.91 mm and X/Z MAE
remains below 0.1 mm. Test vertical ground sampling and vertex-local
height separately. Reproduce with `run-hillside-depth-control.ps1
-CaptureViewer -Clustered -NoClipmap`, `Run-HillsideClusteredPostVs.ps1`,
and `compare-hillside-clustered-world.py`.

The original E3970 vertex shader samples resource 47711, a 128×128
`R16G16B16A16_UNORM` summary. The recovered original samples and the
viewer's independent LOD7 height reconstruction explain the expected
vertical difference at the same 576 vertices. Measured viewer/native
Y MAE is 5.143 mm. Subtracting the predicted per-vertex ground term
leaves 0.240 mm MAE and 0.153 mm at p95. Subtracting its per-stone
mean instead leaves 2.956 mm MAE. The existing per-vertex sampling is
appropriate. Compare the summary B producer and the independent
height source before changing the stone mesh or introducing an offset.
Use `BOTW_E3970_GROUND=1` on the stock native capture with
`trace-hillside-native-stone-depth.py`, then
`score-hillside-stone-ground-source.py`.

The frame's four writes to resource 47711 are E95, E104, E107 and
E116. Each is a six-index quad with four wrapped instances. The last
write matches the summary consumed at E3970 byte for byte. The
frame-entry state differs by one B code at 30 texels. None are in
the 80 E3970 bilinear taps or the neighboring 173-texel holdout.
Only two are used by 1,675 disjoint taps from the other stone draws.
The E3970 B mismatch therefore predates the captured frame. Zero
phase scores 0.488 codes over E3970 and 0.737 in the other-draw holdout.
Each tested half-texel shift regresses both. Retain the current phase.
Reproduce with `Run-HillsideNativeGround.ps1 -Detail` and
`score-hillside-ground-summary-codes.py`. The remaining branch depends
on the inherited height state and has low whole-frame impact. Return
to Snow night FieldHaze and the visible foreground differences.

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

The latest six selected frames still rank Tarrey's [960,1056) ×
[384,480) tile first by paired low-pass RGB8 MAE (9.42 / 11.23).
The native HDR bracket and the selected viewer display input keep
7,280 / 7,288 pixels within 2 cm of the original geometry depth.
The body enters primarily between the reduced-effect composite and
the additive draw. Mean native forward red rises by 1.456 / 1.575
on the depth-matched fire body, while the viewer display-input red
is higher by 0.496 / 0.361. The nearby stair and planter receive zero
from that native forward bracket. At night the reduced composite
adds (0.00352, 0.02307, 0.02810) there and the viewer display input
differs by (+0.03715, −0.02146, −0.02282). Analyze the fire body and
the cooler stair veil as distinct draw contributions. See
`snow-conifer-paired-lowpass-20261206.json` and
`tarrey-firebox-stage-bracket.json`.

On 1,937 matched 2×2 night stair and planter footprints, before/after
readbacks show NearFieldHaze adds (0.01431, 0.02644, 0.03096) linear
RGB at mean opacity 0.06381. The earlier viewer sidecar on the
same depth cohort adds (0.00789, 0.01427, 0.01190) at 0.05632.
Per-pixel inferred source blue medians are 0.4593 / 0.2079 on 927
texels with opacity above 1% in both. Substituting native opacity
alone in the premultiplied term lowers blue MAE 0.03493 to 0.03043.
Substituting native source RGB alone lowers it to 0.02595. Both
NearFieldHaze arms write zero in the ground holdout. Fog01 inferred
source RGB agrees within 0.00008 per channel on the stairs. Day
NearFieldHaze adds zero on the matched stairs; Fog01 is active.
The three native writers target the same reduced attachment. Its
PS0 consumer uses a separate resource view. See
`tarrey-stair-veil-writer-scores.json`. Read NearFieldHaze's actual
bound light inputs before changing alpha or adding a global gain.

Tarrey E13330 and E11636 bind textureUnitVS13, a 12×1
LightAnalyzer table, and textureUnitPS10, a separate 16×16
two-mip effect cubemap. Every texel in the six faces of both
mips is (5.5625, 3.625, 2.5) by day and (0.609375, 1.140625,
1.4375) at night. The renderer's NearFieldHaze branch now
has an opt-in `BOTW_NEAR_HAZE_EFFECT_FLAT=1` to use the
existing authored Effect_Flat computed by the live environment.
The test leaves alpha, particle state, analyzer ambient and
the cube coefficient untouched. It uses no captured RGB inputs.
Release builds and 200 tests pass, with 4 ignored.

Reproduce with `Run-TarreyNearHazeFlat.ps1 -Frame 12902` and the
same command with `-Enabled`. Require the 210-tick/7-particle
NearFieldHaze warmup receipt and matched incoming reduced plane,
alpha and D32 before interpreting the result. The first switch-off
process reached screenshot without warming any of the Camera fog
particles. It is an invalid lighting control and its images remain
diagnostic. Use a fresh `-RepeatTag` when retrying.

The retry matched the candidate's complete seven-particle report,
D32, incoming ReducedBuffer and all four alpha planes byte for byte.
On the matched stairs, inferred source blue rises from 0.15010 to
0.46642 versus 0.48532 native, and the premultiplied shared blue MAE
falls from 0.03949 to 0.02809. Presented stair and planter RGB8
MAE falls from 16.681 to 16.301. The nearby ground holdout stays
within 0.002 codes, and environment MAE falls from 5.93863 to 5.90343.
The release executable SHA-256 is
`8DF1020C6E0DD289AB1AD4BE97C059A01AEA5A8B15B7E01D02826693CA880DD9`.

`tarrey-near-flat-candidate.json` supersedes
`snow-conifer-candidate.json` for the six-frame checkpoint by
selecting the new 12902 image. The flag stays opt-in. The day
and other four inputs are the previous selected images. The
649,800-pixel environment mask has 0/1/2/4-code agreement of
2.476% / 21.661% / 33.348% / 48.321% for 12902.
See `tarrey-near-flat-12902-scores-matched.json` and
`six-frame-intel-registered-94b216f/tarrey-near-flat-candidate-comparison/`.

The 12902 CookSet probe removal preserves D32 and the retained
seven-particle NearFieldHaze warmup. The incoming reduced plane is
exact and each later reduced plane differs by at most 0.0000611.
Compare its display-input HDR difference with the sum of the
three original forward draws E11814/E11818/E11822 and Furikake
E11853. On 4,078 depth-matched fire-body pixels, the HDR effect
has 843 native and 1,008 viewer pixels above 0.1, with 64.68%
support IoU. Mean red among active pixels is 8.117 / 8.271.
The signed whole-cohort excess red is +0.367. Pixels active on
only one side account for +0.327, and shared active pixels
account for +0.039. The opaque background has mean red error
−0.006 with the native forward contribution removed. The wider
and left-shifted particle support is the priority before changing
the opaque material or applying a gain. Frame 4188's three
corresponding draws are E13450/E13454/E13458. See
`tarrey-12902-cookset-spatial-attribution.json` and
`native-4188-lavapipe-cookset/report.json`.

Post-VS replay of all three CookSet flame draws confirms the same
ordered nondegenerate triangles on both sides in each clock.
With the native viewport origin and signed height, the raw
projected geometry covers 4,792 / 5,403 pixels (native / viewer)
at night, 87.48% IoU, and 4,466 / 5,401 by day, 82.25% IoU.
The native-to-viewer projected union centroid moves right by less
than 0.6 px in both frames, while the viewer's horizontal P05–P95
width grows by 10–11 px. Camera-space fits on matched corners show
one compressed axis in the original. Main and Sub's smallest
singular values are 0.842/0.848 at night and 0.826/0.831 by day.
Native motion, per-particle ages and baked dynamic scale still
need separating. The controls use earlier recorded Intel captures
and do not substitute geometry into runtime. See
`tarrey-4188-cookset-camera-space.json` and
`tarrey-12902-cookset-camera-space.json`.

CookSet vertex-input readbacks confirm that the three base scale
vectors and the captured emitter transform agree. The native
particles use the same long lifetime (268,435,456 ticks) as the
viewer. The original emitter clocks are 2,874 and 11,588 with
zero birth offsets; the registered viewer draws use age 22.
The common packed static data has a 12-tick scale key track with
X fixed at 1 and a separate cosine scale wave. Wave amplitude is
0.2 on each axis, each period is 60 ticks, random phase is zero
and the phase offsets are 0 and 20 ticks. Evaluating
`1 - 0.2 * (0.5 + 0.5 * cos(2*pi*(age + phase)/60))` yields
X/Y (0.81910, 0.90955) by day and (0.83309, 0.99781) at night,
near the paired affine scales. Add the missing wave for the
verified GPU shader family, using a separate optional effective
wave age for each registered control. Do not advance the entire
warmup to set this phase. Local capture receipts are in
`native-4188-lavapipe-fire-scale/`,
`native-12902-lavapipe-fire-scale/` and
`viewer-12902-intel-fire-scale-storage/`.

An optional `scale_wave_age_frames` in the authored effect probe
now supplies only the cosine wave's age for the verified distorted
CookSet vertex branch. The A/B uses `Run-TarreyCooksetWave.ps1`
with the corresponding frame and optional `-Enabled`. Both arms
use the same 22-tick warmup and seed. The enabled fixture uses
the measured clocks above and the authored static amplitudes and
periods. Shader alpha, track timings, UV, particle positions and
RNG retain their existing inputs. Compare `score-tarrey-cookset-wave.py`
before updating the six-frame checkpoint.

There is a separate CookSet yaw discrepancy. The first original
flame uses the Y sign-flip flag, with random.z = 0.742764 in both
clocks. The matched viewer draw uses random.z = 0.361828. With
the authored 30-degree Y initialization, the difference predicts
the roughly 60-degree rotation found by the rigid fit. The other
two draws have the same sign in both paths. Keep this RNG
diagnostic separate from the scale-wave A/B.

`recover-tarrey-cookset-rng.py` recovers a unique first LCG word
from each captured random attribute. The three original words
agree by day and night. Rewinding the known viewer stream finds
11 advances before each attribute. The same inversion gives
three original flame seeds and constructs a probe-local
xorshift128 state that produces those seeds while retaining the
viewer Furikake seed. This is a prospective control and is not
applied to any of the scale-wave images. See
`tarrey-cookset-rng-inversion.json`.

The matched 12902 scale-wave A/B has exact NearFieldHaze warmup
and D32, exact incoming reduced data and at most 0.0000611 per
later reduced channel. The cookset HDR footprint IoU rises
64.68% to 69.58%, and mean excess red on matched geometry falls
0.3666 to 0.1009. Body RGB8 MAE falls 17.672 to 15.732 and
environment MAE falls 5.90341 to 5.87038. The initial enabled
day arm inherited the night camera haze environment variables
from the preceding process driver. Use a fresh day arm
after the runner's environment reset. See
`tarrey-cookset-wave-12902-scores.json`.

The clean 4188 holdout uses the same Intel release and matches
D32 and all four reduced planes byte for byte. Body MAE improves
16.410 to 13.844, stair and planter MAE 10.087 to 9.469, and
environment MAE 8.76631 to 8.72988. The release test suite passes
200 tests with 4 ignored. The release executable SHA-256 is
`C615BA6AC5749BE54DF47F360BEE03A8E989842CF0A75B27141D30ED8C020D5B`.

`tarrey-cookset-wave-candidate.json` combines those new Tarrey
day and night images with the previous Hillside and Snow inputs.
The six full A/B panels, heatmaps and tolerance scores are under
`six-frame-intel-registered-94b216f/tarrey-cookset-wave-candidate-comparison/`.
Pair acceptance is 0/3. The confirmed next Tarrey control is
the probe-local CookSet RNG state that matches the three native
flame seeds while retaining the established Furikake seed.

The authored probe accepts a nonzero four-word `random_state`
as an alternative to its scalar seed. It seeds the probe's local
xorshift128 only. `Run-TarreyCooksetRng.ps1` compares the old seed
with the recovered state using the same scale wave and 22-tick
warmup. The new authored particle report records each emitter.
Use `score-tarrey-cookset-rng.py` to require that all three flame
random attributes match the original while the complete viewer
Furikake report matches between arms. The discovered state does
not constrain the original Spotlight seed.

The Intel A/B matches all three original flame random attributes
bit for bit on both frames. Furikake, D32 and the NearFieldHaze
warmup report are unchanged between arms. The day reduced planes
are identical and each night difference is at most 0.00006104.
Night flame-support IoU increases from 69.58% to 79.77% and
fire-body RGB8 MAE falls from 15.732 to 13.439. The night ground
holdout improves from 5.492 to 5.188. Day fire-body MAE falls
from 13.844 to 12.403, while the day ground holdout moves from
4.305 to 4.321 and the stair/planter from 9.467 to 9.517.
Full environment MAE improves from 8.730 to 8.720 and from
5.870 to 5.846, respectively. Both optional matched-state arms
are selected in `tarrey-cookset-rng-candidate.json`.
Full panels, heatmaps and tolerances are under
`six-frame-intel-registered-94b216f/tarrey-cookset-rng-candidate-comparison/`.
Pair acceptance remains 0/3. The Intel executable SHA-256 is
`9EF149D6A1B3C9743C431BFE46BBF9B287108DB987C4CCFADCC69DB78883C7F9`.

A same-build seeded CookSet on/off replay on both Tarrey clocks
matches D32 and the reduced-effects controls. Relative to the
native forward-effect sum, support IoU on the depth-matched body
is 77.64% by day and 79.77% at night. The matched night stairs
receive +0.05413 mean red from viewer-only CookSet support. After
subtracting the CookSet contribution, the central paired tile's
remaining signed RGB is (+0.03872,+0.02944,+0.01469) by day and
(+0.00188,+0.00543,+0.00422) at night. Continue treating the day
background separately from the flame support. See
`tarrey-{frame}-cookset-seeded-same-build-attribution.json`.

The authored noise texture has V scroll −0.056 per tick. The viewer
currently scrolls with particle age 22. Native emitter clocks are
2,874 and 11,588, with zero birth offsets. For E11818, inserting the
matched random Y into `−0.8 + 0.056 × age + 2 × randomY` yields
V intercept 649.42182, within 0.00003 of the recorded UV. Relative
to age 22, the wrapped shift is −0.288 cycles by day and −0.304
at night. Validate the optional `texture_scroll_age_frames` on
the noise slot only. Keep simulation age, scale wave, color tracks
and detail texture phase in their respective clock domains.

PostVS readbacks verify all 468 native CookSet vertices against the
two recorded scroll clocks. The largest absolute noise V error is
0.0000603 cycles. The legacy viewer's six draws independently fit
age 22 with maximum V error 0.000000113. Both noise slots use Repeat
addressing on their scroll axis. See `tarrey-{frame}-cookset-native-varying-clock.json`
and `tarrey-{frame}-cookset-legacy-varying-clock-decoded.json`.

The registered scroll A/B passes with identical D32 and identical
authored particle reports. On 4188 the environment MAE improves
8.71988 to 8.68342 and the fire-body crop improves 12.403 to 8.184.
On 12902 the environment improves 5.84555 to 5.77232 and the body
improves 13.439 to 7.464. Depth-matched HDR body coverage IoU becomes
88.03% and 90.76%. Use `Run-TarreyCooksetScroll.ps1 -Frame <frame>`
and `-NativeClock` with direct launch, and `score-tarrey-cookset-scroll.py`.
The first RenderDoc arm exceeded six minutes without a screenshot;
its renderer and obsolete monitor were stopped. The direct retry
provides the selected images. Release SHA-256
`5425148FE90BEF9894DAF1B69924B9455D3A9BE86B554F3C3B9F95EDE4D4FDAE`
passes 200 tests with 4 ignored.

`tarrey-cookset-scroll-candidate.json` is the current six-frame manifest.
Use `six-frame-intel-registered-94b216f/tarrey-cookset-scroll-candidate-comparison/`
for the registered A/B panels, heatmaps, and exact/1/2/4-code scores.
The three pairs still await visual acceptance. Tarrey's highest shared
low-pass tile is now `[768,864) × [192,288)`, at 7.449 day and
6.375 night. Resolve the roof, cliff and foliage ownership before
changing their lighting.

The viewer's legacy replay D32 reproduces the current `[768,864) ×
[192,288)` tile exactly in both frames. Native class 4 matches 6,693
day and 6,713 night pixels at 5 cm. The matched 40–60 m receiver is
distinct from the 150–250 m cliff. The far cohort averages +13.737
RGB8 green by day and +0.034 at night, with pre-Tone green excess
+0.08555 and +0.00078. Daytime cliff shading and shared coverage
require separate controls.

Depth- or coverage-mismatched pixels account for 44.51% of the tile's
RGB8 absolute error by day and 70.46% at night. Native class 7 occupies
1,654 of the 2,049 unmatched day pixels and 2,036 of 2,481 at night.
The median native leaf depth is 47.72/48.09 m in those cohorts. Only
474/22 native class-7 pixels match depth. Locate the dominant leaf
draw and recover its model and frame wind inputs before adjusting
lighting or leaf opacity. See `tarrey-4188-roof-receiver-bands.json`
and `tarrey-12902-roof-receiver-scores.json`.

The placed Maple B_02 instance is I-3 hash 1653331671 at
(3959.3765,234.19362,−1565.6451). Its static baked triangles reproduce
six of eight sampled viewer eye depths within 0.7 mm. Two samples
show the cliff behind it. Native E4474/E3326 uses the 1,890-index
leaf primitive with this translation. Its PostVS triangles
reproduce all eight sampled native D32 values within 6e−8 in
normalized depth. The native 320×64 R16 wind swell binding and
uniform rows 0 and 2 corroborate the DrawCross wind state. Fifteen
of the sixteen float words agree bit for bit. The night blend
weight differs by one float32 step. Pixel History exited before
writing a report; the indexed PostVS and translation check supplies
the verified draw identity. See `tarrey-maple-B-02-static-ray-evidence.json`
and `native-{frame}-lavapipe-roof-maple-index-scan/report.json`.

`prepare-tarrey-maple-wind.py` verifies ground-truth static attributes,
indices and non-wind material data before installing the existing
wind-weighted Maple B_02 asset into both Tarrey overlays. The asset
is shared by instances of that unit. Only this unit has wind weights
in those overlays. `Run-TarreyMapleWind.ps1 -Frame <frame>` and `-Wind`
provide the two arms. The wind-off repeat has exact D32. Native-leaf
depth matches within 5 cm rise 474→1,979 by day and 22→1,915 at night.
Environment RGB8 MAE changes 8.68328→8.13726 and 5.77192→5.51059.
The main roof/cliff ROI improves 12.956→10.215 and 7.456→6.444.
Night native-leaf RGB8 MAE rises 15.988→17.865 in that ROI; the
adjacent foliage crop improves 7.169→5.776. Use the newly matched
geometry to isolate the localized night lighting residual.

The 12902 `-Wind -OmitAuthoredLocalLights` control keeps viewer D32
bit-exact and preserves the particle warmup report. Over 1,915 native
class-7 depth matches within 5 cm in the roof/cliff crop, disabling
the light lane changes mean pre-Tone RGB by only (3.19e−8, 0, 0).
The viewer remains brighter than native by (0.04763, 0.06237, 0.01798)
and environment MAE rises from 5.51059 to 5.92610. Keep authored local
lights enabled. `tarrey-night-leaf-local-light-scores.json` preserves
the control and the adjacent foliage holdouts. The native replay at
`native-12902-lavapipe-roof-leaf-light/report.json` verifies PS 28 at
E11241 and its sampled diffuse, shadow and fog bindings. The E11236
class-4 composition is before the foliage draw.

The `zero` and `one` foliage air probes preserve exact viewer D32
and particle warmup. All 1,915 matching roof/cliff pixels respond
and are written by E11241. On 1,309 interior low-gradient samples,
the surface term contributes (0.04265, 0.05358, 0.01377) to the full
pre-Tone error of (0.04341, 0.05554, 0.01625). In R/G/B, respectively
1,299/1,298/1,309 viewer surfaces exceed the native inference for
every tested 3×3 half-resolution fog tap. The adjacent foliage
holdout's surface term is (−0.00361, −0.00126, 0.00406). The affine
report `tarrey-night-leaf-air-scores.json` records native reduced
atmosphere separately from the native PS 28 result. Inspect material
albedo and diffuse separately on the two cohorts before changing
lighting parameters.

The E3326 bracket identifies 1,181 retained Maple B_02 pixels in the
roof crop and 3,764 in the adjacent cliff crop. The 128 remaining
stable roof pixels exhibit the same sign of surface error. On the
Maple-owned roof pixels, viewer albedo and ambient diffuse explain
only a small negative difference. Their two product-difference
terms sum to (−0.00365, −0.00269, −0.00005) intrinsic RGB. After
subtracting albedo times diffuse, the viewer/native residuals are
(0.08628, 0.10404, 0.02131) and (0.02615, 0.02951, 0.00278).
In the adjacent crop owned by the same draw, those residuals are
(0.02798, 0.03322, 0.00822) and (0.03034, 0.03443, 0.00311).
The remainder includes directional lighting, specular, reflection,
and point-versus-half-resolution sampling. Test cubemap reflection
and the existing radial normal control without changing geometry.
See `native-12902-lavapipe-roof-leaf-material/report.json` and the
extended `tarrey-night-leaf-air-scores.json`.

Night reflection-only `BOTW_CUBE_SIGNAL_AB=no-specular` preserves
D32 and particle warmup. On 1,915 matched class-7 roof pixels, it
removes only (0.00084, 0.00164, 0.00136) from pre-Tone RGB and raises
environment MAE to 5.64222. `BOTW_FOLIAGE_RADIAL_NORMAL=1` also
preserves D32 and warmup. It takes environment MAE to 5.49566 but
raises the roof cohort MAE from 17.71036 to 20.12811, with 1,327
pixels worsening and 403 improving. The matched right foliage
improves from 5.44572 to 5.02636. Keep the selected candidate as-is.
These comparisons are `tarrey-night-leaf-{nospecular,radial}-scores.json`.

The native PS28 `Shadow.R` center tap averages 0.04550 on the
retained roof Maple pixels and 0.49317 in the adjacent pixels
from the same draw. Both cohorts carry the transmitting leaf bit
at all measured pixels. The viewer terrain-deferred shadow atlas
is mostly unwritten at those foliage depths, so it cannot establish
the viewer forward value. Trace the native PS11 copy ancestry,
then distinguish Expand visibility from the cloud projector term.

The shadow copied into PS28 PS11 at E11224 is byte-identical in all
four 48×48 crops to the earlier E10753 and E11186 copies. The later
E11205 five-tap pass reads an R8 intermediate but changes none of the
audited RGBA bytes. The low roof Shadow.R was already present at the
first copy from the pre-shading attachment. See
`native-12902-lavapipe-roof-leaf-shadow-upstream/report.json`.

Native leaf pre-shading PS108 is E9767. In the roof and right
Maple-owned cohorts, the bound `Expand.A` averages 0.04583 and
0.49601 and the written Shadow.R averages 0.04550 and 0.49317.
PS108's 1024² BC4 projector input matches all 11 authored mips.
Its native projector shadow offset uniform is 1 in this night
capture, which saturates the projected visibility to 1. Follow
the `Expand.A` writer and test live cascade visibility in the
forward transmitting foliage path. The early shader-level reading
that transmitting leaves always see `Expand.A = 1` does not hold
for these captured pixels.

The native expand bracket locates the write at E9694. E8681 writes
255 to alpha throughout all four half-resolution crops. E9694 then
changes 2,299/2,304/2,254/732 alpha values across the roof, facade,
right cliff, and sky crops. E9735, E9743 and the PS108 binding retain
the E9694 alpha byte for byte. This is consistent with the existing
Hillside filter result, where red visibility is filtered into alpha.
`native-12902-lavapipe-roof-expand-alpha/report.json` records the
event and resource chain.

The four shared low-pass tiles have paired native depth brackets.
Matched class-4 samples account for 55.7%/77.2% of absolute RGB8
error on right road, 84.2%/80.5% at the building base, and 99.5%/99.8%
at the right window for day/night. The night road signed RGB8 is
(15.59, 7.49, 5.09) on 6,244 class-4 matches. The night window is
(17.92, 11.50, 10.81) on 9,209 matches. See
`tarrey-shared-tiles-scores.json`. Stable receivers are the main
signal in these tiles for the larger follow-up.

The opt-in forward cascade control
`BOTW_FOLIAGE_TRANSMITTING_CASCADES=1` preserves view D32. The night
same-build control preserves particle warmup. Roof foliage MAE
falls 17.714→7.093, but adjacent foliage worsens 5.442→6.599.
Environment MAE changes 5.51288→5.45045 at night and 8.13726→8.39052
by day. The direct live cascade map can explain the night roof
overbrightness but fails the holdout. Keep it diagnostic. The
night and day outputs are in `tarrey-night-cascade-same-build-scores.json`
and `tarrey-day-cascade-scores.json`. The original visibility probe
also exposed a missing WGSL import, followed by a shader name
collision in its retry. The isolated visibility probe was removed.
Keep the successful presented-arm comparisons and native readbacks.

Select both frames in `tarrey-maple-wind-candidate.json` and use
`six-frame-intel-registered-94b216f/tarrey-maple-wind-candidate-comparison/`
for full comparisons, heatmaps, and the canonical mask results.
Visual acceptance remains 0/3.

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

### Hillside right road G-buffer attribution

The actor-free region x=[864,960), y=[480,576) has selected RGB8
green deficits of 7.313 codes in 78333 and 7.498 in 85916.
Native attachment readbacks precede the Expand draws at E11585
and E9273. The viewer's corresponding opaque D32 agrees bit for
bit with the selected PostFX sidecar in all 9,216 road pixels.
The instrumented presentation differs from the selected PNGs by
2.072 RGB8 MAE in clear and 0.030 in rain. Use the selected PNGs
for final scores and the instrumented MRT values for attribution.

Every road pixel is class 4 on both devices. The original
RT0.G=96, RT3.A flag-0 subset occupies 4,785 clear and 4,428 rain
pixels with green albedo deficits of 20.868 and 23.976 codes.
The original RT0.G=0, flag-1 subset has much smaller albedo
deficits of 0.651 and 0.977 codes. Only 404 clear and 78 rain
pixels match eye-space depth within 2 cm. The viewer's median
depth is 0.189 and 0.193 m farther, respectively. The matched
road pixels have a small green surplus at presentation, while
the native flag-1 rain cohort still has a separate 9.765-code
presented green deficit. The fixed upper holdout has a presented
green surplus in both frames. An earlier no-clipmap rain control
raises depth matches from 78 to 769 but leaves a 7.254-code
green deficit. Keep the six-frame candidate unchanged. Local
outputs are `hillside-road-{frame}-rt0-scores.json` and
`hillside-road-{frame}-selected-depth-scores.json`, generated with
`Run-HillsideRoadGBuffer.ps1`, `Run-HillsideRoadViewer.ps1`, and
the two `score-hillside-road-*.py` scripts.

Native blade-only and combined blade/cross/cover fragment-discard
replays leave all road MRT and D32 bytes unchanged in both captures.
The upper holdout changes 15 clear and 13 rain pixels in the combined
replay, and restoring the shaders restores all bytes. Only 7 clear
and 5 rain pixels of the road's final tagged subset have the packed
attachments already present at E1. The road therefore has an
unidentified in-frame change despite surviving the three documented
shader replacements. Locate its writer before making a grass-specific
shader change. The E3970 rain summary A is zero at the sampled road
hit positions. The asset-only three-ramp calculation also stays below
the placement threshold there, even with its slope gate set to one.
The stock / `--field-grass-gbuffer` Intel comparison adds no road D32
writes in either frame, while adding 464 flag-0 D32 writes to each
upper holdout. Road RGB8 MAEs are 10.076 / 10.073 in clear and
9.068 / 9.074 in rain. No arm is promoted. See
`hillside-road-{frame}-grass-verified.json` and
`hillside-road-85916-grass-source.json`.

The rain attachment timeline identifies two different pixel shaders.
E3443 and E3446 bind `1cf547117d229e00` and raise exact agreement
with the final RT0.G=96 class/depth subset from 184 to 3,448 pixels.
E4620 and E4623 bind `6eff96a9a35af80d` and raise agreement from
3,929 to 4,415. Both groups bind RT0 as a color attachment and D32
as a depth attachment. The cohort is therefore established largely by
in-frame raster events outside the original blade/cross/cover dropout.
`hillside-road-85916-native-road-writer.json` records these brackets.

E3443, E3446 and E3449 use DrawCross's `ea7037976b62b796`
vertex shader and the single 256×128 BC3 sRGB nine-mip atlas.
They emit 45, 56 and 52 independent quads, respectively. The
existing `grass/cross-card.ktx2` has the same format and extents.
E4620 and E4623 use the verified DrawTurf vertex shader and have
1,515 and 794 sequential triangles starting at vertex 19,200.
Their counts and first vertices match the recovered DrawTurf
records at `[3180,-1653]` and `[3177,-1656]`. The additional
details and topology are in
`hillside-road-85916-native-writer-detail.json`. Identify the
Hillside DrawCross fixture inputs independently of the former
blade/cross/cover shader family before testing candidate images.

The separate 85916 E13504 FieldHaze_Plus dropout restores the
original replay attachments and shows mean road display RGB8
contributions of +6.355/+6.552/+5.903 codes. The upper holdout
contribution is +0.709/+0.782/+0.576. The adapted stock replay
differs from the authoritative PNG by 0.846 full-image RGB8 MAE.
Use the same-replay difference to quantify the native draw and
the authoritative PNG for the viewer A/B.

The matching Intel RenderDoc A/B uses the existing 198-tick
FieldHaze_Plus warm profile and verifies 40 live particles. D32
is bit-identical over the full frame. The earlier ordinary
capture timed out and the runner verified that its process
exited. In the RenderDoc retry, environment RGB8 MAE improves
from 5.108 to 4.977 and the prior actor-free haze strip from
14.885 to 13.760. The road RGB8 MAE moves from 9.075 to 9.078.
The renderer adds 0.213 green codes there, compared with 6.552
in the native dropout. The six-frame candidate selects the new
rain image for its full-image gain. Its remaining road coverage
does not improve in this A/B. See
`hillside-85916-field-haze-road-scores.json`,
`hillside-field-haze-candidate.json`, and
`six-frame-intel-registered-94b216f/hillside-field-haze-candidate-comparison/`.

`tools/research/recover_drawcross_offline.py` now validates both
Hillside captures. Each uses 189 draws across 23 tiles, including
20 partial-density tiles and zero unsliced full-template draws.
The other fixed-camera cases continue to require their original
full-template marker. The Tarrey 12902 control reproduces 22 tiles.

The same-build DrawCross comparison lowers clear road RGB8 MAE
from 10.076 to 4.967, the native tagged subset from 13.819 to
3.893, and the environment from 8.331 to 8.049. Its output is
selected in `hillside-clear-drawcross-candidate.json`, replacing
the previous 8.373 clear image. In rain with FieldHaze held off,
DrawCross raises 2 cm depth agreement from 2 to 2,609 pixels in
the 3,368-pixel native DrawCross owner cohort and drops its RGB8
MAE from 9.307 to 6.316. Whole-image environment MAE is 5.109
in the control, 5.073 with only DrawCross, 5.120 with only
DrawTurf, and 5.120 with both. The both-route coverage IoU is
77.09%, versus 73.83% for DrawCross alone, but the combined road
MAE is higher. Retain DrawTurf as a rain coverage control.
The fixture generates the per-vertex geometry locally and
uses the existing authored atlas. Its tile parameters remain
registered inputs. The paired A/B logs and region scores are
`hillside-road-{frame}-{cross,turf,cross-turf}-scores.json`.

Combining only DrawCross with the verified rain FieldHaze profile
lowers the environment from 4.977 to 4.925 and overall road RGB8
MAE from 9.078 to 8.867. The road's signed green deficit increases
from 7.328 to 10.723 codes. Haze warmup is byte-identical between
the Haze-only and combined captures. Adding Haze to the DrawCross
capture leaves full-frame D32 unchanged. The selected source is
`hillside-drawcross-haze-candidate.json`; pair acceptance is 0/3.
The next shared Hillside residual is the right canopy and backdrop
x=[1056,1152), y=[288,384). Inspect coverage and class ownership
before comparing the foliage lighting buffers.

The viewer classifies those forward leaves as half-resolution
class 6 while the original full-resolution attachment uses class 7.
Using the upper-left full-resolution sample and a 5 cm depth gate
retains 512 clear and 451 rain leaf texels in the right canopy.
Presented viewer-minus-original RGB8 is (+6.146,+6.361,+6.383)
and (-11.439,-3.106,-0.996), respectively. The upper canopy has
1,623 clear and 1,490 rain matched leaf texels. It has +12.956
blue in clear and -7.596 red in rain. Every original class-7
pixel in both crops has RT1.A bit 1 set in both frames. The
current `FIELD_FOLIAGE_EXPAND` opt-in applies to the separate
opaque foliage lane. Compare the translucent forward route and
PS108 using the shared geometry and two weather clocks before
choosing a treatment. See `hillside-{frame}-right-canopy-scores.json`.

PS108 reads the filtered Expand alpha on the depth-matched right
canopy with mean visibility 0.686 in clear and 0.029 in rain.
The native Pre-Shading Shadow.B means are 0.845 and 0.693. Fog
RGB is (0.0204,0.0266,0.0369) and (0.0763,0.1016,0.0540),
respectively. An upper-canopy 25-texel inter-weather holdout
with both native and viewer eye-depth differences within 2 cm
reproduces the direction of all three changes. See
`hillside-road-{frame}-native-ps108-canopy.json`.

The older viewport-limited viewer air probe responds in the upper
canopy only. Its rain stock readback agrees with the current
no-FieldHaze viewer to within 0.000062 linear HDR channel MAE
and identical D32 in both crops. Among 351 clear and 323 rain
confirmed responding upper-canopy texels, effective viewer
transmission is 0.830 and 0.697. The native pre-shading Fog RGB
and inferred viewer final-HDR scattering are different stages.
The added `BOTW_FOLIAGE_AIR_PROBE` provides zero, half and one
sentinels before the same forward haze function across the full
canopy. It is a diagnostic and is disabled by default. Use the
midpoint as an affine-response test before analyzing the new
right-canopy cohort. The old probe scores are in
`hillside-{frame}-ps108-canopy-air-scores.json`.

Probe arithmetic uses the pre-Tone floating-point HDR sidecar.
The PNG comparison remains in presented RGB8 codes. Use the
captured resource, mip and slice when following a candidate
leaf or background writer with Pixel History.
[Vulkan framebuffer blending and encoding](https://docs.vulkan.org/spec/latest/chapters/framebuffer.html),
[RenderDoc Pixel History](https://github.com/baldurk/renderdoc/blob/v1.x/docs/how/how_inspect_pixel.rst).

The complete Intel affine probe is scoped to the 1280×720 main
view. All six zero/half/one runs have bit-identical D32 and scene
alpha against their selected stock frame. The sky holdout is
exact in clear and within 0.0000001 linear HDR mean error in
rain. All 512 clear and 451 rain depth-and-class-matched right
canopy texels pass midpoint validation. Maximum right-canopy
midpoint errors are 0.000443 in clear and 0.000549 in rain.
Effective right-canopy viewer transmission is 0.820 and 0.668.
The corresponding viewer additive RGB terms are
(0.0621,0.0615,0.0598) and (0.0824,0.1112,0.0629). The upper
canopy retains 1,623 and 1,490 texels and measures effective
transmission of 0.828 and 0.698. Treat those as viewer pre-Tone
measurements. Compare native Tone's actual scene input before
assigning the difference to scattering or intrinsic leaf RGB.
See `hillside-{frame}-foliage-affine-scores.json`.

The probe release builds with `CARGO_INCREMENTAL=0` after an
interrupted incremental link produced LNK1120. Release tests
pass 200 with 4 ignored. The verified executable SHA-256 is
`5A45F355C09A0B64299517404709679DD5F10E9F715EDB967390BEFF00C69471`.
The sentinel images are diagnostic. The six-frame acceptance
manifest remains `hillside-drawcross-haze-candidate.json`.

The same native Tone fragment program identified in Snow is
bound at Hillside clear E16458 and rain E14200. The structured
draw chunks are 26904 and 23566. Both consume a full-resolution
`R11G11B10_FLOAT` scene input at PS1, a lower-resolution Bloom
input at PS0 and write RGB10. Match these bindings before
comparing the native scene with the Intel pre-Tone sidecars.

For matched right-canopy leaf texels, signed viewer-minus-native
linear RGB is (+0.04545,+0.02758,+0.01946) in clear and
(-0.04301,-0.01138,-0.00422) in rain. Normalized red share
is lower by 0.0202 and 0.0447, respectively. The rain matched
field-object backdrop runs brighter by (+0.02029,+0.03031,+0.00738),
opposite to the foliage. The reconstruction separates a shared
leaf chroma residual and a weather-dependent luminance residual
already present at the Tone input. Keep the current exposure.
See `hillside-{frame}-canopy-native-hdr-scores.json`. Trace native
scene-color writers between PS108 and Tone before changing the
forward leaf path. The exploratory full scan was replaced by
the two validated Tonemap draw chunks.

### Hillside Foliage scene-color writer and intrinsic lighting

Replay the native scene attachment around each fullscreen writer with
`Run-HillsideRoadGBuffer.ps1 -Frame <frame> -CanopyHdr -CanopyTimeline`.
On matched canopy texels, native PS28 E15044 (clear) and PS29 E12742
(rain) are the first writers. The only later fullscreen writer that
changes these leaves is the reduced atmospheric composite E15830/E13578.
In the right canopy it adds linear RGB (0.02947,0.03062,0.02080)
in clear and (0.00416,0.01175,0.01353) in rain. Removing the latter
native contribution leaves a viewer deficit of about 0.039 in rain red.
The right and upper canopy mean residual across the unsampled intervals
is below 0.0006 per channel. See
`hillside-{frame}-canopy-scene-timeline-scores.json`.

`score-hillside-canopy-intrinsic.py` removes the native PS108 Fog.rgb
and Shadow.B transmittance from the PS28/29 output and compares with
the viewer affine probe. Its bounds cover convex mixes of the chosen
3-by-3 half-resolution source taps. In rain, viewer red falls below
every tap estimate on 382/431 right-canopy and 1353/1385 upper-canopy
leaf texels. Mean right red is 0.10772 versus a mean native range
0.16377–0.17047. In clear, viewer blue exceeds all tap estimates
on 470/492 right and 1511/1526 upper texels. Separate PS108 diffuse and
the leaf material inputs before considering runtime changes. The
six-frame candidate remains unchanged.

The PS108 Diffuse output is copied into the image consumed by PS28/29
at `textureUnitPS10`. The copy events are E15023 (clear) and E12721
(rain). Other draws write the same allocation before the copy, but
the 48×96 half-resolution canopy crop is byte-identical between the
PS108 output and the actual sampled image in both captures. See
`hillside-road-{frame}-native-ps108-diffuse-chain-v2.json`.
The same byte check verifies that PS28/29 consume the measured
PS108 Shadow at `textureUnitPS11` and Fog at `textureUnitPS13`.

`BOTW_FOLIAGE_AIR_PROBE=albedo` and `diffuse` expose the viewer's
material Albedo and the diffuse ambient input through the same affine
air path. `score-hillside-leaf-lighting-inputs.py` inverts that path
and compares them with the native sRGB albedo and consumed Diffuse.
Release build `9404EC40AE7BC5A51B7730EA58A703D9E533B7E96EF51118B1DE8FA616228AF7`
passes 200 tests with 4 ignored. The clear diagnostic moves one D32
value outside the canopy crops. The rain diffuse diagnostic preserves
D32 but changes overlay alpha on 6 of 451 matched right-canopy texels.
Exclude these six samples. Mean sky-holdout error on equal-alpha
samples is 0.00000082 in rain and zero in clear.

On 445 right-canopy rain texels, viewer versus native Diffuse is
(0.33059,0.39468,0.18300) versus (0.55728,0.63862,0.27866). A
symmetric decomposition of the red `Albedo × Diffuse` deficit of
0.04735 assigns 0.04460 to Diffuse and 0.00275 to Albedo. On 1,490
upper rain texels the corresponding terms are 0.02392 and 0.00085.
Both red and green fall below every native 3-by-3 tap in all 226
right and 1,133 upper rain low-gradient samples. The clear right
Diffuse is also red-low by 0.11398 but blue-high by 0.03315. Clear
upper blue is high by 0.09513, and its mean red is close (+0.00498).
On the upper rain cohort the mean near-lobe weight is 0.99999 and
native openness is 1.0. Follow the actual LightAnalyzer, directional
cube and openness inputs before changing the Diffuse calculation.
See `hillside-{frame}-leaf-lighting-inputs.json`.

The original PS108 reads the 12×1 analyzer table at VS0. Its
near-lobe gain is 1.546875 in clear and 3.40625 in rain. Rain's PS16
shares that table. Clear's PS16 binds a black 4×1 image. The PS108
directional lookup uses native cube mip 3. The viewer's `CubeMean`
draw E7537 reads mip 5. Both levels store 8×8 faces. In the rain
viewer its measured gain is 2.27539 and mean cube luminance is
0.339114. The viewer/native RGB face-mean ratios are 1.10–1.36 for
+Y and 2.17–2.29 for −Y. In the upper canopy, substituting just the
native gain would overshoot by (0.09431,0.13664,0.10573) before
Albedo and Fog. Preserve the distinction between gain and directional
radiance. See `hillside-canopy-diffuse-analyzer.json` and
`hillside-road-85916-viewer-canopy-analyzer-cube.json`.

The rainy `--cube-no-feedback` arm has identical D32 to its same-build
control. Environment RGB8 MAE improves 4.92635 to 4.75294, with
within-4 coverage rising from 23.61% to 25.97%. Crop MAE improves
8.706 to 8.142 on the right and 5.744 to 5.234 above. Mean Diffuse
increases by (0.01487,0.03255,0.01940) on 445 right leaves and
(0.04099,0.06872,0.03864) on 1,474 upper leaves. Mean displayed red
deficit in the right crop still grows from 2.81 to 5.33 codes.
The repeated frame scores 4.75294 and agrees with the candidate
within one RGB8 code on the entire environment mask. Choose this
rain arm in `hillside-rain-cube-feedback-candidate.json`. Its six
panels, heatmaps and exact/1/2/4-code scores are in
`six-frame-intel-registered-94b216f/hillside-rain-cube-feedback-candidate-comparison/`.
All three pairs remain below visual acceptance. The next comparison
follows the rain raw cube's writes before filtering. Reproduction
and ablation scores are `hillside-85916-cube-feedback-{ab,repeat}.json`.

At rain E10347 the native PS108 environment cube is 32623. E270 and
E276 read raw cube 32186 at PS0 and update filtered mip 0 slices 2
and 3. All six raw faces, and all six filtered mip 3 faces actually
sampled at E10347, are byte-identical to their frame-entry contents.
This capture retains the input radiance but lacks the earlier raw
producer camera state. In the central eighth of raw +Y, native mean
RGB is (0.27844,0.34195,0.19904) and the viewer rain mean is
(0.04903,0.06689,0.05302). Turning off feedback leaves that zenith
crop stable while moving viewer mean raw −Y RGB from
(0.43152,0.52898,0.19680) to (0.26796,0.37319,0.13847), closer to
native (0.21989,0.27382,0.10649). See
`hillside-road-85916-native-canopy-raw-cube-producer-v3.json` and
`hillside-85916-raw-cube-producer-scores.json`.

The authored `BOTW_CUBE_SKY_AMPLIFIER=1` control uses the baked 2.0
amplifier on rain cube views. The zenith RGB changes by only
(0.00041,0.00137,0.00240) with identical D32. Environment MAE
increases from 4.75294 to 4.79306 even as the upper-canopy crop
improves from 5.234 to 5.100. Retain the selected feedback-off arm.
`hillside-85916-cube-sky-amplifier-ab.json` records the result.

### Snow Fog01 replay and paired residual budget, 2026-12-06

The four Intel Vulkan frame 142924 arms hold ordinary SEAD advancement,
D32, the two pre-Fog01 planes, and field shadow byte-identical. Stock
and consumer-only reproduce the common Fog01 plane. Producer-only
and both use a second identical plane. The inferred replacement
states in all four arms fail to reproduce the archived weaker plane.
Masked RGB8 MAE is 4.60528 stock, 4.69172 producer-only, 4.61995
consumer-only, and 4.68928 both. This establishes producer sensitivity
to this RNG substitution. Leave the selected Snow pair unchanged and
close this order hypothesis. The report is
`wgpu-startup-check/snow-fog01-sead-replay-results.json`.

Gemini Neon High reviewed the four-way result and recommended avoiding
further guessed RNG offsets and ranking the remaining paired residuals
from archived evidence. Native upper cubemap seams were already
checked in `snow-night-native-upper-cube-seams.json`. Their mean
absolute channel residuals range from 0.0010 to 0.0048, and the
viewer-to-native residual is continuous across the sampled seams. No
isolated inherited +Y face has been demonstrated.

The existing fixed-frame scorer ranks the shared left Snow tile
`[288,192,384,288)` first after a 4-pixel Gaussian low-pass. Its raw
RGB8 L1 contribution to the masked frame is 3.04% at night and 2.50%
by day. Inside its depth-audited 64-pixel core, depth differences over
5 cm coincide with 85.65% and 86.61% of the local RGB8 L1. The
5,120 pixels outside that core retain 72.61% and 64.70% of their local
RGB8 L1 on depth-mismatched pixels. The day D32 cross-check is exact
over the 4,992 pixels covered by the independent export. See
`snow-left-depth-holdout-20261206.json`. Test writer corrections on
this second cohort and other regions before promotion. In Hillside
the adjacent right-hand tiles `[1056,288,1280,384)`
account for 6.91% of the clear and 5.64% of the rain masked RGB8 L1.
The full paired ranking and regional error budgets are
`selected-paired-lowpass-20261206.json` and
`paired-residual-error-budget-20261206.json` in `wgpu-startup-check/`.
Acceptance remains 0/3.

### Snow terrain layout and height cross-check, 2026-12-06

`score-snow-native-layout-stock-surface.py` crosses the archived native
patch layout with the submitted independent surface and the same rock
geometry. All 1,024 captured vertex heights are supported by the stock
surface at their exact world XZ coordinates. Stock Y differs by 81.0 mm
MAE. At the 5 cm paired depth gate, remeshing the independent surface
recovers 43 of 2,502 vetted core mismatches and 21 of 3,360 disjoint
mismatches. The native layout with independent LOD 7 texel-centered
heights recovers 872 core and 36 disjoint mismatches. Across all 3,839
valid disjoint rays, it reduces paired passes from 479 to 121 and
raises night depth MAE from 19.71 to 22.15 cm. Do not promote either
arm. The native-geometry control is conditioned on native terrain
agreement with the measured depth and serves as a bracket, not an
independently recovered solution. Results are in
`wgpu-startup-check/snow-native-layout-height-factorial.json`.

The original dominant terrain draws share the same R16_UNORM
height-atlas resource as the archived Turf summary producer. The terrain
vertex shader sampling path and upstream atlas lineage remain open.
Gemini Neon High recommends ranking the remaining full-frame RGB8
error by native RT0 class and matched D32 before revisiting this tile.

The paired full-resolution RT0/D32 exports (E11006/E10403) agree
byte-for-byte with both archived crops on both attachments. On the
selected pair and environment mask, excluding the left terrain tile,
native class 4 within 5 cm contributes 54.71% of pair RGB8 L1 and the
5 mm subset contributes 27.54%. The 5 mm subset is blue-biased by
2.17 RGB8 codes at night and 3.02 by day. Depth closeness is a cohort
criterion and does not establish a common shading cause. See
`snow-full-class-depth-error-budget.json`.

Gemini Neon High selected the display-input HDR boundary. The
nighttime CPU PostFX cross uses the corrected Bloom RenderDoc archive,
and gates to 5 mm class-4 samples where that archive's scene-input HDR
also agrees within 0.001 per channel with the selected run. On 2,059
left and 3,145 central pixels, the CPU transfer agrees with native
tone within 0.000405 and with viewer tone within 0.000080 per channel
mean absolute linear RGB. The observed tone weights are identical.
With native HDR held fixed, changing only Bloom moves mean absolute
linear RGB by (0.00658, 0.01111, 0.00801) left and
(0.01330, 0.01548, 0.01093) central. With viewer Bloom held fixed,
changing only HDR moves it by (0.00222, 0.00273, 0.00325) left and
(0.02227, 0.02158, 0.01641) central. Both inputs contribute with
different regional importance. Reproduce the HDR/Bloom input cross on
the day frame and disjoint regions before selecting a full-pair
candidate. See `snow-133790-class4-postfx-cross.json`.

### Snow native Bloom closure and paired HDR ceiling, 2026-12-06

Whole-frame native HDR, Bloom mip 1, and RGB10 output were read
back at E14172 and E13537. The captured tone weights agree and the
CPU round-trip has mean error below 0.41 RGB10 codes per channel.
Native Bloom mask shader module 902 runs at original chunks 21168
and 20356. Its fragment constants yield effective thresholds 0.076276
and 1.5, with intensities 0.434310 and 0.100000, respectively. Day
uses nonzero far-level RGB blend factors. The source recovery script
records the descriptor, host write, queue submit, and blend constants.
The native Bloom mip reconstructed from native HDR has channel MAE
below 0.000047 in both frames.

The day Intel RenderDoc capture hit the 3 GiB reserve and the owned
process exited. Two ordinary Intel captures with Bloom enabled and
disabled have byte-exact D32 and agree within 0.001 HDR on all 649,800
masked pixels. Applying the native Bloom recipe to viewer HDR projects
4.19223→4.31838 night and 4.93124→4.93242 day. The bright and dark
holdouts show no improvement. Projecting both native HDR and Bloom
onto the viewer outputs gives 0.95245 night and 1.66650 day. This
diagnostic applies a modeled sRGB8 delta to actual viewer output.
Keep the selected pair. See `snow-paired-native-bloom-recipe-control.json`
and `snow-hdr-bloom-full-cross-133790.json`.

The next diagnostic selected with Gemini Neon High compares
pre-Bloom HDR terms on 3×3-eroded class-4 surfaces with D32 within
5 mm. The shared right cliff [864,288,960,384) already has a
26-ray stage bracket. Use two disjoint controls before promoting a
term. The upper-snow [384,96,480,192) has about 50.1 m median
eye depth and positive day HDR residual in all channels. The
lower-snow [192,480,288,576) has about 3.9 m median eye depth
and negative day HDR residual in all channels. Each has over
3,100 eroded pixels per frame. See `snow-paired-class4-upstream-hdr-tiles.json`
and `snow-class4-three-region-depth-strata.json`. Acceptance is 0/3.

### Snow paired pre-Bloom HDR brackets, 2026-12-06

The paired native readbacks cover opaque HDR, display-input HDR,
RT0, RT1, RT3 and D32. The new opaque and display readbacks match
the older central crop byte-for-byte at the same events. The viewer
comparison uses the recorded reduced buffer to invert its late
composite. The night reduced-buffer capture has byte-exact D32 to
the selected night archive, but small HDR differences. In the three
crops its HDR MAE against the selected archive is 0.00266, 0.00551
and 0.00259. The day control uses the same capture. The native late
replacement is a net increment, not a separately measured scatter
or transmittance.

On 5 mm depth-matched class-4 interiors after 3×3 erosion:

- Right cliff (5,832 pixels per frame): night HDR MAE 0.01683
  becomes 0.00464 with the late net replacement and 0.01289
  with opaque replacement. Day 0.03527 becomes 0.02113 and
  0.01763 respectively.
- Upper snow (3,372 night, 3,199 day): day 0.08453 becomes
  0.02648 with the opaque replacement and 0.07654 with the
  late net replacement. The measured night HDR MAE is 0.00700
  and is sensitive to viewer capture variation.
- Lower snow (3,401 night, 3,394 day): both frames have viewer
  transmittance of 1, zero native late HDR change, and identical
  HDR error before and after the bracket. MAE is 0.00730 night
  and 0.10048 day. The raw day error is upstream of the late pass.

Night archived Pre-Shading Diffuse has blue residuals of +0.04230,
+0.02246 and −0.00819 across the three crops at the tighter
native/viewer guide match. On 2,804 lower-snow rays with matching
native RT1 and RT3 bytes across clocks and luminance above 0.025,
the median viewer/native luminance ratio is 0.9494 night and 0.9638
day. The 10th percentile changes from 0.8832 to 0.6770. Mean
absolute relative error changes from 0.0770 to 0.1048. This indicates
a stronger low-side tail without isolating the contributing term.
Gemini Neon High recommends using direct visibility and specular
incidence to separate irradiance from material response. Require
matched input planes before attributing a fix. The reports are
`snow-paired-hdr-three-region-stage-control.json`,
`snow-night-three-region-diffuse-input.json`,
`snow-native-three-region-gbuffer-pair.json`, and
`snow-near-snow-identical-material-clock-control.json`. Pair
acceptance remains 0/3.

### Snow opacity-controlled daylight residual and Hillside holdout, 2026-12-06

The two archived day viewer direct-visibility fields have exact
D32 and half-resolution depth guides. The offline comparison uses
the nearest of four half-resolution samples within 2 cm and requires
local visibility agreement and agreement between the two archives.
The two Snow clocks share eroded class-4 receivers within 5 mm
and identical native RT1/RT3. In the lower snow crop all 2,802
accepted samples are lit by the archived viewer field. The near
low N·H cohort has 2,311 pixels and day/night relative luma MAE
0.05720/0.07610. The intermediate N·H cohort has 491 pixels and
0.32906/0.08121. The latter has day median viewer/native luma 0.66349.
Both groups have native mean albedo within one RGB8 code per channel
and mean depths within 2.1 cm. Their N·L/N·H Pearson correlation is
0.99575 over the near cohort. The viewer visibility is an archive-based
classification, and the native direct visibility at these near samples
has not been read back.

Following Gemini Neon High's read-only control, hold out entire
16×16 blocks of the 491-pixel cohort. Predicting its daytime linear
RGB residual from N·L and depth gives MAE 0.03491 across ten folds.
Adding native albedo luma gives 0.02609, adding encoded gloss gives
0.03425, and adding both gives 0.02745. The evidence prioritizes an
albedo-weighted daylight comparison. Neither the native albedo
association nor the angular predictors identify the exact failing
term without the viewer's corresponding material readback. Use
`score-snow-opaque-visibility-clock-strata.py` and
`snow-opaque-visibility-clock-strata.json`.

The Hillside actor-free right canopy backdrop [1056,288,1152,384)
provides a cross-scene holdout. Verify original RT0/RT1/RT3 and D32
with each capture receipt, require native class 4 at both clocks,
native depth agreement within 2 cm, viewer-native agreement within
5 mm at both clocks and a 3×3 eroded interior. All 2,325 retained
pixels have byte-exact native RT1/RT3 between clear and rain.
They use viewer class 0. Their selected-viewer RGB8 MAEs are
7.50351 clear and 7.27068 rain, with median display-linear luminance
ratios of 1.189 and 1.213. This is a separate receiver control for
shading changes. The road lacks enough exact-material eroded samples
at 5 mm. See `hillside-class4-common-sentinel-support.json` and
`hillside-right-canopy-fixed-native-class4-sentinel.json`. No capture
or build ran this phase. Pair acceptance remains 0/3.

### Snow low-memory G-buffer readback, 2026-12-06

The archived submitted terrain mesh matches the live Snow day D32
within 5 mm on all 246 sampled intermediate-incidence rays and 1,155
of 1,156 sampled lower-incidence rays in the near snow crop. The
known cliff-rock mesh reproduces none of those rays. This verifies
terrain depth support on the measured rays. See
`snow-lower-surface-submitted-terrain-check.json`.

`BOTW_CAPTURE_GBUFFER=1` enables the normal screenshot scene readback
and adds RT0 (RG8), RT1 (RGBA8 sRGB), and RT3 (RGBA8) from the same main
view's PostFX command encoder. The sidecar ends in
`.gbuffer.rt0-rt1-rt3.bin`. The planes are contiguous with each row
padded to the next 256 bytes. The existing scene sidecar provides
D32 for registration. The offline decoder passes synthetic captures
with widths 129 and 1,280. Run the normal screenshot with
`BOTW_CAPTURE_GBUFFER=1`; score with
`wgpu-startup-check/score-snow-day-live-gbuffer-audit.py`.

The single-job offline release build passed. Intel Vulkan emitted
9,216,000 bytes for frame 142924, with byte-exact PNG, exact masked
D32, and zero pre-Bloom HDR MAE versus the previous ordinary capture.
On the 500 registered intermediate-incidence samples, all viewer
pixels use field class 4. Median viewer/native linear albedo luma
is 0.99557, while median pre-Bloom luma ratio is 0.66452. Viewer and
native RT3 decoded normals differ by median 17.84 degrees, versus
2.34 degrees on 2,738 lower-incidence controls. With the approximate
authored daylight direction, the median clamped N·L ratio is 0.63398
on the 500-pixel cohort and 0.96856 in the adjacent control.

Reconstructing normals from central differences of the two D32
surfaces gives 0.53 degrees median disagreement on the 500 pixels.
Viewer RT3 differs from its own depth-derived normal by 2.08
degrees median, while native RT3 differs from its depth-derived
normal by 18.92 degrees. This establishes a shading-normal source
difference on nearly identical measured geometry. It does not
identify the native interpolation, atlas, or detail mapping term.
Gemini Neon High chose a fixed-input normal substitution in the
deferred compose as the next causality test, and a source comparison
before and after detail mapping. Keep the earlier controls and no
global normal rotation. See `snow-day-live-gbuffer-audit.json`,
`snow-near-viewer-native-normal-transfer.json` and
`snow-near-depth-vs-shading-normals.json`. Acceptance remains 0/3.

### Snow terrain normal source and direct-only control, 2026-12-06

Wii U JP v208 frame 142924 uses fragment module 953 for the 33
terrain draws recovered from the original structured capture.
The module SHA-256 is
`25a5cd5b53bc72ed53fe470a5f86ec9ad8642dd9a94b41fba9710f3efb44feac`.
It uses linear repeat on PS8 and nearest repeat on PS7. PS8 is
native resource 35100, initial member 505; PS7 is resource 34691,
member 477. The draws share their PS constants. The offline
reader found no direct copy, blit, or clear targeting either image
before the terrain queue submit. Recover the original bindings
and 33 VS blocks with `recover-snow-day-terrain-normal-atlas.py`.

Use native D32 to unproject each receiver. Invert the recovered
VS world footprint and apply PS12[14] to sample the primary PS8 layer
7. Exclude pixels within one mesh-grid interval of the secondary
normal blend threshold. Encode the recovered primary base normal
as (R·2−1, sqrt(1−x²−z²), G·2−1) in world space before comparison.
In the 500 matched intermediate-incidence pixels it agrees with
viewer RT3 within 2.12° median but differs from final native RT3
by 18.33°. In 2,738 lower-incidence controls the respective medians
are 2.09° and 3.01°. The two crops above the foreground supply no
primary-atlas holdout under this restriction. This comparison only
brackets the near-terrain normal source.

Both near cohorts select PS7 material IDs 55/8 and carry PS8 B/A
weights (1,0). Native PS11[17] maps material ID 8 to detail layer
8 at UV scale 0.1. The baked table identifies this as
`Snow_SnowPowder_A`. The selection and blend numbers alone do not
explain the normal difference. See
`snow-day-native-primary-normal-atlas-scores.json`.

The CPU Lambert-only proxy substitutes decoded native RT3 while
holding viewer albedo, visibility, field transmission and the
remaining terms fixed. Calibrate only the unmeasured direct-light
RGB scale on lower-incidence spatial blocks. The two disjoint fits
reduce held-out near-control HDR MAE from 0.04354→0.02053 and
0.05104→0.02121. The 500-pixel untouched high-error cohort changes
from 0.39660 to 0.07215 / 0.07687. This measures the size of a
possible normal-only correction. A full shader substitution and
holdout image review remain necessary. No fitted value was moved
into the renderer. See `snow-day-normal-only-direct-proxy.json`.

The original replay bracket maps all 33 tracked draws to a contiguous
terrain draw range. On the 500 intermediate-incidence pixels, 490
RT3 values change inside that range. All 500 RT3 and D32 values at
the end are byte-identical to pre-Expand. The 2,738 lower-incidence
controls also retain exact RT3 and D32 after the range. This places
the normal difference inside terrain shading. The preceding
renderpass first writes normalized depth to image 1551123 with
module 804 at draw chunk 12993. The next renderpass includes that
image at color slot 7. Its 80 module-951 terrain draws (13001–13226)
precede the 33 module-953 draws (13231–13323). Module 951 writes
normalized linear depth to slot 7, and module 953 samples the same
image through PS3 view 1551132.

Hardware eye depth before versus after the 33 draws differs by
0.04785 m median on the anomalous 500 and 2.58505 m median on the
lower-incidence controls. The old RT3 bypass flag is clear in both
cohorts. Using hardware depth as a proxy and the shader's upper
bound of 15 for the blend slope, 331 of 500 and 267 of 2,738
samples fall inside the unsaturated range. The attempt to read PS3
itself reached the 3 GiB memory reserve and exited. Until PS3 or the
branch weight is measured, this characterizes the potential terrain
blend cohort and leaves detail-normal composition open. See
`snow-day-terrain-normal-bracket-scores.json`.

Gemini Neon High selected a read-only plane test. On the 331 anomalous
low-gap pixels, the final normal lies within 0.38° median and 1.42° P90
of the plane spanned by the prior RT3 and primary atlas normals.
The other 169 anomalous pixels have 0.62° median and 2.02° P90. The
median position along the encoded segment from prior to fresh is
0.1887 for low gap and 0.5386 for the other cohort. With no fitted
parameters, use the independent renderer's current
`terrain_overlap_weight` formula with measured prior RT3, primary
atlas normal, the old flag, and hardware depth gap as PS3 proxy.
Its angular error controls remain diagnostic. The two target medians
are 0.71° and 1.74° against native final RT3. The low-gap lower-incidence
control median is 0.62°, but the remaining lower-incidence control
median is 5.70°. This strongly favors a terrain overlap transfer for
this local defect over a uniform detail-strength change. The viewer's
actual prior texture and normal writer still need verification, along
with day/night and cross-scene holdouts. No production setting was
changed. Pair acceptance remains 0/3.

The same Intel Vulkan binary also completed a single frame 142924
with `BOTW_FIELD_TERRAIN_OVERLAP=1`. The existing prior pass extracts
`ObjectMaterial` draws. On 649,800 environment pixels, enabling this
pass changed 1,490 RT3 pixels and zero D32 pixels. On the 500 registered
terrain targets it changed zero RT0/RT1/RT3 pixels, zero D32 pixels,
and zero pre-Bloom HDR values. Target RGB8 MAE stayed at 21.25667.
Full environment RGB8 MAE was 4.93124 with the pass off and 4.93003
with it on. The comparison is in `snow-day-overlap-viewer-prior-score.json`.
This clears the existing object prior as a fix for these terrain targets.
The capture's vertex constants separate the earlier draws into 25 at
125 m, 29 at 250 m, and 26 at 500 m. All 33 later draws use 62.5 m.
The indexed triangle test in `attribute-snow-prior-coverage.py`
unprojects archived D32 into world space. The 62.5 m module-953 draws
cover 500/500 targets and 2,738/2,738 controls at final depth, a positive
control for coordinates and index decoding. None of the 80 module-951
draws cover their prior X/Z positions. This also holds for the tested
143 module-945 draws at chunks 12326–12733 and the module-949 draw at
12739. These exclusions apply to the tested geometry and do not name
the writer. See `snow-day-native-prior-coverage.json`.

The original attachment trace shows that passes beginning at chunks
11447 and 12998 load the same RT3 image (1556087) and D32 image
(1502286). The intervening module-804 at 12993 outputs only to the
linear-depth image (1551123). RT0 is already class 4 over the entire
96×96 bracket before module 953. With Gemini Neon High, narrow the
earlier writer search using representative target rays and the
pre-convert command stream. Earlier pixel histories for another Snow
crop include non-module-945 opaque writers and are candidate evidence
only. Matching those writers by shaders, index count, and base vertex
leaves candidate chunks 10703, 10713–10721 (odd chunks), and 11139/11141
for module 914007, plus 11555, 11588, 11708, 11741, 11747, 11768, and
11798 for module 1320. Test their geometry against the lower Snow target
rays before attributing either family.

`attribute-snow-opaque-candidates.py` checks all 385 earlier
module-914007 draws with captured mesh positions, transforms, near
clipping, viewport, and screen-space D32 interpolation. None matches a
target within eight D32 ULPs. The closest target candidate is 0.14233
D32 away. In the other crop, 13 archived control pixels agree within
eight ULPs. Module-1320 DrawCross chunk 11459 covers all 500 under a
conservative geometry bound. Its unblended RT3 alpha is `4*k/255`,
while all 500 measured prior bytes are `4*k+1`. This excludes DrawCross
as the direct prior RT3 writer. The adjacent control includes 222
samples with `4*k` where that exclusion does not apply.

Initial capture bytes match only 5/500 prior RT3 pixels and 0/500
prior D32 pixels. Filter the remaining draws using both output packs.
The 22 module-1324 draws at chunks 12031–12094 use RT0 class 4 and
second-channel code 96, matching 496/500 targets, and can write RT3
alpha `4*k+1`. Their VS1323 geometry samples a texture before projection.
Evaluate that geometry at the archived D32 rays. The module inventory
is `snow-prior-direct-rt3-d32-modules.json` and the tested candidates are
in `snow-day-prior-opaque-candidates.json`.

The module-1324 shader pair is DrawStone. The CPU reconstruction in
`attribute-snow-textured-mesh.py` matches original chunk 12040, Snow
cell `(-3675,-2805)`, on all 496 code-96 targets. Both prior D32 within
2 mm and prior RT3 within one RGB8 code hold at all 496 pixels. Median
absolute eye-depth error is 0.060 mm and P90 is 0.124 mm. Only 16 are
within eight D32 ULPs. The adjacent cohort has 340 joint matches.
None of the four code-0 targets has DrawStone triangle coverage.
The no-fit CPU overlap control, with the viewer field normal as the
slope proxy, takes final RT3 angular error from 17.89° to 1.28° median
and from 24.79° to 3.33° P90 on the 496. The original stone is 48.99 mm
behind the viewer terrain at median. See `snow-day-prior-textured-mesh.json`.

`recover-snow-drawstone-fixture.py` checks that the day and night
captures submit the same 22 cells and 276 clustered blocks. The packed
vertex and index prefixes equal the independently generated template.
All 54 atlas subresources match the existing baked FlowerStoneAlb KTX2.
The diagnostic fixture supplies only cell parameters. The renderer
generates its own geometry from those inputs and the Snow bake.

Snow day Intel Vulkan A/B with the same binary and the existing
`--stone-fixture` main-pass route leaves the PNG byte-identical and
changes zero environment D32 and RT3 pixels. The environment stays
at RGB8 MAE 4.93124 and all 0/1/2/4-code scores are unchanged. In the
target cohort the stock eye-depth MAE is 1.19 mm versus native final
terrain and 71.27 mm versus native prior stone. This is a negative
control for the current post-terrain depth-tested DrawStone route.
Minimum sampled available physical RAM was 5,685 MiB. Reproduce with
`Run-SnowFog01Chroma.ps1 -Arm paired-visible -StoneFixture` using the
fixture above. A/B, heatmap and `scores.json` are in
`snow-day-drawstone-native-cells-94b216f`.

The opt-in Vulkan arm is `BOTW_FIELD_STONE_PRIOR=1`. It rasterizes
DrawStone into the existing prior albedo, RT3 and eye-depth targets
with a separate reverse-Z depth attachment. Terrain reads them in a
later pass using the existing overlap weight. Regular DrawStone remains
in the main field pass for standalone visibility. The isolated prior
arm uses no object-prior draws unless `BOTW_FIELD_TERRAIN_OVERLAP` is
also enabled. Use `Run-SnowDrawStonePriorAB.ps1` with one build for
both arms, followed by `-Frame 133790` for the night holdout.

The independently reconstructed native DrawStone pre-depth footprint
contains 23,245 pixels and is byte-identical across the Snow frames.
The two native final D32 and RT3 crops also match exactly on the 500
day-selected target pixels. The holdout reads the night observations
from `native-133790-lavapipe-paired-hdr-stages/report.json` and keeps
separate scores for the native footprint and pixels more than two pixels
beyond it. Pair acceptance remains 0/3.

The same Intel Vulkan release (`01E8B4591CDC…`) completed both
DrawStone prior A/Bs. Final D32 stayed byte-identical over 649,800
environment pixels in both pairs. The day and night RT3 changed on
449 and 461 environment pixels respectively, and 229 of the 500
target pixels in each. No RT3 changes extended beyond the native
footprint plus two pixels. The target median final-normal error was
17.843° → 17.695° in both. Day target RGB8 MAE was 21.257 → 21.025
and night 4.523 → 4.519. Environment MAE was 4.931241 → 4.930982
and 4.342365 → 4.342381. The night test is a same-binary holdout.
The selected Snow checkpoint still stands. Reports, full A/B images,
and heatmaps are under `snow-{day,night}-drawstone-prior-on-94b216f`.
All four captures exited normally. Lowest sampled available RAM was
5,179 MiB and highest sampled renderer working set was 3,322 MiB.

`diagnose-snow-drawstone-prior.py` substitutes the renderer's existing
baked 0.375 m height lattice in the reconstructed draw. In the 456
shared target projections the modeled viewer stone is 91.2 mm farther
from the camera than the native prior at median. Native prior gap
behind final viewer terrain is 49.0 mm at median. The independent model
predicts a 148.5 mm gap with the viewer ground source. This is a CPU
diagnosis. The four Vulkan captures did not read the prior attachments.
Gemini Neon High selected a cropped GPU readback of the actual prior
eye depth and RT3. Split the CPU depth and normal substitutions on that
readback before changing the stone height source. Test any proposed
authored height fix on the Snow night holdout and a separate scene.

An asset-only CPU `HeightClipmap` replay uses the same source and
coordinate rules as the registered viewer terrain. It raises the
modeled stone to a 6.04 mm median prior-depth lag versus native on
496 targets, from 91.34 mm on 456 covered by the current baked
lod path. Predicted normal error is 6.78° median with complete
clipmap inputs, 2.34° with clipmap depth and native prior normal,
and 5.73° with native depth and clipmap prior normal. On the 132
matched vertices of draw 12040, the clipmap model moves the
median screen error from 14.45 px to 2.23 px. Its P90 per-vertex
normal error is 0.75°. The image-space normal errors therefore
include changed interpolants from projected geometry. The packed
native 128×128 summary directly samples the `tera_normal` atlas
for R/G. Against its archived contents, current and clipmap
height-derived normals have 0.90° and 0.94° median error in the
local 247-texel neighborhood, with 0.67° and 0.73° on 2,413
holdout texels. Do not tune the finite-difference stencil on this
evidence. The diagnostics are `snow-day-drawstone-prior-ground-diagnosis.json`
and `snow-drawstone-summary-normal-audit.json`.

The Intel crop readback (`BOTW_CAPTURE_SNOW_STONE_PRIOR=1`) confirms
actual viewer coverage of 456/500, median prior depth lag of 92.0 mm,
and median prior normal error of 32.18°. Feeding the live prior into
the CPU blend predicts the measured GPU final normal within 0.40° at
P90. On the same 456 covered pixels, the final normal error medians
are 17.67° live, 17.87° with only native depth substituted, 16.90°
with only native prior RT3 substituted, and 1.28° with both native
inputs. Both native inputs produce at most 4° error on 424 samples.
The height change must re-rasterize geometry so its projected prior
normal can change with its depth. A screen-space depth offset would
retain the wrong normal samples. See `snow-day-stone-prior-readback-94b216f/prior-readback-scores.json`.

Readback uses 144 KiB, with RT1, RT3, then R32F eye depth, plus 512-byte
row pitch over the `[192,480,288,576)` crop. Final D32 and RT3 match
the earlier prior-enabled run byte for byte. The separate startup has
RGB drift outside the geometry footprint, so prioritize the verified
G-buffer measurements for this comparison. The cropped readback
renderer exited with 5,512 MiB minimum sampled available system RAM.
The same-binary Snow day A/B uses
`Run-SnowDrawStonePriorAB.ps1 -CompareClipmapHeight`, with the visual
height source enabled by `BOTW_STONE_CLIPMAP_HEIGHT=1` in the candidate.
Prior coverage increases from 456/500 to 496/500. On the 456 shared
pixels, median absolute prior eye-depth error falls from 92.00 mm to
6.44 mm and median prior normal error from 32.18° to 6.59°. The target's
median final RT3 normal error falls from 17.69° to 6.53° and display RGB8
MAE from 21.025 to 4.915. Across the 649,800 environment pixels, RGB8
MAE falls from 5.03538 to 5.00040 and agreement at 0/1/2/4 codes goes
from 0.290/5.683/16.140/43.004% to 0.290/5.688/16.164/43.092%. Outside
the native footprint plus a two-pixel margin (631,358 pixels), final
D32 is exact across the A/B and one final RT3 pixel changes. The minimum
available system RAM is 5,664 MiB. See
`snow-day-stone-height-on-94b216f/{scores,height-ab-prior-scores}.json`
for scores, and the same folder for the full-frame triptych and change
heatmap. The release SHA-256 starts with `6228B85186D5`.

The same-binary Snow night holdout (`-Frame 133790`) repeats the target
final RT3 normal improvement from 17.69° to 6.53° and changes target
RGB8 MAE from 4.519 to 4.479. Environment RGB8 MAE moves from 4.34238
to 4.38103 and agreement at 0/1/2/4 codes goes from
0.001/3.412/11.259/36.390% to 0.0005/1.571/10.245/36.017%. Outside the
expanded footprint, D32 is exact and one RT3 pixel changes, with RGB8
MAE rising by 0.03851. A fresh candidate A/A changes only two
off-footprint pixels, with exact D32 and prior readback. The A/B
changes 269,009 off-footprint RGB8 pixels. Its reduced haze planes
after DistantFieldHaze and NearFieldHaze are exact. The first
difference appears after the live projected Fog01 draw, with 105,319
of 230,400 texels changed, and persists after FieldHaze. All four
planes are exact in the candidate A/A. Check which Fog01 input
changes with the stone height, starting with its unmerged near mask.
See
`snow-night-stone-height-on-94b216f/scores.json` and its triptych and
heatmap. Minimum available RAM was 4,306 MiB.

The prior-height route remains opt-in. The selected images and the
0/3 pair-acceptance count are unchanged. Prioritize remaining errors by
absolute RGB8 error summed over disjoint regions and by whether matched
native attachments can establish the first divergent pass. The highest
two 96-pixel grid tiles in the day candidate start at (192,96) and
(576,0) and account for 2.93% and 2.89% of the environment error.
The left-rock tile at (288,192) accounts for 2.40% by day and 2.45%
at night. The archived rock-stage captures supply 999 native-owned,
depth-matched pixels there. Its signed red/green RGB8 errors are
-6.38/-4.94 by day and -4.60/-4.12 at night. See
`snow-stone-height-rock-matched-stage-comparison.json`.

Same-binary night repeats with `-TraceFog01` share the same camera-set
SEAD stream positions (222 for the Fog01 consumer and 225 for the
producer) and match both warm particle reports byte for byte. The
post-Fog01 plane matches across the height A/B at that initialization.
The whole-environment RGB8 MAE is 4.37922 → 4.38102, versus
4.34238 → 4.38103 in the unmatched A/B. The remaining difference
appears after FieldHaze in the reduced pass. The placement change still
repeats the final target normal improvement independently of Fog01.

The crossed control replays both camera sets from a four-word advance of
the recorded states, holding the recorded 200-tick warmup. It changes
103,786 of 230,400 post-Fog01 texels at either height, with byte-exact
D32 and prior readback within each height. At either Fog01 state,
switching height leaves the post-Fog01 plane exact and changes just
three texels in the final reduced plane. The advanced state was
experimental and did not reproduce the original unmatched control
plane. The advanced-state height A/B still differs at 63,620
off-footprint pre-Bloom HDR pixels (environment RGB8 MAE 4.32811 →
4.34125); the common-state A/B differs at 69 such HDR pixels. Within
both height A/Bs, the camera-set and FieldHaze warm reports are
byte-exact, and the captured half-resolution FieldFog, ambient and
shadow agree outside the expanded footprint. The next diagnostic
should separate forward weather particles from other contributors to
the pre-Bloom HDR change. See `score-snow-night-fog01-crossover.py`
and `snow-night-stone-height-fog01-crossover.json`.

In the advanced-state night pair, 10.08% of the off-footprint pixels
change in pre-Bloom HDR. The median absolute log-luminance ratio is
zero. On pixels with at least 0.005 change in one linear RGB channel,
99.80% of the RGB difference energy projects onto the first principal
direction, and all three channel changes have the same sign. The
changed pixels span background depth strata. This supports a
translucent-draw test; background D32 does not give particle depth.

The diagnostic keeps `FieldSnow` simulation, upload and shared SEAD
advancement active. It logs its warm report and can replay a captured
state with `BOTW_FIELD_SNOW_SEAD`. The visibility switch
`BOTW_HIDE_FIELD_SNOW_DRAW=1` applies only to its transparent draw.
Use `Run-SnowDrawStonePriorAB.ps1 -FieldSnowAudit visible` with the
same advanced Fog01 state, then use its recorded FieldSnow state for
`-FieldSnowAudit hidden`. Require matching warm reports, D32, and
reduced planes within each visibility A/B before attributing the
pre-Bloom HDR delta.

All four Intel Vulkan captures completed on release
`2A8F6161340A31B9CF58739004ED314B9D60C0B5F0B8842AAA12554FCC7A414C`.
The FieldSnow, Fog01 consumer, mask producer and FieldHaze warm
reports match byte for byte across all arms. For a fixed height,
hiding only FieldSnow preserves D32, all four reduced planes and
the DrawStone prior readback exactly. It changes 38,835 pre-Bloom
HDR pixels outside the expanded stone footprint at either height.
The dominant RGB direction of that visibility delta has cosine
magnitude 0.99999987 to the earlier 63,620-pixel residual. With
FieldSnow state matched and its draw visible, the height A/B changes
only 67 off-footprint pre-Bloom pixels (MAE 1.38e-8), and the hidden
pair changes 61. This identifies the visible snowfall phase as the
source of the earlier broad discrepancy.

Visibility-off is an attribution control. Its whole-environment
RGB8 MAE is 4.23766/4.23997 versus 4.33943/4.34125 with the draw
visible. Keep snowfall live and the selected frame unchanged. The
native 133790 follow-up should fingerprint the Flake_Near/Far
shaders independently from ground-blown snow, and read HDR immediately
before and after the identified draws. Compare coverage plus HDR
increment quantiles by depth and screen region before touching the
simulation. See `score-snow-night-fieldsnow-audit.py`,
`snow-night-fieldsnow-visibility-audit.json`, and the paired PNGs,
heatmaps and scores in the four `snow-night-stone-snow-*` directories.
Minimum sampled available RAM was 5,250 MiB.

The baked GameResident gives FieldSnow Flake_Far
VS/PS SHA-1 `c0b91eb1f0537f7ba98b912a57d98ca98f36750f` /
`e4829f72466b8fb4845ff14e36d91b04013dadd7`, and Flake_Near
`e473e0260a865af8f026886b13c189ed792bf36f` /
`46dde26bffe3c029685d8026cf149b3fe3fba654`. FieldSnowHeavy shares
those fragment programs and has different vertex programs.
Test_Env_Snow uses a different pair. Match both stages before
selecting a native event, then measure the nonzero HDR mask and
luminance increment quantiles inside it.

The 133790 native HDR bracket finds nine instanced additive draws
with D32 tested and depth writes disabled. E13900/02/04/06/08 use
156 instances per draw with VS `20fa49fd20b4c177` and PS
`bad14adbedb9e66b`. E13915/17/19/21 use 79 instances with VS
`044917bef1e36ab9` and PS `94ec6c5b40468847`. Both sample
`tex_202f2000_fmt0034` and the active weather cube. The second
also binds the scene-depth texture. Each group matches 17
nontrivial authored snow uniform windows and zero Test_Env_Snow
windows. The five- and four-copy counts match the normal FieldSnow
Flake_Far and Flake_Near EP04 parameters respectively. The
FieldSnowHeavy variant specifies ten and five copies. This
assignment uses capture state and authoring data. The exact
GX2-to-SPIR-V crosswalk remains open.

Across the same environment mask, the native nine-draw HDR delta
changes 7,814 pixels exactly and 4,432 pixels by at least 1/256 in
one channel. The matched viewer visibility A/B changes 39,253
exactly and 16,078 above the same threshold (3.63× the native
count). Four-connected components at this threshold number
107 native and 106 viewer, with median areas of 15 and 67
pixels. Conditional luminance increments have P50/P90
0.00781/0.06716 native and 0.00744/0.06253 viewer. The
projected footprint and vertical band distribution warrant
comparison before the blend intensity. See the bracket receipts,
`coverage.json` and `native-viewer-snow-support.png` under
`native-133790-lavapipe-forward-particles`. The current public
Cemu implementation includes shader input and pipeline context in
the display hash.
[LatteShader source](https://github.com/cemu-project/Cemu/blob/main/src/Cafe/HW/Latte/Core/LatteShader.cpp)

All 1,096 native instances also have a captured Post-VS triangle.
The fully on-screen nondegenerate set includes 207 far and 83 near
triangles. In the w=64–128 stratum, the 115 far triangles have a
median area of 24.82 px². In w=4–8, the 36 near triangles have a
median area of 342.03 px². The next comparison should use the same
clip-space extraction on the independent renderer and compare
projected area, clip w, and area times w² in corresponding bins.
This holds the fragment opacity mask outside the geometry measure.
See `score-snow-native-particle-geometry.py` and
`native-133790-lavapipe-forward-particle-geometry/projected-sizes.json`.

The viewer's frozen warmup record permits a CPU projection of
particle centres before the GPU cover test. With the authored
EP04 boxes and every loop copy, 485 far and 107 near centres
fall inside the viewer frustum. The native Post-VS counts for
centre-in-frustum, valid, nondegenerate triangles are 209 far and
86 near. Viewer CPU centre median w is 98.31 far and 7.30 near,
versus native fully-screen triangle median w 111.71 and 8.11.
These populations differ in their inclusion tests. The selected
viewer CPU median geometric areas before cover are 0.13484 and
0.01559 m², and the largest active viewer near triangle is
0.04057 m² before camera placement. Native near triangles in
w=8–16 have median view-space area 0.06121 m². This evidence
favours measuring the number and depth of contributors surviving
the vertex cover test before changing the authored scale.
See `score-snow-viewer-particle-centres.py` and
`snow-night-stone-snow-visible-off-94b216f/fieldsnow-cpu-centres.json`.

The fresh 1280×720 capture hit the existing 3 GiB reserve at
2,588 MiB and was stopped. Its partial run is kept under
`snow-night-stone-fieldsnow-geometry-94b216f`. The archived viewer
capture opens successfully on Intel. Its initial extractor
found zero matches with the narrow draw-count filter. The
expanded scan uses the bound area-loop block plus the authored
static uniform to establish the two draw identities.

The archive's storage bindings identify viewer E17727 as Flake_Far
and E17730 as Flake_Near through their exact authored static blocks,
EP04 half-size and loop count. The Post-VS comparison retains 201
viewer/207 native far triangles and 93 viewer/83 native near
triangles. In the main far strata (w=64–128 and 128–256), viewer
median view-space area is 0.90× and 1.12× native. In the two
well-sampled near strata (w=4–8 and 8–16) it is 1.48× and
1.53× native. Corresponding projected pixel areas are 1.83×
and 1.27× native. Near face cosine medians are above 0.997
in both geometries, and median w is 7.67 viewer versus 8.11
native. The archive uses a different observed phase from the
warm-report experiment above.

The HDR bracket uses preceding actual draw events E17722 and E17727.
Using event minus one returned identical HDR for each arm. With
the corrected bracket and the 1/256 threshold, far coverage is
685 viewer versus 622 native pixels. Near coverage is 13,961
versus 3,812 pixels (3.66×). Conditional near median absolute
luminance increments agree to 0.00001 linear HDR. Prioritize the
Flake_Near footprint, tracing the native size/depth and fragment
coverage paths before changing scale or opacity. See
`viewer-133790-fieldsnow-draw-bracket/{report,comparison}.json`.
The original serialized 133790 capture supplies the Flake_Near
SPIR-V modules. Their SHA-256 digests match the replay receipt
for E13915. The fragment uses two snow texture samples, the PS4
scene-depth sample, and the PS10 weather cubemap, followed by an
alpha-reference test. Local `flake-near.{vs,ps}.{spv,glsl}` files
in `native-133790-lavapipe-forward-particles` retain the checked
modules and disassembly for the size/depth and coverage audit.

The native size expression uses Euclidean eye distance (d), with
`min(d,2)/2` below its near threshold and `max(d,5)/5` above it.
The viewer already follows this formula for the same vertex shader
family. Native PS4 scene depth is R16_FLOAT, decoded as
`1 + 24999 * sample`. Native particle depth is
`25000 / (25000 - 24999 * forwardDepth)`; the depth difference
is saturated over 1 m. The exact native shader roundtrip retained
all HDR bytes. Removing depth fade at fixed geometry increases the
significant pixel count from 3,812 to 3,874. Removing the second
alpha sample decreases it to 2,327. Doing both yields 2,378.
See `native-133790-lavapipe-flake-near-alpha/{report,scores}.json`.

Constant-fragment replay preserves D32 before and after the draw
for each renderer. It measures 28,429 native and 43,114 viewer
depth-tested pixels (1.52×), versus 3,812 and 13,961 with stock
shaders (3.66×). The viewer's earlier color changes under the
shared pixel shader replacement; measuring each draw against its
own before target preserves the isolated additive delta. The
texture-alpha-only probes at 0.02/0.125/0.4 retain
24.35/8.34/2.36% of native geometry and 55.34/20.52/4.90% of
viewer geometry. See `snow-night-near-solid-footprint.json` and
`snow-night-near-sprite-mask-scores.json`.

Native Flake_Near's VS builds both texture coordinates from
`attrDataSem13`, the primitive's vertex UV stream. The viewer
was generating them from position for this program. Primitive
`0x0cc1dd9e` has 1.6123× higher authored-UV scale per axis
(2.5995× area). A scoped same-frame viewer VS replacement in
archived E17730 changes only the UV source. The stock shader
roundtrip, pre-draw HDR and D32 are exact. Significant draw
coverage moves from 13,961 to 5,882 pixels (native 3,812).
The corrected 5,882 pixels cover 13.64% of the archived
viewer's unchanged depth-tested footprint, close to 13.41%
in the native bracket. The remaining coverage mismatch is
consistent with the measured geometry footprint ratio.
Full environment RGB8 MAE improves 4.19223 → 4.18223, exact
agreement 0.0497 → 0.0562%, with 1/2-code agreement
5.149/23.077 → 5.318/23.608%; 4-code agreement moves
53.253 → 53.027%. The baseline and candidate full-size PNGs
and change heatmap are under `viewer-133790-snow-near-authored-uv`.
The archive's selected 3.91107 benchmark still scores better.

The runtime now selects authored UVs for the verified
`e473e0260a86` vertex program in `effects/run.rs`. Fresh Intel
Vulkan night captures use matched FieldSnow and Fog01 warm
reports, G-buffer, reduced haze and D32. Environment RGB8 MAE
is 4.33943 → 4.27935, and agreement at 0/1/2/4 codes is
0.0146/3.0617/10.5765/36.6179% → 0.0146/3.1405/11.0697/37.5531%.
The Snow day negative control has identical PNG bytes, D32,
G-buffer and reduced haze. Minimum free RAM across the four
runtime captures is 6,562 MiB. The release SHA-256 prefixes
are `2A8F6161340A` baseline and `5AE62C9263E3` candidate.
Reproduce with `Run-SnowNearAuthoredUvAB.ps1` and
`score-snow-near-authored-uv-runtime.py`. The scores, triptychs
and heatmaps are in `snow-{night,day}-near-uv-authored-94b216f`.
Keep the selected images and 0/3 acceptance. Resume the larger
Snow day differences from the matched daytime Fog01 mask
producer and the upper-mountain receiver crop.

### Snow day Fog01 producer RNG and mask attribution

Frame 142924 `VolumeMaskAdd01test` has 20 live particles in both
the native replay and the archived viewer replay. Native 38-draw
prefix snapshots and viewer E14956 prefix snapshots reproduce their
respective archived R16_FLOAT masks byte for byte. At the upper
mountain, mean mask depletion is 1.08707 native and 0.75878 in this
viewer archive. Ten native and six viewer particles contribute there,
and scaling each particle to unit peak still leaves 2.32067 versus
1.42651. The signed sums retain texel steps that increase the mask.

`score-snow-fog01-mask-lcg.py` in the local `wgpu-startup-check`
directory inverts the four float RNG lanes. Rewinding seven draws
from the first lane and evaluating the authored filled cylinder
reproduces the birth-local positions of all 38 native particles
within 3.82e-6 m. The historical viewer replay shares none of the
20 live native RNG states. The two streams have inter-birth draw
gaps of 18 or 19 in different orders.

The fresh Intel Vulkan probe pins both SEAD streams and runs 205
producer warmup ticks per arm. Changing only the producer initializer
recovers 16 of 20 native live RNG states by ordinal. Both arms share
the exact D32, Fog01 consumer report and pre-Fog01 reduced haze planes.
Upper-mountain RGB8 MAE drops from 6.57548 to 2.65705, foreground MAE
rises from 9.68703 to 10.13607 and left-rock MAE rises from 8.38636
to 8.48264. Environment MAE drops from 4.94019 to 4.78324. Agreement
at 0/1/2/4 codes is 0.31179/5.73115/16.30886/42.68790% versus
0.32472/6.75608/19.56771/47.69668%. Keep the selected Snow day
4.80967 image and the 0/3 acceptance status. The initializer was
recovered from this capture and is suitable for diagnosis only.

Re-score with `score-snow-fog01-phase-probe.py`. The full-image
triptych, heatmap and `scores.json` are in the local
`snow-day-fog01-phase-native-stream-94b216f` directory. Use
`native-142924-lavapipe-fog01-particle-stages` and
`viewer-142924-fog01-mask-particle-stages` for the exact replay masks.
Compare per-birth RNG draw gaps and age deltas before another GPU run.

The follow-up tested all 37 native inter-birth gaps and 19 viewer
gaps. An 18-draw gap takes 9 ticks and a 19-draw gap takes 11 ticks
in both streams. Each of the four mismatches in the seed-only probe
is two ticks early and one LCG draw behind, then recovers on the
next birth. The authored rate of 0.18 implies a post-birth accumulator
in [0.04, 0.06) for the first native live slot, versus [0.08, 0.10)
for the fresh 205-tick warmup. Four extra births in the pre-roll put
the viewer in the native accumulator window.

`Run-SnowFog01CadenceProbe.ps1` uses the existing renderer and a
245-tick producer warmup with the initializer rewound 94 draws from
the first native live RNG state. It matches all 20 live ages and
all 20 RNG states. D32, pre-Fog01 reduced haze and the consumer
warm report are exact versus the seed-only arm. Environment RGB8
MAE is 4.78324 → 4.73069 and 0/1/2/4-code agreement is
0.32472/6.75608/19.56771/47.69668% → 0.37827/7.05048/19.93552/48.61665%.
Foreground MAE improves to 9.29300, upper mountain regresses to
2.92629 and left rock is 8.49197. Minimum free physical RAM is
7,493 MiB; peak renderer working set is 2,805 MiB.
`score-snow-fog01-phase-probe.py --cadence` writes the triptych,
heatmap and `scores.json` in `snow-day-fog01-phase-native-cadence-94b216f`.
This is a frame-specific control. The baseline selection and
acceptance stay unchanged. Check matched particles' current
positions and the differences that remain after Fog01 composition.

With matched cadence, birth-local positions agree within 3.82 µm
and the viewer birth transform has a nearly constant world-space
offset of (+8.06, +3.71, −4.88) mm. The viewer's local positions
stay at their birth positions. Native current positions were not
read back. The separate `day-fog01-native-cadence-mask` run reproduced
the exact PNG, but this executable exports only four reduced haze
planes and no low-resolution mask under the older audit switch.
An identical-mask substitution still requires a mask readback path.

`score-snow-fog01-cadence-residual.py` decodes native R11G11B10_FLOAT
and reconstructs the viewer's pre-composite HDR using its archived
reduced haze and postfx D32. The 96 × 96 foreground crop has 0.08888
linear RGB MAE before the late composite, 0.01905 MAE in the
composite contribution, and 0.09886 at postfx input. Upper mountain
has 0.02599, 0.01383 and 0.02246 respectively. Prioritize the
foreground pre-composite residual. Keep the remaining Fog01 mask
substitution as a diagnostic for a later pass.

### Snow day foreground receiver attribution

`BOTW_REPLAY_SNOW_FOREGROUND_FIELDS=1` in the local
`export-snow-native-rock-stages.py` reads the three bright/control crops
at E10403. Foreground native RT0 and D32 match the archived full-frame
readbacks byte for byte. `score-snow-foreground-receiver.py` registers
the earlier viewer Expand lane crop against the 245-tick cadence viewer.
Viewer full class and D32 agree on all 9,216 foreground pixels. Native
and viewer eye depth agree within 2 cm on 8,516.

Erode the depth-matched class/lane masks by one pixel. Native class 4
to viewer object lane 5 retains 4,887 pixels, with 7.962 RGB8 MAE,
0.04427 estimated pre-composite linear RGB MAE, and 45.43% of the
tile's absolute display error. Native class 7 to viewer leaf lane 6
retains 1,774 pixels, with 10.039 RGB8 MAE, 0.14971 estimated
pre-composite linear RGB MAE, and 20.79% of the tile error. Leaf
interiors have higher pre-composite MAE than the matched leaf edge
cohort (0.14276). Both cohorts have zero median viewer full RT1 and
RT3 because the inspector is reading the field attachments, while
the two cohorts use the forward object and leaf lanes. These fields
cannot establish the albedo or normal used by either forward draw.

The local `foreground-receiver.json` is under
`snow-day-fog01-phase-native-cadence-94b216f`. Inspect the verified
viewer forward writer for the class-4/lane-5 interiors first and
compare its material and bound illumination to native. Keep the
class-7/lane-6 interiors as a separate positive residual control.
Pair acceptance stays at 0/3.

#### Snow day forward object geometry probes

`score-snow-foreground-receiver.py` selects six object and four leaf
probes from eroded depth/lane interiors by proximity to each spatial
cell center. The selection does not use color error. The direct Intel
replay timed out with no receiver receipt. The bootstrap retry reached
Vulkan initialization and hit the 3 GiB physical-RAM reserve. The
single-draw retry hit the same reserve during Intel replay open. Both
memory-guarded retries shut down the owned replay. Free RAM recovered
to 8,698 MiB and no renderer or replay process remained.

The CPU fallback `score-snow-foreground-cliff-geometry.py` verifies the
previous nine rock control rays within 5 mm. The B-2 placement
655250352 of `FldObj_CliffSnowLargeWall_D_02`, `Mt_Cliff2` primitive
with 6,519 indices, matches viewer eye depth at (239,128), (239,167),
and (271,167) within 0.031 mm. The other three object probes are 12.72,
21.81 and 13.42 m in front of the nearest match to this cliff model.
All four leaf probes fail this cliff geometry match. This establishes
a geometry candidate for three probes. The forward HDR writer and its
shader bindings remain unverified for these three pixels.

See `foreground-cliff-geometry.json` under
`snow-day-fog01-phase-native-cadence-94b216f`. Start the next check
with the matched 6,519-index primitive's sampled albedo and native RT1,
then run cropped diagnostic forward probes on the normal Intel startup
path if replay RAM remains insufficient. `Run-SnowForegroundForward.ps1`
retains the memory-guarded capture replay procedure for later use.

#### Snow day cliff and trunk material control

The bounded CPU scan in `score-snow-foreground-material.py` tests 58
available scene placements within 100 m in X/Z of the original probes.
The three nearer object rays match `Obj_TreeConiferous_A_Snow_01`
`Mt_Tree_Trunk` geometry within 0.153 mm. A second baked trunk LOD
also matches one of those three rays. The three farther object probes
retain only the established 6,519-index `Mt_Cliff2` match in this scan.
The bounds and unavailable model names are recorded with the result.

The 16 × 16 grid selects 29 depth-matched object-lane interior rays
without using their color error. It yields 13 sampled `Mt_Cliff2`
rays and 13 sampled `Mt_Tree_Trunk` rays. The CPU sampler uses the
baked BC1 data and ray-interpolated UVs, with derivative-based mip
estimates and fixed mip 0 through 3 controls. Cliff albedo is brighter
than native RT1 by mean (+7.38,+7.92,+7.77) sRGB8 codes. The fixed-mip
cliff albedo MAEs range from 7.28 to 8.79 codes. The median estimated
cliff normal error is 0.91°. Trunk albedo MAE is 2.28 codes with a
small negative signed difference, while trunk pre-composite HDR has
positive residuals in all three channels on average.

A CPU multiplicative albedo-ratio proxy takes pre-composite linear RGB
MAE from 0.07678 to 0.05422 on cliff and from 0.05650 to 0.06671 on
trunk. This proxy also scales the additive terms and therefore serves
as a prioritization test only. Prefer a normal-startup Intel forward
probe for actual base color and pre-haze lit RGB at the same pixels.
Use the trunk as an illumination control and avoid a shared material
gain. No renderer setting or selected frame changed. Results are in
`foreground-material.json` under `snow-day-fog01-phase-native-cadence-94b216f`.

#### Snow day live forward albedo and pre-haze RGB

An offline single-job release build (`DE96A4AA8547`) adds the opt-in
`BOTW_OBJECT_FORWARD_PROBE=albedo|lit` switch. The object forward
shader only substitutes RGB in the 96 × 96 registered Snow day crop
of the 1280 × 720 camera. It preserves fragment alpha and all existing
depth tests. `Run-SnowFog01CadenceProbe.ps1 -ObjectForward` takes the
`stock`, `albedo`, and `lit` arms. The three Intel Vulkan captures
share exact D32, alpha, RT0/1/3, reduced haze and HDR outside the crop.
Stock also matches the previous cadence PNG and HDR byte for byte.
Minimum sampled available RAM is 3,279 MiB and peak renderer working
set is 3,335 MiB. The release build took 5m 09s.

`score-snow-forward-probe.py` reverses the recorded late composite to
recover the substituted linear RGB. On 13 cliff rays, actual viewer
albedo agrees with the CPU sample at 0.69 sRGB8 MAE and is brighter
than native RT1 by mean (+7.31,+7.62,+7.62) codes. On 13 trunk rays,
the signed difference is (+0.69,+0.77,+1.31) codes, with 4.21 MAE.
The trunk CPU sample predicted a small negative average, so use the
live result for its sign. The viewer's stock-minus-pre-haze RGB means
are (+.0434,+.1801,+.2623) on cliff and (−.0699,+.0220,+.1246) on
trunk. Those are viewer-side effects only. Native RT1 was read at
E10403, and the native material's own pre-haze output is still
unmeasured for these rays. See `forward-probe-scores.json` in
`snow-day-forward-probe-stock-94b216f`. Verify the native 6,519-index
cliff draw's albedo inputs before changing material behavior. Use
the trunk samples to separate illumination and forward haze.
The selected checkpoint and 0/3 acceptance stay unchanged.

#### Snow day native cliff vertex tint

The serialized frame 142924 index/transform scan tests six opaque
6,519-index draws. All share the normalized baked index sequence.
Only chunk 11028 matches all 13 registered cliff depths within eight
D32 ULPs. The next candidate covers two rays and misses their depth.
The matched draw uses VS 1384673, PS 914007 and descriptor set 1558690.
Both shader modules match the archived SPIR-V byte for byte. PS4 and
PS5 bind views 1492582 and 1492999, sample layer 52 for both UVs, and
use linear within-mip filtering with nearest mip selection. The captured
PS4 array's mip 0 matches all 83 baked layers. The remaining mips of
layer 52 differ from the baked chain.

The captured packed UV0/UV1 streams match the baked UVs exactly and
vertex alpha matches within 3e-8. The captured vertex RGB is grayscale
and spans 0.44094 to 1.0, while the baked vertex RGB is white. Native
PS914007 blends the two albedo samples and multiplies the result by
`Sem5.x`, the red component decoded from `_c0`. The CPU controls
against native RT1 are 7.692 sRGB8 MAE for the existing baked path,
0.974 with only the captured tint restored, 0.718 with baked mips and
nearest mip selection, and 0.333 with the captured texture and sampler.
The last control stays within one code per channel on all 13 rays.
Reproduce with `score-snow-native-cliff-writer.py`. Its receipt is
`native-cliff-writer.json` under `snow-day-fog01-phase-native-cadence-94b216f`.

The baker retains the authored grayscale tint for the verified
`cliffA006__Mt_Cliff2` shape and the forward shader applies it to both
albedo layers. The previous bake's neutral RGB is verified at 52,030
vertices across 89 Snow array blend streams. The single-job offline
release `cargo check -p bake` passes, with a minimum 5,975 MiB free
RAM. Available RAM stayed below the full build's 7 GiB startup guard.
No corrected GLB or live candidate was generated. A source BFRES and
a scoped rebake are needed to exercise this material change in a full
render. Pair acceptance stays 0/3. In the meantime, the native trunk
search has three 2,082-index opaque candidates in command buffer 271
(chunks 8290, 8296, 8298, VS 1046/PS 1045). Verify their placement
and depth before tracing their native lighting inputs.

#### Snow day trunk placement and forward-air control

`score-snow-native-trunk-writer.py` matches the baked 2,082-index
trunk to native chunks 8296 and 8298 by index sequence and authored
placement. The two placements cover six and seven of the registered
trunk rays. Their maximum transform coefficient difference is
4.87e-5. The third matching index sequence, chunk 8290, is a
different placement. The native replay hit the 3 GiB RAM reserve
before checking the identified G-buffer draws.
Keep the final depth/write check open. The extracted VS1046/PS1045
bytes match the serialized shader records. PS1045 binds bark albedo
at PS3 with linear within-mip filtering and nearest mip selection.
All eight bound bark albedo mips match the bake byte for byte.

`score-snow-trunk-guided-air.py` holds the measured viewer pre-haze
RGB fixed and substitutes the viewer's depth-guided half-resolution
Fog and Shadow.B. The 201-sample normal-guide sweep gives mean
0.05477–0.05513 linear HDR MAE across the 13 trunk points versus
0.05650 stock. On the 12 points with all four viewer depth taps
within 0.12 m, it gives 0.05802–0.05842 versus 0.05974 stock.
The largest change from stock in any channel is 0.00785. This
isolates differences between the two viewer air paths. Native
pre-shading lighting and haze at these receivers still need readback.

The same viewer release `DE96A4AA8547` also completes the
`-ObjectForward stock|lit -LocalObjectLighting` control. Use the
actual `LocalObjectLighting` runner argument. The outer environment
variable alone was cleared by `render_fixed_baselines.ps1` and made
the first attempt an A/A. The verified A/B retains exact D32,
G-buffer, alpha and all reduced haze planes. Each lit diagnostic
retains its stock HDR bytes outside the probe crop. On the 13 trunk
rays, local-minus-shared pre-haze lit RGB averages
(+.00008,−.00065,+.00018), and pre-composite HDR MAE is
0.05650 → 0.05628. This leaves the trunk discrepancy largely intact.
On the cliff control, mean pre-haze RGB changes by
(+.03405,+.03922,+.03901), and pre-composite MAE increases from
0.07678 to 0.09821. Full environment RGB8 MAE regresses from
4.73069 to 4.93849. Agreement at 0/1/2/4 codes changes from
0.37827/7.05048/19.93552/48.61665% to
0.33087/6.59018/18.63096/45.43906%. The two corrected captures
used at most 3,321 MiB renderer working set with 3,824 MiB minimum
available system RAM. Both renderer processes exited. Reproduce with
`score-snow-local-object-light.py`. The report, triptych and heatmap
are in `snow-day-local-light-v2-stock-94b216f`. Leave the selected
frame unchanged and trace native light terms or the viewer's
direct, ambient and specular components for the trunk.

#### Snow day trunk lighting components

The scoped `OBJECT_FORWARD_PROBE` capture also exposes `direct`,
`ambient`, `specular` and `local`. These are direct diffuse, ambient
diffuse, summed direct specular and environment reflection, and
local lights plus emissive respectively. Use
`Run-SnowFog01CadenceProbe.ps1 -LightingComponents -ObjectForward`
for the `stock` control and each term. Release `006ADBD1EC8B` built
offline in 5m 03s with a minimum of 4,318 MiB free RAM. The stock
PNG, HDR, G-buffer, D32 and reduced haze match the earlier stock.
`score-snow-light-components.py` validates capture controls and
linear RGB additivity against the previous measured pre-haze result.

`score-snow-trunk-normal.py` compares the baked bark BC5 normals to
native RT3 at the 13 matched trunk rays. Captured nearest mip
selection reduces median angular error from 1.741° to 0.533° versus
the trilinear CPU estimate. Mean absolute clamped N·L error falls
from .01476 to .00372 with the same daylight direction. This CPU
check isolates the normal-sampler contribution to Lambert shading.

All five Intel Vulkan frames completed. The four probe arms share
exact D32, RT0/1/3, alpha, four reduced haze planes and HDR outside
the crop. Closure against the prior pre-haze readback is within
0.000529 linear RGB per channel at the 26 points. The trunk's
luminance comes from 66.61% direct diffuse, 15.09% ambient diffuse
and 18.30% combined specular and reflection. Local lights and
emissive are below the readback's precision on the tested trunks.
The cliff control is 61.30% direct, 12.46% ambient and 26.23%
specular and reflection. The nearest-mip Lambert-only proxy moves
the measured trunk direct signal by 0.00713 mean absolute linear
RGB. This does not assign the remaining error to the direct term
without a native component comparator. Minimum sampled free RAM is
3,215 MiB and maximum renderer working set is 3,507 MiB. The receipt
is `lighting-components.json` in `snow-day-light-components-stock-94b216f`.
Use the native direct visibility on registered trunk receivers as
the next comparator. Keep the existing selected image and 0/3
pair acceptance.

### Snow day trunk Shadow.R coverage check, 2026-12-06

`wgpu-startup-check/score-snow-trunk-native-visibility.py` verifies the
archived E11337/E11341 payload hashes and compares their overlapping
half-resolution texels. Shadow, Fog and Diffuse are byte-exact for
all 1,376 cells with four native class-4 full-resolution pixels. The
class-7 control is exact on 470, 787 and 0 of 1,033 cells respectively.
Both native draws use the same framebuffer with depth compare Equal,
depth writes disabled and stencil test disabled. This provides a
measured basis for using the later Shadow readback on the covered
class-4 cohort.

Of 13 confirmed trunk rays, ten pass the four-tap class-4 and 12 cm
matched camera-depth guards. Six of ten have four native and four
viewer Shadow.R taps all at 255, regardless of the gather weights.
At (279,167) the four native taps span 221–250 against 255 in the
viewer. Keep this local visibility difference distinct from the
residual on the six fully lit interior rays. The archived attachments
bound the sampled term on the audited footprint. The effective
native and viewer forward visibility factors still need a consumer
check, including the viewer's forward fallback branch.

Result: `snow-day-forward-probe-stock-94b216f/trunk-native-visibility-scores.json`.
Perfectly correcting *all* class-4 pixels within the day readback
footprint could remove at most 0.44872 of the selected 4.80967 masked
RGB8 MAE. A trunk visibility correction there covers a smaller subset.
Keep the fully lit subset and the three rejected rays as material and
depth-edge controls for a broader hypothesis.

For the next batch, use captured-stage substitutions to estimate the
full-frame headroom in both Snow frames before another GPU A/B. Start
with native class 4 at matched depth, checking pre-Bloom HDR and late
effects separately. Use disjoint bright and dark regions and the other
fixed pairs as controls for any shared renderer change. Gemini 4 Neon
(High) independently recommended testing full-frame headroom before
implementation and switching branches on weak holdout transfer. The
vendor brief used a generic renderer scenario. A captured-input
substitution is a diagnostic ceiling, with normal-route renders still
required for acceptance. Pair acceptance remains 0/3.

### Snow full-frame opaque and composite counterfactuals, 2026-12-06

Run `wgpu-startup-check/Replay-NativeSoftware.ps1 -Frame 142924
-MemoryAdapted -MeasureSnowRock -SnowHdrStages -SnowFullOpaque` and
repeat for 133790 with the 3 GiB memory reserve. Both serial replays
completed. The full `R11G11B10_FLOAT` opaque readbacks at E13237 and
E13247 and the archived full display inputs agree with all four
corresponding stage crops byte for byte in each frame.

`score-snow-full-opaque-composite.py` retains 62,911 day and 68,428
night class-4 interiors with a 5 mm depth gate and 0.001 HDR agreement
with the selected archive. Substituting native opaque into the viewer's
measured composite changes pre-Bloom linear HDR MAE from 0.02534 to
0.00427 day and from 0.00549 to 0.00458 night. On day bright interiors
it changes 0.05021 to 0.00107. On the broader archive-only cohort
(194,821 day and 195,307 night), it changes 0.02653 to 0.00941 day
and 0.00583 to 0.00320 night. Day opaque shading is the strongest
confirmed lead. Night opaque and late-effect priorities depend on
archive registration and native transmittance. A late substitution
sensitivity at assumed transmittance 0.5 / 1.0 gives 0.00102 / 0.00204
night on the registered cohort and 0.00191 / 0.00382 on the wider one.
The native scatter and transmittance have to be separated before
using this counterfactual to choose a standalone night fix.

Perfect presented RGB on the registered cohorts could remove at most
0.30747 day and 0.32575 night from full environment RGB8 MAE. Extend
the day opaque comparison beyond the registered cohort before making
a whole-frame claim. Separately verify the night right-cliff late
composite against a capture with a matching display input. The generic
Claude Opus 5.5 (High) review recommended the paired opaque substitution
and separate attenuated and negligible-late-effect controls. Results are
in `snow-full-opaque-composite-headroom.json`. Acceptance remains 0/3.

### Snow night right-cliff FieldHaze scatter, 2026-12-06

Run `Replay-NativeSoftware.ps1 -Frame 133790 -MemoryAdapted
-MeasureSnowRock -SnowNightLateStages` with the 3 GiB RAM reserve and
score with `score-snow-night-late-stages.py`. Vulkan copy chunk 21096
copies the E13855 reduced target from `1551598` to `1618410`. At E13868
the bound PS0 payload is byte-identical to the producer. The same
pass binds the recorded full and half depth guides at PS1 and PS2.
The E13805/E13818 reads match the earlier FieldHaze bracket exactly.
E13921 and the E14172 display input also match exactly.

On 5,832 eroded, 5 mm depth-matched right-cliff pixels, only E13868
changes HDR between native E13247 and display input. Its observed
mean absolute RGB increment is 0.019924. Sampling the copied reduced
buffer and applying `src.rgb + dst * src.a` closes to 0.001237 MAE
with native depth guides and 0.001238 with the viewer footprint.
The reconstructed E13818 contribution is 0.019914. The remaining
reduced draws only change the reconstruction by about 0.0001 MAE.

Three cold viewer runs retain 1,576–1,733 pixels each with 0.001 HDR
agreement to the selected image. Their late scatter deficit is
0.02518–0.02651 MAE under the same footprint. Mean transmittance is
1.0 viewer and about 0.9991 native. The isolated FieldHaze scatter
gap is 0.02497–0.02629 MAE. At a 0.005 positive luma threshold, only
about 8–9% of native FieldHaze luma above the threshold lies outside
the viewer's support. Prioritize the scatter strength and inputs on
shared support. Reuse the phase and off-plume holdouts before running a
new full pair. The report is `snow-night-late-stages-right-cliff.json`.
Acceptance remains 0/3.

### Snow night FieldHaze phase on the right cliff, 2026-12-06

`score-snow-night-fieldhaze-right-cliff-phase.py` checks the two archived
same-capture UV-phase replays and their source hashes. Both preserve
the pre-FieldHaze input, tone constants, and reduced alpha channel.
With the viewer's depth footprint on both branches, the right-cliff
scatter MAE falls from 0.01017 to 0.00890 in both archives. The first
archive's right-cliff presented RGB8 MAE falls from 6.804 to 6.110 and
the second from 6.762 to 6.061. The disjoint lower plume scatter MAE
falls from 0.03379 to 0.02096, while left-rock presented MAE rises by
about 0.045 codes. A fixed phase alone leaves most of the right-cliff
scatter residual in these captures. The two archived captures also
have different pre-Bloom HDR from the selected 3.91107 image on part
of the footprint. Keep their phase changes in the same-frame controls.
The report includes selected-HDR-matched subsets and full environment
0/1/2/4 code agreement. No change to pair acceptance.

The native E13818 alpha-only RenderDoc control reproduced both the
stock target and the earlier isolated scatter bytes. The large viewer
capture hit the 3 GiB memory reserve before writing an alpha receipt.
The ordinary screenshot path now has an opt-in opacity probe
(`BOTW_FIELD_HAZE_ALPHA_PROBE=1`) for the reduced FieldHaze draw. It
uses unit RGB with the existing alpha and blend state. Run
`Run-SnowFieldHazeAlphaProbe.ps1` and then
`score-snow-night-fieldhaze-right-cliff-alpha.py --live`. The score
requires equal D32, particle state, pre-FieldHaze planes and stored
target alpha before crossing opacity and effective radiance.

Both ordinary Intel Vulkan arms completed with build `9CDAC4AE7607`.
Minimum sampled available RAM was 5,840 MiB and peak renderer working
set was 3,132 MiB. The live stock agrees with the previous cold run's
D32 and particle state. In the 2,041 right-cliff pixels with matching
depth, selected HDR and overlapping alpha support, replacing only
opacity drops scatter MAE from 0.031543 to 0.000863 overall. Replacing
only effective radiance leaves 0.031346. The depth-matched lower-plume
holdout (136 pixels) gives 0.032244 stock, 0.001738 with opacity
replacement, and 0.032258 with radiance replacement. Its viewer mean
opacity is slightly above native, unlike the right cliff. This
prioritizes spatial opacity inputs over a global brightness or alpha
multiplier. The opacity cross is offline. No captured input was used
in the live shader. Results: `snow-night-fieldhaze-right-cliff-alpha.json`.
The generic Opus review advised requiring improvement on the weaker
holdout as well as the primary region. Next audit common-particle
soft depth and material alpha with the live phase held fixed, then
score a production candidate on both Snow frames. Acceptance is 0/3.

### Snow night FieldHaze material and soft-depth decomposition, 2026-12-06

The E13818 fragment module matches the PS302 digest used for 85916.
`validate_haze_soft_alpha.py` generates its GLSL from the replay's
verified bytecode if `BOTW_SPIRV_CROSS` is set. The unchanged GLSL
round trip and restoration are exact. The white-RGB full-alpha arm
matches the previous native alpha readback byte for byte. The second
arm exports the opacity before soft-depth while retaining stock
discard and hardware depth. Its result is exactly the same across
the right-cliff half-resolution rectangle. It changes other areas
of the draw, including 2,791 texels where summed alpha rises by more
than 0.001. This checks that the variant is active.

The paired Intel modes are `Run-SnowFieldHazeAlphaProbe.ps1 -Decompose`
with the measured UV phase held constant. Use
`score-snow-night-soft-alpha.py` to verify D32, warmup, reduced prefix
and target alpha and compare native and viewer contributions.

Both serial Intel runs of build `2E2B28417B63` passed those controls.
Minimum available RAM was 5,301 MiB and peak renderer working set was
3,132 MiB. Among 5,832 depth-matched right-cliff pixels the native and
viewer accumulated alpha means are 0.02736 and 0.01204. Both values
are unchanged with soft depth removed. At 2,283 common active pixels
the means are 0.06614 and 0.03008, with alpha MAE 0.03606 both with
and without soft depth. The comparison is also unchanged on the 323
common left-rock holdout rays. The variant raises alpha by more than
0.001 at 2,703 viewer half-resolution texels elsewhere, so the result
rules out the fade on the audited right-cliff footprint. The
lower-plume holdout had no samples after this stage's class and depth
erosion gate. Record `snow-night-soft-alpha-components.json`.

Next, compare counts of surviving fragments with a unit-RGB,
unit-alpha export *after* stock discard in both renders, then compare
mean material alpha per fragment at matched count. This is the
coverage control suggested by Gemini Neon High and Grok. Preserve
the same live phase and verify a separate receiver region before
changing geometry, material opacity or emission. Acceptance is 0/3.

### Snow night FieldHaze fragment count, 2026-12-06

Use `validate_haze_soft_alpha.py` at native E13818 with
`BOTW_FIELD_HAZE_EXPORT_COUNT=1`. The unit-RGBA output is written
after normal discard with the existing SrcAlpha/One color blend.
The native target alpha and the earlier dropout prefix are preserved.
The RGB difference from dropout gives exact integer counts, up to
eight fragments per texel on this draw. Run
`Run-SnowFieldHazeAlphaProbe.ps1 -Count` to take the corresponding
Intel shot with the same UV phase as `-Decompose`, then use
`score-snow-night-fieldhaze-count.py` for the registered comparison.

The Intel count probe preserves D32, all 40 warmed particle records,
the three reduced prefix planes and the target alpha bytes. Minimum
available RAM was 5,665 MiB and peak renderer working set was 2,985 MiB.
On 3,131 right-cliff receivers common to both count fields, the
reconstructed mean count is 2.655 native and 1.980 viewer. Effective
material alpha per fragment averages 0.01829 native and 0.01062
viewer. The common-support material alpha MAE is 0.02816, versus
0.02216 with a count-only replacement and 0.01101 with an opacity-
per-fragment replacement. The two swap orders attribute mean signed
residuals of -0.00866 to count and -0.01949 to per-fragment opacity.
At 576 rays with similar effective counts (within 0.05), the remaining
per-fragment opacity MAE is 0.01304.

The disjoint left-rock control has 1,179 overlapping rays and counts
of 1.092 native and 1.051 viewer. Its material alpha MAE moves from
0.001332 to 0.000116 under per-fragment replacement. Count-only
replacement moves it to 0.001380. The report is
`snow-night-fieldhaze-count.json`. These comparisons use the same
viewer footprint and stock alpha-test survival on both sides. Next
compare the pre-texture particle alpha factor and the combined texture
term on the surviving fragments before changing emission or blending.
Check the same change on Snow day before promotion. Pair acceptance
remains 0/3.

### Snow night FieldHaze opacity factors, 2026-12-06

`validate_haze_soft_alpha.py` at E13818 with
`BOTW_FIELD_HAZE_EXPORT_FACTORS=1` writes sums of particle factor,
combined material opacity and their product on surviving fragments.
The original discard, depth test and stored target alpha are retained.
The product channel matches the earlier material-alpha readback
exactly. The same diagnostic export is available through
`Run-SnowFieldHazeAlphaProbe.ps1 -Factors` on Intel Vulkan.
`score-snow-night-fieldhaze-factors.py` divides each sum by the
registered fragment count and retains the particle/material covariance
term. The combined material term includes animated color alpha and the
texture samples. It is a spatial statistic on the surviving population.

The Intel shot `91CD547B0E37` preserves D32, particle warmup, the
reduced prefix and target alpha. Its product channel is byte-identical
to the earlier pre-soft material opacity readback. Minimum available
RAM was 5,704 MiB and peak renderer working set was 2,943 MiB.

On 3,131 common right-cliff receivers, particle-factor means are
0.86423 native and 0.85388 viewer. Combined material-term means are
0.01983 and 0.01161. The per-fragment opacity MAE is 0.00801.
Exchanging the measured material term with viewer particle factor and
covariance held fixed lowers it to 0.00046. Exchanging the particle
factor alone gives 0.00819. The 576 receivers with similar effective
fragment counts retain the same ordering. On the 1,179 common left-rock
holdout rays, measured material substitution improves MAE from
0.00128 to 0.00022, but transferring the mean right-cliff material
ratio to the holdout worsens it to 0.00201. This supports tracing the
material inputs rather than adjusting a single multiplier. Gemini
Neon High reviewed the generic mean/covariance and holdout method.
See `snow-night-fieldhaze-factors.json`.

The next split is the product of the two animated color alphas
versus the product of the two sampled texture alphas. Compare the
same combinations on common support and keep the left-rock holdout.
Pair acceptance remains 0/3.

### Snow night FieldHaze color and texture alpha, 2026-12-06

At E13818 use `validate_haze_soft_alpha.py` with
`BOTW_FIELD_HAZE_EXPORT_MATERIAL=1`. The output contains the products
of animated color alpha and sampled texture alpha, plus their combined
material opacity, on the unchanged surviving fragment set. The E13818
combined channel reproduces the previous readback exactly. The Intel
probe is `Run-SnowFieldHazeAlphaProbe.ps1 -MaterialFactors`. Score it
with `score-snow-night-fieldhaze-factors.py --material`, which retains
the count, effective factors and their covariance together.

The Intel shot preserves D32, warmed particle records, the reduced
prefix and the previous material sum down to the stored bytes. On
3,131 common right-cliff receivers, mean color alpha is 0.38612 native
and 0.39369 viewer, while mean texture alpha is 0.04932 versus 0.02864.
Substituting the measured texture term reduces material MAE per
fragment from 0.00862 to 0.00029 on the right cliff and 0.01493 to
0.00108 on the disjoint left-rock cohort. On 58,500 registered common
pixels across the frame it reduces 0.00407 to 0.00082. The right-cliff
ratio worsens both the holdout and the full common cohort. A perfect
correction limited to the 42,620 depth-matched effect pixels above the
0.005 material-opacity cutoff removes at most 0.28 environment RGB8
MAE. The bound excludes unregistered pixels and spill through PostFX.
Keep rect-specific ratios as diagnostic values.

Re-run the material probe with `BOTW_FIELD_HAZE_POINT_MIPS=1` and
compare with `--material --point-mips`. The current emitter program
qualifies for the point-mip override on the two alpha textures.
The A/B matches D32, warmup, reduced prefix and target alpha. Right
cliff material-sum MAE moves from 0.016501 to 0.016494. The left-rock
holdout moves from 0.006280 to 0.006299 and all 195,307 registered
environment pixels move from 0.002334 to 0.002337. This does not
support mip interpolation as the main explanation for this frame.
The two Intel runs had at least 5,480 MiB available RAM. Claude
Opus 5.5 independently recommended checking sampler changes on
fixed support before adjusting particle contribution. Keep the
point-mip result and the earlier texture attribution as diagnostics.
Prioritize the broader Snow day opaque HDR gap for the next paired
candidate. Current Snow night evidence favors checking the texture
sample footprint and particle population when returning to FieldHaze.
Results: `snow-night-fieldhaze-material.json`. Acceptance is 0/3.

### Snow paired opaque HDR headroom by tile, 2026-12-06

`rank-snow-opaque-headroom.py` projects a registered opaque HDR
substitution through the measured viewer composite and a fixed
tone transform. It keeps the selected RGB8 image as the baseline
and projects only the modeled difference. The night uses recorded
viewer Bloom and the day uses native Bloom as a sensitivity anchor
because the equivalent viewer receipt is unavailable. Zero-Bloom
projections retain the same top day tiles.

On 62,911 registered day pixels, environment MAE projects from
4.80967 to 4.61272. At night, 68,046 pixels project 3.91107 to
3.88411. The right cliff [864,288,960,384) contributes 0.02983 of
the day projection, lower snow [192,480,288,576) contributes
0.02539, and multiple adjacent right-side tiles follow. Use this
as a bounded input-substitution diagnostic. It preserves existing
Bloom and leaves unmatched pixels at the selected values. Gemini
Neon High reviewed the generic full-frame normalization approach.
The full tile and agreement report is `snow-paired-opaque-tile-headroom.json`.

`Run-SnowForwardMipPair.ps1` rechecks the measured forward object
height-fog mip 1 on the same Intel build (`81D77BA918F4`) for both
Snow clocks. The day uses the paired-visible profile with foliage
Expand; the night uses the registered Bloom recipe. The day control
retains selected D32 exactly and has 534,728 full-frame pixels within
0.001 linear RGB of the selected pre-Bloom HDR. Its reproduction has
some startup-dependent color differences.

With only the forward mip arm changed, the day D32, warmup, guides,
ambient, diffuse, Shadow, pre-shading Fog and all four reduced haze
planes are byte-exact. The environment RGB8 MAE changes from 4.93124
to 4.77009, the right slope from 4.27736 to 3.17164 and the right
terrain from 5.26197 to 2.98868. Environment 0/1/2/4-code agreement
changes from 0.313/5.719/16.328/42.795% to
0.566/7.473/18.619/46.608%. The selected image still has 48.234%
agreement within four codes and 4.80967 MAE. The full day comparison
still shows differences in foreground snow and turf. Retain the mip
arm as a targeted correction with the selected checkpoint for review.

The live day arm changes 134,235 environment pixels. On that set,
MAE against native is 3.48444 stock, 2.70436 mip 1, and 3.31703 in
the selected image. On the unchanged set both current arms are
5.30794 and the selected image is 5.19830. The forward fog correction
should be evaluated separately from foreground and startup differences.

Snow night environment MAE is 4.15764 stock and 3.85040 mip 1, with
exact D32, guides, Shadow, and Fog. The ambient and both diffuse
sidecars differ, as does the last reduced haze plane. A second stock
launch (`-NightControlRepeat`) has MAE 4.08811 with the same D32 and
warmup but different ambient, diffuse, and both late reduced planes.
These uncontrolled terms prevent causal attribution of the night
gain. Use a same-capture night forward substitution or align the
early inputs before evaluating this as a paired production change.
Both full comparison sheets still show foreground distribution and
haze differences. Minimum available RAM was 4,925 MiB over the five
serial runs, with a 3,287 MiB maximum process working set. Reports,
full triptychs and A/B delta heatmaps use `snow-forward-refresh-*`.
Pair acceptance remains 0/3.

### Snow night forward-Fog startup control, 2026-12-06

`score-snow-night-forward-transfer.py` verifies the archived exact
forward mip 1 replacement and registers its full-frame D32 to all
three recent night startups. The isolated older replay is zero outside
the verified forward mask before Bloom. The recent live mip1-minus-stock
difference changes 420,829 of 422,197 off-mask environment pixels,
while the stock A/A changes 279,785. The resulting off-mask pre-Bloom
MAEs are 0.00213 and 0.00065 respectively. Earlier startup archives
with the same field guides and shadows also fail to match the live
candidate's ambient, diffuse and final reduced-effect buffers.

Even within 31,900 pixels whose stock HDR matches the older capture
and whose old forward effect exceeds 0.001 linear RGB, the archived
delta is larger than the recent differences (0.00155 against
0.00049–0.00066 MAE). Correlation does not consistently beat fixed
16/32-pixel shifts on the two image halves, including the stock A/A
control. Adding the old measured display delta to the two newer
controls projects environment MAE gains of 0.02851 and 0.03199.
These are sensitivity estimates anchored to the exact older replay.
The new live pair's gains of 0.30724 and 0.23770 are confounded.
Keep the verified day gain as targeted evidence and the night branch
opt-in. Continue with a broader paired residual before another startup
repeat. The selected files and 0/3 acceptance stay in effect.

### Snow paired foreground DrawTurf and terrain budgets, 2026-12-06

`score-snow-turf-error-budget.py` rechecks the native depth payloads
and reproduces the selected viewer Turf coverage counts. In the
environment-masked foreground there are 8,146 night and 7,615 day
pixels where only one path writes Turf depth. Correcting every RGB8
error on those pixels could remove at most 0.12210 night and 0.21364
day from environment MAE. The mismatch persists at the same 3,109
pixels in both frames, carrying 0.03961 night and 0.07950 day. Pixels
with no measured Turf depth write in either path carry 0.35458 and
0.41281 MAE, respectively. The Turf-off comparison provides only
nine viewer-only rays per clock with bare surfaces matched at 5 mm.
Even unchanged-depth controls have RGB8 startup differences, so
the dropout does not furnish a clean displayed-color substitution.

Among no-Turf class-4 pixels, the 5 mm to 5 cm depth band carries
0.27269 night and 0.30490 day of environment MAE. The >5 cm depth
band carries only 0.01441 and 0.02190 in this foreground. That
allocation measures support and does not assign the RGB8 error to
depth. Gemini Neon High reviewed the generic paired coverage bound
and depth-matched control. Result: `snow-paired-turf-error-budget.json`.

`score-snow-foreground-height-inputs.py` compares the samplers at
2,395 shared, spatially sampled class-4 foreground rays and 65
lower-right holdout rays. The day and night eye-depth residuals
agree at these rays. In the foreground their median viewer-minus-
native eye-depth difference is 13.55 mm. Raw tile height samplers
underpredict both surfaces by roughly 80–120 mm. The viewer
clipmap evaluated directly at the observed XZ positions reaches
11.96 mm MAE against the viewer surface and 18.38 mm against native.
The captured native mip 0 sampled at the same respective points
reaches 15.37 mm against the viewer and 8.17 mm against native.
Native holdout mip-0 error is 5.91 mm. The mip-0 payload box reduces
exactly to the already verified mip 1. These are continuous point
samples. The terrain triangles can evaluate the atlas only at their
vertices before interpolation, so these errors alone do not establish
a runtime offset or a mip change. Next compare captured vertices and
triangle interpolation on this wider near-ground cohort before
deciding whether to prioritize terrain geometry or shading there.
Result: `snow-paired-foreground-height-inputs.json`. No rerender or
candidate selection ran in this phase. Pair acceptance remains 0/3.

### Snow frozen-topology terrain depth replay, 2026-12-06

`score-snow-foreground-mesh-replay.py` verifies the exported terrain
payload digests and intersects the submitted viewer triangles on the
same ray cohorts. The screen-space interpolation passes a synthetic
sloped-plane control. It reproduces viewer eye depth within 2 mm at
all 2,395 foreground and 65 holdout rays in both clocks (MAE 0.38
and 0.51 mm). The unmodified mesh has 16.67 and 15.69 mm eye-depth
MAE against native. Resampling the independent clipmap at the same
vertices gives 16.72 and 15.84 mm. Substituting the verified day
atlas mip 1 at those vertices gives 36.48 and 34.61 mm and reverses
the sign of the median depth error. Mips 0 and 2 also worsen both
regions. The topology and XZ coordinates are fixed across arms.

Keep the existing terrain geometry. These tests rule out the
height-only atlas substitution on the submitted topology. Native
vertex placement, geomorph, and draw coverage remain open. For the
next integrated improvement, trace the residual on depth-matched
class-4 interiors from the G-buffer attachments through Field Expand
and separate direct visibility, material response and composite
contributions before rerendering. The result is local in
`snow-paired-foreground-mesh-replay.json`. No renderer was run, and
the fixed-pair acceptance remains 0/3.

### Snow depth-matched albedo and normal transfer, 2026-12-06

`score-snow-paired-material-transfer.py` matches native class 4,
selected HDR/depth, and exact viewer G-buffer bytes across two
archives. Day lower_snow retains 3,127 rays. Its 0.07778 linear HDR
MAE is already present in the opaque buffer. Scaling the entire
opaque signal by the measured RGB albedo ratio changes MAE to
0.07650. Scaling it by the measured native/viewer clamped N·L ratio
changes MAE to 0.03245. Applying half that correction gives 0.03768,
and replacing the spatially varying ratio by its mean worsens MAE to
0.09452. The measured normal-angle median is 2.54°. These are
sensitivity tests. The real direct diffuse term must be isolated
before attributing the observed gain to normals.

The night samples at matched depth in the right cliff and upper snow
crops are viewer class 0, as are the day right cliff samples. No
paired class-4 material transfer is proven. The measured day cohort
contains at most 0.02471 of the full environment RGB8 MAE. Check the
base and detail normal producers in terrain RT3, and validate any
candidate on a disjoint class-4 region. Compare class-0 receivers
through the forward material path separately. Report:
`snow-paired-material-transfer.json`. No runtime change. Acceptance
remains 0/3.

### Snow lower-slope DrawStone support, 2026-12-06

`score-snow-normal-overlap-support.py` cross-registers all 3,127
Snow day normal-sensitivity rays with the archived Intel prior-height
A/B. All retain the same measured final D32. The identical native
day/night DrawStone projected footprint contains 668 of the rays.
They account for 72.6% of the estimated full-strength Lambert proxy
gain in this crop. The measured A/B improves median angular RT3
error there from 12.32° to 4.93°, linear display-input HDR MAE from
0.20602 to 0.07931, and RGB8 MAE from 11.665 to 4.324. The A/B also
changes class or albedo on 361 samples, so it measures combined
overlap behavior.

The 2,313 rays more than two pixels outside the footprint have zero
viewer prior coverage and no A/B changes to RGB normals, class or
albedo. Their HDR MAE remains 0.04328 across the A/B. The earlier
Lambert proxy still suggests a 0.04328 to 0.02693 opportunity there,
with a 2.19° median residual normal angle. Even perfect presented
color on these rays could remove only 0.01206 environment RGB8 MAE.
Choose a disjoint terrain holdout and use neutral-detail and
fixed-base controls to attribute the off-footprint discrepancy
before any shared material change. The isolated terrain test should
leave DrawStone overlap unchanged. Report:
`snow-day-normal-overlap-support.json`. No new renderer run. Pair
acceptance stays 0/3.

### Snow off-footprint geometric slope and RT3, 2026-12-06

`score-snow-depth-normal-separation.py` unprojects the two
registered depth conventions at matched class-4 pixels, then takes
centered camera-space differences. An analytic oblique plane verifies
the stencil hand and a normal-only perturbation acts as a negative
control. Outside the DrawStone footprint and two-pixel fringe, the
two depth-derived slope directions differ by 0.44° median at
1-, 2- and 4-pixel sample radii. On the 1-pixel stencil, RT3 differs
by 2.20° median on 1,602 rays. Adding the measured native-minus-viewer
slope vector to viewer RT3 increases that discrepancy to 2.26°.
The visible geometric slope therefore does not supply the missing
normal on this cohort.

The native primary normal atlas, sampled using the verified draw
constants with a one-grid-interval margin, differs from native
final RT3 by 2.80° median and 7.18° P90 over 2,313 rays. It differs
from viewer RT3 by 2.04° median and 4.23° P90. There are only six
eligible pixels in the other archived crops and none supports the
geometric stencil. Read the smooth viewer shader input at the same
pixel as the fresh world normal and final RT3. Use a disjoint native
terrain RT3 crop and neutral-detail control to test the next shader
hypothesis. Report: `snow-day-depth-normal-separation.json`.
Acceptance stays 0/3.

### Snow disjoint terrain-normal holdouts, 2026-12-06

`select-snow-terrain-normal-holdouts.py` froze two 96 × 96 crops
before reading their native normal values. It ranks registered
class-4, matched-depth stencil support and keeps a 32-pixel gap
between the discovery crop and either holdout. The available
archive registration gives day support only. With the 3 GiB RAM
reserve, run `Replay-NativeSoftware.ps1 -Frame 142924 -MemoryAdapted
-MeasureSnowRock -SnowTerrainNormalHoldouts`. The native E10403
readbacks completed, and the cropped D32 and class data agree
with the full-frame exports. Run
`score-snow-depth-normal-separation.py --holdouts` for measurements.

In the two holdouts, the 1-pixel slope stencil retains 2,102 and
1,977 samples. Transferring the measured geometric slope delta
reduces median angular RT3 error from 3.04° to 1.99° and from
3.16° to 2.47°, but increases the Lambert-scaled opaque HDR MAE
from 0.04217 to 0.04982 and from 0.04970 to 0.06461.
The same scale proxy with the measured final native RT3 yields
0.01782 and 0.01516. All three regions favor measuring the
material-stage normal before changing mesh normals. The proxy
scales all opaque light; the confirmed screen support of these
new cohorts carries only 0.01184 and 0.01337 full-environment
RGB8 MAE. Use an isolated direct-diffuse A/B before attempting
a cross-scene change. No viewer build or render ran. Pair acceptance
stays 0/3. Report: `snow-day-depth-normal-separation-holdouts.json`.

### Snow measured direct-diffuse transfer, 2026-12-06

The opt-in `BOTW_FIELD_DIRECT_AUDIT` selects the real field-compose
direct-diffuse component or subtracts that component before the
field composition output. Build the release offline and run
`Run-SnowFog01CadenceProbe.ps1 -FieldDirectAudit` with `stock`, `only`,
and `omit` serially, then `score-snow-field-direct-audit.py`.
Intel Vulkan release `88EE1EDCBC19…` passed all three. The G-buffer,
D32, half-resolution guides, Shadow, Fog, Diffuse, and all reduced
haze planes are byte-identical. Minimum sampled available RAM is
5,160 MiB and largest renderer working set is 3,139 MiB.

At 7,114 dry, depth-matched class-4 pixels outside the DrawStone
footprint, stock minus omit agrees with only minus late scatter.
P99 absolute channel closure error is at most 0.000733 across
the three crops. Stock minus omit has no >0.004 changes on 280,730
nonterrain interior control pixels. Replace only the cosine factor
on the measured direct term. Linear display-input HDR MAE changes
from 0.04328 to 0.02140 in the lower slope, 0.04228 to 0.01296 in
holdout 1 and 0.04865 to 0.01343 in holdout 2. This is a measured
component substitution using native RT3 as an oracle. It leaves
the normal producer and shared visibility weights unmodified.

The registered cohorts bound at most 0.03728 of the selected whole
environment RGB8 MAE. Measure broader support with native RT3
before implementing a general runtime fix. The Snow night
class-0 receivers still need their own forward comparison.
Keep the diagnostic modes opt-in. Acceptance remains 0/3.
Report: `snow-field-direct-audit.json`.

### Snow full-frame direct-diffuse ceiling, 2026-12-06

With the 3 GiB RAM reserve, run `Replay-NativeSoftware.ps1 -Frame
142924 -MemoryAdapted -MeasureSnowRock -SnowFullFields -SnowFullNormals`.
The E10403 native full-frame RT3 digest matches the paired HDR,
normal holdout, and foreground archive crops byte for byte. Full
class and D32 also match the registered exports.

`score-snow-field-direct-audit.py --full-frame` reuses the verified
Intel three-arm captures. Of 649,800 environment pixels, 14,747
meet the dry, class, depth and closure gates. Maximum per-pixel
channel closure P99 is 0.000855. On this cohort the isolated cosine
substitution reduces display-input linear HDR MAE from 0.04222 to
0.01842. The fixed-Bloom projection on 14,730 selected-registered
pixels reduces full-environment RGB8 MAE from 4.80967 to 4.78278.
A zero-Bloom control gives 4.78276. Perfect RGB on those selected
pixels could remove at most 0.07366. The fresh stock estimate
likewise changes 4.73069 to 4.70378. Most gain is in the lower-left
foreground. The report includes exact and 1/2/4-code agreement
and nonoverlapping 320 × 180 block contributions.

Keep the normal test as a verified local lead. Rank the other
receiver families by common day/night RGB8 error mass and the
first deviating HDR stage. Begin with the depth-matched class-0
forward receivers. Claude Opus 5.5 High and Gemini Neon High each
reviewed the generic method. Rank by the weaker clock's observed
benefit and use stage substitutions to test renderer-path changes.
The full-frame data only bound the validated
direct-diffuse cohort. No selected baseline or pass count changed.
Report: `snow-field-direct-full-frame.json`.

### Snow shared forward receivers and night scatter, 2026-12-06

`rank-snow-paired-forward-support.py` verifies viewer lane and
D32 against two independent archives at each clock. It then
requires exact day/night viewer and native depth, 5 mm viewer
to native depth agreement, and registration to the selected HDR.
There are 25,576 shared interior pixels with native class 4 and
viewer class 0. Perfect RGB on that footprint could remove
0.16845 night and 0.10103 day of environment RGB8 MAE. Tile
ranking uses the smaller RGB8 error mass across the two clocks
on the same pixels. The top tile is [960,384,1056,480).

On the common footprint, substituting native opaque HDR under
viewer effects reduces day linear HDR MAE from 0.01290 to
0.00475. The same operation changes night from 0.01011 to
0.00936. These are stage substitutions using fixed viewer
composite parameters.

`score-snow-ranked-night-composite.py` separately substitutes
measured native transmittance and scatter using the archived
E13868 depth guides. Native composite closure MAE is 0.000853
on the shared footprint. Native and viewer transmittance means
are 0.99919 and 1.0. The transmittance swap leaves night HDR
MAE near 0.01012. The scatter-only swap brings it to 0.00216.
E13818 FieldHaze accounts for that scatter up to 0.000111
linear HDR MAE. The fixed-native-Bloom tone sensitivity projects
selected full-environment RGB8 MAE from 3.91107 to 3.82048,
and the zero-Bloom control gives 3.80260. The archived opaque and
late data establish different production targets at the two clocks.
Check FieldHaze source strength versus footprint on the new night
tile, and bracket the opaque receiver draw on the day tile.
No new rendering ran. Acceptance remains 0/3.

### Snow ranked FieldHaze source and footprint cross, 2026-12-06

`score-snow-ranked-fieldhaze-factors.py` crosses the archived
viewer and native FieldHaze RGB sources with both depth-guide
footprints. On the first-ranked tile, changing the guides alone
leaves scatter MAE at 0.01503. Changing only the reduced source
brings it below 0.000008. A diagnostic scalar fitted on that
tile (1.326) moves the other 22,717 common receivers from
0.00870 to 0.01270 MAE. Keep that scalar out of the runtime.

The top tile has nearly equal effective fragment counts
(3.070 native, 3.084 viewer). Count-only substitution worsens
material-sum MAE from 0.01377 to 0.01489. Replacing total
per-fragment material opacity gives 0.00162. Swapping only the
mean texture-alpha factor leaves 0.00401 per-fragment MAE
versus 0.00487 stock in this tile. It helps much more on the
remaining common support, from 0.00500 to 0.00068. The next
test should compare paired per-fragment UV/sample products
and their dependence on particle overlap before changing
texture decoding or culling.

Both prior same-frame UV-phase replays improve scatter MAE
from 0.01503 to 0.01085 on 2,858 registered top-tile samples.
Their projected selected environment MAEs are 3.87016 and
3.87172, from 3.91107, when applying only each recorded RGB8
delta within the registered common support. The next test
uses a neutral alpha and a linear ramp control to separate
UV phase from texture decode, and retains the right-cliff and
new tile holdouts. No new renderer was started. Pair acceptance
remains 0/3. Report: `snow-ranked-fieldhaze-factors.json`.

### Snow FieldHaze slot UV and sampled alpha, 2026-12-06

With the renderer built offline, run
`Run-SnowFieldHazeAlphaProbe.ps1 -UvRamps` on Intel Vulkan and
`-NativeUvRamps` on the adapted native Snow night capture, serially.
The probes export fractional U, fractional V and sampled alpha
for each slot with neutral output alpha after unchanged stock
discard. Native E13818 GLSL round trip and restore both reproduce
the original bytes. Viewer D32, particle warmup, pre-FieldHaze
planes and target alpha match the previous count/material probes.
Minimum sampled available RAM across viewer runs was 4,581 MiB.
Release SHA-256 prefix: `1464B6295577`.

`score-snow-fieldhaze-uv-ramps.py` reproduces the independently
measured texture-alpha product on single-fragment texels with
P99 error below 0.000192 on both paths. Across 1,643 registered
single-fragment half pixels, the slot 0 median wrapped UV
offset magnitude is (0.00195, 0.00879), and slot 1 is
(0.01416, 0.01587). No samples match both axes within 1/256
UV in either slot. The baked BC alpha blocks with mip-0 linear
repeat reproduce the slot-alpha differences from the two measured
UVs at MAE 0.00231 and 0.00144. Observed slot-alpha MAEs are
0.03987 and 0.02221. The sampled-UV discrepancy explains most
of the measured alpha delta on that cohort.

The top-ranked tile provides 576 matched multi-fragment half
pixels and no single-fragment pixels. Its slot 1 mean wrapped-U
and V offsets are -0.03158 and +0.02718 at median, with a
different sign from the broad single-fragment cohort. A wrapped
multi-fragment mean cannot identify a particle. Next align
individual visible particle primitives and verify their corner
UVs, age and transform before testing a common runtime phase
correction. Keep the baked alpha sampler control. No candidate
was promoted and acceptance remains 0/3.
Report: `snow-night-fieldhaze-uv-ramps.json`.

### Six selected captures and Tarrey right-road priority, 2026-12-06

`score-selected-pair-budget.py` rereads the six selected PNGs
and six native references with the fixed environment mask.
Environment RGB8 MAE is 8.1373/5.5106 for Tarrey day/night,
8.0491/4.7529 for Hillside clear/rain, and 3.9111/4.8097 for
Snow night/day. The report includes exact and 1/2/4-code
agreement and broad residual tiles. Visual acceptance is 0/3.

Tarrey leads the pair-average error at 6.8239. Its
[864,384,960,480) right-road tile ranks highest within Tarrey
by the smaller of the two low-pass RGB8 errors. Existing
native brackets and viewer D32 identify 6,325 day and 6,244
night native class-4 pixels at matched depth. Their displayed
RGB8 residual is positive in all channels at both clocks;
the signed pre-Bloom HDR residual is positive in day and
negative at night. Use this as the next paired stage-boundary
comparison. Verify matching tone and Bloom inputs on the same
footprint before changing material response.

The Snow night single-particle Post-VS attempt reached the
3 GiB memory reserve before writing its native receipt. The
launcher stopped the replay. Keep the confirmed UV and alpha
results, and defer particle-identity replay while the larger
Tarrey residual is tested. Report: `selected-pair-budget.json`.

### Tarrey right-road HDR, Bloom and tone, 2026-12-06

Use `Replay-NativeSoftware.ps1 -Frame <4188|12902> -MemoryAdapted
-MeasureTarreyTone` to read the native Bloom input, scene HDR and
tone target. Archived Intel replay reached the 3 GiB memory reserve.
The opt-in `BOTW_CAPTURE_POSTFX_TONE=1` captures the Bloom mip,
tone output and parameters with scene HDR/D32 during a normal run.
Build offline and run `Run-TarreyMapleWind.ps1 -Frame <4188|12902>
-Wind -RepeatTag toneaudit` in serial. Release `50C6C9468B43…`
completed both viewer frames with at least 5,593 MiB free RAM.

`score-tarrey-road-postfx.py` verifies native HDR bytes against
both earlier road crops. There are 6,324 day and 6,243 night
matched class-4 road pixels with selected/repeat pre-Bloom HDR
and exact viewer D32 agreement. Native and viewer tone close
within 0.00059 linear RGB MAE in the environment. Both clocks
have the same curve parameters and viewer exposure scale is 1.0.
Across all input swap orders, the scene HDR contribution to
night signed RGB8 is (+12.27,+9.01,+6.11). Bloom contributes
(+3.49,-1.34,-0.96), with zero contribution from exposure and
tone parameters. Day scene HDR contributes (+5.98,+6.85,+5.93).

The brightest native night quartile drives the negative mean
HDR delta. The darkest quartile's selected HDR is brighter in
all channels. Applying native Bloom and tone to it still yields
a +32.32/+27.48/+27.08 mean RGB8 difference. Prioritize the
dark road receivers and bracket viewer opaque HDR against reduced
composite on their exact depth cohort. Report:
`tarrey-road-postfx-bracket.json`. No baseline was promoted;
pair acceptance remains 0/3.

### Tarrey right-road reduced composite, 2026-12-06

Run `Replay-NativeSoftware.ps1 -Frame <12902|4188> -MemoryAdapted
-MeasureTarreyReducedBracket` in serial, with the 3 GiB RAM reserve.
`score-tarrey-road-reduced-bracket.py` verifies the export SHA-256 values
and selected/repeat viewer HDR and depth agreement, then writes
`tarrey-road-reduced-bracket.json`. The score uses the archived
`toneaudit` viewer captures. Both native post-composite road crops
exactly match the earlier shared-tile exports.

Over 6,029 registered class-4 right-road pixels, replacing only the
viewer's inferred pre-reduced RGB with measured native RGB takes linear
HDR MAE from 0.09018 to 0.01572 in day and 0.07274 to 0.01862 in night.
The darkest native night quartile has 1,507 common pixels. The same
substitution lowers its night MAE from 0.04975 to 0.02293; replacing
scatter alone gives 0.02731 and replacing transmittance alone gives
0.05334. Native composite reconstruction residual is 0.00021 for that
night quartile and 0.00318 for its day counterpart. Native HDR entering
the composite equals native opaque HDR on the road cohort.

Viewer pre-reduced RGB is inferred by inverting the composite with the
reconstructed depth guide. It can include intervening draws or guide
mismatch. Capture viewer HDR at the opaque boundary and immediately
before reduced composite in the same run. First check which boundary
carries the error, then test one shared mechanism over a full-frame
class-4 mask for both clocks. Use full-frame A/B and environment RGB8
MAE to decide whether to promote the candidate or move to another
source of error. No candidate was promoted. Pair acceptance is 0/3.

Gemini Neon High independently proposed swapping the two measured HDR
boundaries while holding scatter and transmittance fixed. Claude Opus
5.5 High proposed disabling intervening draws with a coverage mask if
the two snapshots diverge. Use the same-run snapshot swap first. If the
error is already present in opaque HDR, investigate material and
lighting; if it appears between snapshots, isolate the intervening
draws with a coverage-controlled A/B.

### Tarrey measured opaque HDR and transfer checkpoint, 2026-12-06

Research is paused at 0/3. The opt-in `BOTW_CAPTURE_OPAQUE_HDR=1`
records main-view RGBA16F/D32 after opaque drawing and before the
transparent phase. Reduced composite occurs inside the transparent
phase, so this capture does not directly bracket that draw. Use
`BOTW_CAPTURE_POSTFX_TONE=1` and `BOTW_CAPTURE_GBUFFER=1` with it.
Both `opaqueaudit` captures initialized Intel Vulkan and finished in
serial; the minimum available RAM was 5,084 MiB. Native full class,
D32 and opaque HDR use `-MeasureTarreyReducedBracket -TarreyFullOpaque`.
`score-tarrey-opaque-hdr.py` checks recent exports against the earlier
native crops and emits stage statistics, RGB8 comparison and heatmaps.

The matched native class-4 road pixels already differ at opaque HDR.
On 6,325 day and 6,244 night pixels, opaque HDR MAE is 0.10481 and
0.07423. The inferred pre-reduced HDR differs from measured viewer
opaque HDR by only 0.00007 and 0.00032 on the same pixels. In the darkest
night road quartile, opaque MAE is 0.03145 and the post-opaque residual
is 0.00003. Depth matching does not identify the final color writer.
Only 1,110 night road pixels also carry viewer G-buffer class 4; 5,134
carry class 0.

The frozen PostFX opaque swap improves the right-road RGB8 MAE at both
clocks, from 9.265 to 7.543 day and 17.709 to 11.724 night. Its full
environment effect splits by clock, from 8.137 to 8.999 day and 5.511
to 3.452 night. Both repeated unmodified outputs agree with the previous
captures within 0.008 mean RGB8. The swap uses native HDR as a diagnostic
input. No renderer change was promoted from it.

Gemini Neon High and Claude Opus 5.5 High both selected a final color
writer check. Resume by identifying which draw last writes opaque HDR
in the large viewer-class-0 cohort at matched depth. Use pixel history
if replay supports it, or a diagnostic marker in the forward material
pass with identical D32. The existing `BOTW_OBJECT_FORWARD_PROBE` is
scoped to a Snow crop. Identify the writer before tuning lighting; track
day holdouts as well as night and require both full-frame A/B images.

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
