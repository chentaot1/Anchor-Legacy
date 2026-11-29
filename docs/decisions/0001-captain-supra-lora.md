# Captain generative SLM: Supra Q8 + LoRA on llama-server

- Status: Accepted
- Date: 2026-11-28
- Deciders: Product / on-device inference owner

## Context and Problem Statement

Captain’s generative workflows (task breakdown, replan, short coach chat) must run **locally** on Windows via the existing `llama-server` path, feel roughly **interactive (~1 s)**, and produce **reliable structured JSON** plus a short second-person coaching reply—without sending user task text to a cloud LLM.

Brain dump / triage use a separate multitask **TinyBERT ONNX** path. This decision covers only the generative SLM.

## Decision Drivers

- Privacy / offline product promise (local inference)
- Laptop-CPU latency suitable for coaching moments (~1 s class)
- Instruct-following for ChatML + constrained JSON (GBNF)
- Fit with current Windows packaging (`llama-server` + GGUF)
- Prefer product-shaped eval over academic leaderboards

## Considered Options

- Untuned Supra2.5-Pro-Instruct Q8 GGUF alone
- Supra2.5-Pro-Instruct Q8 + Captain LoRA adapter on `llama-server` (chosen)
- SmolLM2-360M-Instruct GGUF (higher quality out of box, slower)
- SmolLM2-135M-Instruct GGUF (faster than 360M, weaker quality)
- Other small / research candidates (Boris, Horizon, KLM, GPT-X3 base, Smol MoE / Siliquant / base-only quants)

## Decision Outcome

Chosen option: **“Supra2.5-Pro-Instruct Q8 + Captain LoRA on llama-server”**, because it is the only option that met both the **~1 s** latency budget and **~0.9+** product-bench quality after targeted LoRA continues, while staying on the production Windows runtime.

### Consequences

- Good, because generative Captain can stay local and interactive without a larger default model
- Good, because dump/triage remain on TinyBERT ONNX (job split stays clear)
- Good, because LoRA can be iterated without replacing the base GGUF each time
- Bad, because Settings / release wiring for the **merged** ship GGUF (Android + desktop default; MiniCPM hard cut) is still follow-up work — see `docs/superpowers/specs/2026-11-28-captain-merged-gguf-ship-design.md`
- Bad, because dump/triage ONNX packaging/download UX is separate follow-up from generative ship
- Bad, because a ~65M specialized model can still produce awkward phrasing on edge chat prompts
- Bad, because distributing adapters requires checking base-model and any dataset licenses

### Confirmation

- Product acceptance suite via `tools/bench_supra_final_greedy.py` (greedy JSON, chat temp ~0.4): mean of rubric axes for JSON validity, first-step fidelity, verbatim replan titles, and second-person chat—9 prompts (4 core + 5 held-out), not a public leaderboard
- Core mean ~0.95, held-out5 mean ~0.92, overall ~0.93, mean latency ~1.0 s on the evaluation laptop: **Intel Core i5-8350U** @ 1.70 GHz (8 logical processors, max ~1.9 GHz), **~16 GB RAM**, Windows `llama-server` CPU inference (no discrete GPU required for this result). Same-machine option comparisons; treat ~1 s as a weak-hardware floor
- Runtime path for evaluation: base Q8 GGUF + `--lora` (or equivalent merged GGUF); product default is moving to a **single merged** Q8 GGUF so Android JNI and desktop share one file (not Transformers CPU eval for shipping claims)

## Pros and Cons of the Options

### Untuned Supra Q8 alone

- Good, because already ~1 s on CPU
- Bad, because Captain bench ~0.63 without specialization

### Supra Q8 + Captain LoRA (chosen)

- Good, because specialization recovered quality without giving up llama-server speed
- Good, because failure-mode continues (chat “you”, exact first step, verbatim replan titles) were cheap to iterate
- Bad, because adapter export / apply must stay in the release checklist

### SmolLM2-360M-Instruct

- Good, because strong out-of-box Captain scores (~0.90)
- Bad, because ~3.7 s mean latency failed the interactive budget on the same laptop

### SmolLM2-135M-Instruct

- Good, because faster than 360M
- Bad, because quality dropped (~0.70) on the same product bench

### Base / research variants

- Bad, because base or exotic formats do not reliably follow Captain chat/JSON contracts
- Bad, because several were too slow or incomplete under Transformers CPU evaluation

## More Information

- Narrative case study: [../captain-slm-selection.md](../captain-slm-selection.md)
- Bench harness: [../../tools/bench_captain_slm_candidates.py](../../tools/bench_captain_slm_candidates.py)
- Final greedy suite: [../../tools/bench_supra_final_greedy.py](../../tools/bench_supra_final_greedy.py)
- Held-out prompts: [../../tools/bench_supra_heldout5.py](../../tools/bench_supra_heldout5.py)
- Continue-trains: [../../tools/continue_supra_you_chat.py](../../tools/continue_supra_you_chat.py), [../../tools/continue_supra_json_fix.py](../../tools/continue_supra_json_fix.py), [../../tools/continue_supra_first_exact.py](../../tools/continue_supra_first_exact.py)
- Sampling guidance: temperature ~0 for breakdown/replan; ~0.4 for chat
