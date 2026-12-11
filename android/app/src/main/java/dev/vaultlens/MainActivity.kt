package dev.vaultlens

import android.net.Uri
import android.os.Bundle
import android.provider.OpenableColumns
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.core.view.WindowCompat
import androidx.lifecycle.lifecycleScope
import dev.vaultlens.core.InputAssessment
import dev.vaultlens.core.InputInterpreter
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.InputStream

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        WindowCompat.setDecorFitsSystemWindows(window, false)
        setContent {
            var assessment by remember { mutableStateOf<InputAssessment?>(null) }
            var message by remember { mutableStateOf("Import liest nur die ausgewählte Datei; Originale werden nicht verändert.") }
            val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
                if (uri != null) {
                    message = "Analysiere ausgewählte Datei…"
                    lifecycleScope.launch {
                        runCatching { inspect(uri) }
                            .onSuccess { assessment = it; message = "Read-only-Prüfung abgeschlossen." }
                            .onFailure { message = "Import fehlgeschlagen: ${it.message ?: "unbekannter Fehler"}" }
                    }
                }
            }

            MaterialTheme {
                Surface(color = MaterialTheme.colorScheme.background) {
                    Column(
                        modifier = Modifier.fillMaxSize()
                            .padding(WindowInsets.safeDrawing.asPaddingValues())
                            .padding(horizontal = 24.dp, vertical = 20.dp),
                        verticalArrangement = Arrangement.spacedBy(16.dp),
                    ) {
                        Text("VaultLens", style = MaterialTheme.typography.headlineLarge)
                        Text("Lokale, read-only Dateivorprüfung", style = MaterialTheme.typography.titleMedium)
                        Card(Modifier.fillMaxWidth()) {
                            Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                                Text("Sicherheitszone: GRÜN · Änderungen gesperrt")
                                Text(message, style = MaterialTheme.typography.bodyMedium)
                                Button(onClick = { picker.launch(arrayOf("*/*")) }) {
                                    Text("Datei auswählen")
                                }
                            }
                        }
                        assessment?.let { result ->
                            Card(Modifier.fillMaxWidth()) {
                                LazyColumn(
                                    modifier = Modifier.padding(18.dp),
                                    verticalArrangement = Arrangement.spacedBy(8.dp),
                                ) {
                                    item { Text(result.displayName, style = MaterialTheme.typography.titleMedium) }
                                    item { Text("Erkannter Typ: ${result.detectedType}") }
                                    item { Text("Größe: ${result.bytesObserved} Bytes · analysierte Stichprobe: ${result.sampleBytes} Bytes") }
                                    item { Text("Shannon-Entropie: ${"%.2f".format(result.shannonEntropy)} bit/Byte") }
                                    item { Text("Dateiendung/Inhalt abweichend: ${if (result.magicMismatch) "Ja" else "Nein"}") }
                                    items(result.warnings.size) { index -> Text("• ${result.warnings[index]}") }
                                }
                            }
                        }
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                            Text("Offline · keine Telemetrie")
                            Text("v${BuildConfig.VERSION_NAME}")
                        }
                    }
                }
            }
        }
    }

    private suspend fun inspect(uri: Uri): InputAssessment = withContext(Dispatchers.IO) {
        val name = contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
            ?.use { cursor -> if (cursor.moveToFirst()) cursor.getString(0) else null }
            ?: "ausgewählte Datei"
        val stream = contentResolver.openInputStream(uri) ?: error("Datei-Provider lieferte keinen Lesestream")
        stream.use { input -> InputInterpreter.inspect(name) { buffer, offset, length -> input.read(buffer, offset, length) } }
    }
}
