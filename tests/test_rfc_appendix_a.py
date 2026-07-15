"""Conformance tests against the examples in RFC 8949, Appendix A.

Appendix A ("Examples of Encoded CBOR Data Items") lists the diagnostic
notation and the hexadecimal encoding for a broad set of data items. This
module reproduces that table and checks both encoding and decoding.

Reference: https://www.rfc-editor.org/rfc/rfc8949.html#name-examples-of-encoded-cbor-da
"""

import math

import pytest

import pycbor
from pycbor import CBORSimpleValue, CBORTag, undefined

# Each entry: (python_value, hex, roundtrips)
# ``roundtrips`` is False when decoding produces a different (but equivalent)
# Python object than the input, or when the encoder's preferred form differs
# from the appendix's non-preferred example.
APPENDIX_A = [
    # Unsigned integers (major type 0)
    (0, "00", True),
    (1, "01", True),
    (10, "0a", True),
    (23, "17", True),
    (24, "1818", True),
    (25, "1819", True),
    (100, "1864", True),
    (1000, "1903e8", True),
    (1000000, "1a000f4240", True),
    (1000000000000, "1b000000e8d4a51000", True),
    (18446744073709551615, "1bffffffffffffffff", True),
    # Negative integers (major type 1)
    (-1, "20", True),
    (-10, "29", True),
    (-100, "3863", True),
    (-1000, "3903e7", True),
    (-18446744073709551616, "3bffffffffffffffff", True),
    # Bignums (tags 2 and 3)
    (18446744073709551616, "c249010000000000000000", True),
    (-18446744073709551617, "c349010000000000000000", True),
    # Byte strings (major type 2)
    (b"", "40", True),
    (b"\x01\x02\x03\x04", "4401020304", True),
    # Text strings (major type 3)
    ("", "60", True),
    ("a", "6161", True),
    ("IETF", "6449455446", True),
    ('"\\', "62225c", True),
    ("ü", "62c3bc", True),
    ("水", "63e6b0b4", True),
    ("\U00010151", "64f0908591", True),
    # Arrays (major type 4)
    ([], "80", True),
    ([1, 2, 3], "83010203", True),
    ([1, [2, 3], [4, 5]], "8301820203820405", True),
    (list(range(1, 26)), "98190102030405060708090a0b0c0d0e0f101112131415161718181819", True),
    # Maps (major type 5)
    ({}, "a0", True),
    ({1: 2, 3: 4}, "a201020304", True),
    ({"a": 1, "b": [2, 3]}, "a26161016162820203", True),
    (["a", {"b": "c"}], "826161a161626163", True),
    (
        {"a": "A", "b": "B", "c": "C", "d": "D", "e": "E"},
        "a56161614161626142616361436164614461656145",
        True,
    ),
    # Simple values (major type 7)
    (False, "f4", True),
    (True, "f5", True),
    (None, "f6", True),
    (undefined, "f7", True),
    (CBORSimpleValue(16), "f0", True),
    (CBORSimpleValue(255), "f8ff", True),
    # Tags
    (CBORTag(0, "2013-03-21T20:04:00Z"), "c074323031332d30332d32315432303a30343a30305a", False),
    (CBORTag(1, 1363896240), "c11a514b67b0", False),
    (CBORTag(23, b"\x01\x02\x03\x04"), "d74401020304", True),
    (CBORTag(24, b"\x64IETF"), "d818456449455446", True),
    (CBORTag(32, "http://www.example.com"), "d82076687474703a2f2f7777772e6578616d706c652e636f6d", True),
]


@pytest.mark.parametrize("value, hexstr, roundtrips", APPENDIX_A)
def test_encode_matches_appendix(value, hexstr, roundtrips):
    assert pycbor.dumps(value).hex() == hexstr


@pytest.mark.parametrize("value, hexstr, roundtrips", APPENDIX_A)
def test_decode_matches_appendix(value, hexstr, roundtrips):
    if not roundtrips:
        pytest.skip("decoding produces an equivalent but different object")
    assert pycbor.loads(bytes.fromhex(hexstr)) == value


# Floating point examples are compared numerically because the encoder emits
# 64-bit doubles by default while the appendix shows preferred (shortest) forms.
FLOAT_DECODE = [
    ("f90000", 0.0),
    ("f98000", -0.0),
    ("f93c00", 1.0),
    ("fb3ff199999999999a", 1.1),
    ("f93e00", 1.5),
    ("f97bff", 65504.0),
    ("fa47c35000", 100000.0),
    ("fa7f7fffff", 3.4028234663852886e38),
    ("fb7e37e43c8800759c", 1.0e300),
    ("f90001", 5.960464477539063e-08),
    ("f90400", 6.103515625e-05),
    ("f9c400", -4.0),
    ("fbc010666666666666", -4.1),
]


@pytest.mark.parametrize("hexstr, expected", FLOAT_DECODE)
def test_decode_floats(hexstr, expected):
    assert pycbor.loads(bytes.fromhex(hexstr)) == expected


SPECIAL_FLOATS = [
    ("f97c00", math.inf),
    ("f9fc00", -math.inf),
    ("fa7f800000", math.inf),
    ("fb7ff0000000000000", math.inf),
]


@pytest.mark.parametrize("hexstr, expected", SPECIAL_FLOATS)
def test_decode_special_floats(hexstr, expected):
    assert pycbor.loads(bytes.fromhex(hexstr)) == expected


def test_decode_nan():
    assert math.isnan(pycbor.loads(bytes.fromhex("f97e00")))


# Indefinite-length examples from Appendix A.
INDEFINITE = [
    ("5f42010243030405ff", b"\x01\x02\x03\x04\x05"),
    ("7f657374726561646d696e67ff", "streaming"),
    ("9fff", []),
    ("9f018202039f0405ffff", [1, [2, 3], [4, 5]]),
    ("9f01820203820405ff", [1, [2, 3], [4, 5]]),
    ("83018202039f0405ff", [1, [2, 3], [4, 5]]),
    ("83019f0203ff820405", [1, [2, 3], [4, 5]]),
    ("9f0102030405060708090a0b0c0d0e0f101112131415161718181819ff", list(range(1, 26))),
    ("bf61610161629f0203ffff", {"a": 1, "b": [2, 3]}),
    ("826161bf61626163ff", ["a", {"b": "c"}]),
    ("bf6346756ef563416d7421ff", {"Fun": True, "Amt": -2}),
]


@pytest.mark.parametrize("hexstr, expected", INDEFINITE)
def test_decode_indefinite(hexstr, expected):
    assert pycbor.loads(bytes.fromhex(hexstr)) == expected
