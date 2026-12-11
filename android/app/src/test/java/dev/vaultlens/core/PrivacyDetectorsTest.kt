package dev.vaultlens.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PrivacyDetectorsTest {
    @Test fun ibanUsesCountryLengthAndModulo97() {
        assertTrue(PrivacyDetectors.isValidIban("DE89 3704 0044 0532 0130 00"))
        assertFalse(PrivacyDetectors.isValidIban("DE88 3704 0044 0532 0130 00"))
        assertFalse(PrivacyDetectors.isValidIban("DE8937040044053201300"))
    }

    @Test fun cardRequiresKnownIssuerAndLuhnChecksum() {
        assertTrue(PrivacyDetectors.isPlausibleCardNumber("4111 1111 1111 1111"))
        assertFalse(PrivacyDetectors.isPlausibleCardNumber("4111 1111 1111 1112"))
        assertFalse(PrivacyDetectors.isPlausibleCardNumber("9111 1111 1111 1111"))
    }

    @Test fun germanTaxIdChecksumAndDigitPatternAreChecked() {
        assertTrue(PrivacyDetectors.isValidGermanTaxId("001 234 567 85"))
        assertFalse(PrivacyDetectors.isValidGermanTaxId("001 234 567 84"))
        assertFalse(PrivacyDetectors.isValidGermanTaxId("11111111111"))
    }

    @Test fun maskingDoesNotExposeShortValues() {
        assertEquals("••••", PrivacyDetectors.maskSensitive("12"))
        assertTrue(PrivacyDetectors.maskSensitive("DE89370400440532013000").endsWith("3000"))
        assertFalse(PrivacyDetectors.maskSensitive("DE89370400440532013000").contains("DE89"))
    }

    @Test fun greenZoneAllowsOnlyReadOnlyOperations() {
        assertTrue(ZoneGuard.check(SecurityZone.GREEN, OperationKind.READ_ONLY).allowed)
        assertFalse(ZoneGuard.check(SecurityZone.GREEN, OperationKind.MUTATING).allowed)
        assertFalse(ZoneGuard.check(SecurityZone.GREEN, OperationKind.DESTRUCTIVE).allowed)
        assertFalse(ZoneGuard.check(SecurityZone.RED, OperationKind.READ_ONLY).allowed)
    }
}
