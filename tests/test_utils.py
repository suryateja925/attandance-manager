"""Tests for utility functions."""

import pytest
from app.utils import (
    validate_phone_e164,
    normalize_phone,
    mask_phone,
    mask_secret,
    generate_call_id,
)


class TestPhoneValidation:
    """Test phone number validation."""

    def test_valid_e164(self):
        valid, err = validate_phone_e164("+919876543210")
        assert valid is True
        assert err is None

    def test_valid_12_digit(self):
        valid, err = validate_phone_e164("919876543210")
        assert valid is True

    def test_valid_10_digit_indian(self):
        valid, err = validate_phone_e164("9876543210")
        assert valid is True

    def test_valid_with_leading_zero(self):
        valid, err = validate_phone_e164("09876543210")
        assert valid is True

    def test_empty_phone(self):
        valid, err = validate_phone_e164("")
        assert valid is False
        assert "empty" in err.lower()

    def test_none_phone(self):
        valid, err = validate_phone_e164(None)
        assert valid is False

    def test_too_short(self):
        valid, err = validate_phone_e164("123")
        assert valid is False

    def test_with_spaces(self):
        valid, err = validate_phone_e164("+91 98765 43210")
        assert valid is True

    def test_with_dashes(self):
        valid, err = validate_phone_e164("+91-98765-43210")
        assert valid is True


class TestPhoneNormalization:
    """Test phone number normalization."""

    def test_e164_passthrough(self):
        assert normalize_phone("+919876543210") == "+919876543210"

    def test_10_digit_to_e164(self):
        assert normalize_phone("9876543210") == "+919876543210"

    def test_12_digit_to_e164(self):
        assert normalize_phone("919876543210") == "+919876543210"

    def test_leading_zero(self):
        assert normalize_phone("09876543210") == "+919876543210"

    def test_with_spaces(self):
        assert normalize_phone("+91 98765 43210") == "+919876543210"


class TestMasking:
    """Test secret and phone masking."""

    def test_mask_phone(self):
        masked = mask_phone("+919876543210")
        # First 5 chars shown, rest masked
        assert masked.startswith("+9198")
        assert "*" in masked

    def test_mask_secret(self):
        masked = mask_secret("supersecretkey123", visible=4)
        assert masked.startswith("sup")
        assert "*" in masked

    def test_mask_short_value(self):
        masked = mask_secret("abc")
        assert masked == "****"


class TestCallId:
    """Test call ID generation."""

    def test_call_id_format(self):
        call_id = generate_call_id("CS2024001")
        assert call_id.startswith("CALL_CS2024001_")
        assert len(call_id) > 20

    def test_call_id_unique(self):
        id1 = generate_call_id("CS2024001")
        id2 = generate_call_id("CS2024001")
        assert id1 != id2
