# Case study: Local generative model for Captain (Anchor)

**Audience:** Hiring managers and PMs reviewing product judgment  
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
| Laptop CPU | Ship path is consumer hardware, not a research GPU box |

**Scope call:** Brain dump / triage already worked on tuned **GLiNER**. This work covered only **generative** Captain (breakdown, replan, chat)—not “one model for every AI surface.”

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

## What broke (and what we did)

| Failure | Why it mattered | Fix |
|---|---|---|
| LoRA looked “slow” in Transformers CPU eval (~10 s) | Would have wrongly killed the approach | Measure shipping claims on **`llama-server` + GGUF + LoRA** |
| Chat omitted “you” | Failed coach voice | Targeted continue-train + stricter system prompt ([`continue_supra_you_chat.py`](../tools/continue_supra_you_chat.py)) |
| First step shortened (e.g. dropped `PDF` / `in Linear`) | Broken plan fidelity | Exact-first SFT + greedy JSON ([`continue_supra_first_exact.py`](../tools/continue_supra_first_exact.py)) |
| Invented replan titles | Unusable task lists | Verbatim-title rule in prompt/SFT + scoring ([`continue_supra_json_fix.py`](../tools/continue_supra_json_fix.py)) |
| Large ADHD/therapy datasets | Tempting “more data” fix | Did **not** beat a small product-shaped mix on our bench |

We did **not** weaken Anchor’s coach contract to match a weak model. For ~65M parameters, **failure-mode data and runtime fidelity** beat volume and parameter count.

---

## Outcome

Acceptance suite on the evaluation laptop (greedy JSON; chat ~0.4)—4 core + 5 held-out prompts:

| Suite | Mean score | Mean latency |
|---|---:|---:|
| Core (4) | **0.95** | ~1 s |
| Held-out (5) | **0.92** | ~1 s |
| **Overall (9)** | **0.93** | **~1.0 s** |

**Ship posture:** Supra Q8 base GGUF + Captain “ship” LoRA via `llama-server --lora`; GLiNER unchanged for triage; temp ~0 for JSON, ~0.4 for chat.

### Honest limits

- Chat can still sound slightly odd while scoring well  
- Some breakdowns land ~0.80 (usable, not perfect)  
- Desktop Settings / release wiring and Android LoRA parity are follow-ups  
- No clinical efficacy claims  

### Follow-ups

- Wire the ship adapter into default desktop configuration and release notes  
- Add a CI-friendly smoke that runs a tiny subset of the Captain bench when weights are present  
- Android LoRA parity with the desktop `llama-server` path  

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
