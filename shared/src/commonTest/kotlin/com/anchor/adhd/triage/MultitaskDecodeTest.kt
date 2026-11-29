package com.anchor.adhd.triage

import kotlin.test.Test
import kotlin.test.assertEquals

class MultitaskDecodeTest {
    @Test
    fun orphanIStartsSpan() {
        val offsets = listOf(0 to 0, 0 to 4, 5 to 9, 10 to 14, 0 to 0)
        val bio = intArrayOf(0, MultitaskLabels.BIO_I, MultitaskLabels.BIO_I, 0, 0)
        val spans = MultitaskDecode.decodeSpansFromBio(bio, offsets)
        assertEquals(listOf(0 to 9), spans)
    }

    @Test
    fun triageSortsUrgencyThenEffortThenLength() {
        val ordered =
            MultitaskDecode.triageOrder(
                listOf("long medium none xx", "a", "bb"),
            ) { title ->
                when (title) {
                    "a" -> "heavy" to "due_now"
                    "bb" -> "quick_win" to "due_now"
                    else -> "medium" to "none"
                }
            }
        assertEquals(listOf("bb", "a", "long medium none xx"), ordered)
    }
}
