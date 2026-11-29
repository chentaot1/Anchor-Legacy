#!/usr/bin/env python3
"""Mix Reza2kn/adhdfree-conversations-v1 (EN) with Captain JSON + hand chat SFT.

License note: adhdfree is CC-BY-NC-4.0 — fine for research / personal; not for
commercial redistribution of derived weights without checking that license.

Pipeline:
  1. Load adhdfree train split
  2. Keep English multi-turn chats; explode to user→assistant pairs
  3. Prefer executive-function / initiation issues; soft-filter length + \"you\"
  4. Prepend Anchor CHAT_SYSTEM
  5. Append hand-built breakdown/replan/chat from build_boris_captain_sft
  6. Write tools/data/supra_captain_adhdfree_mix.jsonl
"""

from __future__ import annotations

import json
import re
import runpy
from collections import Counter
from pathlib import Path

from datasets import load_dataset

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "supra_captain_adhdfree_mix.jsonl"
HAND = ROOT / "boris_captain_sft.jsonl"

CHAT_SYSTEM = (
    "You are Anchor, a compassionate personal ADHD executive coach. Speak directly to the user in a warm, "
    "gentle, grounding voice (2-4 sentences max). Validate their feeling or situation in one sentence, then "
    "give them exactly ONE tiny, frictionless 2-minute physical starter step to bypass task paralysis. "
    "Never output meta-instructions. "
    'Every reply MUST address the user as "you" at least once (you / your / you\'re). '
    "End with one concrete action using a verb like open, write, type, stand, or set."
)

# Prefer issues close to Captain chat (initiation / focus / planning).
PREF_SLUG_SUBSTR = (
    "paralysis",
    "initiation",
    "procrast",
    "overwhelm",
    "priorit",
    "distract",
    "focus",
    "avoid",
    "task",
    "hyperfocus",
    "switch",
)
PREF_CATEGORIES = {
    "attention_focus",
    "organization_planning",
    "education_learning",
    "work_career",
    "memory_information",
}

HELD_OUT_USER = "I have been staring at my blank essay doc for an hour and cannot start."
YOU_RE = re.compile(r"\byou\b", re.I)
ACTION_RE = re.compile(
    r"\b(open|write|type|stand|walk|set|start|timer|sentence|paragraph|pick|put|close|read|dial|fill)\b",
    re.I,
)


def sentence_count(text: str) -> int:
    return len([s for s in re.split(r"[.!?]+", text) if s.strip()])


def prefer_row(issue_slug: str, category: str) -> bool:
    slug = (issue_slug or "").lower()
    if any(s in slug for s in PREF_SLUG_SUBSTR):
        return True
    return (category or "") in PREF_CATEGORIES


def pair_ok(user: str, assistant: str) -> bool:
    u = (user or "").strip()
    a = (assistant or "").strip()
    if not u or not a:
        return False
    if u == HELD_OUT_USER:
        return False
    if len(a) < 40 or len(a) > 600:
        return False
    if sentence_count(a) > 6:
        return False
    # Soft Anchor shape: second person helps our chat scorer / product voice.
    if not YOU_RE.search(a):
        return False
    return True


def score_pair(assistant: str, preferred: bool) -> tuple:
    a = assistant.strip()
    action = 1 if ACTION_RE.search(a) else 0
    short = 1 if sentence_count(a) <= 4 else 0
    pref = 1 if preferred else 0
    # Higher is better; length penalty for long therapy-ish replies.
    return (pref, action, short, -len(a))


def explode_en_pairs(max_pairs: int = 1200) -> list[dict]:
    print("Loading Reza2kn/adhdfree-conversations-v1 ...", flush=True)
    ds = load_dataset("Reza2kn/adhdfree-conversations-v1", split="train")
    candidates: list[tuple[tuple, dict]] = []
    for row in ds:
        if row.get("language") != "en":
            continue
        preferred = prefer_row(row.get("issue_slug") or "", row.get("issue_category") or "")
        msgs = row.get("messages") or []
        for i in range(len(msgs) - 1):
            if msgs[i].get("role") != "user" or msgs[i + 1].get("role") != "assistant":
                continue
            user = msgs[i].get("content") or ""
            assistant = msgs[i + 1].get("content") or ""
            if not pair_ok(user, assistant):
                continue
            ex = {
                "messages": [
                    {"role": "system", "content": CHAT_SYSTEM},
                    {"role": "user", "content": user.strip()},
                    {"role": "assistant", "content": assistant.strip()},
                ],
                "source": "adhdfree",
                "issue_slug": row.get("issue_slug"),
            }
            candidates.append((score_pair(assistant, preferred), ex))

    candidates.sort(key=lambda x: x[0], reverse=True)
    # Dedupe on (user, assistant) text
    seen: set[tuple[str, str]] = set()
    picked: list[dict] = []
    for _, ex in candidates:
        key = (ex["messages"][1]["content"], ex["messages"][2]["content"])
        if key in seen:
            continue
        seen.add(key)
        picked.append(ex)
        if len(picked) >= max_pairs:
            break

    slug_counts = Counter(ex.get("issue_slug") for ex in picked)
    print(
        f"adhdfree EN pairs kept={len(picked)} "
        f"(from {len(candidates)} candidates) top_slugs={slug_counts.most_common(8)}",
        flush=True,
    )
    return picked


def load_hand_rows() -> list[dict]:
    if not HAND.exists():
        runpy.run_path(str(ROOT / "build_boris_captain_sft.py"), run_name="__main__")
    rows = []
    for line in HAND.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    # Tag source; drop prior chat oversample imbalance by rebuilding hand once.
    # Hand file already includes 3x chat — keep as-is so JSON doesn't vanish.
    for r in rows:
        r.setdefault("source", "hand")
    print(f"hand rows={len(rows)} from {HAND.name}", flush=True)
    return rows


def main() -> None:
    adhd = explode_en_pairs(max_pairs=1200)
    hand = load_hand_rows()
    # Strip helper fields that trainers ignore but keep messages-only for TRL.
    mixed = [{"messages": r["messages"]} for r in hand + adhd]
    OUT.write_text(
        "\n".join(json.dumps(ex, ensure_ascii=False) for ex in mixed) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {len(mixed)} rows (hand={len(hand)} adhdfree={len(adhd)}) -> {OUT}")


if __name__ == "__main__":
    main()
