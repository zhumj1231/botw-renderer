# Asset Authoring Pipeline · 从一张叶片到一次 Draw

[户外一帧 · Material Evaluation](reading-an-outdoor-frame.zh-CN.md#material-evaluation) · [材质实现附录](material-architecture.zh-CN.md#variant-selection) · [原始参考](#references)

把一片树叶画在矩形上，叶缘以外的 Alpha 写成零。建模软件里轮廓正确，进游戏后却看见一整块矩形。应该先改哪张图？

先保留原图。此时至少还有三个问题。当前 Shape 绑定了哪个 Material？这个 Material 从哪个 UV 和纹理通道得到 Alpha？当前 Pass 会怎样处理这个值？只看导出的 PNG，三个问题都答不了。

本章从创作者一侧读这条链路。前两节讲通用原理。后面依次核对社区教程、编辑器源码、Wii U 资源研究和独立 Renderer。开头的故障是教学假设，文中的社区工作流不能还原任天堂内部的 DCC 工具或审批流程。

## 1　建模软件交给引擎的是什么？

以一座钟楼为例。墙面和钟面可以共享一套几何坐标，钟面却需要夜间发光。完全可以在一张 Mask 中标出发光区域，前提是当前 Shader 能读取这张图，并且两者能共享同一套 Render State。若又加了一层需要独立排序的透明玻璃，就要重新考虑几何分组。

**决定是否拆分的关键，是这些三角形能否共享同一次绘制所需的状态。** 一个 DCC Object 可以有多个 Material Slot。导出时可以按三角形所属的 Slot 分组，让每个可绘制部分引用相应的 Material。多个部分又可以共享同一个 Material。最终 Draw 数还取决于 Pass、剔除与批处理。

有三个容易混淆的层次。

| 层次 | 在钟楼上检查什么 |
|---|---|
| Geometry | 哪些三角形属于玻璃？法线朝哪边？ |
| Vertex Attributes | 钟面采哪套 UV？法线贴图使用哪套 Tangent Basis？ |
| Material Binding | 哪个 Sampler 读取 Mask？何时写 Depth？ |

UV 接缝处，同一位置可能需要两组 UV。对使用单一 Index 索引整组属性的 Mesh，这意味着拆分顶点。若导入器只按 Position 焊接顶点，轮廓仍然正确，钟面却可能被拉花。检查导入前后的顶点总数有帮助，真正要比的是接缝两侧三角形各自读到的属性。

## 2　透明边缘怎样变成可见性？

用一个简化的 Alpha Test 做实验。令纹理采样值为 $a_t$，插值后的 Vertex Alpha 为 $a_v$，材质常数为 $k$，阈值为 $r$。假设当前 Shader 使用

$$
a = a_t a_v k,\qquad V = \mathbf{1}[a \ge r].
$$

若 $a_t=0.8$、$k=1$、$r=0.5$，把 $a_v$ 从 1 改成 0.5 就会让同一位置从通过变成丢弃。若完全跳过测试，输出 Alpha 为零也不会自动阻止普通 Opaque Pass 写入颜色和深度。这里假定没有其他覆盖率操作。这是教学公式，Wii U 特定材质的输入、比较函数与阈值需要分别确认。

再把镜头拉远。假设一个 2×2 区域只有一个不透明 texel，其余三个全透明。简单平均生成的下一层 Mip 只剩 0.25，在上述阈值下整块消失。近处轮廓正确、远处树冠稀疏时，可以固定镜头并锁定 Mip Level，比较各级通过测试的面积比例。这个实验也能把 Mipmap 问题与几何 LOD 切换分开。尚无依据据此断言原版使用了特定的 Alpha Coverage 保持算法。

## 3　社区怎样替换一个模型？

ZeldaMods 的 [Replacing models][models] 以替换已有模型为前提，配图使用 3ds Max，也提供 Blender 操作。教程使用带骨骼模型。下面把其中可以迁移到静态建筑的经验单独指出。

1. **导出参照物。** 在 Switch Toolbox 展开原模型的每个 Object，记录 Skin Count、Vertex Buffer 和属性格式。先保留一份原样往返的结果，便于定位转换损失。原样往返是本章建议。
2. **对齐并建立对应关系。** 教程建议让新旧 Object 名称尽量对应。DAE / FBX 导入界面会列出双方的对应项，影响 `Map Original Materials` 能否生效。名称在这里帮助导入器匹配对象，不能由此断言游戏按名称决定材质。
3. **检查变形与绑定。** 对蒙皮模型，教程演示了 Blender 的 Transfer Weights，并检查是否有顶点被拉向原点。静态楼块更应关注坐标、Winding、法线和 UV。两类模型都要逐个检查 Material Assignment。
4. **单独验证纹理。** [Replacing textures][textures] 说明 Wii U 工具流程中打开 Tex1 时要让对应 Tex2 同目录可用，Tex2 存放 Mipmap 数据。教程还将纹理名不匹配列为出现红色贴图时的排查项。这个症状不能单独证明出错位置。

替换现有模型时，原场景已经知道到哪里去找这个对象。若要让一座新楼出现在新的地点，还要分别解决对象定义、资源解析和场景放置。[Actor 参数教程][actor] 讲参数编辑，[Map unit][map] 描述地图里的固定放置与 AutoPlacement 的区别。[RSTB 教程][rstb] 解释资源解压后变大时为何要核查加载内存。这些资料各自只覆盖一环，未验证一套从空白工程新增城市的完整 Mod 流程。

## 4　Copy Material 究竟复制了什么？

教程里的导入映射与编辑器里的手动复制是两个入口。后者可以直接读 [FMAT.Copy][copy] 和 [FMDL.CopyMaterial][menu]。在所查版本的 [Wii U 分支][fields]，`SetCopiedMaterialData` 对目标 `MaterialU` 做如下赋值。

| 触发条件 | 赋值字段 |
|---|---|
| 进入该分支 | Flags、UserData |
| Render Info | **RenderState**、RenderInfos |
| Shader Options | 整个 ShaderAssign |
| Shader Params | ShaderParamData、ShaderParams、VolatileFlags |
| Textures | Samplers、TextureRefs |

这个表有两个实际用途。只勾 Shader Options 时，原目标的 RenderState 可能仍在。勾选 Textures 时，代码赋给目标的是采样器和引用，函数中没有复制纹理像素或重建 Vertex Buffer 的步骤。还要检查引用能否解析、Mesh 是否提供所需属性。这里也没有证明内存中的所有字段都会深拷贝。

因此，同样叫“沿用原材质”，可能指把新几何绑定到已有 Material，也可能指把部分字段写进另一个 Material。排查导入问题时，先问清作者做了哪一种操作。工具名里的 Switch 不限定这里的目标平台，[FMAT 的 Wii U 读写路径][platform] 可以单独检查。本文不推断 Switch 游戏的渲染行为。

## 5　沿一片真实树叶追到 Wii U 的边界

以 [Wii U 静态研究记录][leaf] 中的 `Obj_TreeBroadleaf_A_L / Mt_Treeleaf_00` 为例。记录给出了指定解包文件的摘要与偏移，换一个版本就要重新定位。

- 通过 FMDL 材质字典找到 FMAT，偏移为 `0x36c68`。从 FMAT 内 `+0x20` 的相对指针定位 RenderState，落在 `0x36d88`。
- 从 RenderState 的 `+0x0c`，即 `0x36d94`，按 Big Endian 读取 32 bit，记录值为 `0x0e`。该样本的初始 Alpha Test Enable 为 1。这个数不能直接当作 Alpha 阈值。
- [原研究的选项比对][options] 还发现，样本中 407 个静态选项要考虑 CPU 对四个字段的处理。仅比较资源中的 Shader Options 会漏掉状态修正。

这就解释了上一节为何值得检查 Render Info。即使纹理和 ShaderAssign 都相同，初始状态仍可能不同。要证明某帧真的丢弃了叶缘像素，还需要关联具体 Draw、绑定、实际程序和像素结果。这里没有新增 Cemu 抓帧，也没有把开篇的假想故障归给这棵树。

## 6　给独立 Renderer 的启发

Rust 的 [material_look][bake] 会解释某些 Shader Options。例如读取 `uking_normalmap_blend_ratio` 时，300 映射到 1.0，100 至 107 指向相应的常量槽。把所有值一律当成连续的混合权重会丢失语义。到 [StandardMaterial 构造处][render]，代码又明确标出部分 Roughness 选择属于独立实现。两端之间存在一次翻译。

对任意城市数据，可以把 **Material Template** 设计成一组可验证的输入要求。以钟楼为例，先验证墙面的 Opaque 基线，再给钟面增加 Emission Mask，最后单独处理透明玻璃。每一步都记录依赖哪些 UV、纹理通道、颜色空间和 Render State，缺失时给出可追踪的回退原因。道路、建筑这样的地理分类可以帮助选择初始模板，同一栋楼仍然可以拥有多种材质。

这是本 fork 的设计建议。社区工具证明了字段可以怎样编辑，静态研究说明了部分字段怎样被消费。任天堂内部是否也用这套模板组织美术生产，仍然未知。

### 可复现实验设计

固定相机、光照、曝光和几何，先用自制的矩形与二值遮罩。每轮从同一基线出发，保留输入摘要、导出后的字段差异和观察结果。

| 只改一项 | 优先查看 |
|---|---|
| 切换 Alpha Test | Color 与 Depth 中的外轮廓 |
| 用编号网格替换 Albedo，保留 Alpha | 采样位置与接缝 |
| 固定同一组 UV 并切换 Mip Level | 通过测试的面积比例 |
| 保持主视图，单独检查 Shadow Pass | 投影孔洞是否与可见轮廓对应 |

最后一项要允许光源视角、分辨率和 Bias 造成差异。上表是待做实验，未计入原版等价性验收。

<a id="references"></a>
## 原始参考与证据归属

以下均于 2026-12-14 核对。Wiki 链接固定到所读修订。社区作者对工作流的描述、工具本身的实现和本仓库的逆向记录分别列出。

- **ZeldaMods 社区教程**　[Replacing models · 11906][models]，重点读 Obtaining a Rig、原模型映射与最后的绑定检查。[Replacing textures · 11919][textures]，重点读 Tex1/Tex2 与故障排查。
- **ZeldaMods 场景和加载资料**　[Editing Actor Parameters · 10852][actor]、[Map unit · 11110][map]、[Updating the RSTB · 7433][rstb]。只用于说明替换模型以外的工作。
- **KillzXGaming / Switch-Toolbox**　[功能清单][tool]、[复制入口][copy]、[目标选择][menu]、[Wii U 字段赋值][fields]、[Wii U 读写分支][platform]。固定在 `70aae26`，未运行编辑器。
- **本仓库已有研究与实现**　[Wii U 静态匹配及样本范围][options]、[树叶偏移与摘要][leaf]、[Bake][bake]、[Renderer][render]。固定在 `fb2a964`。本章为 fork 的中文综合与实验设计，未新增底层逆向发现。参见[归属说明](provenance.zh-CN.md)。

[models]: https://zeldamods.org/wiki/Help:Replacing_models?oldid=11906
[textures]: https://zeldamods.org/wiki/Help:Replacing_textures?oldid=11919
[actor]: https://zeldamods.org/wiki/Help:Editing_Actor_Parameters?oldid=10852
[map]: https://zeldamods.org/wiki/Map_unit?oldid=11110
[rstb]: https://zeldamods.org/wiki/Help:Updating_the_RSTB?oldid=7433
[tool]: https://github.com/KillzXGaming/Switch-Toolbox/blob/70aae263da606733e720c97c7dd0e0ae24131594/README.md#L23-L34
[copy]: https://github.com/KillzXGaming/Switch-Toolbox/blob/70aae263da606733e720c97c7dd0e0ae24131594/File_Format_Library/FileFormats/BFRES/Bfres%20Structs/SubFiles/FMDL/FMAT.cs#L327-L330
[menu]: https://github.com/KillzXGaming/Switch-Toolbox/blob/70aae263da606733e720c97c7dd0e0ae24131594/File_Format_Library/FileFormats/BFRES/Bfres%20Structs/SubFiles/FMDL.cs#L410-L429
[fields]: https://github.com/KillzXGaming/Switch-Toolbox/blob/70aae263da606733e720c97c7dd0e0ae24131594/File_Format_Library/FileFormats/BFRES/Bfres%20Structs/SubFiles/FMDL.cs#L466-L492
[platform]: https://github.com/KillzXGaming/Switch-Toolbox/blob/70aae263da606733e720c97c7dd0e0ae24131594/File_Format_Library/FileFormats/BFRES/Bfres%20Structs/SubFiles/FMDL/FMAT.cs#L333-L338
[options]: https://github.com/zhumj1231/botw-renderer/blob/fb2a96414ed918b6fa879e38cd7b7ce00ba8c720/docs/research/wiiu-material-variants.md#L5-L14
[leaf]: https://github.com/zhumj1231/botw-renderer/blob/fb2a96414ed918b6fa879e38cd7b7ce00ba8c720/docs/research/wiiu-material-variants.md#L50-L75
[bake]: https://github.com/zhumj1231/botw-renderer/blob/fb2a96414ed918b6fa879e38cd7b7ce00ba8c720/crates/bake/src/models.rs#L1444-L1466
[render]: https://github.com/zhumj1231/botw-renderer/blob/fb2a96414ed918b6fa879e38cd7b7ce00ba8c720/crates/render/src/models.rs#L640-L662
