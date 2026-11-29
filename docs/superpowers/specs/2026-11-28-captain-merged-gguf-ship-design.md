# Captain on-device ship: merged Supra GGUF (Android + Desktop)

**Date:** 2026-11-28  
**Status:** Approved for planning  
**Product:** Anchor — local Captain (breakdown / replan / chat); dump/triage unchanged in this version  
**Related:** [ADR 0001](../../decisions/0001-captain-supra-lora.md), [Captain SLM case study](../../captain-slm-selection.md)

## Problem

Generative Captain quality/latency was validated on Windows as **Supra2.5-Pro-Instruct Q8 + Captain LoRA** via `llama-server --lora`. Android still pins **MiniCPM5 ~1B** through JNI `load(path)` only (no LoRA). Desktop UX/docs still center MiniCPM. I need one ship artifact that works on **both** platforms without a second runtime in this version.

## Goals

- Replace MiniCPM with a **single merged** Supra-Captain **Q8_0** GGUF as the default on-device generative model on **Android and Windows**.
- Preserve existing GBNF grammars, validators, and heuristic fallbacks.
- Dump/triage move to multitask TinyBERT ONNX (separate design); this Captain ship does not change that classifier.
- Measure ship claims on the real runtimes (Android JNI / desktop `llama-server`), not Transformers CPU eval.

## Non-goals (this version)

- GLiNER / ONNX Runtime on Android or desktop (explicit **next version**).
- Runtime LoRA attach in Android JNI or required `--lora` for the ship default.
- Q6 (or other) quants as default without a passing acceptance A/B.
- macOS desktop.
- Embedding Python / PyTorch in the app.
- Migrating or dual-supporting installed MiniCPM weights (no meaningful install base yet — **hard cut**).

## Decision summary

| Topic | Choice |
|---|---|
| Generative weights | Merge Captain LoRA into Supra base → one **Q8_0** GGUF |
| Android load | Existing `LocalAiEngine` / `LlamaBridge` single-file load |
| Desktop load | `llama-server -m <merged.gguf>` (no `--lora` required for default) |
| MiniCPM | **Remove** as default and as catalog/download pin |
| Dump / triage | Unchanged architecture until GLiNER version |
| Quant | **Q8_0** only for M1 |

## Architecture

```
Captain jobs
├─ breakdown / replan / chat
│     → merged Supra-Captain Q8 GGUF
│        Android: JNI LocalAiEngine
│        Desktop: llama-server -m merged.gguf
└─ brain dump / triage
      → existing heuristics and/or same GGUF + grammar
         (GLiNER ONNX = next version)
```

Training/iteration may still use PEFT adapters. **Release** always rebuilds and pins the merged GGUF (size + SHA-256).

## Components

### Build / release artifacts (not committed to git)

- Input: ship Captain LoRA adapter + Supra2.5-Pro-Instruct base (existing merge path: `tools/merge_supra_lora_to_gguf.py` or equivalent).
- Output: pinned file e.g. `Supra2.5-Captain-Q8_0.gguf` with documented **byte length** and **SHA-256**.
- Host for Android download (same channel pattern as today’s model URL); desktop may use local path / Settings browse.

### Android

- Update `ModelCatalog` / `ModelDownloadManager` (filename, URL, expected bytes, SHA) off MiniCPM → merged Captain GGUF.
- Remove MiniCPM-specific labels and dead download pins; do **not** keep a MiniCPM compatibility path.
- Align prompt/ChatML construction with Supra instruct format where it differs from MiniCPM (`DesktopInferenceProfile` / Android equivalents).
- Keep GBNF, inference mutex, unload policy, and scaffold fallbacks.

### Desktop

- Default model discovery and Settings copy → merged Captain GGUF.
- Ship default does **not** depend on `--lora`.
- Remove or rewrite user-visible MiniCPM / “Claude-Opus-Fable5” naming where it implies the old default.
- Keep validation + task-specific draft fallbacks.

### Docs

- ADR / case study: ship posture = **merged GGUF**; adapter path = train/dev.
- Note evaluation hardware floor (i5-8350U, ~16 GB, Windows CPU) already recorded in the case study/ADR.
- GLiNER called out as **next version** (optional reuse of translate-app ORT + asset-verify patterns; new span host required).

## Data flow

1. User triggers breakdown / replan / chat.
2. Engine ensures merged GGUF loaded (download/verify on Android if needed).
3. Generate with grammar (JSON jobs) or chat sampling guidance (temp ~0 JSON, ~0.4 chat).
4. Parse/validate; on failure use existing scaffolds/heuristics.
5. Dump/triage: existing `AiRepository` / desktop router behavior (no new classifier engine).

## Error handling

- Missing/corrupt GGUF → verify fails; stay on heuristics / disabled model UX (same as today).
- Invalid JSON / grammar reject → existing validators and drafts.
- No silent fallback to MiniCPM.

## Verification

- Desktop: acceptance suite on merged GGUF via `llama-server` (core + held-out; target ~0.93 mean @ ~1 s on i5-8350U class hardware).
- Android: device smoke — load, breakdown, replan, short chat; record latency; confirm verify gate.
- Automated: `:desktopApp:test` and Android unit tests touching catalog/download/verify.
- Optional later: Q6 A/B only if suite stays within agreed epsilon **and** latency improves meaningfully — not part of this ship.

## Rollout

1. Produce and host pinned merged GGUF.
2. Land Android catalog hard cut + desktop default path in one product change set.
3. Update ADR/case study/README strings.
4. Cut platform releases when ready.

## Next version (out of scope here)

- Non-gen dump/triage via **GLiNER 2.5** ONNX (prefer ~86 MB foxmind/Rochana q8 lineage as starting artifact).
- `onnxruntime-android` + Kotlin host; reuse session/verify patterns from the translate offline ORT work — do not embed Python.
- Re-export Anchor-tuned GLiNER only if base ONNX undershoots product benches.

## Open points for implementation plan

- Final public filename + hosting URL.
- Exact ChatML/prompt deltas vs MiniCPM (discovered while wiring).
- Whether desktop ships a suggested download helper or Settings-only path in the first cut.
