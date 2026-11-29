# Multitask TinyBERT ONNX for dump / triage (Android + Desktop)

**Date:** 2026-11-29  
**Status:** Approved  
**Product:** Anchor — local brain dump + triage  
**Related:** [Launch writeup](../../anchor-multitask-launch-writeup.md), [Captain merged GGUF ship](2026-11-28-captain-merged-gguf-ship-design.md)

## Goal

Replace heuristic + Captain-GGUF dump/triage paths with the trained multitask TinyBERT checkpoint, served on-device via ONNX Runtime, while preserving checkpoint behavior as closely as practical.

Captain generative jobs (breakdown / replan / chat) stay on the merged Supra Q8 GGUF. They are out of scope.

**Readiness split:** Dump/triage use the TinyBERT ONNX bundle. They must **not** gate on Captain GGUF download (`isModelDownloaded()`). Captain GGUF remains required only for generative jobs.

## Checkpoint source of truth

- Directory: `C:\opt\cursor\artifacts\anchor-multitask-bert-tiny-google-urg4-micro`
- Weights: `best.pt` (~17.6 MB PyTorch)
- Base: `google/bert_uncased_L-2_H-128_A-2`
- Heads: BIO (`O` / `B-TASK` / `I-TASK`), effort (`quick_win` / `medium` / `heavy`), urgency (`none` / `soon` / `due_now`)
- Decode rules must match `tools/train_multitask_tinybert.py` + `tools/bench_multitask_tinybert.py`:
  - BIO: orphan `I-TASK` starts a span; strip punctuation after decode; de-dupe case-insensitively
  - Triage sort key: urgency desc, effort asc, title length asc

## Architecture (approach A)

```
Dump text ──► WordPiece ──► ONNX ──► bio_logits ──► BIO decode ──► task titles
Task title ──► WordPiece ──► ONNX ──► effort + urgency logits ──► sort ──► ordered titles
```

Single ONNX graph (float32) with a thin export wrapper that mirrors the Python bench:

| Input | Shape | Notes |
|-------|-------|--------|
| `input_ids` | `[1, seq]` int64 | max length 256; **dynamic `seq` axis** |
| `attention_mask` | `[1, seq]` int64 | 1 = real token; same dynamic axis |

| Output | Shape | Notes |
|--------|-------|--------|
| `bio_logits` | `[1, seq, 3]` float32 | per-token BIO |
| `effort_logits` | `[1, 3]` float32 | mean-pool over non-special tokens, then effort head |
| `urgency_logits` | `[1, 3]` float32 | same pooled vector, urgency head |

Pooling for heads: mean of hidden states where `attention_mask == 1` and the token is not a special token (`[CLS]` / `[SEP]` / pad), matching the bench’s “offsets not (0,0)” filter. Export this pooling **inside** ONNX so Kotlin does not reimplement it.

**Export output dir (default):** `C:\opt\cursor\artifacts\anchor-multitask-tinybert-onnx\` containing `multitask_tinybert.onnx`, `multitask_tinybert.onnx.data` (external weights), `vocab.txt`, `tokenizer_config.json`, `model_meta.json`, `MANIFEST.json`. Both ONNX files are required at load time.

## Components

1. **Export tool** — `tools/export_multitask_tinybert_onnx.py`  
   - Load urg4-micro `best.pt`  
   - Trace/export wrapper → `multitask_tinybert.onnx`  
   - Copy tokenizer assets: `vocab.txt` (derived from checkpoint tokenizer), `tokenizer_config.json`, and a small `model_meta.json` (label lists, max_len, base name, source ckpt id)  
   - Write `MANIFEST.json` with filename, byte length, SHA-256 for each shipped file

2. **Parity gate (Python)** — `tools/bench_multitask_onnx.py`  
   - Run the same suite cases as `bench_multitask_tinybert.py` through ONNX Runtime  
   - Fail if any suite’s dump or triage **mean** drops more than **0.02** absolute vs PyTorch on the same checkpoint  
   - Fail if any **P0** case scores strictly lower on ONNX than on PyTorch for that case

3. **Pure-Kotlin tokenizer + decode** (no ORT dependency)  
   - WordPiece uncased Bert tokenizer from shipped `vocab.txt`  
   - BIO decode + triage sort helpers shared by desktop and Android  
   - Location: `shared` `commonMain` (ORT stays out of this module)

4. **ORT hosts**  
   - Desktop: `com.microsoft.onnxruntime:onnxruntime:**1.32.0**` (CPU only)  
   - Android: `com.microsoft.onnxruntime:onnxruntime-android:**1.32.0**`  
   - Thin session wrapper: load model once, `run(input_ids, attention_mask)`, return logits

5. **Product wiring**  
   - Desktop: `DesktopAiEngine.parseBrainDumpAsync` / `triageTasksAsync` call ONNX first; **remove** GGUF+grammar merge for these two jobs  
   - Android: `AiRepository.brainDump` / `triage` call ONNX first; do not use `AiJobType.BRAINDUMP` / `TRIAGE` GGUF generation when the classifier is ready  
   - Heuristics (`parseBrainDumpHeuristic` / `triageTasksHeuristic` / `parseBrainDumpWithoutModel`) remain **fallback only** when the ONNX bundle is missing, fails verify, or session init fails

6. **Distribution**  
   - New `ModelCatalog` entry (e.g. `triage-tinybert-onnx`) for optional download of a zip/folder containing ONNX + vocab + meta  
   - Weights stay out of git and out of default APK (same policy as Captain GGUF)  
   - Verify size + SHA-256 before activation; Settings can point at a local export folder for development

## Error handling

| Failure | Behavior |
|---------|----------|
| Missing / corrupt ONNX or vocab | Heuristic fallback; no crash |
| SHA mismatch | Reject install; keep previous good bundle or heuristics |
| ORT session exception mid-run | Log; return heuristic for that call |
| Empty dump / empty triage list | Return empty list (no model call required) |
| Tokenized length > 256 | Truncate like training (`truncation=True`) |

No cloud fallback. No silent mix of GGUF order with ONNX order.

## Testing

- Unit: WordPiece encode vs Hugging Face tokenizer on a fixed fixture string set (ids must match)  
- Unit: BIO decode orphan-`I` + triage sort keys  
- Desktop/Android instrumented or JVM: load exported ONNX, run one dump + one triage fixture, assert exact title lists from a frozen golden file generated by the Python ONNX bench  
- Keep existing heuristic unit tests; they document fallback behavior, not the primary path  
- Update forward-facing docs that still say dump/triage is heuristics / GLiNER-next

## Explicit non-goals

- Quantizing the ONNX (int8/q8) in this version — float32 only to maximize checkpoint fidelity  
- Replacing Captain GGUF  
- Re-training or changing label schemas  
- Embedding Python in the app  
- Hybrid “merge heuristic ∪ model” for dump once ONNX is ready (ONNX-only; heuristic only on failure)

## Recommended implementation order

1. Export + Python ONNX parity bench against urg4-micro  
2. Shared tokenizer + decode + golden fixtures  
3. Desktop ORT host + wire `DesktopAiEngine`  
4. Android ORT host + wire `AiRepository`  
5. Catalog download / verify + docs cleanup  

## Success criteria

- P0 dump/triage benches via ONNX match PyTorch within the parity gate  
- With a verified local bundle, desktop and Android dump/triage no longer call llama GGUF for those jobs  
- Without the bundle, app still works via heuristics  
- Captain breakdown / replan / chat behavior unchanged
