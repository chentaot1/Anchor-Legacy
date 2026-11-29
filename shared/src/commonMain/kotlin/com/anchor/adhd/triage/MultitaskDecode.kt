package com.anchor.adhd.triage

data class MultitaskLogits(
    /** [seq][3] */
    val bioLogits: Array<FloatArray>,
    /** [3] */
    val effortLogits: FloatArray,
    /** [3] */
    val urgencyLogits: FloatArray,
)

fun interface MultitaskLogitsRunner {
    fun run(inputIds: LongArray, attentionMask: LongArray): MultitaskLogits
}

object MultitaskDecode {
    private val stripSet = setOf(' ', ',', ';', '.', '/', '→', '·', '&', '-')

    fun argmax(logits: FloatArray): Int {
        var best = 0
        var bestV = logits[0]
        for (i in 1 until logits.size) {
            if (logits[i] > bestV) {
                bestV = logits[i]
                best = i
            }
        }
        return best
    }

    /** Decode BIO; orphan I-TASK starts a span (matches Python train/bench). */
    fun decodeSpansFromBio(
        bioIds: IntArray,
        offsets: List<Pair<Int, Int>>,
    ): List<Pair<Int, Int>> {
        val spans = mutableListOf<Pair<Int, Int>>()
        var i = 0
        while (i < bioIds.size) {
            val lab = bioIds[i]
            if (lab == MultitaskLabels.BIO_B || lab == MultitaskLabels.BIO_I) {
                val (a, b) = offsets[i]
                if (a == 0 && b == 0) {
                    i++
                    continue
                }
                val start = a
                var j = i + 1
                while (j < bioIds.size && bioIds[j] == MultitaskLabels.BIO_I) j++
                val end = offsets[j - 1].second
                if (end > start) spans += start to end
                i = j
            } else {
                i++
            }
        }
        return spans
    }

    fun tasksFromBio(
        text: String,
        bioLogits: Array<FloatArray>,
        offsets: List<Pair<Int, Int>>,
    ): List<String> {
        val bioIds = IntArray(bioLogits.size) { idx ->
            val (a, b) = offsets[idx]
            if (a == 0 && b == 0) MultitaskLabels.BIO_O else argmax(bioLogits[idx])
        }
        val tasks = mutableListOf<String>()
        for ((s, e) in decodeSpansFromBio(bioIds, offsets)) {
            val t = text.substring(s, e).trim { it in stripSet || it.isWhitespace() }
            if (t.length >= 2) tasks += t
        }
        val seen = LinkedHashSet<String>()
        val uniq = mutableListOf<String>()
        for (t in tasks) {
            val k = t.lowercase()
            if (seen.add(k)) uniq += t
        }
        return uniq
    }

    fun triageOrder(
        titles: List<String>,
        scoreOne: (String) -> Pair<String, String>,
    ): List<String> {
        data class Row(val urg: Int, val eff: Int, val len: Int, val title: String)
        return titles
            .map { title ->
                val (effort, urgency) = scoreOne(title)
                Row(
                    urg = -MultitaskLabels.urgencyRank(urgency),
                    eff = MultitaskLabels.effortRank(effort),
                    len = title.length,
                    title = title,
                )
            }
            .sortedWith(compareBy({ it.urg }, { it.eff }, { it.len }))
            .map { it.title }
    }
}

class MultitaskTriageClassifier(
    private val tokenizer: BertWordPieceTokenizer,
    private val runner: MultitaskLogitsRunner,
) {
    fun parseDump(text: String): List<String> {
        if (text.isBlank()) return emptyList()
        val enc = tokenizer.encode(text)
        val logits = runner.run(enc.inputIds, enc.attentionMask)
        return MultitaskDecode.tasksFromBio(text, logits.bioLogits, enc.offsets)
    }

    fun triage(titles: List<String>): List<String> {
        if (titles.isEmpty()) return emptyList()
        return MultitaskDecode.triageOrder(titles) { title ->
            val enc = tokenizer.encode(title)
            val logits = runner.run(enc.inputIds, enc.attentionMask)
            val effort = MultitaskLabels.EFFORT[MultitaskDecode.argmax(logits.effortLogits)]
            val urgency = MultitaskLabels.URGENCY[MultitaskDecode.argmax(logits.urgencyLogits)]
            effort to urgency
        }
    }
}
