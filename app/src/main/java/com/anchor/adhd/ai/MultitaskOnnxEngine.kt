package com.anchor.adhd.ai

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import com.anchor.adhd.triage.BertWordPieceTokenizer
import com.anchor.adhd.triage.MultitaskLogits
import com.anchor.adhd.triage.MultitaskLogitsRunner
import com.anchor.adhd.triage.MultitaskTriageClassifier
import java.io.File
import java.nio.LongBuffer
import java.security.MessageDigest
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long

/**
 * Android ONNX Runtime host for multitask TinyBERT dump/triage.
 * Bundle lives under filesDir/models/tinybert-onnx/.
 */
object MultitaskOnnxEngine {
    const val BUNDLE_DIR_NAME = "tinybert-onnx"
    const val ONNX_FILENAME = "multitask_tinybert.onnx"

    @Volatile
    private var classifier: MultitaskTriageClassifier? = null

    @Volatile
    private var session: OrtSession? = null

    fun isReady(): Boolean = classifier != null

    fun bundleDir(context: Context): File =
        context.filesDir.resolve("models/$BUNDLE_DIR_NAME").apply { mkdirs() }

    fun unload() {
        synchronized(this) {
            classifier = null
            session?.close()
            session = null
        }
    }

    fun tryLoad(context: Context): Boolean {
        val dir = bundleDir(context)
        val onnx = File(dir, ONNX_FILENAME)
        val vocab = File(dir, "vocab.txt")
        if (!onnx.exists() || !vocab.exists()) return false
        if (!verifyManifest(dir)) return false
        return try {
            synchronized(this) {
                unload()
                val environment = OrtEnvironment.getEnvironment()
                val sess = environment.createSession(onnx.absolutePath, OrtSession.SessionOptions())
                val tokenizer = BertWordPieceTokenizer.fromVocabText(vocab.readText())
                classifier = MultitaskTriageClassifier(tokenizer, Runner(environment, sess))
                session = sess
                true
            }
        } catch (_: Exception) {
            unload()
            false
        }
    }

    fun parseDump(text: String): List<String>? = classifier?.parseDump(text)

    fun triage(titles: List<String>): List<String>? = classifier?.triage(titles)

    fun verifyManifest(dir: File): Boolean {
        val manifest = File(dir, "MANIFEST.json")
        if (!manifest.exists()) return true
        return try {
            val root = Json.parseToJsonElement(manifest.readText()).jsonObject
            val files = root.getValue("files").jsonObject
            for ((name, metaEl) in files) {
                val meta = metaEl.jsonObject
                val expectedBytes = meta.getValue("bytes").jsonPrimitive.long
                val expectedSha = meta.getValue("sha256").jsonPrimitive.content
                val path = File(dir, name)
                if (!path.exists() || path.length() != expectedBytes) return false
                if (!sha256(path).equals(expectedSha, ignoreCase = true)) return false
            }
            true
        } catch (_: Exception) {
            false
        }
    }

    private fun sha256(file: File): String {
        val md = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input ->
            val buf = ByteArray(1024 * 1024)
            while (true) {
                val n = input.read(buf)
                if (n <= 0) break
                md.update(buf, 0, n)
            }
        }
        return md.digest().joinToString("") { b -> "%02x".format(b) }
    }

    private class Runner(
        private val environment: OrtEnvironment,
        private val session: OrtSession,
    ) : MultitaskLogitsRunner {
        override fun run(inputIds: LongArray, attentionMask: LongArray): MultitaskLogits {
            val shape = longArrayOf(1, inputIds.size.toLong())
            OnnxTensor.createTensor(environment, LongBuffer.wrap(inputIds), shape).use { idsTensor ->
                OnnxTensor.createTensor(environment, LongBuffer.wrap(attentionMask), shape).use { maskTensor ->
                    session.run(
                        mapOf(
                            "input_ids" to idsTensor,
                            "attention_mask" to maskTensor,
                        ),
                    ).use { result ->
                        @Suppress("UNCHECKED_CAST")
                        val bio =
                            result.get("bio_logits").get().value as Array<Array<FloatArray>>
                        @Suppress("UNCHECKED_CAST")
                        val effort =
                            result.get("effort_logits").get().value as Array<FloatArray>
                        @Suppress("UNCHECKED_CAST")
                        val urgency =
                            result.get("urgency_logits").get().value as Array<FloatArray>
                        return MultitaskLogits(
                            bioLogits = bio[0],
                            effortLogits = effort[0],
                            urgencyLogits = urgency[0],
                        )
                    }
                }
            }
        }
    }
}
