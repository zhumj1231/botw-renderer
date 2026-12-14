# Material Implementation | 从 BFRES 到最终像素的实现与证据

**算法正文已并入《从一帧读懂〈旷野之息〉的户外渲染》**。先读[第 1 节 Geometry and Materials](reading-an-outdoor-frame.zh-CN.md#material-evaluation)，再读[第 7 节 PBR and Composition](reading-an-outdoor-frame.zh-CN.md#lighting-composition)。这里查具体的资源字段、Shader Program、抓帧数值和独立实现。

[资源制作与社区工具](asset-authoring.zh-CN.md) · [Wii U · Shader Variant](#variant-selection) · [G-buffer](#material-packing) · [Frame 3830](#frame-3830) · [Pass 对照](#pass-map) · [Rust / WGSL](#rust-material) · [城市资源 Bake](#city-bake) · [文档来源](provenance.zh-CN.md)

> **证据范围**　这是 fork 新写的综合章节。下文的“上游”指 ntngel1 仓库已有研究，“分支”指本 fork 的补充。“原版”专指 Wii U。静态样本含 EU v208 的资源及 CPU 研究，实帧以 JP v208、Cemu Vulkan 为主。Cemu 的 EID、资源号、转译代码都只在对应记录中解释。Rust/WGSL 是独立实现。设计动机用推论标明，Switch 未核实。主要证据的行号固定在 [研究快照 72e13f7][snap]，没有新增抓帧。

## 3.1 Material IDs | 四个编号的作用域

| 看见的值 | 所在位置 | 它回答的问题 |
|---|---|---|
| `Mt_Tree_Trunk` | 模型材质记录 | 这个形状绑定哪些资源和参数？ |
| `7581` | `uking_mat` 程序表 | 这次如何生成树干的表面数据？ |
| `tera_material.rg` | 地形材质索引图 | 这个位置要混合哪两种地表？ |
| `RT0.R = 4/255` | 不透明 G-buffer | 后面的哪些光照步骤接收这个像素？ |

后两行尤其容易混淆。地表可以同时取两条记录，混合以后只写出一个 class。反过来，同一个模型中的两次绘制也能写出不同的 class。表中树干与地形是并列例子，没有声称树干读取地形的索引图。

另一个容易混淆的词是“原始”。**上游文档**说的是研究成果的来源，**原版程序**说的是证据的研究对象。上游可以写独立渲染器，本分支也可以找到新的原版证据。

<a id="variant-selection"></a>

## 3.2 Shader Variant Selection | 从 FMAT 到 Program Key

### FMAT 提供哪些信息

打开 BFRES 中的材质记录，可以把需要追踪的内容分成四组。下面以仓库的 [FMAT 解析结构][fmat] 和 [上游的选项匹配实验][variants] 为依据。

- **Shader Assignment** 给出 Shader 归属与输入映射。材质里的 sampler 名和 Shader 看到的槽名可能不同。
- **Shader Options** 描述静态路径选择。例如是否启用 transmission、怎样取 transmission 颜色。它们影响可匹配的已编译程序。
- **Textures 与 Shader Parameters** 提供 texture、系数与常量。两份资产可共享程序，却因这些输入不同而呈现不同的表面。
- **RenderState 与 RenderInfo** 影响 culling、alpha test 与绘制路径。只抄 texture 和参数，可能连覆盖哪些像素都复现不了。

拿树干的 Gloss 为例。上游追到的普通对象样本里，Shader 的 `_s0` 对应材质的 `_n0`。采样结果的 XY 参与 normal，蓝通道提供 Gloss。按文件名把整张图当作通常的 XYZ normal map，可能同时破坏镜面响应和 normal。这个结论有[对象样本和 sampler 普查][objects]支持，不能推广到所有 texture。Terrain 另有 `MaterialCmb`。

### 为什么照抄 407 个选项仍然会匹配失败

上游对七份材质样本的研究给了一个很好的反例。直接比较 BFRES 中的静态选择，无法命中预期的 Program Family。追到 Wii U CPU 初始化后，才找到四个需要还原的字段。看[原始覆盖规则][override]，可以把计算概括为：

```text
gsys_renderstate       = [3, 0, 1, 2][flags & 3]
gsys_alpha_test_func   = alpha_control & 7
gsys_alpha_test_enable = (alpha_control >> 3) & 1
gsys_pass              = pass_table.index(RenderInfo.gsys_pass)
```

这里的表依次为 `no_setting`、`seal`、`xlu_water`、`reduced_buffer`。七份样本的初始 pass 都为 0。其余 403 项按资源值匹配。407 是这套静态选择的数目，14,148 是所查 `uking_mat` 归档里的程序条目数。两者都不能拿来估算每帧的 Draw 数量。

[Program Key][keys]由 52 个 32 位字组成。写入某项时，应把它在候选表里的**序号**移入指定位段。例如 `gsys_weight` 的候选从 −1 开始，值 0 对应序号 1。把 0 直接移位会选错。Draw 时还要考虑权重、`gsys_assign_type` 和 variation。深度、材质、G-buffer 等用途可以从同一 Program Family 中选到不同程序。

[静态表][keys]给树叶列出的候选族是 8052–8111，其中 8055 是待解码目标。[树冠 G-buffer 研究][leaf]记录的是 8061。若想断言某一帧执行了 8061，仍须把对应 Draw 的状态和程序身份接上。仅凭“这是一片树叶”无法完成最后一步。

<a id="material-packing"></a>

## 3.3 G-buffer Packing | 不同程序怎样共享光照

上游记录了五个[对象程序与 Cemu PS 的配对][objects]。其中三例足以看出分工。

| 对象样本 | `uking_mat` 程序 | 写出的 class |
|---|---:|---:|
| 阔叶树树干 | 7581 | 4 |
| 倒木上的苔藓木材 | 5241 | 4 |
| 桥梁岩石 | 12801 | 4 |

岩石可能需要 texture array，普通树干可以用另一套贴图组合。光照阶段只要拿到它需要的表面量，就能共享 `field_hybrid`。这种分工还有一个可见后果。仅从最终的 class 4 像素，无法倒推出当初绑定了哪张 normal map。

### Render Target | 在抓帧中读出表面属性

用分支的[户外附件表][packing]核对以下字段。RT 编号是**当前 Draw 的附件槽**。换到 Pre-Shading 后，RT0 的含义也会换。

| 不透明 G-buffer | 本节需要的读法 |
|---|---|
| RT0，RG8 UNORM | R 的原始字节为 class。G 另存第二字段，不能并进 R。 |
| RT1，RGBA8 sRGB | RGB 是颜色。Alpha 是线性数据，在所列 field 路径可含金属量和低位标志。 |
| RT3，RGBA8 UNORM | RGB 存编码的 view-space normal。Alpha 在所列路径含 Gloss 和标志。 |

例如在上面的树干和岩石样本中，`RT3.A` 写出的字节可表示为

```text
q = floor(63.75 × gloss)
a = 4 × q + 1
```

做一个可手算的测试。输入 Gloss 0.5，得到 `q = 31` 和字节 `125`。读回时 `125 >> 2 = 31`，最低位为 1。把字节换成 124，高六位完全没变，最低位却变了。若调试工具只显示灰度，两幅图几乎没有区别，后续 AO 和轮廓响应却可能不同。应同时查看原始字节与消费端的位运算。这个例子说明编码，不规定所有消费者都用同一个反量化公式。

**反例来自草。** [分支整理的程序对照][classes]指出，已恢复的草叶、交叉草片及地被变体写 class 4，却关闭 AO/轮廓标志。树冠和远景树叶写 class 7。把“植被”统一映射到 class 7，会同时丢失主路径和 flag 两层信息。

<a id="frame-3830"></a>

## 3.4 Pixel History | 追踪 3830 帧中的两个像素

这一节可以单独用来检查移植。分支提交 [5480bdd][routecommit] 在 Wii U JP v208、Cemu 1.26.2f Vulkan、无 graphics pack 的 3830 帧上，追踪了[两个实际的 class 7 像素][route]。以下坐标均沿用报告的帧缓冲坐标。

**第一步，找到最后一次改变分类的绘制。** 打开 full-resolution RT0，按原始 RG8 字节读取。

| 像素 | 最后写入的 EID | RG 十六进制 |
|---|---:|---|
| (579,287) | 4000 | `04 00` 变为 `07 00` |
| (205,233) | 4176 | `04 00` 变为 `07 40` |

前者有 Alpha Test，D32 用 LessEqual 并写入 depth。后者用 Equal，关闭 depth write。两者的 G 字节也不同。若只筛选启用 depth write 的 Draw，第二个像素便会漏掉。这里能确认两条路径都写入了 7，尚不能给它们指定确切模型名或原生 Program Key。

**第二步，跟踪降分辨率时发生的分类。** E5774 将分类写入 half-resolution D16。两个位置现在对应 (289,143) 和 (102,116)。实际有效区为 640×360，底层图像是 640×368。读回时把填充行算进去会改变统计。

```text
原始分类             7
此 Pass 的筛选值      7 & 0x0e = 6
D16 字值             (6 / 255) × 65535 = 1542
```

报告排除了边缘歧义，专取对应四个 full-resolution 邻居都为 7 的单元。**13,309 个单元全部读到 1542**。这里的 D16 服务于类别筛选，不表示 camera 到树叶的距离。也不能从这个 6 反推对象是水。类别的意义还取决于所处的 Pass。

**第三步，检查低分辨率结果的消费者。** E9953 的 Expand 用 Equal 接受两个位置，随后 E11015 的 Pre-Shading 也通过 depth test。两个样本的可见度都是 1，能证明路由和绑定，却不足以约束 penumbra 中的 PCF 权重。

**第四步，回到 full-resolution。** E12831 的 D16 读回 `1799 = 7 × 257`。E12860 用 Equal 选中两个像素。比较 E12859 与 E12860，R11G11B10F 的原始字分别从零变为 `0x619a9b47` 和 `0x5dd9ab5f`。这次回放的 Pixel History 漏报了写入，直接读回补上了这段证据。

HDR 合成之后还可能叠加透明物、粒子和投影雾，再经 Bloom 与 [Display Mapping][post] 得到显示值。上面的实测止于不透明 HDR 写入，第 3.5 节用另一帧展示后面的检查方法。

由此可以解释同一个像素的两个“类别”。half-resolution 阶段按掩码分组，full-resolution 合成重新取原始类别。若移植时只保留 half-resolution 的 6，就失去了恢复 7 所需的最低位。

### Depth Test | 为什么能用一次比较筛选多个类别

分支在 [JP v208 的四份 Expand 材质][expand]里还查到了具体的固定功能状态。背景、普通场景、树叶分别以 0、4、6 做 Equal。角色三角形写入 8/255，测试方式却是 LessEqual。若存储的类别是 10，比较就是 8 ≤ 10，因此同一条角色路径可以覆盖掩码后的 8、10、12、14。这个例子解释了分类的数值次序为何值得保留。换成任意连续枚举后，即使名字全对，深度比较也可能选错像素。


<a id="pass-map"></a>

## 3.5 Pass Map | 对照原版路径与实帧

按[整帧附件表][packing]和[分支的分类对照][classes]定位 Pass。这里列的是代表性路径。PS 编号需要与对应的程序归档一起读，不能当作跨归档的全局编号。G-buffer writer 的 program index、后续光照用的 PS 和一次 replay 的 EID 是三个不同概念。

| 路径 | 原版样本 | 关键检查点 |
| --- | --- | --- |
| `field_hybrid` | Class 4，PS 112 / 32 | Gloss、AO / rim flag、环境反射 LOD |
| `field_leaf` | Class 7，PS 108 / 28 | transmission 位、背面 normal、镜面项的衰减 |
| `TeraWater` / `field_water` | 写入 22，合成类别 6，PS 140 / 24 等 | Pre-Shading Layer 1 的水下颜色、refraction、glint |
| `chara_*` | 皮肤样本 13，PS 124 / 104 | 角色专用 Expand 和 Pre-Shading |

以 1280×720 的有效区计算，RT0、RT1、RT3 合计每像素 2 + 4 + 4 字节，一份为 9,216,000 字节。640×360 的 Pre-Shading 只有 230,400 个位置。估算外存流量还需另外考虑 depth、padding、压缩、overdraw 和实际读写次数。

### Field Hybrid | 普通表面的程序差异

[现有对照表](https://github.com/zhumj1231/botw-renderer/blob/cb23a0cffe08e843af700b6adb14f2b4d55ab838/docs/research/reading-an-outdoor-frame.zh-CN.md#L130-L140)中的代表性组合包括 GGX、Schlick Fresnel、`mip = 3 − 3·gloss`、轮廓项 `edge()` 及局部灯 `ray_cube` 遮挡。下面两项属于生成表面细节的特定变体。

- [地形 program9](https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/research_roadmap.md#L64-L66) 的双频 detail normal 使用 ×3.317 与 ×5.913。纹理索引与格式见本节 Terrain。
- [帧 64593](https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/research_roadmap.md#L123) 有两种不同的过渡问题。苔藓混合读取 `_a1/_n1`，权重为 `w = sat(2a) · mix(_a1.a, 1, sat(2a−1))`，其中 `sat` 把值限制在 [0,1]。另一个样本 E8390 是棕榈树干。其 `uking_transparency_color = 300` 依赖 vertex alpha。独立实现一度在 bake 时丢掉 `COLOR_0`，产生了水平硬接缝。两种现象相似，需要检查的输入却不同。

### Rock and Trunk | 先查输入，再查共用的光照

**岩石。** 桥梁石和悬崖石的样本分别是 12801、13065，均涉及 texture array。若石壁有错而树干正常，优先比较数组层选择、UV、材质混合及写出的 RT1、RT3。仅凭它们都走 class 4，无法证明它们共享同一套 texture 解码。

**树干。** 从材质 sampler 分配找到 normal 与 Gloss，核对 `RT3.A`，再沿 class 4 追到 full-resolution 光照。若只改蓝通道，首先检查写出的 Gloss 是否按预期变化。若第一处偏差已经出现在这里，调太阳强度会连正确的岩石一起改变。[上游对象证据][objects]

### Foliage | 叶片的 Transmission 在哪里进入计算

上游[树冠样本][leaf]里，`uking_mat` 8061 将 transmission 相关贡献引入写出的颜色。texture 输入涉及 `_z0`，另有五个常量以及与视线、光向有关的项。部分效果在产生 G-buffer 时已经发生。所以树叶 RT1 随视角变化，并不自动说明捕获错位。后续 `field_leaf` 还会消费独立标志。第 3.4 节的两次实帧写入验证了路由，未完成与这个静态样本的一一配对。

**PS 28 的一个易错点。** 从 RT1.A 的原始字节取 `translucent = (a & 2) / 2`。样本中 `spec` 与 `env` 乘 `1 − translucent`，而阴影或背光侧保留 `0.15 · translucent` 的直光贡献。还要考虑背面 normal 翻转、写入 sRGB G-buffer 时的范围限制，以及 PS 108 的雾项。判断树冠偏白时先检查该位，避免把错误归到整帧 Exposure。参见[帧 18691 的复验](https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/research_roadmap.md#L115)。旧 WGSL 把透射标志 1 误当成了 0.5，因而在逆光下多保留了一半镜面项。

### Terrain | 为什么 83 层贴图仍能共用 class 4

[分支对 3830 帧 E5681 的记录][terrain]给出了一个可以逐项复核的例子。PS7 的 `tera_material` 是 512×512×8 的 RGBA8 UNORM。R、G 各解一个索引 `floor(255c + 0.5)`，再读 `b139[id + 9]`。PS8 提供几何 normal 分量与权重。PS9 的 `MaterialAlb` 有 83 层、11 级 mip，使用 BC1 sRGB。PS10 的 `MaterialCmb` 有 83 层、10 级 mip，使用 BC1 UNORM。颜色需要 sRGB 解码，数据通道不能照搬。

比较 E5680 和 E5681，Albedo 或深度有变化的 12,062 个像素全部写出 class 4，RT3.A 低两位都是 `01`。其中 12,059 个像素 RT1.A 为零。剩下三个值得保留，因为它们指向地形与已有表面交叠时的材质继承问题。把“几乎总是零”直接写成常量会丢掉这个边界条件。[交叠与尚未解决的原生访问机制][overlap]

<a id="water-check"></a>

### Water | 着色完成以后，还可能在哪里变暗

[水体路径对照][classes]中，TeraWater 写入 22，后续有水体预着色和 class 6 合成。水还需要 transmitted scene color。独立实现的 [field_water.wgsl][water] 使用未受雨扰动的 normal 取 diffuse ambient，反射则做球面交点修正，再按 `3 − 3 × gloss` 选择 LOD。相机与反射中心的关系仍有独立实现简化。

[分支的 Water 1，帧 9648][w1]给出一个延伸到最终像素的例子。在 (700,2)，原版 E3077 的天空绘制输出黑色，E7427 的水体合成已有非零 RGB。沿同一比较位置继续检查红通道：

| 检查点 | Wii U 经 Cemu | 独立实现 |
|---|---:|---:|
| HDR，E8046 / E8786 | 0.34375 | 0.36182 |
| Composite，E8297 / E8998 | 0.32063 | 0.27515 |

独立实现先偏亮，合成后却偏暗。若仅因最终图偏暗就提高反射，反而可能扩大 HDR 阶段的差异。下一步应核对 Bloom 遮罩、过滤和合成，不能拿最近的一个 Bloom texel 代表完整过滤值。这个点也不足以替整条顶部区域分类。

### Character | 同一附件的 Alpha 可以另有用途

[上游角色研究及分支补充][chara]记录了 `Mt_Face` 的 G-buffer 程序 10607、皮肤分类 13，以及 Alpha 中与 AO 数据相关的打包。角色还有专用 Expand 和 Pre-Shading。把树干样本的 Alpha 解码函数无条件用于角色，会把不同的信号解释成同一种材质属性。通用调试器至少需要知道当前 Pass、附件和分类，才能选择解码规则。


### Post-Opaque and Display Mapping | 从 HDR 到输出

水体的单层雾合成在原表中写作 `fog + s·surface + s²·L·(1−a)`，其中 `s` 是大气 transmittance，`L` 是 透过水面看到的背景项。太阳 diffuse 的处理、日夜 `r / r² / r⁴` 衰减和高度雾噪声的 mip 选择请与[水体专题](wiiu-water-variants.md)及[一帧正文第 8 节](reading-an-outdoor-frame.zh-CN.md#water-rendering)对读。

`em_Glass`、雨雪粒子与 `VolumeMaskFog01` 等在 Post-Opaque 阶段按各自的 blend state 写入 HDR。`src + dst·src.a` 是其中一种形式，不能一律套用普通 alpha blending。已查户外样本的 Display Mapping 使用 1280×720 linear HDR 与 320×180 Bloom 输入，做饱和度与亮度调整，经过解析 tone curve 输出到 R10G10B10A2，未见启用 3D LUT。[输出检查点][post]

<a id="rust-material"></a>

## 3.6 Rust and WGSL | 独立实现保留了哪些步骤

对照时请分开记录资源转换、表面求值和 GPU 调度。即使画面非常接近，也不能由一张最终图确定中间缓冲的布局。

1. **资源转换。** [`material_look`][bake] 把若干选项解释为 transmission 开关、Gloss 强度等字段。`leaf_light` 还要求叶片条件、启用 transmission 及颜色选项 402，随后提取五个常量。这是独立实现选择保留的信息子集。
2. **材质构建。** [模型加载][model] 先构造 Bevy `StandardMaterial`，再附加自定义数据。能读入一个标准模型，不代表它已经携带叶片 transmission、Gloss 通道约定和地形混合输入。
3. **运行时。** [`leaf_surface`][surface] 明确区分了原生证据与独立实现中的树冠 normal、核心亮度调整。[叶片调用点][dispatch]根据参数选择路径。[共享光照函数][compose]能接受表面量和光照输入。独立实现可以在材质 Shader 内执行这些数学步骤，不要求每个对象都重新生成原版的分类深度。

因此，比较两套 Renderer 时，应优先在相同语义的位置取值。比如比较解码后的 linear color、normal、Gloss、可见度、雾前 HDR。只有两边确实有同一种资源时，才比较原始附件。实帧验收说明对应条件下外观成立，不自动证明所有程序变体都已覆盖。

<a id="city-bake"></a>

## 3.7 Asset Bake | 城市资源怎样接入 Rust Renderer

这是独立实现的接口审计与实验设计，未在本附录执行烘焙。核心问题是**在哪里接入**。一块城市地图未必需要先编成 BFRES。更短的路径是写一个与现有 bake 并列的输入端，让它也产出 `asset-format`。保留原始研究资产目录，实验使用独立输出根。

**先看最容易误判的接口。** [静态模型约定][format]虽然选用 glTF 2.0 二进制容器，材质读取依赖自定义 `extras`。把一个普通的 Unlit glTF 另存成 GLB，即便它在通用查看器中完全正常，也没有提供 `MaterialInfo`。同一个 shape 的多个 primitive 在这里还承担 LOD 的含义。若源模型用 primitive 分隔玻璃和墙体，直接照搬会把材质分组误当成远近层级。应先按表面拆分 shape，再为每个 shape 准备自己的 LOD。

| 离线步骤 | 最小输出 | 应该怎样核验 |
|---|---|---|
| 米制几何 | 轮廓挤出的墙和顶，地标三角形 | 对东、北、高输入只做一次 `[x,z,-y]`；已是 Y-up 的实例不再翻轴。验绕序、包围盒和原点。 |
| 顶点与材质 | POSITION、NORMAL、UV0、TANGENT，材质 extras | 墙顶硬边拆点。缺少 vertex normal 时按硬边重建。无 UV 时先生成可复现的投影，再生成 tangent。 |
| 模型与 KTX2 | `models/<folder>/<unit>.glb` 及同目录 KTX2 | 用 [Model::to_glb][write] 写出，以 [from_glb][read] 回读。对照索引、材质槽、LOD、半径与 [texture][ktx] 的 color space、尺寸及 mip。 |
| 摆放与流送 | [ObjectIndex 和 PlacedActors][cells]、[ActorModels 和 ModelRef][actors] | 从 cell 的实例名称解析到模型，再追到对应的 KTX2。跨瓦片共享模型，位置只应用一次。 |

**没有材质类型时如何处理？** 对普通建筑先生成两份可审计的默认实例，墙和顶都走普通不透明路径。若缺少反射率依据，记录“假设”，不要填成“实测”。地标的日间贴图可作第一版颜色输入，不能断定它是纯 Albedo。先拿不带贴图的灰模作对照，观察重新打光是否造成双重阴影。夜图也不应直接解释成整栋楼的自发光遮罩。

[MaterialInfo::leaves 与 MaterialLook][look]说明另一种风险。这里的叶片判断含非不透明条件和 transmission 开关，源码把这条判断标为独立实现的启发式。输入的 Alpha Mask 可以让轮廓成立，却不能自动提供冠层 normal、transmission 系数与风权重。水域轮廓同样只能确定覆盖，无法单独决定流向、深度或岸距。先将这些缺项留在烘焙报告，避免用楼体着色冒充树叶或水体已经接通。

**第一道验收门。** 只取一个小街区、一处地标和一块道路。先让模型读写闭环，再检查实际相机能否发现实例，最后取灰模与贴图版同机位的 normal、Gloss、线性 HDR。把同一份默认材质分别赋给“道路”和“墙体”两块方向相同、受光相同的测试面。只改资产名称时，光照不应变化。

**独立启动还有一道门。** 当前 [main.rs][startup] 在打开 TerrainSource 失败时退出，[读入端][source]依赖地形索引。对象文件通过回读，不代表已经能独立启动城市。先在隔离的可用测试地形上验证模型，随后再决定是生成最小平地及合法索引，还是增加独立场景入口。还应核对[环境数据对 Cubemap 的启用条件][env]和[天空表缺失时的回退][sky]。缺少这些输入时，画面差异不能全算在城市材质头上。

### Validation | 最小复核清单

- [ ] 同一静态族挑两个用途不同的程序。列出覆盖前后的键，再用实际 Draw 绑定确认最终选择。
- [ ] 把 `RT3.A` 的 124 与 125 并排输入解码器。要求 Gloss 高位一致，低位标志不同。再用草和树干检验路径选择。
- [ ] 重查 3830 的两个像素。分别保存 RG8、half-resolution D16、full-resolution D16 和 HDR 前后值。混合边缘单列，不能沿用 13,309 个纯单元的结论。
- [ ] 在部分阴影处另选样本，验证 PCF。补齐 E4000、E4176 的对象及原生键，或明确保持未知。
- [ ] 用同一曝光和输出变换检查水面雾前、HDR、Bloom 与 Composite。报告误差第一次出现和第一次换符号的位置。

以上是读者复核与后续研究任务。本附录没有重跑游戏、回放或新增视觉验收。继续阅读[延迟光照与原版帧检查表](wiiu-deferred-shading.md)、[角色与树冠](wiiu-character-shading.md)和[实验附录](experiment-appendix.md)。


[snap]: https://github.com/zhumj1231/botw-renderer/tree/72e13f79569b9b8b39e426a5879092d945d0167f
[routecommit]: https://github.com/zhumj1231/botw-renderer/commit/5480bdd2b2ddec0a94642a2e821b52828826c131
[fmat]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/botw-formats/src/bfres/model.rs#L97-L115
[variants]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-material-variants.md#L5-L23
[override]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-material-variants.md#L39-L51
[keys]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-material-variants.md#L77-L99
[objects]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-field-shading.md#L187-L200
[leaf]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-field-shading.md#L443-L457
[packing]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/outdoor-frame-evidence.zh-CN.md#L284-L323
[classes]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-deferred-shading.md#L1266-L1271
[route]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-character-shading.md#L396-L434
[expand]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-character-shading.md#L164-L182
[terrain]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-field-shading.md#L57-L100
[overlap]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-field-shading.md#L102-L185
[water]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/render/src/field_water.wgsl#L239-L256
[w1]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/water1-sky-reflection.md#L8-L25
[chara]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-character-shading.md#L45-L62
[bake]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/bake/src/models.rs#L1444-L1498
[model]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/render/src/models.rs#L640-L708
[surface]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/render/src/object_material.wgsl#L498-L534
[dispatch]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/render/src/object_material.wgsl#L661-L678
[compose]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/render/src/deferred_light.wgsl#L592-L635
[post]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/outdoor-frame-evidence.zh-CN.md#L454-L461
[format]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/asset-format/src/model.rs#L1-L21
[write]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/asset-format/src/model.rs#L479-L505
[read]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/asset-format/src/model.rs#L620-L669
[ktx]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/asset-format/src/texture.rs#L140-L180
[cells]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/asset-format/src/objects.rs#L51-L90
[actors]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/asset-format/src/objects.rs#L125-L139
[look]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/asset-format/src/model.rs#L440-L466
[startup]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/render/src/main.rs#L859-L865
[source]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/render/src/source.rs#L29-L40
[env]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/render/src/main.rs#L998-L1024
[sky]: https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/crates/render/src/sky_lut.rs#L15-L25
