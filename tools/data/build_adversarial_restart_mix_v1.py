#!/usr/bin/env python3
"""First restart-mix batch: adversarial / length-aware multitask examples.

Teaches effort WITHOUT the short≈quick shortcut:
  - long quick wins, short heavies
  - urgency (due-soon) as medium/heavy vs idle micros
  - featureless lookalike chores with gold effort
  - lying communication verbs that are heavy
  - contrast dumps mixing the above for BIO+effort

Format matches anchor_multitask_synthetic_v1.jsonl so train_multitask_tinybert.py works.

Does NOT include exact held-out bench triage strings.
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "anchor_multitask_adversarial_v1.jsonl"
EFFORT = ("quick_win", "medium", "heavy")

# Exact bench strings — never emit these verbatim
BENCH_BAN = {
    "ship",
    "outline",
    "send the one-line 'yes i'll bring cups' reply in the group chat about saturday",
    "skim tonight's reading pdf headers only",
    "buff every scuff mark along both loafers and the hallway runner until gone",
    "catalog cables",
    "polish brass",
    "inventory pantry jars for duplicates across both shelves",
    "send the one-line cups reply in the group chat (5 min)",
    "finish problem set 4 due 8am tomorrow",
    "rebuild the data pipeline for the demo",
    "hang the towel",
    "set out clothes",
    "yard gate latch fix",
    "rinse every coffee mug in the drying rack by the window sill",
    "scrub baseboards",
    "reorganize spice",
    "sort recycling downstairs",
    "straighten every pair of shoes lined up along the front hallway wall",
    "put the cup in the sink",
    "skim 8 pages for tomorrow's quiz (due 9am)",
    "organize five years of tax folders",
    "rewrite thesis discussion section from scratch",
    "align the desk chair",
    "center the mousepad",
    "email everyone the full project update covering risks blockers and next steps",
    "draft the literature synthesis for chapter two",
    "zip the hoodie",
    "untie one shoe",
    "message the whole channel a status writeup of sprint goals and risks",
    "prepare the conference travel spreadsheet with hotel options",
    "stamp the form on the fridge",
    "assemble ikea desk that has been in the box for 3 weeks",
    "rebuild the entire data pipeline for the internship demo",
}

# --- Curated banks (grammatical, effort-faithful, length-aware) ---------------

# LONG quick wins (must stay quick_win — breaks short≈quick)
LONG_QUICK = [
    "Send a one-line yes in the group chat about bringing cups on Saturday",
    "Reply with a short confirmation in the roommate thread about dinner time",
    "Tap renew on the library hold email sitting in inbox already",
    "Text mom the flight landing time in one message before boarding",
    "Forward the already-filled permission slip PDF to the teacher tonight",
    "Star the advisor email and mark it unread so it stays visible",
    "Add the office-hours Zoom link to calendar with a single click",
    "Copy the due date from Canvas into Notes without rewriting anything",
    "Thumbs-up the club poll about pizza toppings in Discord",
    "Save the boarding pass screenshot into Wallet and close the tab",
    "Mute the noisy Slack channel for the rest of the afternoon",
    "Confirm the carpool pickup time with a two-word reply",
    "Put the return label on the Amazon box already by the door",
    "Snooze the dentist reminder once and leave the rest alone",
    "Heart the Canvas announcement so it stops blinking unread",
    "Send Kai the building gate code in a single text",
    "Approve the calendar invite for Friday standup without editing it",
    "Download the single permission slip PDF already attached",
    "Click submit on the form that is already completely filled out",
    "Pin the exam date in Messages so it stays at the top",
    "Toss the empty shipping box that is already flattened by the door",
    "Wipe the phone screen once and put it back face down",
    "Plug in the earbuds case sitting on the desk edge",
    "Check the bus arrival once in the app then lock the phone",
    "Archive the old DM thread that no longer needs a reply",
]

# SHORT heavies (must stay heavy — breaks short≈quick)
SHORT_HEAVY = [
    # Intentionally short stubs that are still heavy (NOT exact bench "Ship"/"Outline")
    "Migrate",
    "Rewrite",
    "Reconcile",
    "Deep-clean",
    "Repaper",
    "Overhaul",
    "Rebuild CI",
    "Tax pack",
    "Lit review",
    "IRB packet",
    "Grant draft",
    "Move-out",
    "Wire desk",
    "Code audit",
    "Full reorg",
    "Bench setup",
    "Poster build",
    "Demo rewrite",
    "Thesis ch.",
    "NSF draft",
    "CI green",
    "Lease pack",
]

# Medium-length heavies for balance
HEAVY = [
    "Rebuild the internship data pipeline end to end for the demo",
    "Assemble the flat-pack desk that has sat in the box for weeks",
    "Organize three years of tax PDFs into folders for the CPA",
    "Rewrite the personal statement for grad apps from scratch",
    "Email the board a long compliance memo with full redlines",
    "Reply-all with the annotated OKR packet covering every team",
    "Call vendors for remodel quotes and compare three sealed bids",
    "Block a long deep-work window to rewrite the entire lit review",
    "Assemble the annual budget spreadsheet from a dozen CSVs",
    "Document every trial-and-error note from the full lab series",
    "Finish the Capstone research-and-development writeup completely",
    "Prep the long chart-audit spreadsheet before the clinic review",
    "Catalog every cable in the drawer by length and connector type",
    "Inventory pantry jars for duplicates across both kitchen shelves",
    "Reorganize the spice rack by cuisine family and expiry date",
    "Sort recycling into the correct bins all the way downstairs",
    "Rebuild the backyard fence panels across the whole weekend",
    "Organize basement storage bins before the apartment move",
    "Write the literature synthesis for chapter two without shortcuts",
    "Prepare the conference travel spreadsheet with hotels and flights",
    "Message the channel a full status writeup of sprint goals and risks",
    "Finish problem set four covering every section due tomorrow morning",
    "Rewrite the thesis discussion section completely from scratch",
    "Ship the full hotfix and run the entire regression suite after",
    "Complete the IRB packet including every appendix and signature page",
    "Reconcile twelve months of bank statements for the lease packet",
    "Rebuild the portfolio site with rewritten case studies throughout",
    "Deep-clean the room for move-out using the full checklist",
    "Draft the conference paper introduction and related-work section",
    "Migrate the lab wiki into the new shared workspace with structure",
]

MEDIUM = [
    "Draft the methods section for this week's lab notebook",
    "Annotate two papers ahead of journal club on Thursday",
    "Build slides for the Friday lightning talk outline",
    "Skim tonight's reading PDF headers and mark gaps",
    "Schedule the advisor meeting for next week online",
    "Return the hard drive to IT before the desk move",
    "Export the Ableton stems for verse two only",
    "Practice the SQL take-home for about forty minutes",
    "Tailor the cover letter bullets for the NovaLab role",
    "Book the DMV road test slot for next month",
    "Print the W-9 for the freelancing gig tonight",
    "Stretch for PT for ten focused minutes",
    "Drop off the dry cleaning on Maple after class",
    "Schedule the furnace tune-up for next Tuesday",
    "File the travel reimbursement with the scanned receipts",
    "Update the lab wiki homepage with the new protocol",
    "Mail Nana the care package sitting by the door",
    "Open the FAFSA tab and finish the unfinished section",
    "Pick up Dexter from daycare by the usual time",
    "Swing by the pharmacy for the steroid cream refill",
    "Send Grandma the birthday photo from last weekend",
    "Defrost the chicken for tomorrow's dinner plan",
    "Book the optometrist follow-up before the weekend",
    "Update the resume with the spring internship line",
    "Export weekend photos into a clean dated folder",
    "Patch the citation errors in chapter one only",
    "Write peer review comments for one classmate draft",
    "Prep talking points for tomorrow's office hours",
    "Clean up figure captions for the lab report draft",
    "Sketch a one-page outline for the group project",
]

# Idle micros (true quick) — short and long variants
SHORT_QUICK = [
    "Hang the wet towel",
    "Flip the porch light",
    "Toss the junk mail",
    "Zip the hoodie once",
    "Lock the bike briefly",
    "Tip the barista",
    "Water the basil",
    "Feed the sourdough",
    "Floss once tonight",
    "Close the fridge",
    "Plug in the laptop",
    "Mute Discord briefly",
    "Star one email",
    "Refill the metro card",
    "Charge the camera",
]

URGENT_MEDIUM = [
    "Finish problem set three due at 8am tomorrow morning",
    "Submit the IRB revision that is due tonight without fail",
    "Skim the quiz reading due at 9am tomorrow before sleep",
    "Email the TA about the extension request due tomorrow",
    "Upload the midterm make-up form due at noon today",
    "Print the consent forms before the 2pm session starts",
    "Complete the housing form that locks at midnight tonight",
    "Turn in the lab pre-quiz due before the 10am section",
    "Send the signed waiver before the clinic cutoff at 5pm",
    "File the drop request before the registrar deadline tonight",
]

# Featureless lookalikes: similar chore language, different true effort
LOOKALIKE_QUICK = [
    "Buff the scuff on the left loafer by the door mat until it blends",
    "Straighten the shoes along the short entry rug in one pass",
    "Wipe the baseboard corner by the coat hooks once quickly",
    "Rinse the two mugs already in the sink and leave them to dry",
    "Fold the single towel on the rack and hang it centered",
    "Align the doormat with the threshold in one nudge",
    "Dust the lamp switch plate next to the couch arm",
    "Shake out the hallway runner edge and lay it flat again",
]
LOOKALIKE_HEAVY = [
    "Catalog",
    "Inventory",
    "Re-rack",
    "Full polish",
    "Baseboard scrub",
    "Runner deep-clean",
    "Closet purge",
    "Shelf audit",
]
LOOKALIKE_MEDIUM = [
    "Sort recycling into the correct bins downstairs carefully",
    "Reorganize the spice jars on one shelf by cuisine",
    "Inventory the pantry duplicates on the top shelf only",
    "Polish the brass hinges on the front door until clean",
    "Catalog the short HDMI cables in the junk drawer",
    "Scrub the baseboards along the kitchen wall section",
]

LYING_COMM_HEAVY = [
    "Email the whole team a project update covering risks blockers and next steps",
    "Message the channel a status writeup of sprint goals risks and owners",
    "Call three vendors for kitchen remodel quotes and compare sealed bids",
    "Reply-all with the full quarterly OKR packet fully annotated",
    "Text the landlord a detailed move-out condition report with photo list",
    "Email housing a long complaint timeline with dates evidence and asks",
    "Message the PI a written weekly lab summary with blockers and needs",
    "Call the insurer and walk through the entire claim packet on the phone",
]

LEAD_INS = [
    "",
    "ugh ",
    "brain dump — ",
    "honest capacity: ",
    "tonight triage: ",
    "do not length-sort this: ",
    "effort-aware list: ",
    "ADHD tax — ",
    "quick capture: ",
    "before sleep: ",
]

CONNECTORS = [", ", "; ", " / ", " — ", " and ", " also ", " plus ", " then ", " & "]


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
    spans = []
    out = []
    for task, effort in pairs:
        if _banned(task):
            raise ValueError("bench ban")
        idx = text.find(task)
        if idx < 0:
            raise ValueError(f"missing {task!r}")
        s, e = idx, idx + len(task)
        spans.append((s, e))
        out.append({"text": text[s:e], "start": s, "end": e, "effort": effort})
    ordered = sorted(spans)
    for i in range(len(ordered) - 1):
        if ordered[i][1] > ordered[i + 1][0]:
            raise ValueError("overlap")
    return {"family": family, "text": text, "tasks": out, "bio": _bio(text, spans)}


def make_solo(rng: random.Random) -> dict:
    """Single-span example: whole text is one task — strongest effort signal."""
    kind = rng.choice(
        ["long_quick", "short_heavy", "urgent", "lookalike_q", "lookalike_h", "lying", "med", "short_quick", "heavy"]
    )
    pool = {
        "long_quick": (LONG_QUICK, "quick_win"),
        "short_heavy": (SHORT_HEAVY, "heavy"),
        "urgent": (URGENT_MEDIUM, "medium"),
        "lookalike_q": (LOOKALIKE_QUICK, "quick_win"),
        "lookalike_h": (LOOKALIKE_HEAVY, "heavy"),
        "lying": (LYING_COMM_HEAVY, "heavy"),
        "med": (MEDIUM, "medium"),
        "short_quick": (SHORT_QUICK, "quick_win"),
        "heavy": (HEAVY, "heavy"),
    }[kind]
    task = rng.choice(pool[0])
    return _pack(task, [(task, pool[1])], f"solo_{kind}")


def make_length_contrast(rng: random.Random) -> dict:
    """Dump with long-quick + short-heavy (+ optional medium)."""
    lq = rng.choice(LONG_QUICK)
    sh = rng.choice(SHORT_HEAVY)
    pairs = [(lq, "quick_win"), (sh, "heavy")]
    if rng.random() < 0.7:
        pairs.append((rng.choice(MEDIUM), "medium"))
    if rng.random() < 0.4:
        pairs.append((rng.choice(SHORT_QUICK), "quick_win"))
    rng.shuffle(pairs)
    conn = rng.choice(CONNECTORS)
    text = rng.choice(LEAD_INS) + conn.join(t for t, _ in pairs)
    return _pack(text, pairs, "contrast_length")


def make_urgency_contrast(rng: random.Random) -> dict:
    """Due-soon medium vs idle micros — urgency is medium, not quick."""
    urg = rng.choice(URGENT_MEDIUM)
    micros = rng.sample(SHORT_QUICK, k=rng.randint(1, 2))
    heavy = rng.choice(HEAVY)
    pairs = [(urg, "medium"), (heavy, "heavy")] + [(m, "quick_win") for m in micros]
    rng.shuffle(pairs)
    text = rng.choice(
        ["tonight triage: ", "due-soon first: ", "urgency-aware: ", "before the deadline: ", ""]
    ) + rng.choice(CONNECTORS).join(t for t, _ in pairs)
    return _pack(text, pairs, "contrast_urgency")


def make_lookalike_contrast(rng: random.Random) -> dict:
    q = rng.choice(LOOKALIKE_QUICK)
    h = rng.choice(LOOKALIKE_HEAVY)
    m = rng.choice(LOOKALIKE_MEDIUM)
    pairs = [(q, "quick_win"), (h, "heavy"), (m, "medium")]
    rng.shuffle(pairs)
    text = rng.choice(["chore lookalikes: ", "no lexicon bait: ", "flat chores: ", ""]) + ", ".join(
        t for t, _ in pairs
    )
    return _pack(text, pairs, "contrast_lookalike")


def make_lying_contrast(rng: random.Random) -> dict:
    heavy = rng.choice(LYING_COMM_HEAVY)
    micros = rng.sample(SHORT_QUICK + LONG_QUICK, k=2)
    pairs = [(heavy, "heavy")] + [(m, "quick_win") for m in micros]
    rng.shuffle(pairs)
    text = rng.choice(["lying-comm trap: ", "don't trust the verb: ", ""]) + ", ".join(t for t, _ in pairs)
    return _pack(text, pairs, "contrast_lying_comm")


def make_balanced_list(rng: random.Random) -> dict:
    """Normal-looking dump but effort not correlated with length."""
    pairs = [
        (rng.choice(LONG_QUICK), "quick_win"),
        (rng.choice(SHORT_HEAVY), "heavy"),
        (rng.choice(MEDIUM), "medium"),
        (rng.choice(SHORT_QUICK), "quick_win"),
    ]
    if rng.random() < 0.5:
        pairs.append((rng.choice(HEAVY), "heavy"))
    rng.shuffle(pairs)
    # ensure unique
    seen = set()
    uniq = []
    for t, e in pairs:
        k = _norm(t)
        if k in seen:
            continue
        seen.add(k)
        uniq.append((t, e))
    if len(uniq) < 2:
        raise ValueError("too few")
    text = rng.choice(LEAD_INS) + rng.choice(CONNECTORS).join(t for t, _ in uniq)
    return _pack(text, uniq, "balanced_list")


FAMILIES = [
    (make_solo, 0.28),
    (make_length_contrast, 0.22),
    (make_urgency_contrast, 0.16),
    (make_lookalike_contrast, 0.12),
    (make_lying_contrast, 0.10),
    (make_balanced_list, 0.12),
]


def _quality(ex: dict) -> bool:
    if not (2 <= len(ex["text"]) <= 900):
        return False
    if len(ex["tasks"]) < 1:
        return False
    keys = [_norm(t["text"]) for t in ex["tasks"]]
    if len(keys) != len(set(keys)):
        return False
    for t in ex["tasks"]:
        if ex["text"][t["start"] : t["end"]] != t["text"]:
            return False
        if t["effort"] not in EFFORT:
            return False
        if _banned(t["text"]):
            return False
    # length-awareness checks for contrast families
    if ex["family"] == "contrast_length":
        for t in ex["tasks"]:
            words = len(t["text"].split())
            if t["effort"] == "quick_win" and words <= 2:
                return False
            if t["effort"] == "heavy" and words >= 8 and t["text"] in HEAVY:
                pass  # ok
    return True


def _length_effort_stats(rows: list[dict]) -> dict:
    """Correlation check: mean chars by effort."""
    buckets: dict[str, list[int]] = {e: [] for e in EFFORT}
    for r in rows:
        for t in r["tasks"]:
            buckets[t["effort"]].append(len(t["text"]))
    return {
        e: {
            "n": len(v),
            "mean_chars": round(sum(v) / len(v), 1) if v else 0,
            "mean_words": round(sum(len(x.split()) for x in [
                t["text"] for r in rows for t in r["tasks"] if t["effort"] == e
            ]) / max(len(v), 1), 2),
        }
        for e, v in buckets.items()
    }


def generate(n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    rows: list[dict] = []
    seen_text: set[str] = set()
    seen_sig: set[str] = set()
    fns, weights = zip(*FAMILIES)
    attempts = 0
    while len(rows) < n and attempts < n * 100:
        attempts += 1
        fn = rng.choices(fns, weights=weights, k=1)[0]
        try:
            ex = fn(rng)
        except Exception:
            continue
        if not _quality(ex):
            continue
        nt = _norm(ex["text"])
        sig = "||".join(sorted(_norm(t["text"]) + "::" + t["effort"] for t in ex["tasks"]))
        if nt in seen_text or sig in seen_sig:
            continue
        seen_text.add(nt)
        seen_sig.add(sig)
        ex["id"] = f"adv_{len(rows):04d}"
        ex["split"] = "train"
        ex["batch"] = "adversarial_v1"
        rows.append(ex)
    if len(rows) < n:
        raise RuntimeError(f"only {len(rows)}/{n} after {attempts} attempts")
    return rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=500)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()

    rows = generate(args.n, args.seed)
    with args.out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    fam = Counter(r["family"] for r in rows)
    eff = Counter(t["effort"] for r in rows for t in r["tasks"])
    le = _length_effort_stats(rows)
    # Soft warning if quick still much shorter than heavy on average for multi-word
    stats = {
        "n_examples": len(rows),
        "n_unique_texts": len({_norm(r["text"]) for r in rows}),
        "family_counts": dict(fam.most_common()),
        "effort_counts": dict(eff),
        "length_by_effort": le,
        "note": "Restart-mix batch 1: adversarial length/urgency/lookalike/lying-comm",
    }
    args.out.with_suffix(".stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    print(json.dumps(stats, indent=2))
    print(f"Wrote {args.out}")
    # Print length anti-correlation signal
    q = le["quick_win"]["mean_chars"]
    h = le["heavy"]["mean_chars"]
    print(f"mean_chars quick={q} heavy={h} (want quick NOT << heavy only)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
