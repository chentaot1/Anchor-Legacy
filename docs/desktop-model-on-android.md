# Desktop model on Android

Android and desktop use the same pinned merged Captain GGUF: `Supra2.5-Captain-Q8_0.gguf`. New APKs exclude its weights. First-run onboarding offers an optional download from Hugging Face and an equally accessible Skip choice; Settings → AI offers the download later. The retained GPL preview 5 release still bundles its older model.

- Weight size: 71,828,160 bytes.
- SHA-256: `2e08e8b81c1280757099149fd2b02067b2326a2fbb1f9243ac98a7dd470385ca`.
- Intended host: [Supra2.5-Captain-GGUF](https://huggingface.co/chentaot1/Supra2.5-Captain-GGUF) (`Supra2.5-Captain-Q8_0.gguf`). Release only after the public file matches these pins. The model notice is packaged with the app.
- Architecture: Qwen3-class ~65M instruct (Supra2.5-Pro-Instruct) with Captain LoRA merged offline. See [merged GGUF ship design](superpowers/specs/2026-11-28-captain-merged-gguf-ship-design.md) and [ADR 0001](decisions/0001-captain-supra-lora.md).

## Matching inference settings

The verified desktop launch settings are context 2048, one slot, four CPU inference threads and four batch threads, no GPU layers, Q8_0 key and value caches, and flash attention enabled. Android uses those settings with a single serialized JNI context. Batch size is 2048 and micro-batch size 512.

Both use ChatML (`<|im_start|>` / `<|im_end|>`) without a MiniCPM empty `<think>` prefill. Shared task and conversational system prompts for breakdown, brain dump, triage, replan and chat match desktop source. Structured tasks use temperature 0.0 and repeat penalty 1.15; conversation uses temperature 0.4 and repeat penalty 1.0. Both use top-k 40, top-p 0.95, min-p 0.05, repetition history 64, zero presence/frequency penalties, and a random seed.

Common task/chat responses have a 256-token limit. Natural timer/blocker/reset/overwhelm commands use the desktop deterministic router before mobile planning commands. Normal chat goes directly to conversation inference, without an extra model classifier pass. Recent conversation turns are included with user/assistant roles; older phone history is bounded for its 2048-token context.

The desktop stop strings are applied in JNI, including stops split across token pieces. JSON generation uses a grammar. JNI converts standard UTF-8 to/from Java UTF-16, preserving emoji and split multibyte output. Each complete prompt starts with a cleared KV cache, matching desktop's `cache_prompt=false` requests.

Server settings such as HTTP host/port, continuous batching, slot prompt similarity and server log suppression have no direct JNI setting; Android serializes requests instead. Matching model/settings does not promise identical text or performance across Windows and ARM64.

## Runtime and installation

Android loads the GGUF through JNI `load(path)` only (no runtime LoRA). The build is pinned to official [llama.cpp b9371](https://github.com/ggml-org/llama.cpp/releases/tag/b9371), with a verified source archive hash. OpenCL is disabled to match the active desktop CPU profile.

The single C++ JNI library links the C++ runtime statically and uses 16 KB LOAD alignment and RELRO padding. The APK gate checks all ARM64 libraries for aligned LOAD segments and rejects RELRO page protection overlapping writable data. See [Android page-size guidance](https://developer.android.com/guide/practices/page-sizes).

Startup and skipping onboarding never download weights. An explicit download writes a private `.part` file, verifies GGUF magic, length and SHA-256, then replaces the target file and selects it. Interrupted or corrupt downloads cannot become active. Leaving onboarding does not cancel a download; pausing or process termination preserves partial bytes for an explicit retry. Existing installed weights are verified and retained on upgrade when they match the current pins; mismatched legacy files do not silently satisfy readiness.

Run `python tools/verify_android_apk.py` after building to reject any packaged GGUF weights and verify the ARM64 JNI library. Tagged release CI runs the same verifier without fetching weights.

## Validation

Acceptance target for the merged file on i5-8350U-class Windows CPU: product suite mean ≈ **0.93** at ≈ **1 s** (measured ~0.93 @ ~0.65 s with `tools/bench_supra_final_greedy.py` against the merged GGUF, no `--lora`).

On the phone, download or sideload the pinned GGUF, run breakdown + chat, and confirm verify rejects a wrong SHA. Record device results separately from host checks.
