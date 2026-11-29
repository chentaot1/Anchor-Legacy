package com.anchor.adhd.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.runtime.Composable
import com.anchor.adhd.domain.HarborPalette

@Composable
fun AnchorTheme(
    palette: HarborPalette = if (isSystemInDarkTheme()) HarborPalette.NIGHT else HarborPalette.MORNING,
    reducedMotion: Boolean = rememberReducedMotion(),
    content: @Composable () -> Unit,
) {
    SharedAnchorTheme(
        palette = palette,
        displayFont = NewsreaderFontFamily,
        bodyFont = AtkinsonFontFamily,
        reducedMotion = reducedMotion,
        content = content,
    )
}

@Composable
fun AnchorTheme(
    darkTheme: Boolean,
    reducedMotion: Boolean = rememberReducedMotion(),
    content: @Composable () -> Unit,
) {
    AnchorTheme(
        palette = if (darkTheme) HarborPalette.NIGHT else HarborPalette.MORNING,
        reducedMotion = reducedMotion,
        content = content,
    )
}