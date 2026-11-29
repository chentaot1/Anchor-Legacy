package com.anchor.adhd.ui.theme

import androidx.compose.material3.LocalContentColor
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.remember
import androidx.compose.ui.text.font.FontFamily
import com.anchor.adhd.domain.HarborPalette

fun HarborPalette.tokens(): AnchorTokens =
    when (this) {
        HarborPalette.MORNING -> MorningHarborTokens
        HarborPalette.NIGHT -> NightHarborTokens
        HarborPalette.SUNSET -> SunsetHarborTokens
    }

@Composable
fun SharedAnchorTheme(
    palette: HarborPalette,
    displayFont: FontFamily,
    bodyFont: FontFamily,
    reducedMotion: Boolean = false,
    content: @Composable () -> Unit,
) {
    val tokens = palette.tokens()
    val scheme = remember(palette) { anchorColorScheme(palette) }
    val typography = remember(displayFont, bodyFont) {
        anchorTypography(display = displayFont, body = bodyFont)
    }
    CompositionLocalProvider(
        LocalAnchorTokens provides tokens,
        LocalReducedMotion provides reducedMotion,
    ) {
        MaterialTheme(
            colorScheme = scheme,
            typography = typography,
            shapes = AnchorShapes,
        ) {
            CompositionLocalProvider(LocalContentColor provides tokens.ink) {
                content()
            }
        }
    }
}

/** Backward-compatible entry: maps dark flag to Morning / Night only. */
@Composable
fun SharedAnchorTheme(
    darkTheme: Boolean,
    displayFont: FontFamily,
    bodyFont: FontFamily,
    reducedMotion: Boolean = false,
    content: @Composable () -> Unit,
) {
    SharedAnchorTheme(
        palette = if (darkTheme) HarborPalette.NIGHT else HarborPalette.MORNING,
        displayFont = displayFont,
        bodyFont = bodyFont,
        reducedMotion = reducedMotion,
        content = content,
    )
}
