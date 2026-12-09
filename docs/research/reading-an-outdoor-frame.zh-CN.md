# 从一帧读懂《旷野之息》的户外渲染

这篇正文从一帧的输入讲到最终图像。目标是把每项技术写到可以独立实现的程度。读者应能看清用什么数据、在哪个空间计算、输出给哪一步，以及怎样用合成场景验收。研究基准是 Wii U 日版 v208。Cemu Vulkan 里的事件号、color attachment slot 和 Bevy 的实现检查点集中在[抓帧与实现附录](outdoor-frame-evidence.zh-CN.md)。

## 一帧的全景

先把画面想成三个问题。相机看见了什么表面？这些表面收到多少 direct and indirect lighting？表面的光经过空气和 display mapping 后，还剩下什么？

~~~mermaid
flowchart LR
    E["时刻、气候、天气<br/>太阳、月亮、风与雾参数"] --> K["Sky and clouds<br/>visible sky, atmospheric scattering LUT"]
    E --> S["Cascaded shadow maps (CSMs)<br/>从光源看谁挡住光"]
    E --> W["Rain intensity"]
    E --> Q["Rain and snow particles"]
    M["Scene geometry and materials"] --> G["Visible surfaces<br/>camera depth, material data, normals"] --> V["Sun visibility and terrain AO"]
    M --> S
    S --> V
    M --> C
    K --> C["Environment cubemap<br/>incremental updates, temporal history"]
    C --> A["LightAnalyzer<br/>ambient lighting controls"]
    V -->|"sun visibility"| A
    G --> P["Half-resolution pre-shading<br/>ambient light, fog, wetness, upsampling guides"]
    V --> P
    A --> P
    K --> P
    W --> P
    G --> H["Full-resolution material shading<br/>linear scene HDR"]
    P --> H
    C --> H
    K --> H
    H --> F["Fog effects, transparency, particles<br/>display mapping"]
    Q --> F
~~~

箭头表示数据依赖。图中的材质主链以户外地形为例，树叶、角色和水有各自的着色分支。天空既能被相机直接看见，又能通过 environment cubemap 影响不朝向天空的表面。雨则同时改变空气里的粒子、地表材质和光照环境。environment cubemap、天气过渡和粒子都有历史，相同的相机、时钟和天气标签只能固定一部分输入。 [地形与其他材质的路径](wiiu-deferred-shading.md#outdoor-material-paths) · [environment cubemap 的连续帧记录](wiiu-deferred-shading.md#live-face-refresh-across-consecutive-wii-u-frames) · [天气状态的变化规则](weather.md#22-how-the-concentrations-are-chased-fact-weather_calc-0x03667d20)

## 1. Geometry and Materials | 先确定谁占据像素

G-buffer 可以理解成一张给后续着色用的表。每个像素先确定相机能看到的最近表面，再记录 base color、normal、material class 及材质参数。用 camera projection 和 camera depth 重建 view-space position。material class 用于选择后续的 shading path，surface normal 给出表面朝向。用 alpha test 的几何先丢弃透明区域，再写深度和材质。grass card 因此也能成为 SSAO 的 occluder。 [地形、树叶和角色的材质路径](wiiu-deferred-shading.md#outdoor-material-paths) · [草丛深度复验](outdoor-frame-evidence.zh-CN.md#2-screen-space-ambient-occlusion-ssao--先问深度是谁写的)

地形还要解决 tile seams 和连续的 material blending。原版追到两层高度在 tile 边缘插值，以及一个地表像素从 material map 选出两个材质，再从 texture array 读取和混合 base color、normal 和 gloss。前者决定轮廓和深度，后者决定着色。实现时要区分 color textures 和 data textures。base color 转换到 linear color space 参与着色，normal slopes 和 gloss 的采样保持线性。两个材质在哪些像素需要沿用之前绘制的数据，已有局部复验，完整的 shader variant selection 和地形资产生成还需要单独补齐。 [地形高度与材质输入](wiiu-field-shading.md#terrain-mesh-transitions-and-material-inputs) · [地形材质混合复验](wiiu-field-shading.md#live-terrain-material-sample-in-frame-3830) · [纹理色彩空间错误的对照](wiiu-fixed-camera-baselines.md#terrain-normalgloss-input-color-space)

## 2. Real-Time Shadows | 计算 direct lighting 的可见度

从一个地表像素开始。从 camera depth 重建位置，按 view-space depth 找到对应的 cascade，再比较它和 shadow caster 在光空间里的深度。近处主要靠实时 shadow maps，远处过渡到 baked shadow。最终输出 **sun visibility**，0 表示完全遮挡，1 表示完全可见。以下公式描述 Wii U JP v208 的 **terrain receiver**。Foliage 和 opaque characters 共用一部分投影输入，各自使用不同的 receiver bias 与过滤规则。 [原版地形 shadow receiver](wiiu-field-shading.md#ps-128-shadows-and-ssao--expand) · [其他 receiver 路径](wiiu-character-shading.md#expand-visibility-for-foliage-and-opaque-characters)

### Cascade splits | 相机这一帧实际使用的范围

令 `viewDepth = -P_view.z`，单位为米。使用运行时提供的近端边界 `s0`、中间边界 `s1` 和最远范围 `R`。户外样本有三张 shadow maps，采样时以两个严格大于比较选层。等于边界时仍使用较近一层。

~~~text
s0 = presetFirstSplit + nearOffset
s1 = lerp(s0, targetFar, splitRatio)
R  = currentFar
cascadeIndex = int(viewDepth > s0) + int(viewDepth > s1)
~~~

对原版主视图更新代码的静态分析显示 `currentFar` 取当帧 `targetFar`。一般更新代码还包含受 flag 和历史容量控制的平滑分支。已追到的户外 preset 中，`presetFirstSplit = 2 m`，`splitRatio = 0.15`，基础 far range 依 scene mode 可取 120、300、50 或 220 m。这里的 preset 和运行时输入都参与计算。以已读回的泰瑞镇晴天样本为例，三个上界约为 **7.79、24.62、120 m**。 [原版运行时范围](wiiu-field-shading.md#main-view-range-selection-in-jp-v208) · [晴天样本的分界和 shadow map 尺寸](wiiu-deferred-shading.md#clear-day-terrain-expand-at-eid-9949)

### Shadow projections | Caster 和 receiver 共用同一组变换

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

### Receiver bias 和 percentage-closer filtering (PCF)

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

### Baked shadow blend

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

### Synthetic fixture | 一块地面、一块遮挡板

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

fixture 采用 `s0=10 m`、`s1=26.5 m`、`R=120 m`，常量 irradiance RGB 为 `(0.5,0.75,1)`，时刻设为 12:30。另有一个 `depthShadowScale=0.2` 的用例，90 m 处预期为 0.031640625。运行 `python tools/research/check_synthetic_field_shadows.py` 可核对这些中间值。这个测试验证 projection 后的比较、cascade 边界、上一层乘法和 blend 顺序。原版 projection builder 的验证走上述多帧矩阵对照。 [合成场景脚本](../../tools/research/check_synthetic_field_shadows.py) · [原版抓帧检查点](outdoor-frame-evidence.zh-CN.md#1-real-time-shadows--三个-cascades-可以采用不同的-projection)

## 3. Terrain SSAO | 根据 camera depth 估计局部遮挡

Screen-space ambient occlusion (SSAO) 通过邻近深度估计接收点受到多少局部遮挡。这里输出 ambient visibility。**1 保留 ambient light，0 表示 AO 最强**。地形的后续着色在 material flag 启用时用它调整 ambient light 强度和饱和度，direct lighting 使用单独的 sun visibility。以下算法对应已复验的 Wii U 户外地形路径。 [四个 depth taps、作用范围和 ambient light 公式](wiiu-field-shading.md#ps-128-shadows-and-ssao--expand) · [地形 ambient light 公式](wiiu-field-shading.md#ps-112-pre-shading-relief)

### 输入与采样

1. 在 half-resolution grid 的 pixel center，对 full-resolution camera depth 取一个样本（point sampling）。将 hardware depth 换算为沿相机前方轴的 linear depth `z`，单位为米。原版这个路径从每个 half-resolution 像素对应的位置取一个深度样本。
2. 按 material classification 选出 terrain receiver，四个 tap 从 scene depth 读取，可以由其他几何写入。用 half-resolution 像素坐标 `(x mod 4, y mod 4)` 取重复的 rotation noise。把两个归一化通道 按 `2 × value − 1` 解码为旋转的 `(cosθ, sinθ)`。
3. 将两组偏移 `A = (−0.0036606, 0.0364835)` 和 `B = (0.0199001, 0.0019967)` 分别旋转，再把两轴都乘以half-resolution viewport 的**高度**得到以 pixel 为单位的偏移。以 receiver 的 pixel center 为起点，取 `+A、−A、+B、−B` 四个 half-resolution linear-depth taps。在回放复算中，point sampling 使用 clamp，将坐标限制在 depth texture 范围内。

[half-resolution depth 的生成](wiiu-deferred-shading.md#half-resolution-depth) · [四点位置与旋转复算](../../tools/research/validate_day_night_stages.py)

### 计算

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

### 验收

先测试四个深度已知的采样点。设 `z = 20 m`、`near = 1 m`、`outerRange = 120 m`，四个邻点均为 20 m 时，AO 为 1。四个邻点均为 19.1 m 时，AO 约为 0.719，写成 8-bit UNORM 后为 183。将范围缩到 20 m 时，同一接收点回到 1。再用一面墙与一块地面生成depth map，同时输出四个实际采样位置和最终 AO，把坐标或深度输入错误与计算错误分开。现有晴昼和晴夜的对照中，使用各自抓帧深度复算的代表样本，与各自的 GPU 输出相差至多 1 个 8-bit 码值。 [原版与独立版深度隔离](wiiu-deferred-shading.md#ssao-depth-source-isolation) · [合成墙的回放验证](wiiu-deferred-shading.md#ssao-depth-and-material-boundaries)

这个测试覆盖地形接收路径。其他材质如何写可见度和遮挡，要按各自的接收公式判断。若追求逐字节一致，还要拿到与原版一致的 rotation noise texture、depth sampling phase 和 UNORM 量化。

## 4. Indirect Lighting | 区分方向信息和全局控制量

**environment cubemap** 保存不同方向来的颜色。地形可以沿 surface normal 读取低频环境颜色，也可以沿 reflection vector 按 gloss 选取 mip 给 specular reflection 使用。已验证的地形输入为 64×64、六面、四个 mip levels。原版部分更新 cubemap，scene geometry capture 与 terrain shading 使用的 cubemap 有各自的更新节奏。后者的更新把新样本按 0.2 混入先前的结果，其余部分保留历史。 [地形 cubemap 的连续帧与滤波](wiiu-deferred-shading.md#live-face-refresh-across-consecutive-wii-u-frames) · [滤波目标与混合](wiiu-deferred-shading.md#live-filter-targets-and-terrain-binding)

**LightAnalyzer** 另做一次 image reduction，给材质提供 ambient lighting controls。原版第一级 image reduction 只读 sun visibility，以 bilinear filtering 采样 sun visibility buffer 水平方向居中的 80%，从 640×360 的 half-resolution 输入得到 64×45 的第一级，再逐级减至 2×2。每一维按向上取整的一半递减，最低为 2。背景分类写入满可见度 1，因此会进入统计。最后一级应用天气相关的 forced-shadow multiplier，再从 2×2 中心读出结果，结合 main-light blend factor 和 environment cubemap 的颜色摘要，生成材质使用的分析表。 [原版归约、背景规则与分析表](wiiu-character-shading.md#the-light-of-the-environment-lightanalyzer--gsys_user4--sem2) · [2×2 输入和最终表读回](wiiu-character-shading.md#clear-day-lightanalyzer-readback-in-frame-3830)

可以分别用固定颜色的 cubemap 和已知分布的sun visibility buffer测试这两条输入链，然后再开启增量更新。完整复现仍要继续追踪 probe 在 world space 中的布置、filtering 使用的临时 render targets 如何初始化，以及环境状态切换时历史如何接续。

## 5. Atmosphere and Day–Night Cycle | 天空和地表共享散射输入

时刻、气候和天气共同决定主光与调色参数。天空和地形雾都能使用 atmospheric scattering lookup table (LUT)。天空沿视线取查表颜色，地表还要根据深度、view direction、world-space height 和场景状态求 fog color 与 transmittance。对本文讨论的地形主路径，可把结果写成下面这个关系。

~~~text
sceneHDR = fogInscattering + transmittance * surfaceLighting
~~~

`fogInscattering` 是空气沿视线贡献的线性 RGB，`transmittance` 是表面光保留的比例。雾更亮或更厚可以分别改变这两项。原版区分 scattering fog、ad hoc fog 和 height fog，projected fog effects 则能在后续阶段再合入 scene HDR。雪景样本还确认 cloud dome 以 world origin 为中心。cloud dome 的空间位置会改变 reflection probe 看到的天空颜色，进而影响雪坡的 indirect lighting。 [sky LUT](wiiu-sky-resources.md#wii-u-v208-shipped-table-and-the-precompute-passes) · [地形雾的原版读回](wiiu-deferred-shading.md#clear-day-atmosphere-in-frame-3830) · [雾公式与参数来源](wiiu-deferred-shading.md#pre-shading-fog-ps-140-read-in-cemu-glsl) · [雪地天空的证据](outdoor-frame-evidence.zh-CN.md#雪地-sky-rendering--cloud-dome-如何影响-indirect-lighting)

做移植验证时，分别输出天空颜色、fog color、transmittance、雾合成前后的 linear HDR。固定几何与相机，只改时刻，就能看到颜色差异首先进入哪张图。full-resolution sky 与 projected fog 的完整启停条件仍需补齐。

## 6. Weather and Seasons | 天气状态、地表材质、粒子各有输入

天气状态的更新给天空、主光、风、雾和粒子提供参数。一场雨同时有至少两类可独立验证的图像变化。**Surface wetness** 由 rain intensity、地表位置、top-down occlusion、距离和噪声等算出，先保存为标量，随后在 material shading 中改变 gloss 并应用 normal perturbation。**Rain and snow particles** 来自 particle emitters，有各自的 particle data、textures、depth test 和 blending。雪坡的积雪还涉及资产里已有的地形材质，降雪粒子可单独开关。 [wetness 及其材质消费者](weather.md#114-shadowy-wetness-of-the-pre-shading-programs) · [rain and snow particles 的控制](weather.md#31-rain-and-snow--the-rainsnow-tree) · [雪地材质与降雪](weather.md#12-snow-covered-mainfield-terrain-in-jp-v208)

固定相机与主光，把 wetness 从 0 调到 1，先核对 specular highlights 和 normals。再保持地表不变，单独测试 rain and snow particles 的 depth test 和 blending。这样可以保留真正造成视觉变化的计算。现有证据覆盖局部天气转换和雪地，季节是否由独立的全局参数驱动仍待证实。

## 7. PBR, Full-Resolution Shading, and Display Mapping | 把各条输入合到同一个像素

本节的 physically based rendering (PBR) 以已核对的地形分支为例。地形以 `N·L` 计算 direct diffuse lighting，specular term 使用 GGX normal distribution 和 Schlick Fresnel，并接受 sun visibility、cloud shadows、environment cubemap 和材质参数。这里取 `L` 为从表面指向主光的单位向量，normal-incidence reflectance F₀ 为 `lerp(0.04, baseColor, metallic)`。地形使用自己的 gloss remapping、ambient light 饱和度和 contour brightening。叶片、角色和水需要逐族补充 transmission、reflection、material selection 和 blending。 [地形着色公式](wiiu-field-shading.md#ps-32-field_hybrid-main-pass) · [材质分支的研究清单](wiiu-deferred-shading.md#outdoor-material-paths)

在 half resolution 计算的光照数据需要用到 full-resolution shading。已核对的地形路径使用 full-resolution depth 和 normal，根据 half-resolution grid 的 four-tap footprint 调整采样位置，再取 diffuse ambient light、shadow visibility 和 fog。最后和 full-resolution 的 base color、normal、gloss 一起算出 linear HDR。实现时可先用两块深度差很大的表面验证边界。当前证据支持用深度和 encoded normal 的均值参与引导，material class 用于选择绘制分支。 [原版 depth- and normal-guided upsampling 输入和实现对照](wiiu-deferred-shading.md#ssao-depth-and-material-boundaries)

后续的 transparent geometry、particles 和 projected fog按各自的规则写入或读取 scene color，再进入 display mapping。两张图即使屏幕颜色接近，linear HDR 内也可能有差异。读者可以分别检查后期效果前的 HDR、display mapping 输入和屏幕结果。完整的 transparent material shading 和 post-processing 链属于后续章节。 [原版 display mapping 与相同输入的复验](wiiu-paired-tarrey-3830.md#same-input-display-curve-verification)

## 怎样知道一个专题已经写到可以移植

一章至少给出输入的单位和坐标空间、公式与边界规则、输出及其消费者、时序和历史，以及一组不依赖游戏素材的验收输入与预期结果。纹理封装、color attachment slot和具体引擎的 Render Graph 节点放在实现笔记里。采样位置、texture filtering、color space 和量化只要会改变结果，就属于算法规格需要注明的条件。

| 专题 | 可以按正文动手验证的部分 | 要补齐才能完整复现原版的部分 |
| --- | --- | --- |
| Real-Time Shadows | 重建 terrain 的三层投影，并用合成几何验证 PCF、cascade selection 和 baked blend | 核对其他 scene modes 的原版 crop / caster bounds、sampler state 和其他 receiver 材质 |
| Terrain SSAO | 用四个预设深度和 half-resolution point sampling 重算 AO | 扩展到其他接收类别前须核对它们的算法与材质规则 |
| Indirect lighting | 固定 cubemap 与sun visibility buffer，分别测试输入与归约 | 补全探针、滤波历史与分析表各项的可移植规格 |
| Atmosphere and Day–Night Cycle | 分别读出天空、fog color、transmittance 和 linear HDR | 补全各层雾的参数与运行时切换规则 |
| Weather and Seasons | 分别测试湿润材质和 Rain and snow particles | 核对天气与季节状态及其对所有渲染分支的影响 |
| PBR and Materials | 先搭地形的 direct lighting、ambient light 和material compositing | 按材质族补齐参数解码、光照公式和测试场景 |

正文中的算法可接入 Bevy 或其他允许自定义着色与 pass 的引擎。先用同一套合成输入比较中间结果，再比较原版抓帧。 [抓帧与实现附录](outdoor-frame-evidence.zh-CN.md) · [各模块的技术笔记](README.md)
