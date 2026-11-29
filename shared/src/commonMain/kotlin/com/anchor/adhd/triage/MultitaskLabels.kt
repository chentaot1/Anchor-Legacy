package com.anchor.adhd.triage

object MultitaskLabels {
    const val MAX_LEN = 256

    val BIO = listOf("O", "B-TASK", "I-TASK")
    const val BIO_O = 0
    const val BIO_B = 1
    const val BIO_I = 2

    val EFFORT = listOf("quick_win", "medium", "heavy")
    val URGENCY = listOf("none", "soon", "due_now")

    fun effortRank(label: String): Int = when (label) {
        "quick_win" -> 0
        "medium" -> 1
        "heavy" -> 2
        else -> 1
    }

    fun urgencyRank(label: String): Int = when (label) {
        "none" -> 0
        "soon" -> 1
        "due_now" -> 2
        else -> 0
    }
}
