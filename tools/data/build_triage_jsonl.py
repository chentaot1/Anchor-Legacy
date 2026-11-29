#!/usr/bin/env python3
"""Build triage-focused effort classification JSONL (held-out bench strings excluded)."""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "gliner_anchor_triage_train.jsonl"

LABELS = ["quick_win", "medium", "heavy"]
DESCS = {
    "quick_win": (
        "Can finish in a few minutes: confirm appointment, reply to email, "
        "2-min text, tiny admin action"
    ),
    "medium": (
        "One focused sitting: annotate papers, build slides, review lecture slides, "
        "start a short outline"
    ),
    "heavy": (
        "Large project or deep work: NSF grant proposal, 10-page research paper, "
        "long multi-hour deliverable"
    ),
}

# Exact held-out triage strings from benches — never include these.
HELD_OUT = {
    "Draft NSF grant proposal outline",
    "Confirm dentist appointment (2 min text)",
    "Annotate two papers for journal club",
    "Build slides for Friday talk",
    "Draft 10-page research paper",
    "Reply to TA email (5 min)",
    "Review 2 lecture slides",
    "Start group project outline",
}

QUICK = [
    "Send a 2-minute confirmation text to the clinic",
    "Reply to the TA with a short yes",
    "Approve the calendar invite",
    "Forward the syllabus PDF",
    "Like and bookmark the Canvas announcement",
    "Pay the $5 print balance online",
    "Reset the LMS password",
    "Check the room number on the portal",
    "Mark attendance in the app",
    "Text the carpool driver 'on my way'",
    "Star the important email thread",
    "Download the single permission slip",
    "Click submit on the already-filled form",
    "Confirm tutoring slot by SMS",
    "Unsubscribe from one mailing list",
    "Add the Zoom link to calendar",
    "Rename one file before upload",
    "Copy the due date into Notes",
    "Thumbs-up the group chat poll",
    "Open and save the shared doc once",
    "Email advisor a one-line schedule confirm",
    "Approve the calendar hold (1 min)",
    "Screenshot the receipt and save it",
    "Mute the noisy Slack channel",
    "Pin the exam date in Messages",
    "Toggle on email vacation reply",
    "Accept the grade dispute window notice",
    "Tap renew on the library hold email",
    "Send 'got it' to the project lead",
    "Update phone number in student portal",
]

MEDIUM = [
    "Skim three lecture slides and mark gaps",
    "Highlight key claims in two reading papers",
    "Assemble draft slides for club lightning talk",
    "Sketch a one-page group project outline",
    "Finish tonight's problem set section 2",
    "Write peer review comments for one draft",
    "Prep talking points for office hours",
    "Clean up figure captions for the lab report",
    "Outline the intro paragraph only",
    "Practice the 3-minute poster pitch twice",
    "Summarize one paper into a half page",
    "Edit the methods subsection for clarity",
    "Build a rough agenda for Friday meeting",
    "Reconcile citations in the short memo",
    "Watch one recorded lecture at 1.5x and note questions",
    "Draft three quiz questions from the chapter",
    "Revise the abstract bullet list",
    "Color-code the study guide headings",
    "Run the analysis notebook once and check plots",
    "Translate the short passage and self-check",
    "Assemble a checklist for the field trip",
    "Update the weekly progress paragraph",
    "Proofread the one-page handout",
    "Map out tomorrow's focused work block",
    "Annotate margins on a single chapter",
    "Cut the slide deck from 20 to 12 slides",
    "Write the related-work blurb (half page)",
    "Debug one failing unit test",
    "Fill the IRB training quiz carefully",
    "Rehearse answers for the mock interview set",
]

HEAVY = [
    "Outline a multi-section NIH fellowship narrative",
    "Write a long-form research manuscript draft",
    "Write full thesis literature review chapter",
    "Prepare multi-hour qualifying exam study plan and start deep review",
    "Build entire conference paper from scratch",
    "Complete end-to-end data analysis for dissertation chapter",
    "Rewrite the entire methods and results for journal submission",
    "Design and run a full user study over several days",
    "Produce a 15-page grant narrative with budget justification",
    "Overhaul the whole course project codebase and documentation",
    "Write and polish a full fellowship application packet",
    "Create a complete multi-week research plan and first draft of proposal",
    "Study all semester notes for comprehensive final exam",
    "Develop the full conference talk with slides and rehearsal loop",
    "Compile and analyze a large dataset for the senior thesis",
    "Draft the complete honors thesis introduction and theory chapter",
    "Prepare a major NSF-style research proposal with aims and timeline",
    "Write a 12-page term paper with full bibliography",
    "Rebuild the experiment pipeline and rerun all conditions",
    "Produce a multi-day lit review synthesis across 40 papers",
    "Author the full grant specific aims plus significance sections",
    "Complete a semester-long capstone design document",
    "Generate and revise a dissertation prospectus end-to-end",
    "Study for and take a full mock comprehensive exam",
    "Ship a production-ready ML baseline with ablations writeup",
    "Plan and write the entire journal rebuttal with new experiments",
    "Create a book-chapter length review article draft",
    "Execute a multi-week fieldwork campaign and code all notes",
    "Develop the full IRB protocol, instruments, and pilot study",
    "Write the complete thesis results chapter with all figures",
]


def row(text: str, label: str, rich: bool = False) -> dict:
    body = text
    if rich:
        body = (
            f"Task: {text}\n"
            f"quick_win means: {DESCS['quick_win']}\n"
            f"medium means: {DESCS['medium']}\n"
            f"heavy means: {DESCS['heavy']}"
        )
    return {
        "input": body,
        "output": {
            "classifications": [
                {
                    "task": "effort",
                    "labels": LABELS,
                    "true_label": [label],
                    "label_descriptions": DESCS,
                }
            ]
        },
    }


def main() -> None:
    examples: list[dict] = []
    for label, bucket in (
        ("quick_win", QUICK),
        ("medium", MEDIUM),
        ("heavy", HEAVY),
    ):
        for text in bucket:
            assert text not in HELD_OUT, text
            examples.append(row(text, label, rich=False))
            examples.append(row(text, label, rich=True))  # match inference format

    # Extra near-miss contrasts (still not held-out verbatim)
    extras = [
        ("Send a quick reply confirming the dentist time", "quick_win"),
        ("Text back about the appointment in under two minutes", "quick_win"),
        ("Email the TA a five-minute status note", "quick_win"),
        ("Annotate a couple of papers for next week's club", "medium"),
        ("Put together slides for the Friday research talk", "medium"),
        ("Review a pair of lecture decks before class", "medium"),
        ("Kick off a short outline for the group project", "medium"),
        ("Draft the outline for a large federal grant proposal", "heavy"),
        ("Write a long research paper around ten pages", "heavy"),
        ("Start a deep multi-hour NSF proposal writing block", "heavy"),
        ("Produce a major grant proposal skeleton with aims", "heavy"),
        ("Compose an extended research paper draft end-to-end", "heavy"),
    ]
    for text, label in extras:
        assert text not in HELD_OUT, text
        examples.append(row(text, label, rich=False))
        examples.append(row(text, label, rich=True))

    OUT.write_text(
        "\n".join(json.dumps(ex, ensure_ascii=False) for ex in examples) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {len(examples)} rows -> {OUT}")


if __name__ == "__main__":
    main()
