package com.anchor.adhd.triage

/**
 * BERT WordPiece tokenizer (uncased) compatible with Hugging Face BertTokenizer
 * for `google/bert_uncased_*` checkpoints.
 */
class BertWordPieceTokenizer(
    private val vocab: Map<String, Int>,
    private val unkToken: String = "[UNK]",
    private val clsToken: String = "[CLS]",
    private val sepToken: String = "[SEP]",
    private val padToken: String = "[PAD]",
    private val maxLen: Int = MultitaskLabels.MAX_LEN,
) {
    val clsId: Int = vocab.getValue(clsToken)
    val sepId: Int = vocab.getValue(sepToken)
    val padId: Int = vocab.getValue(padToken)
    private val unkId: Int = vocab.getValue(unkToken)

    data class Encoding(
        val inputIds: LongArray,
        val attentionMask: LongArray,
        /** Char offsets into the original text; specials use (0,0). */
        val offsets: List<Pair<Int, Int>>,
    )

    fun encode(text: String): Encoding {
        val contentTokens = mutableListOf<String>()
        val contentOffsets = mutableListOf<Pair<Int, Int>>()

        for ((start, end, piece) in basicTokenizeWithSpans(text)) {
            val sub = wordPiece(piece)
            if (sub.isEmpty()) {
                contentTokens += unkToken
                contentOffsets += start to end
                continue
            }
            var cursor = start
            for ((idx, s) in sub.withIndex()) {
                val raw = if (s.startsWith("##")) s.removePrefix("##") else s
                val pieceEnd = if (idx == sub.lastIndex) end else (cursor + raw.length).coerceAtMost(end)
                contentTokens += s
                contentOffsets += cursor to pieceEnd
                cursor = pieceEnd
            }
        }

        val maxContent = (maxLen - 2).coerceAtLeast(0)
        val take = contentTokens.size.coerceAtMost(maxContent)

        val tokens = ArrayList<String>(take + 2)
        val offsets = ArrayList<Pair<Int, Int>>(take + 2)
        tokens += clsToken
        offsets += 0 to 0
        for (i in 0 until take) {
            tokens += contentTokens[i]
            offsets += contentOffsets[i]
        }
        tokens += sepToken
        offsets += 0 to 0

        val ids = LongArray(tokens.size) { i -> (vocab[tokens[i]] ?: unkId).toLong() }
        val mask = LongArray(tokens.size) { 1L }
        return Encoding(ids, mask, offsets)
    }

    private fun wordPiece(token: String): List<String> {
        if (token.isEmpty()) return emptyList()
        if (vocab.containsKey(token)) return listOf(token)
        val output = mutableListOf<String>()
        var start = 0
        while (start < token.length) {
            var end = token.length
            var cur: String? = null
            while (start < end) {
                val substr =
                    if (start > 0) "##" + token.substring(start, end)
                    else token.substring(start, end)
                if (vocab.containsKey(substr)) {
                    cur = substr
                    break
                }
                end--
            }
            if (cur == null) return emptyList()
            output += cur
            start = end
        }
        return output
    }

    companion object {
        fun fromVocabText(text: String, maxLen: Int = MultitaskLabels.MAX_LEN): BertWordPieceTokenizer {
            val normalized = text.replace("\r\n", "\n").replace('\r', '\n')
            val lines = normalized.split('\n').let { parts ->
                if (parts.isNotEmpty() && parts.last().isEmpty()) parts.dropLast(1) else parts
            }
            val vocab = LinkedHashMap<String, Int>(lines.size)
            lines.forEachIndexed { idx, line -> vocab[line] = idx }
            return BertWordPieceTokenizer(vocab, maxLen = maxLen)
        }

        internal fun basicTokenizeWithSpans(text: String): List<Triple<Int, Int, String>> {
            val out = mutableListOf<Triple<Int, Int, String>>()
            var i = 0
            while (i < text.length) {
                val ch = text[i]
                when {
                    ch.isWhitespace() -> i++
                    isPunctuation(ch) -> {
                        out += Triple(i, i + 1, ch.lowercaseChar().toString())
                        i++
                    }
                    else -> {
                        val start = i
                        i++
                        while (i < text.length && !text[i].isWhitespace() && !isPunctuation(text[i])) i++
                        out += Triple(start, i, text.substring(start, i).lowercase())
                    }
                }
            }
            return out
        }

        private fun isPunctuation(ch: Char): Boolean {
            if (ch.code in 33..47 || ch.code in 58..64 || ch.code in 91..96 || ch.code in 123..126) return true
            val type = ch.category
            return type == CharCategory.CONNECTOR_PUNCTUATION ||
                type == CharCategory.DASH_PUNCTUATION ||
                type == CharCategory.START_PUNCTUATION ||
                type == CharCategory.END_PUNCTUATION ||
                type == CharCategory.INITIAL_QUOTE_PUNCTUATION ||
                type == CharCategory.FINAL_QUOTE_PUNCTUATION ||
                type == CharCategory.OTHER_PUNCTUATION
        }
    }
}
