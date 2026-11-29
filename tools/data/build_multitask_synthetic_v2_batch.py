#!/usr/bin/env python3
"""Generate a high-quality unique batch of Anchor multitask dumps.

Uses curated full task phrases (not free verb×object) so labels stay sensible.
Dedups vs an existing JSONL; soft-caps phrase reuse in the new batch.

Usage:
  python tools/data/build_multitask_synthetic_v2_batch.py --n 500 --seed 99 \\
    --exclude-from tools/data/anchor_multitask_synthetic_v1.jsonl \\
    --append-to tools/data/anchor_multitask_synthetic_v1.jsonl
"""

from __future__ import annotations

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT_BATCH = ROOT / "anchor_multitask_synthetic_v4_batch.jsonl"
EFFORT = ("quick_win", "medium", "heavy")

# Curated phrases only — grammatical, effort-faithful ---------------------------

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
    "lock the bike",
    "tip the barista",
    "charge the camera battery",
    "upload the transcript PDF",
    "text Pat the gate code",
    "refill the metro card",
    "pick up Rx",
    "send a one-line yes to the TA",
    "approve the calendar invite",
    "forward the syllabus PDF",
    "reset the LMS password",
    "mark attendance in the app",
    "screenshot the receipt into Notes",
    "add the Zoom link to calendar",
    "update phone number in the portal",
    "mute the noisy Discord channel",
    "feed the parking meter",
    "turn on the humidifier",
    "text Riley that I'm downstairs",
    "star the advisor email",
    "unsubscribe from one mailing list",
    "save the shared doc once",
    "thumbs-up the group chat poll",
    "pin the exam date in Messages",
    "toggle on email vacation reply",
    "tap renew on the library hold email",
    "send 'got it' to the project lead",
    "download the permission slip PDF",
    "click submit on the already-filled form",
    "confirm tutoring slot by SMS",
    "rename one file before upload",
    "copy the due date into Notes",
    "like and bookmark the Canvas post",
    "put the charger by the door",
    "set a 10-minute timer",
    "close the 40 open tabs",
    "wipe the kitchen counter once",
    "take out the bathroom trash",
    "fill the water bottle",
    "pack the laptop sleeve",
    "put shoes by the door",
    "text Kai the room number",
    "air out the lunchbox",
    "charge the phone before leaving",
    "silence the morning alarms except one",
    "move the wet clothes to the dryer",
    "write 'keys' on a sticky note",
    "text Noor the lobby code",
    "heart the Canvas announcement",
    "clear the dryer lint trap",
    "put the vitamin bottle by the sink",
    "lock the shared Google Doc",
    "snooze the dentist reminder once",
    "forward the parking map to Luis",
    "check the laundry cycle status",
    "plug in the switch controller",
    "stash the umbrella by the door",
    "reply 'on my way' to the group chat",
    "open and save the shared budget once",
    "tap accept on the calendar hold",
    "put the ice pack back in the freezer",
    "text Ava the building entrance code",
    "star the housing portal message",
    "pay the $2 library fine online",
    "mute the group chat until morning",
    "put the return label on the box",
    "confirm the carpool pickup time",
    "save the boarding pass to Wallet",
    "toss the empty Amazon box",
    "plug in the night light",
    "set out clothes for tomorrow",
    "text Casey 'running 5 late'",
    "bookmark the office hours Zoom",
    "clear the phone notifications once",
    "sign the package slip on the door",
    "refill the soap dispenser",
    "put the permission slip in the backpack",
    "heart the club Discord announcement",
    "close the garage reminder on the fridge",
    "tap done on the shared chore list",
    "send the tracking number to Maya",
    "charge the earbuds case",
    "wipe the phone screen",
    "put the reusable bags by the keys",
    "check the weather and grab a jacket",
    "text Jordan the Zoom passcode",
    "star the Canvas grade announcement",
    "pay the laundry machine with the app",
    "mute LinkedIn notifications for today",
    "put the wet umbrella in the tub",
    "confirm the pizza order ETA",
    "save the parking receipt photo",
    "toss the expired yogurt",
    "plug in the desk lamp",
    "set a reminder for meds at 9",
    "text Priya 'got the file'",
    "bookmark the career fair map",
    "clear the download folder junk",
    "sign for the LabCorp package",
    "refill the Brita pitcher",
    "put the spare badge in the wallet",
    "heart the TA's clarification post",
    "close the oven reminder sticky",
    "tap submit on the poll already open",
    "send Luis the Wi-Fi password",
    "charge the portable battery",
    "wipe the laptop keyboard",
    "put the helmet by the door",
    "check the bus arrival once",
    "archive the old Slack DM",
    "unpin the outdated Canvas module",
    "like the roommate chore reminder",
    "forward the syllabus PDF to myself",
    "snooze the calendar ping once",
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
    "write peer review comments for one draft",
    "prep talking points for office hours",
    "clean up figure captions for the lab report",
    "sketch a one-page group project outline",
    "finish tonight's problem set section 2",
    "submit the housing application",
    "email housing about the broken lock",
    "book a flu shot appointment online",
    "upload the signed waiver",
    "buy a lab coat before Wednesday",
    "fill out the internship timesheet",
    "order the missing pipette tips",
    "reserve a study room for Thursday",
    "wash and fold one laundry load",
    "meal-prep lunches for two days",
    "review lecture slides for quiz 3",
    "reply to the landlord about the leak",
    "set up direct deposit in payroll",
    "transfer notes from the whiteboard photo",
    "edit the club flyer for Friday",
    "practice the 3-minute demo script",
    "call the clinic to move the appointment",
    "assemble the binder for advising",
    "scan and upload the W-2",
    "update the shared grocery list",
    "install the lab VPN client",
    "backup photos from the camera card",
    "rewrite the email to the PI more clearly",
    "map bus routes for Saturday's interview",
    "pack the overnight bag for the conference",
    "grade three short quiz responses",
    "summarize yesterday's meeting in a paragraph",
    "replace the furnace filter",
    "price-compare two textbooks online",
    "schedule a haircut before family weekend",
    "drop off donations at Goodwill",
    "organize the desk drawer into trays",
    "order contact lens solution online",
    "update the shared calendar with midterms",
    "print two copies of the poster proof",
    "wash the gym clothes before Thursday",
    "book a campus counseling intake",
    "draft feedback on the teammate's PR",
    "measure the window for curtains",
    "return the Amazon package to the locker",
    "set up two-factor on the bank account",
    "review the lease renewal FAQ",
    "pack snacks for the long lab day",
    "fix the bike tire before class",
    "email the TA clarifying Q3 on the homework",
    "sync lecture recordings to the tablet",
    "clear the fridge of week-old leftovers",
    "schedule the annual physical",
    "label cables behind the TV",
    "write thank-you notes to two interviewers",
    "test the smoke detector batteries",
    "draft the weekly lab notebook entry",
    "book a campus dental cleaning",
    "update LinkedIn with the internship",
    "fold and put away two loads of laundry",
    "prep slides for the 5-minute stand-up",
    "email the registrar about the hold",
    "assemble the poster tube for the fair",
    "review flashcards for anatomy quiz",
    "schedule the vet visit for the cat",
    "cook a simple dinner and portion leftovers",
    "fix the bike chain before the commute",
    "write the discussion post for seminar",
    "pick up the framed print from CVS",
    "organize PDFs into the course folders",
    "call insurance about the claim status",
    "print name tags for the club event",
    "update the roommate Venmo split",
    "skim the new syllabus addendum",
    "drop off the spare key with the neighbor",
    "edit the personal statement opening paragraph",
    "reserve a carshare for Saturday errands",
    "pack the gym bag for tomorrow morning",
    "reconcile the club Square receipts",
    "set up the new student ID pickup time",
    "water all the plants and empty the tray",
    "reply to three unread advisor threads",
    "install updates on the work laptop",
    "map the walking route to the interview building",
    "bake and pack cookies for the potluck",
    "draft the weekly status blurb for standup",
    "book a campus optometry follow-up",
    "update the resume bullet for the internship",
    "fold laundry and restock the dresser",
    "prep talking points for the TA meeting",
    "email IT about the VPN timeout",
    "assemble the binder tabs for advising",
    "review Anki cards for Spanish quiz",
    "schedule the dog boarding for conference week",
    "cook rice and portion lunches for three days",
    "oil the bike chain before the rain",
    "write the discussion reply for seminar",
    "pick up the passport photos downtown",
    "organize Desktop into course folders",
    "call the clinic about the lab results",
    "print the sign-in sheet for the workshop",
    "update the shared rent Venmo note",
    "skim the new grading rubric PDF",
    "drop off the spare charger with Alex",
    "edit the cover letter opening for NovaLab",
    "reserve a library carrel for Sunday",
    "pack the interview outfit and shoes",
    "reconcile the club cash box receipts",
    "set up the new Duo prompt on the phone",
    "water the herbs and wipe the tray",
    "reply to two unread housing emails",
    "install the printer driver on the laptop",
    "map the parking garage for Monday's interview",
    "prep a fruit tray for the potluck",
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
    "complete the IRB packet with all appendices",
    "reconcile twelve months of bank statements for the lease",
    "rebuild the portfolio site with rewritten case studies",
    "deep-clean the room for move-out with the full checklist",
    "draft the conference paper introduction and related work",
    "migrate the lab wiki to the new Notion space",
    "label and file a year of medical EOBs",
    "plan the week of meals and shop for everything",
    "rewire the home office cable chaos under the desk",
    "study for the comprehensive exam with a full outline",
    "produce the 20-minute recorded lecture with slides",
    "negotiate and rewrite the roommate chore charter",
    "build the end-to-end demo for the industry visit",
    "transcribe and code two hours of interview audio",
    "pack the apartment for the move into labeled bins",
    "write the teaching statement for the faculty packet",
    "debug the flaky CI until green on main",
    "prepare taxes with receipts sorted by category",
    "outline and draft the honors thesis chapter one",
    "reorganize the entire digital photo library by year",
    "build the full data cleaning notebook for the class project",
    "paint the bedroom after moving furniture",
    "assemble the annual performance self-review packet",
    "design and print the research poster for the symposium",
    "rewrite the scholarship essay from the old draft",
    "catalog lab samples and update the freezer inventory",
    "plan and book the multi-city conference itinerary",
    "deep-clean the kitchen including the oven and fridge",
    "produce the club budget proposal for next semester",
    "train the new volunteer on the full front-desk checklist",
    "migrate bookmarks passwords and autofill to the new laptop",
    "write the methods and results for the pilot study",
    "rebuild the literature matrix for twenty papers",
    "draft the full NSF broader-impacts section",
    "clean and reorganize the entire closet by season",
    "produce the 30-minute workshop deck with speaker notes",
    "file a year of receipts into labeled tax folders",
    "rewrite the Capstone related-work chapter completely",
    "set up the home lab bench with calibrated equipment",
    "plan the wedding weekend logistics spreadsheet",
    "migrate the class dataset into a documented repo",
    "deep-clean the bathroom including grout and fans",
    "write and revise the diversity statement for applications",
    "assemble IKEA shelves and load them with textbooks",
    "complete the ethics module plus the reflection essay",
    "debug and document the sensor calibration pipeline",
    "prepare the three-course dinner for guests",
    "reorganize the Google Drive shared with the lab",
    "study organic chemistry mechanisms for six hours",
    "record and edit the podcast episode with show notes",
    "pack and ship the research samples with dry ice",
    "rebuild the citation database for the thesis",
    "draft the full methods section for the pilot paper",
    "clean and reorganize the garage shelving",
    "produce the 45-minute guest lecture with demos",
    "file two years of medical bills into folders",
    "rewrite the Capstone evaluation chapter completely",
    "set up the new workstation with dual monitors",
    "plan the family reunion logistics spreadsheet",
    "migrate the survey responses into a clean CSV",
    "deep-clean the car including the trunk",
    "write and revise the research statement for apps",
    "assemble the standing desk and cable-manage it",
    "complete the CITI training plus the quiz modules",
    "debug and document the data ingestion pipeline",
    "prepare the holiday dinner for eight people",
    "reorganize the lab Slack channels and pins",
    "study linear algebra proofs for the midterm",
    "record and edit the demo video with captions",
    "pack and mail the conference poster tube",
]

# Safe surface variants: only name/time/place slots on templates with {x}
QUICK_SLOTS = [
    "text {name} that I'm downstairs",
    "text {name} the gate code",
    "send {name} a one-line schedule confirm",
    "tip {name} before leaving",
    "text {name} the room number",
    "star the email from {name}",
    "send {name} the tracking number",
    "reply 'on my way' to {name}",
]
MED_SLOTS = [
    "pick up {name} from daycare",
    "mail {name} the care package",
    "send {name} the birthday photo",
    "return the power bank to {name}",
    "book the {place} appointment",
    "drop off the dry cleaning near {place}",
    "meet {name} at {place} for 20 minutes",
    "email {name} about the extension",
    "drop off donations near {place}",
    "schedule a checkup at {place}",
    "return the library book for {name}",
    "print the poster proof at {place}",
]
HEAVY_SLOTS = [
    "email {name} the full project update with risks and next steps",
    "walk {name} through the forty-page compliance memo",
    "co-write the grant outline with {name} this weekend",
    "help {name} pack the apartment into labeled bins",
]

NAMES = ["Sam", "Jordan", "Priya", "Maya", "Alex", "Pat", "Nana", "Riley", "Casey", "Noor", "Luis", "Kai", "Ava"]
PLACES = ["the lobby", "daycare", "the pharmacy", "Target", "Best Buy", "the lab", "the library", "campus health"]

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
    "quick dump while the kettle boils: ",
    "ADHD tax for today — ",
    "half-asleep notes: ",
    "from the parking lot: ",
    "voice memo to self: ",
    "okay capture mode: ",
    "between classes dump: ",
    "Sunday reset list — ",
    "executive dysfunction log: ",
    "things clawing at my brain: ",
    "do not lose this list: ",
    "post-coffee clarity: ",
    "while waiting for the bus: ",
    "inbox zero fantasy: ",
    "tiny steps only today: ",
    "final brain dump before sleep: ",
    "parking-lot panic list: ",
    "honest capacity check — only: ",
    "after the meeting residue: ",
    "don't forget these five: ",
    "coffee shop capture: ",
    "Sunday night triage: ",
    "one tab at a time: ",
]
CONNECTORS = [
    (", ", "comma"), ("; ", "semicolon"), (" / ", "slash"), (" — ", "emdash"),
    (" and ", "and"), (" and also ", "and_also"), (" and somehow ", "and_somehow"),
    (" plus ", "plus"), (" then ", "then"), (" also ", "also"),
    (" after that ", "after_that"), (" oh and ", "oh_and"),
    (" as well as ", "as_well_as"), (" not to mention ", "not_to_mention"),
    (" on top of that ", "on_top_of_that"), (" meanwhile ", "meanwhile"),
    (" afterwards ", "afterwards"), (" btw ", "btw"),
    (" speaking of which ", "speaking_of_which"), (" while I'm at it ", "while_im_at_it"),
    (" come to think of it ", "come_to_think_of_it"), (" in addition ", "in_addition"),
    (" real quick though ", "real_quick_though"), (" & ", "ampersand"),
    (" → ", "arrow"), (" · ", "middot"),
]
NEGATIONS = [
    "don't rewrite the whole thesis intro",
    "don't buy another notebook",
    "do not open Instagram right now",
    "don't doomscroll the news",
    "don't start a new Notion workspace",
    "skip reorganizing the closet tonight",
    "don't reread the rejection email",
]
NARRATIVES = [
    "so yesterday my advisor went on this whole tangent about funding, which was exhausting, anyway I still need to ",
    "apartment is a disastersss — ",
    "ok post-shift spiral: ",
    "can't stop refreshing LinkedIn lol I should ",
    "clinic shift fried my brain but still: ",
    "after the group project meltdown I still have to ",
    "the bus is late so dumping this now: ",
]
ASIDES = [
    "(and I know I said this yesterday about being overwhelmed)",
    "(HR changed it again)",
    "(therapist said 10 min)",
    "(don't judge me)",
    "(yes I already postponed twice)",
    "(this is the third reminder)",
]
COMPOUNDS = [
    ("document the trial and error notes from lab", "heavy"),
    ("sign the terms and conditions for the coworking desk", "medium"),
    ("jot pros and cons of switching ISPs", "medium"),
    ("finish the research and development Capstone writeup", "heavy"),
    ("rename the repo also known as legacy-monolith", "medium"),
    ("compare bed and breakfast options for the conference", "medium"),
    ("file the cease and desist letter copy", "heavy"),
]
URGENTS = [
    ("skim 8 pages for tomorrow's quiz (due 9am)", "quick_win"),
    ("finish problem set 4 due 8am tomorrow", "medium"),
    ("submit the IRB revision due tonight", "medium"),
    ("email the TA about the extension due tomorrow", "quick_win"),
    ("upload the midterm make-up form due at noon", "quick_win"),
    ("print the consent forms before the 2pm session", "medium"),
]
HEAVY_COMM = [
    ("Email everyone the full project update covering risks blockers and next steps", "heavy"),
    ("Message the whole channel a status writeup of sprint goals and risks", "heavy"),
    ("Call vendors for kitchen remodel quotes and compare three sealed bids", "heavy"),
    ("Reply-all with the full Q3 OKR packet annotated", "heavy"),
    ("Text the landlord a detailed move-out condition report with photos listed", "heavy"),
]
ITEMS = ["oat milk", "dry ice", "cat litter", "an HDMI cable", "a poster tube", "paper towels", "ibuprofen", "stamps"]


def _norm_text(t: str) -> str:
    t = t.lower().strip()
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t)


def _norm_task(t: str) -> str:
    return re.sub(r"\s+", " ", t.lower()).strip()


def _pool(effort: str) -> list[str]:
    return {"quick_win": QUICK_TASKS, "medium": MEDIUM_TASKS, "heavy": HEAVY_TASKS}[effort]


def _slot_pool(effort: str) -> list[str]:
    return {"quick_win": QUICK_SLOTS, "medium": MED_SLOTS, "heavy": HEAVY_SLOTS}[effort]


def _fill_slot(rng: random.Random, tmpl: str) -> str:
    return tmpl.format(name=rng.choice(NAMES), place=rng.choice(PLACES))


def _pick_task(
    rng: random.Random,
    effort: str,
    used: set[str],
    global_counts: Counter,
    max_reuse: int,
) -> str:
    # Prefer unused curated phrases; occasionally use safe slots for diversity
    candidates: list[str] = []
    for base in _pool(effort):
        candidates.append(base)
    if rng.random() < 0.25:
        for tmpl in _slot_pool(effort):
            candidates.append(_fill_slot(rng, tmpl))
    rng.shuffle(candidates)
    for t in candidates:
        key = _norm_task(t)
        if key in used:
            continue
        if global_counts[key] >= max_reuse:
            continue
        used.add(key)
        global_counts[key] += 1
        return t
    # expand with a fresh slot fill
    for _ in range(40):
        t = _fill_slot(rng, rng.choice(_slot_pool(effort)))
        key = _norm_task(t)
        if key in used or global_counts[key] >= max_reuse:
            continue
        used.add(key)
        global_counts[key] += 1
        return t
    raise RuntimeError(f"exhausted tasks for {effort}")


def _bio_for(text: str, spans: list[tuple[int, int]]) -> list[dict]:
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
        raise ValueError(f"missing task: {task!r}")
    return idx, idx + len(task)


def _pack(text: str, pairs: list[tuple[str, str]], family: str) -> dict:
    spans = []
    out = []
    for task, effort in pairs:
        s, e = _locate(text, task)
        spans.append((s, e))
        out.append({"text": text[s:e], "start": s, "end": e, "effort": effort})
    ordered = sorted(spans)
    for i in range(len(ordered) - 1):
        if ordered[i][1] > ordered[i + 1][0]:
            raise ValueError("overlapping spans")
    return {"family": family, "text": text, "tasks": out, "bio": _bio_for(text, spans)}


def _mix_efforts(rng: random.Random, n: int) -> list[str]:
    efforts = [rng.choice(EFFORT) for _ in range(n)]
    if n >= 3 and len(set(efforts)) == 1:
        efforts[1] = rng.choice([e for e in EFFORT if e != efforts[0]])
    return efforts


def make_list(rng, gc, max_reuse):
    n = rng.randint(2, 5)
    efforts = _mix_efforts(rng, n)
    used: set[str] = set()
    tasks = [_pick_task(rng, e, used, gc, max_reuse) for e in efforts]
    conn, fam = rng.choice(CONNECTORS)
    return _pack(rng.choice(LEAD_INS) + conn.join(tasks), list(zip(tasks, efforts)), f"list_{fam}")


def make_runon(rng, gc, max_reuse):
    n = rng.randint(3, 5)
    efforts = _mix_efforts(rng, n)
    used: set[str] = set()
    tasks = [_pick_task(rng, e, used, gc, max_reuse) for e in efforts]
    glue = [" after that ", " if there's time ", " and somehow ", " oh and ", " then ", " before bed "]
    text = "before I forget I have to " + tasks[0]
    for i in range(1, n):
        text += rng.choice(glue) + tasks[i]
    return _pack(text, list(zip(tasks, efforts)), "runon_temporal")


def make_negation(rng, gc, max_reuse):
    bad = rng.choice(NEGATIONS)
    used: set[str] = set()
    good = [
        (_pick_task(rng, "quick_win", used, gc, max_reuse), "quick_win"),
        (_pick_task(rng, "medium", used, gc, max_reuse), "medium"),
    ]
    rng.shuffle(good)
    mid = bad if rng.random() < 0.25 else "and"
    return _pack(f"{bad}, just {good[0][0]}, {mid} {good[1][0]}", good, "negation")


def make_narrative(rng, gc, max_reuse):
    used: set[str] = set()
    pairs = [
        (_pick_task(rng, "medium", used, gc, max_reuse), "medium"),
        (_pick_task(rng, "quick_win", used, gc, max_reuse), "quick_win"),
        (_pick_task(rng, "heavy", used, gc, max_reuse), "heavy"),
    ]
    rng.shuffle(pairs)
    return _pack(rng.choice(NARRATIVES) + ", ".join(t for t, _ in pairs), pairs, "narrative")


def make_paren(rng, gc, max_reuse):
    used: set[str] = set()
    e3 = rng.choice(EFFORT)
    pairs = [
        (_pick_task(rng, "medium", used, gc, max_reuse), "medium"),
        (_pick_task(rng, "quick_win", used, gc, max_reuse), "quick_win"),
        (_pick_task(rng, e3, used, gc, max_reuse), e3),
    ]
    text = f"ugh {rng.choice(ASIDES)} {pairs[0][0]}, {pairs[1][0]}, {pairs[2][0]}"
    return _pack(text, pairs, "parenthetical")


def make_multi(rng, gc, max_reuse):
    used: set[str] = set()
    a_e = rng.choice(("quick_win", "medium"))
    b_e = rng.choice(("medium", "heavy", "quick_win"))
    a = _pick_task(rng, a_e, used, gc, max_reuse)
    b = _pick_task(rng, b_e, used, gc, max_reuse)
    kind = rng.choice(
        ["on_the_way_to", "while_heading", "before_returning", "when_you_pass", "grab_while_heading"]
    )
    if kind == "grab_while_heading":
        item = rng.choice(ITEMS)
        grab = f"grab {item}"
        return _pack(f"{grab} while heading over to {b}", [(grab, "quick_win"), (b, b_e)], f"multi_intent_{kind}")
    if kind == "before_returning":
        name = rng.choice(NAMES)
        span2 = f"returning the power bank to {name}"
        return _pack(f"{a} before {span2}", [(a, a_e), (span2, "medium")], f"multi_intent_{kind}")
    templates = {
        "on_the_way_to": f"{a} on the way to {b}",
        "while_heading": f"{a} while heading over to {b}",
        "when_you_pass": f"{a} when you pass the corner store on the way to {b}",
    }
    return _pack(templates[kind], [(a, a_e), (b, b_e)], f"multi_intent_{kind}")


def make_numbered(rng, gc, max_reuse):
    used: set[str] = set()
    e4 = rng.choice(EFFORT)
    pairs = [
        (_pick_task(rng, "quick_win", used, gc, max_reuse), "quick_win"),
        (_pick_task(rng, "medium", used, gc, max_reuse), "medium"),
        (_pick_task(rng, "quick_win", used, gc, max_reuse), "quick_win"),
        (_pick_task(rng, e4, used, gc, max_reuse), e4),
    ]
    text = f"tonight: {pairs[0][0]} & {pairs[1][0]} & 1) {pairs[2][0]} 2) {pairs[3][0]}"
    return _pack(text, pairs, "amp_numbered")


def make_typo(rng, gc, max_reuse):
    used: set[str] = set()
    pairs = [
        (_pick_task(rng, "medium", used, gc, max_reuse), "medium"),
        (_pick_task(rng, "quick_win", used, gc, max_reuse), "quick_win"),
        (_pick_task(rng, "medium", used, gc, max_reuse), "medium"),
        (_pick_task(rng, "quick_win", used, gc, max_reuse), "quick_win"),
    ]
    text = f"i need {pairs[0][0]} real quick though {pairs[1][0]} adn {pairs[2][0]} in addition {pairs[3][0]}"
    return _pack(text, pairs, "typo_esl")


def make_compound(rng, gc, max_reuse):
    c1 = rng.choice(COMPOUNDS)
    used = {_norm_task(c1[0])}
    # count compound toward global reuse
    if gc[used.copy().pop()] >= max_reuse:
        # try another compound
        for alt in rng.sample(COMPOUNDS, k=len(COMPOUNDS)):
            if gc[_norm_task(alt[0])] < max_reuse:
                c1 = alt
                used = {_norm_task(c1[0])}
                break
    gc[_norm_task(c1[0])] += 1
    c2t = _pick_task(rng, "quick_win", used, gc, max_reuse)
    return _pack(f"need to {c1[0]}, {c2t}", [c1, (c2t, "quick_win")], "protected_compound")


def make_urgent(rng, gc, max_reuse):
    # pick urgent under reuse cap
    urgents = [u for u in URGENTS if gc[_norm_task(u[0])] < max_reuse]
    if not urgents:
        urgents = list(URGENTS)
    urgent = rng.choice(urgents)
    gc[_norm_task(urgent[0])] += 1
    used = {_norm_task(urgent[0])}
    pairs = [
        (_pick_task(rng, "heavy", used, gc, max_reuse), "heavy"),
        urgent,
        (_pick_task(rng, "quick_win", used, gc, max_reuse), "quick_win"),
    ]
    ex = _pack(f"{pairs[0][0]}, {pairs[1][0]}, {pairs[2][0]}", pairs, "urgent_mix")
    for t in ex["tasks"]:
        t["urgent"] = t["text"] == urgent[0]
    return ex


def make_lying(rng, gc, max_reuse):
    options = [h for h in HEAVY_COMM if gc[_norm_task(h[0])] < max_reuse] or list(HEAVY_COMM)
    heavy = rng.choice(options)
    gc[_norm_task(heavy[0])] += 1
    used = {_norm_task(heavy[0])}
    micro = _pick_task(rng, "quick_win", used, gc, max_reuse)
    return _pack(f"{heavy[0]}, {micro}", [heavy, (micro, "quick_win")], "lying_comm_verb")


def make_questions(rng, gc, max_reuse):
    used: set[str] = set()
    e3 = rng.choice(EFFORT)
    pairs = [
        (_pick_task(rng, "medium", used, gc, max_reuse), "medium"),
        (_pick_task(rng, "quick_win", used, gc, max_reuse), "quick_win"),
        (_pick_task(rng, e3, used, gc, max_reuse), e3),
    ]
    text = f"wait do I still need to {pairs[0][0]}??? also {pairs[1][0]} and maybe {pairs[2][0]} before I spiral"
    return _pack(text, pairs, "question_spiral")


FAMILIES = [
    (make_list, 0.24), (make_runon, 0.11), (make_negation, 0.07), (make_narrative, 0.10),
    (make_paren, 0.06), (make_multi, 0.12), (make_numbered, 0.06), (make_typo, 0.05),
    (make_compound, 0.05), (make_urgent, 0.04), (make_lying, 0.04), (make_questions, 0.06),
]


def _quality_ok(ex: dict) -> bool:
    text = ex["text"]
    if not (28 <= len(text) <= 900):
        return False
    if len(ex["tasks"]) < 2:
        return False
    keys = [_norm_task(t["text"]) for t in ex["tasks"]]
    if len(keys) != len(set(keys)):
        return False
    for t in ex["tasks"]:
        if text[t["start"] : t["end"]] != t["text"]:
            return False
        # reject clearly broken micro-phrases
        if len(t["text"].split()) < 2:
            return False
        if t["effort"] not in EFFORT:
            return False
    return True


def _task_sig(tasks: list[dict]) -> str:
    return "||".join(sorted(_norm_task(t["text"]) for t in tasks))


def load_exclude(path: Path) -> tuple[set[str], set[str]]:
    texts: set[str] = set()
    sigs: set[str] = set()
    if not path.exists():
        return texts, sigs
    with path.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            texts.add(_norm_text(r["text"]))
            sigs.add(_task_sig(r["tasks"]))
    return texts, sigs


def generate_batch(n, seed, exclude_texts, exclude_sigs, id_start, max_reuse) -> list[dict]:
    rng = random.Random(seed)
    gc: Counter = Counter()
    rows: list[dict] = []
    seen = set(exclude_texts)
    seen_sigs = set(exclude_sigs)
    attempts = 0
    fns, weights = zip(*FAMILIES)
    while len(rows) < n and attempts < n * 120:
        attempts += 1
        fn = rng.choices(fns, weights=weights, k=1)[0]
        try:
            ex = fn(rng, gc, max_reuse)
        except Exception:
            continue
        if not _quality_ok(ex):
            continue
        nt = _norm_text(ex["text"])
        sig = _task_sig(ex["tasks"])
        if nt in seen or sig in seen_sigs:
            continue
        seen.add(nt)
        seen_sigs.add(sig)
        ex["id"] = f"syn_{id_start + len(rows):04d}"
        ex["split"] = "train"
        ex["batch"] = "v4"
        rows.append(ex)
    if len(rows) < n:
        raise RuntimeError(f"only produced {len(rows)}/{n} after {attempts} attempts")
    return rows


def stats(rows: list[dict]) -> dict:
    families = Counter(r["family"] for r in rows)
    efforts = Counter(t["effort"] for r in rows for t in r["tasks"])
    phrases = Counter(_norm_task(t["text"]) for r in rows for t in r["tasks"])
    n_tasks = [len(r["tasks"]) for r in rows]
    return {
        "n_examples": len(rows),
        "n_unique_texts": len({_norm_text(r["text"]) for r in rows}),
        "n_unique_families": len(families),
        "n_unique_task_phrases": len(phrases),
        "max_task_phrase_reuse": max(phrases.values()) if phrases else 0,
        "effort_counts": dict(efforts),
        "tasks_per_example": {
            "min": min(n_tasks), "max": max(n_tasks),
            "mean": round(sum(n_tasks) / len(n_tasks), 2),
        },
        "family_counts": dict(families.most_common(15)),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=500)
    ap.add_argument("--seed", type=int, default=99)
    ap.add_argument("--exclude-from", type=Path, default=ROOT / "anchor_multitask_synthetic_v1.jsonl")
    ap.add_argument("--out", type=Path, default=OUT_BATCH)
    ap.add_argument("--append-to", type=Path, default=None)
    ap.add_argument("--id-start", type=int, default=500)
    ap.add_argument("--max-task-reuse", type=int, default=6)
    args = ap.parse_args()

    exclude_texts, exclude_sigs = load_exclude(args.exclude_from)
    print(
        f"excluding {len(exclude_texts)} texts + {len(exclude_sigs)} task-sets "
        f"from {args.exclude_from}"
    )
    rows = generate_batch(
        args.n, args.seed, exclude_texts, exclude_sigs, args.id_start, args.max_task_reuse
    )
    overlap = [r["id"] for r in rows if _norm_text(r["text"]) in exclude_texts]
    sig_overlap = [r["id"] for r in rows if _task_sig(r["tasks"]) in exclude_sigs]
    assert not overlap and not sig_overlap

    with args.out.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    if args.append_to:
        with args.append_to.open("a", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"Appended {len(rows)} → {args.append_to}")

    s = stats(rows)
    args.out.with_suffix(".stats.json").write_text(json.dumps(s, indent=2), encoding="utf-8")
    print(json.dumps(s, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
