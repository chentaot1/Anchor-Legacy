package com.anchor.adhd.desktop.ai

import com.anchor.adhd.triage.BertWordPieceTokenizer
import java.nio.file.Path
import kotlin.io.path.exists
import kotlin.io.path.readText
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test

class BertWordPieceTokenizerParityTest {
    @Test
    fun matchesHuggingFaceFixtures() {
        val vocabPath =
            Path.of(
                System.getenv("ANCHOR_TINYBERT_ONNX")
                    ?: "C:\\opt\\cursor\\artifacts\\anchor-multitask-tinybert-onnx",
                "vocab.txt",
            )
        assumeTrue("ONNX vocab missing at $vocabPath", vocabPath.exists())
        val tok = BertWordPieceTokenizer.fromVocabText(vocabPath.readText())

        val cases =
            listOf(
                "call the pharmacy" to listOf(101L, 2655L, 1996L, 13882L, 102L),
                "Hello" to listOf(101L, 7592L, 102L),
                "RSVP to the wedding invite and draft thesis chapter three" to
                    listOf(101L, 12667L, 2615L, 2361L, 2000L, 1996L, 5030L, 13260L, 1998L, 4433L, 9459L, 3127L, 2093L, 102L),
            )
        for ((text, expected) in cases) {
            val enc = tok.encode(text)
            assertEquals("ids for: $text", expected, enc.inputIds.toList())
            assertTrue(enc.attentionMask.all { it == 1L })
            assertEquals(0 to 0, enc.offsets.first())
            assertEquals(0 to 0, enc.offsets.last())
        }
    }

    @Test
    fun onnxEngineParsesDumpWhenBundlePresent() {
        val dir = MultitaskOnnxEngine.defaultBundleDir()
        assumeTrue("ONNX bundle missing at $dir", dir.resolve("multitask_tinybert.onnx").exists())
        assertTrue(MultitaskOnnxEngine.verifyManifest(dir))
        assertTrue(MultitaskOnnxEngine.tryLoad(dir))
        val tasks = MultitaskOnnxEngine.parseDump("call the pharmacy and finish the thesis chapter")
        assertTrue(tasks != null && tasks.isNotEmpty())
        MultitaskOnnxEngine.unload()
    }
}
