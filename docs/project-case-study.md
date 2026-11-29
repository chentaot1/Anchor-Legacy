# Anchor: turning intentions into a next action

## The problem and intended users

A student can know an assignment matters and still struggle to begin it. Deadlines, course materials, distractions, and planning tools often live in separate places. Anchor is a single workflow: capture work, find an achievable first action, protect a focus session, and resume after an interruption—aimed at students with executive-function difficulties. There are no clinical efficacy claims and no published adoption metrics yet; usefulness still needs broader user validation.

## What the repository implements

Anchor has Android and Windows desktop clients. The shared module contains common planning and UI logic; platform modules handle persistence, notifications, blocking, and local inference. Desktop uses SQLite and Windows foreground-process information, while Android uses Room and accessibility-based blocking.

The workflow includes tasks and milestones, a timeline, syllabus records, focus sessions, and a progress garden. The AI studio supports task breakdown, brain-dump capture, triage, replanning, and conversation. Desktop connects pending syllabus records to the AI context and uses deterministic answers for supported deadline questions.

Desktop includes executable/website identity handling, focus-only scope checks, stricter breakdown validation, syllabus context for the AI, and blocking/settings behavior. Rebuilding is required to pick up those changes on an existing install.

## Decisions and tradeoffs

**Local inference.** GGUF models run through llama.cpp on the user's machine—offline by default, with model size, packaging, and latency as product constraints. Weights stay out of git; Android’s offline package bundles a verified model and is large. Generative Captain choice (Supra Q8 + LoRA vs larger instruct models): [ADR 0001](decisions/0001-captain-supra-lora.md) and [case study](captain-slm-selection.md).

**Useful behavior before model availability.** Deterministic intent routing and task-specific scaffolds provide an immediate response. When a model is available, it refines the scaffold. An invalid decomposition returns to the scaffold rather than showing an arbitrary list.

**Context from saved records.** The desktop AI reads the same syllabus records shown in the app. It selects incomplete items by course, date, and relevance, bounds their size, and treats imported text as data. A deadline answer refers to saved dates; it does not claim to know an unsaved assignment.

**Platform identity matters.** A desktop executable named ChatGPT is different from a ChatGPT browser tab. Website matching is limited to recognized browser executables, and usage counters retain distinct app and website identities. Focus scope checks apply during active focus sessions.

## A concrete failure and the response

A breakdown of a written language assignment produced unrelated actions: open a document, put dishes in a sink, and write a failing test. Those actions had appeared as examples in the system prompt. The failure pointed to example leakage and weak enforcement of relevance, rather than demonstrating that valid JSON was sufficient.

The revised desktop prompt preserves the full task, asks each step to advance that task, and uses a task-specific draft. The grammar enforces the selected step-count range. Parsing rejects empty or duplicate steps, incorrect counts, a changed first action, and inconsistent optional action/time fields. Routing preserves the user's full task instead of reducing it through a generic heuristic.

These checks improve the boundary around the model but do not prove semantic correctness. A plausible step can still invent a requirement or be impractical. The user remains responsible for checking assignment instructions, deadlines, and whether a proposed plan is useful.

## Verification and handoff

On October 2, 2026, the desktop Gradle test suite passed **92 tests with zero failures, errors, or skips**. Regression tests cover the app-versus-website distinction, scope checks outside focus, task routing, breakdown parsing, and syllabus relevance/deadline behavior. Other desktop tests cover existing policy, database, and platform helpers.

For a new developer: start with the README, run `:desktopApp:test`, then trace `DesktopSmartRouter` → `DesktopAiEngine`. Blocker entry: `DesktopProcessMonitor`; syllabus context: `DesktopAcademicContext`. Run `:app:testDebugUnitTest` for Android unit coverage. Native window blocking, accessibility permissions, install/update flows, and real-device behavior still need manual checks on each platform.

## Remaining work

- Check proposed plans against the actual task instructions, including preservation of tasks, dates, course identifiers, and constraints.
- Validate website detection and experimental scope classification against false positives on real Windows sessions.
- Test accessibility and usefulness with a broader group of users, with consent and measures defined before claiming impact.
- Improve packaging and model management so offline AI does not create unnecessary duplicate storage.
