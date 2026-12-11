package dev.vaultlens.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class InputInterpreterTest {
    @Test fun identifiesHeaderAndDetectsExtensionMismatchWithoutMutation() {
        val pdf = "%PDF-1.7\nbody".toByteArray()
        var cursor = 0
        val result = InputInterpreter.inspect("report.jpg") { out, offset, length ->
            if (cursor == pdf.size) -1 else {
                val count = minOf(length, pdf.size - cursor)
                pdf.copyInto(out, offset, cursor, cursor + count)
                cursor += count
                count
            }
        }
        assertEquals(pdf.size.toLong(), result.bytesObserved)
        assertEquals("PDF", result.detectedType)
        assertTrue(result.magicMismatch)
        assertFalse(result.warnings.isEmpty())
        assertEquals("%PDF-1.7\nbody", String(pdf))
    }

    @Test fun entropyOfSingleRepeatedByteIsZero() {
        assertEquals(0.0, InputInterpreter.entropy(ByteArray(32) { 7 }), 0.0001)
    }
}
