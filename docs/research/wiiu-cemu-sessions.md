# Wii U Cemu shader capture sessions

## Identity and scope

Observed 2026-09-28: Cemu 2.6, Vulkan, macOS Apple GPU; BotW EU title
`00050000101c9500`, update v208. The installed update RPX matches SHA256
`ba58da5b95ce929e005d058ceb08b9b2788d1ab2bbc8a6c189bbadca0bb34d30` from
[CPU analysis](wiiu-render-cpu.md). Retail version remains unconfirmed.
Use [exact-byte matching](wiiu-shader-containers.md#matching-a-cemu-runtime-dump)
against the existing 36,112 extracted code files; preserve all aliases.

The user reported visiting every suggested route point briefly, including
night, water and lava, without testing all weather conditions. This is a
user observation, not a file-to-scene mapping or matched-frame capture.
They confirmed restarting Cemu without re-enabling shader dumping, and
then re-enabled dumping. The user controls all game launches.

## Local snapshots

Snapshots live under the configured `reference` root's `cemu-sessions/`.
Each directory contains `shaders/`, a SHA256/size/mtime `snapshot.json`,
`cemu-log.txt` and exact-byte `matches.json`. Keep these outside Git.
These are accumulated-directory snapshots, not isolated scene captures.

| Snapshot | Binary files | Unique byte hashes | Matched files | Unmatched |
|---|---:|---:|---:|---:|
| `20260928T011247Z-first-observed` | 50 | 45 | 36 | 14 |
| `20260928T011820Z-dump-enabled` | 124 | 108 | 90 | 34 |
| `20260928T012415Z-cache-replay` | 3536 | 2442 | 2466 | 1070 |

Each binary has a corresponding translated text file. The first snapshot's
source mtimes are 00:15–00:18 UTC (04:15–04:18 local), preceding the logged
current Cemu start at 04:32 and title launch at 04:33. It cannot represent
the entire reported tour. Its `observations.json` records the later user
clarification separately from the original snapshot metadata.

The second snapshot was taken while the directory was growing. Individual
files were stable across each read; no unstable files were skipped, but
the directory snapshot is not atomic. Its log still starts at 04:32, so
startup cache replay has **not** been observed in this snapshot.

Matched file counts by archive family (not unique programs or draws):

| Family | First snapshot | Dump-enabled snapshot |
|---|---:|---:|
| `uking_mat` | 34 | 79 |
| `agl_common` | 2 | 2 |
| `uking_sys` | 0 | 7 |
| `uking_pass_shader` | 0 | 2 |

In the second snapshot, the pass matches are VS candidates 270/274 and PS 271. They do not
establish the previously investigated tone-map PS 547/549 or sky PS 419.
No terrain-water archive match was present in those first two snapshots. Absence does not prove
absence from rendering. Unmatched programs remain unresolved; do not infer
their family or blame graphics mods without checking the bytes and sources.

## Verified startup replay

The user performed another launch. The new log records Cemu start at
05:22:36 local, title mount at 05:22:40, and title run at 05:22:42. An initial
inspection found 3,531 binary/text pairs, all written at 01:22:42–01:22:43
UTC (05:22 local). Combined with the cache-reader source below, this is
strong evidence that startup replay recovered the accumulated programs.
The later saved snapshot contains 3,536 pairs; gameplay can add more files.
No unstable files were skipped during the snapshot.

Exact matches now span 15 archive families, including 7 terrain-water dump
files, 21 terrain files, 77 pass-shader files and 52 postfx-technique files.
These family counts count files, not unique programs, and are not additive
where code aliases cross archive boundaries. The saved `summary.json`
contains the full family breakdown.

The previously studied tone-map PS 547 is present as
`37040a485a29d54e_00000000000003c9_ps.bin`. No exact match was found for
LUT variant PS 549, sky PS 419 or terrain-water program 0 VS. These are
remaining identification/coverage questions, not requests to repeat the
route. Other variants, runtime changes and unmatched code need examination
before asking for a specific scene. The 1,070 unmatched files are retained.
An exact match alone does not establish a unique variant when aliases exist.

The dump is sufficient to continue research. Do not ask the user to collect
all locations or weather upfront. Request a targeted capture only when an
identified missing program or uniform question requires it.

The dump is incomplete by construction: it contains only programs that the
user's sessions (or the replayed cache) have triggered. A program or
variant missing from it may still exist in the game. Do not treat its
absence as evidence, and do not substitute a guessed shader. Tell the user
which program is missing and ask them to trigger it by playing, naming the
scene, time of day, weather and effect that should use it.

## Windows Vulkan cache cross-check

The Windows Wii U JP v208 session uses title ID `00050000101c9300`.
Its `shaderCache/precompiled/00050000101c9300_spirv.bin` was read
directly as a Cemu V3 FileCache. At the time of inspection it was
60,719,934 bytes and held 2,457 SPIR-V modules, comprising 1,515 VS
and 942 FS modules. The separate transferable shader bank was
4,139,524 bytes. The stable Vulkan pipeline cache was 1,717,461 bytes.

In zero-pack frame 85916 E13504, RenderDoc reports
`shader_38bb1acf00f51080_000000000000384b` for the
`FieldHaze_Plus` fragment shader. Cache key
`38bb1acf00f51080:0000000000878b29` yielded a 19,224-byte module
with the same SHA-256 as the actual draw:
`feef994b4a450ef8af9e2759ed522f75891960008e1a7629a811e24848e1ff4f`.
This validates offline lookup for one known shader. Cache keys encode
the stage and shader hashes. Use the draw ID and byte digest to link
records. Draw resources, render state and ordering still come from
capture evidence.
The vertex peer `shader_977a84e084888dda_0000000000000000` also
matches byte-for-byte. Its second cache key is `000000000a16374c`,
size is 216,372 bytes and digest is
`527c9c0747e4a3f5213c79be3f030535a5806938b5287f7ab93bf6ee7585915c`.
The vertex module passes universal SPIR-V 1.3 validation. The Vulkan 1.1
validator flags a `DescriptorSet` decoration on a vertex input.
Treat the byte-identical modules as Cemu translation evidence and
inspect environment-specific validation separately.
See the [Vulkan module cache implementation](https://github.com/cemu-project/Cemu/blob/v2.6/src/Cafe/HW/Latte/Renderer/Vulkan/RendererShaderVk.cpp#L268)
and [FileCache payload reader](https://github.com/cemu-project/Cemu/blob/v2.6/src/Cemu/FileCache/FileCache.cpp#L491).

Run [`inspect_cemu_spirv_cache.py`](../../tools/research/inspect_cemu_spirv_cache.py)
with the local cache path to inventory execution stages. Add
`--base-hash 38bb1acf00f51080` and the capture digest with `--sha256`
to find the verified fragment module. `--output` exports one match to
a new file for disassembly.

## Recover cached shaders before repeating the route

Cemu 2.6's cache readers call both translated and raw shader dump functions
when loading vertex, geometry and pixel entries; see
[`LatteShaderCache_readSeparable*Shader`](https://github.com/cemu-project/Cemu/blob/v2.6/src/Cafe/HW/Latte/Core/LatteShaderCache.cpp#L687),
especially lines 727–728, 768–769 and 805–806. This source fact supports
trying cache replay before another full tour; the local startup result is
recorded above.

1. After opening Cemu, enable **Debug → Dump → Dump shaders before launching
   BotW**. Recheck the toggle after every Cemu restart.
2. Launch BotW normally and allow cache loading to complete. Keep the cache.
3. Snapshot the dump and run the matcher again; compare family coverage and
   exact target programs. Only then request missing scenarios from the user.

Observed local paths on this machine:

- Dump: `~/Library/Application Support/Cemu/dump/shaders`.
- Transferable cache:
  `~/Library/Caches/Cemu/shaderCache/transferable/00050000101c9500_shaders.bin`
  (5,758,689 bytes when inspected). It is outside the user-data directory.

Loading an accumulated cache may recover programs from earlier encounters;
it cannot establish which scene used them or enumerate every possible game
variant. Shader bytes/text also do not capture uniform values, textures,
draw order or final-frame fidelity. Keep weather coverage and matched-scene
A/B open. Do not delete caches or relaunch the game on the user's behalf.

## Next check

Reuse the saved startup snapshot. Analyze matched translated shaders and
preserve native aliases, starting with tone-map PS 547 and the observed
terrain-water candidates. Investigate unmatched files and absent target
programs before requesting targeted scenarios. Continue CPU uniform tracing;
no extraction rerun or further broad user tour is needed.

## Windows Target Control without keyboard input

Verified with RenderDoc 1.38 and Cemu 1.26.2f on Vulkan. Launch Cemu
under `renderdoccmd capture` and let it reach a presenting screen.
The helper selects the local control connection by the Cemu process
ID, waits for Vulkan, calls `TriggerCapture(1)` and receives
`NewCapture`. It opens the resulting file for replay and records
the number of draws, present events and backbuffer format. Use the
embedded Python from the same RenderDoc installation.

```powershell
$env:BOTW_TC_PID = [string](Get-Process -Name Cemu -ErrorAction Stop).Id
$env:BOTW_TC_REPORT = Join-Path $env:TEMP 'botw-target-control.json'
$env:BOTW_TC_REQUIRE_BACKGROUND = '1'
$script = (Resolve-Path .\tools\research\renderdoc_target_control.py).Path
$qrenderdoc = 'C:\Program Files\RenderDoc\qrenderdoc.exe'
& .\tools\research\run_renderdoc_replay.ps1 -RenderDoc $qrenderdoc -ReplayScript $script -Report $env:BOTW_TC_REPORT
Get-Content -LiteralPath $env:BOTW_TC_REPORT
```

The example assumes exactly one Cemu process. Use a new report path
per run. Set `BOTW_TC_REQUIRE_BACKGROUND` for a background test or
remove the variable to trigger immediately. Cemu needs to keep presenting
for a capture to occur. No window activation or synthetic keyboard
input is used. The helper leaves other Target Control clients connected
and reports an error if it cannot connect to the selected PID.

Two live tests saved frames 77229 and 78333, both of which replayed.
The second test kept another window in the foreground throughout the
capture checks. It produced 4,126 draw calls and one Present at
1280×720. Raw capture and report files are kept locally.
[RenderDoc Target Control example](https://github.com/baldurk/renderdoc/blob/v1.x/docs/python_api/examples/renderdoc/remote_capture.rst)

### Windows launcher stops before Python

Check the fresh RenderDoc log for the `running …script.py` line.
On the tested 1.38 installation, startup stopped on
`Read invalid empty JSON data` while
`%APPDATA%\qrenderdoc\UI.config` was zero bytes. After all
QRenderDoc instances exited, moving just that empty file to a
dated backup restored both a trivial script and the 133790
capture replay through the repository runner. Retain the
backup and protect any nonempty user configuration. The
[startup source](https://github.com/baldurk/renderdoc/blob/v1.38/qrenderdoc/Code/qrenderdoc.cpp)
shows the config load before script execution.
