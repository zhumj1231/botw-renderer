# 《旷野之息》户外渲染的抓帧与实现附录

[回到算法正文](reading-an-outdoor-frame.zh-CN.md) · [材质实现附录 · BFRES、Frame 3830 与 Rust](material-architecture.zh-CN.md)

这里保留原版抓帧的附件、数值和对照步骤，以及 Bevy 独立渲染器的实验记录。**建议阅读顺序**：先读[算法正文](reading-an-outdoor-frame.zh-CN.md)并配合 7 个 Web 交互实验建立整帧心智模型，再回到本附录查对应 RenderDoc 事件号、公式与实测数据，最后按文末链接深入各专题的 PPC/GLSL 笔记。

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
| Field Expand | E9949 | `Expand`，资源 12397，槽号待核 | `RGBA8_UNORM`，active viewport 640×360 | R 是 sun visibility，B 是 AO。同一事件的 material classification 对应的 depth resource 是 12332（`D16`） |
| Projected fog mask | E10797–E10819 | 资源 12571，槽号待核 | `R16F`，绘制区域 160×90，分配 192×96 | E13751 复制出供 fog geometry 读取的 mask |
| LightAnalyzer reduction | E10839、E10850、E10864、E10874、E10888、E10903 | multi-stage reduction 目标，槽号待核 | `R16F`，active viewport 从 64×45 到 2×2 | 最后一级资源 12699 被 E10918 读取 |
| LightAnalyzer 表 | E10918 | `gsys_user4`，资源 12404，槽号待核 | `R11G11B10F`，12×1 | E11011 的 vertex shader 读取这张 analyzer table |
| Terrain Pre-Shading | E11011 | RT0 `Shadow`，资源 12784 | `RGBA8_UNORM`，active viewport 640×360 | B 是 fog transmittance |
| Terrain Pre-Shading | E11011 | RT1 `Fog`，资源 12787 | `R11G11B10F`，active viewport 640×360 | RGB 是线性 fog inscattering |
| Pre-Shading 的其余输出 | E11011–E11023 | Diffuse、Specular、Upscale guide，槽号待核 | active viewport 640×360。前两个是同一 `R11G11B10F` 纹理的两层，guide 为 `R8` | 分别用于 diffuse lighting、specular lighting 和 upsampling |
| Full-resolution material classification | E12831 | 另一份 material classification 的 depth attachment | `D16`，1280×720 | 为 full-resolution 合成准备类别筛选 |
| Material composition | E12855–E12894 | scene HDR，槽号待核 | `R11G11B10F`，1280×720 | 合成后的 linear scene color |
| Projected fog geometry and compositing | E13765、E13778 | 先写资源 20013，再由后续 compositing 写 scene HDR，槽号待核 | fog geometry 的 render target 为 `RGBA16F`，分配 640×368。scene HDR 为 1280×720 | fog render target 经 E13769 复制，再由 E13778 合入场景 |
| Display mapping | E14248 | display mapping 输出，槽号待核 | `R10G10B10A2` | 读取 scene HDR 和 320×180 的 HDR 输入后写入 10-bit 颜色 |

[几何、分类和合成回放记录](wiiu-deferred-shading.md#hateno-terrain-buffer-diagnostic) · [地形 G-buffer 读回](wiiu-field-shading.md#live-terrain-material-sample-in-frame-3830) · [Expand](wiiu-deferred-shading.md#clear-day-terrain-expand-at-eid-9949) · [Pre-Shading 格式与 display mapping](wiiu-deferred-shading.md#clear-day-atmosphere-in-frame-3830) · [LightAnalyzer](wiiu-character-shading.md#clear-day-lightanalyzer-readback-in-frame-3830) · [projected fog](wiiu-paired-tarrey-3830.md#e13765-effect-geometry-and-mask)

这里的 R 和 G 是同一像素的两个数据通道，各存一个 0～255 的无符号字节。shader 按 UNORM 读取时会除以 255，所以 terrain 的类别码 4 读出来是 `4/255`。G 要沿具体绘制看。例如帧 4188 的石子绘制 E5132，把 pixel shader constant buffer 中 vector 1 的 `.z` 写入 G，抓帧读值为 `96/255`。 [石子绘制的附件与读回](wiiu-fixed-camera-baselines.md#tarrey-drawstone-asset-and-vertex-height-validation)

#### 对照帧 | 逐帧定位正文使用的附件

下表按帧给出已在研究记录或配套回放脚本中定位的关键附件。表中的「—」表示该帧对应的检查点待查。Field Expand 与 terrain Pre-Shading 的下列检查点使用 640×360 的 active viewport。Display mapping 一列记录的是 **HDR 作为输入**时的检查事件。

| 原版帧 | Field Expand，RT5 的 R / B | Terrain Pre-Shading，RT0 Shadow / RT1 Fog / RT2 Diffuse | Display mapping 的 HDR 输入 | 其他已定位的附件 |
| --- | --- | --- | --- | --- |
| 4188 泰瑞镇晴昼 | E10327 | E11389 | E13867 | E4621 写 `D32` camera depth；E11296 写 LightAnalyzer `R11G11B10F`；资源 12343 为 filtered environment cubemap；`RT1=12507`、`RT3=12479` |
| 12902 泰瑞镇晴夜 | E8677 | E9763 | E12258 | E9670 写 LightAnalyzer `R11G11B10F`；E10950 路灯 `IC_Po_OrangeRamp_I_00` 绑定 `3×3×6 R8_UNORM` `ray_cube` 遮挡图 |
| 78333 山坡晴天 | E11585 | E12655 | E16458 | E3523 地形崖面 / E4315 树叶写 G-buffer（`RT1=880966`、`RT2=880967`）；E15044 deferred foliage compose；E15817 `VolumeMaskFog01` 写 `640×368 RGBA16F`（`881846`），E15830 合入 `32641` |
| 85916 同机位雨天 | E9273 | E10343 | E14200 | E13005/E13009 主相机 cloud layers（`640×368 RGBA16F`）；E13565 `VolumeMaskFog01` 绑定 `BgDifColor × F`，E13578 合入 `32641` |
| 133790 雪坡夜间 | E11007 | E11964 | E14172 | — |
| 142924 同机位雪坡白天 | E10404 | E11337 | E13537 | E13225 的 `VolumeMaskFog01` 写 half-resolution `RGBA16F` 特效目标，E13238 才合入 full-resolution scene HDR。两处槽号待核 |
| 46236 雨中 | — | E10972 的 RT0 Shadow.G | — | active viewport 内的地表 wetness |
| 53396 雨后 | — | E11905 的 RT0 Shadow.G | — | 同机位的地表 wetness |
| 123839 另一机位的雪夜 | — | — | — | E10370 的飘雪写 1280×720 的 `R11G11B10F` scene color（资源 32641，槽号待核），以 `D32` camera depth 做 depth test，关闭 depth writes |

[固定机位与抓帧编号](wiiu-fixed-camera-baselines.md) · [Expand 和 Pre-Shading 的输出槽读取](../../tools/research/validate_day_night_stages.py) · [雨中与雨后](weather.md#live-rain-and-post-rain-comparison) · [雪坡 volumetric fog](wiiu-deferred-shading.md#live-haze-intensity-and-mask-after-the-daynight-comparison) · [飘雪附件与深度状态](eft-shaders.md#live-snowfall-in-frame-123839)

补完整表时，在 RenderDoc 选中对应事件，打开 **Pipeline State → Framebuffer**，记录每个 color attachment slot 的绑定、格式、mip 和 array slice，再记录 depth attachment 及写入状态。要区分「绑定到这个槽」和「这笔绘制实际改了像素」，可以用 **Pixel History** 或对比事件前后的附件。

## 1. Real-Time Shadows | 三个 cascades 可以采用不同的 projection

Shadow map 记录从光源看到的最近 occluder depth。着色时把 shadow receiver 投影到 shadow map，比较双方深度，再对邻域采样进行过滤。研究帧里有三张 active viewport 为 **720×720** 的 D16 shadow map。从 receiver shader 读出矩阵第四行，可以看到近层的 homogeneous coordinate w 是常数，另外两层随位置变化。后两层使用 light-space perspective warping。

把抓帧矩阵同时接到独立渲染器的投射和接收两侧，可以固定投影变量。夜间仍有一片阴影不同。原版 E5599 的前后 depth comparison 确认，这是一笔 character shadow caster 的 draw call。在 3,109 个满足筛选条件的严重差异样本里，**942 个**的中心投影采样在这一笔后由可见变为遮挡。按宽三个 texels 的方形邻域筛掉这笔绘制可能影响的样本后，平均绝对误差从 **23.35 降到 11.15 个 8-bit 码值**。这个筛选是一种误差归因，实际阴影过滤有自己的采样位置。 [shadow projection 和 character caster 的复验](wiiu-deferred-shading.md#fixed-camera-projection-and-caster-check)

### Bevy 对照入口

`--native-shadow-projection` 从当前 camera 和 directional light 构建三个 projections，`--shadow-fixture` 则使用已有抓帧导出的 matrices 和 splits。做原版 A/B 时先确认 caster 和 receiver 使用同一个 projection，再比较选定接收点的 shadow-map depth 与 `Expand.R`。这里的 fixture 指原版 matrices 对照。下文的 [Synthetic fixture](#synthetic-fixture--一块地面一块遮挡板) 只需要本地 Python。 [独立版 native projection 开关](wiiu-deferred-shading.md#live-perspective-middle-and-far-cascades) · [RenderDoc 矩阵注入核查](wiiu-deferred-shading.md#fixed-camera-projection-and-caster-check)

### Real-Time Shadows Algorithm

从一个地表像素开始。从 camera depth 重建位置，按 view-space depth 找到对应的 cascade，再比较它和 shadow caster 在光空间里的深度。近处主要靠实时 shadow maps，远处过渡到 baked shadow。最终输出 **sun visibility**，0 表示完全遮挡，1 表示完全可见。以下公式描述 Wii U JP v208 的 **terrain receiver**。Foliage 和 opaque characters 共用一部分投影输入，各自使用不同的 receiver bias 与过滤规则。 [原版地形 shadow receiver](wiiu-field-shading.md#ps-128-shadows-and-ssao--expand) · [其他 receiver 路径](wiiu-character-shading.md#expand-visibility-for-foliage-and-opaque-characters)

#### Cascade splits | 相机这一帧实际使用的范围

令 `viewDepth = -P_view.z`，单位为米。使用运行时提供的近端边界 `s0`、中间边界 `s1` 和最远范围 `R`。户外样本有三张 shadow maps，采样时以两个严格大于比较选层。等于边界时仍使用较近一层。

~~~text
s0 = presetFirstSplit + nearOffset
s1 = lerp(s0, targetFar, splitRatio)
R  = currentFar
cascadeIndex = int(viewDepth > s0) + int(viewDepth > s1)
~~~

对原版主视图更新代码的静态分析显示 `currentFar` 取当帧 `targetFar`。一般更新代码还包含受 flag 和历史容量控制的平滑分支。已追到的户外 preset 中，`presetFirstSplit = 2 m`，`splitRatio = 0.15`，基础 far range 依 scene mode 可取 120、300、50 或 220 m。这里的 preset 和运行时输入都参与计算。以已读回的泰瑞镇晴天样本为例，三个上界约为 **7.79、24.62、120 m**。 [原版运行时范围](wiiu-field-shading.md#main-view-range-selection-in-jp-v208) · [晴天样本的分界和 shadow map 尺寸](wiiu-deferred-shading.md#clear-day-terrain-expand-at-eid-9949)

#### Shadow projections | Caster 和 receiver 共用同一组变换

把主光的传播方向 `L` 转到 camera view space，令相机朝向 `F = (0,0,-1)`。构造 light-space basis `X = normalize(L × F)`、`Z = -normalize(L)`、`Y = Z × X`。对于深度范围 `[a,b]`，用 camera frustum 在 `a` 和 `b` 处的八个顶点拟合 crop。设 `t = tan(fovY/2)`，每个深度 `d` 处顶点为 `(±d·t·aspect, ±d·t, -d)`，再和三条 basis axis 点乘得到 light-space 坐标。 [Near cascade 的投影复验](wiiu-deferred-shading.md#live-orthographic-near-cascade)

- **Near cascade** 使用 `[cameraNear, s0 + 0.5 m]` 拟合 orthographic crop。把 light-space X 的最小值至最大值映射到 U 的 0 至 1。light-space Y 和 Z 则朝相反方向映射到 V 和 forward depth。
- **Middle 和 far cascades** 使用 light-space perspective shadow maps (LiSPSM)。已验证的重建参数取 `[max(cameraNear,s0-1 m), s1+1 m]` 和 `[max(cameraNear,s1-2 m), R]`。把该区间的八个 light-space 顶点先做 warp，再按各轴的 warped bounds，把 `(x/w, 1/w, (zLight-z0)/w)` 的最小值至最大值分别映射到 1 至 0，得到 U、V、forward depth。 [Outer cascades 的投影复验](wiiu-deferred-shading.md#live-perspective-middle-and-far-cascades) · [LiSPSM 原论文](https://www.cg.tuwien.ac.at/research/publications/2004/Wimmer-2004-LSPM/)

~~~text
Fy = dot(F, Y)
Fz = dot(F, Z)
z0 = (a - Fy*yLo) / Fz
effectiveFar = min(b, a + Fy*(yHi-yLo))
warpNear = (a + sqrt(a*effectiveFar)) / Fy
w = y + warpNear - yLo
~~~

其中 `yLo`、`yHi` 是该区间的八个顶点在 light space 的 Y bounds。拟合后，caster 绘制与 receiver 采样都用同一个 homogeneous transform。若采样坐标写作 `(u,v,d,w)`，最终值为 `(u/w,v/w,d/w)`。对 Y-up、0 至 1 depth 的 reverse-Z raster clip space，可用 `(2u-w,w-2v,w-d,w)` 绘制 caster，与采样坐标保持一致。

已有六张原版帧的 18 个 cascades 用这组投影重建验证，测试点的 UV/forward depth 最大误差为 **2.68×10⁻⁵**。近似平行或垂直的主光会让 basis 或 support-plane 求解病态，独立实现采用 orthographic fallback。在其他运行时场景里，原版选择的 caster bounds、crop margins、量化条件和退化处理仍缺验证。 [矩阵乘法与 CPU crop 记录](wiiu-deferred-shading.md#cpu-composition-crop-and-perspective-parameters) · [固定机位 caster 和 receiver 验证](wiiu-deferred-shading.md#fixed-camera-projection-and-caster-check)

#### Receiver bias 和 percentage-closer filtering (PCF)

用 half-resolution depth 的中心、右邻和下邻重建视空间位置。令 `G` 为右邻与下邻相对中心的向量叉积归一化所得的 geometric normal，`N` 为解码后的 surface normal。此处 `D` 为传入 shader 的主光传播向量到 view space 的表示，已乘入 main-light blend ratio。原版 terrain 路径用下面的量偏移接收点，`normalFlag` 是 packed normal flags 的最低位。cascade selection 和远景衰减继续使用偏移前的 `viewDepth`。 [原版 receiver offset](wiiu-deferred-shading.md#night-shadow-inputs)

~~~text
M = normalize(1.5*N - G)
d = dot(M, D)
k = normalFlag * sat(-dot(N,D)) * 0.0791 * (1 + 0.25*viewDepth*tan(fovY/2))
Pbiased = P + k * (1 - d*d) * (M - d*D)
~~~

1. 投影 `Pbiased`，得到 `uv` 和 forward depth。对第 `i` 层使用 `sat(projectedDepth - 0.002 - 0.0005*i)` 作为 comparison depth。用 reverse-Z 存储时要等价转换比较方向和 bias。
2. 在 `uv` 周围做四次 comparison sampling，偏移为 `(±0.5/W, ±0.5/H)` 的四种组合。`W,H` 指该层 shadow map 对应的采样尺寸。每次得到的是可见度，取四次的算术平均 `C`。
3. 若 `i > 0` 且 `C < 1`，用同一个 `Pbiased` 和上一层自己的 transform 与 depth bias，在上一层投影中心再取一次 comparison sample，将它与 `C` 相乘。全可见时可以跳过这次采样。

[原版四个 PCF taps 与上一层采样](wiiu-field-shading.md#ps-128-shadows-and-ssao--expand) · [PCF 通用原理](https://learn.microsoft.com/en-us/windows/win32/dxtecharts/cascaded-shadow-maps)

#### Baked shadow blend

远景输入是一张按世界 XZ 坐标采样的 RGB irradiance map。把 RGB 与 effective time-of-day weights 做点乘，再取四次方得到 `baked`。例如 12:30 的权重是 `(0,1,0)`，16:00 是 `(0,0.5,0.5)`。权重按 effective clock hour `h ∈ [0,24)` 求值。 [原版 irradiance map 与昼夜混合权重](wiiu-field-shading.md#far-shadow-weights-by-time-of-day)

| Effective clock hour `h` | Clock weights |
| --- | --- |
| `5.5 ≤ h < 19.5` | 以 `center=12.5, width=7` 计算下式 |
| `19.5 ≤ h < 22.085` 或 `2 ≤ h < 3.085` | `(0,0,1)` |
| `h ≥ 22.085` 或 `h < 2` | `h < 2` 时先加 24，再以 `center=24.042499542236328, width=1.9575004577636719` 计算下式 |
| `3.085 ≤ h < 5.5` | `(1,0,0)` |

~~~text
r = sat((center-h)/width)
b = sat((h-center)/width)
clockWeights = (r, 1-(r+b), b)
~~~

复现原版时，按 float32 计算权重。得到 `clockWeights` 后，再计算下列 blend。

~~~text
mapUV = receiverWorldXZ * (0.0001, 0.000125) + (0.5, 0.5)
baked = dot(sampleLod0(irradianceMap, mapUV).rgb, clockWeights)^4

dynamicFade = sat((viewDepth - (R-20)) / 20)
dynamic = lerp(C, 1, dynamicFade)
bakedFade = sat((viewDepth - (R-40)) / 20)
dynamicMix = sat(1 + worldShadowOffset - bakedFade)
sunVisibility = sat(lerp(baked, dynamic, dynamicMix) * depthShadowScale + depthShadowOffset)
~~~

`receiverWorldXZ` 取原接收点。以 `R = 120 m`、`worldShadowOffset = 0` 为例，最终结果在 80–100 m 混入 baked shadow。动态分量自己在 100–120 m 淡到 1，120 m 起可跳过动态采样。最终 scale 和 offset 在混合之后应用。实测一张雨帧的 `depthShadowScale` 为 0.2，两张晴天样本为 1。 [原版 weather scale 读回](wiiu-fixed-camera-baselines.md#weather-shadow-scale-and-controlled-snow-readback)

#### Synthetic fixture | 一块地面、一块遮挡板

地面置于 `y=0`，光线沿负 Y 传播。在 `y=2 m` 放置一块矩形遮挡板，覆盖 `x∈[-2,0)`、`z∈[5,130]`。合成 camera 以正 Z 为视线方向，所以 `viewDepth=z`。依次采 `x=-1,0,+1`，可看到遮挡、边缘和受光地点。脚本用相交结果生成三个 64×64 depth maps，对应一个 orthographic projection 和两个合成 perspective warps。该 fixture 使用 bilinear comparison sampling，平面中心的 normal offset 为零。三个 maps 都覆盖本测试区域，以便在中层测试上一层的中心采样。

| Receiver (x, y, z)，米 | Cascade | 四次 comparisons 的均值 | 乘上一层后 | Dynamic | 最终 sun visibility |
| --- | --- | --- | --- | --- | --- |
| (-1, 0, 10) | Near | 0 | 0 | 0 | 0 |
| (+1, 0, 10) | Near | 1 | 1 | 1 | 1 |
| (0, 0, 10) | Near | 0.5 | 0.5 | 0.5 | 0.5 |
| (0, 0, 20) | Middle | 0.5 | 0.25 | 0.25 | 0.25 |
| (-1, 0, 90) | Far | 0 | 0 | 0 | 0.158203125 |
| (-1, 0, 110) | Far | 0 | 0 | 0.5 | 0.31640625 |
| (-1, 0, 120) | 跳过实时采样 | — | — | 1 | 0.31640625 |

fixture 采用 `s0=10 m`、`s1=26.5 m`、`R=120 m`，常量 irradiance RGB 为 `(0.5,0.75,1)`，时刻设为 12:30。另有一个 `depthShadowScale=0.2` 的用例，90 m 处预期为 0.031640625。运行 `python tools/research/check_synthetic_field_shadows.py` 可核对这些中间值。这个测试验证 projection 后的比较、cascade 边界、上一层乘法和 blend 顺序。原版 projection builder 的验证走上述多帧矩阵对照。 [合成场景脚本](../../tools/research/check_synthetic_field_shadows.py) · [原版抓帧检查点](#1-real-time-shadows--三个-cascades-可以采用不同的-projection)

## 2. Screen-Space Ambient Occlusion (SSAO) | 先问深度是谁写的

AO 用邻近几何估算 ambient light 被挡住多少。以原版帧 4188 为例，在 RenderDoc 选中 Field Expand 的 **E10327**，查看 **color attachment slot 5 (RT5)→ `Expand` → B channel**。这是 half-resolution RGBA8 附件。用来对照的独立渲染器在自己的 Expand pass 把同名附件绑定到 **RT0**。用两边抓帧各自的 depth 重算，日夜代表样本与各自的 GPU 输出都相差至多 **1 个 8-bit 码值**。同一套计算读到不同的 depth，可以产生明显不同的 contact shadow。 [原版与独立版的附件读取](../../tools/research/validate_cross_card_ao.py)

这里挡住视线的是一张 **grass card**，也就是一个带草丛纹理的 quadrilateral（quad），由四个顶点组成两个三角形。纹理的 alpha 描出草叶轮廓。Alpha test 丢掉透明空隙，留下的 fragment 才能写入深度。

帧 4188 的原版绘制 **E4621** 在 full-resolution 像素 **(492, 442)** 写入了场景 **`D32` depth attachment**。把缓冲值换算成 view-space depth，原版是 **19.44 m**，独立渲染器是 **20.93 m**。保留原版几何和纹理，把 alpha test 前的 **+0.2** bias 置零后，E4621 在该点没有写入。后续 AO 读到 **20.89 m**，half-resolution 接收点 **(239, 222)** 的 `Expand.B` 由 **0 变为 255**。

再到独立渲染器做反向实验。加上 0.2，甚至完全放行 alpha test 后，目标点仍为 20.93 m。把两边的顶点投影到屏幕后，确认在 alpha test 之前，原版已有六个三角形覆盖 pixel center，独立版的 grass card 几何没有覆盖该点。排查时先问三角形是否盖住像素，再问 fragment 是否通过 alpha test。 [AO 深度来源](wiiu-deferred-shading.md#ssao-depth-source-isolation) · [alpha test 对照](wiiu-deferred-shading.md#native-tuft-alpha-bias-ab) · [triangle coverage 对照](wiiu-deferred-shading.md#projected-card-coverage-at-the-ao-blocker)

继续往 CPU 追，挡住目标像素的是 `TeraFlower/DrawCross` ground cover scattering layer。它生成两套模板，每套 576 个 grass card。一套围绕单个中心按 Gaussian distribution 散布，另一套分成八簇。按原算法重算后，两套模板合计 18,432 字节和抓帧 vertex buffer 完全一致。原版可以整瓦片提交，也可以按每个 quad 的第一个顶点在 4×4 网格里的位置分桶，再按密度取各桶的前缀。目标绘制从编号 15 的桶里取了 64 个 quad。 [DrawCross 模板生成与验证](wiiu-deferred-shading.md#jp-v208-cpu-cross-card-templates)

独立渲染器用自己的 terrain height 和 normal 重算了 quad 顶点。重建 mip chain 时，中心深度从 **20.928 m** 变为 **19.442 m**，周围却遮得偏多。换上原版纹理的九级 mip chain 后，13×13 区域的 depth mean absolute error (MAE) 从 **0.279 m** 降到 **0.151 m**，中心仍有差异。读 AO 还要核对 material classification，因为 `Expand.B` 对未分类区域也可能写出 **0**。实验使用抓帧里的瓦片参数，地形摘要与瓦片选择仍需继续核对。 [可重跑的 Vulkan 对照](wiiu-deferred-shading.md#independent-drawcross-camera-depth-ab)

把 depth attachment 和 G-buffer 交给同一笔绘制后，接收点周围的 169 个 half-resolution 样本均恢复为第 4 类。相对原版，`Expand.B` 的平均绝对误差从未绘制 grass card 时的 **3.178** 降到 **2.071** 个 8 位码值。接收点本身仍是 **255**，原版为 **0**。Pixel Debug 显示，两边对照的 grass card 都采样 mip 2，因 UV 的 V 分量偏移，alpha 加上 0.2 分别得到 **0.5219** 和 **0.4972**，刚好跨过 **0.5** alpha cutoff。这个局部差异保留作后续复现用例。

## 3. Indirect Lighting | 动态单探针、Cubemap 与 LightAnalyzer 全局布局

### 3.1 户外探针有哪些、怎么排布

与传统开放世界在地图上预烘焙成百上千个静态 Light Probe 不同，Wii U v208 户外的核心间接光由**单个跟随相机的实时动态 cubemap（`gsys_cube_map`）**配合 **`LightAnalyzer` `12×1` 全局分析表（`gsys_user4`）**驱动：

~~~mermaid
flowchart LR
    CAM["相机位置<br/>0.1–300 m"] --> RAW["Raw Cubemap 捕获<br/>每帧画 1 面（地形 + gsys_cube_map 物体 + 原点云穹）"]
    RAW --> FLT["Filtered Cubemap<br/>64×64×6 · 4 mips<br/>每帧更新 2 面 · 0.2 新 + 0.8 历史"]
    EXP["Expand.R (640×360)<br/>中央 80% 逐级规约 → 2×2"] --> LA["LightAnalyzer<br/>12×1 R11G11B10F (gsys_user4)"]
    FLT --> LA
    FLT -->|"mip 3 (8×8) diffuse<br/>mip 3−3·gloss specular"| SHD["Pre-Shading & Main Pass<br/>近景方向性环境光 (z < 50 m)"]
    LA -->|"T[1] 增益/饱和度<br/>T[2,3] 远景半球 (50–150 m)<br/>T[4,5] 角色 / T[6,7] 灰均值 / T[8,9] 特效"| SHD
~~~

1. **主动态环境探针（`gsys_cube_map`）**：
   - **空间位置与裁剪**：固定围绕当前相机位置渲染，`near = 0.1 m`、`far = 300 m`（`FUN_03405f48`）。只包含地形和材质显式标注 `gsys_cube_map` 的静态物体（房屋、岩石、树干等），跳过细碎前景物；因 cubemap 面不跑 depth prepass，需关闭依赖深度的屏幕边缘 rim 增强（`edge()`）。最后绘制位于**世界原点 `(0, 0, 0)`** 的天空与云穹（`FUN_0340b6cc`）。
   - **双层分帧与时间滤波**：Raw 几何捕获每帧刷新 1 个面（6 帧一轮）；Terrain 实际绑定的 filtered cubemap 为 **`64×64×6`、4 个 mip levels**，每帧刷新 2 个面并做 Gaussian 链滤波（`FUN_03a8e7f4`），同时按 **`0.2 × 本次采样 + 0.8 × 历史目的值`** 做 temporal blending，平滑昼夜/移动过程中的环境光变化。
   - **离线确定性门控**：独立渲染器在离线 A/B 对照时，因异步启动帧数与 20/80 temporal blending 曾导致连续两帧相差 0.85 个 8-bit 码值；加入 opt-in `BOTW_DETERMINISTIC_CAPTURE=1` 后，已把连续 A/A 漂移压至 **0.00000 MAE**。
2. **`LightAnalyzer` `12×1` 全局分析表（`gsys_user4`，`R11G11B10F`）**：
   - 负责把局部遮光状态与环境亮度汇总成全局控制量，按 texel 索引分工如下：
     - **`T[0]`**：曝光与主光权重（`Master`）；
     - **`T[1]`**：户外地形/树叶 ambient 增益与饱和度（驱动 `PS 112` / `PS 108` 的 `c_sat` 饱和度增强）；
     - **`T[2, 3]`**：**远景上下半球环境光**（`cube up / down`），在 `50–150 m` 随 `saturate(0.01·z − 0.5)` 接替近景方向性 cubemap；
     - **`T[4, 5]`**：角色上下渐变环境光（`Sem2.rgb = lerp(T[4], T[5], v)`）；
     - **`T[6, 7]`**：无色均值（gray），供 raw cubemap 自身渲染地形时打破“cubemap 照亮自己”的反馈循环；
     - **`T[8, 9]`**：特效/粒子 ambient；**`T[10]`**：归一化 cubemap 均值；**`T[11]`**：light prepass 阈值。
3. **室内与局部辅助**：
   - 场景环境配置（`env_set`）另含 `hemi_inner` 半球光（供室内/洞穴分支）；局部点/聚光源（如路灯 `E10950`）则携带独立的 **`3×3×6 R8_UNORM` `ray_cube` 遮挡深度图**（量程 `20 m`，用于遮挡判定而非颜色 probe）。

### 3.2 尚未闭合的边界（Open Questions）

- 玩家长距离快速移动/传送时，`gsys_cube_map` 的位置重置阈值与过渡规则；
- 室内、神庙（`CDungeon`）或特殊区域是否存在预烘焙静态 cubemap / probe array 切换；
- Filtered cubemap 首次初始化时较小临时 render target 的初值，以及雨天 raw cubemap `+Y` 面在历史帧中的完整 producer 增益链。 [cubemap 更新](wiiu-deferred-shading.md#live-face-refresh-across-consecutive-wii-u-frames) · [滤波目标](wiiu-deferred-shading.md#live-filter-targets-and-terrain-binding) · [LightAnalyzer 12×1 读回](wiiu-character-shading.md#the-light-of-the-environment-lightanalyzer--gsys_user4--sem2)

## 4. Atmosphere and Day–Night Cycle | 先看 HDR，再看屏幕颜色

可以先用 **fog inscattering + transmittance × surface lighting** 理解一个地形像素。fog inscattering 表示沿视线加入的光，transmittance 决定表面信号保留多少。泰瑞镇日夜同机位帧中，约 **14 m** 处的 transmittance 码值从 215 变到 237，约 **210 m** 处从 149 变到 131，都是 8-bit 码值。

两帧的 display mapping shader 和已核对的 display mapping constants 一致。进入 display mapping pass 的 HDR 已变化，所以要先查前面的光照与雾。独立渲染器已跑通由实时 particle simulation 驱动的 fog mask 与 HDR compositing。在雪地白天帧 `142924` 中，进一步确认原生 `VolumeMaskFog01`（E13225）的 fog color 遵循 `VolumeMaskColorNoUse` 回退 `BgDifColor` 并乘以 row-0 气候特征色 `F`，修正该色度并配对开启 `YFog=rgba-range` 与 forward shading 的 `mip 1` 后，雪地白天 4-code 一致率升至 **57.17%**（右崖误差降至 **0.915** 个 8-bit 码值）。原版浓度与启停条件仍待完整验证。 [日夜原版读回](wiiu-deferred-shading.md#fixed-camera-clear-day-and-night-in-tarrey-town) · [实时雾对照](wiiu-deferred-shading.md#live-haze-intensity-and-mask-after-the-daynight-comparison) · [volumetric fog 调色板](light-shafts.md#the-palette-colour-volumemaskcolor-volumemaskintencity)

### 雪地 Sky Rendering | Cloud dome 如何影响 indirect lighting（1/3 通过）

在雪夜帧 `133790` 和另一机位的雪景帧 `123839`（EID 960）中，原版 **cubemap 相机**绘制 cloud dome 的 `ModelView` translation 为 `-camera_pos`，即以 **world origin `(0, 0, 0)`** 为中心。独立渲染器原先把 cloud dome 放在相机周围。站在离原点约 4.6 km 的海布拉向上看，原版 cubemap 会采到 cloud dome 侧面（叠加 `adhoc` fog），旧实现却采到穹顶，压暗了 environment cubemap 的 `+Y` 面并连带拉暗雪坡 indirect lighting。将 cubemap 路径改回 world origin 后，在保留 cubemap 云层的 RTX 4080 Vulkan 固定机位 A/B 中，雪夜 `133790` 的环境遮罩（environment mask）RGB8 MAE 从 **3.955 降到 3.152**，误差在 4 个码值以内的比例从 **56.33% 升到 72.57%**；雪地白天 `142924` 从 **4.610 降到 4.599**（4-code 一致率由上步 `57.17%` 进一步升至 **`57.46%`**）。 [cloud dome 矩阵与天空实验](wiiu-sky-resources.md) · [交接记录](../../HANDOFF.md)

另一处修正在 sky LUT。雪夜原版 E145 的 `cEffectiveBelowHorizon` 为 0：地平线以下的行保留 alpha 为 0，scattering LUT 的采样坐标 clamp 在 horizon。单独开启这项修正时，雪地白天的独立版输出与修正前逐字节一致，雪夜整体偏蓝也基本没变，因而可排除这项查表差异是该偏色的主因。雪地昼夜已**通过 1/3 目视验收**，保留精磨项为雪夜 `+1.82 B` 微弱偏冷与右侧山脊随机 `FieldHaze_Plus` 雾团（E13805）。 [原版 Sky LUT 读回](wiiu-sky-resources.md) · [雪地验收与剩余差异](../../HANDOFF.md)

### 泰瑞镇 Fog, Cubemap and Local Lights | 逐项收敛至 2/3 通过

volumetric fog 的颜色取决于调色板。如果 `VolumeMaskColorNoUse` 打开，读取原版调色板时以 `BgDifColor` 的 RGB 作为 fog color 来源。独立版在 `crates/botw-formats/src/env.rs` 接上了按 palette 解析的回退，并在 `postfx.rs` 中将所选颜色统一乘以 `sky.light_feature`（`F`）。 [原版调色板与抓帧常量](light-shafts.md#the-palette-colour-volumemaskcolor-volumemaskintencity)

泰瑞镇白天 `4188` 的对照发现，一批在原版走 class 4 deferred shading 的表面，在独立版走的是 forward `object_material`。把 `4188` 的 ad hoc fog 参数和黑色远景 ambient light 接到这条路径后，这批表面在 **120～250 m** 的 opaque pass linear HDR MAE 从 **0.0804 降到 0.0418**，在 **250～1,000 m** 从 **0.0746 降到 0.0363**。随后进入 compositing 阶段，补齐缺失的 `VolumeMaskFog01`、linear 窗户自发光贴图（`em_Glass_IchikaraHouse_A_Emm{2,3}` `vkFormat 37→43`）以及四项引擎级修复：

1. **Cubemap `edge()` rim-light 守卫（`a700325`）**：在 `deferred_light.wgsl` 中将屏幕空间深度边缘提亮 `edge()` 限制在 `#ifdef DEPTH_PREPASS` 下，消除 cubemap 渲染面无 depth prepass 时触发的 `3×` rim-light 误放大。
2. **白天观测湿度对齐（`--air-moisture 16.20297`）**：对比原生 `frame4188.rdc` cubemap（`ResourceId::12343`，`all_mean = [0.3175, 0.2794, 0.1662]`）确认关闭观测湿度会使天空与 6 面 cubemap 雾气过重（`face 2 +Y` 达 `1.30×`）；开启后 `4188` Day MAE 从 **7.731 降至 7.140**（`<=4: 20.13% → 28.93%`）。
3. **局部灯遮挡 `RenderLayers` 修复（`f289020`）**：原生 `frame12902.rdc` `E10950`（`IC_Po_OrangeRamp_I_00`）的 `3×3×6 R8_UNORM` `ray_cube` 通过 `face 3 (-Y)` 仅 `0.24 m` 的灯罩自遮挡挡住了下方花坛底座（`6.33 m`）的橘光；独立版 `local_light_fixture.rs` 因查询条件误写 `Without<RenderLayers>` 排除了所有 `in_cube_map()` 建筑与灯柱。改为 `Option<&RenderLayers>`（保留 layer-0 实体与 `front_only = true`）后，底座橘光完全消除（`road` MAE `14.48 → 12.29`，`signed R: +8.65 → -1.05`），双帧刷新纪录：夜间 `12902` **`5.126`**（`<=4: 51.18%`），白天 `4188` **`7.129`**（`<=4: 29.03%`）。
4. **前景地形法线立体感恢复（`438b6f0`）**：原生 `frame4188.rdc` `RT3 Normal`（`ResourceId::12479`）实测裸地形 normal 梯度为 `4.06`，而独立版因 `terrain_material.wgsl` 硬编码 `NORMAL_NEAR = 0.5 / NORMAL_FAR = 0.25` 仅有 `1.79`；恢复 `NORMAL_NEAR = 1.0 / NORMAL_FAR = 0.5` 后梯度回升至 `3.62`（前景路面 `2.23 → 2.44` vs 原生 `2.55`），泰瑞镇昼夜**通过 2/3 目视验收**（保留精磨项：运行时 `DrawStone` 完整撒点、`tera_material`/`tera_normal` 混合锐度、`4188` 云状态输入）。 [泰瑞镇 2/3 验收记录](../../HANDOFF.md)

### 山坡晴雨 (`78333` / `85916`) | Cloud dome 双中心、`VolumeMask×F` 与树冠光照（3/3 通过）

在山坡晴雨机位（相机 `(3190.15, 301.85, -1652.33)`，距世界原点约 `3.59 km`）上，原生 RenderDoc 回放进一步修正了三处跨场景关键机制，使全部三组固定机位（6 帧）达成 **3/3 目视验收**：

1. **`VolumeMaskFog01` `haze_palette` 6 位实测校验**：原生雨天 `frame85916.rdc` `E13565` 绑定 `ufBlock_var[0] = (0.420515, 0.614000, 0.576527, 0.870193)`，与 `BgDifColor (0.800, 1.000, 0.791) × F (0.525, 0.614, 0.729)` 精确对齐至 6 位小数；原生晴天 `frame78333.rdc` `E15817` 为 `(1.000000, 0.832989, 0.562583, 2.005503)`。由于预导出的 `env_params.ron` 早于 `VolumeMaskColorNoUse` 解析改动，雨天需配合 `BOTW_VOLUME_MASK_LIGHT_COLOR=1` 才能避免对旧 `volume_mask_color` 叠乘 `F` 造成的双倍压暗。
2. **主相机 vs cubemap 的 cloud dome 双中心（`e906852`）**：原生 `frame85916.rdc` `E13005`（主相机 cloud layer）的 `ModelView` translation 为 `(0.0, -293.846558, +69.028809) = R · (0, -301.85, 0)`，证明**主相机 cloud dome 中心在 `(camera.x, 0, camera.z)`**（XZ 跟随相机、Y 固定世界 0），与 **cubemap 相机**（`frame123839.rdc EID 960`，中心在世界原点 `(0, 0, 0)`）不同。在 `clouds.wgsl` 拆分 `REDUCED_BUFFER`（主相机）与 `fragment`（cubemap）后，`85916` 雨天天空 `-17` code 偏暗与 `78333` 左上云团偏移同时消除，且完整保留了雪夜 `133790` `+Y` 天顶亮度。
3. **树冠内部光照与自阴影（`43b6941`）**：在 `object_material.wgsl` 中移除非原生的 `CROWN_CORE_LIGHT = 0.4`（`SI-LGT-18`）树冠内部压暗并让树叶接入 `authored_height_fog_look`，叠加 `BOTW_TERRAIN_NATIVE_SAMPLERS=1` 与内置树叶自阴影/径向法线开关（`BOTW_FOLIAGE_TRANSMITTING_CASCADES=1`、`BOTW_FOLIAGE_RADIAL_NORMAL=1`）后，`78333` 右侧黄绿树与枫树恢复原生金黄明暗层次（`BLUE_TREE` `grad: 6.64 → 7.78` vs 原生 `7.69`），晴天 `78333` 达 **`8.644` / `8.753` MAE**（`<=4: 29.75%`，含未遮罩 Beedle NPC；`SKY` 误差 `< 1.3` code），雨天 `85916` 达 **`6.912` MAE**（cubemap 同用 `(0, y, 0)` 对照组为 **`5.558`** / `<=4: 23.66%`）。保留精磨项：`78333` 拂晓全场景 `-R / +B` 色温残差（原生 `PS 108` R700 ISA 证实树叶雾与 `PS 112` 一致，`BOTW_FOLIAGE_AIR_PROBE=zero` 实测 `23 m` 树叶纯 `apply_haze` 为 `[0.0151, 0.0212, 0.0310]`，与原生 `PS 108` `Fog [0.0167, 0.0223, 0.0323]` 仅差 `0.001`，同时已证伪 `YFog` 与 `04:48:07.925` 时钟偏移）、`DrawCross` 路面短草、`118 m` 崖面地形 LOD/`tera_material` 混合，以及 `85916` 雨天 raw cubemap `+Y`/`−Y` 过亮（已查明 `H2d` `5.558` 优于 `H4c` `6.912` 源于天顶黑洞的偶然抵消，故保留 `e906852`；主相机 `SKY_TOP` 偏亮由缺省未传 `--cloud-capture-state` 所致，已顺手修正两处云状态导出脚本的 `noise_offset` 通道错位）。 [山坡 3/3 验收记录](../../HANDOFF.md)

## 5. Weather Rendering | 分别追踪 surface wetness 和 particles

雨中和雨后抓帧显示，terrain Pre-Shading 的 **color attachment slot 0 (RT0)** 绑定 half-resolution RGBA8 附件 `Shadow`，其 **G channel** 存 wetness。雨中是帧 46236 的 E10972，雨后是帧 53396 的 E11905。约 **80 m** 处的一点从 **184 降到 0**。Full-resolution shading 随后调整 terrain 和 foliage 的 gloss，并在 wetness 升高时加入 normal perturbation。想解释雨天路面为什么更亮，可以继续追这个通道如何影响 specular highlights。两张实帧的光照和雾也有变化，surface wetness 对 HDR 的单独贡献要固定其余输入再测。 [Pre-Shading 输出槽与 wetness](weather.md#111-result-of-the-differential-run-fact)

雪地材质混合来自瓦片数据。飘雪使用 additive blending 写入 HDR，启用 depth test，关闭 depth writes。两条链可以分别验证。 [雨中与雨后](weather.md#live-rain-and-post-rain-comparison) · [雪花绘制](eft-shaders.md#live-snowfall-in-frame-123839)

天气还会直接影响 sun visibility。雨帧的 Expand 和 LightAnalyzer 读取相同的 **0.2** 比例。把这项原版控制接回独立渲染器后，雨天 Expand R channel 的平均误差从 **205.21 降到 1.93 个 8-bit 码值**。雪地白天帧的原版比例为 **1**，说明雪地表面和正在进行的天气状态需要分别核对。 [天气阴影实测](wiiu-fixed-camera-baselines.md#weather-shadow-scale-and-controlled-snow-readback)

白天雪坡还能看到 cloud shadows 和雾各自在哪里改变画面。同一个坡面像素在两边的 Expand 都是满日照，进入 Pre-Shading 后却只有独立渲染器把它压暗。用原版投影矩阵读出的 cloud shadow offset 对齐后，81,916 个深度和 material class 相匹配的 half-resolution 样本里，日照平均误差从 **156.32 降到 2.03 个 8-bit 码值**。蓝雾则走另一条输入链。原版雪地气候的 **10 m/s** 世界风速对应 **60%** 雾湿度目标，接入这条分支后线性 fog color 平均误差从 **0.0849 降到 0.0058**。 [cloud shadows 和雾的独立对照](wiiu-fixed-camera-baselines.md#snow-day-cloud-projector-and-wind-driven-fog)

## 6. PBR and Materials | 全局材质分流与像素级复验

### 6.1 户外材质全局分流与 G-Buffer 位打包协议

本节按附件查字段。若要从 Draw 追到消费者，参见[两个 class 7 像素的 Pixel History](material-architecture.zh-CN.md#frame-3830)。独立于引擎的解释见[Material Evaluation](reading-an-outdoor-frame.zh-CN.md#material-evaluation) 和 [Lighting and Composition](reading-an-outdoor-frame.zh-CN.md#lighting-composition)。

理解《旷野之息》的材质系统，关键是先抓住 **material classification（`RT0.R`）如何把整帧分流到不同着色分支**，以及 **G-buffer 每个通道/比特位承载什么语义**：

~~~mermaid
flowchart LR
    GB["Opaque G-buffer<br/>RT0: class+field | RT1: albedo+metal/flags | RT3: normal+gloss/flag"] --> C4["Class 4: field_hybrid<br/>地形 / 岩石 / 建筑 / 草卡<br/>PS 112 → PS 32"]
    GB --> C7["Class 7: field_leaf<br/>树冠 / 远景树叶<br/>PS 108 → PS 28"]
    GB --> C22["Class 22→6: field_water<br/>水体折射与反射 · PS 140 → PS 24<br/>读取 Pre-Shading Layer 1"]
    GB --> CH["Character: chara_*<br/>Link / NPC 风格化两阶着色"]
    C4 --> HDR["1280×720 R11G11B10F<br/>Linear Scene HDR"]
    C7 --> HDR
    C22 --> HDR
    CH --> HDR
    POST["Post-Opaque Pass<br/>发光窗 / 半透明 / 粒子 / VolumeMaskFog01"] --> HDR
~~~

| 附件 / 通道 | 格式 | 位打包与语义（Wii U JP v208 已核对） | 消费者 |
| --- | --- | --- | --- |
| `RT0.R` | `R8G8_UNORM` | Material class（`0`=背景/天空，`4`=`field_hybrid`，`7`=`field_leaf`，`22`=`TeraWater`）；经 `D16` classification depth 筛出各 pass 像素 | `Expand`、Pre-Shading、Main Composition |
| `RT0.G` | `R8G8_UNORM` | 第二 8-bit 材质字段（随绘制而异，如帧 4188 `E5132` 石子写入 `96/255`） | 特定材质变体 |
| `RT1.RGB` | `R8G8B8A8_SRGB` | Base color / albedo（采样自动做 sRGB→linear 转换） | Main Composition（`PS 32` / `PS 28`） |
| `RT1.A` | `R8G8B8A8_SRGB` | 高 6 位存 `metal`（`floor(63.75·m)·4/255`）；低 2 位存特殊标记（bit 0 控制 emissive 叠底混合，树叶 bit 1 标记 translucency 透射） | `PS 32` / `PS 28` 混合与透射分支 |
| `RT3.RGB` | `R8G8B8A8_UNORM` | 编码后的 view-space surface normal（`MaterialCmb` R/G 斜率解码以 `128/255` 为平面零点） | `Expand`、Pre-Shading、Main Composition |
| `RT3.A` | `R8G8B8A8_UNORM` | 高 6 位存 `gloss`（`floor(63.75·gl)·4/255`，来自 `MaterialCmb.B` 或对象 `_s0`/`_n0` 蓝通道）；**bit 0 (`+1/255`) 为 flag**（`1`=开启 SSAO 与轮廓 rim，`0`=关闭，如草叶与树叶） | `PS 112`（SSAO 强度）、`PS 32`（GGX/cubemap mip/rim） |

### 6.2 两级延迟 PBR 分工（Half-Res Pre-Shading vs Full-Res Composition）

以占画面主体的 **Class 4（`field_hybrid`）** 为例，渲染管线按频率把 PBR 光照拆成两步，避免在 1280×720 全分辨率重复做昂贵的环境光与大气积分：

1. **Half-Resolution Pre-Shading（`640×360`，`PS 112` / 树叶 `PS 108`）**：
   - 计算 **cubemap diffuse ambient**：沿法线（树叶则沿向天顶抬高的 `normalize(N + (0,1,0))`）采样 `64×64×6` filtered cubemap，再用 `LightAnalyzer`（`12×1` 表）与 SSAO 计算饱和度增强 `c_sat` 和远景半球过渡。
   - 计算 **多层大气雾与 transmittance**：输出 `RT0.B`（transmittance）、`RT0.G`（surface wetness）与 `RT1.RGB`（linear fog inscattering）。
   - 输出 **Upscale guide**（`R8` 编码法线均值），供全分辨率重采样防跨边漏光。
2. **Full-Resolution Material Composition（`1280×720`，`PS 32` / 树叶 `PS 28`）**：
   - 用全分辨率 depth 与 normal 在 half-resolution 4-tap footprint 内做 **depth- and normal-guided upsampling**，取回 ambient、shadow 与雾。
   - 叠加全分辨率高频项：**direct diffuse (`N·L`)**、**GGX specular + Schlick Fresnel**（`F₀ = lerp(0.04, albedo, metal)`）、**cubemap 镜面反射**（按 `mip = 3 − 3·gloss` 采样）、**轮廓提亮 `edge()`**（仅在有 `DEPTH_PREPASS` 的主视角生效，cubemap 渲染面跳过）、**雨天 wetness**（提高 gloss 并施加 normal perturbation）以及 **局部点/聚光源**（通过 `3×3×6` `ray_cube` 遮挡图消除穿墙/灯座漏光）。
   - 最终按 `fogInscattering + transmittance × surfaceLighting` 混合输出到 `R11G11B10F` scene HDR（blend 模式 `src·1 + dst·src.a`）。
3. **树叶与水体分支的原生 R700 ISA 复验（Wii U JP v208，2026-12-10）**：
   - **`PS 108`（`preshading_field_leaf`）**：原生 ISA 证实树叶的三层雾与 `VolumeMask` 混合公式与 `PS 112` 完全一致，仅在 ambient（向天顶抬高法线、无 SSAO）和透射分支上区分。
   - **`PS 140` / `PS 141` + `PS 24` / `PS 25`（`preshading_field_water` / `field_water` 晴雨变体）**：原生 ISA 证实 `PS 140` 同样采 mip-1 高度雾噪声（`SAMPLE_LZ`, `min_lod = 1`）并写 `Shadow.w` 天顶遮挡（省略地形 `PS 112` 的 `+1.3 m` 与法线/flag 偏置）；`PS 24` 太阳漫反射不含 `N·L`（`saturate(shadow.x·shadow.w + 0.25)·(1 − (1 − L·H)⁵)`，无 `LightAnalyzer` 缩放），日夜切换系数 `r`（`scene_material[2].w`）按 `r` / `r²` / `r⁴` 缩放 `L/H` 与 GGX 高光，并输出 `out.rgb = fog + s·C`、`out.a = flag·s²` 叠在未雾化水下底色 `L·(1−a)` 上形成单层雾 `fog + s·C + s²·L·(1−a)`；雨天 `PS 25` 仅在镜面反射与 Fresnel/太阳处使用雨滴扰动法线 `n_rain` 而漫反射 cubemap LOD 3 保留未扰动 `n0`，`PS 141` 湿滑度另乘 `(1 − gsys_user2.y)` 室内遮罩（独立渲染器已在 `6f8c91e` 与 `e08bdcb` 全部对齐）。 [水体原生 ISA 核对](wiiu-deferred-shading.md#outdoor-material-paths)

### 6.3 像素级抓帧复验（Color Space、材质混合、法线强度与树冠光照）

- **`MaterialCmb` color space 校验**：`MaterialCmb` 在原版抓帧中绑定为 `BC1_UNORM`。旧版独立渲染器误用 `BC1_SRGB` 对 normal slopes 和 gloss 做了 sRGB decode；修正后，村庄白天帧的 RT3 normal 误差中位数从 **45 降到 11 个 8-bit 码值**，gloss 从 **6 降到 0 个 6-bit 码值**，白天雪景同步改善。 [格式与逐像素对照](wiiu-fixed-camera-baselines.md#terrain-normalgloss-input-color-space)
- **地形双材质混合与前序缓冲复验（帧 3830 `E5681` + `v208-terrain-ps-9` ISA）**：Terrain pixel shader 从 `tera_material` 解出两个 material ID，分别读取 albedo 与 `MaterialCmb`，并按 `MaterialCmb.b` 高度调制权重 `w = w₀·h₁ / ((1 − w₀)·h₀ + w₀·h₁)`（`h = 0.05 + 0.95·MaterialCmb.b`）混合（需配合原版单对 `tera_material`/`tera_normal` clipmap 使用，若直接塞进独立版 4-tap `.mate` 过滤会造成 Tarrey 与雪坡岩面过渡回退，故当前保持线性 per-tap 权重）。在帧 3830，`E5681` 写入的 **12,062 个变化像素**均属 Class 4，其中 12,059 个 `RT1.A = 0`，另三处保留了前序绘制 `E3529` 的 material data；按 shader 混合权重与量化重算得到 **240、248、252**，与原版回放逐字节一致。 [带公式的地形实验](wiiu-field-shading.md#live-terrain-material-sample-in-frame-3830) · [material variant](wiiu-material-variants.md)
- **法线强度、采样器与树冠着色校准**：在 `4188` 前景路面与 `78333` 山坡树冠的跨场景对照中，先后核实：① 地形法线近景强度应为 `NORMAL_NEAR = 1.0`（而非 `0.5`，裸地形 `RT3` 梯度 `1.79 → 3.62` vs 原生 `4.06`），原生采样器为 `MaterialAlb` `1×` / `MaterialCmb` `2×` anisotropy（`BOTW_TERRAIN_NATIVE_SAMPLERS=1`）；② `field_leaf` 树冠并无内部 `0.4×` 压暗（移除非原生 `CROWN_CORE_LIGHT = 0.4` 并启用树叶 `authored_height_fog_look`、CSM 自阴影与径向法线后，`78333` 树冠亮度与明暗层次显著贴近原生）。待继续补齐的架构项主要是运行时 `tera_material`/`tera_normal` clipmap 混合与完整 shader variant selection。 [地形与树叶路径](wiiu-deferred-shading.md#outdoor-material-paths) · [交接记录](../../HANDOFF.md)

## 7. Effects Rendering | 用事件前后差分找到雾与粒子

已实现一条 projected fog 路径。它先写 **160×90 mask**，再用 fog geometry 与 depth-guided upsampling 合进 scene HDR。固定输入的 mask 和 fog draw 能精确重现对应目标。独立渲染器也能从实时粒子和天空调色驱动这两段。

录像里的贴地 wind-driven haze、碎草叶和 rain splashes 仍待对应到具体绘制。下一步可以挑出效果出现的像素，对相邻事件做差分，再从绑定纹理和 vertex data 回查 particle emitter。 [已复验的雾](wiiu-deferred-shading.md#live-haze-intensity-and-mask-after-the-daynight-comparison) · [风带碎叶](eft-shaders.md#wind-blown-ground-haze-and-airborne-debris) · [rain splashes](eft-shaders.md#rain-impacts-on-the-ground)

## 动手读一帧

从帧 3830 的一块交叠地形开始。用 **Pixel History** 找到谁先写 albedo 和 depth。切到 E5680、E5681 读取 RT0、RT1、RT3 的原始字节，再切到 Pre-Shading 及 HDR compositing，检查这些字节怎样被消费。同一帧要看阴影或 AO，就切到 Field Expand 的 E9949，打开 `Expand`（RenderDoc 资源 12397），分别检查 R（sun visibility）和 B（AO）。这样能确定差异首先出在场景几何、输入数据、shader 运算还是显示。 [帧 3830 的 Expand 读回](wiiu-deferred-shading.md#clear-day-terrain-expand-at-eid-9949)

原始抓帧可以在本机打开。晴天昼夜、晴雨、雪地昼夜和雨中雨后都有登记的固定机位。各章也链接了记录数值和复验方法的技术笔记。 [固定机位基线](wiiu-fixed-camera-baselines.md) · [七项研究清单](wiiu-deferred-shading.md#original-wii-u-capture-checklist) · [研究索引](README.md)

### 后续野外扩展抓帧计划（按未覆盖子系统排序）

现有 3 组 6 帧已通过视觉验收，覆盖了雪地昼夜、村庄建筑/局部灯与山坡晴雨/树冠/wetness。后续若继续扩展野外抓帧，建议按“每组打通一块未测子系统”的思路优先补齐以下 5 组同机位配对抓帧（拍摄时尽量避开镜头前景随机走动的 NPC）：

| 优先级 | 建议场景与配对 | 目标覆盖的渲染子系统 / Open Questions |
| --- | --- | --- |
| **P0（✓ 已完成）** | **水体岸边 & 雨林太阳雨**（海利亚湖 6 帧 + 菲罗尼雨林 2 帧） | Phase 2 `3/3` 全部目检验收通过：验证 `TeraWater`/`field_water` `PS 24/25/140/141`、3500 帧 SRT 动画、雨打水面 `cloud_noise` mip 1 陡化、`PS 28` 透光树叶 `through = 1 − translucent` 与 `0.15` 透射、`_a1/_n1` 苔藓混合器、`uking_transparency_color` 树干过渡及 `blueskyrain` 太阳雨 |
| **P1** | **雷暴与闪电**（同机位：雷雨常态 vs 闪电瞬间） | `lightning ratio` 对 `LightAnalyzer` 与主光的瞬时切换、重雨饱和 `wetness` 路面高光、强风 `FieldHaze_Plus` |
| **P1** | **格鲁德沙漠**（晴天 vs 沙尘暴）或 **奥尔汀火山**（岩浆 + 火山灰） | 极端干燥/沙尘 `FeatureFogColor` 与远景 `baked irradiance shadow`；高亮岩浆触发的 4-layer Bloom 与极暖气候调色板 |
| **P2** | **密林 / 迷雾森林**（Korok Forest 或菲罗尼雨林，晨光带光柱） | 非 `row 0`（森林行）气候门控、大面积 Class 7（`field_leaf`）叠层透射、`VolumeMask` 强体积光柱（light shafts） |
| **P2** | **半室内 / 洞口交界**（驿站屋檐下 / 山洞口 / 神庙入口） | `hemi_inner` 半球光接管、`top-down occlusion` 遮雨/天顶阴影过渡、进出室内时 `gsys_cube_map` 探针是否切换 |

## Web Demo Algorithm Notes

这些小场景用合成输入来复现已有证据支持的计算。各页都可以切换 preset、拖动参数和查看中间值。时间、材质、地形和粒子源属于实验输入。原版参数和适用范围见下面的出处。运行 `node tools/research/check_web_experiments.cjs` 可检查 terrain morph、SSAO、cubemap history、LightAnalyzer、雾合成、wetness 以及 PBR/display 的数值用例。阴影算法见上文 [Real-Time Shadows Algorithm](#real-time-shadows-algorithm)。

### Geometry and Materials Algorithm

G-buffer 可以理解成一张给后续着色用的表。每个像素先确定相机能看到的最近表面，再记录 base color、normal、material class 及材质参数。用 camera projection 和 camera depth 重建 view-space position。material class 用于选择后续的 shading path，surface normal 给出表面朝向。用 alpha test 的几何先丢弃透明区域，再写深度和材质。grass card 因此也能成为 SSAO 的 occluder。 [地形、树叶和角色的材质路径](wiiu-deferred-shading.md#outdoor-material-paths) · [草丛深度复验](#2-screen-space-ambient-occlusion-ssao--先问深度是谁写的)

地形还要解决 tile seams 和连续的 material blending。原版追到两层高度在 tile 边缘插值，以及一个地表像素从 material map 选出两个材质，再从 texture array 读取和混合 base color、normal 和 gloss。前者决定轮廓和深度，后者决定着色。实现时要区分 color textures 和 data textures。base color 转换到 linear color space 参与着色，normal slopes 和 gloss 的采样保持线性。两个材质在哪些像素需要沿用之前绘制的数据，已有局部复验，完整的 shader variant selection 和地形资产生成还需要单独补齐。 [地形高度与材质输入](wiiu-field-shading.md#terrain-mesh-transitions-and-material-inputs) · [地形材质混合复验](wiiu-field-shading.md#live-terrain-material-sample-in-frame-3830) · [纹理色彩空间错误的对照](wiiu-fixed-camera-baselines.md#terrain-normalgloss-input-color-space)

### Terrain SSAO Algorithm

Screen-space ambient occlusion (SSAO) 通过邻近深度估计接收点受到多少局部遮挡。这里输出 ambient visibility。**1 保留 ambient light，0 表示 AO 最强**。地形的后续着色在 material flag 启用时用它调整 ambient light 强度和饱和度，direct lighting 使用单独的 sun visibility。以下算法对应已复验的 Wii U 户外地形路径。 [四个 depth taps、作用范围和 ambient light 公式](wiiu-field-shading.md#ps-128-shadows-and-ssao--expand) · [地形 ambient light 公式](wiiu-field-shading.md#ps-112-pre-shading-relief)

#### 输入与采样

1. 在 half-resolution grid 的 pixel center，对 full-resolution camera depth 取一个样本（point sampling）。将 hardware depth 换算为沿相机前方轴的 linear depth `z`，单位为米。原版这个路径从每个 half-resolution 像素对应的位置取一个深度样本。
2. 按 material classification 选出 terrain receiver，四个 tap 从 scene depth 读取，可以由其他几何写入。用 half-resolution 像素坐标 `(x mod 4, y mod 4)` 取重复的 rotation noise。把两个归一化通道按 `2 × value − 1` 解码为旋转的 `(cosθ, sinθ)`。
3. 将两组偏移 `A = (−0.0036606, 0.0364835)` 和 `B = (0.0199001, 0.0019967)` 分别旋转，再把两轴都乘以 half-resolution viewport 的**高度**得到以 pixel 为单位的偏移。以 receiver 的 pixel center 为起点，取 `+A、−A、+B、−B` 四个 half-resolution linear-depth taps。在回放复算中，point sampling 使用 clamp，将坐标限制在 depth texture 范围内。

[half-resolution depth 的生成](wiiu-deferred-shading.md#half-resolution-depth) · [四点位置与旋转复算](../../tools/research/validate_day_night_stages.py)

#### 计算

下面用米表达已对照的 normalized linear depth 公式。`near` 为 near plane 距离，`outerRange` 为当前最远的 cascade split，`sat` 把数值限制到 [0, 1]。式中 `q` 是加了 depth bias 的 receiver depth。

~~~text
terrainAO(z, near, outerRange, Aplus, Aminus, Bplus, Bminus):
    if z >= outerRange:
        return 1

    q = 0.995 * z + 0.005 * near
    a = pair(q, Aplus, Aminus, 14.70871)
    b = pair(q, Bplus, Bminus, 10.91090)
    return 1 - sat(6 * (0.17764 * a + 0.254544 * b - 0.4321855))

pair(q, zPlus, zMinus, gain):
    for i in {Plus, Minus}:
        delta[i] = q - z[i]
        threshold[i] = sat(gain * delta[i] + 0.5)
        falloff[i] = sat(1 - delta[i] / 1.2)
        oppositeTerm[i] = 0.5 + falloff[i] * (0.5 - threshold[i])

    return lerp(oppositeTerm[Minus], threshold[Plus], falloff[Plus])
         + lerp(oppositeTerm[Plus], threshold[Minus], falloff[Minus])
~~~

#### 验收

先测试四个深度已知的采样点。设 `z = 20 m`、`near = 1 m`、`outerRange = 120 m`，四个邻点均为 20 m 时，AO 为 1。四个邻点均为 19.1 m 时，AO 约为 0.719，写成 8-bit UNORM 后为 183。将范围缩到 20 m 时，同一接收点回到 1。再用一面墙与一块地面生成 depth map，同时输出四个实际采样位置和最终 AO，把坐标或深度输入错误与计算错误分开。现有晴昼和晴夜的对照中，使用各自抓帧深度复算的代表样本，与各自的 GPU 输出相差至多 1 个 8-bit 码值。 [原版与独立版深度隔离](wiiu-deferred-shading.md#ssao-depth-source-isolation) · [合成墙的回放验证](wiiu-deferred-shading.md#ssao-depth-and-material-boundaries)

这个测试覆盖地形接收路径。其他材质如何写可见度和遮挡，要按各自的接收公式判断。若追求逐字节一致，还要拿到与原版一致的 rotation noise texture、depth sampling phase 和 UNORM 量化。

### Indirect Lighting Algorithm

**environment cubemap** 保存不同方向来的颜色。地形可以沿 surface normal 读取低频环境颜色，也可以沿 reflection vector 按 gloss 选取 mip 给 specular reflection 使用。已验证的地形输入为 64×64、六面、四个 mip levels。原版部分更新 cubemap，scene geometry capture 与 terrain shading 使用的 cubemap 有各自的更新节奏。后者的更新把新样本按 0.2 混入先前的结果，其余部分保留历史。 [地形 cubemap 的连续帧与滤波](wiiu-deferred-shading.md#live-face-refresh-across-consecutive-wii-u-frames) · [滤波目标与混合](wiiu-deferred-shading.md#live-filter-targets-and-terrain-binding)

**LightAnalyzer** 另做一次 image reduction，给材质提供 ambient lighting controls。原版第一级 image reduction 只读 sun visibility，以 bilinear filtering 采样 sun visibility buffer 水平方向居中的 80%，从 640×360 的 half-resolution 输入得到 64×45 的第一级，再逐级减至 2×2。每一维按向上取整的一半递减，最低为 2。背景分类写入满可见度 1，因此会进入统计。最后一级应用天气相关的 forced-shadow multiplier，再从 2×2 中心读出结果，结合 main-light blend factor 和 environment cubemap 的颜色摘要，生成材质使用的分析表。 [原版归约、背景规则与分析表](wiiu-character-shading.md#the-light-of-the-environment-lightanalyzer--gsys_user4--sem2) · [2×2 输入和最终表读回](wiiu-character-shading.md#clear-day-lightanalyzer-readback-in-frame-3830)

可以分别用固定颜色的 cubemap 和已知分布的 sun visibility buffer 测试这两条输入链，然后再开启增量更新。户外单探针（相机中心 `0.1–300 m`）布局已由上文第 3 节确认，完整复现仍需继续核对长距离瞬移时的 cubemap 重置阈值、filtering 临时 render targets 的初始化方式，以及进入神庙/室内时是否存在静态探针切换。

### Atmosphere and Day–Night Algorithm

时刻、气候和天气共同决定主光与调色参数。天空和地形雾都能使用 atmospheric scattering lookup table (LUT)。天空沿视线取查表颜色，地表还要根据深度、view direction、world-space height 和场景状态求 fog color 与 transmittance。对本文讨论的地形主路径，可把结果写成下面这个关系。

~~~text
sceneHDR = fogInscattering + transmittance * surfaceLighting
~~~

`fogInscattering` 是空气沿视线贡献的线性 RGB，`transmittance` 是表面光保留的比例。雾更亮或更厚可以分别改变这两项。原版区分 scattering fog、ad hoc fog 和 height fog，projected fog effects 则能在后续阶段再合入 scene HDR。抓帧还确认主相机与 cubemap 渲染 cloud dome 使用了不同的中心：主相机中心在 `(camera.x, 0, camera.z)`（XZ 跟随相机），而 cubemap 中心在 world origin `(0, 0, 0)`，后者直接决定了 reflection probe 天顶方向看到的天空与雪坡 indirect lighting。 [sky LUT](wiiu-sky-resources.md#wii-u-v208-shipped-table-and-the-precompute-passes) · [地形雾的原版读回](wiiu-deferred-shading.md#clear-day-atmosphere-in-frame-3830) · [雾公式与参数来源](wiiu-deferred-shading.md#pre-shading-fog-ps-140-read-in-cemu-glsl) · [雪地天空的证据](#雪地-sky-rendering--cloud-dome-如何影响-indirect-lighting13-通过)

做移植验证时，分别输出天空颜色、fog color、transmittance、雾合成前后的 linear HDR。固定几何与相机，只改时刻，就能看到颜色差异首先进入哪张图。full-resolution sky 与 projected fog 的完整启停条件仍需补齐。

### Weather and Seasons Algorithm

天气状态的更新给天空、主光、风、雾和粒子提供参数。一场雨同时有至少两类可独立验证的图像变化。**Surface wetness** 由 rain intensity、地表位置、top-down occlusion、距离和噪声等算出，先保存为标量（`RT0.G` / `Shadow.y`），随后在 material shading 中改变 gloss 并应用 normal perturbation。原版 `PS 113 / 109 / 145`（`look.wgsl::field_wetness`）与 `PS 33 / 29`（`deferred_light.wgsl::wet_field`）的完整公式如下：

~~~text
// 1. Pre-Shading wetness (PS 113 / 109 / 145)
w       = saturate(cover - world.y + 1.3 - flag * (2 * N.y - 1))
n       = noise(world.xz * 0.5)
k       = 4.0 + 0.03 / (z * tan(fovy / 2))
q       = noise(k * (world.xz + n))
p       = noise(rain_clock + 4.0 * (world.y + 0.5 * q), 0)
fade    = saturate(z / 120.0 - 2.0 / 3.0)            // 80 m -> 200 m
wetness = rain_ratio * (1 - w^3) * (1 - fade) * (0.5 + 0.5 * p)

// 2. Main Pass wet_field (PS 33 / 29)
wet_g   = saturate(2.0 * wetness)                    // 0..0.5 拉高 gloss
wet_n   = saturate(2.0 * wetness - 1.0)              // 0.5..1.0 偏折法线
gloss'  = lerp(gloss, 0.75, wet_g)
N'      = normalize(N + V * rainfall * wet_n * (0.1 + 0.4 * flag))
~~~

其中 `4.0 * world.y` 使同一套噪声在竖直墙面/树干/岩壁上形成沿重力方向下淌的动态水痕，而在水平地面上形成闪烁水膜；水体路径 `PS 141`（`look.wgsl::water_wetness_at`）省去 `+1.3`、法线项与 `world.y`，并额外乘以室内遮罩 `(1 - gsys_user2.y)`。**Rain and snow particles** 来自 particle emitters，有各自的 particle data、textures、depth test 和 blending（近景水花粒子仅覆盖相机附近数米）。雪坡的积雪还涉及资产里已有的地形材质，降雪粒子可单独开关。 [wetness 及其材质消费者](weather.md#114-shadowy-wetness-of-the-pre-shading-programs) · [rain and snow particles 的控制](weather.md#31-rain-and-snow--the-rainsnow-tree) · [雪地材质与降雪](weather.md#12-snow-covered-mainfield-terrain-in-jp-v208)

固定相机与主光，把 wetness 从 0 调到 1，先核对水平路面与竖直墙面的 specular highlights、normals 与檐下干湿分界。再保持地表不变，单独测试 rain and snow particles 的 depth test 和 blending。这样可以保留真正造成视觉变化的计算。现有证据覆盖局部天气转换和雪地，季节是否由独立的全局参数驱动仍待证实。

### PBR and Display Algorithm

本节的 physically based rendering (PBR) 以已核对的地形分支为例。地形以 `N·L` 计算 direct diffuse lighting，specular term 使用 GGX normal distribution 和 Schlick Fresnel，并接受 sun visibility、cloud shadows、environment cubemap 和材质参数。这里取 `L` 为从表面指向主光的单位向量，normal-incidence reflectance F₀ 为 `lerp(0.04, baseColor, metallic)`。地形使用自己的 gloss remapping、ambient light 饱和度和 contour brightening。叶片（`PS 108`/`PS 28`）与水体（`PS 140`/`PS 24`）的公式已由原生 ISA 核对，后续待补齐水体岸线实帧复验以及角色（`chara_*`）和剩余变体的完整对照。 [地形着色公式](wiiu-field-shading.md#ps-32-field_hybrid-main-pass) · [材质分支的研究清单](wiiu-deferred-shading.md#outdoor-material-paths)

在 half resolution 计算的光照数据需要用到 full-resolution shading。已核对的地形路径使用 full-resolution depth 和 normal，根据 half-resolution grid 的 four-tap footprint 调整采样位置，再取 diffuse ambient light、shadow visibility 和 fog。最后和 full-resolution 的 base color、normal、gloss 一起算出 linear HDR。实现时可先用两块深度差很大的表面验证边界。当前证据支持用深度和 encoded normal 的均值参与引导，material class 用于选择绘制分支。 [原版 depth- and normal-guided upsampling 输入和实现对照](wiiu-deferred-shading.md#ssao-depth-and-material-boundaries)

后续的 transparent geometry、particles 和 projected fog 按各自的规则写入或读取 scene color，再进入 display mapping。两张图即使屏幕颜色接近，linear HDR 内也可能有差异。读者可以分别检查后期效果前的 HDR、display mapping 输入和屏幕结果。完整的 transparent material shading 和 post-processing 链属于后续章节。 [原版 display mapping 与相同输入的复验](wiiu-paired-tarrey-3830.md#same-input-display-curve-verification)

### Water Rendering Algorithm

户外水体（`TeraWater` / `field_water`）采用三阶段延迟水体链：G-buffer 写入 3 层 SRT 滚动法线与 6-bit `gloss`（海利亚湖 `0.98824`）；Pre-Shading（`PS 140 / PS 141`）在 Layer 1 保留未雾化水下底色并写入水体天空遮蔽 `Shadow.w` 与雨打湿润度 `Shadow.y`；主水体 Pass（`PS 24 / PS 25`）以 `One * src + SrcAlpha * dst` 合成反射、折射、太阳波光与单层雾化：

~~~text
// 1. Pre-Shading water sky visibility (PS 140) & rain wetness (PS 141)
u       = saturate(0.25 * (cover - world.y))
sky_vis = saturate(lerp(saturate(0.05 * z - 3.5), 1.0, (1 - u)^3))
wet_n   = saturate(2.0 * water_wetness - 1.0)            // cloud_noise authored mip 1

// 2. Rain normal steepening (PS 25) & distance lean (PS 24/25)
n       = normalize(n0 - up * n0.y * 1.6 * rainfall * wet_n)
lean    = 0.5 + 0.5 * saturate(25.0 / (z * tan(fovy / 2)))
leaned  = normalize(vec3(n.x, n.y * lean, n.z))

// 3. Fresnel, sun diffuse/glint, cubemap mirror & single-layer haze
vis     = shadow * sky_vis
f       = (1 - saturate(dot(leaned, V)))^5 * saturate(0.8 + vis)
F       = f + 0.02 * (1 - f)
sun_dif = C * saturate(vis + 0.25) * (1 - (1 - L·H)^5)   // no N·L on water body
diffuse = albedo_dec * (sun_dif * diffuse_gain + cube(n0, 3.0) * (1 - f))
mirror  = cube(sphere_project(P, reflect(-V, n), |P| + 200), 3.0 - 3.0 * gloss)
glint   = C * vis * r^4 * F_LH * 0.25 * D_GGX * G_Smith * N·L * cloud_ratio
out     = fog + s * (diffuse_enc + mirror * F + glint) + s^2 * behind * (1 - opacity)
~~~

Phase 2 海利亚湖 6 帧实测（`Water 1`: `8699` 雷雨 `6.98` / `9648` 晴 `11.38` / `10525` 黄昏 `10.93`；`Water 2`: `13531` 晚霞 `14.60` / `18691` 夜 `6.04` / `31913` 黎明暴雨 `6.68`）证实：`PS 141` 必须从 `cloud_noise` authored mip 1 采样（mip 0 首行后半段为 0，错采会导致暴雨湖面变成“死水”）；`PS 25` 对反射与高光使用 `n_rain` 但漫反射 cubemap LOD 3 仍保留 `n0`。 [水体变体与 SRT 复验](wiiu-water-variants.md) · [9648 天空反射与 Bloom 分离](water1-sky-reflection.md)

## GPU Pass 耗时与带宽画像（`frame9648.rdc` · RTX 4080）

通过 RenderDoc `EventGPUDuration` 计数器对 `frame9648.rdc`（Wii U JP v208、零图形包、`1280×720` 海利亚湖晴天，完整覆盖天空 LUT、动态 Cubemap、三层级联阴影、地形/实体/水体 G-buffer、半分辨率 Expand/SSAO、Pre-Shading、水体合成、云雾与 4-Layer Bloom）实测 174 个 Pass，总 GPU 耗时 **`6.31 ms`**（6312.9 µs，下表覆盖 99.98%）：

| 渲染阶段 | EID 区间 | GPU 耗时 (µs) | 占比 | Draw 数 | 典型 RT 规格与单帧理论带宽亮点 |
| --- | --- | ---: | ---: | ---: | --- |
| **0. GamePad / 帧前准备 & Sky LUT** | `0..312` | `264.2` | `4.2%` | `41` | `256² RGBA16F` Sky LUT + `864×480` GamePad 副屏 |
| **1. 动态单探针 Cubemap 更新** | `313..884` | `223.2` | `3.5%` | `155` | `64×64 R11G11B10F`（每面仅 16 KB，逐帧轮换更新 1–2 面） |
| **2. Opaque 深度预通 + G-buffer** | `885..3099` | `1617.9` | `25.6%` | `567` | `1280×720` MRT：`R8G8 + RGBA8s + RGBA8 + D24/R32F`（14 B/px ≈ 12.9 MB） |
| **3. 半分辨率深度 / NLD & 材质分类** | `3100..3262` | `356.4` | `5.6%` | `10` | `640×368 R32F` + `1280×720 R8G8` class/guide |
| **4. 3 层级联阴影 (LiSPSM)** | `3263..5085` | `421.9` | `6.7%` | `523` | `720×720 D16` × 3（2 B/px，3 层合计仅 ~3.1 MB） |
| **5. 半分辨率 Expand (Shadow+SSAO) & LightAnalyzer** | `5086..5217` | `199.7` | `3.2%` | `15` | `640×368 RGBA8` + 逐级归约至 `2×2` |
| **6. 低分辨率体积云 / 遮蔽** | `5218..6056` | `417.8` | `6.6%` | `281` | `192×96 R16F` / `128×48 R16F` 降采样渲染 |
| **7. 半分辨率 Pre-Shading** | `6057..6276` | `194.6` | `3.1%` | `22` | `640×368` 5-MRT（环境光 + 三层雾 + 湿润度，¼ 像素量） |
| **8. 水体 G-buffer + 全分辨率主延迟合成** | `6277..7457` | `1091.6` | `17.3%` | `259` | `1280×720 R11G11B10F`（4 B/px HDR，地形/实体/水体合并输出） |
| **9. 后不透明特效 / 云层 / 雾粒子** | `7458..8046` | `411.6` | `6.5%` | `31` | `640×368 RGBA16F` + `1280×720 R11G11B10F` |
| **10. 4-Layer Bloom + Display Mapping** | `8047..8667` | `588.8` | `9.3%` | `71` | 50 个小 Pass（可分离高斯金字塔 + `R10G10B10A2` 输出） |
| **11. HUD / 小地图 / UI 叠加** | `8668+` | `524.3` | `8.3%` | `171` | `1280×720 R10G10B10A2` + `192×192` 小地图 |

**面向地图引擎 / Unity 移植的架构启示**：
1. **半分辨率 Pre-Shading 性价比极高**：Expand（3 层阴影 PCF + SSAO）与 Pre-Shading（Cubemap 漫反射 + 三层大气雾 + 雨打湿润度）合计仅占 **`6.3%`**（`0.39 ms`），比全分辨率延迟照明节省约 75% 片段着色与带宽开销。
2. **动态 `64²` 单探针 Cubemap（`3.5%`）+ `720² D16` 120 m LiSPSM 阴影（`6.7%`）**：用不到 10% 的帧时间同时解决昼夜动态全局光、水面反射与中近景阴影，远景无缝交给 `2000×1600 BC1` 静态 `solar_irradiation`。
3. **现代 GPU 上的最大可优化点在 Bloom（`9.3%` / 50 passes）**：Wii U 拆分了大量小分辨率渲染 Pass，在现代引擎里合并为 Compute Shader 金字塔可压至 `< 2%`。
