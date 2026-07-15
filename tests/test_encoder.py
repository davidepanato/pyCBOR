"""Unit tests for :mod:`pycbor.encoder`."""

import math
from collections import OrderedDict
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction

import pytest

import pycbor
from pycbor import CBOREncodeError, CBORSimpleValue, CBORTag, undefined


class TestIntegers:
    def test_head_boundaries(self):
        # The five length encodings switch at 24, 256, 65536, 2**32.
        assert pycbor.dumps(23).hex() == "17"
        assert pycbor.dumps(24).hex() == "1818"
        assert pycbor.dumps(255).hex() == "18ff"
        assert pycbor.dumps(256).hex() == "190100"
        assert pycbor.dumps(65535).hex() == "19ffff"
        assert pycbor.dumps(65536).hex() == "1a00010000"
        assert pycbor.dumps(4294967295).hex() == "1affffffff"
        assert pycbor.dumps(4294967296).hex() == "1b0000000100000000"

    def test_max_uint64(self):
        assert pycbor.dumps(2**64 - 1).hex() == "1bffffffffffffffff"

    def test_bignum_positive(self):
        assert pycbor.dumps(2**64).hex() == "c249010000000000000000"

    def test_bignum_negative(self):
        assert pycbor.dumps(-(2**64) - 1).hex() == "c349010000000000000000"

    def test_bool_not_treated_as_int(self):
        assert pycbor.dumps(True).hex() == "f5"
        assert pycbor.dumps(False).hex() == "f4"


class TestStrings:
    def test_unicode(self):
        assert pycbor.dumps("水").hex() == "63e6b0b4"

    def test_bytearray(self):
        assert pycbor.dumps(bytearray(b"\x01\x02")).hex() == "42" + "0102"


class TestFloats:
    def test_default_is_double(self):
        assert pycbor.dumps(1.5).hex() == "fb3ff8000000000000"

    def test_canonical_half(self):
        assert pycbor.dumps(1.5, canonical=True).hex() == "f93e00"

    def test_canonical_single(self):
        assert pycbor.dumps(100000.0, canonical=True).hex() == "fa47c35000"

    def test_canonical_double(self):
        assert pycbor.dumps(1.1, canonical=True).hex() == "fb3ff199999999999a"

    def test_canonical_nan(self):
        assert pycbor.dumps(float("nan"), canonical=True).hex() == "f97e00"

    def test_canonical_infinity(self):
        assert pycbor.dumps(math.inf, canonical=True).hex() == "f97c00"
        assert pycbor.dumps(-math.inf, canonical=True).hex() == "f9fc00"


class TestCollections:
    def test_tuple_encoded_as_array(self):
        assert pycbor.dumps((1, 2, 3)).hex() == "83010203"

    def test_ordered_dict(self):
        od = OrderedDict([("b", 1), ("a", 2)])
        # Insertion order preserved without canonical.
        assert pycbor.dumps(od).hex() == "a2616201616102"

    def test_canonical_sorts_map_keys(self):
        # Bytewise lexicographic order of encoded keys (RFC 8949 4.2.1):
        # short keys sort before longer ones because the length prefix differs.
        data = {"aa": 1, "b": 2, 10: 3, 100: 4}
        out = pycbor.dumps(data, canonical=True)
        keys = _map_key_order(out)
        assert keys == [10, 100, "b", "aa"]

    def test_cycle_detection_list(self):
        a = []
        a.append(a)
        with pytest.raises(CBOREncodeError):
            pycbor.dumps(a)

    def test_cycle_detection_dict(self):
        d = {}
        d["self"] = d
        with pytest.raises(CBOREncodeError):
            pycbor.dumps(d)


class TestSemanticTypes:
    def test_datetime_string(self):
        dt = datetime(2013, 3, 21, 20, 4, 0, tzinfo=timezone.utc)
        assert pycbor.dumps(dt).hex() == "c074323031332d30332d32315432303a30343a30305a"

    def test_datetime_timestamp(self):
        dt = datetime(2013, 3, 21, 20, 4, 0, tzinfo=timezone.utc)
        assert pycbor.dumps(dt, datetime_as_timestamp=True).hex() == "c11a514b67b0"

    def test_naive_datetime_rejected(self):
        with pytest.raises(CBOREncodeError):
            pycbor.dumps(datetime(2013, 3, 21, 20, 4, 0))

    def test_decimal_fraction(self):
        # 273.15 -> exponent -2, mantissa 27315 (RFC 8949 3.4.4 example).
        assert pycbor.dumps(Decimal("273.15")).hex() == "c48221196ab3"

    def test_simple_value_roundtrip(self):
        assert pycbor.dumps(CBORSimpleValue(255)).hex() == "f8ff"

    def test_tag(self):
        assert pycbor.dumps(CBORTag(1, 1363896240)).hex() == "c11a514b67b0"

    def test_fraction_rejected(self):
        with pytest.raises(CBOREncodeError):
            pycbor.dumps(Fraction(1, 3))


class TestUnsupported:
    def test_unknown_type_raises(self):
        with pytest.raises(CBOREncodeError):
            pycbor.dumps(object())

    def test_default_hook(self):
        class Point:
            def __init__(self, x, y):
                self.x, self.y = x, y

        def default(encoder, value):
            if isinstance(value, Point):
                encoder.encode([value.x, value.y])
            else:
                raise CBOREncodeError("nope")

        assert pycbor.dumps(Point(1, 2), default=default).hex() == "82" + "0102"


def _map_key_order(encoded):
    """Decode a top-level definite map and return its keys in stream order."""
    from io import BytesIO

    from pycbor.decoder import CBORDecoder

    buf = BytesIO(encoded)
    dec = CBORDecoder(buf)
    initial = encoded[0]
    assert initial >> 5 == 5
    count = initial & 0x1F
    buf.seek(1)
    keys = []
    for _ in range(count):
        keys.append(dec._decode_item())
        dec._decode_item()  # value
    return keys
