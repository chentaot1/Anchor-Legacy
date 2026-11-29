package com.anchor.adhd.domain

enum class AppearanceMode(val label: String) {
    SYSTEM("System"),
    LIGHT("Morning Harbor"),
    DARK("Night Harbor"),
    SUNSET("Sunset Harbor"),
    ;

    fun resolvePalette(systemDark: Boolean): HarborPalette =
        when (this) {
            SYSTEM -> if (systemDark) HarborPalette.NIGHT else HarborPalette.MORNING
            LIGHT -> HarborPalette.MORNING
            DARK -> HarborPalette.NIGHT
            SUNSET -> HarborPalette.SUNSET
        }

    fun resolveDarkTheme(systemDark: Boolean): Boolean = resolvePalette(systemDark).isDark

    companion object {
        fun fromStorage(raw: String?): AppearanceMode {
            val normalized = raw?.trim() ?: return SYSTEM
            return entries.firstOrNull { it.name.equals(normalized, ignoreCase = true) } ?: SYSTEM
        }
    }
}
