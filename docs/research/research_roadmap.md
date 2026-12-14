# BotW Wii U 渲染等价研究路线图

## 基础章节与研究归属

- [x] 2026-12-14 · [Asset Authoring Pipeline](asset-authoring.zh-CN.md) · 整理模型替换、材质复制与树叶 Alpha Test 的[原始参考](asset-authoring.zh-CN.md#references)。完成文献与源码核对，实验待做。
- [x] 2026-12-14 · 材质算法并入户外一帧总览的[第 1 节](reading-an-outdoor-frame.zh-CN.md#material-evaluation)与[第 7 节](reading-an-outdoor-frame.zh-CN.md#lighting-composition)。另见[材质实现附录](material-architecture.zh-CN.md)与[文档来源索引](provenance.zh-CN.md)。复核已有 3830 帧的分类路由，整理 9648 水面误差与独立模型烘焙接口。
- [ ] 待核验 3830 的 E4000、E4176 原生程序键与部分阴影 PCF。文档整理未新增视觉验收，Phase 4 粒子专题不变。

## Phase 1 历史验收

- **当前验收进度**：**`3/3` 全部通过！**（**Snow + Tarrey + Hillside 三组 6 帧全部目检通过**）
  - **Snow（✓ 1/3 通过）**：夜 `133790` **`3.1523`** / `<=4` **`72.57%`**｜日 `142924` **`4.5988`** / `<=4` **`57.46%`**（commit `10b1a05`）
  - **Tarrey（✓ 2/3 通过）**：夜 `12902` **`5.1259`**（`NORMAL_NEAR=1.0`: `5.2063`） / `<=4` **`51.18%`**｜日 `4188` **`7.1288`**（`NORMAL_NEAR=1.0`: `7.1570`） / `<=4` **`29.03%`**（commit `438b6f0`）
  - **Hillside（✓ 3/3 通过）**：晴 `78333` **`8.6443`**（`H4c`: `8.7534` / `<=4: 29.75%`）｜雨 `85916` **`6.9121`**（`H2d`: `5.5583` / `<=4: 23.66%`）（commit `43b6941`）
- **当前所在节点**：**`✓ 3/3 里程碑达成（后续转入可选精磨清单）`**
- **阶段进度估算**：Snow **100%（1/3）** ｜ Tarrey **100%（2/3）** ｜ Hillside **100%（3/3）** ｜ 整体 **100%**

## 节点进展与新任务规划

### ★ 主线 A：Snow（`133790` 夜 / `142924` 日）
- [x] **S0 · RTX 4080 基线复现与源码审计**
- [x] **S1 · 零漂移确定性门控 + 相位对齐 Turf + 原生黑远距**（A/A `0.85 → 0.00000`，夜 `3.7375`）
- [x] **S2 · 修复 `VolumeMaskColorNoUse` + `F` 引擎级色度 Bug**（日 `<=4: 47.02% → 53.45%`，消除左上 `+16.4 R` 红偏）
- [x] **S3 · `BOTW_EXPERIMENT_HEIGHT_FOG_YFOG=rgba-range` + `BOTW_OBJECT_HEIGHT_FOG_MIP1=1` 联合实测**（日 MAE `4.826 → 4.610`，`<=4: 57.17%`）
- [x] **S4 · 雪夜 `133790` 全局冷/蓝偏全链路拆解**（刚刚完成）
  - 从原生 `EID 978` 反解出精确时刻 **`04:01:31.871`**，雪夜推进至 **`3.5593` MAE / `63.98% <=4`**。
  - 逐级排除 **Bloom 链**（聚光权重 `[[0,0,0,0],[1,1,1,1],[0.5,0.5,0.5,1]]` 与原生完全一致）及 **`LightAnalyzer`**（原生 `[3.6875, 0.5, 0.7969]` 与 Viewer `[3.652, 0.5, 0.8]` 误差 `<1%`）。
  - 精准定位剩余误差的 **3 个具体根因**：
    1. **`sky_lut.rs` 地平线以下（`sy < 128`）散射塌陷**：原生 `EID 145`（`cEffectiveBelowHorizon = 0.0`）将查询钳制到 `mu_horizon` 上空分支（暖橙散射），Viewer 走了碰地分支塌陷成近黑（低 200–398 倍），拉蓝远处 `apply_haze` 与 cubemap 下半球。
    2. **Cubemap `face2 (+Y)` 天顶云洞**：`res101` 天顶被不透明云盖暗，导致 `mip5_8x8` 偏暗 33–42%，直接引起 `PreShading` 漫反射（雪坡/前景雪地，占 43% 画面）R 通道偏低 21%–24%。
    3. **右侧山脊 `[896,192,960,320]`（#1/#3 最差块，`-13.9 R`）**：原生 `EID 13805`（`VolumeMaskAdd01test` 20 粒子）经 `EID 13868` 叠加暖色散射，Viewer `EID 16788` 输出为 0。
- [x] **S5 · 阶段 1：修复 `sky_lut.rs` 地平线以下散射 + RTX 4080 双帧 A/B**（刚刚完成）
  - 已在 [sky_lut.rs](../../crates/render/src/sky_lut.rs) 对齐原生 `cEffectiveBelowHorizon = 0.0`（保留 `alpha = 0` 与未钳制 `g`），新增单元测试并通过 `cargo test --release -p render sky_lut`（6/6 通过）。
  - RTX 4080 4 组对照实测（`yfog=rgba-range` + `object_mip1=1`）：
    - `133790`（`noclouds`）：MAE **`3.5602`** / `<=4` **`63.95%`** / `p90 9.0`（修复前 `3.5593 / 63.98%`，`sky_top` 仍为 `B-R = +2.801`）。
    - `133790`（含 cubemap 云）：MAE **`3.9549`** / `<=4` **`56.33%`**（证实天顶云洞单独拉坏 `+0.395` MAE / `-7.62% <=4`）。
    - `142924`（`09:06:03.814`）：含云 **`4.6103 / 57.17%`**（比特级零回归），无云 **`4.6332 / 56.28%`**。
  - **关键结论**：`sky_lut.rs` 修复忠实于 Wii U 且零回归，同时**明确证伪**“地平线以下 LUT 过暗导致雪夜全局 `B-R = +2.8` 偏蓝”的假说（连地平线以上的 `sky_top` 都存在 `B-R = +2.801`）。
- [x] **S6 · 阶段 2：Cubemap `face2 (+Y)` 世界原点云穹顶修复**（刚刚完成，重大突破！）
  - [x] **S6-A**：最新 `04:01:31.871` Viewer RenderDoc 与原生逐 pass 对照，排除 `PS13` 雾、`look_row0`、`sky_R/M`、`display` 与 `face0/1/3/4/5`，并确认 `r_ridge` `EID 13805` 为风吹 `FieldHaze_Plus` 粒子雾团。
  - [x] **S6-B**：通过 `frame123839.rdc`（实时绘制 `face2 +Y`）与 `EID 984` vertex/index buffer 证实原生 cloud dome 固定在**世界原点 `(0, 0, 0)`**（不跟随相机）。修改 [clouds.wgsl](../../crates/render/src/clouds.wgsl) 的 `dome_hit` 与 `dome_vertex` 后，RTX 4080 实测：
    - **雪夜 `133790`（默认含 cubemap 云）**：MAE **`3.9549 → 3.1523`**（`-0.803`，反超 `noclouds` `3.559` 达 `-0.407`！），`<=4` **`56.33% → 72.57%`**（**`+16.24%`**），`left_slope` `5.285 → 3.316`（`<=4: 27.4% → 69.1%`），`lower_snow` `5.936 → 4.645`（`R` 误差几乎归零 `-0.22`）。
    - **雪日 `142924`（默认含 cubemap 云）**：MAE **`4.6103 → 4.5988`**，`<=4` **`57.17% → 57.46%`**（双帧同升、零回归）。
- [x] **★ 1/3 视觉验收通过（Snow 里程碑 `10b1a05`）**：目检确认“肉眼难辨”，正式突破 `1/3`。
  - **保留精磨项（不阻塞 1/3，后续有时间再磨）**：① `133790` 夜全局 `+1.82 B` 微弱偏冷及 `r_ridge` 随机 `FieldHaze_Plus` 雾团（`EID 13805`）；② `142924` 日 `p90 = 12.0` 局部植被/阴影残差。

### ★ 主线 B：Tarrey（`4188` 日 / `12902` 夜）— 当前主线
- [x] **T1–T4**：`ObjectMaterial` 写入者归因、灯柱光源拆分、遮挡阴性对照、前景色块排名。
- [ ] **▶ T5 · Tarrey 新基线实测与根因修复**（**当前节点**）
  - [x] **T5-0 · 最新 `10b1a05` 构建 RTX 4080 基线重测**：
    - **Tarrey Night `12902`**（关掉 Snow 专用 `BOTW_VOLUME_MASK_LIGHT_COLOR=1`）：MAE **`6.5614`**（原 `6.5829`，`-0.021`），`<=4` **`40.28%`**（原 `38.86%`，**`+1.42%`**），`p90 22.0`；`tarrey_right_road = 20.78`，`tarrey_left_ground = 8.57`。
    - **交叉发现**：强开 `BOTW_VOLUME_MASK_LIGHT_COLOR=1` 会让 `12902` 整体偏品红（`+1.213 MAE`），证实必须按 palette 解析 `VolumeMaskColorNoUse`。
    - **Tarrey Day `4188`**：MAE **`9.0976`**，`<=4` **`17.58%`**，`p90 30.0`，`signed = [-0.27, +3.43, +4.05]`；最差块集中在右侧树冠/天空过蓝（`+14.8~+19.6 B`）与左侧地面过亮（`+7.9 R/+6.8 B`）。
  - [x] **T5-1**：按 palette 解析 `VolumeMaskColorNoUse`（`botw-formats/src/env.rs` + `postfx.rs` 统一乘 `sky.light_feature`，`postfx` 单测 4/4 通过）。
  - [x] **T5-2**：恢复完整官方 Tarrey RTX 4080 配方（含 `DrawCross` 草、`--cube-origin`、`--cube-terrain-analyzer-diffuse`、`--native-cubemap-filter`、`BOTW_OBJECT_WIND=1`），并将 `FIELD_ADHOC_CAPTURE_4188` + `FIELD_BLACK_FAR_AMBIENT` 接入 `object_material`（`4188` `v_cls=0` opaque linear HDR 误差腰斩 `-48%`），同时补回 `4188` 缺失的 `VolumeMaskFog01`（日 `8.0157` 创历史新低，夜 `5.5920` / `<=4: 47.25%`）。
  - [x] **T5-3**：合并另一台机器 `a700325`（修复 cubemap `edge()` 3× rim bug）并在 RTX 4080 上叠加 linear window（`vkFormat 37→43`）+ 完整官方配方（`DrawCross` 草 + `BOTW_OBJECT_WIND=1` + `VolumeMaskFog01`），**双帧刷新历史纪录**：夜 `12902` **`5.1751`（`<=4: 50.92%`，R 偏置归零 `+0.048`）**、日 `4188` **`7.7307`（首次破 8.0！）**；并完成原生 `frame12902.rdc` `E10950` RenderDoc `ray_cube` 审计。
  - [x] **T5-4**：① 经 Native `frame4188.rdc` cubemap RenderDoc 审计，开启 `4188` `ObservedMoisture=true`（`--air-moisture 16.20297`）消除天空与 6 面 cubemap 过量雾气，`4188` Day 暴降 **`7.7307 → 7.1395`**（`<=4: 20.13% → 28.93%`）；② 修复 `local_light_fixture.rs` 的 `Without<RenderLayers>` 漏遮 bug（保留 `front_only=true`），彻底消除 `12902` 花坛底座橘光（`road` `14.48 → 12.29`，`signed R: +8.65 → -1.05`）并保住灯罩，双帧刷新纪录：**夜 `5.1259`（`51.18% <=4`）/ 日 `7.1288`（`29.03% <=4`）**！
  - [x] **★ 2/3 视觉验收通过（Tarrey 里程碑 + `NORMAL_NEAR = 1.0 / NORMAL_FAR = 0.5`）**：用户目检确认恢复地形法线强度后前景立体感显著提升，Tarrey 正式突破 `2/3`！
    - **Tarrey 保留精磨项（不阻塞 2/3）**：① 运行时 `DrawStone` 完整撒点（红圈内缺 5 块嵌入扁石）；② 原生 `tera_material` + `tera_normal` 混合锐度；③ `4188` 天空云状态 `wiiu-cloud-state-4188.json`。

### ★ 主线 C：Hillside（`78333` 晴 / `85916` 雨）— 3/3 候选待目检
- [x] **H1–H2 · 原生 `frame85916.rdc` / `frame78333.rdc` RenderDoc 审计与根因定位**：
  - 原生 `85916` `E13565` `VolumeMaskFog01` `ufBlock_var[0] = (0.420515, 0.614000, 0.576527, 0.870193)` 精确 6 位匹配 `BgDifColor × F`（`VolumeMaskColorNoUse = true`），`78333` `E15817` 为 `(1.0, 0.833, 0.563, 2.006)`；开启 `BOTW_VOLUME_MASK_LIGHT_COLOR=1` 消除预导出 `env_params.ron` 的双倍压暗。
  - 原生 `85916` `E13005` 主相机 `ModelView` translation 为 `R · (0, -camera.y, 0)`（XZ 跟随相机、Y 固定世界 0），而 cubemap `frame123839 EID 960` 为 `-camera_pos`（世界原点）。在 `clouds.wgsl` 拆分主相机 (`REDUCED_BUFFER`) 与 cubemap (`fragment`) 的 cloud dome 中心，彻底消除 `85916` 天空 `-17` code 偏暗与 `78333` 左上云团偏移，同时保住 Snow `133790` `+Y` 天顶亮度。
- [x] **H4 · `78333` 蓝圈树冠与红圈崖面逐 pass 归因修复**：
  - 去掉 `object_material.wgsl` 非原生 `CROWN_CORE_LIGHT = 0.4` 压暗并让树叶接入 `authored_height_fog_look`，叠加 `BOTW_TERRAIN_NATIVE_SAMPLERS=1` 后，蓝圈黄绿树恢复原生金黄通透感（`grad 6.64 → 7.78` vs 原生 `7.69`），`78333` 整图降至 **`8.6443`（`<=4: 29.74%`）**；红圈 `118 m` 崖面确认来自地形高 LOD 几何法线与侧向投影（`SI-LGT-20`），记入精磨清单。
- [x] **★ 3/3 视觉验收通过（Hillside 里程碑 `43b6941`）**：`78333` 晴与 `85916` 雨双帧目检通过，三组 6 帧全部达成视觉验收！
  - **Hillside 保留精磨项（不阻塞 3/3）**：① `78333` `23 m` 树叶 `apply_haze` 蓝通道偏高（`0.0517` vs 原生 `0.0323` linear HDR，后续已实测 `apply_haze` 误差 `<0.001`）；② `78333` `DrawCross` 路面短草；③ `118 m` 崖面地形 LOD / `tera_material` clipmap 混合（`SI-LGT-20`）；④ `85916` 雨天 raw cubemap `+Y` 亮度/增益偏高。

### ★ Phase 2：后 3/3 精磨与新场景扩展
- [x] **P2-Water · 水体 `PS 24/140/25/141` R700 ISA 对齐**（`6f8c91e`, `e08bdcb`）：修复 `field_water` 双重雾化、接入 `Shadow.w` sky occlusion 与 `PS 25` 预雨法线。
- [x] **P2-Terrain · `program9` 2-octave `MaterialCmb` detail normal (`×3.317`, `×5.913`) + `micro` 对比度**（2026-12-10）：
  - 核对 `native-writer-5934.ps-uniform-2.bin` 全部 **88/88** 材质，确认 `b139[id+9].w = floor(unknown[1]*4096) + min(unknown[0], 0.999)`（0 mismatches）及 `PS12` ring 7 `detail_fade`（`23.2–30.5 m`）。
  - RTX 4080 6 帧 A/B：Tarrey `4188` 前景土路 `std 7.27 → 7.97`、`grad 2.74 → 3.25`（+18.6%，逼近 Native `3.79`），Hillside `78333` 前景地面 `grad 2.41 → 2.93`（+21.6%），6 帧全线零回归（默认开启，`BOTW_TERRAIN_DETAIL=0` 可回退对照）。
- [x] **P2-Capture · 新三组野外对拍（✓ Phase 2 `3/3` 全部目检验收通过！）**：
  - **Water 1（`8699` 雷雨 / `9648` 晴 / `10525` 黄昏，海利亚湖东岸 `tower09`）— ✓ 已目检验收（Phase 2 `2/3` · 100%）**：
    - [ ] **W1-CS · [湖面云影边缘专项](water1-sky-reflection.md#w1-cs)**。先筛 9648 / 10525，缺有效剖面才补抓。比较 Shadow 与水面合成的过渡宽度和亮度比，独立于既有目检进度。
    - [x] **W1-0 / W1-1**：提取三帧精确相机位姿 `(376.55, 94.73, 2830.98, 76.218°, -27.359°)` 与原生 `wiiu-cloud-state`，完成 `tower09`（半径 `1500 m`，同时覆盖 `water1` + `water2`）烘焙与首版 RTX 4080 基线：
      - `8699`（雷雨 `16:00`）：**`12.0893` MAE**（`fg_grass 7.18`、`open_water 14.24`，整体偏亮 `+9/+12/+9`）；
      - `9648`（晴 `16:30`）：**`20.3187` MAE**（`open_water 26.43`、`shallow_shore 12.04`）；
      - `10525`（黄昏 `17:00`）：**`17.1003` MAE**（`open_water 22.19`、`shallow_shore 11.42`）。
    - [x] **W1-2 · 精确时刻 + `8699` 雷雨/湿润度基线**：
      - 反解原生 `sun_dir`（slope `-1.1000`）：`9648 = 16:32:01.546`、`10525 = 17:01:15.077`，实测对整图 MAE 影响 `< 0.2`（`20.1373` / `17.0348`），排除时钟误差作为主因。
      - `8699` 受控对照：确认原生天气为 `thunderrain`（`12.09` vs `thunderstorm` `27.49`）；开启 `--cube-no-feedback` 降至 **`10.1386`**；`--air-moisture` 扫参显示湿度是高杠杆主因（`8699` `30→8.33`，`9648` `30→18.21`），需从原生 Pre-Shading 导出 `100 × Look 16.w` 实测值。
    - [x] **W1-3 · 精确 `Look 16.w` 湿度 + `9648` RenderDoc 水体逐 pass 审计**（2026-12-11）：
      - 导出原生 `Look 16.w` 湿度：`8699 = 31.6891%`、`9648 = 31.5205%`、`10525 = 27.9205%`；精确时刻+湿度+`--cube-no-feedback` 实测：`8699 = 9.5090 MAE`（`15.34% <=4`）、`9648 = 20.3584`（`3.95%`）、`10525 = 18.7312`（`4.16%`）。
      - 对比 `viewer_9648_capture.rdc` 与原生 `frame9648.rdc`（`EID 6285` `TeraWater` + `EID 7427` `field_water`）：
        1. `EID 7427` SPIR-V 与 `field_water.wgsl` 一致，混合为 `One * src + SrcAlpha * dst`；`slot_1.w`（`gloss`）同为 `0.98824`。
        2. **`--cube-terrain-analyzer-diffuse` 修复 `cube0` 地形下半区过亮（`v9648-cubediff` 实测）**：
           - 开启 `--cube-terrain-analyzer-diffuse` 后：`face4 (+Z) bot` 从 `0.556 (+115%)` 降至 **`0.300`**（Native `0.259`），`face1 (-X) bot` 从 `0.583 (+96%)` 降至 **`0.344`**（Native `0.298`），`face3 (-Y)` 降至 **`0.331 / 0.343`**（Native `0.287 / 0.381`）；`shallow_shore` 误差从 `+19/+13/+6` 降至 **`+11/+6/+2`**，`fg_grass` 降至 **`+3/+5/+6`**，`far_hill` 降至 **`+25/+10/+5`**。
           - `v9648-cubediff` 分区 MAE 明确锁定 **`glint_R` 为头号误差（`MAE = 43.97`, `signed = [-41.61, -27.13, -24.71]`）**，其余：`far_hills = 19.02`、`sky = 18.35`、`open_water_L = 15.81`（`[+11.3, +12.9, +12.5]`）、`shallow_L = 14.42`、`fg_grass = 12.56`。
        3. **Glint 面积与 Normal/Bloom 实证（`native_9648_glint_stats.json`）**：
           - Native `EID 7427`（Bloom 前）峰值 `max_rgb = [1616, 1248, 944]`（与 Viewer `1316` 同量级），`r>2` 像素 `12,216`（vs Viewer `7,073`），经 Native 4-layer Bloom 扩散 `3.8×` 至 `46,798` px `>200` RGB8；而 Viewer 经 `EID 8996` 后仅 `5,889` px。
           - 已验证 `sun_dir` 平面镜反射点完全一致（`(1080.0, 544.5)` vs `(1080.1, 544.5)`），`field_water.wgsl:232` 世界 `lean` 与 `EID 7427` 一致，且 Native `water_n_view_std = [0.0191, 0.0877, 0.0691]` 4 位小数精确匹配 `water_material.wgsl:293`（`std(tangent_n) = 0.080`）。目检 `v9648-cubediff` 可见 Viewer 水面呈大块绿/灰地平线反射斑块且 glint 缩在 `y=550..650`（缺失 `y=140..480`）。
    - [x] **W1-4 · 干净重编实测与 `glint` / 水面反射 / 阴影收尾（✓ 100%）**：
      - [x] **W1-4a（2026-12-12 完成）**：排查并修复 `target/release/render.exe` 残留旧 `world (x,z,y)` 二进制问题，干净重编并叠加 `--cube-terrain-analyzer-diffuse` + 精确 `Look 16.w` 湿度重跑三帧（`water1-w1-4-clean`），三帧全线刷新纪录：
        - **`8699`（雷雨 `16:00`）**：**`8.7733` MAE**（原 `9.5090`，`-0.74`，`<=4: 16.14%`，`fg_grass 5.67`、`sky 7.00`、`open_water_L 8.59`，目检已极接近原版）；
        - **`9648`（晴 `16:32:01`）**：**`18.0352` MAE**（原 `20.3584`，`-2.32`，`<=4: 4.28%`）；
        - **`10525`（黄昏 `17:01:15`）**：**`16.2678` MAE**（原 `18.7312`，`-2.46`，`<=4: 5.11%`）。
      - [x] **W1-4b（2026-12-12 定位 `9648` glint 对 UV 相位敏感）**：
        1. 逐项验证 Native `EID 6285` 与 `EID 7427`：`WaterNrm` `mip0..3`、`VSOut` 全部 6 组 `SRT` 步长、`kind=0`、`camera_up` 法线系（`water_material.wgsl:293`）、`lean`（`field_water.wgsl:232`）、`gloss=0.98824` 及峰值像素 `(1062,318)` 的 `dot(N_view_u, H_view) = 0.999999` 全部与 Native 精确一致；`--cloud-shadow-offset 0.5,0.5` 排除云影（`412 → 412`）。
        2. 观察 `y=260..360` glint 塌陷（Bloom 前 `120` px vs Native `3,020` px）：湖面在 `y=260..360` 仅距相机 `11.9 m`（`world.y = 89.99 m`），Native `VSOut` 即使在 `flow = 0` 静水湖也有非零的 `primary/secondary/third` UV（`sec (-0.424,-2.425)`, `pri (-0.654,+2.594)`, `thi (0,+0.942)`）；而 Viewer `water_material.wgsl` 在 `flow = 0` 时零滚动，导致 `--freeze-animation` 把 400 m 波长 `third` 波峰冻结在 `det.x = -0.117`（背离太阳）。随机相位平均后 `y=260..360` 可跃升 `12.5×` 至 `1,494` px。
        3. 锁定剩余三大非相位误差：① `9648` `sky`（`[-13.9,-11.0,-4.7]`）与 `fg_grass`（`[-9.3,-8.4,-1.8]`）整体偏暗偏冷；② `open_water_L`（`[+10.1,+10.0,+8.0]`）受 `face4/face1 top`（`+28..+39%`）与 `published.cube0` mip 0 硬地平线跳变影响呈大块色斑；③ Bloom 强度随 pre-Bloom glint 能量偏低 `2.2×` 同步缩小（`EID 8076` `2.66` vs `EID 8825` `0.73`）。
      - [ ] **W1-4c · 下一步可执行 TODO**：
        1. [x] **2026-12-12 · W1-4c 三帧 SRT 实测**：[绑定偏移和复验表](wiiu-water-variants.md#water-1-srt-audit)。同一 VS 的 `VS8` 平移已变化，取 Δthird.v 为单位，Δsecondary.xy ≈ (−3,−3)，Δprimary.xy ≈ (0,+5)。旧脚本从 buffer 起点读取的值不用于判定。水钟映射仍待验证，glint 复验见下。
        1a. [x] **SRT 来源**：`Terrain.sbfres → TeraWater_auto → Translucent`，3500 帧循环，8 条曲线。三帧反推 3059.9 / 508.9 / 1385.9，跨圈差 949 / 877 与抓帧间隔一致。CPU 启动时刻未定。
        1a-ii. [ ] 复核 GPU 绑定矩阵和 pre-Bloom HDR。
        1a-i. [x] **实时材质**：`bake --only water` 导出动画，`render --water-phase` 支持固定初相。三帧 RGB8 MAE 为 7.1263 / 11.4862 / 11.2639。9648 的 R8>200 像素 412 → 11999（原版 13765），范围 x[900,1280)、y[260,360)。
        1a-ii. [x] **GPU 复核**：[9648 E8757](wiiu-water-variants.md#water-1-playback-and-glint)。36 个矩阵系数最大绝对误差 2.38e−7。高光带 HDR R>2 全量 3158 px，原版 3085 px。近处 y[480,620) 仍多 14.4%。尚未通过整组目检。
        1b. [x] **天空增益 A/B**：`BOTW_CUBE_SKY_AMPLIFIER=1` 使三帧 MAE 恶化至 8.38 / 15.21 / 16.47，保留默认关闭。9648 天空 LUT 上半球线性 RGB 绝对误差和 / 原值和仅 0.084%，E804 与 E3077 增益同为 1。
        1c. [x] **9648 分层核验**：上沿 (700,2) 是水面。64² 反射面 −X/−Z 发布结果偏亮，+Y 不同向。原版 Bloom threshold ×0.25、intensity ×1.5，单独验证天气历史。
        1d. [x] **[雨后 Bloom A/B](water1-sky-reflection.md)**：9648 上沿 MAE 14.97→9.06、全图 11.49→10.90，但 10525 全图 11.26→16.59。保留可选 `--bloom-history thunderrain`，默认不变。未通过整组验收。
        2. **追踪 9648 的 cubemap 偏色**：同一反射方向分离 raw capture、发布与 mip filter，优先 −X/−Z 与 +Y 的 8² 蓝通道。另验 fg_grass 与 open_water_L。
        2b. **（2026-12-12 已排除）** cubemap 里漏入 SI-SKY-03 太阳光晕、cubemap 云穹、`--cube-focus-distance 6`、`--cloud-shadow-offset`：三帧 MAE 均不变或±0.1。旧笔记中 y=2..40 改称 upper scene，(700,2) 的最终 RGB 差不能用作 sky dome 证据。
        2c. [x] **（2026-12-12 完成）`8699` 雷雨水面雨打波纹修复（`look.wgsl` + `fog.rs`）**：RenderDoc 实证 Native `EID 7769`（`PS 141`）`rain_ratio = 0.7775`、`Shadow.y ∈ [0.537, 0.686]`（均值 `0.583`）来自 `cloud_noise` authored mips（mip 0 第 0 行后半段全为 0）。将 `water_wetness_at` 改为半分辨率 2× 足迹 + `min_lod = 1` + `bias = 0.25` 并默认加载 `cloud_noise_mips.ron` 后，`8699` 水面波纹梯度 `grad_y 1.26 → 2.04`（Native `2.38`）、`grad_x 0.64 → 1.38`（Native `1.59`），彻底消除“死水”观感（209/209 单测通过）。
        3. [x] **（2026-12-12 完成）统一 `--cube-terrain-analyzer-diffuse` + Wii U 原生 `3,20,120` LiSPSM 阴影 + `PS 28` 修复（★ Phase 2 `2/3` 目检验收通过）**：`8699 = 6.9769`（破 7.0）、`9648 = 11.3798`（`shallow_shore 8.29`）、`10525 = 10.9322`（破 11.0，`--shadow-cascades 3,20,120 --native-shadow-projection` 消除左上山坡 ~85% 掠射破碎阴影）。
  - **Water 2（`13531` 晚霞 / `18691` 夜 / `31913` 黎明暴雨）— ✓ 已目检验收（Phase 2 `3/3` · 100%）**：
    - [x] **W2-0 · 资产与精确参数提取（2026-12-12）**：复用 `lake_hylia` 烘焙（`tower09`），从 `water2` 三帧 RenderDoc 抓帧导出精确相机位姿 `(369.83, 91.11, 2835.52, 70.44°, -8.27°)`、`Look 16.w` 湿度（`4.05% / 8.05% / 23.73%`）、`TeraWater_auto` SRT `--water-phase`（`0.25483 / 0.72911 / 0.50740`，clip frame `891.9 / 2551.9 / 1775.9`，同会话全部 6 帧 0.000 帧精确匹配 `(60*VS6[37].x - 1349) % 3500`）、`wiiu-cloud-state` 与 `13531` 反解时钟 `18:41:26`。
    - [x] **W2-1 · 首版基线（未接精确相位/湿度）**：`13531 = 20.1207`、`18691 = 9.8557`、`31913 = 13.1484`。
    - [x] **W2-2 · 精确 SRT 相位 + `Look 16.w` 湿度 + `--cube-terrain-analyzer-diffuse`**：三帧大降至 `13531 = 15.9487`（`-4.17`）、`18691 = 7.6093`（`-2.25`，`<=4: 53.36%`）、`31913 = 6.5199`（`-6.63`，`<=4: 31.76%`）。
    - [x] **W2-3 · 晴夜去 `--cube-no-feedback` + `13531` 精确时钟 A/B**：`18691` 夜降至 `6.6168`（`<=4: 52.67%`），`31913` 雨保持 `6.5199`，`13531` 晚霞 `16.0041`。
    - [x] **W2-4 · Cubemap `SI-SKY-03` 太阳光晕清除 + `PS 28` 橡树冠发灰彻底修复（★ Phase 2 `3/3` 目检验收通过 · 100%）**：
      - [x] **Cubemap 过亮根因修复（`fog.rs`）**：拆分主相机与 cubemap 的 `SkyHazeDome`，清零 cubemap 的 `SI-SKY-03` 合成太阳光晕（此前 `9648` `64²` `-X/-Z/+Y` 1.48×–1.67× 过亮全部源于此），`13531` `16.00 → 15.44`（`water_R 27.70 → 26.00`），`10525` `11.26 → 11.07`。
      - [x] **橡树冠发灰彻底修复（`object_material.wgsl` + `deferred_light.wgsl` + `BOTW_FOLIAGE_TRANSMITTING_CASCADES=1`）**：Native `18691` `EID 3999/9880` (`PS 28`) 实证：① 透光树冠跳过级联自阴影 + `albedo` 未按 `R8G8B8A8_SRGB` 钳位；② **`PS 28` 透光标志 2× 系数 Bug**：`R9i.y & 2` 为 `0/2`，`float(R9i.y & 2)/2.0` 为 `0.0/1.0`，Native 对透光树叶完全清零 `spec`/`env`（`through = 1.0 - s.translucent`）并取 `0.15 * s.translucent` 透射（此前 WGSL 误写为 `0.5` 与 `0.075`，在 `21:30` 逆光下漏入 50% 掠射月光 `F_L` 高光）。修复后三帧全线刷新纪录：**`18691` `6.0432`（`<=4: 55.31%`, `left_hill 6.22`，树冠发白完全消失）**、**`13531` `14.5982`（`left_hill 11.55`）**、**`31913` `6.6835`（`<=4: 30.47%`）**，Faron `64593` 零回归，209/209 单测通过，待目检验收 `P2 3/3`。
  - **Faron Sunset（`64593` 太阳雨日落 / `67728` 太阳雨暮色）— ✓ 已目检验收（Phase 2 `1/3` · 100%）**：
    - [x] **F1-0 · 相机提取与雨林烘焙（2026-12-12）**：适配 Faron 动态分辨率（`640×368` Pre-Shading）提取精确相机 `(1281.95, 191.89, 3217.64, 75.45°, +16.45°)`、反解时钟（`18:54:29` / `20:38:57`）、`Look 16.w` 湿度（`36.44% / 42.59%`）与两份 `wiiu-cloud-state`；完成 `tower14`（半径 `1200 m`，1106 tiles，454 models）烘焙。
    - [x] **F1-1 · 锁定 `blueskyrain`（太阳雨）并跑通双帧基线**：发现两帧均为 `rain = 1.0` + `cloud_ratio = 1.0`（`SKY_CLEAR`），即 BotW `BLUESKY_RAIN`（`FieldRain01BlueSky`）。切至 `--weather blueskyrain --warm-precipitation` 后：
      - **`64593`（`18:54:29`）**：`49.05 → 22.33 → ` **`19.6348` MAE**（`<=4: 21.99%`，`sky_glow 8.33`，`far_cliff 6.74`）；
      - **`67728`（`20:38:57`）**：`31.18 → 14.02 → ` **`10.9958` MAE**（`<=4: 10.61%`，`sky_glow 6.42`，`palm_frond 9.68`，`wet_trunk 6.63`，`far_cliff 8.47`）。
    - [x] **F1-2a · 补齐完整配方（2026-12-12）**：Faron 之前没带 Water 1/2 的完整环境变量。补齐后 `64593` **`19.63 → 15.3646`**（`<=4: 26.99%`，`wet_trunk 24.29 → 9.12`），`67728` **`10.99 → 9.7258`**（`<=4: 22.57%`）。单开关二分：只有 `BOTW_HAZE_LIVE=0.35`（实时 haze 粒子）起作用，右侧树干金色光柱由它补回；`VOLUME_MASK_LIGHT_COLOR=1` 更差（`15.97`）。
    - [x] **F1-2b · 清除主视角 `SI-SKY-03` 合成光晕 + 双面背面法线翻转（2026-12-12）**：`sky_haze.wgsl` 启用原生 `SkyLut` 时不再叠加合成 `SI-SKY-03` halo，`object_material.wgsl` 双面背面同步翻转法线贴图（209/209 单测通过）。**`64593` 降至 `14.9502`**（**`<=4: 26.99% → 38.50%`**，`sky_glow 7.02 → 5.96`）、**`67728` 降至 `8.9214`**（**`<=4: 22.57% → 43.21%`**，`sky_glow 5.18 → 3.46`，`far_cliff 6.84 → 4.38`）。
    - [x] **F1-2c · 双贴图苔藓混合（`_a1`/`_n1`）+ 棕榈树干顶点 Alpha 过渡修复（2026-12-12）**：Native `frame64593.rdc`（`EID 4421/4606/4731` + `EID 8390` `Mt_Plant_Palm_A_Bark_04`）实证两项根因：① `Mt_Plant_Palm_A_Bark_04`（`render_state.mode = 3` + `uking_transparency_color = 300`）因 `bake` 清除 `COLOR_0` 导致树干交界处出现硬水平突变，保留顶点 alpha 后接缝彻底消失；② 接入原生两段式 alpha-masked `_a1`/`_n1` 苔藓混合器（`w = clamp(2a,0,1) * mix(_a1.a, 1, clamp(2a-1,0,1))` + `uking_ao_color = 300` 顶点 AO），`bake` 27/27 + `render` 209/209 单测通过。
    - [x] **★ Phase 2 1/3 视觉验收通过（Faron Sunset `0484d92`）**：用户目检确认 `64593`（`<=4: 38.07%`, `wet_trunk 8.84`）与 `67728`（`8.8299`, `<=4: 42.90%`, `wet_trunk 3.72`）双帧基本完美，正式突破 Phase 2 `1/3`！

### ★ Phase 3：极端子系统扩展（岩浆自发光 / 沙漠沙尘暴 / 半室内交界）
- [ ] **▶ V1 · Volcano Lava（`8554` 白昼 `07:25` / `27761` 黄昏 `18:05` / `35432` 深夜 `22:21` · 死亡之山 `remainsfire`）— V1-3 收口复验完成，待目检验收（90%）**：
  - [x] **V1-0 · 相机、时钟与岩浆 HDR 元数据提取（2026-12-13）**：同一固定机位 `(2471.2644, 978.2216, -2514.1067, 261.1726°, -21.5615°)`（零漂移，`remainsfire` 仅 `121.1 m`）；反解精确时钟 `07:25:44.040` / `18:05:59.280` / `22:21:34.200`（误差 `0.0001`）；预 Bloom 线性 HDR 实测：`27761` 岩浆池 `[10.25, 2.84, 0.07]`、`35432` 深夜岩浆池 `[6.63, 2.88, 0.24]` / 岩浆瀑布 `[2.75, 0.59, 0.03]`。
  - [x] **V1-1 · 死亡之山资产烘焙（`remainsfire`, `1200 m`）与首版 RTX 4080 基线**：完成烘焙（1440 tiles / 443 models）与 `volcano-v1-1` 首版基线（`8554 = 31.85`、`27761 = 28.02`、`35432 = 44.77`）；定位 `crates/bake/src/emission.rs` 漏掉复杂 combiner 导致 `Mt_LavaFall` / `Mt_Lava_C*` 零自发光。
  - [x] **V1-2 · Native Wii U `XluKind::Lava` 完整解码与实现（2026-12-13）**：
    - 反汇编 `frame35432.rdc` `EID 8748`（瀑布）与 `EID 8751`（岩浆池）1477 行 SPIR-V PS 并对齐 `.sbfres` FMAT 全部常数：`_n0` 双路 indirect UV 扭曲（`[0.085,-0.085]` / `[0.2,-0.2]`）→ `_i0` 叠加查 `16×64` 色温 Ramp LUT (`CmnTex_Lava_Alb`) × `[2.0,1.5,1.5]` → Fresnel 边缘辉光 `pow(1+V·N,5) * [0.33,0.11,0.05]` → 深度结壳冷却 + 顶点红权重掩码（`_e0`）→ `12.0×` 高 HDR 自发光输出。
    - 在 `asset-format` / `bake/src/xlu.rs` / `render/src/model_water.{rs,wgsl}` 接入 `XluKind::Lava`，并修复 `objects.rs` 让 `XluKind::Lava` 保留 `cube_material` 进入 cubemap、`Mt_Lava_C*` 关闭深度冷却。
    - **`volcano-v1-3` 三帧全线暴降**：**`8554` 日 `31.85 → 22.45`**（`lava_fall 69.72 → 36.19`, `signed = [-0.1,-0.2,-1.4]`）、**`27761` 暮 `28.02 → 21.24`**（`lava_fall 50.49 → 28.00`）、**`35432` 夜 `44.77 → 24.31`**（**`-20.46` MAE**，`lava_fall 106.09 → 33.78`）。
  - [x] **V1-3 · 火山三帧收口：岩浆 Cubemap 反射 + 原生火山火星 + `F1 & 0x200` 自发光火星光晕（`volcano-v1-8`，2026-12-13）**：
    - ① **岩浆 Cubemap 反射补齐（`crates/render/src/models.rs`）**：为 `XluKind::Lava` 补上不透明自发光 `cube_material` 代理，`raw +X` 跃升至 `[0.3745, 0.1754, 0.0569]`、`raw -Y` 跃升至 `[0.1082, 0.0898, 0.0484]`，`35432` `fg_ledge` 红偏折半（`-17.0 → -8.3`）。
    - ② **原生死亡之山火星粒子接入（`crates/render/src/effects/elink.rs`）**：将 `EldinClimateLv1`（`0.5`）/`EldinClimateLv2`（`1.0`）接入全局属性 `"濃度:火粉"` 并加入 `--warm-precipitation` 预热白名单，点亮原生 `Camera` ELink 的 `EnvFireArea_Lv1/Lv2`。
    - ③ **修复 `F1 & 0x200` 自发光火星/星光粒子被夜景漫反射压暗（`crates/render/src/effects/particles.wgsl`）**：`EnvFireArea_Lv2` `Fast` 火星发射器带 `custom_switches = (0, 0x10000200)`；放开 `F1 & 0x240` 跳过 `custom_light(in)` 后，火星恢复亮橙黄核心与暖光晕，三帧全线再降 `1.1–1.4` MAE！
    - **`volcano-v1-8` 三帧最终指标**：
      - **`8554`（日 `07:25`）**：**`20.72` MAE**（`<=4: 15.20%`, `rock_peak 12.30`, `far_sky 9.28`）；
      - **`27761`（暮 `18:05`）**：**`19.64` MAE**（`<=4: 11.73%`, `rock_peak 15.44`, `signed = [+0.58, +2.17, +1.16]` 零色偏）；
      - **`35432`（夜 `22:21`）**：**`22.03` MAE**（`<=4: 12.58%`, `rock_peak 14.69`, `far_sky 14.83`）。
    - **已明确归因的四项剩余差异**：① **`rock_peak` 剩余暖红烟晕（`35432`）**：原版 `EID 9835` 含火山口半透明暖红烟雾 + Cubemap `-Y` 比 Viewer 高 `2.3×`；② **右边缘火神兽 `RemainsFire`**：属运行时任务态显隐（`SI-WLD-06`）；③ **顶部地平线青色窄条（`y = 55..70`）**：`--radius 1200 m` 烘焙截断暴露远海地平带（`SI-WLD-06`）；④ **右下角岩浆池 `x = 780` 竖直明暗接缝（`lava_pool MAE 39–56`）**：相邻岩浆网格交界处右侧结壳偏暗。
- [x] **★ P3-Desert · 格鲁德沙漠（`desert1`: `50622`/`56238`/`64666` + `desert2`: `75536`/`79606`/`85164`）— ✓ 已目检验收（Phase 3 `1/3` · 100%）**：
  - [x] **D1-0 · 6 帧归档分拣（2026-12-13）**：`desert1`（`50622` 黎明 / `56238` 晨 / `64666` 正午热浪）+ `desert2`（`75536` 午后热浪 / `79606` 金色日落 / `85164` 星空月夜）。
  - [x] **D1-1 · 格鲁德双区块烘焙（`gerudo` 1282 tiles + `dungeon003` 508 tiles）与精确相机/时钟/湿度提取**：全 6 帧零机位漂移，精确反解时钟与原生 `sky_postfx_sky` `air_moisture`（`desert1`: `27.66% / 40.80% / 48.64%`；`desert2`: `52.91% / 34.66% / 20.33%`）。
  - [x] **D1-2 · 正午热浪海市蜃楼（Heat Haze Mirage）完整反汇编解码与实机实现（2026-12-13）**：
    - 在 `desert1/frame64666.rdc` 锁定精确后处理链 **`EID 7753 → 7761 → 7772`**（半分辨率粒子之后、4-layer Bloom 之前）：线性深度权重 `w = saturate(d * 87.716324 - 0.049658)`（`14.15 m → 299.2 m`）+ `32×32 BC5` `8×8` 上飘扰动折射（`amp = 0.002`, `16/9` 修正）+ `lod_bias = log2(1 + 0.624505 * w)`（`0 → +0.70` mip 光学柔焦）。
    - 已实现 `crates/render/src/postfx/heat_haze.{rs,wgsl}`（零外部游戏资产，自动按 `GerudoDesert*` `09:30–17:30` 与 `EldinClimateLv2` 启用，`2/2` 单测通过）。
  - [x] **D1-3 · 全 6 帧 RTX 4080 对拍收口 + `56238` 暖/冷色 RenderDoc 归因完成**：
    - `desert1`：`50622` 黎明 **`7.57` MAE**（`<=4: 32.15%`, `mid_dunes 2.72`；极右远山超出 `1200 m` 烘焙半径）、`56238` 晨 **`10.91` MAE**（`<=4: 14.42%`）、`64666` 正午热浪 **`6.07` MAE**（`<=4: 30.65%`, `mid_dunes 3.86`）；
    - `desert2`：`75536` 午后逆光热浪 **`7.01` MAE**（`<=4: 34.66%`, `sky_top 3.90`）、`79606` 金色日落 **`14.30` MAE**（未导出 `wiiu-cloud-state` 导致 Viewer 日轮未被云团遮挡，沙丘与暖霞一致）、`85164` 星空月夜 **`6.15` MAE**（`<=4: 35.19%`, `sky_top 4.50`, `signed [+0.86,-1.58,-0.36]`）。
    - **`56238` 暖/冷色 RenderDoc 实证（`audit_56238_color.json`）**：原生 `EID 2560`（`sky_postfx_sky` 纯天空）在 `(200, 100)` 输出 `[0.4258, 0.8984, 0.7188]`（本身即为冷薄荷青，与 Viewer `[167, 222, 187]` 一致），且 `EID 7624`（`hdr_compose`）无 3D 调色 LUT（标准 `cParam = [0.99, 0.18, 0.875, 0.0625]`）；暖黄偏移完全由 **`EID 7298`（`rid 539698`, `640×360` 半分辨率云雾合成）** 叠加 `+0.316 R, +0.180 G, +0.016 B` 至 `[0.7422, 1.0781, 0.7344]` 所致，排除气候/SkyLut/后处理色偏 bug。
- [ ] **▶ P3-Shelter / Forest · 驿站（✓）+ 克洛格森林（✓）+ 火/雷（机制已实证，视觉缺口已登记）**：
  - [x] **S1-0 · 驿站 4 帧元数据提取与 `riversidehatago`（`1200 m`）烘焙（2026-12-13）**：锁定零漂移室内机位 `(337.776, 117.364, 1086.414, 60.58°, -0.66°)` + 室内广角 **`FOV = 55°`**（非室外 `50°`），反解精确时钟 `07:05:46` / `13:16:43` / `16:49:30` / `22:17:29`（误差 `<8e-6`）与原生湿度 `13.43% / 35.81% / 23.68% / 17.73%`；完成 `riversidehatago` 烘焙（1865 tiles / 591 models / 2037 units）。
  - [x] **S1-1 · 根治两大通用引擎级 Bug（`crates/bake/src/models.rs`，28/28 单测通过）**：
    1. **过滤 `uking_inner_material = 1` 室内遮罩体（`InsideMat__Mt_Inside`）**：原生该材质为不可见室内体积遮罩，此前被 bake 为不透明实墙直接封死所有驿站门窗；过滤后 4 帧暴降 `40.34–78.88 → 12.31–15.38` MAE。
    2. **泛化全 Hyrule 点光源骨骼定位器（`IC_Po_*` → `*_Po_*` / `*_Li_*`）**：此前仅保留一始村 `IC_Po_*`，丢弃了 `pl_stablehostel.baglenv`（`SH_Po_OrangeLight_A..E`）等其余 15 个城镇/驿站 `110` 组点光源；补齐并开启 `--authored-local-lights` + `BOTW_AUTHORED_LIGHT_OBJECT_RECEIVERS=1`（+ `205282` 切 `rain`）后，**`shelter-s1-5` 四帧全线突破**：
       - **`194151` 晨晴 `07:05`**：`41.94 →` **`11.59` MAE**（`<=4: 13.17%`, `indoor_L 8.92`, `out_hill 9.13`）；
       - **`205282` 午雨 `13:16`**：`78.88 →` **`11.10` MAE**（`out_hill 6.15`, `eaves_top 8.19`, `ground_dw 10.59`, `signed R -0.15`）；
       - **`211667` 暮晴 `16:49`**：`49.19 →` **`11.48` MAE**（`indoor_L 7.79`, `eaves_top 5.50`）；
       - **`221507` 夜灯 `22:17`**：`40.34 →` **`9.45` MAE**（破 10.0！`indoor_L 12.46 → 9.03`, `eaves_top 8.21`, `out_hill 9.34`）。
  - [x] **S1-2 · `211667` 逆光地面 `-25` RenderDoc 归因（2026-12-13）**：
    - `frame211667.rdc` `EID 10185`（`field_hybrid`）在门外地面 `(900, 580)` 实测：`Albedo = [0.209, 0.185, 0.125]`、`Shadow = [1.0, 0.0, 0.878, 0.051]`（100% 晴朗无云影、100% 干燥 `wet=0`）、`Normal+Gloss = [0.510, 0.941, 0.522, 0.333]`（几乎全平的 `+Y` 法线 + `gloss = 85/255`），叠加低角度逆光太阳 `[7.35, 5.13, 3.69]` 产生 **`+0.80` 线性 HDR 掠射高光**（总 HDR `[1.781, 1.188, 0.719]`）将地面冲亮洗平。
    - Viewer A/B（`BOTW_TERRAIN_DETAIL=0`：`26.72 → 25.98`；`--cloud-shadow-offset 0.5,0.5`：排除云影）证实根因为已知地形法线锐度差异（`SI-LGT-20`）：Viewer 在 `8°` 极浅掠射角下法线扰动偏强（`NORMAL_NEAR = 1.0` 缺原生各向异性/clipmap 法线柔化），既打散了逆光掠射高光导致偏暗 `-25` 色阶，又凸显了泥土凹凸纹理。
  - [x] **K1-0 · `KorokForest` 3 帧（`122257` 17:00 日光 / `125149` 18:40 青暮 / `127821` 22:00 森林夜）提取与 `cokiri` 烘焙（2026-12-13）**：锁定零漂移机位 `(476.364, 249.025, -2149.194, 292.32°, +26.25°)`、`FOV = 50°`、森林固定湿度 `85.0%`；完成 `cokiri`（`1200 m`, 1645 tiles / 539 model folders）烘焙。
  - [x] **K1-1 · 解码并接入全游戏 `EnvAttribute_N` 固定主光方向（`DifUse` / `DifXang` / `DifYang`，`SI-WTH-05` 收口）**：
    - `frame122257/125149/127821.rdc` 三帧实证日/暮/夜共享同一固定世界光方向 `towards = [+0.56776, +0.80902, -0.15213]`；在 `WorldMgr/normal.bwinfo` 中确认 `EnvAttribute_13`（`KorogForest` `PaletteSel00 = 107`）设置 `DifUse = true, DifXang = -54.0°, DifYang = -75.0°`（6 位小数零误差匹配，全游戏共 15 组 `EnvAttribute_N` 启用 `DifUse`）。
    - 在 `asset-format/src/env.rs`、`botw-formats/src/env.rs`、`render/src/daynight.rs` 完整接入 `palette_set_light_dirs`；重烘 `cokiri --only sky`（0.6 s）后 **`korok-k1-2` 三帧全线暴降**：
      - **`122257`（`17:00` 金光）**：`25.99 →` **`14.05` MAE**（**`-11.94`**，`canopy_top 37.08 → 15.35`，`deku_mid 10.99`，`mist_sides 8.89`，樱花金光与林间丁达尔光束全面恢复）；
      - **`125149`（`18:40` 青暮）**：`18.66 →` **`10.70` MAE**（**`-7.95`**，`<=4: 10.14%`，`canopy_top 10.83` / `signed [-0.1,+1.0,+1.7]`，`deku_mid 9.09`，`mist_sides 7.49`）；
      - **`127821`（`22:00` 森林夜）**：`16.42 →` **`12.35` MAE**（`-4.08`，`deku_mid 10.97`，`mist_sides 7.52`）。
    - **已标注非 shader 差异**：镜头极近处前景高草在原生被 Link 站位压倒（`SI-WLD-06` 角色草地交互），Viewer 未放 Link 故镜头贴脸有高草遮挡（贡献了 `fg_ground` 大部分残差）。
  - [x] **★ `KorokForest`（3 帧）目检验收通过（`5cf086c`）**：`122257`（`14.05`）、`125149`（`10.70`）、`127821`（`12.35`）全组通过。
  - [ ] **△ F2 · `fire/` 草地燃烧 A/B（`112649` 燃烧 vs `112780` 熄灭，`dungeon102`）— 机制实证完成，火焰粒子视觉未达等价（2026-12-13）**：
    - 完成 `dungeon102`（`1000 m`, 993 tiles / 321 model folders）烘焙与 `fire-f1-1` 双帧基线（`112780` 熄灭对照 **`11.27` MAE**，`112649` 燃烧草地 **`13.99` MAE**）。
    - RenderDoc 同机位 A/B（`audit_fire_thunder_deep.json`）完整拆解草地燃烧三层机制：① **焦草**：`112780` G-Buffer `RT0` `albedo` 直接写为纯黑 `[0, 0, 0]`；② **动态火光 `LocalLight`**：火焰粒子合成前，`112649` `field_hybrid` 在火芯草地叠加 `+0.236 R, +0.074 G, +0.021 B`（边缘草地红通道提升 `9×`）；③ **半分辨率火焰粒子（`EID 11817`）**：火芯线性 HDR 跃升至 **`[3.344, 0.426, 0.113]`** 驱动橙黄 Bloom。
    - 新增 `--fire-probe` + `particles.wgsl` `F1 & 0x40` 自发光火焰分支后，`fire-f1-4`（`112649` MAE `13.64`）已点亮草地暖橙火光与 HDR 火焰粒子，**但视觉未通过**：火焰呈锐角三角形轮廓，缺少原生明黄-亮橙舌状燃烧侵蚀边缘与强 Bloom（根因：`Chemical_Fire_Grass` `custom_switches = (0, 0x8040)` 的双路噪声 UV 扭曲与 Alpha 侵蚀溶解尚未在 `particles.wgsl` 解码，见 `eft-shaders.md` Open #7 / 差异表 `SI-EFX-37`）；焦草纯黑 `RT0` 属运行时状态（`SI-WLD-06`）。
  - [ ] **△ T2 · `thunder/` 闪电 + 神庙蓝光（`176464` / `177360`，复用 `riversidehatago`）— 闪光常数实证完成，闪电本体与雷暴低空雨雾视觉未达等价（2026-12-13）**：
    - 复用 `shelter` 资产完成 `thunder-t1-1` 双帧几何对齐基线（`--freeze-animation` 无闪光态 MAE `80.23 / 74.61`）。
    - RenderDoc 实证闪电峰值定向光：`176464`（左劈）`[6.56, 9.46, 14.35]`（`14.51×`）、`177360`（右劈）`[7.53, 10.86, 16.47]`（`16.65×`），两帧共享精确蓝白电光色度 **`[0.452, 0.652, 0.989]`** 与固定 **`30.96°` 仰角**（`y = -0.5145`），`rain_ratio = 0.8`、`air_moisture = 30.0%`。
    - 新增 `--lightning-flash` / `--lightning-strike` 后，`thunder-t1-2` / `t1-3` MAE 从 `80.23 / 74.61` 降至 **`36.42 / 36.13`**（地形湿滑高光与投影方向已对齐），**但视觉未通过**：① **闪电本体**：`Lightning_1` 在当前 `particles.wgsl` 仅呈暗淡青色虚线点，缺失原生炽白-淡蓝分支闪电树与雷云亮晕（`SI-EFX-37`）；② **雷暴低空雨雾全缺**：原生贴地/山脊/神庙底部大量半透明雨雾水汽粒子未渲染（`SI-WTH-22` / `SI-WLD-06`）；③ 激活态神庙蓝光属运行时存档材质动画，夜空星空未随 `flash` 隐藏。
  - [ ] **▶ Phase 3 收尾**：`Desert` ✓ / `Shelter` ✓ / `KorokForest` ✓ 已验收；`Volcano` 完成 `volcano-v1-8`（`20.72 / 19.64 / 22.03`）；`Fire` / `Thunder` / 火山半分辨率热烟雾统一立项至 **Phase 4 粒子专题**。

### ★ Phase 4（立项）：半分辨率粒子管线与自定义粒子着色器专题
- [ ] **P4-1 · 半分辨率 `640×360` 粒子缓冲与上采样合成（`SI-EFX-38`）**：
  - 在 Bevy render graph 新增独立的 `640×360 R16G16B16A16_FLOAT` 半分辨率粒子目标，按原版 `draw_path = 7/8` 分流高填充率粒子并做双线性/深度感知上采样合成进主 HDR 过 Bloom。
  - **预期收益**：解决火山火星边缘偏硬（`EnvFireArea_Lv2` `Fast`）、火山热烟雾 `EnvFireArea_Lv2` `Fire`（`EID 9835`）覆盖与 Bloom 光晕、以及火焰/雷暴雨雾柔和过渡。
- [ ] **P4-2 · `SI-EFX-37` 自定义粒子着色器解码（`eft-shaders.md` Open #7）**：
  - 解码 `Chemical_Fire_Grass`（`custom_shader 3, F1=0x8040`, `pixel_program 205b77ad...`）的双路噪声 UV 扭曲与 Alpha 侵蚀溶解，补齐明黄-亮橙舌状火焰；
  - 解码 `Lightning_1..6`（`pixel_program 48422263...`）与 `SkyLightning` 的分支闪电树与雷云亮晕；
  - 解码雷暴低空雨雾（`thunder/176464` 黄圈贴地水雾 / `FieldHaze` 激活条件 `SI-WTH-22`）。

## 仓库渲染器 vs. Wii U 原版已知架构差异清单

以下为本仓库渲染器与 Wii U 原版（`v208`）在**架构层面明确不同、短期不强行重写**的项目（对拍目检时须直接注明，不与 shader bug 混淆）：

| 编号 / 模块 | Wii U 原版管线 | 仓库渲染器当前实现 | 视觉表现与影响 |
| --- | --- | --- | --- |
| **`SI-LGT-05` · 物体阴影管线** | 所有不透明物体与地形共用同一 Deferred G-Buffer，阴影先写入半分辨率 `640×360` `Shadow` 缓冲并做滤波柔化后再进 `field_hybrid` | 仅地形走 Deferred `640×360` `Shadow` 缓冲；`ObjectMaterial` 走 Bevy Forward Pass 直接采样 2048² 级联阴影贴图 | `2–4 m` 极近距离物体自阴影（如驿站门帘 `194151`）边缘比原版更硬；改为全延迟物体管线改动极大，暂保留并在文档标明 |
| **`SI-LGT-20` · 地形 Clipmap / 法线柔化** | 硬件各向异性 + 逐环 `tera_material`/`tera_normal` clipmap 混合与法线平滑 | 烘焙多级地形 tile + `NORMAL_NEAR = 1.0` 采样 | 极浅掠射逆光下（如 `211667` 门外泥地、Hillside `118 m` 崖面）法线凹凸比原版锐利、掠射高光略散 |
| **`SI-SKY-11` / 云与天气历史状态** | 连续运行态：`wiiu-cloud-state` 实时云团位置、云影相位、`rain_ratio` 渐变过渡（如 `205282 = 0.725`）、雨后 Bloom 历史 | 单帧快照：默认云团与云影偏移、离散天气档位（`bluesky`/`rain`/`heavyrain` 等） | 晴空云量分布、山脚云影位置、雨天过渡态雾浓淡与原版单帧快照可能不同（如 `56238`/`79606`/`194151`/`205282`） |
| **`SI-VOL-03` · 室内体积遮罩 (`uking_inner_material`)** | `InsideMat__Mt_Inside` 等网格写入室内遮罩通道驱动 `hemi_inner` / 室内雾隔离 | `bake` 已过滤 `uking_inner_material = 1` 避免封死门窗，但尚未实现独立室内遮罩 pass | 半室内极暗角落的 `hemi_inner` / 室内雾与原版仍有轻微差异 |
| **`SI-WLD-06` · 运行时动态对象与随机粒子** | 含 Link、动态 NPC/动物/敌人、随机飘散的 `FieldHaze_Plus`/火山烟雾粒子、远距超烘焙半径山体 | 静态场景烘焙（`--radius 1200–1500 m`），默认不含 Link 与随机风吹粒子 | 抓帧边缘超半径远山（如 `50622` 极右山脊）、火山夜峰烟雾暖晕（`35432 E9835`）、雷暴贴地雨雾粒子（`176464`）、焦草与神庙激活态蓝光与原版存在内容差异 |
| **`SI-EFX-37` · 火焰与闪电自定义粒子着色器** | `Chemical_Fire_Grass`（`custom_shader 3, F1=0x8040`）用双路噪声 UV 扭曲 + Alpha 侵蚀溶解输出 `[3.34, 0.43, 0.11]` HDR 舌状火焰；`Lightning_1..6` 绘制炽白-淡蓝分支闪电树与雷云亮晕 | `particles.wgsl` 仅补齐 `F1 & 0x240` 跳过漫反射光分支，未解码 `0x8040` 侵蚀溶解与闪电束着色/混合路径 | `--fire-probe` 火焰呈锐角三角形轮廓、`--lightning-strike` 仅呈暗淡青色虚线点，`fire/112649` 与 `thunder/176464/177360` 视觉未通过等价验收（归入 Phase 4） |
| **`SI-EFX-38` · 半分辨率 `640×360` 粒子缓冲与上采样合成** | `draw_path = 7/8` 高填充率粒子（火焰 `EID 11817`、火山烟雾/火星 `EID 9835`、雷暴雨雾）先画进 `640×360` 半分辨率 HDR 缓冲再双线性上采样合成过 Bloom | 全分辨率 `1280×720` 直画所有粒子，无独立半分辨率粒子缓冲与合成 pass | 火山火星边缘偏硬、火山热烟雾 `EnvFireArea_Lv2 Fire` 暖红柔晕弱于原版 `35432`（`rock_peak` 仍差 ~18 R；归入 Phase 4） |
