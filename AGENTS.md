# BotW renderer research

Read [CLAUDE.md](CLAUDE.md) for repository rules, [HANDOFF.md](HANDOFF.md)
for the active checkpoint, and the [research index](docs/research/README.md)
for the research workflow.

Before a rendering module, check existing project notes and search for
prior research across languages. Cite the original work and record what
platform, revision and scene it applies to. Keep developer statements,
original-game capture and static evidence, independent renderer results,
inferences and open questions distinct.

For Wii U Vulkan shader investigation, check the local title's Cemu
`shaderCache/precompiled/*_spirv.bin` first. Use the
[offline cache inspector](tools/research/inspect_cemu_spirv_cache.py)
and verify a known variant against the captured module's SHA-256.
Use the transferable cache or game resource bytecode for the original
Latte program. Use RenderDoc to establish draw resources, constants,
render state and pass order or to identify a cache miss.

At each milestone, update the relevant module note and capture checklist
with reproducible evidence and the next unresolved check. Record algorithm
and pass behavior before fitting parameters or measuring savings.
Update both docs/research/research_roadmap.md and docs/research/roadmap_widget.html
at every milestone. Keep the active node, evidence, open tests and acceptance
counts consistent. A diagnostic result alone does not pass a visual gate.
Follow the repository's rules for keeping game assets and raw captures local.

On Windows run automated RenderDoc replays through
[`run_renderdoc_replay.ps1`](tools/research/run_renderdoc_replay.ps1).
It waits for the expected fresh report and closes the replay process
tree that it started. Keep interactive windows and other sessions'
replays available.

## Parallel work and model budget

Use `$multi-model-workers` for substantive research and implementation.
At the start of each batch, identify the main agent's critical path and
dispatch at least one independently verifiable task when an eligible
worker is available. Start the worker before doing that task yourself
and keep the critical path moving while the worker runs.

- Keep shared RenderDoc/Cemu replay and final integration on the main
  path. Delegate independent source research, shader or code review,
  capture-derived checks within the approved data scope, and disjoint
  implementation. Use a separate worktree for each file-writing worker.
- For comparable work, use available Kimi or Grok subscription allowance
  when the data can be shared. For native work, choose Luna for bounded
  checks, Terra for structured debugging, and Sol for work that needs
  stronger reasoning. Use a narrow brief with only the required context
  and an explicit acceptance check. Obtain approval before sharing
  private material with an external provider.
- Before starting a shareable task locally or assigning it to a native
  subagent, record the first-choice external provider and its fallback.
  If Grok fails its login, model, or dispatch check, try Kimi Code via KAP
  when it fits the brief. If Kimi fails, try Grok when it fits. Keep the
  main path moving during those checks. An external route is dispatched
  only when the provider accepts the brief. If both routes are unsuitable
  or blocked, record the specific reason for each and proceed locally.
- Include actual dispatches, accepted results, and any measured time or
  quota use in the batch update. If the batch runs solo, state why at
  the start, such as a serial replay dependency, unavailable worker, or
  a mechanical change whose handoff would cost more than the task.
  Reassess delegation when a new independent task emerges.
