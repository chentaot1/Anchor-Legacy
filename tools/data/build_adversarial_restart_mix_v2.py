#!/usr/bin/env python3
"""Restart-mix batch 2: dump-BIO recovery that batch 1 lacked.

Necessary after adv500-only training collapsed extract on:
  run-ons, multi-intent glue, negation, narrative, ESL/typo connectors,
  discourse markers, parentheticals, amp/numbered lists.

Keeps length-aware effort (long-quick / short-heavy) so we don't relearn short≈quick.
Dedups vs adversarial_v1 (+ optional other excludes).
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "anchor_multitask_adversarial_v2.jsonl"
EXCLUDE_DEFAULT = ROOT / "anchor_multitask_adversarial_v1.jsonl"

EFFORT = ("quick_win", "medium", "heavy")

BENCH_BAN = {
    "ship", "outline", "catalog cables", "polish brass", "hang the towel",
    "set out clothes", "scrub baseboards", "put the cup in the sink",
}

LONG_QUICK = [
    "Send a one-line yes in the group chat about bringing napkins Sunday",
    "Reply with a short confirmation in the roommate thread about lunch",
    "Tap renew on the library hold email already open in inbox",
    "Text dad the gate code in one message before leaving campus",
    "Forward the already-filled waiver PDF to the clinic tonight",
    "Star the housing portal message so it stays visible unread",
    "Add the tutoring Zoom link to calendar with one click",
    "Copy the quiz date from Canvas into Notes without rewriting",
    "Thumbs-up the club poll about meetup time in Discord",
    "Save the parking receipt photo into Drive and close the tab",
    "Mute the noisy Discord channel for the rest of the evening",
    "Confirm the rideshare pickup with a two-word reply",
    "Put the return label on the box already taped by the door",
    "Heart the Canvas clarification so it stops blinking unread",
    "Approve the calendar hold for Monday without editing it",
    "Download the single permission PDF already attached",
    "Click submit on the form that is already completely filled",
    "Archive the old Slack DM that no longer needs a reply",
    "Check the train arrival once in the app then lock the phone",
    "Plug in the power bank sitting on the desk edge",
]
SHORT_QUICK = [
    "Hang the damp towel", "Flip the hall light", "Toss yesterday's mail",
    "Lock the scooter", "Water the mint", "Tip the cashier",
    "Star one email", "Mute Slack briefly", "Close the pantry",
    "Charge the mouse", "Floss once", "Zip the jacket",
]
SHORT_HEAVY = [
    "Migrate", "Rewrite", "Reconcile", "Deep-clean", "Overhaul",
    "Rebuild CI", "Tax pack", "Lit review", "IRB packet", "Grant draft",
    "Move-out", "Wire desk", "Code audit", "Full reorg", "Poster build",
    "Demo rewrite", "NSF draft", "Lease pack", "CI green", "Bench setup",
]
MEDIUM = [
    "Draft the methods paragraph for lab this week",
    "Annotate one paper before journal club",
    "Build three slides for Friday's lightning talk",
    "Skim the reading PDF headers and mark gaps",
    "Schedule the advisor slot for next week",
    "Return the loaner laptop to IT today",
    "Export stems for the bridge section only",
    "Practice the SQL drills for half an hour",
    "Tailor two cover-letter bullets for NovaLab",
    "Book the optometry follow-up online",
    "Print the W-9 for the side gig",
    "Drop off dry cleaning after class",
    "File travel reimbursement with scans",
    "Update the lab wiki with the new step",
    "Mail the care package sitting by the door",
    "Patch citation typos in chapter one",
    "Prep talking points for office hours",
    "Wash and fold one laundry load",
    "Meal-prep lunches for two weekdays",
    "Call the clinic to move the appointment",
]
HEAVY = [
    "Rebuild the demo data pipeline end to end",
    "Assemble the flat-pack shelves that sat in boxes",
    "Organize two years of tax PDFs for the CPA",
    "Rewrite the personal statement from a blank page",
    "Email the board a long compliance memo with redlines",
    "Block a long deep-work window for the lit review rewrite",
    "Finish Capstone research-and-development writeup completely",
    "Document every trial-and-error note from the lab series",
    "Prepare the conference travel sheet with hotels and flights",
    "Message the channel a full sprint status with risks and owners",
    "Rewrite the thesis discussion section completely",
    "Ship the hotfix and run the full regression suite after",
    "Complete the IRB packet with every appendix signed",
    "Deep-clean the room for move-out with the full checklist",
    "Study for the comprehensive exam with a full outline",
]
URGENT = [
    "Finish problem set two due at 8am tomorrow morning",
    "Submit the quiz reflection due tonight without fail",
    "Upload the make-up form due at noon today",
    "Print consent forms before the 1pm session",
    "Turn in the lab pre-quiz before the 10am section",
    "File the drop request before the registrar cutoff tonight",
]
NEGATIONS = [
    "don't rewrite the whole intro from scratch",
    "don't buy another planner tonight",
    "do not open Instagram right now",
    "don't start a new notes app",
    "skip reorganizing the closet tonight",
]
NARRATIVES = [
    "so the meeting ran long and everyone was talking over each other, anyway I still need to ",
    "clinic shift fried me but still: ",
    "after the group chat exploded I still have to ",
    "the bus is late so dumping this now: ",
    "advisor went on a tangent about funding, exhausting, anyway ",
]
ASIDES = [
    "(and I already postponed this twice)",
    "(HR changed the link again)",
    "(don't judge the mess)",
    "(therapist said keep it tiny)",
]
NAMES = ["Alex", "Maya", "Sam", "Jordan", "Priya", "Kai", "Riley", "Noor"]
ITEMS = ["oat milk", "dry ice", "cat litter", "an HDMI cable", "paper towels", "stamps"]


def _norm(t: str) -> str:
    t = t.lower().strip()
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t)


def _banned(t: str) -> bool:
    return _norm(t) in BENCH_BAN


def _bio(text: str, spans: list[tuple[int, int]]) -> list[dict]:
    tokens = [
        {"text": m.group(0), "start": m.start(), "end": m.end(), "bio": "O"}
        for m in re.finditer(r"\S+", text)
    ]
    for s, e in spans:
        seen = False
        for tok in tokens:
            if tok["end"] <= s or tok["start"] >= e:
                continue
            tok["bio"] = "B-TASK" if not seen else "I-TASK"
            seen = True
    return tokens


def _pack(text: str, pairs: list[tuple[str, str]], family: str) -> dict:
    spans, out = [], []
    for task, effort in pairs:
        if _banned(task):
            raise ValueError("banned")
        idx = text.find(task)
        if idx < 0:
            raise ValueError("missing")
        s, e = idx, idx + len(task)
        spans.append((s, e))
        out.append({"text": text[s:e], "start": s, "end": e, "effort": effort})
    ordered = sorted(spans)
    for i in range(len(ordered) - 1):
        if ordered[i][1] > ordered[i + 1][0]:
            raise ValueError("overlap")
    return {"family": family, "text": text, "tasks": out, "bio": _bio(text, spans)}


def _pick(rng, pool, used: set[str]):
    opts = [t for t in pool if _norm(t) not in used and not _banned(t)]
    if not opts:
        raise ValueError("empty pool")
    t = rng.choice(opts)
    used.add(_norm(t))
    return t


def make_runon(rng, used_global):
    used: set[str] = set()
    pairs = [
        (_pick(rng, MEDIUM, used), "medium"),
        (_pick(rng, LONG_QUICK, used), "quick_win"),
        (_pick(rng, SHORT_HEAVY, used), "heavy"),
        (_pick(rng, SHORT_QUICK, used), "quick_win"),
    ]
    if rng.random() < 0.5:
        pairs.append((_pick(rng, URGENT, used), "medium"))
    glue = [" after that ", " if there's time ", " and somehow ", " oh and ", " then ", " before bed "]
    text = "before I forget I have to " + pairs[0][0]
    for i in range(1, len(pairs)):
        text += rng.choice(glue) + pairs[i][0]
    return _pack(text, pairs, "dump_runon")


def make_multi(rng, used_global):
    used: set[str] = set()
    kind = rng.choice(["before_returning", "while_heading", "on_the_way", "when_you_pass", "grab_while"])
    a = _pick(rng, MEDIUM + LONG_QUICK, used)
    a_e = "medium" if a in MEDIUM else "quick_win"
    b = _pick(rng, MEDIUM + HEAVY, used)
    b_e = "heavy" if b in HEAVY or b in SHORT_HEAVY else "medium"
    if kind == "grab_while":
        item = rng.choice(ITEMS)
        grab = f"grab {item}"
        text = f"{grab} while heading over to {b}"
        return _pack(text, [(grab, "quick_win"), (b, b_e)], "dump_multi_grab")
    if kind == "before_returning":
        name = rng.choice(NAMES)
        span2 = f"returning the power bank to {name}"
        text = f"{a} before {span2}"
        return _pack(text, [(a, a_e), (span2, "medium")], "dump_multi_before")
    templates = {
        "while_heading": f"{a} while heading over to {b}",
        "on_the_way": f"{a} on the way to {b}",
        "when_you_pass": f"{a} when you pass the corner store on the way to {b}",
    }
    return _pack(templates[kind], [(a, a_e), (b, b_e)], f"dump_multi_{kind}")


def make_negation(rng, used_global):
    used: set[str] = set()
    bad = rng.choice(NEGATIONS)
    good = [
        (_pick(rng, LONG_QUICK + SHORT_QUICK, used), "quick_win"),
        (_pick(rng, MEDIUM, used), "medium"),
    ]
    if rng.random() < 0.5:
        good.append((_pick(rng, SHORT_HEAVY, used), "heavy"))
    rng.shuffle(good)
    text = f"{bad}, just {good[0][0]}, and {good[1][0]}"
    if len(good) > 2:
        text += f", also {good[2][0]}"
    return _pack(text, good, "dump_negation")


def make_narrative(rng, used_global):
    used: set[str] = set()
    pairs = [
        (_pick(rng, MEDIUM, used), "medium"),
        (_pick(rng, LONG_QUICK, used), "quick_win"),
        (_pick(rng, SHORT_HEAVY, used), "heavy"),
    ]
    rng.shuffle(pairs)
    text = rng.choice(NARRATIVES) + ", ".join(t for t, _ in pairs)
    return _pack(text, pairs, "dump_narrative")


def make_paren(rng, used_global):
    used: set[str] = set()
    pairs = [
        (_pick(rng, MEDIUM, used), "medium"),
        (_pick(rng, SHORT_QUICK, used), "quick_win"),
        (_pick(rng, HEAVY if rng.random() < 0.5 else SHORT_HEAVY, used), "heavy"),
    ]
    text = f"ugh {rng.choice(ASIDES)} {pairs[0][0]}, {pairs[1][0]}, {pairs[2][0]}"
    return _pack(text, pairs, "dump_parenthetical")


def make_discourse(rng, used_global):
    used: set[str] = set()
    pairs = [
        (_pick(rng, MEDIUM, used), "medium"),
        (_pick(rng, LONG_QUICK, used), "quick_win"),
        (_pick(rng, SHORT_HEAVY, used), "heavy"),
        (_pick(rng, SHORT_QUICK, used), "quick_win"),
    ]
    text = (
        f"{pairs[0][0]} speaking of which {pairs[1][0]} "
        f"while I'm at it {pairs[2][0]} come to think of it {pairs[3][0]}"
    )
    return _pack(text, pairs, "dump_discourse")


def make_typo_esl(rng, used_global):
    used: set[str] = set()
    pairs = [
        (_pick(rng, MEDIUM, used), "medium"),
        (_pick(rng, LONG_QUICK, used), "quick_win"),
        (_pick(rng, MEDIUM, used), "medium"),
        (_pick(rng, SHORT_QUICK, used), "quick_win"),
    ]
    text = (
        f"i need {pairs[0][0]} real quick though {pairs[1][0]} "
        f"adn {pairs[2][0]} in addition {pairs[3][0]}"
    )
    return _pack(text, pairs, "dump_typo_esl")


def make_amp_numbered(rng, used_global):
    used: set[str] = set()
    pairs = [
        (_pick(rng, SHORT_QUICK, used), "quick_win"),
        (_pick(rng, MEDIUM, used), "medium"),
        (_pick(rng, LONG_QUICK, used), "quick_win"),
        (_pick(rng, SHORT_HEAVY, used), "heavy"),
    ]
    text = f"tonight: {pairs[0][0]} & {pairs[1][0]} & 1) {pairs[2][0]} 2) {pairs[3][0]}"
    return _pack(text, pairs, "dump_amp_numbered")


def make_urgency_dump(rng, used_global):
    """Keep teaching urgency — still failing on benches."""
    used: set[str] = set()
    pairs = [
        (_pick(rng, URGENT, used), "medium"),
        (_pick(rng, SHORT_QUICK, used), "quick_win"),
        (_pick(rng, LONG_QUICK, used), "quick_win"),
        (_pick(rng, HEAVY, used), "heavy"),
    ]
    rng.shuffle(pairs)
    text = "due-soon first: " + ", ".join(t for t, _ in pairs)
    return _pack(text, pairs, "dump_urgency")


FAMILIES = [
    (make_runon, 0.16),
    (make_multi, 0.16),
    (make_negation, 0.12),
    (make_narrative, 0.12),
    (make_paren, 0.08),
    (make_discourse, 0.12),
    (make_typo_esl, 0.08),
    (make_amp_numbered, 0.08),
    (make_urgency_dump, 0.08),
]


def _quality(ex: dict) -> bool:
    if not (40 <= len(ex["text"]) <= 900):
        return False
    if len(ex["tasks"]) < 2:
        return False
    keys = [_norm(t["text"]) for t in ex["tasks"]]
    if len(keys) != len(set(keys)):
        return False
    for t in ex["tasks"]:
        if ex["text"][t["start"] : t["end"]] != t["text"]:
            return False
        if t["effort"] not in EFFORT or _banned(t["text"]):
            return False
    return True


def load_exclude(paths: list[Path]) -> tuple[set[str], set[str]]:
    texts, sigs = set(), set()
    for path in paths:
        if not path.exists():
            continue
        for line in path.open(encoding="utf-8"):
            if not line.strip():
                continue
            r = json.loads(line)
            texts.add(_norm(r["text"]))
            sigs.add("||".join(sorted(_norm(t["text"]) for t in r["tasks"])))
    return texts, sigs


def generate(n, seed, exclude_texts, exclude_sigs):
    rng = random.Random(seed)
    rows = []
    seen_t, seen_s = set(exclude_texts), set(exclude_sigs)
    fns, weights = zip(*FAMILIES)
    attempts = 0
    while len(rows) < n and attempts < n * 120:
        attempts += 1
        try:
            ex = rng.choices(fns, weights=weights, k=1)[0](rng, None)
        except Exception:
            continue
        if not _quality(ex):
            continue
        nt = _norm(ex["text"])
        sig = "||".join(sorted(_norm(t["text"]) for t in ex["tasks"]))
        if nt in seen_t or sig in seen_s:
            continue
        seen_t.add(nt)
        seen_s.add(sig)
        ex["id"] = f"adv2_{len(rows):04d}"
        ex["split"] = "train"
        ex["batch"] = "adversarial_v2_dump_recovery"
        rows.append(ex)
    if len(rows) < n:
        raise RuntimeError(f"only {len(rows)}/{n}")
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=500)
    ap.add_argument("--seed", type=int, default=77)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--exclude", type=Path, nargs="*", default=[EXCLUDE_DEFAULT])
    args = ap.parse_args()

    et, es = load_exclude(list(args.exclude))
    print(f"excluding {len(et)} texts / {len(es)} task-sets", flush=True)
    rows = generate(args.n, args.seed, et, es)
    with args.out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    fam = Counter(r["family"] for r in rows)
    eff = Counter(t["effort"] for r in rows for t in r["tasks"])
    stats = {
        "n_examples": len(rows),
        "n_unique_texts": len({_norm(r["text"]) for r in rows}),
        "family_counts": dict(fam.most_common()),
        "effort_counts": dict(eff),
        "purpose": "dump BIO recovery + urgency; length-aware effort retained",
    }
    args.out.with_suffix(".stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(json.dumps(stats, indent=2), flush=True)
    print(f"Wrote {args.out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
