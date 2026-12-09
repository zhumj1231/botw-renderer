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

![地形小场景，两个不同精度的瓦片在接缝处过渡](../demos/previews/geometry-materials.png)

[打开 Geometry & Materials 交互实验](https://zhumj1231.github.io/botw-renderer/geometry-materials/)

## 2. Real-Time Shadows | 计算 direct lighting 的可见度

![Field Shadows 小场景，一块悬空遮挡板投影到地面，小人位于阳光和阴影的交界处](../demos/previews/field-shadows.png)

[打开 Field Shadows 交互实验](https://zhumj1231.github.io/botw-renderer/field-shadows/)

## 3. Terrain SSAO | 根据 camera depth 估计局部遮挡

![SSAO 小场景，墙角附近的地面像素标出四个深度采样点](../demos/previews/terrain-ssao.png)

[打开 Terrain SSAO 交互实验](https://zhumj1231.github.io/botw-renderer/terrain-ssao/)

## 4. Indirect Lighting | 区分方向信息和全局控制量

![环境光小场景，球体受 cubemap 各方向的颜色影响](../demos/previews/indirect-lighting.png)

[打开 Indirect Lighting 交互实验](https://zhumj1231.github.io/botw-renderer/indirect-lighting/)

## 5. Atmosphere and Day–Night Cycle | 天空和地表共享散射输入

![大气小场景，远近不同的小屋受到不同程度的雾化](../demos/previews/atmosphere.png)

[打开 Atmosphere & Day–Night 交互实验](https://zhumj1231.github.io/botw-renderer/atmosphere/)

## 6. Weather and Seasons | 天气状态、地表材质、粒子各有输入

![天气小场景，同一块路面上有露天和遮雨区域](../demos/previews/weather.png)

[打开 Weather & Surfaces 交互实验](https://zhumj1231.github.io/botw-renderer/weather/)

## 7. PBR, Full-Resolution Shading, and Display Mapping | 把各条输入合到同一个像素

![材质小场景，三颗球显示各自的高光和漫反射](../demos/previews/pbr.png)

[打开 PBR & Display 交互实验](https://zhumj1231.github.io/botw-renderer/pbr/)

## 怎样知道一个专题已经写到可以移植

一章至少给出输入的单位和坐标空间、公式与边界规则、输出及其消费者、时序和历史，以及一组不依赖游戏素材的验收输入与预期结果。纹理封装、color attachment slot和具体引擎的 Render Graph 节点放在实现笔记里。采样位置、texture filtering、color space 和量化只要会改变结果，就属于算法规格需要注明的条件。

| 专题 | 可以按正文动手验证的部分 | 要补齐才能完整复现原版的部分 |
| --- | --- | --- |
| Geometry and Materials | 比较 tile geomorph 前后的接缝，并检查前序 G-buffer 的材质混合 | 核对不同 terrain tiles 的 height slices、变体选择和资产生成 |
| Real-Time Shadows | 重建 terrain 的三层投影，并用合成几何验证 PCF、cascade selection 和 baked blend | 核对其他 scene modes 的原版 crop / caster bounds、sampler state 和其他 receiver 材质 |
| Terrain SSAO | 用四个预设深度和 half-resolution point sampling 重算 AO | 扩展到其他接收类别前须核对它们的算法与材质规则 |
| Indirect lighting | 观察两个 cubemap face 的历史更新和 LightAnalyzer 的逐级归约 | 补全探针、滤波历史与分析表各项的可移植规格 |
| Atmosphere and Day–Night Cycle | 分别读出天空、fog color、transmittance 和 linear HDR | 补全各层雾的参数与运行时切换规则 |
| Weather and Seasons | 检查地表 wetness、湿润高光和雪粒子的 depth test 与 additive blending | 核对天气与季节状态及其对所有渲染分支的影响 |
| PBR and Materials | 比较地形 direct BRDF、depth/normal guides 和 no-LUT display mapping | 按材质族补齐参数解码、光照公式和测试场景 |

正文中的算法可接入 Bevy 或其他允许自定义着色与 pass 的引擎。先用同一套合成输入比较中间结果，再比较原版抓帧。 [抓帧与实现附录](outdoor-frame-evidence.zh-CN.md) · [各模块的技术笔记](README.md)
