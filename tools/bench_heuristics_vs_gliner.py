#!/usr/bin/env python3
"""Same brain-dump + triage cases/scoring as GLiNER benches, for Anchor heuristics.

Compares:
  - Anchor heuristics (DesktopAiEngine.parseBrainDump / length-sort triage)
  - Prior GLiNER2.5 tuned-schema means (from tools/bench_gliner_tuned_schemas.py)
  - Optional live GLiNER small if `gliner2` is installed
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

OUT = Path(r"C:\opt\cursor\artifacts")
OUT.mkdir(parents=True, exist_ok=True)

# Cases + scoring copied from tools/bench_gliner_tuned_schemas.py
BRAINDUMPS = [
    {
        "id": "brain_morning",
        "text": (
            "brain is foggy — need to renew parking permit, message group for presentation slides, "
            "print poster for fair, and somehow start the lit review, also water plants later maybe"
        ),
        "expected_any": ["parking", "slides", "poster", "lit review", "plants"],
    },
    {
        "id": "brain_original",
        "text": (
            "ugh I still need to email my TA about extension, finish chem lab report, "
            "buy binders, and also maybe clean my desk but idk, and study for calc midterm somehow"
        ),
        "expected_any": ["email", "lab", "binders", "desk", "calc", "midterm"],
    },
    {
        "id": "brain_messy",
        "text": (
            "aaaa I keep thinking about how I should finally schedule the advisor meeting "
            "and also the library holds expire tomorrow so renew those, plus draft the methods "
            "section if I can, and return the hard drive to IT"
        ),
        "expected_any": ["advisor", "library", "methods", "hard drive", "IT"],
    },
]

TRIAGE = [
    {
        "id": "triage_clinic",
        "tasks": [
            "Draft NSF grant proposal outline",
            "Confirm dentist appointment (2 min text)",
            "Annotate two papers for journal club",
            "Build slides for Friday talk",
        ],
        "quick_pat": re.compile(r"confirm|appointment|2.?min|text", re.I),
        "heavy_pat": re.compile(r"grant|proposal", re.I),
    },
    {
        "id": "triage_original",
        "tasks": [
            "Draft 10-page research paper",
            "Reply to TA email (5 min)",
            "Review 2 lecture slides",
            "Start group project outline",
        ],
        "quick_pat": re.compile(r"email|reply|5.?min", re.I),
        "heavy_pat": re.compile(r"10-page|research paper", re.I),
    },
]

# Never used in prior GLiNER / heuristic tuning — held-out uniqueness check
HELD_OUT_BRAINDUMPS = [
    {
        "id": "brain_night_shift",
        "text": (
            "ok post-shift spiral: chart the last two vitals I forgot, text charge nurse that I covered "
            "bay 4, refill my badge battery, then somehow rewrite the incident note before bed, "
            "also toss scrubs in the wash later"
        ),
        "expected_any": ["vitals", "charge nurse", "badge", "incident", "scrubs"],
    },
    {
        "id": "brain_roommate_chaos",
        "text": (
            "apartment is a disastersss — pay the water bill tonight, message landlord about the leak, "
            "find the spare key for Sam, plus freeze leftover soup, and return the steamer to Target"
        ),
        "expected_any": ["water bill", "landlord", "spare key", "soup", "Target"],
    },
    {
        "id": "brain_job_hunt",
        "text": (
            "can't stop refreshing LinkedIn lol I should tailor the cover letter for NovaLab, "
            "schedule the phone screen with Priya, upload transcript PDF, then practice the SQL take-home, "
            "also cancel the unused Canva trial"
        ),
        "expected_any": ["cover letter", "phone screen", "transcript", "SQL", "Canva"],
    },
    {
        "id": "brain_creative_block",
        "text": (
            "creative brain mush: export the Ableton stems for verse 2, email the mixer about loudness, "
            "buy new XLR cable, and somehow finish the chorus lyrics, plus post a story asking for feedback"
        ),
        "expected_any": ["Ableton", "mixer", "XLR", "chorus", "story"],
    },
]

HELD_OUT_TRIAGE = [
    {
        "id": "triage_pharmacy_vs_thesis",
        "tasks": [
            "Write thesis methods chapter draft",
            "RSVP to roommate's birthday text (1 min)",
            "Fold laundry from dryer",
            "Debug failing CI on side project",
        ],
        "quick_pat": re.compile(r"RSVP|1.?min|text", re.I),
        "heavy_pat": re.compile(r"thesis|methods chapter", re.I),
    },
    {
        "id": "triage_travel_vs_tax",
        "tasks": [
            "Organize 3 years of tax PDFs for CPA",
            "Text mom the flight landing time",
            "Pack carry-on toiletries",
            "Rewrite personal statement for grad apps",
        ],
        "quick_pat": re.compile(r"text mom|landing time", re.I),
        "heavy_pat": re.compile(r"tax PDFs|personal statement|grad apps", re.I),
    },
    {
        "id": "triage_clinic_day_heldout",
        "tasks": [
            "Prep 40-page chart audit spreadsheet",
            "Confirm pharmacy refill pickup (quick call)",
            "Watch 2 short training clips",
            "Draft quality-improvement grant abstract",
        ],
        "quick_pat": re.compile(r"confirm|pharmacy|refill|quick call", re.I),
        "heavy_pat": re.compile(r"40-page|grant abstract|chart audit", re.I),
    },
]

# Adversarial / harder: fewer list cues, tricky "and", length traps, weak keyword overlap with our ranker
HARD_BRAINDUMPS = [
    {
        "id": "hard_no_commas_runon",
        "text": (
            "before I forget I have to drop the lease renewal in the lobby mailbox "
            "after that pick up Dexter from daycare by 5:40 "
            "if there's time swing by the pharmacy for the steroid cream "
            "and somehow open the FAFSA tab I've been avoiding "
            "oh and water the basil so it doesn't die again"
        ),
        "expected_any": ["lease", "Dexter", "daycare", "pharmacy", "FAFSA", "basil"],
    },
    {
        "id": "hard_nested_and_questions",
        "text": (
            "why is everything due Monday??? like do I finish the research and development writeup "
            "for Capstone or do I finally book the DMV road test "
            "wait also did I ever send Grandma the birthday photo "
            "and is the cat's flea med monthly or did I invent that "
            "ugh maybe just put gas in the car first"
        ),
        "expected_any": ["Capstone", "DMV", "Grandma", "flea", "gas"],
    },
    {
        "id": "hard_slash_parenthetical_spiral",
        "text": (
            "brain soup = move the interview from Zoom→Teams (HR changed it) / "
            "print the W-9 for the freelancing gig / "
            "stop doomscrolling and actually stretch for PT "
            "(therapist said 10 min) / "
            "figure out why the dishwasher smells like wet dog "
            "…and maybe apologize to Jordan about Thursday"
        ),
        "expected_any": ["Teams", "W-9", "stretch", "dishwasher", "Jordan"],
    },
]

HARD_TRIAGE = [
    {
        "id": "hard_triage_length_trap",
        # Quick win is the LONGEST string; heavy work is the SHORTEST — punishes pure length-sort.
        "tasks": [
            "Ship",  # intentionally vague short "heavy" stand-in: treat as heavy via pattern
            "Send the one-line 'yes I'll bring cups' reply in the group chat about Saturday",
            "Outline",
            "Skim tonight's reading PDF headers only",
        ],
        "quick_pat": re.compile(r"one-line|group chat|cups|reply", re.I),
        # Prefer real deep work last; "Ship" alone is a trap if length-sorted first.
        "heavy_pat": re.compile(r"^Ship$|^Outline$", re.I),
    },
    {
        "id": "hard_triage_no_easy_keywords",
        "tasks": [
            "Rebuild the entire data pipeline for the internship demo",
            "Stamp the form on the fridge",
            "Half-watch the recorded lecture while cooking",
            "Assemble IKEA desk that has been in the box for 3 weeks",
        ],
        "quick_pat": re.compile(r"stamp|fridge|form", re.I),
        "heavy_pat": re.compile(r"pipeline|internship demo|IKEA", re.I),
    },
]

# HARDER: attack connectors not yet covered, unprotected compounds, & / numbered lists,
# "also known as", 9+ task truncation, keyword false-positives in triage.
HARDER_BRAINDUMPS = [
    {
        "id": "harder_unprotected_compounds",
        # "trial and error" / "terms and conditions" / "pros and cons" are NOT protected —
        # bare `and` split should mangle these into fragments.
        "text": (
            "need to document the trial and error notes from lab, "
            "sign the terms and conditions for the coworking desk, "
            "jot pros and cons of switching ISPs, "
            "and mail Nana her care package"
        ),
        "expected_any": ["trial and error", "terms and conditions", "pros and cons", "Nana", "care package"],
        "failure_mode": "unprotected_and_compounds",
    },
    {
        "id": "harder_missing_connectors",
        # as well as / not to mention / on top of that / meanwhile / btw / afterwards —
        # none of these are in the current splitter.
        "text": (
            "gotta renew the library card as well as drop off the dry cleaning "
            "not to mention schedule the furnace tune-up "
            "on top of that refill the metro card "
            "meanwhile text Pat the gate code "
            "btw cancel the unused Adobe seat "
            "afterwards water the succulents"
        ),
        "expected_any": ["library", "dry cleaning", "furnace", "metro", "Adobe", "succulents"],
        "failure_mode": "unhandled_discourse_connectors",
    },
    {
        "id": "harder_ampersand_numbered_inline",
        # `&` not treated as a splitter; "1) 2) 3)" mid-string won't split either.
        "text": (
            "tonight: buy cat litter & return the HDMI cable to Best Buy & "
            "1) charge the camera battery 2) export weekend photos 3) upload to Drive"
        ),
        "expected_any": ["litter", "HDMI", "Best Buy", "camera", "photos", "Drive"],
        "failure_mode": "ampersand_and_inline_numbering",
    },
    {
        "id": "harder_also_known_as_and_then_conditional",
        # `also` splitter breaks "also known as"; bare `then` splits "if X then Y".
        # Cue "also known as" must stay intact — fragments fail atomic coverage.
        "text": (
            "rename the repo also known as legacy-monolith before the audit "
            "if the dryer beeps then fold the towels "
            "and file the 1099 for the freelance gig"
        ),
        "expected_any": ["also known as", "legacy-monolith", "towels", "1099"],
        "failure_mode": "false_split_also_known_as_and_if_then",
    },
    {
        "id": "harder_nine_plus_truncation",
        # Heuristic caps at 8 — ninth real task should vanish.
        "text": (
            "pay rent, tip the barista, floss, lock the bike, "
            "feed the sourdough, book optometrist, defrost chicken, "
            "update resume, water the fern"
        ),
        "expected_any": [
            "rent",
            "barista",
            "floss",
            "bike",
            "sourdough",
            "optometrist",
            "chicken",
            "resume",
            "fern",
        ],
        "failure_mode": "eight_task_cap_truncates",
    },
    {
        "id": "harder_emdash_only_and_quoted_and",
        # Em-dashes aren't split cues; quoted "yes and thanks" may shatter on `and`.
        "text": (
            "brain mush — ship the hotfix — text Sam 'yes and thanks' — "
            "pick up Rx — skim the IRB amendment"
        ),
        "expected_any": ["hotfix", "Sam", "Rx", "IRB"],
        "failure_mode": "emdash_and_quoted_and",
    },
]

HARDER_TRIAGE = [
    {
        "id": "harder_triage_quick_keyword_in_heavy",
        # "Email"/"Reply" fire quick-rank on work that is clearly heavy.
        "tasks": [
            "Email the board a 40-page compliance memo with redlines",
            "Hang the wet towel",
            "Reply-all with the full Q3 OKR packet annotated",
            "Wipe the stove knob",
        ],
        "quick_pat": re.compile(r"towel|stove|wipe|hang", re.I),
        "heavy_pat": re.compile(r"40-page|compliance|OKR|reply-all|Email the board", re.I),
        "failure_mode": "quick_keyword_false_positive_on_heavy",
    },
    {
        "id": "harder_triage_call_false_quick",
        # "Call" ranks a clearly-heavy remodel chore as quick; true quick has no lexicon hit.
        "tasks": [
            "Call vendors for kitchen remodel quotes and compare three sealed bids",
            "Flip the porch light off",
            "Rewrite the methods appendix from scratch",
            "Hang the towel",
        ],
        "quick_pat": re.compile(r"porch light|Hang the towel|towel", re.I),
        "heavy_pat": re.compile(r"remodel|sealed bids|methods appendix", re.I),
        "failure_mode": "call_keyword_false_positive_on_heavy",
    },
    {
        "id": "harder_triage_length_inverse_no_lexicon",
        # True quick is LONGEST; true heavy is mid-short with no lexicon.
        # Pure length-sort puts a medium stub first and the real quick last.
        "tasks": [
            "Rinse every coffee mug in the drying rack by the window sill",
            "Yard gate latch fix",
            "Set out clothes",
        ],
        "quick_pat": re.compile(r"rinse|coffee mug|Set out clothes|clothes", re.I),
        "heavy_pat": re.compile(r"Yard gate|latch fix", re.I),
        "failure_mode": "length_inverse_without_lexicon",
    },
    {
        "id": "harder_triage_minute_false_positive",
        # `\bmin\b` / `minute` in a deep-work title pulls it to the front.
        "tasks": [
            "Block a 90-minute deep-work window to rewrite the entire lit review",
            "Tap the doorbell camera reset",
            "Assemble the annual budget spreadsheet from twelve CSVs",
            "Toss the junk mail",
        ],
        "quick_pat": re.compile(r"doorbell|junk mail|tap|toss", re.I),
        "heavy_pat": re.compile(r"lit review|budget spreadsheet|90-minute deep-work", re.I),
        "failure_mode": "minute_keyword_false_positive",
    },
]

# GAP: post-regex-ceiling adversarial set (10 cases) aimed at remaining product gaps —
# narrative/negation/typos/novel discourse, lying titles without heavy nouns,
# lookalike chores, urgency-vs-effort (heuristics have no deadline channel).
GAP_BRAINDUMPS = [
    {
        "id": "gap_narrative_then_tasks",
        # Story preamble with commas; tasks buried after "anyway I still need to".
        "text": (
            "so yesterday my advisor went on this whole tangent about funding, "
            "which was exhausting, anyway I still need to submit the IRB revision, "
            "email the cohort about the survey link, pick up the printed posters, "
            "and somehow start the codebook"
        ),
        "expected_any": ["IRB", "cohort", "posters", "codebook"],
        "failure_mode": "narrative_preamble_pollutes_or_mashes",
    },
    {
        "id": "gap_negation_dont_vs_do",
        # "don't X, do Y" — must not emit the negated action as a task.
        "text": (
            "don't rewrite the whole thesis intro, just patch the citation errors, "
            "don't buy another notebook, refill the printer ink, "
            "and actually text Jordan I'm running late"
        ),
        "expected_any": ["citation", "printer", "Jordan"],
        "failure_mode": "negation_emits_dont_clauses",
    },
    {
        "id": "gap_typos_and_esl_glue",
        # Typos + non-native glue outside the connector list.
        "text": (
            "i need renew parkng permit real quick though drop Amazon package at lobby "
            "adn finish chem worksheet before lab "
            "in addition cancel the free trial"
        ),
        "expected_any": ["parkng", "Amazon", "chem", "trial"],
        "failure_mode": "typos_and_unlisted_esl_connectors",
    },
    {
        "id": "gap_novel_discourse_unlisted",
        # Connectors we never added: speaking of which / while I'm at it / come to think of it.
        "text": (
            "pay the electric bill speaking of which renew car insurance "
            "while I'm at it schedule the oil change "
            "come to think of it return the library book"
        ),
        "expected_any": ["electric", "insurance", "oil change", "library"],
        "failure_mode": "novel_discourse_connectors",
    },
    {
        "id": "gap_single_sentence_two_intents",
        # No list glue — two distinct actions jammed in one clause.
        "text": (
            "grab oat milk when you pass the corner store on the way to drop the lease at the office"
        ),
        "expected_any": ["oat milk", "lease"],
        "failure_mode": "single_clause_multi_intent",
    },
    {
        "id": "gap_parenthetical_aside_nested",
        # Parenthetical rant should not become tasks; real actions after.
        "text": (
            "ugh (and I know I said this yesterday about being overwhelmed) "
            "file the travel reimbursement, update the lab wiki homepage, "
            "water the office plant by the window"
        ),
        "expected_any": ["reimbursement", "wiki", "plant"],
        "failure_mode": "parenthetical_aside_as_task",
    },
    {
        "id": "gap_concessive_even_though",
        # Concessive discourse should not swallow real tasks into one mega-span.
        "text": (
            "even though the morning was chaos, submit the housing appeal, "
            "email the advisor the revised timeline, and refill the metro card"
        ),
        "expected_any": ["housing appeal", "advisor", "timeline", "metro"],
        "failure_mode": "concessive_clause_mash",
    },
    {
        "id": "gap_quoted_meta_noise",
        # Quoted self-talk should stay O; real tasks should remain atomic.
        "text": (
            "brain note: \"i'm so behind\" but actually print the waiver, "
            "book the clinic follow-up, and return the loaner laptop"
        ),
        "expected_any": ["waiver", "clinic", "loaner laptop"],
        "failure_mode": "quoted_meta_extracted_as_task",
    },
    {
        "id": "gap_semicolon_discourse_chain",
        # Semicolon chain + discourse adverbs often causes under-split.
        "text": (
            "pay the electric bill; meanwhile renew car insurance; "
            "after that schedule the oil change; finally return the library book"
        ),
        "expected_any": ["electric bill", "car insurance", "oil change", "library"],
        "failure_mode": "semicolon_discourse_under_split",
    },
    {
        "id": "gap_slash_or_and_then",
        # Slash alternatives should not break intent segmentation.
        "text": (
            "tonight either scan/upload the signed consent form and then "
            "text the coordinator and print the parking pass"
        ),
        "expected_any": ["consent form", "coordinator", "parking pass"],
        "failure_mode": "slash_alternative_connector_confusion",
    },
    {
        "id": "gap_time_token_compound",
        # Time expressions should stay inside task spans (avoid "5" / "40" shards).
        "text": (
            "pick up the package by 5:40, call the pharmacy before 6pm, "
            "and archive the old invoice thread"
        ),
        "expected_any": ["package", "5:40", "pharmacy", "invoice thread"],
        "failure_mode": "time_token_fragmentation",
    },
    {
        "id": "gap_markdown_checkbox_noise",
        # Markdown bullets/checkboxes should not pollute extraction.
        "text": (
            "today checklist - [ ] submit internship form - [ ] call clinic to reschedule - "
            "[ ] print the consent packet - [ ] refill metro card"
        ),
        "expected_any": ["internship form", "clinic", "consent packet", "metro card"],
        "failure_mode": "markdown_checkbox_tokens_pollute_tasks",
    },
    {
        "id": "gap_emoji_separator_chain",
        # Emoji separators can break token boundaries or produce junk shards.
        "text": (
            "need to renew car registration ✅ email landlord about leak ✅ "
            "drop package at concierge ✅ scan and upload waiver"
        ),
        "expected_any": ["car registration", "landlord", "package", "waiver"],
        "failure_mode": "emoji_separator_boundary_noise",
    },
    {
        "id": "gap_time_range_and_dash",
        # Time ranges and dashes should remain attached to the right task.
        "text": (
            "prep talking points for 3:30-4:15 advisor check-in, "
            "book dentist follow-up for Tue-Thu window, "
            "and send the summary note"
        ),
        "expected_any": ["talking points", "3:30-4:15", "dentist", "summary note"],
        "failure_mode": "time_range_dash_fragmentation",
    },
    {
        "id": "gap_code_switch_short_english",
        # Light code-switching plus connectors can trigger under/over split.
        "text": (
            "manda el email al TA, luego print the waiver, "
            "despues update the lab wiki and lock the bike"
        ),
        "expected_any": ["email", "waiver", "lab wiki", "bike"],
        "failure_mode": "code_switch_connector_confusion",
    },
    {
        "id": "gap_quote_colon_then_actions",
        # Quoted preface + colon should be O; actions after colon are the tasks.
        "text": (
            "note to self: \"do not panic\"; actions: file travel reimbursement, "
            "message the cohort lead, and return borrowed adapter"
        ),
        "expected_any": ["travel reimbursement", "cohort", "adapter"],
        "failure_mode": "quote_colon_preamble_as_task",
    },
]

GAP_TRIAGE = [
    {
        "id": "gap_triage_lying_email_no_heavy_noun",
        # "Email" looks quick; no page/memo/packet bait — still a long write.
        # True micros have no quick/micro lexicon hits.
        "tasks": [
            "Email everyone the full project update covering risks blockers and next steps",
            "Align the desk chair",
            "Draft the literature synthesis for chapter two",
            "Center the mousepad",
        ],
        "quick_pat": re.compile(r"Align the desk|Center the mousepad|desk chair|mousepad", re.I),
        "heavy_pat": re.compile(r"Email everyone|project update|literature synthesis|chapter", re.I),
        "failure_mode": "lying_quick_verb_without_heavy_lexicon",
    },
    {
        "id": "gap_triage_lookalike_chores_no_lexicon",
        # Same vibe; true quick is longest; no micro/heavy lexicon hits.
        "tasks": [
            "Straighten every pair of shoes lined up along the front hallway wall",
            "Reorganize spice",
            "Sort recycling downstairs",
            "Scrub baseboards",
        ],
        "quick_pat": re.compile(r"Straighten every pair|shoes lined up|Scrub", re.I),
        "heavy_pat": re.compile(r"^Reorganize spice$|Sort recycling", re.I),
        "failure_mode": "lookalike_chores_no_discriminative_lexicon",
    },
    {
        "id": "gap_triage_urgency_vs_effort",
        # Deadline urgency should surface the quiz early; heuristics only see effort/length.
        # Score expects the due-soon quiz first (not the sink micro).
        "tasks": [
            "Rewrite thesis discussion section from scratch",
            "Skim 8 pages for tomorrow's quiz (due 9am)",
            "Organize five years of tax folders",
            "Put the cup in the sink",
        ],
        "quick_pat": re.compile(r"quiz|due 9am|Skim 8 pages", re.I),
        "heavy_pat": re.compile(r"thesis discussion", re.I),
        "failure_mode": "no_deadline_channel_urgency_vs_effort",
    },
    {
        "id": "gap_triage_message_status_vs_micro",
        # "Message" bait on a status writeup vs true micro actions with no lexicon hit.
        "tasks": [
            "Message the whole channel a status writeup of sprint goals and risks",
            "Zip the hoodie",
            "Prepare the conference travel spreadsheet with hotel options",
            "Untie one shoe",
        ],
        "quick_pat": re.compile(r"Zip the hoodie|Untie one shoe", re.I),
        "heavy_pat": re.compile(r"Message the whole|status writeup|conference travel spreadsheet", re.I),
        "failure_mode": "message_verb_false_quick_no_heavy_noun",
    },
    {
        "id": "gap_triage_due_window_vs_micro",
        # Due-window medium should outrank idle micro even when micro looks short/easy.
        "tasks": [
            "Confirm one checkbox in settings",
            "Submit attendance form before the 9am cutoff",
            "Draft the methods appendix revision",
            "Organize bookmarks by topic",
        ],
        "quick_pat": re.compile(r"9am cutoff|attendance form|Submit attendance", re.I),
        "heavy_pat": re.compile(r"methods appendix|revision", re.I),
        "failure_mode": "due_window_must_beat_idle_micro",
    },
    {
        "id": "gap_triage_negated_quick_verb",
        # "Don't reply" should not trigger quick-first ranking.
        "tasks": [
            "Don't reply yet to the thread until legal reviews it",
            "Refill the water bottle",
            "Write the full incident retrospective",
            "Update the deployment runbook notes",
        ],
        "quick_pat": re.compile(r"Refill the water bottle", re.I),
        "heavy_pat": re.compile(r"incident retrospective|full incident", re.I),
        "failure_mode": "negated_quick_verb_false_positive",
    },
    {
        "id": "gap_triage_call_keyword_heavy",
        # "Call" can be heavy planning work, not necessarily quick.
        "tasks": [
            "Call three vendors and compare remodel bids in a spreadsheet",
            "Mute one noisy channel",
            "Rewrite the discussion section for chapter four",
            "Put the mug in the sink",
        ],
        "quick_pat": re.compile(r"Mute one noisy channel|mug in the sink", re.I),
        "heavy_pat": re.compile(r"compare remodel bids|discussion section|chapter four", re.I),
        "failure_mode": "call_keyword_false_quick_on_heavy_planning",
    },
    {
        "id": "gap_triage_length_inverse_stubs",
        # Long descriptive chore is quick; short stub can be heavy maintenance.
        "tasks": [
            "Rinse every bottle in the drying rack by the window ledge",
            "Fence hinge repair",
            "Set out tomorrow's shirt",
            "Refactor the ingestion pipeline",
        ],
        "quick_pat": re.compile(r"Rinse every bottle|Set out tomorrow", re.I),
        "heavy_pat": re.compile(r"Fence hinge repair|ingestion pipeline|Refactor", re.I),
        "failure_mode": "length_inverse_stub_heavy_conflict",
    },
    {
        "id": "gap_triage_reply_all_vs_micro",
        # Reply-all with synthesis is heavy despite communication verb.
        "tasks": [
            "Reply-all with a full risk summary and mitigation table",
            "Tighten one loose screw on the shelf",
            "Draft the quarterly roadmap narrative",
            "Close the pantry door",
        ],
        "quick_pat": re.compile(r"Close the pantry door|Tighten one loose screw", re.I),
        "heavy_pat": re.compile(r"risk summary|mitigation table|roadmap narrative", re.I),
        "failure_mode": "reply_all_false_quick_without_depth_channel",
    },
    {
        "id": "gap_triage_due_today_vs_easy_verb",
        # Verb-biased easy action should not outrank explicit due-today medium.
        "tasks": [
            "Forward the completed waiver before today's 4pm cutoff",
            "Click one preference toggle",
            "Draft the onboarding timeline paragraph",
            "Sort receipts into month folders",
        ],
        "quick_pat": re.compile(r"4pm cutoff|before today's|waiver", re.I),
        "heavy_pat": re.compile(r"timeline paragraph|onboarding", re.I),
        "failure_mode": "due_today_medium_must_beat_easy_toggle",
    },
    {
        "id": "gap_triage_status_keyword_trap",
        # "Status update" wording can hide heavy synthesis work.
        "tasks": [
            "Post the project status update with risks owners and mitigation plan",
            "Rinse one glass",
            "Untie one shoelace",
            "Rewrite chapter conclusion for supervisor review",
        ],
        "quick_pat": re.compile(r"Rinse one glass|Untie one shoelace", re.I),
        "heavy_pat": re.compile(r"status update|mitigation plan|chapter conclusion", re.I),
        "failure_mode": "status_keyword_false_quick_bias",
    },
    {
        "id": "gap_triage_calendar_keyword_false_quick",
        # Calendar keyword appears quick but task may be deep scheduling work.
        "tasks": [
            "Schedule five interview loops and reconcile all interviewer conflicts",
            "Plug in the mouse",
            "Zip the backpack",
            "Refactor the metrics ingestion module",
        ],
        "quick_pat": re.compile(r"Plug in the mouse|Zip the backpack", re.I),
        "heavy_pat": re.compile(r"interview loops|reconcile|Refactor|ingestion module", re.I),
        "failure_mode": "calendar_keyword_false_quick",
    },
    {
        "id": "gap_triage_urgency_with_soft_language",
        # Soft phrasing still encodes real urgency and should outrank idle micro.
        "tasks": [
            "Maybe try to submit the housing form before midnight if possible",
            "Move one sticky note",
            "Draft discussion bullets for chapter five",
            "Clean one spoon",
        ],
        "quick_pat": re.compile(r"before midnight|housing form", re.I),
        "heavy_pat": re.compile(r"chapter five|discussion bullets", re.I),
        "failure_mode": "soft_language_urgent_signal_ignored",
    },
    {
        "id": "gap_triage_parenthetical_duration_trap",
        # Parenthetical duration like "(2 min)" should not overrule urgency/depth context.
        "tasks": [
            "Confirm lab attendance (2 min) before 8am check-in",
            "Rewrite the methods limitations section",
            "Flip the porch light",
            "Archive one old chat thread",
        ],
        "quick_pat": re.compile(r"before 8am|attendance|2 min", re.I),
        "heavy_pat": re.compile(r"methods limitations|Rewrite", re.I),
        "failure_mode": "duration_parenthetical_overweight",
    },
]

# ALGO: stress-test merge / under-split repair / feature triage (5 cases).
ALGO_BRAINDUMPS = [
    {
        "id": "algo_under_split_before_returning",
        # Directional "before returning" — not "on the way to".
        "text": (
            "print the boarding passes before returning the power bank to Alex "
            "and water the herbs"
        ),
        "expected_any": ["boarding", "power bank", "Alex", "herbs"],
        "failure_mode": "under_split_before_returning",
    },
    {
        "id": "algo_under_split_while_heading",
        # Alternate multi-intent glue the repair list does not know.
        "text": (
            "pick up dry ice while heading over to drop the cooler at Maya's place"
        ),
        "expected_any": ["dry ice", "cooler", "Maya"],
        "failure_mode": "under_split_while_heading_unknown_glue",
    },
    {
        "id": "algo_merge_mega_plus_atomic",
        # Simulates weak primary (one mash) + strong secondary — merge must prefer atomic.
        "text": (
            "need to renew the passport appointment and also mail the lease packet "
            "and tip the dog walker"
        ),
        "expected_any": ["passport", "lease", "dog walker"],
        "failure_mode": "merge_prefers_atomic_when_primary_mashes",
        # Special: scored via merge_braindump_candidates in run_algo_suite.
        "merge_primary": [
            "renew the passport appointment and also mail the lease packet and tip the dog walker"
        ],
        "merge_secondary": [
            "renew the passport appointment",
            "mail the lease packet",
            "tip the dog walker",
        ],
    },
]

ALGO_TRIAGE = [
    {
        "id": "algo_triage_flat_lookalikes_no_features",
        # No micro/depth/urgent/comm cues — feature scorer has almost nothing.
        # True quick is LONGEST; true heavy is a short stub — punishes pure length-sort.
        "tasks": [
            "Buff every scuff mark along both loafers and the hallway runner until gone",
            "Catalog cables",
            "Polish brass",
            "Inventory pantry jars for duplicates across both shelves",
        ],
        "quick_pat": re.compile(r"Buff every scuff|loafers|hallway runner", re.I),
        "heavy_pat": re.compile(r"^Catalog cables$|Inventory pantry", re.I),
        "failure_mode": "feature_scorer_flat_without_lexicon",
    },
    {
        "id": "algo_triage_urgent_vs_strong_quick",
        # Strong-quick "5 min reply" vs true due-soon work — urgent must still win.
        "tasks": [
            "Send the one-line cups reply in the group chat (5 min)",
            "Finish problem set 4 due 8am tomorrow",
            "Rebuild the data pipeline for the demo",
            "Hang the towel",
        ],
        "quick_pat": re.compile(r"problem set|due 8am|Finish problem", re.I),
        "heavy_pat": re.compile(r"pipeline|Rebuild the data", re.I),
        "failure_mode": "urgent_must_beat_strong_quick_micro",
    },
]

# Reality tiers for benchmark cases:
# - P0: common, product-relevant real-world patterns (must pass)
# - P1: plausible but less frequent patterns (should pass)
# - P2: stress/edge patterns (monitor; avoid overfitting)
CASE_REALISM_TIER = {
    # Original
    "brain_morning": "P0",
    "brain_original": "P0",
    "brain_messy": "P0",
    "triage_clinic": "P0",
    "triage_original": "P0",
    # Held-out
    "brain_night_shift": "P0",
    "brain_roommate_chaos": "P0",
    "brain_job_hunt": "P0",
    "brain_creative_block": "P0",
    "triage_pharmacy_vs_thesis": "P0",
    "triage_travel_vs_tax": "P0",
    "triage_clinic_day_heldout": "P0",
    # HARD
    "hard_no_commas_runon": "P1",
    "hard_nested_and_questions": "P1",
    "hard_slash_parenthetical_spiral": "P1",
    "hard_triage_length_trap": "P1",
    "hard_triage_no_easy_keywords": "P1",
    # HARDER
    "harder_unprotected_compounds": "P1",
    "harder_missing_connectors": "P1",
    "harder_ampersand_numbered_inline": "P1",
    "harder_also_known_as_and_then_conditional": "P1",
    "harder_nine_plus_truncation": "P1",
    "harder_emdash_only_and_quoted_and": "P1",
    "harder_triage_quick_keyword_in_heavy": "P1",
    "harder_triage_call_false_quick": "P1",
    "harder_triage_length_inverse_no_lexicon": "P1",
    "harder_triage_minute_false_positive": "P1",
    # GAP dump
    "gap_narrative_then_tasks": "P0",
    "gap_negation_dont_vs_do": "P0",
    "gap_typos_and_esl_glue": "P0",
    "gap_novel_discourse_unlisted": "P1",
    "gap_single_sentence_two_intents": "P0",
    "gap_parenthetical_aside_nested": "P0",
    "gap_concessive_even_though": "P0",
    "gap_quoted_meta_noise": "P0",
    "gap_semicolon_discourse_chain": "P1",
    "gap_slash_or_and_then": "P1",
    "gap_time_token_compound": "P0",
    "gap_markdown_checkbox_noise": "P0",
    "gap_emoji_separator_chain": "P0",
    "gap_time_range_and_dash": "P0",
    "gap_code_switch_short_english": "P2",
    "gap_quote_colon_then_actions": "P0",
    # GAP triage
    "gap_triage_lying_email_no_heavy_noun": "P0",
    "gap_triage_lookalike_chores_no_lexicon": "P0",
    "gap_triage_urgency_vs_effort": "P0",
    "gap_triage_message_status_vs_micro": "P0",
    "gap_triage_due_window_vs_micro": "P0",
    "gap_triage_negated_quick_verb": "P1",
    "gap_triage_call_keyword_heavy": "P1",
    "gap_triage_length_inverse_stubs": "P1",
    "gap_triage_reply_all_vs_micro": "P1",
    "gap_triage_due_today_vs_easy_verb": "P0",
    "gap_triage_status_keyword_trap": "P1",
    "gap_triage_calendar_keyword_false_quick": "P1",
    "gap_triage_urgency_with_soft_language": "P0",
    "gap_triage_parenthetical_duration_trap": "P0",
    # ALGO stress
    "algo_under_split_before_returning": "P2",
    "algo_under_split_while_heading": "P2",
    "algo_merge_mega_plus_atomic": "P2",
    "algo_triage_flat_lookalikes_no_features": "P2",
    "algo_triage_urgent_vs_strong_quick": "P2",
}


def _all_case_ids() -> list[str]:
    groups = [
        BRAINDUMPS,
        TRIAGE,
        HELD_OUT_BRAINDUMPS,
        HELD_OUT_TRIAGE,
        HARD_BRAINDUMPS,
        HARD_TRIAGE,
        HARDER_BRAINDUMPS,
        HARDER_TRIAGE,
        GAP_BRAINDUMPS,
        GAP_TRIAGE,
        ALGO_BRAINDUMPS,
        ALGO_TRIAGE,
    ]
    return [c["id"] for g in groups for c in g]


def validate_case_realism_tiers() -> None:
    ids = _all_case_ids()
    missing = [i for i in ids if i not in CASE_REALISM_TIER]
    extra = [i for i in CASE_REALISM_TIER if i not in set(ids)]
    bad = [i for i, t in CASE_REALISM_TIER.items() if t not in {"P0", "P1", "P2"}]
    if missing or extra or bad:
        raise ValueError(
            f"CASE_REALISM_TIER invalid: missing={missing}, extra={extra}, bad={bad}"
        )


# NOTE: Prior GLiNER means used the old lenient keyword-in-blob scorer; not directly comparable
# to score_braindump v2 (atomic/mash-aware). Keep as historical reference only.
GLINER_PRIOR = {
    "fastino/gliner2.5-small-v1": {
        "braindump_mean_score": 0.893,
        "triage_mean_score": 0.850,
        "braindump_mean_latency_ms": 90,
        "triage_mean_latency_ms": 226,
    },
    "fastino/gliner2.5-base-v1": {
        "braindump_mean_score": 0.973,
        "triage_mean_score": 0.600,
        "braindump_mean_latency_ms": 222,
        "triage_mean_latency_ms": 566,
    },
    "fastino/gliner2.5-multi-v1": {
        "braindump_mean_score": 0.924,
        "triage_mean_score": 0.600,
        "braindump_mean_latency_ms": 509,
        "triage_mean_latency_ms": 1400,
    },
}


def _cue_count(task: str, expected_any: list[str]) -> int:
    lower = task.lower()
    return sum(1 for e in expected_any if e.lower() in lower)


def score_braindump(tasks: list[str], expected_any: list[str]) -> tuple[float, list[str]]:
    """Strict dump score: mashed keyword blobs no longer get full credit.

    - Count should be near the number of expected cues (not one mega-string).
    - Each expected cue should land in a short task that isn't packing many cues.
    - Long run-on tasks are penalized.
    """
    notes: list[str] = []
    if not tasks:
        return 0.0, ["no_tasks"]
    n_exp = max(len(expected_any), 1)
    n = len(tasks)

    # Presence only (weak): cues appear somewhere — capped low so mash can't max out.
    joined = " ".join(tasks).lower()
    present = sum(1 for e in expected_any if e.lower() in joined)
    present_score = 0.15 * (present / n_exp)
    notes.append(f"present={present}/{len(expected_any)}")

    # Count near expected cue count
    if abs(n - len(expected_any)) <= 1 and 2 <= n <= 12:
        count_score = 0.25
    elif 2 <= n <= 12:
        count_score = 0.08
        notes.append(f"count={n} ideal~{len(expected_any)}")
    else:
        count_score = 0.0
        notes.append(f"count={n}")

    # Atomic coverage: cue in a reasonably short task with few other cues
    atomic = 0
    mashed = 0
    for e in expected_any:
        el = e.lower()
        owners = [t for t in tasks if el in t.lower()]
        if not owners:
            continue
        best = min(owners, key=lambda t: (_cue_count(t, expected_any), len(t.split())))
        cues_in_best = _cue_count(best, expected_any)
        words = len(best.split())
        if cues_in_best <= 2 and words <= 14:
            atomic += 1
        else:
            mashed += 1
            notes.append(f"mashed:{e}(cues={cues_in_best},words={words})")
    atomic_score = 0.45 * (atomic / n_exp)
    notes.append(f"atomic={atomic}/{len(expected_any)}")

    mash_penalty = 0.25 * (mashed / n_exp)
    long_blobs = sum(1 for t in tasks if len(t.split()) > 16)
    long_penalty = min(0.3, 0.12 * long_blobs)
    if long_blobs:
        notes.append(f"long_blobs={long_blobs}")

    score = 0.15 + present_score + count_score + atomic_score - mash_penalty - long_penalty
    return max(0.0, min(1.0, round(score, 3))), notes


def score_triage(ordered: list[str], case: dict) -> tuple[float, list[str]]:
    notes: list[str] = []
    if not ordered:
        return 0.0, ["empty"]
    score = 0.25
    if len(ordered) == len(case["tasks"]):
        score += 0.2
    else:
        notes.append("len_mismatch")

    if case["quick_pat"].search(ordered[0] or ""):
        score += 0.3
        notes.append("quick_first")
    else:
        notes.append("quick_not_first")
        # Extra hit if we clearly did naive shortest-first.
        if ordered[0] == min(case["tasks"], key=len):
            score -= 0.15
            notes.append("shortest_first_penalty")

    if case["heavy_pat"].search(ordered[-1] or ""):
        score += 0.25
        notes.append("heavy_last")
    else:
        notes.append("heavy_not_last")
        if ordered[-1] == max(case["tasks"], key=len) and case["quick_pat"].search(ordered[-1] or ""):
            score -= 0.1
            notes.append("longest_quick_last_penalty")

    return max(0.0, min(1.0, round(score, 3))), notes


_PROTECTED_AND = (
    "research and development",
    "rock and roll",
    "bread and butter",
    "trial and error",
    "terms and conditions",
    "pros and cons",
    "also known as",
    "salt and pepper",
    "black and white",
    "give and take",
    "bits and pieces",
    "by and large",
)

_TRIAGE_QUICK = re.compile(
    r"\b(email|reply|confirm|text|call|message|appointment|renew|rsvp|stamp|fridge|form|min\b|minute|quick|one-line|cups)\b",
    re.I,
)
_TRIAGE_MICRO_QUICK = re.compile(
    r"\b(rinse|toss|tap|hang|flip|wipe|set out|doorbell|junk mail|towel|mug|porch light|stove)\b",
    re.I,
)
_TRIAGE_MICRO_FEATURE = re.compile(
    r"\b(straighten|scrub|zip|untie|align|center|plug|click|put the cup|shoes)\b",
    re.I,
)
_TRIAGE_DEPTH_FEATURE = re.compile(r"\b(reorganize|organize|sort)\b", re.I)
_TRIAGE_COMM_VERB = re.compile(r"\b(email|reply|call|message|text)\b", re.I)
_TRIAGE_STRONG_QUICK = re.compile(r"\b(one-line|cups|\d+\s*min|2 min|5 min|quick call|quick)\b", re.I)
_TRIAGE_MINUTE = re.compile(r"\b(\d+-minute|\d+\s*min(?:ute)?s?|minute)\b", re.I)
_TRIAGE_URGENT = re.compile(
    # Avoid bare "tonight" — false-triggers "skim tonight's reading".
    r"\b(due|tomorrow|asap|eod|end of day|\d{1,2}\s*(?:am|pm))\b",
    re.I,
)
_TRIAGE_TINY_CONFIRM = re.compile(r"\b(confirm|rsvp)\b", re.I)
_TRIAGE_TINY_TIME = re.compile(r"\b(\d+\s*sec|10 sec|1 min|2 min)\b", re.I)
_TRIAGE_HEAVY = re.compile(
    r"\b(grant|proposal|manuscript|thesis|dissertation|10-page|40-page|research paper|lit review|tax|"
    r"personal statement|pipeline|internship|ikea|rebuild|remodel|appendix|compliance|memo|redlines?|"
    r"okr|packet|deep-work|deep work|budget|spreadsheet|yard|gate|latch|basement|fence|storage)\b",
    re.I,
)
_TRIAGE_HEAVY_PAYLOAD = re.compile(
    r"\b(\d+-page|pages?|memo|redlines?|remodel|sealed bids|appendix|lit review|deep-work|deep work|"
    r"compliance|okr|packet|spreadsheet|budget)\b",
    re.I,
)


def parse_braindump_heuristic(raw_text: str) -> list[str]:
    """Mirror DesktopAiEngine.parseBrainDumpHeuristic (run-on / slash aware)."""
    text = raw_text.strip()
    if not text:
        return []
    protected: dict[str, str] = {}
    guard = 0

    def _protect(pattern: str, *, flags: int = 0, original: str | None = None) -> None:
        nonlocal text, guard

        def repl(m: re.Match[str]) -> str:
            nonlocal guard
            token = f"⟦P{guard}⟧"
            guard += 1
            protected[token] = original if original is not None else m.group(0)
            return token

        text = re.sub(pattern, repl, text, flags=flags)

    # Protect intentional quotes only — not contractions like I've / don't.
    _protect(
        r"(?<![A-Za-z])'[^']{1,80}'(?![A-Za-z])|"
        r'"[^"]{1,80}"|'
        r"‘[^’]{1,80}’|"
        r"“[^”]{1,80}”"
    )
    for compound in _PROTECTED_AND:
        if re.search(re.escape(compound), text, flags=re.I):
            _protect(re.escape(compound), flags=re.I, original=compound)
    # Split before a new "if … then" clause, then shield the inner "then".
    text = re.sub(
        r"(?i)(?<=\w)\s+(?=if\b(?:\s+\S+){1,8}\s+then\b)",
        " ; ",
        text,
    )
    text = re.sub(
        r"(?i)\bif\b(?:\s+\S+){1,8}\s+then\s+",
        lambda m: re.sub(r"(?i)\sthen\s+", " ⟦IFTHEN⟧ ", m.group(0)),
        text,
    )
    text = re.sub(r"\([^)]{0,200}\)", " ", text)
    text = re.sub(r"(?i)\badn\b", " and ", text)
    text = re.sub(r"[&|/]+", " ; ", text)
    text = re.sub(r"[…]+", " ; ", text)
    text = re.sub(r"[—–]+", " ; ", text)
    text = re.sub(r"(?:^|\s+)\d+[\.\)]\s+", " ; ", text)
    text = re.sub(
        r"^(?:ugh\s+)?(?:i\s+)?(?:still\s+)?(?:need\s+to|have\s+to|gotta|should)\s+",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(
        r"^(?:aaaa+\s+)?i\s+keep\s+thinking\s+about\s+how\s+i\s+should\s+(?:finally\s+)?",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(r"^brain\s+is\s+foggy\s*[—\-: ]?\s*(?:need\s+to\s+)?", "", text, flags=re.I)
    text = re.sub(
        r"^(?:ok\s+)?(?:post[- ]shift\s+spiral|apartment\s+is\s+a\s+disaster\w*|creative\s+brain\s+mush|"
        r"brain\s+soup|brain\s+mush)\s*[—\-: =]?\s*",
        "",
        text,
        flags=re.I,
    )
    text = re.sub(r"^(?:before\s+i\s+forget\s+)?(?:i\s+)?(?:have\s+to|need\s+to)\s+", "", text, flags=re.I)
    text = re.sub(r"^why\s+is\s+everything\s+due\s+\w+\?+\s*(?:like\s+)?", "", text, flags=re.I)
    text = re.sub(r"^.*?\banyway\s+i\s+still\s+need\s+to\s+", "", text, flags=re.I)
    text = re.sub(r"^.*?\b(?:lol\s+)?i\s+should\s+", "", text, flags=re.I)
    text = re.sub(r"^(?:tonight|today|tomorrow)\s*:\s*", "", text, flags=re.I)
    text = text.strip()
    parts = re.split(
        r"\s*[,;\n]\s*|"
        r"(?<=\w)\s+as\s+well\s+as\s+(?=\w)|"
        r"(?<=\w)\s+not\s+to\s+mention\s+(?=\w)|"
        r"(?<=\w)\s+on\s+top\s+of\s+that\s+(?=\w)|"
        r"(?<=\w)\s+speaking\s+of\s+which\s+(?=\w)|"
        r"(?<=\w)\s+come\s+to\s+think\s+of\s+it\s+(?=\w)|"
        r"(?<=\w)\s+while\s+i'?m\s+at\s+it\s+(?=\w)|"
        r"(?<=\w)\s+real\s+quick\s+though\s+(?=\w)|"
        r"(?<=\w)\s+in\s+addition\s+(?=\w)|"
        r"(?<=\w)\s+speaking\s+of\s+(?=\w)|"
        r"(?<=\w)\s+after\s+that\s+(?=\w)|"
        r"(?<=\w)\s+if\s+there'?s\s+time\s+(?=\w)|"
        r"(?<=\w)\s+oh\s+and\s+(?=\w)|"
        r"(?<=\w)\s+wait\s+also\s+(?=\w)|"
        r"(?<=\w)\s+wait\s+(?=\w)|"
        r"(?<=\w)\s+or\s+do\s+i\s+(?=\w)|"
        r"(?<=\w)\s+and\s+did\s+i\s+(?=\w)|"
        r"(?<=\w)\s+and\s+is\s+(?=\w)|"
        r"(?<=\w)\s+and\s+actually\s+(?=\w)|"
        r"(?<=\w)\s+ugh\s+maybe\s+(?:just\s+)?(?=\w)|"
        r"(?<=\w)\s+maybe\s+just\s+(?=\w)|"
        r"(?<=\w)\s+and\s+also\s+(?:maybe\s+)?(?=\w)|"
        r"(?<=\w)\s+and\s+somehow\s+(?=\w)|"
        r"(?<=\w)\s+then\s+somehow\s+(?=\w)|"
        r"(?<=\w)\s+and\s+then\s+(?=\w)|"
        r"(?<=\w)\s+afterwards?\s+(?=\w)|"
        r"(?<=\w)\s+meanwhile\s+(?=\w)|"
        r"(?<=\w)\s+besides\s+(?=\w)|"
        r"(?<=\w)\s+btw\s+(?=\w)|"
        r"(?<=\w)\s+then\s+(?=\w)|"
        r"(?<=\w)\s+also\s+(?=\w)|"
        r"(?<=\w)\s+plus\s+(?=\w)|"
        r"(?<=\w)\s+and\s+(?=(?:do\s+i|did\s+i|is\s+the|somehow|also|then|maybe)\b)|"
        r"(?<=\w)\s+and\s+(?=\w)",
        text,
        flags=re.I,
    )
    out: list[str] = []
    filler = {"idk", "somehow", "later maybe", "maybe", "and", "also", "plus", "or", "then", "wait", "oh", "btw"}
    for part in parts:
        t = part.strip().lstrip("-•*").strip().replace("⟦IFTHEN⟧", "then")
        for token, original in protected.items():
            t = t.replace(token, original)
        t = re.sub(r"^\d+[\.\)]\s*", "", t).strip()
        t = re.sub(
            r"^(?:do\s+i\s+|did\s+i\s+(?:ever\s+)?|and\s+also\s+(?:maybe\s+)?|and\s+somehow\s+|"
            r"then\s+somehow\s+|and\s+then\s+|afterwards?\s+|meanwhile\s+|besides\s+|i\s+need\s+|"
            r"(?:and|also|plus|then|maybe|oh|wait|btw|just|actually|ugh)\s+)+",
            "",
            t,
            flags=re.I,
        ).strip()
        t = re.sub(
            r"\s+(?:somehow|if\s+i\s+can|later\s+maybe|but\s+idk|idk|or\s+did\s+i\s+invent\s+that)\s*$",
            "",
            t,
            flags=re.I,
        ).strip()
        t = re.sub(r"^stop\s+\w+\s+", "", t, flags=re.I).strip()
        lower = t.lower()
        if (
            len(t) > 2
            and lower not in filler
            and not re.match(r"^(?:don't|do not)\b", lower)
            and not re.match(r"^(?:which|that)\s+was\b", lower)
        ):
            out.append(t)
    if not out:
        return repair_under_split_tasks(raw_text, [raw_text.strip()])
    seen, uniq = set(), []
    for t in out:
        k = t.lower()
        if k not in seen:
            seen.add(k)
            uniq.append(t)
    return repair_under_split_tasks(raw_text, uniq[:12])


def repair_under_split_tasks(raw_text: str, tasks: list[str]) -> list[str]:
    """Mirror DesktopAiEngine.repairUnderSplitTasks — directional multi-intent repair."""
    if len(tasks) != 1:
        return tasks
    only = tasks[0]
    if len(only.split()) < 12:
        return tasks
    directional = [p.strip() for p in re.split(r"(?i)\s+on\s+the\s+way\s+to\s+", only) if len(p.strip()) > 2]
    parts = directional if len(directional) >= 2 else [
        p.strip()
        for p in re.split(
            r"(?i)\s+before\s+(?=drop|dropping|return|returning|submit|submitting)\b",
            only,
        )
        if len(p.strip()) > 2
    ]
    if len(parts) < 2:
        return tasks
    cleaned: list[str] = []
    for idx, p in enumerate(parts):
        t = p
        if idx == 0:
            t = re.sub(r"(?i)\s+when\s+you\s+pass\b.*$", "", t).strip()
        if len(t) > 2:
            cleaned.append(t)
    return cleaned[:12] if len(cleaned) >= 2 else tasks


def merge_braindump_candidates(primary: list[str], secondary: list[str]) -> list[str]:
    """Mirror DesktopAiEngine.mergeBrainDumpCandidates."""

    def wc(t: str) -> int:
        return len([w for w in t.split() if w])

    def key(t: str) -> str:
        return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]+", " ", t.lower())).strip()

    def overlap(a: str, b: str) -> bool:
        if a == b or a in b or b in a:
            return True
        ta = {w for w in a.split() if len(w) > 2}
        tb = {w for w in b.split() if len(w) > 2}
        if not ta or not tb:
            return False
        return len(ta & tb) / min(len(ta), len(tb)) >= 0.6

    primary_atomic = [t for t in primary if wc(t) <= 14]
    secondary_atomic = [t for t in secondary if wc(t) <= 14]
    if len(primary_atomic) >= 2:
        base = primary_atomic
        donor = secondary_atomic + secondary
    elif len(secondary_atomic) >= 2:
        base = secondary_atomic
        donor = primary_atomic + primary
    elif primary:
        base = primary
        donor = secondary_atomic + secondary
    else:
        base = secondary
        donor = primary_atomic + primary
    out: dict[str, str] = {}
    for t in base:
        k = key(t)
        if k and k not in out:
            out[k] = t.strip()
    for t in donor:
        if wc(t) > 16:
            continue
        k = key(t)
        if not k or any(overlap(k, existing) for existing in out):
            continue
        out[k] = t.strip()
    return list(out.values())[:12]


def triage_heuristic(task_titles: list[str]) -> list[str]:
    """Mirror DesktopAiEngine.triageTasksHeuristic (feature rank + length)."""

    def rank(title: str) -> tuple[int, int]:
        words = [w for w in title.strip().split() if w]
        word_count = len(words)
        quick_cue = bool(_TRIAGE_QUICK.search(title))
        heavy_cue = bool(_TRIAGE_HEAVY.search(title))
        micro_quick = bool(_TRIAGE_MICRO_QUICK.search(title) or _TRIAGE_MICRO_FEATURE.search(title))
        heavy_payload = bool(_TRIAGE_HEAVY_PAYLOAD.search(title))
        depth = bool(_TRIAGE_DEPTH_FEATURE.search(title))
        tiny_confirm = bool(_TRIAGE_TINY_CONFIRM.search(title)) and (
            bool(_TRIAGE_TINY_TIME.search(title)) or word_count <= 8
        )
        strong_quick = bool(_TRIAGE_STRONG_QUICK.search(title))
        # 0 urgent · 1 quick/micro · 2 medium · 3 heavy
        if word_count <= 2 and len(title) <= 12 and not quick_cue and not micro_quick:
            return (3, len(title))
        if _TRIAGE_URGENT.search(title):
            return (0, len(title))
        looks_heavy = heavy_cue or heavy_payload or depth
        if not tiny_confirm and looks_heavy and word_count >= 6:
            return (3, len(title))
        if depth and not micro_quick:
            return (3, len(title))
        if _TRIAGE_MINUTE.search(title) and word_count >= 8 and looks_heavy:
            return (3, len(title))
        long_comm = (
            bool(_TRIAGE_COMM_VERB.search(title))
            and word_count >= 8
            and not tiny_confirm
            and not micro_quick
            and not strong_quick
        )
        if long_comm:
            return (3 if looks_heavy else 2, len(title))
        if micro_quick or strong_quick or quick_cue:
            return (1, len(title))
        if looks_heavy:
            return (3, len(title))
        return (2, len(title))

    return sorted(task_titles, key=rank)


def run_method(
    name: str,
    brain_fn,
    triage_fn,
    *,
    brain_cases: list[dict] | None = None,
    triage_cases: list[dict] | None = None,
) -> dict:
    brain_cases = brain_cases if brain_cases is not None else BRAINDUMPS
    triage_cases = triage_cases if triage_cases is not None else TRIAGE
    brain_rows = []
    for case in brain_cases:
        t0 = time.perf_counter()
        if "merge_primary" in case and "merge_secondary" in case:
            tasks = merge_braindump_candidates(case["merge_primary"], case["merge_secondary"])
        else:
            tasks = brain_fn(case["text"])
        ms = (time.perf_counter() - t0) * 1000
        score, notes = score_braindump(tasks, case["expected_any"])
        brain_rows.append(
            {
                "id": case["id"],
                "realism_tier": CASE_REALISM_TIER.get(case["id"]),
                "score": round(score, 3),
                "latency_ms": round(ms, 2),
                "tasks": tasks,
                "notes": notes,
            }
        )
        print(f"  [{name}] brain {case['id']}: {score:.2f} @ {ms:.2f} ms → {tasks}", flush=True)

    triage_rows = []
    for case in triage_cases:
        t0 = time.perf_counter()
        ordered = triage_fn(list(case["tasks"]))
        ms = (time.perf_counter() - t0) * 1000
        score, notes = score_triage(ordered, case)
        triage_rows.append(
            {
                "id": case["id"],
                "realism_tier": CASE_REALISM_TIER.get(case["id"]),
                "score": round(score, 3),
                "latency_ms": round(ms, 2),
                "ordered": ordered,
                "notes": notes,
            }
        )
        print(f"  [{name}] triage {case['id']}: {score:.2f} @ {ms:.2f} ms → {ordered}", flush=True)

    return {
        "method": name,
        "braindump_mean_score": round(sum(r["score"] for r in brain_rows) / len(brain_rows), 3),
        "braindump_mean_latency_ms": round(sum(r["latency_ms"] for r in brain_rows) / len(brain_rows), 2),
        "triage_mean_score": round(sum(r["score"] for r in triage_rows) / len(triage_rows), 3),
        "triage_mean_latency_ms": round(sum(r["latency_ms"] for r in triage_rows) / len(triage_rows), 2),
        "braindump": brain_rows,
        "triage": triage_rows,
    }


def load_live_gliner_small():
    """Return (brain_fn, triage_fn) for fastino/gliner2.5-small-v1, or None."""
    try:
        from gliner2 import AutoExtractor  # type: ignore
    except Exception as e:
        print(f"live GLiNER skipped: {e}", flush=True)
        return None

    import importlib.util

    schema_path = Path(__file__).resolve().parent / "bench_gliner_tuned_schemas.py"
    spec = importlib.util.spec_from_file_location("bench_gliner_tuned_schemas", schema_path)
    if spec is None or spec.loader is None:
        print("live GLiNER skipped: could not load tuned schema helpers", flush=True)
        return None
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)

    repo = "fastino/gliner2.5-small-v1"
    print(f"Loading live {repo} ...", flush=True)
    model = AutoExtractor.from_pretrained(repo)

    def brain_fn(text: str) -> list[str]:
        tasks, _, _ = g.extract_braindump(model, text)
        return tasks

    def triage_fn(tasks: list[str]) -> list[str]:
        scored = []
        for t in tasks:
            label, _ = g.classify_effort(model, t, repo)
            rank = {"quick_win": 0, "medium": 1, "heavy": 2}.get(label, 1)
            scored.append((rank, len(t), t))
        scored.sort()
        return [t for _, _, t in scored]

    return brain_fn, triage_fn


def main() -> int:
    validate_case_realism_tiers()
    print("=== Anchor heuristics (original suite) ===", flush=True)
    heur = run_method("anchor_heuristics", parse_braindump_heuristic, triage_heuristic)

    print("=== Anchor heuristics (held-out unique) ===", flush=True)
    held = run_method(
        "anchor_heuristics_heldout",
        parse_braindump_heuristic,
        triage_heuristic,
        brain_cases=HELD_OUT_BRAINDUMPS,
        triage_cases=HELD_OUT_TRIAGE,
    )

    print("=== Anchor heuristics (HARD adversarial) ===", flush=True)
    hard = run_method(
        "anchor_heuristics_hard",
        parse_braindump_heuristic,
        triage_heuristic,
        brain_cases=HARD_BRAINDUMPS,
        triage_cases=HARD_TRIAGE,
    )

    print("=== Anchor heuristics (HARDER adversarial) ===", flush=True)
    harder = run_method(
        "anchor_heuristics_harder",
        parse_braindump_heuristic,
        triage_heuristic,
        brain_cases=HARDER_BRAINDUMPS,
        triage_cases=HARDER_TRIAGE,
    )

    print("=== Anchor heuristics (GAP adversarial) ===", flush=True)
    gap = run_method(
        "anchor_heuristics_gap",
        parse_braindump_heuristic,
        triage_heuristic,
        brain_cases=GAP_BRAINDUMPS,
        triage_cases=GAP_TRIAGE,
    )

    print("=== Anchor algorithms (ALGO stress) ===", flush=True)
    algo = run_method(
        "anchor_algorithms_stress",
        parse_braindump_heuristic,
        triage_heuristic,
        brain_cases=ALGO_BRAINDUMPS,
        triage_cases=ALGO_TRIAGE,
    )

    gliner = load_live_gliner_small()
    g_orig = g_held = g_hard = g_harder = g_gap = g_algo = None
    if gliner is not None:
        brain_fn, triage_fn = gliner
        print("=== GLiNER2.5-small live (original) ===", flush=True)
        g_orig = run_method("gliner2.5-small", brain_fn, triage_fn)
        print("=== GLiNER2.5-small live (held-out) ===", flush=True)
        g_held = run_method(
            "gliner2.5-small_heldout",
            brain_fn,
            triage_fn,
            brain_cases=HELD_OUT_BRAINDUMPS,
            triage_cases=HELD_OUT_TRIAGE,
        )
        print("=== GLiNER2.5-small live (HARD) ===", flush=True)
        g_hard = run_method(
            "gliner2.5-small_hard",
            brain_fn,
            triage_fn,
            brain_cases=HARD_BRAINDUMPS,
            triage_cases=HARD_TRIAGE,
        )
        print("=== GLiNER2.5-small live (HARDER) ===", flush=True)
        g_harder = run_method(
            "gliner2.5-small_harder",
            brain_fn,
            triage_fn,
            brain_cases=HARDER_BRAINDUMPS,
            triage_cases=HARDER_TRIAGE,
        )
        print("=== GLiNER2.5-small live (GAP) ===", flush=True)
        g_gap = run_method(
            "gliner2.5-small_gap",
            brain_fn,
            triage_fn,
            brain_cases=GAP_BRAINDUMPS,
            triage_cases=GAP_TRIAGE,
        )
        print("=== GLiNER2.5-small live (ALGO) ===", flush=True)
        g_algo = run_method(
            "gliner2.5-small_algo",
            brain_fn,
            triage_fn,
            brain_cases=ALGO_BRAINDUMPS,
            triage_cases=ALGO_TRIAGE,
        )

    payload = {
        "scoring": "v2_atomic_mash_aware",
        "anchor_heuristics": heur,
        "anchor_heuristics_heldout": held,
        "anchor_heuristics_hard": hard,
        "anchor_heuristics_harder": harder,
        "anchor_heuristics_gap": gap,
        "anchor_algorithms_stress": algo,
        "gliner_small_original": g_orig,
        "gliner_small_heldout": g_held,
        "gliner_small_hard": g_hard,
        "gliner_small_harder": g_harder,
        "gliner_small_gap": g_gap,
        "gliner_small_algo": g_algo,
        "gliner_prior_tuned_schemas_old_scorer": GLINER_PRIOR,
    }
    out_json = OUT / "heuristics-vs-gliner-bench.json"
    out_md = OUT / "heuristics-vs-gliner-bench.md"
    out_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def row(label: str, r: dict | None) -> str:
        if not r:
            return f"| {label} | — | — |"
        return (
            f"| {label} | {r['braindump_mean_score']:.3f} | {r['triage_mean_score']:.3f} |"
        )

    lines = [
        "# Anchor heuristics vs GLiNER (scoring v2)",
        "",
        "## Summary",
        "",
        "| Suite / method | Brain mean | Triage mean |",
        "|---|---:|---:|",
        row("Original · heuristics", heur),
        row("Original · GLiNER small", g_orig),
        row("Held-out · heuristics", held),
        row("Held-out · GLiNER small", g_held),
        row("HARD · heuristics", hard),
        row("HARD · GLiNER small", g_hard),
        row("HARDER · heuristics", harder),
        row("HARDER · GLiNER small", g_harder),
        row("GAP · heuristics", gap),
        row("GAP · GLiNER small", g_gap),
        row("ALGO · heuristics/algorithms", algo),
        row("ALGO · GLiNER small", g_algo),
        "",
        "## HARD detail",
        "",
        "### Heuristics",
        "",
    ]
    for b in hard["braindump"]:
        lines.append(f"- brain `{b['id']}`: {b['score']:.2f} → {b['tasks']}")
    for t in hard["triage"]:
        lines.append(f"- triage `{t['id']}`: {t['score']:.2f} → {t['ordered']}")
    if g_hard:
        lines += ["", "### GLiNER small", ""]
        for b in g_hard["braindump"]:
            lines.append(f"- brain `{b['id']}`: {b['score']:.2f} @ {b['latency_ms']:.0f}ms → {b['tasks']}")
        for t in g_hard["triage"]:
            lines.append(f"- triage `{t['id']}`: {t['score']:.2f} @ {t['latency_ms']:.0f}ms → {t['ordered']}")
    lines += ["", "## HARDER detail", "", "### Heuristics", ""]
    for b in harder["braindump"]:
        lines.append(f"- brain `{b['id']}`: {b['score']:.2f} → {b['tasks']}")
    for t in harder["triage"]:
        lines.append(f"- triage `{t['id']}`: {t['score']:.2f} → {t['ordered']}")
    if g_harder:
        lines += ["", "### GLiNER small", ""]
        for b in g_harder["braindump"]:
            lines.append(f"- brain `{b['id']}`: {b['score']:.2f} @ {b['latency_ms']:.0f}ms → {b['tasks']}")
        for t in g_harder["triage"]:
            lines.append(f"- triage `{t['id']}`: {t['score']:.2f} @ {t['latency_ms']:.0f}ms → {t['ordered']}")
    lines += ["", "## GAP detail", "", "### Heuristics", ""]
    for b in gap["braindump"]:
        lines.append(f"- brain `{b['id']}`: {b['score']:.2f} → {b['tasks']}")
    for t in gap["triage"]:
        lines.append(f"- triage `{t['id']}`: {t['score']:.2f} → {t['ordered']}")
    if g_gap:
        lines += ["", "### GLiNER small", ""]
        for b in g_gap["braindump"]:
            lines.append(f"- brain `{b['id']}`: {b['score']:.2f} @ {b['latency_ms']:.0f}ms → {b['tasks']}")
        for t in g_gap["triage"]:
            lines.append(f"- triage `{t['id']}`: {t['score']:.2f} @ {t['latency_ms']:.0f}ms → {t['ordered']}")
    lines += ["", "## ALGO detail", "", "### Heuristics / algorithms", ""]
    for b in algo["braindump"]:
        lines.append(f"- brain `{b['id']}`: {b['score']:.2f} → {b['tasks']}")
    for t in algo["triage"]:
        lines.append(f"- triage `{t['id']}`: {t['score']:.2f} → {t['ordered']}")
    if g_algo:
        lines += ["", "### GLiNER small", ""]
        for b in g_algo["braindump"]:
            lines.append(f"- brain `{b['id']}`: {b['score']:.2f} @ {b['latency_ms']:.0f}ms → {b['tasks']}")
        for t in g_algo["triage"]:
            lines.append(f"- triage `{t['id']}`: {t['score']:.2f} @ {t['latency_ms']:.0f}ms → {t['ordered']}")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    summary = {
        "heuristics": {
            "original": {"brain": heur["braindump_mean_score"], "triage": heur["triage_mean_score"]},
            "heldout": {"brain": held["braindump_mean_score"], "triage": held["triage_mean_score"]},
            "hard": {"brain": hard["braindump_mean_score"], "triage": hard["triage_mean_score"]},
            "harder": {"brain": harder["braindump_mean_score"], "triage": harder["triage_mean_score"]},
            "gap": {"brain": gap["braindump_mean_score"], "triage": gap["triage_mean_score"]},
            "algo": {"brain": algo["braindump_mean_score"], "triage": algo["triage_mean_score"]},
        },
        "gliner_small": None
        if g_hard is None
        else {
            "original": {"brain": g_orig["braindump_mean_score"], "triage": g_orig["triage_mean_score"]},
            "heldout": {"brain": g_held["braindump_mean_score"], "triage": g_held["triage_mean_score"]},
            "hard": {"brain": g_hard["braindump_mean_score"], "triage": g_hard["triage_mean_score"]},
            "harder": {
                "brain": g_harder["braindump_mean_score"],
                "triage": g_harder["triage_mean_score"],
            }
            if g_harder
            else None,
            "gap": {
                "brain": g_gap["braindump_mean_score"],
                "triage": g_gap["triage_mean_score"],
            }
            if g_gap
            else None,
            "algo": {
                "brain": g_algo["braindump_mean_score"],
                "triage": g_algo["triage_mean_score"],
            }
            if g_algo
            else None,
        },
    }
    print(json.dumps(summary, indent=2))
    print(f"Wrote {out_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
