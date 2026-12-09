# 从一帧读懂《旷野之息》的户外渲染

这篇正文从一帧的输入讲到最终图像。目标是把每项技术写到可以独立实现的程度。读者应能看清用什么数据、在哪个空间计算、输出给哪一步，以及怎样用合成场景验收。研究基准是 Wii U 日版 v208。Cemu Vulkan 里的事件号、颜色输出槽和 Bevy 的实现检查点集中在[抓帧与实现附录](outdoor-frame-evidence.zh-CN.md)。

## 一帧的全景

先把画面想成三个问题。相机看见了什么表面？这些表面收到多少直接光和间接光？表面的光经过空气和显示映射后，还剩下什么？

~~~mermaid
flowchart LR
    E["时刻、气候、天气<br/>太阳、月亮、风与雾参数"] --> K["天空与云<br/>可见天空、散射查找表"]
    E --> S["级联阴影图<br/>从光源看谁挡住光"]
    E --> W["降雨强度"]
    E --> Q["雨雪粒子"]
    M["场景几何和材质"] --> G["可见表面<br/>相机深度、材质、法线"] --> V["日照可见度与地形 AO"]
    M --> S
    S --> V
    M --> C
    K --> C["环境 cubemap<br/>更新并保留历史"]
    C --> A["LightAnalyzer<br/>环境光控制量"]
    V -->|"日照可见度"| A
    G --> P["半分辨率光照准备<br/>环境光、雾、湿润度、上采样引导"]
    V --> P
    A --> P
    K --> P
    W --> P
    G --> H["全分辨率材质着色<br/>场景线性 HDR"]
    P --> H
    C --> H
    K --> H
    H --> F["后续雾效、透明物和粒子<br/>显示映射"]
    Q --> F
~~~

箭头表示数据依赖。图中的材质主链以户外地形为例，树叶、角色和水有各自的着色分支。天空既能被相机直接看见，又能通过环境 cubemap 影响不朝向天空的表面。雨则同时改变空气里的粒子、地表材质和光照环境。环境 cubemap、天气过渡和粒子都有历史，相同的相机、时钟和天气标签只能固定一部分输入。 [地形与其他材质的路径](wiiu-deferred-shading.md#outdoor-material-paths) · [环境 cubemap 的连续帧记录](wiiu-deferred-shading.md#live-face-refresh-across-consecutive-wii-u-frames) · [天气状态的变化规则](weather.md#22-how-the-concentrations-are-chased-fact-weather_calc-0x03667d20)

## 1. 几何与材质 | 先确定谁占据像素

G-buffer 可以理解成一张给后续着色用的表。每个像素先确定最近可见表面，再记录基础色、法线、材质类别及材质参数。相机的投影和深度可还原视空间位置。材质类别用于选择后续的计算路径，法线负责告诉光照计算表面朝向哪里。用 alpha test 的几何先丢弃透明区域，再写深度和材质。草丛因此也能挡住屏幕空间 AO 的采样。 [地形、树叶和角色的材质路径](wiiu-deferred-shading.md#outdoor-material-paths) · [草丛深度复验](outdoor-frame-evidence.zh-CN.md#2-screen-space-ambient-occlusionssao-先问深度是谁写的)

地形还要解决瓦片接缝和连续的材质过渡。原版追到两层高度在瓦片边缘插值，以及一个地表像素从材质图选出两个材质，再从纹理数组读取和混合基础色、法线与 gloss。前者决定轮廓和深度，后者决定着色。实现时要区分色彩和数据纹理。基础色转换到线性空间参与着色，法线斜率和 gloss 的采样保持线性。两个材质在哪些像素需要沿用之前绘制的数据，已有局部复验，完整的变体选择和地形资产生成还需要单独补齐。 [地形高度与材质输入](wiiu-field-shading.md#terrain-mesh-transitions-and-material-inputs) · [地形材质混合复验](wiiu-field-shading.md#live-terrain-material-sample-in-frame-3830) · [纹理色彩空间错误的对照](wiiu-fixed-camera-baselines.md#terrain-normalgloss-input-color-space)

## 2. 实时阴影 | 计算直接光的可见度

**输入**是相机、主光方向、投影物、接收点位置与法线，以及远景的烘焙遮挡。**输出**是一张日照可见度图。约定 0 为遮挡，1 为可见。一般的级联阴影流程是沿相机深度划分区间，从光源方向分别绘制阴影深度图，再把接收点变换到对应阴影图中。使用 percentage-closer filtering（PCF）时，先逐样本比较深度，再对比较结果加权。 [级联阴影与 PCF 的通用原理](https://learn.microsoft.com/en-us/windows/win32/dxtecharts/cascaded-shadow-maps)

原版户外样本用了三层级联。近层使用正交投影，中、远层使用 light-space perspective warping。分界按当时的相机和运行时范围确定。相同世界点在投射和接收时必须使用一致的变换。地形还把实时结果逐渐过渡到烘焙遮挡。叶片和不透明角色是另外两条接收公式的样本，代表走各自共用材质路径的对象。 [级联投影与运行时数据](wiiu-deferred-shading.md#cascade-projections-in-the-two-original-frames) · [远景阴影的昼夜权重](wiiu-field-shading.md#far-shadow-weights-by-time-of-day) · [叶片与不透明角色的接收路径](wiiu-character-shading.md#expand-visibility-for-foliage-and-opaque-characters)

移植时可先给场景一对固定的遮挡物和接收面，分别核对光空间深度、级联编号和最终可见度。原版矩阵、PCF 采样与接收偏移是复现原版外观的参数。本章给出了算法顺序，详细参数和已验证的材质分支在技术笔记中。

## 3. 地形 SSAO | 根据相机深度估计局部遮挡

Screen-space ambient occlusion（SSAO）通过邻近深度估计接收点受到多少局部遮挡。这里的输出是一个环境光可见度：**1 保留环境光，0 表示 AO 最强**。地形的后续着色在材质标志启用时用它调整环境光强度和饱和度，直射阴影有独立的可见度。以下算法对应已复验的 Wii U 户外地形路径。 [四点采样、作用范围和环境光公式](wiiu-field-shading.md#ps-128-shadows-and-ssao--expand) · [地形环境光公式](wiiu-field-shading.md#ps-112-pre-shading-relief)

### 输入与采样

1. 在半分辨率像素中心，对全分辨率相机深度做点采样。将硬件深度换算为沿相机前方轴的线性深度 `z`，单位为米。原版这个路径从每个半分辨率像素对应的位置取一个深度样本。
2. 按材料分类选出地形接收点，其四个邻居从场景深度读取，可以由其他几何写入。用半分辨率像素坐标 `(x mod 4, y mod 4)` 取周期性旋转数据。把归一化的两个通道按 `2 × value − 1` 解码为旋转的 `(cosθ, sinθ)`。
3. 将两组偏移 `A = (−0.0036606, 0.0364835)` 和 `B = (0.0199001, 0.0019967)` 分别旋转，再把两轴都乘以有效半分辨率的**高度**得到像素偏移。以接收点的像素中心为起点，取 `+A、−A、+B、−B` 四个半分辨率线性深度样本。在回放复算中，点采样坐标钳在该深度图范围内。

[半分辨率深度的生成](wiiu-deferred-shading.md#half-resolution-depth) · [四点位置与旋转复算](../../tools/research/validate_day_night_stages.py)

### 计算

下面用米表达已对照的归一化深度公式。`near` 为近裁面距离，`outerRange` 为当前最外级联边界，`sat` 把数值限制到 [0, 1]。式中 `q` 是带偏置的接收点深度。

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

先测试四个深度已知的采样点。设 `z = 20 m`、`near = 1 m`、`outerRange = 120 m`，四个邻点均为 20 m 时，AO 为 1。四个邻点均为 19.1 m 时，AO 约为 0.719，写成 8-bit UNORM 后为 183。将范围缩到 20 m 时，同一接收点回到 1。再用一面墙与一块地面生成深度图，同时输出四个实际采样位置和最终 AO，把坐标或深度输入错误与计算错误分开。现有晴昼和晴夜的对照中，使用各自抓帧深度复算的代表样本，与各自的 GPU 输出相差至多 1 个 8-bit 码值。 [原版与独立版深度隔离](wiiu-deferred-shading.md#ssao-depth-source-isolation) · [合成墙的回放验证](wiiu-deferred-shading.md#ssao-depth-and-material-boundaries)

这个测试覆盖地形接收路径。其他材质如何写可见度和遮挡，要按各自的接收公式判断。若追求逐字节一致，还要拿到与原版一致的旋转纹理、深度采样相位和 UNORM 量化。

## 4. 间接光照 | 区分方向信息和全局控制量

**环境 cubemap** 保存不同方向来的颜色。地形可以沿法线读低细节的环境颜色，也可以沿反射方向按 gloss 选取 mip 给镜面反射使用。已验证的地形输入为 64×64、六面、四级 mip。原版部分更新 cubemap，环境几何捕获与地形消费的 cubemap 有各自的更新节奏。后者的更新把新样本按 0.2 混入先前的结果，其余部分保留历史。 [地形 cubemap 的连续帧与滤波](wiiu-deferred-shading.md#live-face-refresh-across-consecutive-wii-u-frames) · [滤波目标与混合](wiiu-deferred-shading.md#live-filter-targets-and-terrain-binding)

**LightAnalyzer** 另做一次图像归约，给材质提供环境光控制量。原版第一轮只读日照可见度，以双线性过滤采样可见度图水平中央的 80%，从 640×360 的半分辨率源得到 64×45 的第一级，再逐级减至 2×2。每一维按向上取整的一半递减，最低为 2。背景分类写入满可见度 1，因此会进入统计。最后一级应用天气相关的强制阴影系数，再从 2×2 中心读出结果，结合主光切换系数和环境 cubemap 的颜色摘要，生成材质使用的分析表。 [原版归约、背景规则与分析表](wiiu-character-shading.md#the-light-of-the-environment-lightanalyzer--gsys_user4--sem2) · [2×2 输入和最终表读回](wiiu-character-shading.md#clear-day-lightanalyzer-readback-in-frame-3830)

可以分别用固定颜色的 cubemap 和已知分布的可见度图测试这两条输入链，然后再开启增量更新。完整复现仍要继续追踪探针在世界中的布置、滤波临时目标初始化，以及环境状态切换时历史如何接续。

## 5. 大气与昼夜 | 天空和地表共享散射输入

时刻、气候和天气共同决定主光与调色参数。天空和地形雾都能使用散射 lookup table（LUT）。天空沿视线取查表颜色，地表还要根据深度、视线方向、世界高度和场景状态求雾色与透射率。对本文讨论的地形主路径，可把结果写成下面这个关系。

~~~text
sceneHDR = fogInscattering + transmittance * surfaceLighting
~~~

`fogInscattering` 是空气沿视线贡献的线性 RGB，`transmittance` 是表面光保留的比例。雾更亮或更厚可以分别改变这两项。原版区分散射雾、ad hoc fog 和高度相关的雾，投影雾效则能在后续阶段再合入场景 HDR。雪景样本还确认云穹以世界原点为中心。云穹的空间位置会改变反射探针看到的天空颜色，进而影响雪坡的间接光。 [天空 LUT](wiiu-sky-resources.md#wii-u-v208-shipped-table-and-the-precompute-passes) · [地形雾的原版读回](wiiu-deferred-shading.md#clear-day-atmosphere-in-frame-3830) · [雾公式与参数来源](wiiu-deferred-shading.md#pre-shading-fog-ps-140-read-in-cemu-glsl) · [雪地天空的证据](outdoor-frame-evidence.zh-CN.md#雪地天空--云穹的位置会改变雪坡的间接光)

做移植验证时，分别输出天空颜色、雾色、透射率、雾合成前后的线性 HDR。固定几何与相机，只改时刻，就能看到颜色差异首先进入哪张图。全尺寸天空与局部投影雾的完整启停条件仍需补齐。

## 6. 天气与季节 | 天气状态、地表材质、粒子各有输入

天气状态的更新给天空、主光、风、雾和粒子提供参数。一场雨同时有至少两类可独立验证的图像变化。**地表湿润度**由降雨强度、地表位置、高度遮挡、距离和噪声等算出，先保存为标量，随后在材质着色中改变 gloss 并扰动法线。**雨滴与雪花**来自发射器，有各自的粒子、贴图、遮挡和混合。雪坡的积雪还涉及资产里已有的地形材质，降雪粒子可单独开关。 [湿润度及其材质消费者](weather.md#114-shadowy-wetness-of-the-pre-shading-programs) · [雨雪粒子的控制](weather.md#31-rain-and-snow--the-rainsnow-tree) · [雪地材质与降雪](weather.md#12-snow-covered-mainfield-terrain-in-jp-v208)

固定相机与主光，把湿润度从 0 调到 1，先核对高光和法线。再保持地表不变，单独测试雨雪粒子的深度测试和混合。这样可以保留真正造成视觉变化的计算。现有证据覆盖局部天气转换和雪地，季节是否由独立的全局参数驱动仍待证实。

## 7. PBR、全分辨率着色与显示 | 把各条输入合到同一个像素

此处的 PBR（physically based rendering）先从 **地形已核对的分支**讲起。地形以 `N·L` 计算直接漫反射，镜面项使用 GGX 法线分布和 Schlick Fresnel，并接受直接光可见度、云影、环境 cubemap 和材质参数。这里取 `L` 为从表面指向主光的单位向量，基础 Fresnel 反射率为 `lerp(0.04, baseColor, metallic)`。地形有自己的 gloss 映射、环境光饱和度和轮廓增亮。叶片、角色和水需要逐族补充透光、反射、材质选择与混合。 [地形着色公式](wiiu-field-shading.md#ps-32-field_hybrid-main-pass) · [材质分支的研究清单](wiiu-deferred-shading.md#outdoor-material-paths)

在低分辨率准备的光照数据需要回到全分辨率。已核对的地形路径使用原像素的深度和法线，对半分辨率的四点足迹调整采样位置，再取漫反射环境光、阴影和雾。最后和全分辨率的基础色、法线、gloss 一起算出线性 HDR。实现时可先用两块深度差很大的表面验证边界。当前证据支持用深度和编码法线均值参与引导，材质类别用于选择绘制分支。 [原版上采样输入和实现对照](wiiu-deferred-shading.md#ssao-depth-and-material-boundaries)

后续透明几何、粒子和投影雾按各自的规则写入或读取场景色，再进入显示映射。两张图即使屏幕颜色接近，线性 HDR 内也可能有差异。读者可以分别检查后期效果前的 HDR、显示映射输入和屏幕结果。完整的透明材质和后处理链属于后续章节。 [原版显示映射与相同输入的复验](wiiu-paired-tarrey-3830.md#same-input-display-curve-verification)

## 怎样知道一个专题已经写到可以移植

一章至少给出输入的单位和坐标空间、公式与边界规则、输出及其消费者、时序和历史，以及一组不依赖游戏素材的验收输入与预期结果。纹理封装、RT 槽号和具体引擎的 Render Graph 节点放在实现笔记里。采样位置、过滤方式、颜色空间和量化只要会改变结果，就属于算法规格需要注明的条件。

| 专题 | 可以按正文动手验证的部分 | 要补齐才能完整复现原版的部分 |
| --- | --- | --- |
| 实时阴影 | 分别测试投射变换、级联选择与接收可见度 | 把运行时投影范围、过滤核和各接收族整理成独立规格 |
| 地形 SSAO | 用四个预设深度和半分辨率点采样重算 AO | 扩展到其他接收类别前须核对它们的算法与材质规则 |
| 间接光照 | 固定 cubemap 与可见度图，分别测试输入与归约 | 补全探针、滤波历史与分析表各项的可移植规格 |
| 大气与昼夜 | 分别读出天空、雾色、透射率和线性 HDR | 补全各层雾的参数与运行时切换规则 |
| 阴晴雨雪与四季 | 分别测试湿润材质和雨雪粒子 | 核对天气与季节状态及其对所有渲染分支的影响 |
| PBR 与材质 | 先搭地形的直接光、环境光和材质合成 | 按材质族补齐参数解码、光照公式和测试场景 |

正文中的算法可接入 Bevy 或其他允许自定义着色与 pass 的引擎。先用同一套合成输入比较中间结果，再比较原版抓帧。 [抓帧与实现附录](outdoor-frame-evidence.zh-CN.md) · [各模块的技术笔记](README.md)
