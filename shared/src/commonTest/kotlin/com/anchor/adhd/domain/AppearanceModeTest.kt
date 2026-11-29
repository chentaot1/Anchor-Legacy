package com.anchor.adhd.domain

import com.anchor.adhd.ui.theme.tokens
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class AppearanceModeTest {
    @Test
    fun labelsMatchHarborDesignSystem() {
        assertEquals("System", AppearanceMode.SYSTEM.label)
        assertEquals("Morning Harbor", AppearanceMode.LIGHT.label)
        assertEquals("Night Harbor", AppearanceMode.DARK.label)
        assertEquals("Sunset Harbor", AppearanceMode.SUNSET.label)
    }

    @Test
    fun resolvePaletteMapsModes() {
        assertEquals(HarborPalette.NIGHT, AppearanceMode.SYSTEM.resolvePalette(systemDark = true))
        assertEquals(HarborPalette.MORNING, AppearanceMode.SYSTEM.resolvePalette(systemDark = false))
        assertEquals(HarborPalette.MORNING, AppearanceMode.LIGHT.resolvePalette(systemDark = true))
        assertEquals(HarborPalette.NIGHT, AppearanceMode.DARK.resolvePalette(systemDark = false))
        assertEquals(HarborPalette.SUNSET, AppearanceMode.SUNSET.resolvePalette(systemDark = false))
        assertEquals(HarborPalette.SUNSET, AppearanceMode.SUNSET.resolvePalette(systemDark = true))
    }

    @Test
    fun resolveDarkThemeHonorsOverrideAndSystemFallback() {
        assertTrue(AppearanceMode.SYSTEM.resolveDarkTheme(systemDark = true))
        assertFalse(AppearanceMode.SYSTEM.resolveDarkTheme(systemDark = false))
        assertFalse(AppearanceMode.LIGHT.resolveDarkTheme(systemDark = true))
        assertFalse(AppearanceMode.LIGHT.resolveDarkTheme(systemDark = false))
        assertTrue(AppearanceMode.DARK.resolveDarkTheme(systemDark = false))
        assertTrue(AppearanceMode.DARK.resolveDarkTheme(systemDark = true))
        assertTrue(AppearanceMode.SUNSET.resolveDarkTheme(systemDark = false))
    }

    @Test
    fun sunsetBeaconIsCoolOppositeOfWarmPrimary() {
        val t = HarborPalette.SUNSET.tokens
        // Warm primary (rose-gold) vs cool beacon (blue) — role swap check.
        assertTrue(t.primary.red > t.primary.blue)
        assertTrue(t.beacon.blue > t.beacon.red)
        assertTrue(t.isDark)
    }

    @Test
    fun fromStorageParsesCaseInsensitivelyAndFallsBackToSystem() {
        assertEquals(AppearanceMode.SYSTEM, AppearanceMode.fromStorage(null))
        assertEquals(AppearanceMode.SYSTEM, AppearanceMode.fromStorage(""))
        assertEquals(AppearanceMode.SYSTEM, AppearanceMode.fromStorage("   "))
        assertEquals(AppearanceMode.SYSTEM, AppearanceMode.fromStorage("sepia"))
        assertEquals(AppearanceMode.SYSTEM, AppearanceMode.fromStorage("system"))
        assertEquals(AppearanceMode.LIGHT, AppearanceMode.fromStorage("LIGHT"))
        assertEquals(AppearanceMode.LIGHT, AppearanceMode.fromStorage("light"))
        assertEquals(AppearanceMode.DARK, AppearanceMode.fromStorage("Dark"))
        assertEquals(AppearanceMode.DARK, AppearanceMode.fromStorage(" DARK "))
        assertEquals(AppearanceMode.SUNSET, AppearanceMode.fromStorage("sunset"))
        assertEquals(AppearanceMode.SUNSET, AppearanceMode.fromStorage("SUNSET"))
    }
}
