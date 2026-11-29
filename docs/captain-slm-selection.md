# Case study: Local generative model for Captain (Anchor)

**Audience:** Product and engineering readers reviewing decision quality  

**Product:** [Anchor](../README.md) — Android + Windows planner with local AI  
**Decision record:** [ADR 0001 — Captain Supra + LoRA](decisions/0001-captain-supra-lora.md)  
**When:** November 2026  

---

## Problem and constraints

Captain must help users **start and reorganize work** without sending task text to the cloud. That forced a product triangle:

| Constraint | Why it was non-negotiable |
|---|---|
| Local inference | Privacy / offline promise; Windows already uses `llama-server` |
| ~1 s class latency | A “tiny next step” that takes several seconds kills the coaching moment |
| Reliable structured output | Breakdown/replan must become milestones/tasks in-app |
| Laptop CPU | Ship path is consumer hardware, not a research GPU box; acceptance latency was measured on an aging U-series CPU (see Outcome) |

**Scope call:** Brain dump / triage use a separate multitask TinyBERT ONNX classifier. This work covered only **generative** Captain (breakdown, replan, chat)—not “one model for every AI surface.”

---

## Options considered

| Option | Captain quality | Latency | Call |
|---|---:|---:|---|
| Untuned Supra2.5-Pro-Instruct Q8 (~65M) | ~0.63 | ~1.0 s | Fast; quality insufficient alone |
| **Supra Q8 + Captain LoRA on llama-server** | **~0.93** | **~1.0 s** | **Chosen** |
| SmolLM2-360M-Instruct Q6 | ~0.90 | ~3.7 s | Quality win; failed speed budget |
| SmolLM2-135M-Instruct Q6 | ~0.70 | ~2.6 s | Neither good enough nor “1 s” |
| Base / research SLMs (Boris, Horizon, KLM, GPT-X3 base, Smol MoE / Siliquant / base-only GGUF) | Poor / N/A | Often unusable | Wrong checkpoint class |

**Decision:** Specialize a tiny **instruct** model on the real runtime instead of defaulting to a larger instruct model that breaks interactivity. Full rationale: [ADR 0001](decisions/0001-captain-supra-lora.md).

Scores are a **product acceptance rubric** (0–1): JSON parseability, first-step fidelity, verbatim replan titles from the user’s list, and second-person coach chat—mean over the case suite in [`bench_captain_slm_candidates.py`](../tools/bench_captain_slm_candidates.py). Not a public leaderboard.

---

## What broke (and what I did)

| Failure | Why it mattered | Fix |
|---|---|---|
| LoRA looked “slow” in Transformers CPU eval (~10 s) | Would have wrongly killed the approach | Measure shipping claims on **`llama-server` + GGUF + LoRA** |
| Chat omitted “you” | Failed coach voice | Targeted continue-train + stricter system prompt ([`continue_supra_you_chat.py`](../tools/continue_supra_you_chat.py)) |
| First step shortened (e.g. dropped `PDF` / `in Linear`) | Broken plan fidelity | Exact-first SFT + greedy JSON ([`continue_supra_first_exact.py`](../tools/continue_supra_first_exact.py)) |
| Invented replan titles | Unusable task lists | Verbatim-title rule in prompt/SFT + scoring ([`continue_supra_json_fix.py`](../tools/continue_supra_json_fix.py)) |
| Large ADHD/therapy datasets | Tempting “more data” fix | Did **not** beat a small product-shaped mix on my bench |

I did **not** weaken Anchor’s coach contract to match a weak model. For ~65M parameters, **failure-mode data and runtime fidelity** beat volume and parameter count.

---

## Outcome

Acceptance suite (greedy JSON; chat ~0.4)—4 core + 5 held-out prompts—measured on a **low-power 2018-class laptop**, not a gaming or M-series machine:

| | |
|---|---|
| CPU | Intel Core **i5-8350U** @ 1.70 GHz (8 logical processors; max ~1.9 GHz) |
| RAM | **~16 GB** |
| Runtime | Windows · `llama-server` · CPU inference (no discrete GPU required for this result) |

| Suite | Mean score | Mean latency |
|---|---:|---:|
| Core (4) | **0.95** | ~1 s |
| Held-out (5) | **0.92** | ~1 s |
| **Overall (9)** | **0.93** | **~1.0 s** |

Same-machine comparisons (e.g. SmolLM2-360M ~3.7 s) used this hardware. Stronger modern laptops should generally be faster; the ~1 s figure is a **weak-hardware floor**, not a best-case demo.

**Ship posture (product default):** one **merged** Supra-Captain Q8 GGUF (`Supra2.5-Captain-Q8_0.gguf`, 71,828,160 bytes, SHA-256 `2e08e8b81c1280757099149fd2b02067b2326a2fbb1f9243ac98a7dd470385ca`) on `llama-server` / Android JNI (LoRA remains the train→merge path). Acceptance: ~0.93 mean @ ~0.65–1.0 s on i5-8350U-class CPU without `--lora`. Dump/triage use multitask TinyBERT ONNX (see [TinyBERT ONNX design](superpowers/specs/2026-11-29-multitask-tinybert-onnx-design.md)); heuristics only if that bundle is missing. Temp 0 for JSON, ~0.4 for chat. See [merged GGUF ship design](superpowers/specs/2026-11-28-captain-merged-gguf-ship-design.md).

### Honest limits

- Chat can still sound slightly odd while scoring well  
- Some breakdowns land ~0.80 (usable, not perfect)  
- Desktop Settings / release wiring and Android LoRA parity are follow-ups  
- No clinical efficacy claims  

### Follow-ups

- Land merged Captain Q8 as Android + desktop default (hard cut from MiniCPM); see [ship design](superpowers/specs/2026-11-28-captain-merged-gguf-ship-design.md)  
- Add a CI-friendly smoke that runs a tiny subset of the Captain bench when weights are present  
- Dump/triage TinyBERT ONNX bundle distribution (catalog download)  

---

## Evidence

| Claim | Evidence |
|---|---|
| Product-shaped bench harness | [`tools/bench_captain_slm_candidates.py`](../tools/bench_captain_slm_candidates.py) |
| Held-out prompts | [`tools/bench_supra_heldout5.py`](../tools/bench_supra_heldout5.py) |
| Final greedy evaluation | [`tools/bench_supra_final_greedy.py`](../tools/bench_supra_final_greedy.py) |
| You / JSON / first-exact continues | [`tools/continue_supra_you_chat.py`](../tools/continue_supra_you_chat.py), [`tools/continue_supra_json_fix.py`](../tools/continue_supra_json_fix.py), [`tools/continue_supra_first_exact.py`](../tools/continue_supra_first_exact.py) |
| Maintainer decision record | [`docs/decisions/0001-captain-supra-lora.md`](decisions/0001-captain-supra-lora.md) |

Model weights are **not** committed (size, license, hygiene). Broader product story: [project case study](project-case-study.md). Training path (optional Colab): [`tools/colab_supra_captain_lora.ipynb`](../tools/colab_supra_captain_lora.ipynb).

---

## One-line summary

**Kept generative Captain local and interactive by specializing a tiny instruct model to product failures and serving it on the real Windows inference path—matching larger-model quality at ~1 second instead of trading privacy or latency away.**
