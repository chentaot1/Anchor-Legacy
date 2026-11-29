package com.anchor.adhd.ai

data class ModelCatalogEntry(
    val id: String,
    val label: String,
    val subtitle: String,
    val filename: String,
    val url: String,
    val sizeBytes: Long,
    val quant: String,
    val recommendedForRamGb: Int = 8,
    val sha256: String = DesktopInferenceProfile.MODEL_SHA256
) {
    fun sizeLabel(): String = when {
        sizeBytes >= 1_000_000_000 -> "%.1f GB".format(sizeBytes / 1_000_000_000.0)
        else -> "%.0f MB".format(sizeBytes / 1_000_000.0)
    }
}

object ModelCatalog {
    val entries = listOf(
        ModelCatalogEntry(
            id = "captain-q8",
            label = "Captain · Supra Q8 (on-device)",
            subtitle = "Optional download · merged Captain GGUF · CPU",
            filename = ModelDownloadManager.MODEL_FILENAME,
            url = ModelDownloadManager.DEFAULT_MODEL_URL,
            sizeBytes = DesktopInferenceProfile.MODEL_BYTES,
            quant = "Q8_0",
            recommendedForRamGb = 4,
            sha256 = DesktopInferenceProfile.MODEL_SHA256
        ),
        ModelCatalogEntry(
            id = "triage-tinybert-onnx",
            label = "Dump / triage · TinyBERT ONNX",
            subtitle = "Optional download · multitask classifier · CPU",
            filename = "multitask_tinybert.onnx",
            url = "",
            // onnx graph + external .data (see MANIFEST.json in export bundle)
            sizeBytes = 27_052L + 17_490_432L,
            quant = "fp32",
            recommendedForRamGb = 2,
            sha256 = "400edf040ba486ad5f6e37c2a6eebc0e89f1c9d67243285d70e764c9cca6ed5e"
        )
    )

    fun find(id: String): ModelCatalogEntry? = entries.find { it.id == id }
    fun findByFilename(filename: String): ModelCatalogEntry? = entries.find { it.filename == filename }
}
