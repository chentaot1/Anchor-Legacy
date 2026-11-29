package com.anchor.adhd.domain

/**
 * Named harbor palettes. [AppearanceMode] resolves into one of these;
 * System maps to Morning or Night only (never Sunset).
 */
enum class HarborPalette {
    MORNING,
    NIGHT,
    SUNSET,
    ;

    val isDark: Boolean
        get() = this != MORNING
}
