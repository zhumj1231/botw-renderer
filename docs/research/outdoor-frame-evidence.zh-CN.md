# 《旷野之息》户外渲染的抓帧与实现附录

[回到算法正文](reading-an-outdoor-frame.zh-CN.md)

这里保留原版抓帧的附件、数值和对照步骤，以及 Bevy 独立渲染器的实验记录。正文以数据流和可移植算法为主。

主要证据来自 **Wii U 日版 v208，Cemu 1.26.2f Vulkan，关闭图形包**。事件号仅在对应抓帧内有效。本文标出了独立渲染器的结果。Switch 上的实现与性能需要对应平台的证据。 [复验机位和抓帧信息](wiiu-paired-tarrey-3830.md)

## 0. 一帧怎样从三角形变成画面

~~~mermaid
flowchart LR
    G["Opaque geometry<br/>G-buffer + camera depth"] --> X["Half-resolution Expand<br/>Sun visibility, AO"]
    S["Cascaded shadow maps"] --> X
    X --> P["Half-resolution Pre-Shading<br/>Lighting, fog, transmittance, upsampling guides"]
    G --> C["Full-resolution material composition<br/>Scene HDR"]
    P --> C
    C --> T["Effects and display mapping"]
~~~

图按主要数据依赖组织，抓帧里还有 material classification、environment cubemap 更新、transparent materials 和 effects 等分支。以地形为例，geometry pass 先写入 **G-buffer**，Pre-Shading 准备 half-resolution lighting，最后在 full-resolution material composition 中执行 depth- and normal-guided upsampling，再写入 HDR。Depth 和 normal 提供采样权重，降低物体边缘跨到另一侧取错光照的概率。

### 原版抓帧的 Render Target 索引

**RT0、RT1 等表示当前 draw call 的 color attachment slot。** 同一帧里，G-buffer 的 RT0 保存 material class，Pre-Shading 的 RT0 保存 transmittance 等数据。同一个 pass 在相同配置下可以跨帧复用布局。整帧经过的 pass、使用的附件及其 mip 或 array slice 要按抓帧核对。槽位可以跳号，RT5 的存在本身无法说明这笔绘制用了六个 color attachments。depth attachment 单独列。另需区分绑定与写入，一个 draw call 可以用绑定的 depth attachment 做 depth test，同时关闭 depth writes。 [Vulkan color attachment slot 与 depth attachment](https://docs.vulkan.org/refpages/latest/refpages/source/VkSubpassDescription.html)

#### 帧 3830 | 泰瑞镇晴天 17:40

下面列出正文所用的主要阶段和现有回放记录能确认的附件。「槽号待核」表示已经定位附件或用途，仍需用原始 RDC 核对 color attachment slot 与同一事件的其他绑定。尺寸列会区分 active viewport 和有 padding 的附件分配尺寸。

| 阶段 | RenderDoc 事件 | Color attachment slot 或 depth attachment | 格式与尺寸 | 内容 |
| --- | --- | --- | --- | --- |
| Sky LUT | E205 | 资源 11528，槽号待核 | 256×256 | E5760 的天空绘制读取该表 |
| Opaque G-buffer | E1822、地形 E5681 | RT0 | `R8G8_UNORM`，1280×720 | R 是 material class，G 是第二个 8-bit material field |
| Opaque G-buffer | 同上 | RT1 | `R8G8B8A8_SRGB`，1280×720 | RGB 是 albedo，A 是额外 material data |
| Opaque G-buffer | 同上 | RT3 | `R8G8B8A8_UNORM`，1280×720 | RGB 是编码后的 view-space normal，A 打包 gloss 和 flags |
| Opaque geometry | 同上 | Camera depth | `D32`，1280×720 | camera depth，用于重建 view-space position |
| Half-resolution material classification | E5774 | material classification 的 depth attachment | `D16`，640×360 | 为 half-resolution 材质 pass 生成类别筛选 |
| Cascaded shadow maps (CSMs) | E6041、E6873、E8155 | shadow map array 的三层视图 | `D16`，每层 active viewport 720×720 | 每层对应一个 cascade |
| Field Expand | E9949 | `Expand`，资源 12397，槽号待核 | `RGBA8_UNORM`，active viewport 640×360 | R 是 sun visibility，B 是 AO。同一事件的material classification 对应的 depth resource是 12332（`D16`） |
| Projected fog mask | E10797–E10819 | 资源 12571，槽号待核 | `R16F`，绘制区域 160×90，分配 192×96 | E13751 复制出供 fog geometry 读取的 mask |
| LightAnalyzer reduction | E10839、E10850、E10864、E10874、E10888、E10903 | multi-stage reduction 目标，槽号待核 | `R16F`，active viewport 从 64×45 到 2×2 | 最后一级资源 12699 被 E10918 读取 |
| LightAnalyzer 表 | E10918 | `gsys_user4`，资源 12404，槽号待核 | `R11G11B10F`，12×1 | E11011 的 vertex shader 读取这张 analyzer table |
| Terrain Pre-Shading | E11011 | RT0 `Shadow`，资源 12784 | `RGBA8_UNORM`，active viewport 640×360 | B 是 fog transmittance |
| Terrain Pre-Shading | E11011 | RT1 `Fog`，资源 12787 | `R11G11B10F`，active viewport 640×360 | RGB 是线性 fog inscattering |
| Pre-Shading 的其余输出 | E11011–E11023 | Diffuse、Specular、Upscale guide，槽号待核 | active viewport 640×360。前两个是同一 `R11G11B10F` 纹理的两层，guide 为 `R8` | 分别用于 diffuse lighting、specular lighting 和 upsampling |
| Full-resolution material classification | E12831 | 另一份 material classification 的 depth attachment | `D16`，1280×720 | 为 full-resolution 合成准备类别筛选 |
| Material composition | E12855–E12894 | scene HDR，槽号待核 | `R11G11B10F`，1280×720 | 合成后的 linear scene color |
| Projected fog geometry and compositing | E13765、E13778 | 先写资源 20013，再由后续 compositing写 scene HDR，槽号待核 | fog geometry 的 render target为 `RGBA16F`，分配 640×368。scene HDR 为 1280×720 | fog render target 经 E13769 复制，再由 E13778 合入场景 |
| Display mapping | E14248 | display mapping 输出，槽号待核 | `R10G10B10A2` | 读取 scene HDR 和 320×180 的 HDR 输入后写入 10-bit 颜色 |

[几何、分类和合成回放记录](wiiu-deferred-shading.md#hateno-terrain-buffer-diagnostic) · [地形 G-buffer 读回](wiiu-field-shading.md#live-terrain-material-sample-in-frame-3830) · [Expand](wiiu-deferred-shading.md#clear-day-terrain-expand-at-eid-9949) · [Pre-Shading 格式与 display mapping](wiiu-deferred-shading.md#clear-day-atmosphere-in-frame-3830) · [LightAnalyzer](wiiu-character-shading.md#clear-day-lightanalyzer-readback-in-frame-3830) · [projected fog](wiiu-paired-tarrey-3830.md#e13765-effect-geometry-and-mask)

这里的 R 和 G 是同一像素的两个数据通道，各存一个 0～255 的无符号字节。shader 按 UNORM 读取时会除以 255，所以 terrain 的类别码 4 读出来是 `4/255`。G 要沿具体绘制看。例如帧 4188 的石子绘制 E5132，把 pixel shader constant buffer 中 vector 1 的 `.z` 写入 G，抓帧读值为 `96/255`。 [石子绘制的附件与读回](wiiu-fixed-camera-baselines.md#tarrey-drawstone-asset-and-vertex-height-validation)

#### 对照帧 | 逐帧定位正文使用的附件

下表按帧给出已在研究记录或配套回放脚本中定位的关键附件。表中的「—」表示该帧对应的检查点待查。Field Expand 与 terrain Pre-Shading 的下列检查点使用 640×360 的 active viewport。Display mapping 一列记录的是 **HDR 作为输入**时的检查事件。

| 原版帧 | Field Expand，RT5 的 R / B | Terrain Pre-Shading，RT0 Shadow / RT1 Fog / RT2 Diffuse | Display mapping 的 HDR 输入 | 其他已定位的附件 |
| --- | --- | --- | --- | --- |
| 4188 泰瑞镇晴昼 | E10327 | E11389 | E13867 | E4621 写 `D32` camera depth。E11296 写 LightAnalyzer `R11G11B10F`，槽号待核 |
| 12902 泰瑞镇晴夜 | E8677 | E9763 | E12258 | E9670 写 LightAnalyzer `R11G11B10F`，槽号待核 |
| 78333 山坡晴天 | E11585 | E12655 | E16458 | — |
| 85916 同机位雨天 | E9273 | E10343 | E14200 | — |
| 133790 雪坡夜间 | E11007 | E11964 | E14172 | — |
| 142924 同机位雪坡白天 | E10404 | E11337 | E13537 | E13225 的 `VolumeMaskFog01` 写 half-resolution `RGBA16F` 特效目标，E13238 才合入 full-resolution scene HDR。两处槽号待核 |
| 46236 雨中 | — | E10972 的 RT0 Shadow.G | — | active viewport 内的地表 wetness |
| 53396 雨后 | — | E11905 的 RT0 Shadow.G | — | 同机位的地表 wetness |
| 123839 另一机位的雪夜 | — | — | — | E10370 的飘雪写 1280×720 的 `R11G11B10F` scene color（资源 32641，槽号待核），以 `D32` camera depth 做 depth test，关闭 depth writes |

[固定机位与抓帧编号](wiiu-fixed-camera-baselines.md) · [Expand 和 Pre-Shading 的输出槽读取](../../tools/research/validate_day_night_stages.py) · [雨中与雨后](weather.md#live-rain-and-post-rain-comparison) · [雪坡 volumetric fog](wiiu-fixed-camera-baselines.md) · [飘雪附件与深度状态](eft-shaders.md#live-snowfall-in-frame-123839)

补完整表时，在 RenderDoc 选中对应事件，打开 **Pipeline State → Framebuffer**，记录每个 color attachment slot 的绑定、格式、mip 和 array slice，再记录 depth attachment 及写入状态。要区分「绑定到这个槽」和「这笔绘制实际改了像素」，可以用 **Pixel History** 或对比事件前后的附件。

## 1. Real-Time Shadows | 三个 cascades 可以采用不同的 projection

Shadow map 记录从光源看到的最近 occluder depth。着色时把 shadow receiver 投影到 shadow map，比较双方深度，再对邻域采样进行过滤。研究帧里有三张 active viewport 为 **720×720** 的 D16 shadow map。从 receiver shader 读出矩阵第四行，可以看到近层的 homogeneous coordinate w 是常数，另外两层随位置变化。后两层使用 light-space perspective warping。

把抓帧矩阵同时接到独立渲染器的投射和接收两侧，可以固定投影变量。夜间仍有一片阴影不同。原版 E5599 的前后 depth comparison 确认，这是一笔 character shadow caster 的 draw call。在 3,109 个满足筛选条件的严重差异样本里，**942 个**的中心投影采样在这一笔后由可见变为遮挡。按宽三个 texels 的方形邻域 筛掉这笔绘制可能影响的样本后，平均绝对误差从 **23.35 降到 11.15 个 8-bit 码值**。这个筛选是一种误差归因，实际阴影过滤有自己的采样位置。 [shadow projection 和 character caster 的复验](wiiu-deferred-shading.md#fixed-camera-projection-and-caster-check)

### Bevy 对照入口

`--native-shadow-projection` 从当前 camera 和 directional light 构建三个 projections，`--shadow-fixture` 则使用已有抓帧导出的 matrices 和 splits。做原版 A/B 时先确认 caster 和 receiver 使用同一个 projection，再比较选定接收点的 shadow-map depth 与 `Expand.R`。这里的 fixture 指原版 matrices 对照。正文的 [Synthetic fixture](reading-an-outdoor-frame.zh-CN.md#synthetic-fixture--一块地面一块遮挡板) 只需要本地 Python。 [独立版 native projection 开关](wiiu-deferred-shading.md#live-perspective-middle-and-far-cascades) · [RenderDoc 矩阵注入核查](wiiu-deferred-shading.md#fixed-camera-projection-and-caster-check)

## 2. Screen-Space Ambient Occlusion (SSAO) | 先问深度是谁写的

AO 用邻近几何估算 ambient light 被挡住多少。以原版帧 4188 为例，在 RenderDoc 选中 Field Expand 的 **E10327**，查看 **color attachment slot 5 (RT5)→ `Expand` → B channel**。这是 half-resolution RGBA8 附件。用来对照的独立渲染器在自己的 Expand pass 把同名附件绑定到 **RT0**。用两边抓帧各自的 depth 重算，日夜代表样本与各自的 GPU 输出都相差至多 **1 个 8-bit 码值**。同一套计算读到不同的 depth，可以产生明显不同的contact shadow。 [原版与独立版的附件读取](../../tools/research/validate_cross_card_ao.py)

这里挡住视线的是一张 **grass card**，也就是一个带草丛纹理的 quadrilateral（quad），由四个顶点组成两个三角形。纹理的 alpha 描出草叶轮廓。Alpha test 丢掉透明空隙，留下的 fragment 才能写入深度。

帧 4188 的原版绘制 **E4621** 在 full-resolution 像素 **(492, 442)** 写入了场景 **`D32` depth attachment**。把缓冲值换算成 view-space depth，原版是 **19.44 m**，独立渲染器是 **20.93 m**。保留原版几何和纹理，把 alpha test 前的 **+0.2** bias 置零后，E4621 在该点没有写入。后续 AO 读到 **20.89 m**，half-resolution 接收点 **(239, 222)** 的 `Expand.B` 由 **0 变为 255**。

再到独立渲染器做反向实验。加上 0.2，甚至完全放行 alpha test 后，目标点仍为 20.93 m。把两边的顶点投影到屏幕后，确认在 alpha test 之前，原版已有六个三角形覆盖 pixel center，独立版的 grass card 几何没有覆盖该点。排查时先问三角形是否盖住像素，再问 fragment 是否通过 alpha test。 [AO 深度来源](wiiu-deferred-shading.md#ssao-depth-source-isolation) · [alpha test 对照](wiiu-deferred-shading.md#native-tuft-alpha-bias-ab) · [triangle coverage 对照](wiiu-deferred-shading.md#projected-card-coverage-at-the-ao-blocker)

继续往 CPU 追，挡住目标像素的是 `TeraFlower/DrawCross` ground cover scattering layer。它生成两套模板，每套 576 个 grass card。一套围绕单个中心按 Gaussian distribution 散布，另一套分成八簇。按原算法重算后，两套模板合计 18,432 字节和抓帧 vertex buffer 完全一致。原版可以整瓦片提交，也可以按每个 quad 的第一个顶点在 4×4 网格里的位置分桶，再按密度取各桶的前缀。目标绘制从编号 15 的桶里取了 64 个 quad。 [DrawCross 模板生成与验证](wiiu-deferred-shading.md#jp-v208-cpu-cross-card-templates)

独立渲染器用自己的 terrain height 和 normal 重算了 quad 顶点。重建 mip chain 时，中心深度从 **20.928 m** 变为 **19.442 m**，周围却遮得偏多。换上原版纹理的九级 mip chain 后，13×13 区域的 depth mean absolute error (MAE) 从 **0.279 m** 降到 **0.151 m**，中心仍有差异。读 AO 还要核对 material classification，因为 `Expand.B` 对未分类区域也可能写出 **0**。实验使用抓帧里的瓦片参数，地形摘要与瓦片选择仍需继续核对。 [可重跑的 Vulkan 对照](wiiu-deferred-shading.md#independent-drawcross-camera-depth-ab)

把 depth attachment 和 G-buffer 交给同一笔绘制后，接收点周围的 169 个 half-resolution 样本均恢复为第 4 类。相对原版，`Expand.B` 的平均绝对误差从未绘制 grass card 时的 **3.178** 降到 **2.071** 个 8 位码值。接收点本身仍是 **255**，原版为 **0**。Pixel Debug 显示，两边对照的 grass card 都采样 mip 2，因 UV 的 V 分量偏移，alpha 加上 0.2 分别得到 **0.5219** 和 **0.4972**，刚好跨过 **0.5** alpha cutoff。这个局部差异保留作后续复现用例。

## 3. Indirect Lighting | 把六张面分到不同帧

Environment cubemap 相当于从一个中心看向六个方向，较粗的 mip levels 让环境颜色更加平滑。Terrain composition 读取的 cubemap 是 **64×64，六面、四个 mip levels**。连续抓帧显示地形读取的资源每帧发布两个面，另一路几何捕获观测到每帧写一面。地形滤波写入使用 **0.2 × 本次采样 + 0.8 × 目的值**，较小临时目标怎样初始化仍在追。

LightAnalyzer 是另一条 multi-stage reduction 的数据流，负责为后续着色提供参数。独立渲染器在离线对比时，因默认 cubemap 反馈与 20/80 temporal blending 会随异步启动帧数漂移（雪夜连续两帧曾相差 0.85 个 8-bit 码值），新增 opt-in 确定性门控（`BOTW_DETERMINISTIC_CAPTURE=1`）后已把连续 A/A 漂移压至 **0.00000 MAE**。世界范围的 probe 布局仍未知。 [cubemap 更新](wiiu-deferred-shading.md#live-face-refresh-across-consecutive-wii-u-frames) · [滤波目标](wiiu-deferred-shading.md#live-filter-targets-and-terrain-binding) · [LightAnalyzer](wiiu-character-shading.md#clear-day-lightanalyzer-readback-in-frame-3830)

## 4. Atmosphere and Day–Night Cycle | 先看 HDR，再看屏幕颜色

可以先用 **fog inscattering + transmittance × surface lighting** 理解一个地形像素。fog inscattering 表示沿视线加入的光，transmittance 决定表面信号保留多少。泰瑞镇日夜同机位帧中，约 **14 m** 处的transmittance 的码值从 215 变到 237，约 **210 m** 处从 149 变到 131，都是 8-bit 码值。

两帧的 display mapping shader 和已核对的 display mapping constants 一致。进入 display mapping pass 的 HDR 已变化，所以要先查前面的光照与雾。独立渲染器已跑通由实时 particle simulation 驱动的 fog mask 与 HDR compositing。在雪地白天帧 `142924` 中，进一步确认原生 `VolumeMaskFog01`（E13225）的 fog color 遵循 `VolumeMaskColorNoUse` 回退 `BgDifColor` 并乘以 row-0 气候特征色 `F`，修正该色度并配对开启 `YFog=rgba-range` 与forward shading 的 `mip 1` 后，雪地白天 4-code 一致率升至 **57.17%**（右崖误差降至 **0.915** 个 8-bit 码值）。原版浓度与启停条件仍待完整验证。 [日夜原版读回](wiiu-deferred-shading.md#fixed-camera-clear-day-and-night-in-tarrey-town) · [实时雾对照](wiiu-deferred-shading.md#live-haze-intensity-and-mask-after-the-daynight-comparison) · [volumetric fog 调色板](light-shafts.md#the-palette-colour-volumemaskcolor-volumemaskintencity)

### 雪地 Sky Rendering | Cloud dome 如何影响 indirect lighting

在雪夜帧 `133790` 和另一机位的雪景帧 `123839`，原版 cloud dome 的 draw matrices显示它以 world origin 为中心。独立渲染器原先把 cloud dome 放在相机周围。站在离原点约 4.6 km 的海布拉向上看，原版会采到 cloud dome 侧面，旧实现却采到穹顶。这个差异压暗了独立版 environment cubemap 的 `+Y` 面，进一步影响了雪坡的 indirect lighting。改回 world origin 后，在保留 cubemap 云层的 RTX 4080 Vulkan 固定机位 A/B 中，雪夜 `133790` 的环境画面 RGB8 MAE 从 **3.955 降到 3.152**，误差在 4 个码值以内的比例从 **56.33% 升到 72.57%**。雪地白天 `142924` 的 MAE 从 **4.610 降到 4.599**。 [cloud dome 矩阵与天空实验](wiiu-sky-resources.md) · [12 月 9 日交接记录](../../HANDOFF.md)

另一处修正在 sky LUT。雪夜原版 E145 的 `cEffectiveBelowHorizon` 为 0。地平线以下的行保留 alpha 为 0，scattering LUT 的采样坐标 clamp 在 horizon。单独开启这项修正时，雪地白天的独立版输出与修正前逐字节一致，雪夜整体偏蓝也基本没变，因而可排除这项查表差异是该偏色的主因。交接记录将这组固定机位的雪地昼夜标为**通过目视评审**。雪夜仍有小幅偏蓝和右侧山脊的 `FieldHaze_Plus` 局部差异。 [原版 Sky LUT 读回](wiiu-sky-resources.md) · [雪地验收与剩余差异](../../HANDOFF.md)

### 泰瑞镇 Fog and Lighting | 分开检查 material shading 和 fog compositing

volumetric fog 的颜色取决于调色板。如果 `VolumeMaskColorNoUse` 打开，读取原版调色板时以 `BgDifColor` 的 RGB 作为 fog color 来源。独立版接上了这条回退，并在 post-processing 中把所选颜色乘以气候特征色 `F`。fog color 选取和雾强度需要分别对照。 [原版调色板与抓帧常量](light-shafts.md#the-palette-colour-volumemaskcolor-volumemaskintencity)

泰瑞镇白天 `4188` 的对照发现，一批在原版走 class 4 deferred shading 的表面，在独立版走的是 forward `object_material`。把 `4188` 的 ad hoc fog 参数和黑色远景 ambient light 作为对照输入接到这条路径后，这批表面在 **120～250 m** 的 opaque pass linear HDR MAE 从 **0.0804 降到 0.0418**，在 **250～1,000 m** 从 **0.0746 降到 0.0363**。这些是用 `4188` 的输入做的局部 A/B，通用场景里的雾和远景 ambient light 仍需验证。 [泰瑞镇分阶段对照](../../HANDOFF.md)

进入后续 compositing才看到白天还有一层差异。原版悬崖采样点的 `VolumeMaskFog01` 有可测贡献，独立版在对照中为零。启用实时雾、按记录预热遮罩，并配合 object fog 和 ambient light 对齐后，白天 `4188` 和夜间 `12902` 的环境画面 RGB8 MAE 分别达到 **8.016** 和 **5.592**。这两个数字来自组合对照。白天仍需核对雾强度和opaque pass 的 HDR 亮度，夜间要继续拆分窗户的 emissive term、灯和道路附近的局部光照。 [组合对照和待查区域](../../HANDOFF.md)

## 5. Weather Rendering | 分别追踪 surface wetness 和 particles

雨中和雨后抓帧显示，terrain Pre-Shading 的 **color attachment slot 0 (RT0)** 绑定 half-resolution RGBA8 附件 `Shadow`，其 **G channel** 存 wetness。雨中是帧 46236 的 E10972，雨后是帧 53396 的 E11905。约 **80 m** 处的一点从 **184 降到 0**。Full-resolution shading 随后调整 terrain 和 foliage 的 gloss，并在 wetness 升高时加入 normal perturbation。想解释雨天路面为什么更亮，可以继续追这个通道如何影响 specular highlights。两张实帧的光照和雾也有变化，surface wetness 对 HDR 的单独贡献要固定其余输入再测。 [Pre-Shading 输出槽与 wetness](weather.md#111-result-of-the-differential-run-fact)

雪地材质混合来自瓦片数据。飘雪使用 additive blending 写入 HDR，启用 depth test，关闭 depth writes。两条链可以分别验证。 [雨中与雨后](weather.md#live-rain-and-post-rain-comparison) · [雪花绘制](eft-shaders.md#live-snowfall-in-frame-123839)

天气还会直接影响sun visibility。雨帧的 Expand 和 LightAnalyzer 读取相同的 **0.2** 比例。把这项原版控制接回独立渲染器后，雨天 Expand R channel 的平均误差从 **205.21 降到 1.93 个 8-bit 码值**。雪地白天帧的原版比例为 **1**，说明雪地表面和正在进行的天气状态需要分别核对。 [天气阴影实测](wiiu-fixed-camera-baselines.md#weather-shadow-scale-and-controlled-snow-readback)

白天雪坡还能看到 cloud shadows 和雾各自在哪里改变画面。同一个坡面像素在两边的 Expand 都是满日照，进入 Pre-Shading 后却只有独立渲染器把它压暗。用原版投影矩阵读出的 cloud shadow offset对齐后，81,916 个深度和 material class 相匹配的 half-resolution 样本里，日照平均误差从 **156.32 降到 2.03 个 8-bit 码值**。蓝雾则走另一条输入链。原版雪地气候的 **10 m/s** 世界风速对应 **60%** 雾湿度目标，接入这条分支后线性 fog color 平均误差从 **0.0849 降到 0.0058**。 [cloud shadows 和雾的独立对照](wiiu-fixed-camera-baselines.md#snow-day-cloud-projector-and-wind-driven-fog)

## 6. PBR and Materials | 从一个像素倒查地形混合

`MaterialCmb` 在原版抓帧中绑定为 `BC1_UNORM`。旧版独立渲染器用了 `BC1_SRGB`，对 normal slopes 和 gloss 误做了 sRGB decode。修正后，村庄白天帧的 RT3 normal 误差中位数从 **45 降到 11 个 8-bit 码值**，gloss 从 **6 降到 0 个 6-bit 码值**。白天雪景也观察到同方向的改善。 [格式与逐像素对照](wiiu-fixed-camera-baselines.md#terrain-normalgloss-input-color-space)

Terrain pixel shader 从 material map 解出两个 material ID，再读取各自的 albedo 和 `MaterialCmb`。后者的 RG 存 normal slopes，B 存 gloss。在帧 3830，E5681 写入的 **12,062 个变化像素**都属于类别 4。其中 12,059 个的 RT1.A 为 0，另三处保留了此前绘制的部分 material data。Pixel History 把三处的前一笔写入都追到了 E3529。

这三个例外给了我们一个可独立复验的检查点。按 shader 的混合权重和量化重算，三个输出字节为 **240、248、252**，与原版回放一致。同一套混合权重也参与 albedo 和 encoded normal 的混合。待验证的是原版 shader variant selection、Wii U 如何访问前序缓冲，以及同一批像素在独立渲染器中的 HDR 输出。 [带公式的地形实验](wiiu-field-shading.md#live-terrain-material-sample-in-frame-3830) · [material variant](wiiu-material-variants.md)

## 7. Effects Rendering | 用事件前后差分找到雾与粒子

已实现一条 projected fog 路径。它先写 **160×90 mask**，再用fog geometry 与 depth-guided upsampling 合进 scene HDR。固定输入的 mask 和 fog draw 能精确重现对应目标。独立渲染器也能从实时粒子和天空调色驱动这两段。

录像里的贴地 wind-driven haze、碎草叶和 rain splashes 仍待对应到具体绘制。下一步可以挑出效果出现的像素，对相邻事件做差分，再从绑定纹理和 vertex data 回查 particle emitter。 [已复验的雾](wiiu-deferred-shading.md#live-haze-intensity-and-mask-after-the-daynight-comparison) · [风带碎叶](eft-shaders.md#wind-blown-ground-haze-and-airborne-debris) · [rain splashes](eft-shaders.md#rain-impacts-on-the-ground)

## 动手读一帧

从帧 3830 的一块交叠地形开始。用 **Pixel History** 找到谁先写 albedo 和 depth。切到 E5680、E5681 读取 RT0、RT1、RT3 的原始字节，再切到 Pre-Shading 及 HDR compositing，检查这些字节怎样被消费。同一帧要看阴影或 AO，就切到 Field Expand 的 E9949，打开 `Expand`（RenderDoc 资源 12397），分别检查 R（sun visibility）和 B（AO）。这样能确定差异首先出在场景几何、输入数据、shader 运算还是显示。 [帧 3830 的 Expand 读回](wiiu-deferred-shading.md#clear-day-terrain-expand-at-eid-9949)

原始抓帧可以在本机打开。晴天昼夜、晴雨、雪地昼夜和雨中雨后都有登记的固定机位。各章也链接了记录数值和复验方法的技术笔记。 [固定机位基线](wiiu-fixed-camera-baselines.md) · [七项研究清单](wiiu-deferred-shading.md#original-wii-u-capture-checklist) · [研究索引](README.md)
