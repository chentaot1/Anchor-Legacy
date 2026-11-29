package com.anchor.adhd.ai

/** Verified against merged Supra-Captain Q8_0 (greedy JSON suite ~0.93 @ ~0.65s on i5-8350U-class). */
object DesktopInferenceProfile {
    const val CONTEXT_SIZE = 2048
    const val THREADS = 4
    const val GPU_LAYERS = 0
    const val MAX_TOKENS = 256
    const val JSON_TEMPERATURE = 0.0f
    const val CHAT_TEMPERATURE = 0.4f
    const val TOP_K = 40
    const val TOP_P = 0.95f
    const val MIN_P = 0.05f
    const val REPEAT_LAST_N = 64
    const val JSON_REPEAT_PENALTY = 1.15f
    const val CHAT_REPEAT_PENALTY = 1.0f

    const val MODEL_FILENAME = "Supra2.5-Captain-Q8_0.gguf"
    const val MODEL_SHA256 = "2e08e8b81c1280757099149fd2b02067b2326a2fbb1f9243ac98a7dd470385ca"
    const val MODEL_BYTES = 71_828_160L

    fun prompt(system: String, user: String, history: List<Pair<String, String>> = emptyList()): String =
        buildString {
            append("<|im_start|>system\n${system.trim()}<|im_end|>\n")
            history.filter { it.first == "user" || it.first == "assistant" }.forEach { (role, content) ->
                append("<|im_start|>$role\n${content.trim()}<|im_end|>\n")
            }
            append("<|im_start|>user\n${user.trim()}<|im_end|>\n")
            append("<|im_start|>assistant\n")
        }
}
