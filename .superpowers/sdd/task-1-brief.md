# Captain Merged GGUF Ship Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace MiniCPM with one pinned **merged Supra-Captain Q8_0 GGUF** as the default on-device generative model on Android and Windows.

**Architecture:** Train/continue LoRA stays offline; release merges adapter into Supra base and ships a single GGUF. Android JNI and desktop `llama-server` both `load`/`-m` that file (no `--lora` for the product default). Dump/triage stay on existing heuristics/GGUF+grammar; GLiNER is out of scope.

**Tech Stack:** Kotlin, llama.cpp JNI (`LocalAiEngine`), desktop `llama-server`, GGUF Q8_0, existing GBNF + DataStore prefs, Robolectric/JUnit tests.

**Spec:** [docs/superpowers/specs/2026-11-28-captain-merged-gguf-ship-design.md](../specs/2026-11-28-captain-merged-gguf-ship-design.md)

## Global Constraints

- Quant: **Q8_0** only for this ship (no Q6 default).
- **Hard cut** MiniCPM — remove catalog/download pins and default discovery; no migration path.
- Weights **not** committed to git; pin **filename + bytes + SHA-256** in code/docs.
- Ship default must **not** require `llama-server --lora`.
- Dump/triage: **no** ONNX/GLiNER in this plan.
- Acceptance target: product suite ~**0.93** mean @ ~**1 s** on i5-8350U-class Windows CPU for the **merged** file.
- User-facing name: **Captain** / Supra-Captain — not “Claude-Opus-Fable5”.


---

### Task 1: Produce and pin the merged Captain Q8 GGUF

**Files:**
- Modify: `tools/merge_supra_lora_to_gguf.py` (output path/name if needed)
- Create (local only, gitignored): merged `*.gguf` under the models cache used by benches
- Modify: `docs/superpowers/plans/2026-11-28-captain-merged-gguf-ship.md` only if pin values need recording in a follow-up commit message — **pins go into Kotlin constants in Task 2**

**Interfaces:**
- Consumes: ship LoRA adapter dir + Supra2.5-Pro-Instruct HF base (same as today’s merge script defaults)
- Produces: `Supra2.5-Captain-Q8_0.gguf` (exact filename), `MODEL_BYTES`, `MODEL_SHA256` hex lowercase

- [ ] **Step 1: Run merge + quantize**

```powershell
cd C:\Users\CT\Downloads\anchor
python tools/merge_supra_lora_to_gguf.py
# If adapter path differs, pass the ship adapter directory explicitly per script --help
```

Expected: script prints output GGUF path; file exists; size roughly tens of MB (≪ MiniCPM 1.15 GB).

- [ ] **Step 2: Record pins**

```powershell
$f = Get-Item "C:\Users\CT\Downloads\anchor-bench-models\Supra2.5-Captain-LoRA-Q8_0.gguf"
# Rename/copy to canonical ship name if script still uses LoRA in the filename:
Copy-Item $f.FullName "C:\Users\CT\Downloads\anchor-bench-models\Supra2.5-Captain-Q8_0.gguf" -Force
$ship = Get-Item "C:\Users\CT\Downloads\anchor-bench-models\Supra2.5-Captain-Q8_0.gguf"
$sha = (Get-FileHash $ship.FullName -Algorithm SHA256).Hash.ToLower()
Write-Output "BYTES=$($ship.Length)"
Write-Output "SHA256=$sha"
```

Expected: print `BYTES=` and `SHA256=` used in Task 2.

- [ ] **Step 3: Smoke the merged file on desktop acceptance suite**

Point the bench harness at the merged GGUF (same way prior Supra benches selected model path — env/flag used by `tools/bench_supra_final_greedy.py` / shared candidate harness). Run:

```powershell
python tools/bench_supra_final_greedy.py
```

Expected: overall mean score ≈ **0.93**, mean latency ≈ **1.0 s** on the evaluation laptop. If score collapses vs adapter+`--lora`, stop and fix merge/export before any app wiring.

- [ ] **Step 4: Commit tooling-only tweaks if the merge script needed a rename/flag**

```bash
git add tools/merge_supra_lora_to_gguf.py
git commit -m "chore: align Captain merge script output name for ship GGUF"
```

(Skip commit if script unchanged.)

---

