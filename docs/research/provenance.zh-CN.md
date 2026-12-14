# 研究文档从哪里来

[研究首页](README.md) · [读一帧](reading-an-outdoor-frame.zh-CN.md) · [Asset Authoring · 资源制作](asset-authoring.zh-CN.md) · [材质实现附录](material-architecture.zh-CN.md) · [外部资料与引用规范](sources.md)

**2026-12-14 核对。** GitHub 的 parent 与 source 均为 [ntngel1/botw-renderer](https://github.com/ntngel1/botw-renderer)。上游公开分支 `main` 的 [656ceeb](https://github.com/ntngel1/botw-renderer/commit/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b)（2026-10-04）也是共同祖先。写作前的 [rendering_deep_dive 快照](https://github.com/zhumj1231/botw-renderer/tree/72e13f79569b9b8b39e426a5879092d945d0167f) 为 `72e13f7`，相对上游独有 403 个提交，上游独有 0 个。本次只比较历史，没有合并上游。这里的数字固定于写作基线，不随以后提交变化。

## 先分清两种来源

- **谁在 Git 中加入这段内容？** 下表按两棵树的路径与 Git blob 比较。分支新文件可以引用上游结论，续写文件也可能只改了一行。行数描述改动规模，不能用于分配研究功劳。
- **结论研究的是什么？** Wii U 原生资源或指令、Cemu 转译与实帧、独立实现、作者推论分别标注。文件在 fork 中新增，不代表其中所有公式均由 fork 首次发现。Switch 需独立证据。

例如，树叶材料的[静态选项与程序族](wiiu-material-variants.md)已见于上游。树干、岩石写入 class 4 的[原段落](https://github.com/zhumj1231/botw-renderer/blob/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-field-shading.md#L187-L199)也能追到上游首次提交。分支后来在 [167b8b3](https://github.com/zhumj1231/botw-renderer/commit/167b8b3) 所涉及的地形研究中记录了地形输入，在 [5480bdd](https://github.com/zhumj1231/botw-renderer/commit/5480bdd) 中追踪了 3830 帧的树冠分类和交叠。[材质实现附录](material-architecture.zh-CN.md) 对照这些材料做了综合，没有把前人的静态分析当成本次新实验。

## 阅读路径与范围

想读成书正文，先读[一帧总览](reading-an-outdoor-frame.zh-CN.md)，其中第 1、7 节讲材质算法。复查具体实现时读[材质实现附录](material-architecture.zh-CN.md)，按需翻[抓帧附录](outdoor-frame-evidence.zh-CN.md)。想复查实验，先看[固定机位基线](wiiu-fixed-camera-baselines.md)和[被否决的假设](experiment-appendix.md)。最新工程状态看 [HANDOFF](../../HANDOFF.md)。

下表覆盖 `docs/research/`。基线共 32 份，10 份分支新建、11 份上游续写、11 份与上游相同。本次再新增正文与本索引，合计 34 份。表内比较链接固定在写作前，文件名链接则随当前分支阅读。`docs/demos/` 由分支新增，`docs/screenshots/` 在两棵基线树之间无变动。`HANDOFF.md` 是分支新增的研究记录。

## 分支新增 · 12 份

本次新增 [材质实现附录](material-architecture.zh-CN.md) 和本索引（`provenance.zh-CN.md`）。以下十份在 `72e13f7` 已存在，按加入该路径的提交列出。

- [README.md](README.md) · [`e5012f2`](https://github.com/zhumj1231/botw-renderer/commit/e5012f288b864e248b8bbdec4d812fa3b999db62)
- [experiment-appendix.md](experiment-appendix.md) · [`200d0eb`](https://github.com/zhumj1231/botw-renderer/commit/200d0eb655824e71a0bc20e9aaf54eea7b29cebf)
- [outdoor-frame-evidence.zh-CN.md](outdoor-frame-evidence.zh-CN.md) · [`372e3da`](https://github.com/zhumj1231/botw-renderer/commit/372e3dac3d81183d4feab3a8003360255f2f52f4)
- [reading-an-outdoor-frame.zh-CN.md](reading-an-outdoor-frame.zh-CN.md) · [`30c493f`](https://github.com/zhumj1231/botw-renderer/commit/30c493f73e1b854a2abbb602b73b819713b9e62a)
- [research_roadmap.md](research_roadmap.md) · [`47c18d7`](https://github.com/zhumj1231/botw-renderer/commit/47c18d799b014d007ad8cdeb03644b448d44922f)
- [roadmap_widget.html](roadmap_widget.html) · [`47c18d7`](https://github.com/zhumj1231/botw-renderer/commit/47c18d799b014d007ad8cdeb03644b448d44922f)
- [sources.md](sources.md) · [`e5012f2`](https://github.com/zhumj1231/botw-renderer/commit/e5012f288b864e248b8bbdec4d812fa3b999db62)
- [water1-sky-reflection.md](water1-sky-reflection.md) · [`d9130a3`](https://github.com/zhumj1231/botw-renderer/commit/d9130a350cc097023b6bf518a080e661737ee845)
- [wiiu-fixed-camera-baselines.md](wiiu-fixed-camera-baselines.md) · [`037c2d8`](https://github.com/zhumj1231/botw-renderer/commit/037c2d868f194cafd2e961568916042dd0a3148b)
- [wiiu-paired-tarrey-3830.md](wiiu-paired-tarrey-3830.md) · [`479f1df`](https://github.com/zhumj1231/botw-renderer/commit/479f1df420b9a2c0a626047de753d8fdb3c40ddb)

## 上游已有，分支续写 · 11 份

同一文档内的来源可从“逐行”打开 Git blame。最后触碰某行的提交未必是最初发现该机制的提交，追溯时还应查看修改前版本。

| 当前文档 | 上游与分支快照 | 增 / 删行 |
|---|---|---:|
| [eft-shaders.md](eft-shaders.md) | [上游](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/eft-shaders.md) · [逐行](https://github.com/zhumj1231/botw-renderer/blame/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/eft-shaders.md) | +124 / −1 |
| [light-shafts.md](light-shafts.md) | [上游](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/light-shafts.md) · [逐行](https://github.com/zhumj1231/botw-renderer/blame/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/light-shafts.md) | +37 / −14 |
| [weather.md](weather.md) | [上游](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/weather.md) · [逐行](https://github.com/zhumj1231/botw-renderer/blame/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/weather.md) | +154 / −0 |
| [wiiu-cemu-sessions.md](wiiu-cemu-sessions.md) | [上游](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/wiiu-cemu-sessions.md) · [逐行](https://github.com/zhumj1231/botw-renderer/blame/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-cemu-sessions.md) | +82 / −0 |
| [wiiu-character-shading.md](wiiu-character-shading.md) | [上游](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/wiiu-character-shading.md) · [逐行](https://github.com/zhumj1231/botw-renderer/blame/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-character-shading.md) | +347 / −5 |
| [wiiu-deferred-shading.md](wiiu-deferred-shading.md) | [上游](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/wiiu-deferred-shading.md) · [逐行](https://github.com/zhumj1231/botw-renderer/blame/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-deferred-shading.md) | +2095 / −2 |
| [wiiu-field-shading.md](wiiu-field-shading.md) | [上游](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/wiiu-field-shading.md) · [逐行](https://github.com/zhumj1231/botw-renderer/blame/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-field-shading.md) | +349 / −12 |
| [wiiu-render-cpu.md](wiiu-render-cpu.md) | [上游](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/wiiu-render-cpu.md) · [逐行](https://github.com/zhumj1231/botw-renderer/blame/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-render-cpu.md) | +1 / −1 |
| [wiiu-shader-containers.md](wiiu-shader-containers.md) | [上游](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/wiiu-shader-containers.md) · [逐行](https://github.com/zhumj1231/botw-renderer/blame/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-shader-containers.md) | +64 / −1 |
| [wiiu-sky-resources.md](wiiu-sky-resources.md) | [上游](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/wiiu-sky-resources.md) · [逐行](https://github.com/zhumj1231/botw-renderer/blame/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-sky-resources.md) | +49 / −3 |
| [wiiu-water-variants.md](wiiu-water-variants.md) | [上游](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/wiiu-water-variants.md) · [逐行](https://github.com/zhumj1231/botw-renderer/blame/72e13f79569b9b8b39e426a5879092d945d0167f/docs/research/wiiu-water-variants.md) | +113 / −0 |

## 上游原文 · 11 份

下列文件在两个基线提交中的内容逐字节相同。

- [eft-custom-blocks.md](eft-custom-blocks.md) · [上游原件](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/eft-custom-blocks.md)
- [eft-runtime.md](eft-runtime.md) · [上游原件](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/eft-runtime.md)
- [elink.md](elink.md) · [上游原件](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/elink.md)
- [model-water-glass.md](model-water-glass.md) · [上游原件](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/model-water-glass.md)
- [umii.md](umii.md) · [上游原件](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/umii.md)
- [wiiu-ai-framework.md](wiiu-ai-framework.md) · [上游原件](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/wiiu-ai-framework.md)
- [wiiu-aidef.md](wiiu-aidef.md) · [上游原件](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/wiiu-aidef.md)
- [wiiu-as-frame-ctrl.md](wiiu-as-frame-ctrl.md) · [上游原件](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/wiiu-as-frame-ctrl.md)
- [wiiu-material-variants.md](wiiu-material-variants.md) · [上游原件](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/wiiu-material-variants.md)
- [wiiu-postfx-materials.md](wiiu-postfx-materials.md) · [上游原件](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/wiiu-postfx-materials.md)
- [world-port-map.md](world-port-map.md) · [上游原件](https://github.com/ntngel1/botw-renderer/blob/656ceeb6ab2dd0eb0d6fa352cd1a3adddf0ec10b/docs/research/world-port-map.md)

## 以后如何维护

每次更新记录上游 SHA 和研究分支 SHA。先用 `git merge-base` 确定共同祖先。若上游继续开发，用共同祖先分别对照两端，避免把上游新增误算为分支删除。用 `git diff --name-status -M` 检查重命名，用 `git blame -L 起始行,结束行` 核对关键段落。若修改原文，将其移入续写栏，保存原件链接。新增章节注明哪些来自既有研究、哪些是本次新增的验证。
