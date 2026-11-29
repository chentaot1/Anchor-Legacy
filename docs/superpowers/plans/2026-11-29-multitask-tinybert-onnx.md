# Multitask TinyBERT ONNX Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship urg4-micro multitask TinyBERT dump/triage on-device via ONNX on desktop + Android, replacing heuristic+GGUF for those jobs.

**Architecture:** Export one float32 ONNX (BIO + pooled effort/urgency). Shared Kotlin WordPiece + BIO/triage decode. Platform ORT 1.32.0 hosts. Heuristics only if bundle missing.

**Tech Stack:** PyTorch export, onnxruntime Python parity, Kotlin Multiplatform shared decode, onnxruntime / onnxruntime-android 1.32.0

## Global Constraints

- Checkpoint: `C:\opt\cursor\artifacts\anchor-multitask-bert-tiny-google-urg4-micro\best.pt`
- Export dir: `C:\opt\cursor\artifacts\anchor-multitask-tinybert-onnx\`
- ORT Java/Android pin: **1.32.0**
- Float32 only; max_len 256; dynamic seq axis
- Dump/triage must not gate on Captain GGUF download
- No commits unless the user asks

## File map

| File | Role |
|------|------|
| `tools/export_multitask_tinybert_onnx.py` | Export ONNX + vocab + MANIFEST |
| `tools/bench_multitask_onnx.py` | PyTorch vs ONNX parity gate |
| `shared/.../triage/BertWordPieceTokenizer.kt` | Vocab WordPiece |
| `shared/.../triage/MultitaskDecode.kt` | BIO decode + triage sort |
| `shared/.../triage/MultitaskLabels.kt` | Label constants |
| `desktopApp/.../ai/MultitaskOnnxEngine.kt` | Desktop ORT session |
| `app/.../ai/MultitaskOnnxEngine.kt` | Android ORT session |
| `DesktopAiEngine.kt` / `AiRepository.kt` | Prefer ONNX; drop GGUF for dump/triage |
| `ModelCatalog.kt` (+ download helper as needed) | Optional bundle entry |

---

### Task 1: Export ONNX + Python parity

**Files:**
- Create: `tools/export_multitask_tinybert_onnx.py`
- Create: `tools/bench_multitask_onnx.py`

- [ ] Export wrapper matching bench pooling → artifacts dir + MANIFEST
- [ ] Parity bench vs PyTorch; fail on >0.02 suite mean drop or any P0 case worse than PyTorch
- [ ] Verify: export runs; parity passes

### Task 2: Shared tokenizer + decode

**Files:**
- Create shared triage Kotlin sources + commonTest fixtures

- [ ] WordPiece encode matches HF on fixture strings
- [ ] BIO orphan-I + triage sort unit tests pass

### Task 3: Desktop ORT + wire

**Files:**
- Create `MultitaskOnnxEngine.kt` (desktop)
- Modify `DesktopAiEngine.parseBrainDumpAsync` / `triageTasksAsync`
- Add `onnxruntime:1.32.0` to desktopApp

- [ ] Load local export folder; parse/triage via ONNX
- [ ] No GGUF path for dump/triage when ONNX ready
- [ ] Heuristic fallback when missing

### Task 4: Android ORT + wire

**Files:**
- Create Android `MultitaskOnnxEngine.kt`
- Modify `AiRepository.brainDump` / `triage`
- Add `onnxruntime-android:1.32.0`

- [ ] Same behavior; readiness independent of Captain GGUF

### Task 5: Catalog + docs

- [ ] ModelCatalog entry + local/dev path verify via MANIFEST
- [ ] Update captain/case-study/ship docs off GLiNER-next / heuristics-as-primary for dump/triage
