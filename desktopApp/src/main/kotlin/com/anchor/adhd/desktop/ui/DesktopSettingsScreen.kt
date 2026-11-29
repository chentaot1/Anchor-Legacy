package com.anchor.adhd.desktop.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.CloudSync
import androidx.compose.material.icons.filled.Computer
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.RestartAlt
import androidx.compose.material.icons.filled.Shield
import androidx.compose.material.icons.filled.Storage
import androidx.compose.material.icons.filled.Timer
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.Button
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import com.anchor.adhd.desktop.DesktopDurationLimits
import com.anchor.adhd.desktop.ai.DesktopAiEngine
import com.anchor.adhd.desktop.ai.InferenceBenchmarkResult
import com.anchor.adhd.desktop.ai.LlamaServerStatus
import com.anchor.adhd.desktop.ai.ResetType
import com.anchor.adhd.ui.components.LicenseDialog
import com.anchor.adhd.desktop.db.AnchorDesktopDatabase
import com.anchor.adhd.desktop.db.DesktopBackupSummary
import com.anchor.adhd.desktop.db.DesktopDataOperations
import com.anchor.adhd.desktop.platform.DesktopAutostartManager
import com.anchor.adhd.desktop.prefs.DesktopUserPreferences
import com.anchor.adhd.desktop.theme.AnchorSpacing
import com.anchor.adhd.desktop.update.DesktopUpdateManager
import com.anchor.adhd.desktop.update.UpdateState
import com.anchor.adhd.domain.AppearanceMode
import com.anchor.adhd.ui.components.AnchorChip
import com.anchor.adhd.ui.components.AnchorHairline
import com.anchor.adhd.ui.components.AnchorListRow
import com.anchor.adhd.ui.components.AnchorSectionHeader
import com.anchor.adhd.ui.components.AnchorWell
import com.anchor.adhd.ui.theme.LocalAnchorTokens

import kotlinx.coroutines.launch
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.awt.Desktop
import java.io.File

private data class PendingDesktopRestore(val file: File, val json: String, val summary: DesktopBackupSummary)

@Composable
private fun DesktopSettingsSection(
    title: String,
    content: @Composable ColumnScope.() -> Unit,
) {
    Column(
        modifier = Modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        AnchorSectionHeader(title)
        AnchorWell(contentPadding = PaddingValues(0.dp), content = content)
    }
}

@Composable
private fun DesktopSettingsInset(
    content: @Composable ColumnScope.() -> Unit,
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
        content = content,
    )
}

@Composable
private fun DesktopSettingsSwitchRow(
    title: String,
    subtitle: String? = null,
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit,
    showDivider: Boolean = true,
) {
    val tokens = LocalAnchorTokens.current
    AnchorListRow(
        title = title,
        subtitle = subtitle,
        showDivider = showDivider,
        minHeight = 48.dp,
        trailing = {
            Switch(
                checked = checked,
                onCheckedChange = onCheckedChange,
                colors = SwitchDefaults.colors(
                    checkedThumbColor = tokens.captain,
                    checkedTrackColor = tokens.captain.copy(alpha = 0.3f),
                    uncheckedThumbColor = tokens.muted,
                    uncheckedTrackColor = tokens.rule,
                ),
            )
        },
    )
}

/**
 * Windows 11 Settings & Storage Management Screen.
 * Includes On-Device AI Engine management (Supra2.5-Captain-Q8_0).
 */
@Composable
@OptIn(ExperimentalLayoutApi::class)
internal fun DesktopSettingsScreen(
    currentStreakDays: Int,
    db: AnchorDesktopDatabase,
    prefs: DesktopUserPreferences,
    durationMinutes: Int,
    onDurationChanged: (Int) -> Unit,
    backupOperationScope: CoroutineScope,
    dataOperations: DesktopDataOperations,
    canReplaceData: () -> Boolean,
    canRestoreBackup: Boolean = true,
    dataReplacementBlockReason: String = "Finish or reset your current timer before restoring or resetting data.",
    onBackupRestored: () -> Unit = {},
    modifier: Modifier = Modifier,
) {
    var showLicenses by remember { mutableStateOf(false) }
    if (showLicenses) LicenseDialog(
        readNotice = { name ->
            checkNotNull(Thread.currentThread().contextClassLoader.getResourceAsStream(name)) {
                "Missing packaged license: $name"
            }.bufferedReader().use { it.readText() }
        },
        onDismiss = { showLicenses = false },
    )
    val scope = rememberCoroutineScope()
    val scrollState = rememberScrollState()
    val tokens = LocalAnchorTokens.current
    val appearanceMode by prefs.appearanceModeFlow.collectAsState(initial = AppearanceMode.SYSTEM)
    val harborState by db.harborState.collectAsState()
    val tasks by db.tasks.collectAsState()
    var showDefaultDurationPicker by remember { mutableStateOf(false) }

    val aiEnabled by prefs.aiEnabled.collectAsState(initial = true)
    val aiModelPath by prefs.aiModelPath.collectAsState(initial = prefs.getDefaultModelPath())
    val aiBinaryPath by prefs.aiBinaryPath.collectAsState(initial = prefs.getDefaultBinaryPath())
    val standingShieldEnabled by prefs.standingShieldEnabled.collectAsState(initial = false)
    val autostartOnBoot by prefs.autostartOnBoot.collectAsState(initial = true)
    val startMinimized by prefs.startMinimized.collectAsState(initial = true)
    val engineStatus by DesktopAiEngine.engineStatus.collectAsState()

    var isRunningTest by remember { mutableStateOf(false) }
    var testResult by remember { mutableStateOf<InferenceBenchmarkResult?>(null) }
    var pendingResetAction by remember { mutableStateOf<ResetType?>(null) }
    val dataOperationState by dataOperations.state.collectAsState()
    val isBackupBusy = dataOperationState.isBusy
    var startupRegistered by remember { mutableStateOf<Boolean?>(null) }
    var startupBusy by remember { mutableStateOf(true) }
    var startupError by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) {
        try {
            startupRegistered = withContext(Dispatchers.IO) { DesktopAutostartManager.queryRegisteredCommand() != null }
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            startupError = "Windows startup status could not be read. Reopen Settings to try again."
        } finally {
            startupBusy = false
        }
    }

    fun updateStartup(enabled: Boolean, minimized: Boolean, saveLaunchPreference: Boolean) {
        startupBusy = true
        startupError = null
        backupOperationScope.launch {
            try {
                val saved = withContext(Dispatchers.IO) { DesktopAutostartManager.setAutostart(enabled, minimized) }
                if (saved) {
                    if (saveLaunchPreference) prefs.setAutostartOnBoot(enabled) else prefs.setStartMinimized(minimized)
                } else {
                    startupError = "Windows startup could not be updated. Check that Anchor.exe is installed and try again."
                }
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (_: Exception) {
                startupError = "Startup preferences could not be saved. Try again."
            } finally {
                startupRegistered = withContext(Dispatchers.IO) {
                    runCatching { DesktopAutostartManager.queryRegisteredCommand() != null }.getOrNull()
                }
                startupBusy = false
            }
        }
    }

    val appDataDir =
        remember {
            val appData = System.getenv("APPDATA") ?: (System.getProperty("user.home") + "/AppData/Roaming")
            File(appData, "Anchor")
        }

    val modelFile = remember(aiModelPath) { File(aiModelPath) }
    val modelExists = remember(modelFile) { modelFile.exists() && modelFile.isFile }
    val discoveredModels = remember(aiModelPath) { prefs.getDiscoveredModels() }

    Column(
        modifier =
            modifier
                .fillMaxSize()
                .verticalScroll(scrollState)
                .padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(20.dp),
    ) {

        Column {
            Text(
                text = "Anchor Settings & Windows Storage",
                style = MaterialTheme.typography.headlineSmall,
                fontWeight = FontWeight.Bold,
                color = tokens.ink,
            )
            Text(
                text = "Manage focus durations, on-device AI inference, and local persistence",
                style = MaterialTheme.typography.bodySmall,
                color = tokens.primary.copy(alpha = 0.8f),
            )
        }

        DesktopSettingsSection("Appearance") {
            FlowRow(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                AppearanceMode.entries.forEach { mode ->
                    AnchorChip(
                        label = mode.label,
                        selected = appearanceMode == mode,
                        onClick = { scope.launch { prefs.setAppearanceMode(mode) } },
                    )
                }
            }
        }

        DesktopSettingsSection("Local AI") {
            DesktopSettingsInset {
                // Header Row with Toggle
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(
                            modifier =
                                Modifier
                                    .size(36.dp)
                                    .clip(CircleShape)
                                    .background(tokens.captain.copy(alpha = 0.15f)),
                            contentAlignment = Alignment.Center,
                        ) {
                            Icon(
                                imageVector = Icons.Default.AutoAwesome,
                                contentDescription = null,
                                tint = tokens.captain,
                                modifier = Modifier.size(20.dp),
                            )
                        }
                        Spacer(modifier = Modifier.width(12.dp))
                        Column {
                            Text(
                                text = "On-Device AI Engine",
                                style = MaterialTheme.typography.titleMedium,
                                fontWeight = FontWeight.Bold,
                                color = tokens.ink,
                            )
                            Text(
                                text = if (modelExists) modelFile.nameWithoutExtension else "On-Device GGUF Engine",
                                style = MaterialTheme.typography.bodySmall,
                                color = tokens.captain,
                            )
                        }
                    }

                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Switch(
                            checked = aiEnabled,
                            onCheckedChange = { enabled ->
                                scope.launch {
                                    prefs.setAiEnabled(enabled)
                                    if (enabled) {
                                        DesktopAiEngine.initialize(
                                            scope = scope,
                                            modelPath = aiModelPath,
                                            binaryPath = aiBinaryPath,
                                            enabled = true,
                                        )
                                    } else {
                                        DesktopAiEngine.stop()
                                    }
                                }
                            },
                            colors =
                                SwitchDefaults.colors(
                                    checkedThumbColor = tokens.captain,
                                    checkedTrackColor = tokens.captain.copy(alpha = 0.3f),
                                    uncheckedThumbColor = tokens.muted,
                                    uncheckedTrackColor = tokens.rule,
                                ),
                        )
                    }
                }

                Spacer(modifier = Modifier.height(16.dp))

                // Status Row
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    // Status Badge
                    val statusText =
                        when (engineStatus) {
                            is LlamaServerStatus.Ready -> "Active and ready (Port ${(engineStatus as LlamaServerStatus.Ready).port})"
                            is LlamaServerStatus.Starting -> "Starting / loading weights…"
                            is LlamaServerStatus.Error -> "ERROR: ${(engineStatus as LlamaServerStatus.Error).message}"
                            is LlamaServerStatus.Disabled -> "Disabled (instant heuristic)"
                            LlamaServerStatus.Idle -> "Idle (instant heuristic)"
                        }
                    val statusColor =
                        when (engineStatus) {
                            is LlamaServerStatus.Ready -> tokens.sage
                            is LlamaServerStatus.Starting -> tokens.beacon
                            is LlamaServerStatus.Error -> tokens.clayRose
                            else -> tokens.muted
                        }

                    Surface(
                        shape = RoundedCornerShape(AnchorSpacing.radiusChip),
                        color = statusColor.copy(alpha = 0.12f),
                        border = BorderStroke(1.dp, statusColor.copy(alpha = 0.4f)),
                        modifier = Modifier.weight(1f),
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Box(
                                modifier =
                                    Modifier
                                        .size(8.dp)
                                        .clip(CircleShape)
                                        .background(statusColor),
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = statusText,
                                style = MaterialTheme.typography.labelSmall,
                                fontWeight = FontWeight.Bold,
                                color = statusColor,
                            )
                        }
                    }

                    // Model File Badge
                    val modelSizeText =
                        if (modelExists) {
                            val sizeGb = modelFile.length() / (1024.0 * 1024.0 * 1024.0)
                            if (sizeGb >= 1.0) "%.2f GB Found".format(sizeGb) else "%.0f MB Found".format(modelFile.length() / (1024.0 * 1024.0))
                        } else {
                            "File Missing"
                        }
                    val modelColor = if (modelExists) tokens.sage else tokens.beacon
                    Surface(
                        shape = RoundedCornerShape(AnchorSpacing.radiusChip),
                        color = modelColor.copy(alpha = 0.12f),
                        border = BorderStroke(1.dp, modelColor.copy(alpha = 0.4f)),
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Icon(
                                imageVector = if (modelExists) Icons.Default.CheckCircle else Icons.Default.Warning,
                                contentDescription = null,
                                tint = modelColor,
                                modifier = Modifier.size(12.dp),
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(
                                text = modelSizeText,
                                style = MaterialTheme.typography.labelSmall,
                                fontWeight = FontWeight.Bold,
                                color = modelColor,
                            )
                        }
                    }
                }

                Spacer(modifier = Modifier.height(14.dp))

                // File path display + Browse GGUF button
                Surface(
                    shape = RoundedCornerShape(AnchorSpacing.radiusCard),
                    color = tokens.paper2.copy(alpha = 0.6f),
                    border = BorderStroke(1.dp, tokens.rule),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(
                        modifier =
                            Modifier
                                .fillMaxWidth()
                                .padding(12.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "Model path",
                                style = MaterialTheme.typography.labelSmall,
                                fontSize = 10.sp,
                                color = tokens.muted,
                                fontWeight = FontWeight.Bold,
                            )
                            Spacer(modifier = Modifier.height(2.dp))
                            Text(
                                text = aiModelPath,
                                style = MaterialTheme.typography.bodySmall,
                                fontFamily = FontFamily.Monospace,
                                color = tokens.ink2,
                                fontSize = 11.sp,
                            )
                        }
                        Spacer(modifier = Modifier.width(12.dp))
                        OutlinedButton(
                            onClick = {
                                val dialog =
                                    java.awt.FileDialog(
                                        null as java.awt.Frame?,
                                        "Select On-Device GGUF Model",
                                        java.awt.FileDialog.LOAD,
                                    )
                                dialog.file = "*.gguf"
                                dialog.isVisible = true
                                val dir = dialog.directory
                                val file = dialog.file
                                if (dir != null && file != null) {
                                    val selectedFile = File(dir, file)
                                    if (selectedFile.exists() && selectedFile.isFile) {
                                        scope.launch {
                                            prefs.setAiModelPath(selectedFile.absolutePath)
                                            DesktopAiEngine.initialize(
                                                scope = scope,
                                                modelPath = selectedFile.absolutePath,
                                                binaryPath = aiBinaryPath,
                                                enabled = true,
                                            )
                                        }
                                    }
                                }
                            },
                            shape = RoundedCornerShape(AnchorSpacing.radiusPill),
                            border = BorderStroke(1.dp, tokens.captain.copy(alpha = 0.5f)),
                        ) {
                            Icon(
                                imageVector = Icons.Default.Folder,
                                contentDescription = null,
                                tint = tokens.captain,
                                modifier = Modifier.size(14.dp),
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            Text("Browse GGUF...", color = tokens.captain, style = MaterialTheme.typography.labelSmall)
                        }
                    }
                }

                if (discoveredModels.isNotEmpty()) {
                    Spacer(modifier = Modifier.height(14.dp))
                    Text(
                        text = "Detected local models",
                        style = MaterialTheme.typography.labelSmall,
                        fontSize = 10.sp,
                        color = tokens.muted,
                        fontWeight = FontWeight.Bold,
                    )
                    Spacer(modifier = Modifier.height(8.dp))

                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        discoveredModels.take(5).forEach { file ->
                            val isSelected = file.absolutePath.equals(aiModelPath, ignoreCase = true)
                            val sizeGb = file.length() / (1024.0 * 1024.0 * 1024.0)
                            val sizeStr = if (sizeGb >= 1.0) "%.2f GB".format(sizeGb) else "%.0f MB".format(file.length() / (1024.0 * 1024.0))

                            Surface(
                                shape = RoundedCornerShape(AnchorSpacing.radiusCard),
                                color = if (isSelected) tokens.captain.copy(alpha = 0.18f) else tokens.paper2.copy(alpha = 0.5f),
                                border = BorderStroke(1.dp, if (isSelected) tokens.captain.copy(alpha = 0.7f) else tokens.rule),
                                modifier = Modifier.fillMaxWidth().clickable {
                                    if (!isSelected) {
                                        scope.launch {
                                            prefs.setAiModelPath(file.absolutePath)
                                            DesktopAiEngine.initialize(
                                                scope = scope,
                                                modelPath = file.absolutePath,
                                                binaryPath = aiBinaryPath,
                                                enabled = true,
                                            )
                                        }
                                    }
                                },
                            ) {
                                Row(
                                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                ) {
                                    Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.weight(1f)) {
                                        Icon(
                                            imageVector = if (isSelected) Icons.Default.CheckCircle else Icons.Default.Storage,
                                            contentDescription = null,
                                            tint = if (isSelected) tokens.captain else tokens.muted,
                                            modifier = Modifier.size(18.dp),
                                        )
                                        Spacer(modifier = Modifier.width(10.dp))
                                        Column {
                                            Text(
                                                text = file.name,
                                                style = MaterialTheme.typography.bodySmall,
                                                fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium,
                                                color = if (isSelected) tokens.ink else tokens.ink2,
                                                fontSize = 12.sp,
                                            )
                                            Text(
                                                text =
                                                    if (file.name.contains("Ling-3.0", ignoreCase = true)) {
                                                        "Ling 3.0 MoE • Rich Conversational Nuance & Coaching"
                                                    } else if (file.name.contains("Fable5-Thinking-Q8", ignoreCase = true)) {
                                                        "Captain (Supra Q8) • Fast On-Device ADHD Executive Partner"
                                                    } else {
                                                        "Local On-Device GGUF Weights"
                                                    },
                                                style = MaterialTheme.typography.labelSmall,
                                                color = if (isSelected) tokens.captain else tokens.muted,
                                                fontSize = 10.sp,
                                            )
                                        }
                                    }

                                    AnchorChip(
                                        label = if (isSelected) "ACTIVE • $sizeStr" else sizeStr,
                                        selected = isSelected,
                                        captainAccent = isSelected,
                                        onClick = {
                                            if (!isSelected) {
                                                scope.launch {
                                                    prefs.setAiModelPath(file.absolutePath)
                                                    DesktopAiEngine.initialize(
                                                        scope = scope,
                                                        modelPath = file.absolutePath,
                                                        binaryPath = aiBinaryPath,
                                                        enabled = true,
                                                    )
                                                }
                                            }
                                        },
                                    )
                                }
                            }
                        }
                    }
                }

                Spacer(modifier = Modifier.height(14.dp))

                // Action Row: Test AI Inference
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        text = "Zero cloud dependency: 100% private, offline, on-device inference.",
                        style = MaterialTheme.typography.bodySmall,
                        color = tokens.muted,
                        modifier = Modifier.weight(1f),
                    )

                    Button(
                        onClick = {
                            if (!isRunningTest) {
                                isRunningTest = true
                                testResult = null
                                scope.launch {
                                    val res = DesktopAiEngine.testInference()
                                    testResult = res
                                    isRunningTest = false
                                }
                            }
                        },
                        enabled = !isRunningTest && aiEnabled,
                        shape = RoundedCornerShape(AnchorSpacing.radiusPill),
                        colors =
                            ButtonDefaults.buttonColors(
                                containerColor = tokens.captain,
                                contentColor = if (tokens.isDark) tokens.captainInk else tokens.surface,
                            ),
                    ) {
                        if (isRunningTest) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(16.dp),
                                color = if (tokens.isDark) tokens.captainInk else tokens.surface,
                                strokeWidth = 2.dp,
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text("Testing...")
                        } else {
                            Icon(
                                imageVector = Icons.Default.PlayArrow,
                                contentDescription = null,
                                modifier = Modifier.size(16.dp),
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            Text("Test AI Inference")
                        }
                    }
                }

                // Test result box if available
                testResult?.let { res ->
                    Spacer(modifier = Modifier.height(14.dp))
                    Surface(
                        shape = RoundedCornerShape(AnchorSpacing.radiusCard),
                        color = if (res.success) tokens.sageSoft.copy(alpha = 0.6f) else tokens.clayRoseSoft.copy(alpha = 0.6f),
                        border =
                            BorderStroke(
                                1.dp,
                                if (res.success) tokens.sage.copy(alpha = 0.4f) else tokens.clayRose.copy(alpha = 0.4f),
                            ),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        Column(modifier = Modifier.padding(14.dp)) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                            ) {
                                Text(
                                    text = if (res.success) "BENCHMARK PASSED" else "TEST FAILED",
                                    style = MaterialTheme.typography.labelSmall,
                                    fontWeight = FontWeight.Bold,
                                    color = if (res.success) tokens.sage else tokens.clayRose,
                                )
                                if (res.success) {
                                    Text(
                                        text = "${"%.1f".format(res.tokensPerSecond)} tok/s • ${res.durationMillis}ms",
                                        style = MaterialTheme.typography.labelSmall,
                                        fontWeight = FontWeight.Bold,
                                        color = tokens.beacon,
                                    )
                                }
                            }
                            Spacer(modifier = Modifier.height(6.dp))
                            Text(
                                text = if (res.success) res.outputText else (res.error ?: "Unknown error"),
                                style = MaterialTheme.typography.bodySmall,
                                fontFamily = FontFamily.Monospace,
                                fontSize = 11.sp,
                                color = tokens.ink2,
                            )
                        }
                    }
                }
            }
        }

        DesktopSettingsSection("Focus") {
            DesktopSettingsInset {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(imageVector = Icons.Default.Timer, contentDescription = null, tint = tokens.primary)
                    Spacer(modifier = Modifier.width(10.dp))
                    Text(
                        text = "Default Focus Duration",
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.Bold,
                        color = tokens.ink,
                        modifier = Modifier.weight(1f),
                    )
                }
                Text(
                    text = "$durationMinutes ${if (durationMinutes == 1) "minute" else "minutes"}",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.Bold,
                    color = tokens.ink,
                )
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    listOf(1, 15, 25, 50, 240).forEach { minutes ->
                        AnchorChip(
                            label = "${minutes}m",
                            selected = durationMinutes == minutes,
                            onClick = { if (!isBackupBusy) onDurationChanged(minutes) },
                            enabled = !isBackupBusy,
                        )
                    }
                    AnchorChip(
                        label = "Custom duration",
                        selected = durationMinutes !in listOf(1, 15, 25, 50, 240),
                        onClick = { if (!isBackupBusy) showDefaultDurationPicker = true },
                        enabled = !isBackupBusy,
                    )
                }
                Text(
                    text = "Choose ${DesktopDurationLimits.MIN_MINUTES}–${DesktopDurationLimits.MAX_MINUTES} minutes. Applies to your next session; current work or a break keeps its timer.",
                    style = MaterialTheme.typography.bodySmall,
                    color = tokens.muted,
                )
                AnchorHairline()
                DesktopSettingsSwitchRow(
                    title = "Standing shield",
                    subtitle = "Block distracting apps and websites without an active focus timer.",
                    checked = standingShieldEnabled,
                    onCheckedChange = { checked -> scope.launch { prefs.setStandingShieldEnabled(checked) } },
                    showDivider = false,
                )
            }
        }

        DesktopSettingsSection("Startup") {
            DesktopSettingsInset {
                // Header
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(
                            modifier =
                                Modifier
                                    .size(36.dp)
                                    .clip(CircleShape)
                                    .background(tokens.primary.copy(alpha = 0.15f)),
                            contentAlignment = Alignment.Center,
                        ) {
                            Icon(
                                imageVector = Icons.Default.Computer,
                                contentDescription = null,
                                tint = tokens.primary,
                                modifier = Modifier.size(20.dp),
                            )
                        }
                        Spacer(modifier = Modifier.width(12.dp))
                        Column(modifier = Modifier.weight(1f)) {
                            FlowRow(verticalArrangement = Arrangement.spacedBy(6.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                Text(
                                    text = "Windows Startup & Background Shield",
                                    style = MaterialTheme.typography.titleMedium,
                                    fontWeight = FontWeight.Bold,
                                    color = tokens.ink,
                                )
                                val isReg = startupRegistered == true
                                Surface(
                                    shape = RoundedCornerShape(AnchorSpacing.radiusPill),
                                    color = if (isReg) tokens.sage.copy(alpha = 0.2f) else tokens.rule,
                                ) {
                                    Text(
                                        text = when {
                                            startupBusy -> "Checking Windows…"
                                            startupRegistered == null -> "Status unavailable"
                                            isReg -> "Registered with Windows"
                                            else -> "Not registered"
                                        },
                                        style = MaterialTheme.typography.labelSmall,
                                        fontSize = 10.sp,
                                        color = if (isReg) tokens.sage else tokens.muted,
                                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp),
                                    )
                                }
                            }
                            Text(
                                text = "Choose how Anchor opens when you sign in to Windows.",
                                style = MaterialTheme.typography.bodySmall,
                                color = tokens.muted,
                            )
                        }
                    }
                }

                Spacer(modifier = Modifier.height(16.dp))

                // Toggle 1: Autostart on boot
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "Launch at Windows Startup",
                            style = MaterialTheme.typography.bodyMedium,
                            fontWeight = FontWeight.SemiBold,
                            color = tokens.ink,
                        )
                        Text(
                            text = "Automatically starts Anchor in Windows Task Manager Startup Apps on login.",
                            style = MaterialTheme.typography.bodySmall,
                            color = tokens.muted,
                        )
                    }
                    Switch(
                        checked = startupRegistered ?: autostartOnBoot,
                        enabled = DesktopAutostartManager.isSupported() && !startupBusy && startupRegistered != null,
                        onCheckedChange = { checked ->
                            updateStartup(checked, startMinimized, saveLaunchPreference = true)
                        },
                        colors =
                            SwitchDefaults.colors(
                                checkedThumbColor = tokens.primary,
                                checkedTrackColor = tokens.beacon,
                                uncheckedThumbColor = tokens.muted,
                                uncheckedTrackColor = tokens.rule,
                            ),
                    )
                }

                Spacer(modifier = Modifier.height(14.dp))

                // Toggle 2: Start Minimized
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "Start Minimized (Background Shield)",
                            style = MaterialTheme.typography.bodyMedium,
                            fontWeight = FontWeight.SemiBold,
                            color = tokens.ink,
                        )
                        Text(
                            text = "Starts quietly in the Windows taskbar instead of taking over the screen in fullscreen.",
                            style = MaterialTheme.typography.bodySmall,
                            color = tokens.muted,
                        )
                    }
                    Switch(
                        checked = startMinimized,
                        enabled = DesktopAutostartManager.isSupported() && !startupBusy && startupRegistered != null,
                        onCheckedChange = { checked ->
                            updateStartup(startupRegistered == true, checked, saveLaunchPreference = false)
                        },
                        colors =
                            SwitchDefaults.colors(
                                checkedThumbColor = tokens.primary,
                                checkedTrackColor = tokens.beacon,
                                uncheckedThumbColor = tokens.muted,
                                uncheckedTrackColor = tokens.rule,
                            ),
                    )
                }
                startupError?.let { message ->
                    Spacer(modifier = Modifier.height(12.dp))
                    Text(message, style = MaterialTheme.typography.bodySmall, color = tokens.clayRose)
                }
            }
        }

        // Windows 11 SQLite Database Storage Card
        var pendingRestore by remember { mutableStateOf<PendingDesktopRestore?>(null) }

        pendingRestore?.let { pending ->
            AlertDialog(
                onDismissRequest = { pendingRestore = null },
                title = { Text("Restore ${pending.file.name}?") },
                text = {
                    Column(
                        modifier = Modifier.heightIn(max = 400.dp).verticalScroll(rememberScrollState()),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        pending.summary.sectionCounts.forEach { (section, count) -> Text("$section: $count") }
                        Text("These sections replace their current local data. Other data stays available. Anchor saves a recovery backup first.")
                    }
                },
                confirmButton = {
                    Button(
                        enabled = canRestoreBackup && !isBackupBusy,
                        onClick = {
                            pendingRestore = null
                            dataOperations.start("Restoring backup", allowed = canReplaceData, deniedMessage = dataReplacementBlockReason) {
                                val (count, recovery) = withContext(Dispatchers.IO) { db.restoreBackup(pending.json) }
                                onBackupRestored()
                                "Restored $count records. Recovery backup: ${recovery.absolutePath}"
                            }
                        },
                    ) { Text("Restore listed sections") }
                },
                dismissButton = { TextButton(onClick = { pendingRestore = null }) { Text("Cancel") } },
            )
        }

        DesktopSettingsSection("Backup & data") {
            DesktopSettingsInset {
                Column(
                    modifier = Modifier.fillMaxWidth(),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(imageVector = Icons.Default.Storage, contentDescription = null, tint = tokens.primary)
                        Spacer(modifier = Modifier.width(10.dp))
                        Column {
                            Text(
                                text = "Local Windows 11 Database",
                                style = MaterialTheme.typography.titleMedium,
                                fontWeight = FontWeight.Bold,
                                color = tokens.ink,
                            )
                            Text(
                                text = appDataDir.absolutePath,
                                style = MaterialTheme.typography.bodySmall,
                                color = tokens.muted,
                            )
                        }
                    }

                    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(
                            enabled = !isBackupBusy,
                            onClick = {
                                val dialog =
                                    java.awt.FileDialog(
                                        null as java.awt.Frame?,
                                        "Export Anchor Backup (.json)",
                                        java.awt.FileDialog.SAVE,
                                    )
                                dialog.file = "anchor_backup_${java.time.LocalDate.now()}.json"
                                dialog.isVisible = true
                                val dir = dialog.directory
                                val fileName = dialog.file
                                dialog.dispose()
                                if (dir != null && fileName != null) {
                                    val targetFile =
                                        File(
                                            dir,
                                            if (fileName.endsWith(".json", ignoreCase = true)) fileName else "$fileName.json",
                                        )
                                    dataOperations.start("Exporting backup") {
                                        withContext(Dispatchers.IO) { db.exportDataToFile(targetFile) }
                                        "Exported backup to ${targetFile.absolutePath}"
                                    }
                                }
                            },
                            border = BorderStroke(1.dp, tokens.beacon),
                        ) {
                            Icon(imageVector = Icons.Default.Download, contentDescription = null, modifier = Modifier.size(16.dp), tint = tokens.beacon)
                            Spacer(modifier = Modifier.width(6.dp))
                            Text("Export Backup (.json)", color = tokens.beacon)
                        }

                        OutlinedButton(
                            enabled = !isBackupBusy && canRestoreBackup,
                            onClick = {
                                val dialog =
                                    java.awt.FileDialog(
                                        null as java.awt.Frame?,
                                        "Restore Anchor Backup (.json)",
                                        java.awt.FileDialog.LOAD,
                                    )
                                dialog.file = "*.json"
                                dialog.isVisible = true
                                val dir = dialog.directory
                                val fileName = dialog.file
                                dialog.dispose()
                                if (dir != null && fileName != null) {
                                    val sourceFile = File(dir, fileName)
                                    dataOperations.start("Reading backup") {
                                        val pending = withContext(Dispatchers.IO) {
                                            val json = sourceFile.readText(Charsets.UTF_8)
                                            PendingDesktopRestore(sourceFile, json, db.previewBackup(json))
                                        }
                                        pendingRestore = pending
                                        null
                                    }
                                }
                            },
                            border = BorderStroke(1.dp, tokens.primary),
                        ) {
                            Icon(imageVector = Icons.Default.Refresh, contentDescription = null, modifier = Modifier.size(16.dp), tint = tokens.primary)
                            Spacer(modifier = Modifier.width(6.dp))
                            Text("Restore Backup (.json)", color = tokens.primary)
                        }

                        OutlinedButton(
                            onClick = {
                                runCatching {
                                    if (Desktop.isDesktopSupported()) {
                                        Desktop.getDesktop().open(appDataDir)
                                    }
                                }
                            },
                            border = BorderStroke(1.dp, tokens.primary),
                        ) {
                            Icon(imageVector = Icons.Default.Folder, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(modifier = Modifier.width(6.dp))
                            Text("Open Folder", color = tokens.primary)
                        }
                    }
                }

                if (!canRestoreBackup) {
                    Text(
                        text = dataReplacementBlockReason,
                        style = MaterialTheme.typography.bodySmall,
                        color = tokens.primary,
                        modifier = Modifier.padding(top = 10.dp),
                    )
                }



                Spacer(modifier = Modifier.height(16.dp))

                // Stats row
                FlowRow(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(14.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    StatPill("Total Sessions", "${harborState.totalSessions}")
                    StatPill("Focus Minutes", "${harborState.totalMinutes}m")
                    StatPill("Current Streak", "$currentStreakDays days")
                    StatPill("Milestones Done", "${tasks.count { it.isCompleted }}/${tasks.size}")
                }
                AnchorHairline()
                Text(
                    text = "Fresh start",
                    style = MaterialTheme.typography.titleSmall,
                    color = tokens.ink,
                )
                Text(
                    text = "Start fresh with a recovery backup of your current data.",
                    style = MaterialTheme.typography.bodySmall,
                    color = tokens.muted,
                )
                // Option 1: Clear Task Backlog
                ResetOptionRow(
                    title = "Clear Task Backlog (Inbox Zero)",
                    description = "Wipes lingering completed & overdue tasks and creates a clean 1-task anchor. Prevents avoidance when tasks pile up.",
                    buttonText = "Clear Backlog",
                    buttonColor = tokens.beacon,
                    onClick = { pendingResetAction = ResetType.CLEAR_TASKS },
                    enabled = !isBackupBusy && canRestoreBackup,
                )

                Spacer(modifier = Modifier.height(12.dp))

                // Option 2: Reset Focus History & Streak
                ResetOptionRow(
                    title = "Reset Focus Streak & Sessions",
                    description =
                        "Clears recorded sessions and resets progress to zero. Your next completed session starts Day 1. A recovery backup preserves your previous history.",
                    buttonText = "Reset Streak",
                    buttonColor = tokens.primary,
                    onClick = { pendingResetAction = ResetType.RESET_STREAK },
                    enabled = !isBackupBusy && canRestoreBackup,
                )

                Spacer(modifier = Modifier.height(12.dp))

                // Option 3: Factory Reset All Data
                ResetOptionRow(
                    title = "Reset Tasks & Progress",
                    description = "Clears tasks, assignments, courses, focus history, and harbor progress. Protection rules, class schedules, settings, and models remain.",
                    buttonText = "Reset Tasks & Progress",
                    buttonColor = tokens.clayRose,
                    onClick = { pendingResetAction = ResetType.FACTORY_RESET },
                    enabled = !isBackupBusy && canRestoreBackup,
                )
            }
        }

        // Anchor App Updates & Safe In-App Sync Card
        val updateState by DesktopUpdateManager.updateState.collectAsState()
        var updateLogs by remember { mutableStateOf<List<String>>(emptyList()) }

        DesktopSettingsSection("Updates") {
            DesktopSettingsInset {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "Anchor updates",
                            style = MaterialTheme.typography.titleSmall,
                            color = tokens.ink,
                        )
                        val envLabel =
                            if (DesktopUpdateManager.isGitEnvironment) {
                                "Git-managed (${DesktopUpdateManager.currentBranch})"
                            } else {
                                "Standalone"
                            }
                        Text(
                            text = "${DesktopUpdateManager.currentVersionTag} · ${DesktopUpdateManager.currentCommit} · $envLabel",
                            style = MaterialTheme.typography.bodySmall,
                            color = tokens.muted,
                        )
                    }

                    // Check for updates button
                    val isChecking = updateState is UpdateState.Checking
                    val isUpdating = updateState is UpdateState.Updating
                    OutlinedButton(
                        onClick = {
                            scope.launch {
                                DesktopUpdateManager.checkForUpdates(silent = false)
                            }
                        },
                        enabled = !isChecking && !isUpdating,
                        border = BorderStroke(1.dp, tokens.primary),
                    ) {
                        if (isChecking) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(16.dp),
                                strokeWidth = 2.dp,
                                color = tokens.primary,
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            Text("Checking...", color = tokens.primary)
                        } else {
                            Icon(
                                imageVector = Icons.Default.Refresh,
                                contentDescription = null,
                                modifier = Modifier.size(16.dp),
                                tint = tokens.primary,
                            )
                            Spacer(modifier = Modifier.width(6.dp))
                            Text("Check for Updates", color = tokens.primary)
                        }
                    }
                }

                Spacer(modifier = Modifier.height(16.dp))

                // State Details
                when (val state = updateState) {
                    is UpdateState.Idle -> {
                        Text(
                            text = "Anchor automatically checks GitHub for updates. Click \"Check for Updates\" anytime to verify without manual redownloads.",
                            style = MaterialTheme.typography.bodySmall,
                            color = tokens.muted,
                        )
                    }

                    is UpdateState.Checking -> {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(18.dp),
                                strokeWidth = 2.dp,
                                color = tokens.beacon,
                            )
                            Spacer(modifier = Modifier.width(10.dp))
                            Text(
                                text = "Checking remote GitHub repository for new commits & releases...",
                                style = MaterialTheme.typography.bodySmall,
                                color = tokens.ink2,
                            )
                        }
                    }

                    is UpdateState.Unavailable -> {
                        Text(
                            text = state.message,
                            style = MaterialTheme.typography.bodySmall,
                            color = tokens.ink2,
                        )
                    }

                    is UpdateState.UpToDate -> {
                        Surface(
                            shape = RoundedCornerShape(AnchorSpacing.radiusChip),
                            color = tokens.sageSoft.copy(alpha = 0.5f),
                            border = BorderStroke(1.dp, tokens.sage.copy(alpha = 0.4f)),
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Row(
                                modifier = Modifier.padding(14.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Icon(
                                    imageVector = Icons.Default.CheckCircle,
                                    contentDescription = null,
                                    tint = tokens.sage,
                                    modifier = Modifier.size(20.dp),
                                )
                                Spacer(modifier = Modifier.width(10.dp))
                                Column {
                                    Text(
                                        text = "Source checkout is up to date",
                                        style = MaterialTheme.typography.bodyMedium,
                                        fontWeight = FontWeight.Bold,
                                        color = tokens.sage,
                                    )
                                    Text(
                                        text =
                                            "No newer commits on origin/${state.branch}. " +
                                                "Checkout: ${state.currentVersion} • ${state.commitHash}.",
                                        style = MaterialTheme.typography.bodySmall,
                                        color = tokens.ink2,
                                    )
                                }
                            }
                        }
                    }

                    is UpdateState.UpdateAvailable -> {
                        Surface(
                            shape = RoundedCornerShape(AnchorSpacing.radiusChip),
                            color = tokens.beacon.copy(alpha = 0.1f),
                            border = BorderStroke(1.dp, tokens.beacon.copy(alpha = 0.5f)),
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Column(modifier = Modifier.padding(16.dp)) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Icon(
                                            imageVector = Icons.Default.Download,
                                            contentDescription = null,
                                            tint = tokens.beacon,
                                            modifier = Modifier.size(22.dp),
                                        )
                                        Spacer(modifier = Modifier.width(10.dp))
                                        Column {
                                            Text(
                                                text = "New Update Available! (${state.commitsBehind} new commit${if (state.commitsBehind > 1) "s" else ""})",
                                                style = MaterialTheme.typography.titleSmall,
                                                fontWeight = FontWeight.Bold,
                                                color = tokens.ink,
                                            )
                                            Text(
                                                text = "Latest: ${state.latestCommit}${if (state.latestTag != null) " (${state.latestTag})" else ""}",
                                                style = MaterialTheme.typography.bodySmall,
                                                color = tokens.beacon,
                                            )
                                        }
                                    }

                                    Button(
                                        onClick = {
                                            scope.launch {
                                                DesktopUpdateManager.performUpdate { log ->
                                                    updateLogs = updateLogs + log
                                                }
                                            }
                                        },
                                        colors =
                                            ButtonDefaults.buttonColors(
                                                containerColor = tokens.beacon,
                                                contentColor = tokens.beaconInk,
                                            ),
                                        shape = RoundedCornerShape(AnchorSpacing.radiusPill),
                                    ) {
                                        Icon(
                                            imageVector = Icons.Default.Download,
                                            contentDescription = null,
                                            modifier = Modifier.size(16.dp),
                                        )
                                        Spacer(modifier = Modifier.width(6.dp))
                                        Text("Update Anchor Now", fontWeight = FontWeight.Bold)
                                    }
                                }

                                if (state.changelog.isNotEmpty()) {
                                    Spacer(modifier = Modifier.height(12.dp))
                                    Text(
                                        text = "Recent Changes:",
                                        style = MaterialTheme.typography.labelSmall,
                                        fontWeight = FontWeight.Bold,
                                        color = tokens.ink2,
                                    )
                                    Spacer(modifier = Modifier.height(4.dp))
                                    Surface(
                                        color = tokens.paper2.copy(alpha = 0.8f),
                                        shape = RoundedCornerShape(6.dp),
                                        modifier = Modifier.fillMaxWidth(),
                                    ) {
                                        Column(modifier = Modifier.padding(10.dp)) {
                                            for (line in state.changelog.take(5)) {
                                                Text(
                                                    text = "• $line",
                                                    style = MaterialTheme.typography.bodySmall,
                                                    fontFamily = FontFamily.Monospace,
                                                    fontSize = 11.sp,
                                                    color = tokens.ink2,
                                                )
                                            }
                                            if (state.changelog.size > 5) {
                                                Text(
                                                    text = "... and ${state.changelog.size - 5} more commits",
                                                    style = MaterialTheme.typography.labelSmall,
                                                    color = tokens.muted,
                                                    modifier = Modifier.padding(top = 4.dp),
                                                )
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }

                    is UpdateState.Updating -> {
                        Surface(
                            shape = RoundedCornerShape(AnchorSpacing.radiusChip),
                            color = tokens.primary.copy(alpha = 0.1f),
                            border = BorderStroke(1.dp, tokens.primary.copy(alpha = 0.4f)),
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Column(modifier = Modifier.padding(16.dp)) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    CircularProgressIndicator(
                                        modifier = Modifier.size(20.dp),
                                        strokeWidth = 2.5.dp,
                                        color = tokens.primary,
                                    )
                                    Spacer(modifier = Modifier.width(10.dp))
                                    Text(
                                        text = state.stage,
                                        style = MaterialTheme.typography.bodyMedium,
                                        fontWeight = FontWeight.Bold,
                                        color = tokens.ink,
                                    )
                                }
                                if (state.logs.isNotEmpty()) {
                                    Spacer(modifier = Modifier.height(10.dp))
                                    Surface(
                                        color = tokens.paper3.copy(alpha = 0.85f),
                                        shape = RoundedCornerShape(6.dp),
                                        modifier = Modifier.fillMaxWidth(),
                                    ) {
                                        Column(modifier = Modifier.padding(8.dp)) {
                                            for (log in state.logs.takeLast(4)) {
                                                Text(
                                                    text = log,
                                                    style = MaterialTheme.typography.bodySmall,
                                                    fontFamily = FontFamily.Monospace,
                                                    fontSize = 10.sp,
                                                    color = tokens.primary.copy(alpha = 0.9f),
                                                )
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }

                    is UpdateState.UpdateSuccess -> {
                        Surface(
                            shape = RoundedCornerShape(AnchorSpacing.radiusChip),
                            color = tokens.sageSoft.copy(alpha = 0.7f),
                            border = BorderStroke(1.dp, tokens.sage),
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Row(
                                modifier = Modifier.padding(16.dp),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Icon(
                                        imageVector = Icons.Default.CheckCircle,
                                        contentDescription = null,
                                        tint = tokens.sage,
                                        modifier = Modifier.size(24.dp),
                                    )
                                    Spacer(modifier = Modifier.width(12.dp))
                                    Column {
                                        Text(
                                            text = "Update Complete!",
                                            style = MaterialTheme.typography.titleSmall,
                                            fontWeight = FontWeight.Bold,
                                            color = tokens.sage,
                                        )
                                        Text(
                                            text = state.message,
                                            style = MaterialTheme.typography.bodySmall,
                                            color = tokens.ink2,
                                        )
                                    }
                                }

                                if (state.requiresRestart) {
                                    Button(
                                        enabled = canRestoreBackup && !isBackupBusy,
                                        onClick = {
                                            DesktopUpdateManager.restartApplication()
                                        },
                                        colors =
                                            ButtonDefaults.buttonColors(
                                                containerColor = tokens.sage,
                                                contentColor = tokens.beaconInk,
                                            ),
                                        shape = RoundedCornerShape(AnchorSpacing.radiusPill),
                                    ) {
                                        Icon(
                                            imageVector = Icons.Default.RestartAlt,
                                            contentDescription = null,
                                            modifier = Modifier.size(16.dp),
                                        )
                                        Spacer(modifier = Modifier.width(6.dp))
                                        Text("Restart Anchor", fontWeight = FontWeight.Bold)
                                    }
                                    if (!canRestoreBackup || isBackupBusy) {
                                        Text(
                                            text = "Finish or reset your timer and let pending saves finish before restarting Anchor.",
                                            style = MaterialTheme.typography.bodySmall,
                                            color = tokens.ink2,
                                        )
                                    }
                                }
                            }
                        }
                    }

                    is UpdateState.Error -> {
                        Surface(
                            shape = RoundedCornerShape(AnchorSpacing.radiusChip),
                            color = tokens.clayRoseSoft.copy(alpha = 0.6f),
                            border = BorderStroke(1.dp, tokens.clayRose.copy(alpha = 0.5f)),
                            modifier = Modifier.fillMaxWidth(),
                        ) {
                            Column(modifier = Modifier.padding(16.dp)) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Icon(
                                        imageVector = Icons.Default.Warning,
                                        contentDescription = null,
                                        tint = tokens.clayRose,
                                        modifier = Modifier.size(20.dp),
                                    )
                                    Spacer(modifier = Modifier.width(10.dp))
                                    Text(
                                        text = state.message,
                                        style = MaterialTheme.typography.bodyMedium,
                                        fontWeight = FontWeight.Bold,
                                        color = tokens.clayRose,
                                    )
                                }
                                if (!state.details.isNullOrBlank()) {
                                    Spacer(modifier = Modifier.height(6.dp))
                                    Text(
                                        text = state.details,
                                        style = MaterialTheme.typography.bodySmall,
                                        fontFamily = FontFamily.Monospace,
                                        fontSize = 10.sp,
                                        color = tokens.ink2,
                                    )
                                }
                            }
                        }
                    }
                }

                Spacer(modifier = Modifier.height(14.dp))

                // Safe Persistence Reassurance Banner
                Row(
                    modifier =
                        Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(6.dp))
                            .background(tokens.paper2)
                            .padding(horizontal = 12.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(
                        imageVector = Icons.Default.Shield,
                        contentDescription = null,
                        tint = tokens.primary.copy(alpha = 0.8f),
                        modifier = Modifier.size(16.dp),
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                    Text(
                        text =
                            "Zero Data Loss Guarantee: Your focus sessions, streak, milestones, " +
                                "and settings in %APPDATA%\\Anchor are 100% preserved during all updates.",
                        style = MaterialTheme.typography.labelSmall,
                        color = tokens.muted,
                    )
                }
            }
        }

        DesktopSettingsSection("Licenses & about") {
            DesktopSettingsInset {
                TextButton(onClick = { showLicenses = true }) {
                    Text("License and third-party notices", color = tokens.primary)
                }
            }
        }
    }

    if (showDefaultDurationPicker) {
        DesktopCustomDurationDialog(
            initialMinutes = durationMinutes,
            onDismiss = { showDefaultDurationPicker = false },
            onConfirm = { minutes ->
                onDurationChanged(minutes)
                showDefaultDurationPicker = false
            },
            title = "Default Focus Duration",
            confirmLabel = "Save Default",
        )
    }

    // Confirmation Dialog for Clean Slate / Reset Actions
    pendingResetAction?.let { action ->
        Dialog(onDismissRequest = { pendingResetAction = null }) {
            Surface(
                modifier =
                    Modifier
                        .width(500.dp)
                        .clip(RoundedCornerShape(AnchorSpacing.radiusScene))
                        .border(
                            1.dp,
                            when (action) {
                                ResetType.CLEAR_TASKS -> tokens.beacon
                                ResetType.RESET_STREAK -> tokens.primary
                                ResetType.FACTORY_RESET -> tokens.clayRose
                            }.copy(alpha = 0.6f),
                            RoundedCornerShape(AnchorSpacing.radiusScene),
                        ),
                shape = RoundedCornerShape(AnchorSpacing.radiusScene),
                color = tokens.paper2,
            ) {
                Column(modifier = Modifier.padding(24.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(
                            modifier =
                                Modifier
                                    .size(40.dp)
                                    .clip(CircleShape)
                                    .background(
                                        when (action) {
                                            ResetType.CLEAR_TASKS -> tokens.beacon.copy(alpha = 0.2f)
                                            ResetType.RESET_STREAK -> tokens.primary.copy(alpha = 0.2f)
                                            ResetType.FACTORY_RESET -> tokens.clayRose.copy(alpha = 0.2f)
                                        },
                                    ),
                            contentAlignment = Alignment.Center,
                        ) {
                            Icon(
                                imageVector = Icons.Default.Warning,
                                contentDescription = null,
                                tint =
                                    when (action) {
                                        ResetType.CLEAR_TASKS -> tokens.beacon
                                        ResetType.RESET_STREAK -> tokens.primary
                                        ResetType.FACTORY_RESET -> tokens.clayRose
                                    },
                                modifier = Modifier.size(24.dp),
                            )
                        }
                        Spacer(modifier = Modifier.width(14.dp))
                        Column {
                            Text(
                                text =
                                    when (action) {
                                        ResetType.CLEAR_TASKS -> "Clear Task Backlog?"
                                        ResetType.RESET_STREAK -> "Reset Streak & Sessions?"
                                        ResetType.FACTORY_RESET -> "Reset Tasks & Progress?"
                                    },
                                style = MaterialTheme.typography.titleMedium,
                                fontWeight = FontWeight.Bold,
                                color = tokens.ink,
                            )
                            Text(
                                text = "A recovery backup is saved before this change.",
                                style = MaterialTheme.typography.bodySmall,
                                color = tokens.muted,
                            )
                        }
                    }

                    Spacer(modifier = Modifier.height(16.dp))

                    Text(
                        text =
                            when (action) {
                                ResetType.CLEAR_TASKS ->
                                    "This will delete all completed and pending tasks in your milestone list and replace them with 1 clean anchor starter task. Your focus minutes, streaks, block rules, and AI models will NOT be affected."
                                ResetType.RESET_STREAK ->
                                    "This will clear past focus session records and reset your streak to zero. Your next completed focus session starts Day 1. Your tasks and settings will NOT be affected."
                                ResetType.FACTORY_RESET ->
                                    "This clears tasks, assignments, courses, focus sessions, and harbor progress. Protection rules, class schedules, preferences, and downloaded models remain available."
                            },
                        style = MaterialTheme.typography.bodyMedium,
                        color = tokens.ink2,
                        lineHeight = 20.sp,
                    )

                    Spacer(modifier = Modifier.height(24.dp))

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.End,
                    ) {
                        OutlinedButton(
                            onClick = { pendingResetAction = null },
                            shape = RoundedCornerShape(AnchorSpacing.radiusPill),
                            border = BorderStroke(1.dp, tokens.rule),
                        ) {
                            Text("Cancel", color = tokens.ink)
                        }

                        Spacer(modifier = Modifier.width(12.dp))

                        Button(
                            enabled = !isBackupBusy && canRestoreBackup,
                            onClick = {
                                val currentAction = action
                                pendingResetAction = null
                                dataOperations.start("Resetting data", allowed = canReplaceData, deniedMessage = dataReplacementBlockReason) {
                                    val message = when (currentAction) {
                                        ResetType.CLEAR_TASKS -> {
                                            db.clearAllTasks()
                                            "Task backlog cleared. A starter task is ready."
                                        }
                                        ResetType.RESET_STREAK -> {
                                            db.resetFocusHistoryAndStreak()
                                            "Focus history reset. Your next completed focus session starts Day 1."
                                        }
                                        ResetType.FACTORY_RESET -> {
                                            db.resetAllData()
                                            "Tasks, assignments, courses, and focus progress reset."
                                        }
                                    }
                                    onBackupRestored()
                                    "$message Recovery backup: ${db.lastAutoBackupFile?.absolutePath}"
                                }
                            },
                            shape = RoundedCornerShape(AnchorSpacing.radiusPill),
                            colors =
                                ButtonDefaults.buttonColors(
                                    containerColor =
                                        when (action) {
                                            ResetType.CLEAR_TASKS -> tokens.beacon
                                            ResetType.RESET_STREAK -> tokens.primary
                                            ResetType.FACTORY_RESET -> tokens.clayRose
                                        },
                                    contentColor =
                                        when (action) {
                                            ResetType.CLEAR_TASKS -> tokens.beaconInk
                                            ResetType.RESET_STREAK -> MaterialTheme.colorScheme.onPrimary
                                            ResetType.FACTORY_RESET -> MaterialTheme.colorScheme.onError
                                        },
                                ),
                        ) {
                            Icon(imageVector = Icons.Default.RestartAlt, contentDescription = null, modifier = Modifier.size(16.dp))
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(
                                when (action) {
                                    ResetType.CLEAR_TASKS -> "Yes, Clear Tasks"
                                    ResetType.RESET_STREAK -> "Yes, Reset Streak"
                                    ResetType.FACTORY_RESET -> "Yes, Reset Tasks & Progress"
                                },
                                fontWeight = FontWeight.Bold,
                            )
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun StatPill(
    label: String,
    value: String,
) {
    val tokens = LocalAnchorTokens.current
    Column(
        modifier = Modifier
            .clip(RoundedCornerShape(AnchorSpacing.radiusChip))
            .background(tokens.paper3)
            .padding(horizontal = 14.dp, vertical = 10.dp),
    ) {
        Text(text = label, style = MaterialTheme.typography.labelSmall, color = tokens.muted)
        Spacer(modifier = Modifier.height(2.dp))
        Text(
            text = value,
            style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.Bold,
            color = tokens.primary,
        )
    }
}

@Composable
private fun ResetOptionRow(
    title: String,
    description: String,
    buttonText: String,
    buttonColor: Color,
    onClick: () -> Unit,
    enabled: Boolean = true,
) {
    val tokens = LocalAnchorTokens.current
    Column(modifier = Modifier.fillMaxWidth()) {
        Row(
            modifier = Modifier.padding(vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            Column(
                modifier =
                    Modifier
                        .weight(1f)
                        .padding(end = 16.dp),
            ) {
                Text(
                    text = title,
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.Bold,
                    color = tokens.ink,
                )
                Spacer(modifier = Modifier.height(2.dp))
                Text(
                    text = description,
                    style = MaterialTheme.typography.bodySmall,
                    color = tokens.muted,
                    fontSize = 12.sp,
                )
            }

            OutlinedButton(
                onClick = onClick,
                enabled = enabled,
                shape = RoundedCornerShape(AnchorSpacing.radiusPill),
                border = BorderStroke(1.dp, buttonColor.copy(alpha = 0.8f)),
                colors =
                    ButtonDefaults.outlinedButtonColors(
                        contentColor = buttonColor,
                    ),
            ) {
                Icon(imageVector = Icons.Default.RestartAlt, contentDescription = null, modifier = Modifier.size(14.dp))
                Spacer(modifier = Modifier.width(6.dp))
                Text(buttonText, fontWeight = FontWeight.Bold, fontSize = 12.sp)
            }
        }
    }
}
