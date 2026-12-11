package dev.vaultlens.core

object PrivacyDetectors {
    private val ibanLengths = mapOf(
        "AD" to 24, "AE" to 23, "AL" to 28, "AT" to 20, "AZ" to 28,
        "BA" to 20, "BE" to 16, "BG" to 22, "BH" to 22, "BR" to 29,
        "BY" to 28, "CH" to 21, "CR" to 22, "CY" to 28, "CZ" to 24,
        "DE" to 22, "DK" to 18, "DO" to 28, "EE" to 20, "EG" to 29,
        "ES" to 24, "FI" to 18, "FO" to 18, "FR" to 27, "GB" to 22,
        "GE" to 22, "GI" to 23, "GL" to 18, "GR" to 27, "GT" to 28,
        "HR" to 21, "HU" to 28, "IE" to 22, "IL" to 23, "IQ" to 23,
        "IS" to 26, "IT" to 27, "JO" to 30, "KW" to 30, "KZ" to 20,
        "LB" to 28, "LC" to 32, "LI" to 21, "LT" to 20, "LU" to 20,
        "LV" to 21, "MC" to 27, "MD" to 24, "ME" to 22, "MK" to 19,
        "MR" to 27, "MT" to 31, "MU" to 30, "NL" to 18, "NO" to 15,
        "PK" to 24, "PL" to 28, "PS" to 29, "PT" to 25, "QA" to 29,
        "RO" to 24, "RS" to 22, "SA" to 24, "SC" to 31, "SE" to 24,
        "SI" to 19, "SK" to 24, "SM" to 27, "ST" to 25, "SV" to 28,
        "TL" to 23, "TN" to 24, "TR" to 26, "UA" to 29, "VA" to 22,
        "VG" to 24, "XK" to 20,
    )

    fun isValidIban(value: String): Boolean {
        val iban = value.filterNot(Char::isWhitespace).uppercase()
        if (iban.length < 4 || iban.any { !it.isLetterOrDigit() }) return false
        if (ibanLengths[iban.take(2)] != iban.length || !iban[0].isLetter() || !iban[1].isLetter()) return false
        var remainder = 0
        (iban.drop(4) + iban.take(4)).forEach { c ->
            val digits = if (c.isDigit()) c.toString() else (c.code - 'A'.code + 10).toString()
            digits.forEach { d -> remainder = (remainder * 10 + d.digitToInt()) % 97 }
        }
        return remainder == 1
    }

    /** Luhn checksum plus deliberately conservative issuer-prefix plausibility. */
    fun isPlausibleCardNumber(value: String): Boolean {
        val digits = value.filter(Char::isDigit)
        if (digits.length !in 13..19 || value.any { !it.isDigit() && !it.isWhitespace() && it != '-' }) return false
        val issuerLooksValid = when {
            digits.startsWith("4") -> digits.length in 13..19
            digits.startsWith("34") || digits.startsWith("37") -> digits.length == 15
            digits.take(2).toIntOrNull()?.let { it in 51..55 } == true -> digits.length == 16
            digits.take(4).toIntOrNull()?.let { it in 2221..2720 } == true -> digits.length == 16
            digits.startsWith("6011") || digits.startsWith("65") || digits.take(3).toIntOrNull()?.let { it in 644..649 } == true -> digits.length in 16..19
            digits.startsWith("3528") || digits.take(2).toIntOrNull()?.let { it in 36..38 } == true -> digits.length in 14..19
            else -> false
        }
        if (!issuerLooksValid) return false
        val sum = digits.reversed().mapIndexed { index, char ->
            var n = char.digitToInt()
            if (index % 2 == 1) {
                n *= 2
                if (n > 9) n -= 9
            }
            n
        }.sum()
        return sum % 10 == 0
    }

    /** Validates the German tax ID's digit structure and ISO/IEC 7064 MOD 11,10 checksum. */
    fun isValidGermanTaxId(value: String): Boolean {
        val digits = value.filterNot(Char::isWhitespace)
        if (digits.length != 11 || digits.any { !it.isDigit() }) return false
        val firstTen = digits.take(10).map(Char::digitToInt)
        val frequencies = firstTen.groupingBy { it }.eachCount()
        if (frequencies.values.count { it == 2 } != 1 || frequencies.values.any { it > 2 }) return false
        var product = 10
        firstTen.forEach { digit ->
            var sum = (digit + product) % 10
            if (sum == 0) sum = 10
            product = (2 * sum) % 11
        }
        val check = (11 - product) % 10
        return check == digits.last().digitToInt()
    }

    /** Default presentation mask: preserve only a short suffix, never reveal full values. */
    fun maskSensitive(value: String): String {
        val compact = value.filterNot(Char::isWhitespace)
        if (compact.isEmpty()) return ""
        val visible = minOf(4, compact.length / 3)
        return "•".repeat((compact.length - visible).coerceAtLeast(4)) + compact.takeLast(visible)
    }
}

enum class SecurityZone { GREEN, YELLOW, RED }
enum class OperationKind { READ_ONLY, MUTATING, DESTRUCTIVE }

data class GuardDecision(val allowed: Boolean, val reason: String)

/** The currently shipped MVP is read-only: there is no path that grants mutation permits. */
object ZoneGuard {
    fun check(zone: SecurityZone, operation: OperationKind): GuardDecision = when {
        operation == OperationKind.DESTRUCTIVE -> GuardDecision(false, "Destructive operations are disabled.")
        operation == OperationKind.MUTATING -> GuardDecision(false, "Mutations are locked in this read-only build.")
        zone == SecurityZone.RED -> GuardDecision(false, "Red-zone operations are disabled.")
        else -> GuardDecision(true, "Read-only operation.")
    }
}
