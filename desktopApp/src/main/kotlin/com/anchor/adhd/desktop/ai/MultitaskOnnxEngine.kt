package com.anchor.adhd.desktop.ai

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import com.anchor.adhd.triage.BertWordPieceTokenizer
import com.anchor.adhd.triage.MultitaskLogits
import com.anchor.adhd.triage.MultitaskTriageClassifier
import java.nio.LongBuffer
import java.nio.file.Path
import kotlin.io.path.exists
import kotlin.io.path.isDirectory
import kotlin.io.path.readText
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long

/**
 * Desktop ONNX Runtime host for multitask TinyBERT dump/triage.
 * Bundle dir must contain multitask_tinybert.onnx (+ .data), vocab.txt, model_meta.json.
 */
object MultitaskOnnxEngine {
    @Volatile
    private var classifier: MultitaskTriageClassifier? = null

    @Volatile
    private var loadedDir: Path? = null

    @Volatile
    private var session: OrtSession? = null

    @Volatile
    private var env: OrtEnvironment? = null

    fun isReady(): Boolean = classifier != null

    fun unload() {
        synchronized(this) {
            classifier = null
            loadedDir = null
            session?.close()
            session = null
            // OrtEnvironment is process-global; do not close.
            env = null
        }
    }

    fun tryLoad(bundleDir: Path): Boolean {
        if (!bundleDir.isDirectory()) return false
        val onnx = bundleDir.resolve("multitask_tinybert.onnx")
        val vocab = bundleDir.resolve("vocab.txt")
        if (!onnx.exists() || !vocab.exists()) return false
        return try {
            synchronized(this) {
                unload()
                val environment = OrtEnvironment.getEnvironment()
                val opts = OrtSession.SessionOptions()
                val sess = environment.createSession(onnx.toAbsolutePath().toString(), opts)
                val tokenizer = BertWordPieceTokenizer.fromVocabText(vocab.readText())
                val runner =
                    MultitaskLogitsRunnerImpl(environment, sess)
                classifier = MultitaskTriageClassifier(tokenizer, runner)
                session = sess
                env = environment
                loadedDir = bundleDir
                true
            }
        } catch (_: Exception) {
            unload()
            false
        }
    }

    fun parseDump(text: String): List<String>? = classifier?.parseDump(text)

    fun triage(titles: List<String>): List<String>? = classifier?.triage(titles)

    /** Dev default: exported urg4-micro ONNX bundle. */
    fun defaultBundleDir(): Path =
        Path.of(System.getenv("ANCHOR_TINYBERT_ONNX") ?: "C:\\opt\\cursor\\artifacts\\anchor-multitask-tinybert-onnx")

    fun tryLoadDefault(): Boolean = tryLoad(defaultBundleDir())

    fun verifyManifest(bundleDir: Path): Boolean {
        val manifestPath = bundleDir.resolve("MANIFEST.json")
        if (!manifestPath.exists()) return true // optional for local dev
        return try {
            val root = Json.parseToJsonElement(manifestPath.readText()).jsonObject
            val files = root.getValue("files").jsonObject
            for ((name, metaEl) in files) {
                val meta = metaEl.jsonObject
                val expectedBytes = meta.getValue("bytes").jsonPrimitive.long
                val expectedSha = meta.getValue("sha256").jsonPrimitive.content
                val path = bundleDir.resolve(name)
                if (!path.exists() || path.toFile().length() != expectedBytes) return false
                val actual = sha256(path)
                if (!actual.equals(expectedSha, ignoreCase = true)) return false
            }
            true
        } catch (_: Exception) {
            false
        }
    }

    private fun sha256(path: Path): String {
        val md = java.security.MessageDigest.getInstance("SHA-256")
        path.toFile().inputStream().use { input ->
            val buf = ByteArray(1024 * 1024)
            while (true) {
                val n = input.read(buf)
                if (n <= 0) break
                md.update(buf, 0, n)
            }
        }
        return md.digest().joinToString("") { b -> "%02x".format(b) }
    }

    private class MultitaskLogitsRunnerImpl(
        private val environment: OrtEnvironment,
        private val session: OrtSession,
    ) : com.anchor.adhd.triage.MultitaskLogitsRunner {
        override fun run(inputIds: LongArray, attentionMask: LongArray): MultitaskLogits {
            val shape = longArrayOf(1, inputIds.size.toLong())
            OnnxTensor.createTensor(environment, LongBuffer.wrap(inputIds), shape).use { idsTensor ->
                OnnxTensor.createTensor(environment, LongBuffer.wrap(attentionMask), shape).use { maskTensor ->
                    val inputs =
                        mapOf(
                            "input_ids" to idsTensor,
                            "attention_mask" to maskTensor,
                        )
                    session.run(inputs).use { result ->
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
