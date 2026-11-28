# 从一帧读懂《旷野之息》的户外渲染

这份笔记面向熟悉编程、想理解实时渲染的人。先看一帧有哪些 GPU 任务，再挑一个像素，追它如何经过纹理、Shader 和渲染目标。

主要证据来自 **Wii U 日版 v208，Cemu 1.26.2f Vulkan，关闭图形包**。事件号仅在对应抓帧内有效。本文标出了独立渲染器的结果。Switch 上的实现与性能需要对应平台的证据。 [复验机位和抓帧信息](wiiu-paired-tarrey-3830.md)

## 0. 一帧怎样从三角形变成画面

~~~mermaid
flowchart LR
    G["不透明几何<br/>材质、颜色、法线、深度"] --> X["半分辨率 Expand<br/>太阳可见性、AO"]
    S["太阳级联阴影图"] --> X
    X --> P["半分辨率 Pre-Shading<br/>光照、雾、透射与重建引导"]
    G --> C["全分辨率按材质合成<br/>场景 HDR"]
    P --> C
    C --> T["后续特效与显示映射"]
~~~

图按主要数据依赖组织，抓帧里还有材质分类、环境立方体更新、透明材质和效果等分支。以地形为例，几何 pass 先记录像素的**材质属性**，预着色准备低分辨率的光照数据，最后按材质类别在全分辨率重建并写入 HDR。深度和法线等信息用于引导采样，降低物体边缘跨到另一侧取错光照的概率。

| 帧 3830 的附件 | 观察到的格式 | 读图时先看什么 |
| --- | --- | --- |
| G-buffer RT0 | RG8 | R 中的材质类别，例如地形是 4 |
| G-buffer RT1 | sRGB RGBA8 | RGB 的基色，A 另有材质语义 |
| G-buffer RT3 | RGBA8 | RGB 的编码法线，A 中打包光泽和标志 |
| 相机深度 | D32 | 构造视空间位置，检查谁挡在前面 |
| 两套材质分类附件 | 半、全分辨率各一份 D16 | 用深度比较筛选要处理的材质类别 |
| 场景 HDR | R11G11B10F | 判断光照和特效，再往后看显示映射 |

在这帧，半分辨率是 **640×360 对 1280×720**，覆盖四分之一的像素位置。整帧帧时还取决于重建、访存、顶点与状态切换。 [原版事件、附件与格式](wiiu-deferred-shading.md#hateno-terrain-buffer-diagnostic)

## 1. 实时阴影 | 同样三层级联，投影方式可以不同

阴影图记录从光源看到的最近遮挡深度。着色时把接收点投影到阴影图，比较双方深度，再对邻域采样进行过滤。研究帧里有三张有效区域为 **720×720** 的 D16 阴影图。从接收 Shader 读出矩阵第四行，可以看到近层的齐次分母是常数，另外两层随位置变化。后两层使用光空间透视变形。

把抓帧矩阵同时接到独立渲染器的投射和接收两侧，可以固定投影变量。夜间仍有一片阴影不同。原版 E5599 的前后深度对比确认，这是一笔角色投射。在 3,109 个满足筛选条件的严重差异样本里，**942 个**的中心投影采样在这一笔后由可见变为遮挡。按三纹素方形邻域筛掉这笔绘制可能影响的样本后，平均绝对误差从 **23.35 降到 11.15 个 8-bit 码值**。这个筛选是一种误差归因，实际阴影过滤有自己的采样位置。 [投影与角色投射复验](wiiu-deferred-shading.md#fixed-camera-projection-and-caster-check)

## 2. SSAO | 先问深度是谁写的

AO 用邻近几何估算环境光被挡住多少。在这里可以检查 **Expand 蓝通道**。用两边抓帧各自的深度复算，日夜代表样本与各自的 GPU 输出都相差至多 **1 个 8-bit 码值**。同一套运算吃到不同深度，可以产生明显不同的接触阴影。

帧 4188 的全分辨率像素 **(492, 442)** 在原版由草卡片写到 **19.44 m**，独立渲染器为 **20.93 m**。原版用了四顶点草卡片。保留原版几何和纹理、去掉裁切前的 **Alpha + 0.2** 后，这笔绘制就没有写入目标点。后续 AO 读到 **20.89 m**，测得接收点的蓝通道由 **0 变为 255**。

再到独立渲染器做反向实验。加上 0.2，甚至完全放行透明裁切后，目标点仍为 20.93 m。投影两边的顶点后，看到原版在裁切前已有六个三角形覆盖这里，独立渲染器的草卡片则没有三角形覆盖像素中心。现在可以分别检查两件事，卡片能否盖住像素，以及像素是否通过透明裁切。 [AO 深度来源](wiiu-deferred-shading.md#ssao-depth-source-isolation) · [裁切对照](wiiu-deferred-shading.md#native-tuft-alpha-bias-ab) · [三角形覆盖对照](wiiu-deferred-shading.md#projected-card-coverage-at-the-ao-blocker)

继续往 CPU 追，Wii U JP v208 生成两套草卡片模板，每套 576 张。一套围绕单个中心作高斯散布，另一套分成八簇。按原算法重算后，两套模板合计 18,432 字节和抓帧顶点缓冲完全一致。挡住目标像素的绘制只提交其中 64 张，因此复现还要查清每块地形选哪套模板、提交哪个索引范围，以及怎么读取地形高度和密度。 [CPU 草卡片生成与验证](wiiu-deferred-shading.md#jp-v208-cpu-cross-card-templates)

## 3. 间接光照 | 把六张面分到不同帧

环境立方体相当于从一个中心看向六个方向，低细节 mip 让环境颜色更加平滑。地形合成所读的立方体是 **64×64，六面、四级 mip**。连续抓帧显示地形读取的资源每帧发布两个面，另一路几何捕获观测到每帧写一面。地形滤波写入使用 **0.2 × 本次采样 + 0.8 × 目的值**，较小临时目标怎样初始化仍在追。

LightAnalyzer 是另一条多级归约的数据流，负责为后续着色提供参数。现场证据说明这两套资源怎样在帧内工作。世界范围的探针布局仍未知。 [立方体更新](wiiu-deferred-shading.md#live-face-refresh-across-consecutive-wii-u-frames) · [滤波目标](wiiu-deferred-shading.md#live-filter-targets-and-terrain-binding) · [LightAnalyzer](wiiu-character-shading.md#clear-day-lightanalyzer-readback-in-frame-3830)

## 4. 大气与昼夜 | 先看 HDR，再看屏幕颜色

可以先用 **雾色 + 透射率 × 表面光照**理解一个地形像素。雾色表示沿视线加入的光，透射率决定表面信号保留多少。泰瑞镇日夜同机位帧中，约 **14 m** 处的透射码值从 215 变到 237，约 **210 m** 处从 149 变到 131，都是 8-bit 码值。

两帧的显示 Shader 和已核对的显示常量一致。进入显示 pass 的 HDR 已变化，所以要先查前面的光照与雾。独立渲染器也跑通了实时粒子驱动的雾遮罩与 HDR 合成，原版浓度与启停条件仍待验证。 [日夜原版读回](wiiu-deferred-shading.md#fixed-camera-clear-day-and-night-in-tarrey-town) · [实时雾对照](wiiu-deferred-shading.md#live-haze-intensity-and-mask-after-the-daynight-comparison)

## 5. 天气 | 地面湿润和空气里的粒子各有输入

雨中和雨后抓帧显示，地形预着色把湿润量写到 **Shadow.G**。约 **80 m** 处的一点从 **184 降到 0**。全分辨率着色随后调整地形与树叶的光泽，在更湿时扰动法线。想解释雨天路面为什么更亮，可以继续追这个通道如何影响高光。两张实帧的光照和雾也有变化，湿润对 HDR 的单独贡献要固定其余输入再测。

雪地材质混合来自瓦片数据。飘雪则以带深度测试的加色绘制进入 HDR，且该笔绘制不写深度。两条链可以分别验证。 [雨中与雨后](weather.md#live-rain-and-post-rain-comparison) · [雪花绘制](eft-shaders.md#live-snowfall-in-frame-123839)

天气还会直接影响阴影的可见性幅度。雨帧的 Expand 和 LightAnalyzer 读取相同的 **0.2** 比例。把这项原版控制接回独立渲染器后，雨天 Expand 红通道的平均误差从 **205.21 降到 1.93 个 8-bit 码值**。雪地白天帧的原版比例为 **1**，说明雪地表面和正在进行的天气状态需要分别核对。 [天气阴影实测](wiiu-fixed-camera-baselines.md#weather-shadow-scale-and-controlled-snow-readback)

## 6. PBR 与材质 | 从一个像素倒查地形混合

地形 Shader 从材质图解出两个材质 ID，再取各自的基色，以及承载法线斜率和光泽数据的组合纹理。在帧 3830，E5681 写入的 **12,062 个变化像素**都属于类别 4。其中 12,059 个的 RT1.A 为 0，另三处保留了此前绘制的部分材质数据。Pixel History 把三处的前一笔写入都追到了 E3529。

这三个例外给了我们一个可独立复验的检查点。按 Shader 的混合权重和量化重算，三个输出字节为 **240、248、252**，与原版回放一致。同一套混合权重也参与基色和编码法线的混合。待验证的是原版变体选择、Wii U 如何访问前序缓冲，以及同一批像素在独立渲染器中的 HDR 输出。 [带公式的地形实验](wiiu-field-shading.md#live-terrain-material-sample-in-frame-3830) · [材质变体](wiiu-material-variants.md)

## 7. 具体特效 | 用事件前后差分找到雾与粒子

已实现一条投影雾路径。它先写 **160×90 遮罩**，再用雾几何与深度引导合进场景 HDR。固定输入的遮罩和雾绘制能精确重现对应目标。独立渲染器也能从实时粒子和天空调色驱动这两段。

录像里的贴地风雾、碎草叶和落地雨花仍待对应到具体绘制。下一步可以挑出效果出现的像素，对相邻事件做差分，再从绑定纹理和顶点数据回查发射器。 [已复验的雾](wiiu-deferred-shading.md#live-haze-intensity-and-mask-after-the-daynight-comparison) · [风带碎叶](eft-shaders.md#wind-blown-ground-haze-and-airborne-debris) · [落地雨花](eft-shaders.md#rain-impacts-on-the-ground)

## 动手读一帧

从帧 3830 的一块交叠地形开始。用 **Pixel History** 找到谁先写基色和深度。切到 E5680、E5681 读取 RT0、RT1、RT3 的原始字节，再切到预着色及 HDR 合成，检查这些字节怎样被消费。想看阴影或 AO 时，把检查对象换成 Expand 的 R 或 B。这样能确定差异首先出在场景几何、输入数据、Shader 运算还是显示。

原始抓帧可以在本机打开。晴天昼夜、晴雨、雪地昼夜和雨中雨后都有登记的固定机位。各章也链接了记录数值和复验方法的技术笔记。 [固定机位基线](wiiu-fixed-camera-baselines.md) · [七项研究清单](wiiu-deferred-shading.md#original-wii-u-capture-checklist) · [研究索引](README.md)
