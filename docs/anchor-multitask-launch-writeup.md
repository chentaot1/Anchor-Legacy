# Anchor Multitask Triage Project — Launch Writeup

## Objective

I set out to build and launch a robust local model pipeline that can:

- Parse braindumps into atomic tasks (BIO extraction)
- Rank tasks for triage (urgency first, then effort)
- Handle messy real-world text patterns (run-ons, slang, punctuation noise, typos, discourse clutter)

My success criteria evolved from "high average score" to:

- strong performance across multiple benchmark suites,
- targeted recovery on known failure modes,
- controlled regression risk,
- clear ship recommendation for product behavior.

## Product Framing

I evaluated two candidate pathways:

- Heuristic parser/ranker
- TinyBERT multitask model (BIO + effort + urgency)

### Why I switched off the prior GLiNER path

GLiNER was a useful early baseline, but I intentionally moved away from it for product reasons:

- **Control of ranking logic:** I needed explicit urgency+effort behavior, not only generic extraction output.
- **Failure-mode ownership:** targeted fixes (e.g., urgency-vs-micro, length traps, lookalikes) required direct control over data, heads, and loss weighting.
- **Predictable iteration speed:** I needed fast, local, repeatable patch loops tied to my benchmark suite and synthetic generators.
- **Product-specific alignment:** my task format and scoring are narrowly tuned; a custom multitask stack fit those constraints better than a generic off-the-shelf extractor.
- **Launch governance:** I wanted benchmark-tier gates (`P0/P1/P2`) and explicit release criteria anchored to my own model behavior.

My final delivery approach became hybrid during development:

- use ML where it clearly outperforms (especially extraction robustness),
- preserve heuristic fallback behavior where useful,
- iterate model/data until triage quality closed key gaps.

## Model and Data Strategy

### Model

- Base model: `google/bert_uncased_L-2_H-128_A-2` (TinyBERT class)
- Heads:
  - BIO token tagging (`O/B-TASK/I-TASK`)
  - Effort (`quick_win/medium/heavy`)
  - Urgency (`none/soon/due_now`)
- Inference rank rule: urgency descending, then effort ascending

### Data Evolution

Instead of one static synthetic corpus, I used targeted packs:

- adversarial v1/v2 (length traps, lookalikes, dump recovery)
- urgency pack
- triage recovery packs
- dump filler + compound/discourse packs
- micro patch packs for specific misses

This moved my project from broad capability to targeted resilience.

## Benchmark Program (Quality Measurement)

I used layered benchmark suites:

- `original`
- `heldout`
- `hard`
- `harder`
- `gap`
- `algo`

I appended additional adversarial cases in subsequent rounds. Cases are now explicitly tagged by realism tier:

- `P0`: common/product-relevant real-world patterns (must pass)
- `P1`: plausible less-frequent patterns (should pass)
- `P2`: stress/edge patterns (monitor; avoid overfitting)

I added benchmark governance:

- every case must have a tier label (`P0/P1/P2`)
- tier coverage is validated in-code
- case-level diagnostics retained for root-cause analysis

I tracked:

- dump extraction strict score (atomic/mash-aware)
- triage ordering score
- suite-level means
- case-level notes for failure mode attribution

## Major Findings and Decisions

### 1) Early triage gap (urgency vs effort)

Issue:

- model often preferred idle micro quick tasks over due-soon medium tasks.

Decision I made:

- add explicit urgency head and urgency-focused training pack.

### 2) Post-urgency residual failures

Issue:

- failures remained on lookalike and length-inverse ranking traps.

Decision I made:

- add focused triage recovery packs instead of scaling model size.

### 3) Bigger model question

Issue:

- uncertainty whether capacity was limiting.

Decision I made:

- postpone larger BERT migration; prioritize targeted data and benchmark iteration.

### 4) Micropatch phase

Issue:

- narrow misses persisted on specific adversarial patterns.

Decision I made:

- use constrained micro patch loops; avoid full retrain unless needed.

## Current State (Launch Candidate Line)

Primary candidate: `urg4-micro` family.

I observed:

- triage near-ceiling across suites with targeted gaps largely closed,
- dump near-ceiling with small residual edge behavior on select stress patterns,
- model and heuristics show complementary failure profiles on newly introduced cases.

## Risk Assessment

### What is strong

- robust performance on broad synthetic/adversarial coverage,
- a mature benchmark process with case-level failure diagnostics,
- explicit realism-tier governance to reduce blind overfitting.

### What is still uncertain

- perfect synthetic scores do not guarantee production behavior,
- benchmark overfitting remains possible if stress tiers are over-optimized.

Mitigations I currently have in place:

- multiple disjoint suites,
- holdout family split logic,
- realism tiers (`P0/P1/P2`),
- targeted patching instead of broad destabilizing changes.

## Launch Recommendation

1. I launch with `urg4-micro` as my current best checkpoint line.
2. I keep benchmark gates in release criteria:
   - no regressions on core suites,
   - P0 threshold pass requirement.
3. I continue small targeted patch cycles for product-relevant misses.
4. I reserve full restart for broad regressions or clear overfit signals.

## Operating Loop (Post-Launch)

I use this recurring cycle:

1. Observe: collect fails from benchmark + real usage.
2. Classify: assign to `P0/P1/P2`.
3. Prioritize: patch `P0/P1` first.
4. Patch: constrained data/model update.
5. Validate: rerun full benchmark + tier checks.
6. Decide: ship/hold/escalate.

This keeps progress high while I control schedule and regression risk.

## Executive Summary

- I made the TinyBERT multitask baseline urgency-aware and iteratively hardened it.
- I shifted synthetic training from broad generation to precision recovery packs.
- I evolved benchmarking into a governed suite with realism tiers and strict diagnostics.
- My current line is launch-ready with strong evidence and manageable residual risk.
- My recommended strategy is to ship this line, maintain targeted patch iterations, and avoid unnecessary full restarts.

