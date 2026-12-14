# 从一帧读懂《旷野之息》的户外渲染

这篇正文从一帧的输入讲到最终图像。目标是把每项技术写到可以独立实现的程度。读者应能看清用什么数据、在哪个空间计算、输出给哪一步，以及怎样用合成场景验收。研究基准是 Wii U 日版 v208。Cemu Vulkan 里的事件号、color attachment slot 和 Bevy 的实现检查点集中在[抓帧与实现附录](outdoor-frame-evidence.zh-CN.md)。

材质主线可以分两次读。先看[第 1 节 Material Evaluation](#material-evaluation)，再看[第 7 节 Lighting and Composition](#lighting-composition)。需要复查 BFRES、GPU 程序、实帧和 Rust 代码时，打开[材质实现附录](material-architecture.zh-CN.md)。[文档来源索引](provenance.zh-CN.md)区分上游与 fork 的贡献。

## 阅读前先记住的四个约定

1. **分辨率分级**：主渲染与最终输出为 `1280×720`；阴影/AO（`Expand`）与低频光照/雾（`Pre-Shading`）跑在半分辨率 `640×360`（像素数降为 1/4）；体积雾遮罩（`VolumeMask`）跑在 `160×90`。
2. **色彩空间严格分层**：所有光照、反射与雾计算都在 **linear HDR（`R11G11B10F`）** 中完成，直到帧尾 display mapping 才映射到 10-bit / 8-bit sRGB 屏幕色；采样贴图时严格区分 color texture（sRGB 解码）与 data texture（如 `MaterialCmb` 保持 `UNORM` 线性解码）。
3. **坐标系与深度**：世界空间为右手 Y-up，文中 `viewDepth = -P_view.z` 单位均为米。Wii U 原版深度缓冲为 forward depth（近 `0` 远 `1`），Bevy 独立渲染器为 reverse-Z（近 `1` 远 `0`），跨实现对比时需做等价换算。
4. **多帧历史**：environment cubemap（`0.2/0.8` 时间混合）、天气浓度过渡与粒子系统都带历史状态，因此“同机位 + 同时刻 + 同天气名”只能固定一部分输入。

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

箭头表示数据依赖。图中的材质主链以户外地形为例，树叶、角色和水有各自的着色分支。天空既能被相机直接看见，又能通过 environment cubemap 影响不朝向天空的表面。雨则同时改变空气里的粒子、地表材质和光照环境；受上文第 4 条多帧历史影响，跨帧对比时需同步记录这些历史状态。 [地形与其他材质的路径](wiiu-deferred-shading.md#outdoor-material-paths) · [environment cubemap 的连续帧记录](wiiu-deferred-shading.md#live-face-refresh-across-consecutive-wii-u-frames) · [天气状态的变化规则](weather.md#22-how-the-concentrations-are-chased-fact-weather_calc-0x03667d20)

<a id="material-evaluation"></a>

## 1. Geometry and Materials | 先确定谁占据像素

**一棵树需要几种光照算法？** 观察树干、树冠和脚边的草。树干和岩石可以从完全不同的纹理得到表面颜色，随后共享一条光照路径。树冠需要单独处理逆光透射。草也会随风摆动，却可以沿用岩石的路径，只关闭其中的 SSAO 和 rim lighting。

这三个例子给出了划分材质系统的一条实用原则。**把“如何得到表面属性”和“拿这些属性怎样算光”分开。** 本节先讲前半段。到[第 7 节](#lighting-composition)再把光照、雾和表面合起来。

### 1.1 Material Evaluation | 物体名称能告诉 Shader 什么

假设要把一段石桥和一截树干画进同一帧。石桥可能需要两层纹理和一张过渡 mask，树干可能只需要一个 UV 和一张 normal map。让光照阶段处理这些差异，就得让它也知道贴图布局和过渡规则。更直接的做法是在表面可见时就求出光照需要的量。

| 决策 | 需要确定的内容 |
| --- | --- |
| Material Instance | 当前使用哪些纹理、参数和 UV transform？ |
| Shader Variant | 此次绘制要执行哪些操作，例如 alpha test、双层混合或 skinning？ |
| Material ID | 当前采样位置要查哪条材质记录，或哪一层 texture array？ |
| Lighting Class | 这个像素交给哪套光照计算？路径内部还要读取哪些 flags？ |

这里用四个术语区分职责。引擎可以用不同的数据结构表达它们。比如两种岩石的纹理层不同，只要输出相同含义的表面量，后面的光照就可以共用。反过来，同一棵树的树干和叶片可以写出不同的 Lighting Class。

### 1.2 Visibility and Sampling | 从 Geometry 到可见表面

**先决定覆盖。** 对不透明表面，使用 camera depth 确定最近可见位置。对带孔隙的 grass card，alpha test 应在每条需要相同覆盖的路径上使用一致的 UV、LOD 和阈值。否则，颜色里看到的是草叶，深度里却可能留下一整张矩形卡片。后面的 SSAO 就会把空隙也算成遮挡。

**再决定怎样采样。** 以两层 terrain 为例。先处理相邻 LOD tile 的高度过渡（height geomorphing），再取出两条 Material ID 和相应的权重。ID 是离散索引。两条记录的编号为 2 和 8 时，50% 的过渡不应变成查找第 5 条记录。应按索引各自采样，再混合求得的表面量。

以下伪代码展示最小的双层混合。`w` 是已经求好的权重，实际可受坡度、纹理高度或顶点 mask 影响。两组 normal 需先变换到同一坐标系，这里假定它们朝向同一半球。

```glsl
vec3 A = mix(albedo0_linear, albedo1_linear, w);
vec3 N = normalize(mix(normal0_view, normal1_view, w));
```

颜色纹理按其标记做 sRGB decode，再参与 linear blending。Normal、gloss、权重和索引属于 data texture，不要套用 sRGB 曲线。拿纯黑和纯白做测试，等权混合后应得到线性值 0.5。只做标准 sRGB encode、没有曝光或 tone mapping 时，显示编码约为 0.735。这是检查混合空间的简单办法。

### 1.3 G-buffer | 给后续 Pass 留下什么

普通不透明表面通常需要 albedo、normal、gloss、metal 和路径标记。这里约定 normal 在 view space，后续若采样 world-space environment cubemap，应先统一方向所在的空间。Depth 可用于重建位置。**同一块存储空间可以随 Lighting Class 改变解释**，例如叶片需要标记 transmission，普通表面可能把相应的精度留给其他量。

这时再看草。能否接受 rim lighting 与采用哪条主要光照路径是两个独立问题。一个 flag 就能表达前者，无须给每种植物都分配一种新的 Shading Model。水面则不同。计算 refraction 还要取得水下场景的颜色和深度，增加一个材质参数无法解决这项 Pass 依赖。

**移植检查。** 给两块朝向相同的测试面绑定同一份 Material Instance，固定光照、位置和观察方向，只改资产名称。预期光照不变。再保持 gloss 不变，切换一个控制 rim lighting 的 flag。在掠射角下检查 rim 分量和解码后的 gloss，后者应保持不变。

[材质实现附录 · FMAT 与 Shader Variant](material-architecture.zh-CN.md#variant-selection) · [G-buffer 位布局与实帧](material-architecture.zh-CN.md#material-packing) · [地形混合算法](outdoor-frame-evidence.zh-CN.md#geometry-and-materials-algorithm)

![地形小场景，两个不同精度的瓦片在接缝处过渡](../demos/previews/geometry-materials.png)

[打开 Geometry & Materials 交互实验](https://zhumj1231.github.io/botw-renderer/geometry-materials/)

## 2. Real-Time Shadows | 计算 direct lighting 的可见度

主光（太阳/月亮）使用三层 `720×720 D16` Cascaded Shadow Maps (CSMs)：近层用 orthographic projection，中远两层用 light-space perspective shadow maps (LiSPSM) 提高近景 texel 利用率。在 half-resolution `Expand` pass 中，terrain receiver 先按 view-space depth 与法线做 receiver bias 偏移，再经 4-tap PCF（中远层在非全亮时额外乘上一层中心采样）求动态阴影，最后在远景平滑过渡到按时间权重加权的 world-space baked irradiance shadow，并乘以天气相关的 `depthShadowScale`（如雨天 `0.2`）。[算法公式与合成验收](outdoor-frame-evidence.zh-CN.md#1-real-time-shadows--三个-cascades-可以采用不同的-projection)

![Field Shadows 小场景，一块悬空遮挡板投影到地面，小人位于阳光和阴影的交界处](../demos/previews/field-shadows.png)

[打开 Field Shadows 交互实验](https://zhumj1231.github.io/botw-renderer/field-shadows/)

## 3. Terrain SSAO | 根据 camera depth 估计局部遮挡

Terrain SSAO 在 `Expand` pass 与阴影并行计算，输出 ambient visibility（`1` 保留全部 ambient light，`0` 表示遮挡最强）供后续 ambient 强度与饱和度调节使用。它对 full-resolution `D32` depth 做 half-resolution point sampling 得到线性深度 `z`，用 `4×4` rotation noise 旋转两组偏移并按 viewport 高度缩放，读取四个邻域深度后通过双对对称 falloff 汇总遮挡；因此草丛与小石块是否写入深度缓冲，会直接改变地面的 contact shadow。[深度来源排查与 SSAO 公式](outdoor-frame-evidence.zh-CN.md#2-screen-space-ambient-occlusion-ssao--先问深度是谁写的) · [算法要点](outdoor-frame-evidence.zh-CN.md#terrain-ssao-algorithm)

![SSAO 小场景，墙角附近的地面像素标出四个深度采样点](../demos/previews/terrain-ssao.png)

[打开 Terrain SSAO 交互实验](https://zhumj1231.github.io/botw-renderer/terrain-ssao/)

## 4. Indirect Lighting | 相机中心动态单探针与全局自适应控制

《旷野之息》的户外没有在世界里预摆一张密集的静态 Light Probe 网格，而是采用**“单探针实时动态 cubemap + `LightAnalyzer` 全局自适应表 + 远景半球过渡”**的三层混合间接光架构：

| 层次 | 空间排布与尺寸 | 更新机制与作用 |
| --- | --- | --- |
| **动态环境探针 (`gsys_cube_map`)** | **单个动态探针**（原点放在主相机 `LookAt` 注视点 `eye + forward * d` 附近——即主角所在位置、相当于导航视角中的自车位置，而非贴在相机 `eye` 处以避免贴墙穿帮，并带缓动 easing；6 个正交面共用同一探针原点，渲染相机裁剪面 `near 0.1 m / far 300 m`，分辨率 `64×64×6`、4 级 mip） | 仅绘制地形、带 `gsys_cube_map` 标记的静态物体与世界原点云穹；每帧分摊渲染 1 个 raw 面，滤波端每帧刷新 2 个面并以 `0.2 × 新样本 + 0.8 × 历史` 平滑。近中景沿法线查 mip 3（`8×8`）算 diffuse，沿反射向量按 `mip = 3 − 3·gloss` 算 specular |
| **`LightAnalyzer` 控制表 (`gsys_user4`)** | 屏幕空间规约生成的 **`12×1 R11G11B10F` 全局纹理**（记其 12 个 texel 为 `T[0]..T[11]`，每个 texel 存一组 `RGB` 控制项） | 把画面中央 80% 的 `Expand.R`（sun visibility）从 `640×360` 逐级规约到 `2×2`，结合 cubemap 均值输出 12 组控制参数：地形/树叶 ambient 增益（`T[1]`）、**远景 hemispheric ambient（上下半球光 `T[2,3]`）**、角色渐变环境光（`T[4,5]`）、**无色防反馈均值（achromatic anti-feedback `T[6,7]`）**与特效环境光（`T[8,9]`） |
| **局部遮挡与室内辅助** | 局部光源自带 `3×3×6 R8_UNORM` `ray_cube`；室内另有 `hemi_inner` | `ray_cube` 记录光源周围 `20 m` 内的最近遮挡距离（用于路灯防穿墙/灯座自遮挡，不是颜色探针） |

这套三层设计有两个非常精巧的工程解法：
- **为什么远景要切到上下半球光（`T[2,3]`）**：`T[2]` 代表上半球天空色、`T[3]` 代表下半球地面反弹色，按世界法线 `N.y` 在两者间插值。由于动态 cubemap 只有单个探针且跟着主角走，若 150 m 外的远山也采主角脚边的 cubemap，主角一进树荫或贴近红墙，远山就会跟着穿帮变黑或偏色；因此在 `50–150 m` 平滑退化为全局通用的 hemispheric ambient `T[2,3]`。
- **为什么需要无色防反馈均值（`T[6,7]`）**：渲染动态 cubemap 自身 6 个面时画面里同样包含地形；如果这 6 个面的地形直接采上一帧的彩色 cubemap 当 ambient，就会形成正反馈回路（草地写绿光进 cubemap → 下一帧草地被照得更绿更亮 → 几帧后偏色甚至过曝）。`LightAnalyzer` 把环境均值去饱和成 `R = G = B` 的灰度亮度并限幅写入 `T[6,7]`，专供 cubemap 渲染阶段使用，既保留昼夜明暗又彻底切断色彩正反馈。

这套设计在 Wii U 的低预算下实现了全昼夜、全天气无缝变化的全局间接光；待补齐的边界主要是长距离瞬移时的 cubemap 重置策略，以及神庙/室内是否存在独立静态探针切换。[Cubemap 分帧更新、`LightAnalyzer` 12×1 全表与未闭合问题](outdoor-frame-evidence.zh-CN.md#3-indirect-lighting--动态单探针cubemap-与-lightanalyzer-全局布局) · [算法要点](outdoor-frame-evidence.zh-CN.md#indirect-lighting-algorithm)

![环境光小场景，球体受 cubemap 各方向的颜色影响](../demos/previews/indirect-lighting.png)

[打开 Indirect Lighting 交互实验](https://zhumj1231.github.io/botw-renderer/indirect-lighting/)

## 5. Atmosphere and Day–Night Cycle | 天空和地表共享散射输入

时刻、气候与天气共同驱动主光、atmospheric scattering LUT、cloud dome 与多层雾参数。地形主路径在 linear HDR 空间中满足 `sceneHDR = fogInscattering + transmittance × surfaceLighting`。原版把“雾”拆成四层各司其职，避免单层指数雾把远山糊死或让近景发灰：

| 雾层 | 计算阶段 | 作用与关键机制 |
| --- | --- | --- |
| **Scattering fog** | Pre-Shading | 基于 atmospheric scattering LUT 与太阳方向，负责远景天光散射与日出日落色温 |
| **Ad hoc fog** | Pre-Shading / 物体 | 按距离与视线仰角调节近中景空气透视，受空气湿度（moisture）影响 |
| **Height fog (`YFog`)** | Pre-Shading / 物体 | 按世界高度压低谷底与低洼处雾气，拉开山谷纵深 |
| **Projected volumetric fog (`VolumeMaskFog01`)** | Post-opaque 合成 | 由实时粒子先写 `160×90` mask 再以 depth-guided upsampling 叠入 HDR，颜色按 `VolumeMaskColorNoUse` 回退 `BgDifColor` 并乘以气候/天气特征色 `F` |

此外，原版主相机与 cubemap 渲染 cloud dome 使用不同中心：主相机在 XZ 上跟随相机（`(camera.x, 0, camera.z)`），决定屏幕可见云层；cubemap 固定在世界原点 `(0, 0, 0)`，决定天顶反射与雪坡间接光亮度。[大气、四层雾与云穹实测证据](outdoor-frame-evidence.zh-CN.md#4-atmosphere-and-daynight-cycle--先看-hdr再看屏幕颜色) · [算法要点](outdoor-frame-evidence.zh-CN.md#atmosphere-and-daynight-algorithm)

![大气小场景，远近不同的小屋受到不同程度的雾化](../demos/previews/atmosphere.png)

[打开 Atmosphere & Day–Night 交互实验](https://zhumj1231.github.io/botw-renderer/atmosphere/)

## 6. Weather and Seasons | 天气状态、地表材质、粒子各有输入

天气并非单一后期滤镜，而是分路作用于光照、材质与粒子三条链：降雨一方面把 `Expand` / `LightAnalyzer` 的 `depthShadowScale` 压至 `0.2` 并提高雾湿度与特征色衰减，另一方面在 Pre-Shading 的 `RT0.G` 写入 **surface wetness**，在 full-resolution shading 中提高地表与树叶的 gloss 并施加 normal perturbation；雨丝与飘雪则作为独立 particle emitter，以 depth test + additive/alpha blending 叠加到 scene HDR。至于“季节”，目前证据表明《旷野之息》**没有全局动态换季参数**，不同地区的季节感来自区域气候（`Climate`）、常驻地形材质（如雪原积雪）与局部植被（如阿卡莱红枫）的组合。[雨雪与 wetness 实测证据](outdoor-frame-evidence.zh-CN.md#5-weather-rendering--分别追踪-surface-wetness-和-particles) · [算法要点](outdoor-frame-evidence.zh-CN.md#weather-and-seasons-algorithm)

### 雨打物体表面（Rain-on-Surface Wetness）的四层解耦设计

《旷野之息》在 Wii U 上**并不对每滴雨做 CPU 碰撞检测或全屏贴水花 decal**，而是把“雨水砸在地形、岩石、墙面、树干与水面上的视觉效果”拆成 4 层极轻量的 GPU 管线：

| 层级 | 执行阶段 / 原版着色器 | 核心机制与视觉分工 |
| --- | --- | --- |
| **1. 屋檐/树冠防淋湿** | Top-down `sky_occlusion` 高度图 | 以相机为中心的俯视正交高度图记录头顶最高遮挡高度 `cover`；逐像素测试 `w = saturate(cover − world.y + 1.3 − flag·(2·N.y − 1))`，屋檐、洞口与岩壁下 `(1 − w³) → 0` 自动保持干燥 |
| **2. 程序化雨打脉冲 wetness** | Pre-Shading `RT0.G`（`PS 113 / 109 / 145`，水体 `PS 141`） | 用 3 层世界空间滚动 noise 计算动态湿润度：`n = noise(world.xz·0.5)` 打破平铺，`q = noise(k·(world.xz + n))` 随视距自适应频率，`p = noise(rain_clock + 4·(world.y + 0.5·q))` 驱动时间脉动。**`4·world.y` 项**让**竖直墙面/树干**呈现向下流淌的动态水痕，而**水平地面/石顶**呈现闪烁的雨打水膜；`80–200 m` 线性淡出 |
| **3. 两段式材质响应 `wet_field`** | Main Pass（`PS 33 / 29`） | 前半段湿润（`wet_g = saturate(2·wetness)`）把 `gloss` 拉向 **`0.75`**，表面立刻泛出湿滑的 cubemap 与太阳高光；后半段湿润（`wet_n = saturate(2·wetness − 1)`）把法线朝视线方向 `V` 微幅偏折（`N = normalize(N + V·rainfall·wet_n·(0.1 + 0.4·flag))`），叠加脉冲 `p` 形成细微的湿面高光抖动 |
| **4. 近景局部水花粒子** | Post-opaque particle emitter | 仅在相机周围数米内发射少量轻量 billboard / 环形涟漪粒子点缀地面与水面水花，中远景完全由上面三层 procedural wetness 撑住质感 |

![天气小场景，同一块路面与石墙上展示露天雨打、竖直雨痕与屋檐遮雨区域](../demos/previews/weather.png)

[打开 Weather & Surfaces 交互实验](https://zhumj1231.github.io/botw-renderer/weather/)

<a id="lighting-composition"></a>

## 7. PBR, Full-Resolution Shading, and Display Mapping | 材质全局分流与像素最终合成

[第 1 节](#material-evaluation)留下了可见表面。现在考虑树冠边缘的一个像素。它身后是明亮的天空，旁边是背光的树干。若先把三个位置的最终颜色平均，再试图恢复枝叶，最细的轮廓已经消失。把计算分成两级，可以把可共享的部分放在较低分辨率，同时让细节继续由原像素决定。

### 7.1 Half-Resolution Pre-Shading | 哪些结果可以共享

先将会共用某些运算的 Lighting Class 分组。低分辨率阶段只需要知道这一组该执行什么工作。全分辨率的原始 class 仍须保留，以便最终选择更具体的合成方式。一个低分辨率位置即使对应四个同组像素，也不意味着它们的材质属性相同。

本帧的普通表面路径把 diffuse ambient、雾的散射颜色与 transmittance、wetness 等中间量放在较低分辨率。沿 normal 采样 cubemap 获得间接光，再结合环境亮度统计和遮蔽。分辨率的宽高各减半后，候选位置变为原来的四分之一。额外开销来自分类、中间 Render Target 的读写，以及后面的边缘重建。不能用像素数比例直接推算 GPU 时间。

### 7.2 Full-Resolution Composition | 怎样把光送回正确的表面

在原像素位置找出低分辨率网格的四个相邻样本（4-tap）。空间上最近的样本有可能来自天空。比较 linear view depth 和同一空间下的 normal，可以降低跨越轮廓的样本权重。

下面是可独立实现的 **depth- and normal-guided upsampling** 示例。它说明归一化和边界处理，用于合成测试。对应原版的实际权重与附件见[光照附录](outdoor-frame-evidence.zh-CN.md#pbr-and-display-algorithm)。

```glsl
// z and zi are positive view depths in metres. sigmaZ > 0, k > 0.
float wz = exp(-abs(zi - z) / sigmaZ);
float wn = pow(max(dot(Ni, N), 0.0), k);
float wi = bilinearWeight * wz * wn;
```

对有效样本求 `sum(wi * Li) / sum(wi)`。屏幕边缘去掉越界 tap，天空与几何不互相借光。若总权重接近零，可退回同组且深度最接近的有效样本。完全没有同组样本时，可在该像素重新估算低频项。后者精度高，额外成本也更高。测试时先令所有有效样本为同一颜色，结果应保持常量。再让亮背景和暗树干分居深度断层两侧，观察树干边缘是否漏光。

最后读取原分辨率的表面量，选择对应的光照响应。

- **Opaque surfaces** 使用局部 normal 求 direct diffuse、GGX specular 与 Schlick Fresnel。以常见的 metallic 工作流为例，`F0 = mix(vec3(0.04), albedo, metal)`。Gloss 越高，环境反射通常选越清晰的 mip。保留逐像素 normal 和 gloss，窄高光就不会被低分辨率网格抹平。
- **Foliage** 应区分表面反射和背光 transmission。叶片变亮可以来自穿透的光。若仍保留整份掠射反射，逆光树冠就可能发白。具体哪些项需要衰减，取决于 Lighting Class 与透射标志。
- **Characters** 可以复用可见度和环境输入，再对光照做分段映射（cel shading）。**Water** 还要读取已保存的背景颜色，详见第 8 节。

### 7.3 Display Mapping | 怎样定位最后的色差

合成 surface lighting 与空气散射，再按各自的 blending 规则加入透明物、发光窗和粒子。Display Mapping 消费 linear scene HDR 与 Bloom，经过颜色调整、tone curve 和输出编码，才得到显示值。

比较两个 Renderer 时，依次取同一位置的表面属性、雾前光照、scene HDR、Bloom 输入与最终输出。若一边在 HDR 更亮，到了最终图反而更暗，先查后续滤波和合成。直接增大光照会扩大前一级的误差。[Water 1 的实际反例](material-architecture.zh-CN.md#water-check) · [各路径的 Program、公式与格式](material-architecture.zh-CN.md#pass-map)

![材质小场景，三颗球显示各自的高光和漫反射](../demos/previews/pbr.png)

[打开 PBR & Display 交互实验](https://zhumj1231.github.io/botw-renderer/pbr/)

<a id="water-rendering"></a>

## 8. Water Rendering & Rain Ripples | 水体波纹、折射与雨打水面

海利亚湖等大面积户外水体并不走普通的半透明前向着色，而是通过 **Class 22（`TeraWater` G-buffer）→ Pre-Shading 双层缓冲（`PS 140 / PS 141`）→ Class 6（`field_water` `PS 24 / PS 25`）** 独立延迟水体链完成，在 Wii U 有限带宽下同时兼顾清澈浅岸折射、远处拉长的太阳波光（glint）与暴雨时的动态雨打波纹：

| 阶段 | 执行位置 / 原版着色器 | 核心机制与实帧验证结论 |
| --- | --- | --- |
| **1. 三层 SRT 滚动波纹** | `TeraWater_auto` VS + G-buffer | 静水湖面也有非零 UV 动画：3 层 `WaterNrm` 法线按 `3500` 帧循环的 8 条 Maya pivot SRT 曲线慢速错向滚动（海利亚湖 6 帧全部 0.000 帧精确匹配 `(60·t − 1349) % 3500`），写入 6-bit 量化 `gloss`（湖面 `0.98824`）与不透明度 |
| **2. 距离 `lean` 压平与雨打法线陡化** | `PS 141` + `PS 24 / PS 25` | 随视距把法线向水平面倾斜：`lean = 0.5 + 0.5·sat(25 / (z·tan(fovy/2)))`，拉宽远处太阳波光带；降雨时 `PS 141` 以半分辨率 2× 导数足迹采样 `cloud_noise` authored mip 1（避开 mip 0 首行全零区）写入 `Shadow.y`，`PS 25` 在 `wet_n = sat(2·wetness − 1) > 0` 时削减法线垂直分量 `n_rain = normalize(n0 − up·n0.y·1.6·rain·wet_n)`，让波纹立刻“立”起来（同时保留未扰动 `n0` 采样 LOD 3 漫反射 cubemap） |
| **3. 折射、反射与水体光照** | `field_water` `PS 24 / PS 25` | `albedo·(sun·(1 − F_LH) + E·(1 − f)) + mirrored·F + glint + transmitted`。水体太阳漫反射**不含 `N·L`** 且在阴影中保留 `sat(vis + 0.25)`；`Shadow.w` 省去地形的 `+1.3 m` 与法线偏置；Fresnel 在阴影中按 `sat(0.8 + vis)` 柔和衰减；日夜切换用 `r / r² / r⁴` 驱动高光渐隐 |
| **4. 单层雾化合成** | `One * src + SrcAlpha * dst` | 原生水体只对表面与水下底色做一次一致的大气衰减 `fog + s·surface + s²·L·(1 − a)`，避免浅水区被前后两层雾双重洗白；水体反射从相机中心球面投影（`R = |P| + 200 m`）采样 `gsys_cube_map`（`mip = 3 − 3·gloss`） |

![水体小场景，展示浅岸折射、三层波纹、太阳波光与雨打水面法线陡化](../demos/previews/water.png)

[打开 Water & Rain Ripples 交互实验](https://zhumj1231.github.io/botw-renderer/water/) · [水体完整公式与 Phase 2 实证](outdoor-frame-evidence.zh-CN.md#water-rendering-algorithm)

## 怎样知道一个专题已经写到可以移植

一章至少给出输入的单位和坐标空间、公式与边界规则、输出及其消费者、时序和历史，以及一组不依赖游戏素材的验收输入与预期结果。纹理封装、color attachment slot 和具体引擎的 Render Graph 节点放在实现笔记里。采样位置、texture filtering、color space 和量化只要会改变结果，就属于算法规格需要注明的条件。

| 专题 | 可以按正文动手验证的部分 | 要补齐才能完整复现原版的部分 |
| --- | --- | --- |
| Geometry and Materials | 比较 tile geomorph 前后的接缝，并检查前序 G-buffer 的材质混合 | 核对不同 terrain tiles 的 height slices、变体选择和资产生成 |
| Real-Time Shadows | 重建 terrain 的三层投影，并用合成几何验证 PCF、cascade selection 和 baked blend | 核对其他 scene modes 的原版 crop / caster bounds、sampler state 和其他 receiver 材质 |
| Terrain SSAO | 用四个预设深度和 half-resolution point sampling 重算 AO | 扩展到其他接收类别前须核对它们的算法与材质规则 |
| Indirect Lighting | 观察两个 cubemap face 的历史更新和 LightAnalyzer 的逐级归约 | 补全探针、滤波历史与分析表各项的可移植规格 |
| Atmosphere and Day–Night Cycle | 分别读出天空、fog color、transmittance 和 linear HDR | 补全各层雾的参数与运行时切换规则 |
| Weather and Seasons | 检查地表 wetness、湿润高光和雪粒子的 depth test 与 additive blending | 核对天气与季节状态及其对所有渲染分支的影响 |
| PBR and Materials | 比较地形 direct BRDF、透光树叶 `PS 28`、苔藓混合器与 no-LUT display mapping | 补齐角色（`chara_*`）与剩余特殊材质变体 |
| Water Rendering | 复现三层波纹、距离 `lean`、雨打 `PS 25` 法线陡化、折射吸收与单层雾化 | 核对瀑布/激流流速与泡沫粒子发射规则 |

### 两层验收标准与固定机位进展

由于 environment cubemap、天气过渡和粒子系统都带有多帧历史，单纯要求整帧 100% 像素零误差并不现实。本项目采用**两层验收标准**：

1. **Tier 1（单 pass 无状态 shader 级等价）**：在深度一致的静态内部像素上，对比单个 pass 的 linear HDR 输出，要求误差 `< 1e-4`（或与原版量化步长一致）。
2. **Tier 2（整帧呈现视觉与统计等价）**：允许随机粒子位置、风摆相位和细碎几何边缘的局部残差，但要求无系统性色偏/亮度偏置，且在成对机位（日/夜、晴/雨）上同时泛化成立。

按此标准，独立渲染器在 Wii U 日版 v208 的 **Phase 1（3/3）+ Phase 2（3/3）共 6 组 14 帧固定机位**上已全部通过目视与统计验收：
- **Phase 1（3/3）**：雪地昼夜（`133790` `3.15` / `142924` `4.60`）、泰瑞镇昼夜（`12902` `5.13` / `4188` `7.13`）、山坡晴雨（`78333` `8.64` / `85916` `5.56`）；
- **Phase 2（3/3）**：菲罗尼雨林太阳雨落日（`64593` `15.42` / `67728` `8.83`）、海利亚湖东岸高机位水体（`8699` 雷雨 `6.98` / `9648` 晴 `11.38` / `10525` 黄昏 `10.93`）、海利亚大桥掠射水体与夜树冠（`13531` 晚霞 `14.60` / `18691` 夜 `6.04` / `31913` 黎明暴雨 `6.68`）。

具体数值、剩余精磨项与基于 `frame9648.rdc` 实测的 **12 阶段 GPU Pass 耗时与带宽画像**见[抓帧与实现附录](outdoor-frame-evidence.zh-CN.md#gpu-pass-耗时与带宽画像frame9648rdc--rtx-4080)。

正文中的算法可接入 Bevy 或其他允许自定义着色与 pass 的引擎。先用同一套合成输入比较中间结果，再比较原版抓帧。 [抓帧与实现附录](outdoor-frame-evidence.zh-CN.md) · [各模块的技术笔记](README.md)
