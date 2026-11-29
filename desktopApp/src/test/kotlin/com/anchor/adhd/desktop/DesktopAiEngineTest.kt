package com.anchor.adhd.desktop

import com.anchor.adhd.desktop.ai.DesktopAiEngine
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class DesktopAiEngineTest {
    @Test
    fun courseworkFallback_startsWithAssignmentInsteadOfRepeatingWholeTask() {
        val steps = DesktopAiEngine.generateMicroSteps("complete language course written assignments")
        assertTrue(steps.first().contains("language course"))
        assertTrue(steps.any { it.contains("exercise") })
        assertFalse(steps.any { it.contains("dishes") || it.contains("failing test") })
        assertFalse(steps.first().startsWith("Just complete"))
    }

    @Test
    fun breakdownParser_rejectsPromptPlaceholdersAndIncompleteJson() {
        val granularity = DesktopAiEngine.DesktopBreakdownGranularity.NORMAL
        assertTrue(DesktopAiEngine.parseBreakdownSteps(
            """{"steps":["Step 1","Step 2","Step 3"],"next_action":"Step 1","minutes_estimate":[2,10,15]}""",
            granularity,
        ).isEmpty())
        assertTrue(DesktopAiEngine.parseBreakdownSteps(
            """{"steps":["Open the worksheet","Read the instructions","Answer one question"],"next_action":"Open the worksheet"""",
            granularity,
        ).isEmpty())
    }

    @Test
    fun breakdownParser_checksStarterAndDurationConsistency() {
        val valid = """{"steps":["Open the worksheet","Read the instructions","Answer one question"],"next_action":"Open the worksheet","minutes_estimate":[2,3,5]}"""
        val granularity = DesktopAiEngine.DesktopBreakdownGranularity.NORMAL
        assertEquals(3, DesktopAiEngine.parseBreakdownSteps(valid, granularity).size)
        assertTrue(DesktopAiEngine.parseBreakdownSteps(valid, granularity, "Open unrelated materials").isEmpty())
        assertTrue(DesktopAiEngine.parseBreakdownSteps(valid.replace("\"next_action\":\"Open the worksheet\"", "\"next_action\":\"Step 1\""), granularity).isEmpty())
        assertTrue(DesktopAiEngine.parseBreakdownSteps(valid.replace("[2,3,5]", "[2,3]"), granularity).isEmpty())
        assertTrue(DesktopAiEngine.parseBreakdownSteps(valid.replace("[2,3,5]", "[20,3,5]"), granularity).isEmpty())
        assertEquals(3, DesktopAiEngine.parseBreakdownSteps(
            """{"steps":["Open the worksheet","Read the instructions","Answer one question"]}""",
            granularity,
        ).size)
    }

    @Test
    fun breakdownParser_acceptsSevenStepsForDeepStructure() {
        val result = """{"steps":["Open the worksheet","Read the directions","Find the first unanswered question","Draft its answer","Check spelling","Correct one mistake","Save the answer"],"next_action":"Open the worksheet","minutes_estimate":[2,3,2,5,3,2,1]}"""
        assertEquals(7, DesktopAiEngine.parseBreakdownSteps(result, DesktopAiEngine.DesktopBreakdownGranularity.SPICY).size)
        assertTrue(DesktopAiEngine.parseBreakdownSteps(result, DesktopAiEngine.DesktopBreakdownGranularity.NORMAL).isEmpty())
    }

    @Test
    fun generatesWritingMicroSteps() {
        val steps = DesktopAiEngine.generateMicroSteps("Write project essay introduction")
        assertTrue(steps.isNotEmpty())
        assertTrue(steps.any { it.contains("blank document", ignoreCase = true) })
    }

    @Test
    fun generatesCodingMicroSteps() {
        val steps = DesktopAiEngine.generateMicroSteps("Fix Kotlin null pointer bug in service")
        assertTrue(steps.isNotEmpty())
        assertTrue(steps.any { it.contains("reproduce", ignoreCase = true) || it.contains("test", ignoreCase = true) })
    }

    @Test
    fun generatesCleaningMicroSteps() {
        val steps = DesktopAiEngine.generateMicroSteps("Clean the messy kitchen dishes")
        assertTrue(steps.isNotEmpty())
        assertTrue(steps.any { it.contains("wash", ignoreCase = true) })
        assertTrue(steps.any { it.contains("rinse", ignoreCase = true) })
        assertFalse(steps.any { it.contains("trash", ignoreCase = true) })
    }

    @Test
    fun parseBrainDump_splitsMultilineNotes() {
        val dump =
            """
            - Reply to professor about deadline
            - Finish problem set 3
            - Take out recycling
            """.trimIndent()

        val parsed = DesktopAiEngine.parseBrainDump(dump)
        assertEquals(3, parsed.size)
        assertEquals("Reply to professor about deadline", parsed[0])
        assertEquals("Finish problem set 3", parsed[1])
        assertEquals("Take out recycling", parsed[2])
    }

    @Test
    fun extractJson_stripsThinkingAndExtractsBraces() {
        val raw =
            """
            <think>
            User wants a task breakdown. Let's make sure step 1 is physical.
            </think>
            Here is the JSON:
            {"steps":["Step 1","Step 2"],"next_action":"Step 1","minutes_estimate":[5,10]}
            <|im_end|>
            """.trimIndent()

        val json = DesktopAiEngine.extractJson(raw)
        assertNotNull(json)
        assertTrue(json!!.startsWith("{"))
        assertTrue(json.endsWith("}"))
        assertFalse(json.contains("<think>"))
        assertTrue(json.contains("\"steps\""))
    }

    @Test
    fun cleanOutput_stripsSpecialTokens() {
        val raw = "<s>Hello world! Take a breath.<|im_end|><|endoftext|></s>"
        val cleaned = DesktopAiEngine.cleanOutput(raw)
        assertEquals("Hello world! Take a breath.", cleaned)
    }

    @Test
    fun generateMicroStepsAsync_fallsBackInstantlyWhenModelNotReady() =
        runTest {
            val steps = DesktopAiEngine.generateMicroStepsAsync("Write chapter 2 review")
            assertTrue(steps.isNotEmpty())
            assertTrue(steps.any { it.contains("blank document", ignoreCase = true) })
        }

    @Test
    fun parseBrainDumpAsync_fallsBackInstantlyWhenModelNotReady() =
        runTest {
            val dump = "clean room; finish essay; call mom"
            val parsed = DesktopAiEngine.parseBrainDumpAsync(dump)
            assertEquals(3, parsed.size)
            assertEquals("clean room", parsed[0])
        }

    @Test
    fun parseBrainDump_splitsMessyProseConnectors() {
        val dump =
            "brain is foggy — need to renew parking permit, message group for presentation slides, " +
                "print poster for fair, and somehow start the lit review, also water plants later maybe"
        val parsed = DesktopAiEngine.parseBrainDump(dump)
        assertTrue(parsed.size >= 4)
        assertTrue(parsed.any { it.contains("parking", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("slides", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("poster", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("lit review", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("plants", ignoreCase = true) })
    }

    @Test
    fun parseBrainDump_splitsHeldOutNightShiftProse() {
        val dump =
            "ok post-shift spiral: chart the last two vitals I forgot, text charge nurse that I covered " +
                "bay 4, refill my badge battery, then somehow rewrite the incident note before bed, " +
                "also toss scrubs in the wash later"
        val parsed = DesktopAiEngine.parseBrainDump(dump)
        assertTrue(parsed.size >= 4)
        assertTrue(parsed.any { it.contains("vitals", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("charge nurse", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("badge", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("incident", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("scrubs", ignoreCase = true) })
    }

    @Test
    fun triageTasksHeuristic_putsRsvpBeforeThesis() {
        val ordered =
            DesktopAiEngine.triageTasksHeuristic(
                listOf(
                    "Write thesis methods chapter draft",
                    "RSVP to roommate's birthday text (1 min)",
                    "Fold laundry from dryer",
                ),
            )
        assertEquals("RSVP to roommate's birthday text (1 min)", ordered.first())
        assertEquals("Write thesis methods chapter draft", ordered.last())
    }

    @Test
    fun parseBrainDump_splitsHardRunOnWithoutCommas() {
        val dump =
            "before I forget I have to drop the lease renewal in the lobby mailbox " +
                "after that pick up Dexter from daycare by 5:40 " +
                "if there's time swing by the pharmacy for the steroid cream " +
                "and somehow open the FAFSA tab I've been avoiding " +
                "oh and water the basil so it doesn't die again"
        val parsed = DesktopAiEngine.parseBrainDump(dump)
        assertTrue(parsed.size >= 4)
        assertTrue(parsed.any { it.contains("lease", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("Dexter", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("pharmacy", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("FAFSA", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("basil", ignoreCase = true) })
        assertTrue(parsed.none { it.contains("research", ignoreCase = true) && it.contains("development", ignoreCase = true).not() && it == "research" })
    }

    @Test
    fun parseBrainDump_keepsResearchAndDevelopmentTogether() {
        val dump =
            "why is everything due Monday??? like do I finish the research and development writeup " +
                "for Capstone or do I finally book the DMV road test " +
                "wait also did I ever send Grandma the birthday photo"
        val parsed = DesktopAiEngine.parseBrainDump(dump)
        assertTrue(parsed.any { it.contains("research and development", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("DMV", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("Grandma", ignoreCase = true) })
    }

    @Test
    fun triageTasksHeuristic_defersVagueShortTitles() {
        val ordered =
            DesktopAiEngine.triageTasksHeuristic(
                listOf(
                    "Ship",
                    "Send the one-line 'yes I'll bring cups' reply in the group chat about Saturday",
                    "Outline",
                ),
            )
        assertTrue(ordered.first().contains("cups", ignoreCase = true))
    }

    @Test
    fun parseBrainDump_keepsTrialAndErrorAndSplitsDiscourseConnectors() {
        val dump =
            "need to document the trial and error notes from lab, " +
                "sign the terms and conditions for the coworking desk, " +
                "jot pros and cons of switching ISPs, " +
                "and mail Nana her care package"
        val parsed = DesktopAiEngine.parseBrainDump(dump)
        assertTrue(parsed.any { it.contains("trial and error", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("terms and conditions", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("pros and cons", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("Nana", ignoreCase = true) })
    }

    @Test
    fun parseBrainDump_splitsAsWellAsBtwAndAmpersandNumbered() {
        val discourse =
            "gotta renew the library card as well as drop off the dry cleaning " +
                "not to mention schedule the furnace tune-up " +
                "on top of that refill the metro card " +
                "meanwhile text Pat the gate code " +
                "btw cancel the unused Adobe seat " +
                "afterwards water the succulents"
        val d = DesktopAiEngine.parseBrainDump(discourse)
        assertTrue(d.size >= 5)
        assertTrue(d.any { it.contains("library", ignoreCase = true) })
        assertTrue(d.any { it.contains("dry cleaning", ignoreCase = true) })
        assertTrue(d.any { it.contains("furnace", ignoreCase = true) })
        assertTrue(d.any { it.contains("Adobe", ignoreCase = true) })
        assertTrue(d.any { it.contains("succulents", ignoreCase = true) })

        val amp =
            DesktopAiEngine.parseBrainDump(
                "tonight: buy cat litter & return the HDMI cable to Best Buy & " +
                    "1) charge the camera battery 2) export weekend photos 3) upload to Drive",
            )
        assertTrue(amp.size >= 5)
        assertTrue(amp.any { it.contains("litter", ignoreCase = true) })
        assertTrue(amp.any { it.contains("HDMI", ignoreCase = true) })
        assertTrue(amp.any { it.contains("camera", ignoreCase = true) })
        assertTrue(amp.any { it.contains("photos", ignoreCase = true) })
        assertTrue(amp.any { it.contains("Drive", ignoreCase = true) })
    }

    @Test
    fun parseBrainDump_protectsAlsoKnownAsQuotesAndEmDashes() {
        val aka =
            DesktopAiEngine.parseBrainDump(
                "rename the repo also known as legacy-monolith before the audit " +
                    "if the dryer beeps then fold the towels " +
                    "and file the 1099 for the freelance gig",
            )
        assertTrue(aka.any { it.contains("also known as", ignoreCase = true) })
        assertTrue(aka.any { it.contains("towels", ignoreCase = true) })
        assertTrue(aka.any { it.contains("1099", ignoreCase = true) })

        val em =
            DesktopAiEngine.parseBrainDump(
                "brain mush — ship the hotfix — text Sam 'yes and thanks' — " +
                    "pick up Rx — skim the IRB amendment",
            )
        assertTrue(em.size >= 4)
        assertTrue(em.any { it.contains("hotfix", ignoreCase = true) })
        assertTrue(em.any { it.contains("Sam", ignoreCase = true) && it.contains("yes and thanks", ignoreCase = true) })
        assertTrue(em.any { it.contains("Rx", ignoreCase = true) })
        assertTrue(em.any { it.contains("IRB", ignoreCase = true) })
    }

    @Test
    fun parseBrainDump_keepsNinthTaskBeyondFormerCap() {
        val dump =
            "pay rent, tip the barista, floss, lock the bike, " +
                "feed the sourdough, book optometrist, defrost chicken, " +
                "update resume, water the fern"
        val parsed = DesktopAiEngine.parseBrainDump(dump)
        assertTrue(parsed.size >= 9)
        assertTrue(parsed.any { it.contains("fern", ignoreCase = true) })
    }

    @Test
    fun triageTasksHeuristic_demotesQuickVerbsOnHeavyDeliverables() {
        val emailHeavy =
            DesktopAiEngine.triageTasksHeuristic(
                listOf(
                    "Email the board a 40-page compliance memo with redlines",
                    "Hang the wet towel",
                    "Reply-all with the full Q3 OKR packet annotated",
                    "Wipe the stove knob",
                ),
            )
        assertTrue(emailHeavy.first().contains("towel", ignoreCase = true) || emailHeavy.first().contains("stove", ignoreCase = true))
        assertTrue(
            emailHeavy.last().contains("memo", ignoreCase = true) ||
                emailHeavy.last().contains("OKR", ignoreCase = true) ||
                emailHeavy.last().contains("packet", ignoreCase = true),
        )

        val callHeavy =
            DesktopAiEngine.triageTasksHeuristic(
                listOf(
                    "Call vendors for kitchen remodel quotes and compare three sealed bids",
                    "Flip the porch light off",
                    "Rewrite the methods appendix from scratch",
                    "Hang the towel",
                ),
            )
        assertTrue(callHeavy.first().contains("towel", ignoreCase = true) || callHeavy.first().contains("porch", ignoreCase = true))
        assertTrue(
            callHeavy.last().contains("remodel", ignoreCase = true) ||
                callHeavy.last().contains("appendix", ignoreCase = true),
        )

        val minuteHeavy =
            DesktopAiEngine.triageTasksHeuristic(
                listOf(
                    "Block a 90-minute deep-work window to rewrite the entire lit review",
                    "Tap the doorbell camera reset",
                    "Assemble the annual budget spreadsheet from twelve CSVs",
                    "Toss the junk mail",
                ),
            )
        assertTrue(
            minuteHeavy.first().contains("junk", ignoreCase = true) ||
                minuteHeavy.first().contains("doorbell", ignoreCase = true),
        )
        assertFalse(minuteHeavy.first().contains("lit review", ignoreCase = true))
    }

    @Test
    fun triageTasksHeuristic_ranksMicroChoresBeforeYardWork() {
        val ordered =
            DesktopAiEngine.triageTasksHeuristic(
                listOf(
                    "Rinse every coffee mug in the drying rack by the window sill",
                    "Yard gate latch fix",
                    "Set out clothes",
                ),
            )
        assertTrue(
            ordered.first().contains("rinse", ignoreCase = true) ||
                ordered.first().contains("clothes", ignoreCase = true),
        )
        assertTrue(ordered.last().contains("Yard", ignoreCase = true) || ordered.last().contains("gate", ignoreCase = true))
    }

    @Test
    fun parseBrainDump_dropsNegationsStripsParensAndNarrative() {
        val negation =
            DesktopAiEngine.parseBrainDump(
                "don't rewrite the whole thesis intro, just patch the citation errors, " +
                    "don't buy another notebook, refill the printer ink, " +
                    "and actually text Jordan I'm running late",
            )
        assertTrue(negation.none { it.contains("don't", ignoreCase = true) || it.contains("do not", ignoreCase = true) })
        assertTrue(negation.any { it.contains("citation", ignoreCase = true) })
        assertTrue(negation.any { it.contains("printer", ignoreCase = true) })
        assertTrue(negation.any { it.contains("Jordan", ignoreCase = true) })

        val paren =
            DesktopAiEngine.parseBrainDump(
                "ugh (and I know I said this yesterday about being overwhelmed) " +
                    "file the travel reimbursement, update the lab wiki homepage, " +
                    "water the office plant by the window",
            )
        assertTrue(paren.none { it.contains("overwhelmed", ignoreCase = true) })
        assertTrue(paren.any { it.contains("reimbursement", ignoreCase = true) })
        assertTrue(paren.any { it.contains("wiki", ignoreCase = true) })

        val narrative =
            DesktopAiEngine.parseBrainDump(
                "so yesterday my advisor went on this whole tangent about funding, " +
                    "which was exhausting, anyway I still need to submit the IRB revision, " +
                    "email the cohort about the survey link, pick up the printed posters, " +
                    "and somehow start the codebook",
            )
        assertTrue(narrative.none { it.contains("exhausting", ignoreCase = true) })
        assertTrue(narrative.any { it.contains("IRB", ignoreCase = true) })
        assertTrue(narrative.any { it.contains("codebook", ignoreCase = true) })
    }

    @Test
    fun parseBrainDump_splitsGapDiscourseAndAdnTypo() {
        val discourse =
            DesktopAiEngine.parseBrainDump(
                "pay the electric bill speaking of which renew car insurance " +
                    "while I'm at it schedule the oil change " +
                    "come to think of it return the library book",
            )
        assertTrue(discourse.size >= 4)
        assertTrue(discourse.any { it.contains("electric", ignoreCase = true) })
        assertTrue(discourse.any { it.contains("insurance", ignoreCase = true) })
        assertTrue(discourse.any { it.contains("oil change", ignoreCase = true) })
        assertTrue(discourse.any { it.contains("library", ignoreCase = true) })

        val typos =
            DesktopAiEngine.parseBrainDump(
                "i need renew parkng permit real quick though drop Amazon package at lobby " +
                    "adn finish chem worksheet before lab " +
                    "in addition cancel the free trial",
            )
        assertTrue(typos.size >= 3)
        assertTrue(typos.any { it.contains("parkng", ignoreCase = true) || it.contains("permit", ignoreCase = true) })
        assertTrue(typos.any { it.contains("Amazon", ignoreCase = true) })
        assertTrue(typos.any { it.contains("chem", ignoreCase = true) })
        assertTrue(typos.any { it.contains("trial", ignoreCase = true) })
    }

    @Test
    fun mergeBrainDumpCandidates_prefersAtomicOverMegaBlob() {
        val mega = listOf("grab oat milk when you pass the corner store on the way to drop the lease at the office")
        val atomic = listOf("grab oat milk", "drop the lease at the office")
        val merged = DesktopAiEngine.mergeBrainDumpCandidates(mega, atomic)
        assertTrue(merged.size >= 2)
        assertTrue(merged.any { it.contains("oat milk", ignoreCase = true) })
        assertTrue(merged.any { it.contains("lease", ignoreCase = true) })
        assertTrue(merged.none { it.split(Regex("\\s+")).size > 16 })
    }

    @Test
    fun mergeBrainDumpCandidates_fillsMissingFromSecondary() {
        val primary = listOf("submit the IRB revision", "pick up the printed posters")
        val secondary = listOf("submit the IRB revision", "email the cohort", "start the codebook")
        val merged = DesktopAiEngine.mergeBrainDumpCandidates(primary, secondary)
        assertTrue(merged.any { it.contains("cohort", ignoreCase = true) })
        assertTrue(merged.any { it.contains("codebook", ignoreCase = true) })
        assertTrue(merged.any { it.contains("posters", ignoreCase = true) })
    }

    @Test
    fun parseBrainDump_repairsSingleClauseTwoIntents() {
        val parsed =
            DesktopAiEngine.parseBrainDump(
                "grab oat milk when you pass the corner store on the way to drop the lease at the office",
            )
        assertTrue(parsed.size >= 2)
        assertTrue(parsed.any { it.contains("oat milk", ignoreCase = true) })
        assertTrue(parsed.any { it.contains("lease", ignoreCase = true) })
    }

    @Test
    fun triageTasksHeuristic_ranksLookalikeChoresByFeatures() {
        val ordered =
            DesktopAiEngine.triageTasksHeuristic(
                listOf(
                    "Straighten every pair of shoes lined up along the front hallway wall",
                    "Reorganize spice",
                    "Sort recycling downstairs",
                    "Scrub baseboards",
                ),
            )
        assertTrue(ordered.first().contains("Straighten", ignoreCase = true) || ordered.first().contains("Scrub", ignoreCase = true))
        assertTrue(
            ordered.last().contains("Reorganize", ignoreCase = true) ||
                ordered.last().contains("Sort recycling", ignoreCase = true),
        )
    }

    @Test
    fun triageTasksHeuristic_demotesLongEmailAndBoostsDueSoon() {
        val lying =
            DesktopAiEngine.triageTasksHeuristic(
                listOf(
                    "Email everyone the full project update covering risks blockers and next steps",
                    "Align the desk chair",
                    "Draft the literature synthesis for chapter two",
                    "Center the mousepad",
                ),
            )
        assertTrue(
            lying.first().contains("Align", ignoreCase = true) ||
                lying.first().contains("Center", ignoreCase = true),
        )
        assertFalse(lying.first().startsWith("Email"))

        val urgent =
            DesktopAiEngine.triageTasksHeuristic(
                listOf(
                    "Rewrite thesis discussion section from scratch",
                    "Skim 8 pages for tomorrow's quiz (due 9am)",
                    "Organize five years of tax folders",
                    "Put the cup in the sink",
                ),
            )
        assertTrue(urgent.first().contains("quiz", ignoreCase = true) || urgent.first().contains("due", ignoreCase = true))
        assertTrue(urgent.last().contains("thesis", ignoreCase = true))

        val message =
            DesktopAiEngine.triageTasksHeuristic(
                listOf(
                    "Message the whole channel a status writeup of sprint goals and risks",
                    "Zip the hoodie",
                    "Prepare the conference travel spreadsheet with hotel options",
                    "Untie one shoe",
                ),
            )
        assertTrue(
            message.first().contains("Zip", ignoreCase = true) ||
                message.first().contains("Untie", ignoreCase = true),
        )
        assertFalse(message.first().startsWith("Message"))
    }

    @Test
    fun triageTasksAsync_sortsByShortestQuickWinsWhenModelNotReady() =
        runTest {
            val tasks = listOf("Write entire research manuscript", "Email Dave", "Fix typo")
            val triaged = DesktopAiEngine.triageTasksAsync(tasks)
            assertEquals("Email Dave", triaged.first())
            assertEquals("Write entire research manuscript", triaged.last())
        }

    @Test
    fun replanTasksAsync_splitsRecommendedAndDeferredWhenModelNotReady() =
        runTest {
            val missed = listOf("Task 1", "Task 2", "Task 3", "Task 4")
            val (rec, deferred) = DesktopAiEngine.replanTasksAsync(missed)
            assertEquals(2, rec.size)
            assertEquals(2, deferred.size)
            assertEquals("Task 1", rec[0])
            assertEquals("Task 3", deferred[0])
        }

    @Test
    fun chatTurnAsync_returnsGroundedFallbackWhenModelNotReady() =
        runTest {
            val resp = DesktopAiEngine.chatTurnAsync("Energy: LOW", "I feel overwhelmed")
            assertTrue(resp.isNotEmpty())
            assertTrue(resp.contains("Anchor", ignoreCase = true) || resp.contains("breath", ignoreCase = true))
        }
}
