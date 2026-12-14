# Water 1 • separating sky radiance, reflection and bloom

Wii U JP v208 through Cemu/Vulkan, graphics packs disabled. Viewer Vulkan on RTX 4080.
Event IDs are local to each capture. Linear RGB below precedes display conversion.
The control is the SRT-enabled viewer at 636fad8. Use the same camera, cloud state,
phase and masks for A/B. These observations do not establish Switch behavior.

## Is the top strip sky?

9648 has a pitch of −27.359° with a 50° vertical FOV. Even the centre of
the top edge looks below horizontal. At (700,2) the original E3077 sky draw
has finite scene depth 0.999054 and black output there. E7427 water composition
has RGB (0.332,0.480,0.313). Viewer E8757 water depth 0.010185 beats opaque
0.009482 in reverse Z. Call rows 0–109 **upper scene**, not a pure sky ROI.
This one pixel cannot classify all the other pixels.

| Boundary at 9648 | Original | Viewer |
|---|---|---|
| HDR E8046 / E8786 | .34375 .48828 .31250 | .36182 .51465 .34009 |
| Bloom near sample (nearest texel) | .0542 .07812 .05176 | .00008 .00004 .00001 |
| Composite E8297 / E8998 | .32063 .46041 .26979 | .27515 .41284 .25537 |

The sign flips between HDR and composite. The nearest texel is a diagnostic,
not a reconstruction of the filtered value. The original binds a 320×180
bloom texture, the viewer 160×90. Match the mask before changing blur or tone.

## Test the sky independently

E212 RID 22208 RGBA16F 256² feeds E804 and E3077 with amplifier 1.
Compare rows [128,256) against the same rows of the viewer Look LUT
(atlas x=0, y=65, RID 1710). RGB MAE 0.000951, sum(abs(error))/sum(reference)
0.084%. This tests the above-horizon LUT, not cloud radiance or exposure.
Enabling BOTW_CUBE_SKY_AMPLIFIER worsened all three frames. Leave it off.

## Match dimensions and world axes

E7427 RID 22944 R11G11B10_FLOAT mip 0/3 versus E8757 RID 401 RGBA16F
mip 2/5. Face order in world space +X, −X, +Y, −Y, −Z, +Z.
Numbers are means over the upper half of each published face, not a single
reflected ray or solid-angle integrals.

| Size and face | Original RGB | Viewer RGB |
|---|---|---|
| 64 −X | .594 .685 .531 | .753 .819 .679 |
| 64 −Z | .720 .793 .609 | 1.047 1.052 .842 |
| 64 +Y | .343 .488 .443 | .313 .462 .443 |
| 8 +Y | .356 .460 .296 | .365 .480 .379 |
| 8 −X | .426 .495 .316 | .613 .658 .488 |
| 8 −Z | .439 .523 .329 | .619 .677 .505 |

Native raw RID 24290 at E814 gives R .613/.742 on −X/−Z, versus
.594/.720 published. E804/810/814 target slice 5. Faces 1 and 4 may be
inherited. Their capture time and the matching viewer raw values remain
unresolved. A single global gain cannot explain opposite signs across faces.
Next compare raw and published values along actual water reflection vectors,
separating sky-only directions from occluded terrain and clouds. If raw agrees,
check the filter and publication cadence before changing materials.

## Recover the missing state

The original mask draws E8793/8056/7882 (8699/9648/10525) share a shader.
The pairs (mask_weight.w, mask_param.z) are (−.952221,.368819),
(−3.082838,.170015), (−4.880839,.163750). Viewer 9648 gives
(−12.331190,.113344), with matching RGB weights and nearly equal clamp
267.976 vs 267.974. Ratios 0.25 and 1.5 suggest retained heavy rain.
See [TempMgr](wiiu-render-cpu.md) and [post FX](wiiu-postfx-materials.md).
A single capture does not give the last rain time or prove the unique weather.

The optional viewer flag `--bloom-history thunderrain` seeds the existing
Moisture state with authored factors and the full hold at scene start only
when current weather has no moisture entry. Current weather takes precedence.
This assumes the prior weather just ended. The timer advances with game time
and the existing chase resumes on expiry. No change to air moisture, sky,
cubemap or default execution. The later 10525 frame tests transfer.

## Replay the measurements

Use NumPy and tightly packed mip exports (six layers, no row padding).
From the repository root with h pointing at the private hdr directory in PowerShell:

```powershell
$h='../local-evidence/w14c-check/hdr'; python tools/research/compare_water_sky.py --lut "$h/nativeLUT.json.22208" "$h/viewerSky.json.look" --cube 64 "$h/nativeSky.json.22944.64" "$h/viewerTrace.json.401.64" --cube 8 "$h/nativeSky.json.22944.8" "$h/viewerTrace.json.401.8"
```

Use the Water 1 SRT camera recipe with `--cube-no-feedback`,
`--cube-terrain-analyzer-diffuse`, frozen time and the corresponding cloud state.

| Frame | Game time | Weather | Air moisture % | Water phase |
|---|---|---|---:|---:|
| 8699 | 16:00:00 | thunderrain | 31.6891 | .87425734 |
| 9648 | 16:32:01.546 | bluesky | 31.5205 | .1454001963 |
| 10525 | 17:01:15.077 | bluesky | 27.9205 | .39597168 |

## Results and decision

Environment RGB8 MAE = sum of absolute channel errors / (3 × valid pixels),
1280×720, HUD + ACTOR exclusions from score_fixed_baselines.py.
History was enabled on both dry frames only. The rain row is a repeat control.

| Frame | SRT baseline | Sky amplifier | History | Upper scene baseline → history |
|---|---:|---:|---:|---:|
| 8699 | 7.12632 | 8.37529 | 7.12636 | 5.22 → 5.22 |
| 9648 | 11.48622 | 15.21438 | 10.89928 | 14.97 → 9.06 |
| 10525 | 11.26386 | 16.47274 | 16.58520 | 11.98 → 15.20 |

At 9648 (700,2) original RGB8 [153,179,142], baseline [145,173,138],
history [158,185,147]. The brighter version overshoots. In the glint box
x=[900,1280), y=[260,360), R>200 counts are 13765 / 11999 / 15577.
At 10525 those counts are 17139 / 18130 / 30403. The full hold is a poor
model for the later frame. Keep the baseline and retain this negative control.
Next extract the 10525 viewer mask constants and compare normalized factors
before inferring hold expiry or chase state. Do not key runtime behavior by
frame ID. Recheck all six Phase 1 images before promoting any default change.

<a id="w1-cs"></a>
## TODO W1-CS · Cloud Shadow 边缘与湖面明暗对照

2026-12-15 · 待筛旧帧，按需补抓。独立 Renderer 的开阔水面上，部分云影呈边界清楚的小块暗斑。待查明阴影边缘是否比 Wii U 参考更窄、阴影中心是否更暗，以及差异最早出现在哪个 Pass。自然湖泊也能出现相同构图。当前观察不能证明原版有偏差，也不能直接归因于环境差异。

### 1. 先确认旧帧能回答什么

- [ ] 复查 [Water 1 原记录][cs-w1] 的海利亚湖东岸 tower09。先筛晴天 9648，再筛黄昏 10525。8699 雷雨只作天气对照。在开阔深水中找一条完整的受光区、过渡带、阴影内部剖面，避开浅滩、岸线、泡沫、实体投影和饱和高光。用投影采样值确认是云影，排除楼山倒影与水深变化。9648 的 EID 6285 / 7427 可定位 TeraWater / field_water；其他帧重新追踪。
- [ ] 若旧帧含有效剖面和可追踪的中间结果，直接复用。否则只补一帧 Wii U JP v208 经 Cemu/Vulkan 的晴天或少云湖面，关闭 Graphics Packs。优先让同一条阴影边缘跨过普通水面与 Sun Glint 带，能延伸至陆地更好。仅在仍无法分离距离或高光因素时补第二视角。记录区域、版本、分辨率、FOV、相机、时间、天气、云层状态、投影相位与曝光。捕获文件本地保留，仓库只记复现参数、事件、数值和结论。

### 2. 从投影输入追到最终画面

- [ ] **Projection**　以 [Wii U EU v208 静态分析][cs-static] 的 PS 112 为线索，在本帧验证实际写入程序。记录 gsys_projection0 绑定、格式与颜色空间、Mip 链、Sampler、投影矩阵、偏移、View Depth、请求及实际 LOD、proj0 与 proj_shadow_off。对照 [viewer 采样][cs-sample] 和 [Sampler][cs-filter]。LOD 请求为 0.005 × View Depth，层内 Linear、层间 Nearest。查明有无 Mip 上限及切级，不能仅凭 Nearest 判定边缘过硬。
- [ ] **Shadow**　核查水面实际读取的 Shadow 通道、分辨率、过滤与重建。逐点区分 Cloud Visibility 和几何阴影，记录过渡带在写入、重建和消费后的宽度。viewer 的 [sun_share][cs-sun] 在水面直接采云影，需核对两侧实际采样位置。
- [ ] **Composition**　分别比较 Direct Diffuse、Sun Glint、Cubemap × Fresnel、透射及雾，保留 Bloom / Display Mapping 前后的剖面。[viewer 合成][cs-compose] 中 Glint 乘 Visibility，水体直射使用 saturate(Visibility + 0.25)，Fresnel 另有调制。检查究竟是哪一项拉大反差。标记实测值与公式重建值。原湖面 TeraWater 与独立实验的 ModelWater 分开记录。

### 3. 验收与判读

- [ ] 同机位、同相位、同曝光比较。对齐云影位置后沿边缘法线取多条平行剖面，另记对齐前位移。以两侧平台值归一化，报告 10%–90% 过渡宽度（像素及按水面交点换算的米数）、阴影区与受光区线性亮度比、样本数和离散范围。若两侧无稳定平台，标为不可测。普通水面与高光带分列，避免用整图 MAE 代替。
- [ ] 记录最早产生稳定差异的阶段。输入不同先查相位、投影与 Mip；输入一致但 Shadow 不同查重建；Shadow 一致再查合成及后处理。若参考本身同样硬，保留等价性结论，另列美术调优。没有匹配证据时保持开放。基线不改 Mip Bias 或阴影强度。此项独立于既有 Water 1 目检验收，不推断 Switch。

[cs-w1]: https://github.com/zhumj1231/botw-renderer/blob/54f3b736b4d00b54be609d5c14f3d381ce556dd9/docs/research/research_roadmap.md#L76-L90
[cs-static]: https://github.com/zhumj1231/botw-renderer/blob/54f3b736b4d00b54be609d5c14f3d381ce556dd9/docs/research/wiiu-render-cpu.md#L768-L789
[cs-sample]: https://github.com/zhumj1231/botw-renderer/blob/54f3b736b4d00b54be609d5c14f3d381ce556dd9/crates/render/src/clouds_common.wgsl#L119-L134
[cs-filter]: https://github.com/zhumj1231/botw-renderer/blob/54f3b736b4d00b54be609d5c14f3d381ce556dd9/crates/render/src/clouds.rs#L1507-L1547
[cs-sun]: https://github.com/zhumj1231/botw-renderer/blob/54f3b736b4d00b54be609d5c14f3d381ce556dd9/crates/render/src/field_water.wgsl#L160-L173
[cs-compose]: https://github.com/zhumj1231/botw-renderer/blob/54f3b736b4d00b54be609d5c14f3d381ce556dd9/crates/render/src/field_water.wgsl#L233-L256
