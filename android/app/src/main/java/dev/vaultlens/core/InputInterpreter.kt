package dev.vaultlens.core

import java.util.Locale
import kotlin.math.ln

/** Result of bounded, read-only inspection of an input stream. */
data class InputAssessment(
    val displayName: String,
    val bytesObserved: Long,
    val sampleBytes: Int,
    val detectedType: String,
    val magicMismatch: Boolean,
    val shannonEntropy: Double,
    val warnings: List<String>,
)

object InputInterpreter {
    private const val SAMPLE_LIMIT = 64 * 1024
    private val signatures = listOf(
        Signature("PDF", byteArrayOf(0x25, 0x50, 0x44, 0x46, 0x2d), listOf("pdf")),
        Signature("ZIP/OOXML", byteArrayOf(0x50, 0x4b, 0x03, 0x04), listOf("zip", "docx", "xlsx", "pptx", "jar")),
        Signature("PNG", byteArrayOf(0x89.toByte(), 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a), listOf("png")),
        Signature("JPEG", byteArrayOf(0xff.toByte(), 0xd8.toByte(), 0xff.toByte()), listOf("jpg", "jpeg")),
        Signature("GIF", "GIF8".toByteArray(Charsets.US_ASCII), listOf("gif")),
        Signature("GZIP", byteArrayOf(0x1f, 0x8b.toByte()), listOf("gz", "tgz")),
        Signature("7-Zip", byteArrayOf(0x37, 0x7a, 0xbc.toByte(), 0xaf.toByte(), 0x27, 0x1c), listOf("7z")),
        Signature("SQLite", "SQLite format 3\u0000".toByteArray(Charsets.US_ASCII), listOf("db", "sqlite", "sqlite3")),
    )

    /** Reads at most [SAMPLE_LIMIT] bytes from [read], but drains the stream to count its size. */
    fun inspect(displayName: String, read: ((ByteArray, Int, Int) -> Int)): InputAssessment {
        val sample = ByteArray(SAMPLE_LIMIT)
        val buffer = ByteArray(8192)
        var sampleSize = 0
        var total = 0L
        while (true) {
            val count = read(buffer, 0, buffer.size)
            if (count < 0) break
            if (count == 0) continue
            total = Math.addExact(total, count.toLong())
            val copy = minOf(count, SAMPLE_LIMIT - sampleSize)
            if (copy > 0) {
                buffer.copyInto(sample, sampleSize, 0, copy)
                sampleSize += copy
            }
        }
        val bytes = sample.copyOf(sampleSize)
        val ext = displayName.substringAfterLast('.', "").lowercase(Locale.ROOT)
        val signature = signatures.firstOrNull { bytes.startsWith(it.magic) }
        val mismatch = signature != null && ext.isNotEmpty() && ext !in signature.extensions
        val warnings = buildList {
            if (total == 0L) add("Die Datei ist leer.")
            if (mismatch) add("Endung .$ext passt nicht zum Inhalt (${signature!!.label}).")
            if (bytes.isNotEmpty() && entropy(bytes) >= 7.5) add("Hohe Entropie: mögliches komprimiertes oder verschlüsseltes Material.")
            if (signature == null && bytes.isNotEmpty()) add("Unbekannter Dateikopf; Ergebnisse aus Dateiendungen sind nicht verlässlich.")
        }
        return InputAssessment(
            displayName = displayName,
            bytesObserved = total,
            sampleBytes = sampleSize,
            detectedType = signature?.label ?: "Unbekannt",
            magicMismatch = mismatch,
            shannonEntropy = entropy(bytes),
            warnings = warnings,
        )
    }

    fun entropy(bytes: ByteArray): Double {
        if (bytes.isEmpty()) return 0.0
        val counts = IntArray(256)
        bytes.forEach { counts[it.toInt() and 0xff]++ }
        val n = bytes.size.toDouble()
        return counts.asSequence().filter { it > 0 }.sumOf { count ->
            val p = count / n
            -p * (ln(p) / ln(2.0))
        }
    }

    private fun ByteArray.startsWith(prefix: ByteArray): Boolean =
        size >= prefix.size && prefix.indices.all { this[it] == prefix[it] }

    private data class Signature(val label: String, val magic: ByteArray, val extensions: List<String>)
}
