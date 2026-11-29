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

## File map

| File | Responsibility |
|---|---|
| `tools/merge_supra_lora_to_gguf.py` | Produce merged HF + Q8 GGUF artifact |
| `tools/bench_supra_final_greedy.py` (+ harness) | Accept merged GGUF on desktop |
| `app/.../ai/DesktopInferenceProfile.kt` | Shared pins (SHA/bytes) + ChatML prompt (no MiniCPM think suffix) |
| `app/.../ai/ModelDownloadManager.kt` | Android download filename/URL constants |
| `app/.../ai/ModelCatalog.kt` | Single catalog entry for Captain GGUF |
| `app/.../ai/LocalAiEngine.kt` | KDoc + any profile wiring |
| `app/src/main/assets/model-notice.txt` | License/attribution for new weights |
| `app/src/test/.../OptionalModelDeliveryTest.kt` | Delivery tests still pass against catalog |
| `desktopApp/.../prefs/DesktopUserPreferences.kt` | Default GGUF discovery paths |
| `desktopApp/.../ai/LlamaServerClient.kt` | Resolve model path; error strings; no MiniCPM-only reasoning assumptions beyond `reasoning off` if still valid |
| `desktopApp/.../ui/DesktopSettingsScreen.kt` / `DesktopAiScreen.kt` | User-visible labels |
| `desktopApp/.../ai/DesktopAiEngine.kt` / `DesktopSmartRouter.kt` / `Main.kt` | KDoc/modelName strings |
| `docs/development.md`, `docs/desktop-model-on-android.md`, `docs/license-audit.md`, `README.md` | Pins + MiniCPM → Captain |
| `tools/fetch_desktop_model.py` | Desktop fetch helper URL/filename |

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

### Task 2: Centralize Captain model pins and ChatML profile

**Files:**
- Modify: `app/src/main/java/com/anchor/adhd/ai/DesktopInferenceProfile.kt`
- Modify: `app/src/main/java/com/anchor/adhd/ai/LocalAiEngine.kt` (KDoc only unless profile call sites need change)
- Test: add `app/src/test/java/com/anchor/adhd/ai/DesktopInferenceProfileTest.kt`

**Interfaces:**
- Consumes: `MODEL_BYTES`, `MODEL_SHA256` from Task 1
- Produces: `DesktopInferenceProfile.MODEL_FILENAME` (optional const), updated `prompt(...)` **without** MiniCPM empty `<think>` block unless Supra ship still requires it (default: **remove** think wrapper for Captain)

- [ ] **Step 1: Write failing test for prompt shape and pins**

Create `app/src/test/java/com/anchor/adhd/ai/DesktopInferenceProfileTest.kt`:

```kotlin
package com.anchor.adhd.ai

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class DesktopInferenceProfileTest {
    @Test
    fun promptUsesChatMlWithoutMiniCpmThinkBlock() {
        val p = DesktopInferenceProfile.prompt("sys", "user says hi")
        assertTrue(p.contains("<|im_start|>system\n"))
        assertTrue(p.contains("<|im_start|>user\n"))
        assertTrue(p.contains("<|im_start|>assistant\n"))
        assertFalse(p.contains("<think>"))
        assertTrue(p.endsWith("<|im_start|>assistant\n"))
    }

    @Test
    fun modelPinsAreNonMiniCpm() {
        assertEquals("Supra2.5-Captain-Q8_0.gguf", DesktopInferenceProfile.MODEL_FILENAME)
        assertTrue(DesktopInferenceProfile.MODEL_BYTES > 0L)
        assertTrue(DesktopInferenceProfile.MODEL_BYTES < 200_000_000L) // ≪ MiniCPM ~1.15GB
        assertEquals(64, DesktopInferenceProfile.MODEL_SHA256.length)
    }
}
```

- [ ] **Step 2: Run test to verify it fails**

```powershell
.\gradlew :app:testDebugUnitTest --tests com.anchor.adhd.ai.DesktopInferenceProfileTest
```

Expected: FAIL (missing `MODEL_FILENAME` and/or still contains `<think>` / MiniCPM byte size).

- [ ] **Step 3: Update `DesktopInferenceProfile.kt`**

```kotlin
object DesktopInferenceProfile {
    const val CONTEXT_SIZE = 2048
    const val THREADS = 4
    const val GPU_LAYERS = 0
    const val MAX_TOKENS = 256
    const val JSON_TEMPERATURE = 0.0f  // ship guidance: greedy JSON
    const val CHAT_TEMPERATURE = 0.4f
    // ... keep TOP_K / TOP_P / penalties as today unless benches require change ...

    const val MODEL_FILENAME = "Supra2.5-Captain-Q8_0.gguf"
    const val MODEL_SHA256 = "<paste from Task 1>"
    const val MODEL_BYTES = <paste from Task 1>L

    fun prompt(system: String, user: String, history: List<Pair<String, String>> = emptyList()): String =
        buildString {
            append("<|im_start|>system\n${system.trim()}<|im_end|>\n")
            history.filter { it.first == "user" || it.first == "assistant" }.forEach { (role, content) ->
                append("<|im_start|>$role\n${content.trim()}<|im_end|>\n")
            }
            append("<|im_start|>user\n${user.trim()}<|im_end|>\n")
            append("<|im_start|>assistant\n")
        }
}
```

Update `LocalAiEngine` KDoc from MiniCPM to Supra-Captain merged Q8.

- [ ] **Step 4: Re-run unit test**

```powershell
.\gradlew :app:testDebugUnitTest --tests com.anchor.adhd.ai.DesktopInferenceProfileTest
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/src/main/java/com/anchor/adhd/ai/DesktopInferenceProfile.kt \
  app/src/main/java/com/anchor/adhd/ai/LocalAiEngine.kt \
  app/src/test/java/com/anchor/adhd/ai/DesktopInferenceProfileTest.kt
git commit -m "feat: pin merged Supra-Captain Q8 profile and ChatML prompt"
```

---

### Task 3: Android catalog and download hard cut

**Files:**
- Modify: `app/src/main/java/com/anchor/adhd/ai/ModelDownloadManager.kt`
- Modify: `app/src/main/java/com/anchor/adhd/ai/ModelCatalog.kt`
- Modify: `app/src/main/assets/model-notice.txt`
- Test: `app/src/test/java/com/anchor/adhd/ai/OptionalModelDeliveryTest.kt` (must still pass; uses `ModelCatalog.entries.first()`)

**Interfaces:**
- Consumes: `DesktopInferenceProfile.MODEL_FILENAME`, `MODEL_BYTES`, `MODEL_SHA256`
- Produces: single catalog entry `id = "captain-q8"` (or keep `"q8"` but change label/filename)

- [ ] **Step 1: Write failing assertion on catalog filename**

Add to `OptionalModelDeliveryTest` or a small `ModelCatalogTest`:

```kotlin
@Test
fun catalogPinsCaptainMergedGguf() {
    val e = ModelCatalog.entries.single()
    assertEquals(DesktopInferenceProfile.MODEL_FILENAME, e.filename)
    assertEquals(DesktopInferenceProfile.MODEL_SHA256, e.sha256)
    assertEquals(DesktopInferenceProfile.MODEL_BYTES, e.sizeBytes)
    assertFalse(e.label.contains("MiniCPM", ignoreCase = true))
    assertFalse(e.url.contains("MiniCPM5", ignoreCase = true))
}
```

- [ ] **Step 2: Run test — expect FAIL**

```powershell
.\gradlew :app:testDebugUnitTest --tests com.anchor.adhd.ai.OptionalModelDeliveryTest
```

- [ ] **Step 3: Update download manager + catalog**

In `ModelDownloadManager` companion:

```kotlin
const val MODEL_FILENAME = DesktopInferenceProfile.MODEL_FILENAME
// Remove separate Q4 MiniCPM aliases or point them at the same Captain file intentionally.
const val DEFAULT_MODEL_URL =
    "https://huggingface.co/<owner>/<repo>/resolve/main/Supra2.5-Captain-Q8_0.gguf"
```

Use the real HF (or other) URL where the pinned file is hosted. Until upload exists, keep URL as the intended ship URL and block release tagging until the file is public and hashes match.

`ModelCatalog.entries`:

```kotlin
ModelCatalogEntry(
    id = "captain-q8",
    label = "Captain · Supra Q8 (on-device)",
    subtitle = "Optional download · merged Captain GGUF · CPU",
    filename = ModelDownloadManager.MODEL_FILENAME,
    url = ModelDownloadManager.DEFAULT_MODEL_URL,
    sizeBytes = DesktopInferenceProfile.MODEL_BYTES,
    quant = "Q8_0",
    recommendedForRamGb = 4,
    sha256 = DesktopInferenceProfile.MODEL_SHA256
)
```

Rewrite `model-notice.txt` for Supra + Captain LoRA merge attribution/licenses (Apache-2.0 / base-model terms as applicable).

- [ ] **Step 4: Re-run Android unit tests for AI package**

```powershell
.\gradlew :app:testDebugUnitTest --tests com.anchor.adhd.ai.*
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add app/src/main/java/com/anchor/adhd/ai/ModelDownloadManager.kt \
  app/src/main/java/com/anchor/adhd/ai/ModelCatalog.kt \
  app/src/main/assets/model-notice.txt \
  app/src/test/java/com/anchor/adhd/ai/
git commit -m "feat: hard-cut Android model catalog to merged Captain GGUF"
```

---

### Task 4: Desktop discovery, server client, and UI strings

**Files:**
- Modify: `desktopApp/src/main/kotlin/com/anchor/adhd/desktop/prefs/DesktopUserPreferences.kt`
- Modify: `desktopApp/src/main/kotlin/com/anchor/adhd/desktop/ai/LlamaServerClient.kt`
- Modify: `desktopApp/src/main/kotlin/com/anchor/adhd/desktop/ui/DesktopSettingsScreen.kt`
- Modify: `desktopApp/src/main/kotlin/com/anchor/adhd/desktop/ui/DesktopAiScreen.kt`
- Modify: `desktopApp/src/main/kotlin/com/anchor/adhd/desktop/ai/DesktopAiEngine.kt`
- Modify: `desktopApp/src/main/kotlin/com/anchor/adhd/desktop/ai/DesktopSmartRouter.kt`
- Modify: `desktopApp/src/main/kotlin/com/anchor/adhd/desktop/Main.kt`
- Modify: `tools/fetch_desktop_model.py`
- Test: add or extend a desktop unit test for default candidate filename if one exists; otherwise assert via a small pure helper

**Interfaces:**
- Consumes: filename `Supra2.5-Captain-Q8_0.gguf`
- Produces: resolution order that prefers Captain GGUF; user-visible “Captain” labels

- [ ] **Step 1: Replace MiniCPM candidate lists**

In `DesktopUserPreferences` and `LlamaServerClient`, replace MiniCPM/Ling candidate `File(...)` entries with:

```kotlin
File(downloadsDir, "Supra2.5-Captain-Q8_0.gguf"),
File(appData, "Anchor/models/Supra2.5-Captain-Q8_0.gguf"),
```

Keep generic `*.gguf` scan as secondary discovery. Default fallback path must use the Captain filename (not MiniCPM).

Error string when missing:

```kotlin
"Model file not found: Supra2.5-Captain-Q8_0.gguf"
```

Do **not** pass `--lora` for the default start args.

- [ ] **Step 2: Update UI / KDoc strings**

Replace user-visible `Claude-Opus-Fable5` / MiniCPM labels with `Captain (Supra Q8)` / `Captain · offline`. Update KDoc in `DesktopAiEngine`, `DesktopSmartRouter`, `Main.kt`, Settings header comments.

- [ ] **Step 3: Update `tools/fetch_desktop_model.py`**

Set `FILENAME` and `URL` to the pinned Captain GGUF host path (same as Android).

- [ ] **Step 4: Run desktop unit tests**

```powershell
.\gradlew :desktopApp:test
```

Expected: PASS (fix any tests that hardcoded MiniCPM names).

- [ ] **Step 5: Commit**

```bash
git add desktopApp tools/fetch_desktop_model.py
git commit -m "feat: default desktop Captain GGUF discovery and labels"
```

---

### Task 5: Docs and license pins

**Files:**
- Modify: `docs/development.md`
- Modify: `docs/desktop-model-on-android.md`
- Modify: `docs/license-audit.md`
- Modify: `docs/captain-slm-selection.md` (ship posture already partially updated)
- Modify: `README.md` (AI workspace blurb if it still implies MiniCPM-only)
- Modify: `licenses/THIRD_PARTY_NOTICES.txt` as needed for model attribution

- [ ] **Step 1: Replace MiniCPM pin paragraphs with Captain merged GGUF**

Include: filename, byte length, SHA-256, “weights not in git”, optional download, reasoning-off/ChatML as applicable, link to ship design + ADR 0001.

- [ ] **Step 2: Grep for leftovers**

```powershell
rg -n "MiniCPM5|Claude-Opus-Fable5|GnLOLot/MiniCPM" README.md docs app desktopApp tools licenses
```

Expected: no product-default references left (historical release notes under `docs/releases/` may remain).

- [ ] **Step 3: Commit**

```bash
git add README.md docs licenses
git commit -m "docs: pin merged Captain GGUF and remove MiniCPM as default"
```

---

### Task 6: End-to-end verification checklist

**Files:** none required (manual + existing benches)

- [ ] **Step 1: Desktop acceptance on merged default path**

Start `llama-server -m <Supra2.5-Captain-Q8_0.gguf>` (no `--lora`). Run:

```powershell
python tools/bench_supra_final_greedy.py
```

Expected: ~0.93 @ ~1 s class on evaluation hardware.

- [ ] **Step 2: Desktop app smoke**

With model at the discovered path, launch desktop app: Break Down, Replan, short chat; confirm Settings shows Captain naming and Ready status.

- [ ] **Step 3: Android device/emulator smoke**

Install debug build; complete/skippable onboarding; download or sideload pinned GGUF into the verified models dir; run breakdown + chat; confirm verify rejects wrong SHA.

- [ ] **Step 4: Final commit only if checklist found code fixes**

```bash
git status
# commit any fixes with message describing the smoke failure fixed
```

---

## Spec coverage (self-review)

| Spec requirement | Task |
|---|---|
| Merged Q8 GGUF artifact | Task 1 |
| Android JNI single-file load + catalog hard cut | Tasks 2–3 |
| Desktop `llama-server -m` default, no `--lora` | Task 4 |
| MiniCPM hard cut / no migration | Tasks 3–5 |
| Prompt/ChatML alignment | Task 2 |
| Docs / license pins | Task 5 |
| Acceptance + device smoke | Tasks 1, 6 |
| GLiNER deferred | Global constraints / non-goals |

## Placeholder scan

No TBD steps; hosting URL uses `<owner>/<repo>` until upload — replace with the real URL in Task 3 before tagging a release.
