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

**输入**包括 camera、main light direction、shadow caster、shadow receiver 的位置和 normal，以及远景的 baked occlusion。**输出**是每个采样点的 sun visibility。约定 0 为遮挡，1 为可见。一般的 cascaded shadow mapping 流程是按 camera depth 划分 cascade 的覆盖范围，从光源方向分别绘制 shadow maps，再把 shadow receiver 变换到对应 shadow map 中。使用 percentage-closer filtering (PCF) 时，先逐样本比较深度，再对比较结果加权。 [级联阴影与 PCF 的通用原理](https://learn.microsoft.com/en-us/windows/win32/dxtecharts/cascaded-shadow-maps)

原版户外样本用了三个 cascades。最靠近相机的 cascade 使用 orthographic projection，中、远两个 cascade 使用 light-space perspective warping。cascade splits 由相机和运行时范围决定。相同的 world-space position 在生成和采样 shadow map 时必须使用一致的变换。地形在动态 shadow map 的结果与 baked occlusion 之间混合。foliage 和 opaque characters 是另外两条接收公式的样本，代表走各自共用材质路径的对象。 [级联投影与运行时数据](wiiu-deferred-shading.md#cascade-projections-in-the-two-original-frames) · [远景阴影的昼夜权重](wiiu-field-shading.md#far-shadow-weights-by-time-of-day) · [叶片与不透明角色的接收路径](wiiu-character-shading.md#expand-visibility-for-foliage-and-opaque-characters)

移植时可先给场景一对固定的 shadow caster 和 shadow receiver，分别核对 light-space depth、cascade index 和最终可见度。原版矩阵、PCF taps 与 receiver bias 是复现原版外观的参数。本章给出了算法顺序，详细参数和已验证的材质分支在技术笔记中。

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
| Real-Time Shadows | 分别测试投射变换、cascade selection 与接收可见度 | 把运行时投影范围、filter kernel 和各接收族整理成独立规格 |
| Terrain SSAO | 用四个预设深度和 half-resolution point sampling 重算 AO | 扩展到其他接收类别前须核对它们的算法与材质规则 |
| Indirect lighting | 固定 cubemap 与sun visibility buffer，分别测试输入与归约 | 补全探针、滤波历史与分析表各项的可移植规格 |
| Atmosphere and Day–Night Cycle | 分别读出天空、fog color、transmittance 和 linear HDR | 补全各层雾的参数与运行时切换规则 |
| Weather and Seasons | 分别测试湿润材质和 Rain and snow particles | 核对天气与季节状态及其对所有渲染分支的影响 |
| PBR and Materials | 先搭地形的 direct lighting、ambient light 和material compositing | 按材质族补齐参数解码、光照公式和测试场景 |

正文中的算法可接入 Bevy 或其他允许自定义着色与 pass 的引擎。先用同一套合成输入比较中间结果，再比较原版抓帧。 [抓帧与实现附录](outdoor-frame-evidence.zh-CN.md) · [各模块的技术笔记](README.md)
