"""Unit tests for :mod:`pycbor.decoder`, including well-formedness checks."""

from datetime import datetime, timezone
from decimal import Decimal

import pytest

import pycbor
from pycbor import CBORDecodeError, CBORSimpleValue, CBORTag, undefined


class TestBasicDecoding:
    def test_unsigned(self):
        assert pycbor.loads(b"\x1b\xff\xff\xff\xff\xff\xff\xff\xff") == 2**64 - 1

    def test_negative(self):
        assert pycbor.loads(b"\x3b\xff\xff\xff\xff\xff\xff\xff\xff") == -(2**64)

    def test_indefinite_bytes(self):
        assert pycbor.loads(bytes.fromhex("5f42010243030405ff")) == b"\x01\x02\x03\x04\x05"

    def test_indefinite_text(self):
        assert pycbor.loads(bytes.fromhex("7f657374726561646d696e67ff")) == "streaming"

    def test_immutable_arrays_are_tuples(self):
        assert pycbor.loads(b"\x83\x01\x02\x03", immutable=True) == (1, 2, 3)


class TestSemanticTags:
    def test_datetime_string_with_z(self):
        dt = pycbor.loads(bytes.fromhex("c074323031332d30332d32315432303a30343a30305a"))
        assert dt == datetime(2013, 3, 21, 20, 4, 0, tzinfo=timezone.utc)

    def test_epoch_datetime(self):
        dt = pycbor.loads(bytes.fromhex("c11a514b67b0"))
        assert dt == datetime(2013, 3, 21, 20, 4, 0, tzinfo=timezone.utc)

    def test_positive_bignum(self):
        assert pycbor.loads(bytes.fromhex("c249010000000000000000")) == 2**64

    def test_negative_bignum(self):
        assert pycbor.loads(bytes.fromhex("c349010000000000000000")) == -(2**64) - 1

    def test_decimal_fraction(self):
        assert pycbor.loads(bytes.fromhex("c48221196ab3")) == Decimal("273.15")

    def test_bigfloat(self):
        # tag 5, [-1, 3] == 3 * 2**-1 == 1.5
        assert pycbor.loads(bytes.fromhex("c5822003")) == Decimal("1.5")

    def test_self_described(self):
        # tag 55799 is a transparent "this is CBOR" marker.
        assert pycbor.loads(bytes.fromhex("d9d9f701")) == 1

    def test_unknown_tag_preserved(self):
        result = pycbor.loads(bytes.fromhex("d74401020304"))
        assert result == CBORTag(23, b"\x01\x02\x03\x04")

    def test_tag_hook(self):
        def hook(decoder, tag):
            if tag.tag == 23:
                return ("expected-base16", tag.value)
            return tag

        result = pycbor.loads(bytes.fromhex("d74401020304"), tag_hook=hook)
        assert result == ("expected-base16", b"\x01\x02\x03\x04")


class TestSimpleValues:
    def test_false_true_null_undefined(self):
        assert pycbor.loads(b"\xf4") is False
        assert pycbor.loads(b"\xf5") is True
        assert pycbor.loads(b"\xf6") is None
        assert pycbor.loads(b"\xf7") is undefined

    def test_simple_value_direct(self):
        assert pycbor.loads(b"\xf0") == CBORSimpleValue(16)

    def test_simple_value_extended(self):
        assert pycbor.loads(b"\xf8\xff") == CBORSimpleValue(255)


class TestWellFormedness:
    def test_premature_end(self):
        with pytest.raises(CBORDecodeError):
            pycbor.loads(b"\x18")  # says "1 byte follows" but none does

    def test_empty_stream(self):
        with pytest.raises(CBORDecodeError):
            pycbor.loads(b"")

    def test_trailing_bytes(self):
        with pytest.raises(CBORDecodeError):
            pycbor.loads(b"\x01\x02")

    def test_reserved_additional_info(self):
        # additional info 28 is reserved for major type 0.
        with pytest.raises(CBORDecodeError):
            pycbor.loads(b"\x1c")

    def test_integer_indefinite_is_illegal(self):
        with pytest.raises(CBORDecodeError):
            pycbor.loads(b"\x1f")

    def test_bad_utf8(self):
        with pytest.raises(CBORDecodeError):
            pycbor.loads(b"\x62\xff\xff")  # text string with invalid UTF-8

    def test_unexpected_break(self):
        with pytest.raises(CBORDecodeError):
            pycbor.loads(b"\xff")

    def test_break_in_definite_array(self):
        with pytest.raises(CBORDecodeError):
            pycbor.loads(b"\x83\x01\xff")

    def test_one_byte_simple_below_32_illegal(self):
        # Values 0-31 must use the single-byte form, not 0xf8.
        with pytest.raises(CBORDecodeError):
            pycbor.loads(b"\xf8\x1f")

    def test_indefinite_byte_chunk_must_be_definite(self):
        # A nested indefinite byte string is not a valid chunk.
        with pytest.raises(CBORDecodeError):
            pycbor.loads(b"\x5f\x5f\xff\xff")


class TestNestedStructures:
    def test_deep_nesting(self):
        data = bytes.fromhex("bf61610161629f0203ffff")
        assert pycbor.loads(data) == {"a": 1, "b": [2, 3]}

    def test_array_key_becomes_tuple(self):
        # Map with an array key: decoded key is made hashable as a tuple.
        # {[1]: 2} -> a1 81 01 02
        assert pycbor.loads(bytes.fromhex("a18101 02".replace(" ", ""))) == {(1,): 2}
