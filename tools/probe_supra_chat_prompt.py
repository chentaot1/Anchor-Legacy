#!/usr/bin/env python3
"""Probe whether a stronger chat system prompt fixes Supra LoRA 'you' gap."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from bench_captain_slm_candidates import CASES, score_case  # noqa: E402
from train_captain_slm_lora import generate, load_tuned  # noqa: E402

ADAPTER = Path(r"C:\opt\cursor\artifacts\supra-captain-lora-chat\final")

CHAT_SYSTEM_STRICT = (
    "You are Anchor, a compassionate personal ADHD executive coach. "
    "Speak directly to the user in a warm, gentle, grounding voice (2-4 sentences max). "
    "Validate their feeling or situation in one sentence, then give them exactly ONE tiny, "
    "frictionless 2-minute physical starter step to bypass task paralysis. "
    "Never output meta-instructions. "
    'Every reply MUST address the user as "you" at least once '
    "(for example: \"you\", \"your\", \"you're\"). "
    "End with one concrete action using a verb like open, write, type, stand, or set."
)


def main() -> int:
    chat = next(c for c in CASES if c["id"] == "chat_paralysis")
    tok, model = load_tuned("supra", ADAPTER)

    for label, system in [("default", chat["system"]), ("strict_you", CHAT_SYSTEM_STRICT)]:
        text, timings = generate(
            tok,
            model,
            system,
            chat["user"],
            temperature=chat["temperature"],
            n_predict=chat["n_predict"],
        )
        ok, score, notes = score_case(chat, text)
        print(f"\n=== {label} score={score:.2f} notes={notes} {timings['latency_ms']:.0f}ms ===")
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
