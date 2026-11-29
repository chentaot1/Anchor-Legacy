#!/usr/bin/env python3
"""Generate extremely diverse synthetic Anchor multitask data (dump spans + effort).

Each example:
  - text: messy brain dump
  - tasks: [{text, start, end, effort}] with char offsets into `text`
  - bio: token-level B-TASK/I-TASK/O (whitespace tokens)
  - family: template family id (for diversity / held-out-by-family)

Usage:
  python tools/data/build_multitask_synthetic_v1.py --n 500 --seed 42
"""

from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path

OUT = Path(__file__).resolve().parent / "anchor_multitask_synthetic_v1.jsonl"

EFFORT = ("quick_win", "medium", "heavy")

# --- Lexicons (wide coverage) -------------------------------------------------

QUICK_TASKS = [
    "text mom the landing time",
    "RSVP to the roommate party",
    "confirm the dentist slot",
    "stamp the form on the fridge",
    "hang the wet towel",
    "flip the porch light off",
    "toss the junk mail",
    "tap the doorbell reset",
    "zip the hoodie",
    "untie one shoe",
    "plug in the laptop",
    "close the fridge",
    "put the cup in the sink",
    "like the Canvas announcement",
    "renew the library hold",
    "cancel the unused Canva trial",
    "mute the noisy Slack channel",
    "pay the five-dollar print balance",
    "star the important email thread",
    "water the basil",
    "water the succulents",
    "feed the sourdough",
    "floss",
    "lock the bike",
    "tip the barista",
    "charge the camera battery",
    "upload the transcript PDF",
    "text Pat the gate code",
    "refill the metro card",
    "pick up Rx",
]

MEDIUM_TASKS = [
    "draft the methods section",
    "annotate two papers for journal club",
    "build slides for Friday talk",
    "skim tonight's reading PDF headers",
    "schedule the advisor meeting",
    "return the hard drive to IT",
    "export the Ableton stems for verse 2",
    "practice the SQL take-home",
    "tailor the cover letter for NovaLab",
    "book the DMV road test",
    "print the W-9 for the freelancing gig",
    "stretch for PT for ten minutes",
    "drop off the dry cleaning",
    "schedule the furnace tune-up",
    "renew car insurance",
    "schedule the oil change",
    "return the library book",
    "file the travel reimbursement",
    "update the lab wiki homepage",
    "mail Nana her care package",
    "open the FAFSA tab",
    "pick up Dexter from daycare",
    "swing by the pharmacy for the cream",
    "send Grandma the birthday photo",
    "defrost the chicken",
    "book the optometrist",
    "update the resume",
    "export weekend photos",
    "upload photos to Drive",
    "patch the citation errors",
]

HEAVY_TASKS = [
    "draft the NSF grant proposal outline",
    "write the thesis methods chapter",
    "rewrite the lit review from scratch",
    "rebuild the entire data pipeline for the demo",
    "assemble the IKEA desk from the box",
    "organize three years of tax PDFs for the CPA",
    "rewrite the personal statement for grad apps",
    "email the board a forty-page compliance memo",
    "reply-all with the full Q3 OKR packet annotated",
    "call vendors for kitchen remodel quotes and compare bids",
    "rewrite the methods appendix from scratch",
    "block a ninety-minute deep-work window for the lit review",
    "assemble the annual budget spreadsheet from twelve CSVs",
    "document the trial and error notes from lab",
    "sign the terms and conditions for the coworking desk",
    "finish the research and development Capstone writeup",
    "prep the forty-page chart audit spreadsheet",
    "draft the quality-improvement grant abstract",
    "catalog every cable in the drawer by length",
    "inventory the pantry jars for duplicates",
    "reorganize the spice rack by cuisine family",
    "sort recycling into the correct bins downstairs",
    "rebuild the backyard fence panels this weekend",
    "organize basement storage bins before the move",
    "write the entire literature synthesis for chapter two",
    "prepare the conference travel spreadsheet with hotels",
    "message the channel a status writeup of sprint goals",
    "finish problem set four due tomorrow morning",
    "rewrite the thesis discussion section from scratch",
    "ship the full hotfix and regression suite",
]

NAMES = ["Sam", "Jordan", "Priya", "Maya", "Alex", "Pat", "Nana", "Grandma", "Dexter"]
PLACES = ["lobby", "daycare", "pharmacy", "Target", "Best Buy", "office", "lab", "library"]

LEAD_INS = [
    "",
    "ugh ",
    "brain is foggy — ",
    "brain mush — ",
    "brain soup = ",
    "before I forget ",
    "ok post-shift spiral: ",
    "creative brain mush: ",
    "aaaa I keep thinking about how I should finally ",
    "can't stop refreshing LinkedIn lol I should ",
    "why is everything due Monday??? like ",
    "tonight: ",
    "so yesterday was a lot, anyway I still need to ",
]

CONNECTORS = [
    (", ", "comma"),
    ("; ", "semicolon"),
    (" / ", "slash"),
    (" — ", "emdash"),
    (" and ", "and"),
    (" and also ", "and_also"),
    (" and somehow ", "and_somehow"),
    (" plus ", "plus"),
    (" then ", "then"),
    (" also ", "also"),
    (" after that ", "after_that"),
    (" oh and ", "oh_and"),
    (" as well as ", "as_well_as"),
    (" not to mention ", "not_to_mention"),
    (" on top of that ", "on_top_of_that"),
    (" meanwhile ", "meanwhile"),
    (" afterwards ", "afterwards"),
    (" btw ", "btw"),
    (" speaking of which ", "speaking_of_which"),
    (" while I'm at it ", "while_im_at_it"),
    (" come to think of it ", "come_to_think_of_it"),
    (" in addition ", "in_addition"),
    (" real quick though ", "real_quick_though"),
    (" & ", "ampersand"),
]

TYPO_SUBS = [
    (r"\band\b", "adn"),
    (r"\bthe\b", "teh"),
    (r"\bparking\b", "parkng"),
    (r"\bappointment\b", "appointmnt"),
]


def _norm_key(t: str) -> str:
    return re.sub(r"\s+", " ", t.lower().replace("the ", "")).strip()


def _pick_task(rng: random.Random, effort: str, used: set[str] | None = None) -> str:
    pool = {"quick_win": QUICK_TASKS, "medium": MEDIUM_TASKS, "heavy": HEAVY_TASKS}[effort]
    candidates = list(pool)
    rng.shuffle(candidates)
    for base in candidates:
        t = base
        if rng.random() < 0.15:
            t = t.replace("the ", "")
        if rng.random() < 0.1 and " " in t:
            t = t[0].upper() + t[1:]
        key = _norm_key(t)
        if used is not None and key in used:
            continue
        if used is not None:
            used.add(key)
        return t
    # Exhausted unique pool — allow reuse of a fresh base without jitter collide
    t = rng.choice(pool)
    if used is not None:
        used.add(_norm_key(t))
    return t


def _bio_for(text: str, spans: list[tuple[int, int]]) -> list[dict]:
    """Whitespace-token BIO aligned to char spans."""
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


def _locate(text: str, task: str) -> tuple[int, int]:
    idx = text.find(task)
    if idx < 0:
        # case-insensitive fallback
        m = re.search(re.escape(task), text, flags=re.I)
        if not m:
            raise ValueError(f"task not found in text: {task!r}")
        return m.start(), m.end()
    return idx, idx + len(task)


def make_list_dump(rng: random.Random) -> dict:
    """Classic comma/slash/and list with optional lead-in."""
    n = rng.randint(2, 5)
    efforts = [rng.choice(EFFORT) for _ in range(n)]
    # Ensure mix often
    if n >= 3 and len(set(efforts)) == 1:
        efforts[1] = rng.choice([e for e in EFFORT if e != efforts[0]])
    used: set[str] = set()
    tasks = [_pick_task(rng, e, used) for e in efforts]
    conn, family_conn = rng.choice(CONNECTORS)
    lead = rng.choice(LEAD_INS)
    body = conn.join(tasks)
    text = lead + body
    spans = []
    out_tasks = []
    for task, effort in zip(tasks, efforts):
        s, e = _locate(text, task)
        spans.append((s, e))
        out_tasks.append({"text": text[s:e], "start": s, "end": e, "effort": effort})
    return {
        "family": f"list_{family_conn}",
        "text": text,
        "tasks": out_tasks,
        "bio": _bio_for(text, spans),
    }


def make_runon_temporal(rng: random.Random) -> dict:
    n = rng.randint(3, 5)
    efforts = [rng.choice(EFFORT) for _ in range(n)]
    used: set[str] = set()
    tasks = [_pick_task(rng, e, used) for e in efforts]
    glue = [
        " after that ",
        " if there's time ",
        " and somehow ",
        " oh and ",
        " then ",
    ]
    text = "before I forget I have to " + tasks[0]
    for i in range(1, n):
        text += rng.choice(glue) + tasks[i]
    spans = []
    out_tasks = []
    for task, effort in zip(tasks, efforts):
        s, e = _locate(text, task)
        spans.append((s, e))
        out_tasks.append({"text": text[s:e], "start": s, "end": e, "effort": effort})
    return {"family": "runon_temporal", "text": text, "tasks": out_tasks, "bio": _bio_for(text, spans)}


def make_negation(rng: random.Random) -> dict:
    bad = rng.choice(
        [
            "don't rewrite the whole thesis intro",
            "don't buy another notebook",
            "do not open Instagram right now",
            "don't doomscroll the news",
        ]
    )
    used: set[str] = set()
    good = [
        (_pick_task(rng, "quick_win", used), "quick_win"),
        (_pick_task(rng, "medium", used), "medium"),
    ]
    rng.shuffle(good)
    text = f"{bad}, just {good[0][0]}, {bad if rng.random() < 0.3 else 'and'} {good[1][0]}"
    # Only positive tasks labeled
    spans = []
    out_tasks = []
    for task, effort in good:
        s, e = _locate(text, task)
        spans.append((s, e))
        out_tasks.append({"text": text[s:e], "start": s, "end": e, "effort": effort})
    return {"family": "negation", "text": text, "tasks": out_tasks, "bio": _bio_for(text, spans)}


def make_narrative(rng: random.Random) -> dict:
    story = rng.choice(
        [
            "so yesterday my advisor went on this whole tangent about funding, which was exhausting, anyway I still need to ",
            "apartment is a disastersss — ",
            "ok post-shift spiral: ",
            "can't stop refreshing LinkedIn lol I should ",
        ]
    )
    used: set[str] = set()
    tasks_e = [
        (_pick_task(rng, "medium", used), "medium"),
        (_pick_task(rng, "quick_win", used), "quick_win"),
        (_pick_task(rng, "heavy", used), "heavy"),
    ]
    rng.shuffle(tasks_e)
    body = ", ".join(t for t, _ in tasks_e[:3])
    text = story + body
    spans = []
    out_tasks = []
    for task, effort in tasks_e[:3]:
        s, e = _locate(text, task)
        spans.append((s, e))
        out_tasks.append({"text": text[s:e], "start": s, "end": e, "effort": effort})
    return {"family": "narrative", "text": text, "tasks": out_tasks, "bio": _bio_for(text, spans)}


def make_paren_aside(rng: random.Random) -> dict:
    aside = rng.choice(
        [
            "(and I know I said this yesterday about being overwhelmed)",
            "(HR changed it again)",
            "(therapist said 10 min)",
            "(don't judge me)",
        ]
    )
    used: set[str] = set()
    e3 = rng.choice(EFFORT)
    tasks_e = [
        (_pick_task(rng, "medium", used), "medium"),
        (_pick_task(rng, "quick_win", used), "quick_win"),
        (_pick_task(rng, e3, used), e3),
    ]
    text = f"ugh {aside} {tasks_e[0][0]}, {tasks_e[1][0]}, {tasks_e[2][0]}"
    spans = []
    out_tasks = []
    for task, effort in tasks_e:
        s, e = _locate(text, task)
        spans.append((s, e))
        out_tasks.append({"text": text[s:e], "start": s, "end": e, "effort": effort})
    return {"family": "parenthetical", "text": text, "tasks": out_tasks, "bio": _bio_for(text, spans)}


def make_multi_intent(rng: random.Random) -> dict:
    a_effort = rng.choice(("quick_win", "medium"))
    b_effort = rng.choice(("medium", "heavy", "quick_win"))
    used: set[str] = set()
    a = _pick_task(rng, a_effort, used)
    b = _pick_task(rng, b_effort, used)
    kind = rng.choice(
        ["on_the_way_to", "while_heading", "before_returning", "when_you_pass", "grab_while_heading"]
    )
    if kind == "grab_while_heading":
        item = rng.choice(["oat milk", "dry ice", "cat litter", "HDMI cable", "poster tube"])
        text = f"grab {item} while heading over to {b}"
        m = re.search(rf"grab {re.escape(item)}", text)
        assert m
        spans = [(m.start(), m.end())]
        out_tasks = [
            {"text": m.group(0), "start": m.start(), "end": m.end(), "effort": "quick_win"}
        ]
        s, e = _locate(text, b)
        spans.append((s, e))
        out_tasks.append({"text": text[s:e], "start": s, "end": e, "effort": b_effort})
        return {
            "family": f"multi_intent_{kind}",
            "text": text,
            "tasks": out_tasks,
            "bio": _bio_for(text, spans),
        }
    if kind == "before_returning":
        name = rng.choice(NAMES)
        span2 = f"returning the power bank to {name}"
        text = f"{a} before {span2}"
        s1, e1 = _locate(text, a)
        s2, e2 = _locate(text, span2)
        spans = [(s1, e1), (s2, e2)]
        out_tasks = [
            {"text": text[s1:e1], "start": s1, "end": e1, "effort": a_effort},
            {"text": text[s2:e2], "start": s2, "end": e2, "effort": "medium"},
        ]
        return {
            "family": f"multi_intent_{kind}",
            "text": text,
            "tasks": out_tasks,
            "bio": _bio_for(text, spans),
        }
    templates = {
        "on_the_way_to": f"{a} on the way to {b}",
        "while_heading": f"{a} while heading over to {b}",
        "when_you_pass": f"{a} when you pass the corner store on the way to {b}",
    }
    text = templates[kind]
    s1, e1 = _locate(text, a)
    s2, e2 = _locate(text, b)
    spans = [(s1, e1), (s2, e2)]
    out_tasks = [
        {"text": text[s1:e1], "start": s1, "end": e1, "effort": a_effort},
        {"text": text[s2:e2], "start": s2, "end": e2, "effort": b_effort},
    ]
    return {
        "family": f"multi_intent_{kind}",
        "text": text,
        "tasks": out_tasks,
        "bio": _bio_for(text, spans),
    }


def make_numbered_amp(rng: random.Random) -> dict:
    used: set[str] = set()
    e4 = rng.choice(EFFORT)
    tasks_e = [
        (_pick_task(rng, "quick_win", used), "quick_win"),
        (_pick_task(rng, "medium", used), "medium"),
        (_pick_task(rng, "quick_win", used), "quick_win"),
        (_pick_task(rng, e4, used), e4),
    ]
    text = (
        f"tonight: {tasks_e[0][0]} & {tasks_e[1][0]} & "
        f"1) {tasks_e[2][0]} 2) {tasks_e[3][0]}"
    )
    spans = []
    out_tasks = []
    for task, effort in tasks_e:
        s, e = _locate(text, task)
        spans.append((s, e))
        out_tasks.append({"text": text[s:e], "start": s, "end": e, "effort": effort})
    return {"family": "amp_numbered", "text": text, "tasks": out_tasks, "bio": _bio_for(text, spans)}


def make_typo_esl(rng: random.Random) -> dict:
    used: set[str] = set()
    tasks_e = [
        (_pick_task(rng, "medium", used), "medium"),
        (_pick_task(rng, "quick_win", used), "quick_win"),
        (_pick_task(rng, "medium", used), "medium"),
        (_pick_task(rng, "quick_win", used), "quick_win"),
    ]
    text = (
        f"i need {tasks_e[0][0]} real quick though {tasks_e[1][0]} "
        f"adn {tasks_e[2][0]} in addition {tasks_e[3][0]}"
    )
    spans = []
    out_tasks = []
    for task, effort in tasks_e:
        s, e = _locate(text, task)
        spans.append((s, e))
        out_tasks.append({"text": text[s:e], "start": s, "end": e, "effort": effort})
    return {"family": "typo_esl", "text": text, "tasks": out_tasks, "bio": _bio_for(text, spans)}


def make_compound_protect(rng: random.Random) -> dict:
    compounds = [
        ("document the trial and error notes from lab", "heavy"),
        ("sign the terms and conditions for the coworking desk", "medium"),
        ("jot pros and cons of switching ISPs", "medium"),
        ("finish the research and development Capstone writeup", "heavy"),
        ("rename the repo also known as legacy-monolith", "medium"),
    ]
    c1 = rng.choice(compounds)
    c2 = (_pick_task(rng, "quick_win"), "quick_win")
    text = f"need to {c1[0]}, {c2[0]}"
    spans = []
    out_tasks = []
    for task, effort in (c1, c2):
        s, e = _locate(text, task)
        spans.append((s, e))
        out_tasks.append({"text": text[s:e], "start": s, "end": e, "effort": effort})
    return {"family": "protected_compound", "text": text, "tasks": out_tasks, "bio": _bio_for(text, spans)}


def make_urgent_mix(rng: random.Random) -> dict:
    urgent = rng.choice(
        [
            ("skim 8 pages for tomorrow's quiz (due 9am)", "quick_win"),
            ("finish problem set 4 due 8am tomorrow", "medium"),
            ("submit the IRB revision due tonight", "medium"),
            ("email the TA about the extension due tomorrow", "quick_win"),
        ]
    )
    used: set[str] = set()
    used.add(_norm_key(urgent[0]))
    other = [
        (_pick_task(rng, "heavy", used), "heavy"),
        (_pick_task(rng, "quick_win", used), "quick_win"),
    ]
    text = f"{other[0][0]}, {urgent[0]}, {other[1][0]}"
    items = [other[0], urgent, other[1]]
    spans = []
    out_tasks = []
    for task, effort in items:
        s, e = _locate(text, task)
        spans.append((s, e))
        # Mark urgent examples with effort but keep schema; optional flag
        out_tasks.append(
            {
                "text": text[s:e],
                "start": s,
                "end": e,
                "effort": effort,
                "urgent": task == urgent[0],
            }
        )
    return {"family": "urgent_mix", "text": text, "tasks": out_tasks, "bio": _bio_for(text, spans)}


def make_lying_comm(rng: random.Random) -> dict:
    heavy_comm = rng.choice(
        [
            ("Email everyone the full project update covering risks blockers and next steps", "heavy"),
            ("Message the whole channel a status writeup of sprint goals and risks", "heavy"),
            ("Call vendors for kitchen remodel quotes and compare three sealed bids", "heavy"),
            ("Reply-all with the full Q3 OKR packet annotated", "heavy"),
        ]
    )
    micro = (_pick_task(rng, "quick_win"), "quick_win")
    text = f"{heavy_comm[0]}, {micro[0]}"
    spans = []
    out_tasks = []
    for task, effort in (heavy_comm, micro):
        s, e = _locate(text, task)
        spans.append((s, e))
        out_tasks.append({"text": text[s:e], "start": s, "end": e, "effort": effort})
    return {"family": "lying_comm_verb", "text": text, "tasks": out_tasks, "bio": _bio_for(text, spans)}


FAMILIES = [
    (make_list_dump, 0.28),
    (make_runon_temporal, 0.12),
    (make_negation, 0.08),
    (make_narrative, 0.10),
    (make_paren_aside, 0.06),
    (make_multi_intent, 0.12),
    (make_numbered_amp, 0.06),
    (make_typo_esl, 0.06),
    (make_compound_protect, 0.05),
    (make_urgent_mix, 0.04),
    (make_lying_comm, 0.03),
]


def _choose_family(rng: random.Random):
    fns, weights = zip(*FAMILIES)
    return rng.choices(fns, weights=weights, k=1)[0]


def generate_one(rng: random.Random, idx: int) -> dict:
    for _ in range(20):
        try:
            fn = _choose_family(rng)
            ex = fn(rng)
            # validate offsets
            for t in ex["tasks"]:
                assert ex["text"][t["start"] : t["end"]] == t["text"], (ex["text"], t)
            ex["id"] = f"syn_{idx:04d}"
            ex["split"] = "train"
            return ex
        except Exception:
            continue
    # ultra-safe fallback
    text = "renew the library hold, draft the methods section"
    tasks = [
        {"text": "renew the library hold", "start": 0, "end": 21, "effort": "quick_win"},
        {"text": "draft the methods section", "start": 23, "end": 48, "effort": "medium"},
    ]
    spans = [(t["start"], t["end"]) for t in tasks]
    return {
        "id": f"syn_{idx:04d}",
        "split": "train",
        "family": "fallback",
        "text": text,
        "tasks": tasks,
        "bio": _bio_for(text, spans),
    }


def stats(rows: list[dict]) -> dict:
    families: dict[str, int] = {}
    efforts: dict[str, int] = {}
    n_tasks = []
    for r in rows:
        fam = r["family"].split("_")[0]
        families[r["family"]] = families.get(r["family"], 0) + 1
        n_tasks.append(len(r["tasks"]))
        for t in r["tasks"]:
            efforts[t["effort"]] = efforts.get(t["effort"], 0) + 1
    return {
        "n_examples": len(rows),
        "n_unique_families": len(families),
        "family_counts": dict(sorted(families.items(), key=lambda x: -x[1])),
        "effort_counts": efforts,
        "tasks_per_example": {
            "min": min(n_tasks),
            "max": max(n_tasks),
            "mean": round(sum(n_tasks) / len(n_tasks), 2),
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=500)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    rows = [generate_one(rng, i) for i in range(args.n)]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    s = stats(rows)
    meta = args.out.with_suffix(".stats.json")
    meta.write_text(json.dumps(s, indent=2), encoding="utf-8")
    print(json.dumps(s, indent=2))
    print(f"Wrote {args.out} ({args.n} lines)")
    print(f"Wrote {meta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
