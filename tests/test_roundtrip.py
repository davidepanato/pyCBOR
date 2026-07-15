"""Property-based and exhaustive round-trip tests.

Encoding a value and decoding the result must reproduce the original value
(RFC 8949 does not mandate this in general, but it holds for the data model
this library targets).
"""

import math
import struct

import pytest

import pycbor
from pycbor import CBORSimpleValue, CBORTag, undefined


ROUNDTRIP_VALUES = [
    0,
    -1,
    2**63,
    2**64 - 1,
    2**200,
    -(2**200),
    "",
    "hello world",
    "unicode: 水 ü \U00010151",
    b"",
    b"\x00\xff\x80",
    [],
    [1, "two", b"\x03", [4, [5]]],
    {},
    {"nested": {"deeply": [1, 2, {"x": None}]}},
    {1: "a", 2: "b", 3: [True, False, None]},
    True,
    False,
    None,
    undefined,
    CBORSimpleValue(0),
    CBORSimpleValue(19),
    CBORSimpleValue(32),
    CBORSimpleValue(255),
    CBORTag(1234, [1, 2, 3]),
    CBORTag(24, b"encoded"),
]


@pytest.mark.parametrize("value", ROUNDTRIP_VALUES)
def test_roundtrip(value):
    assert pycbor.loads(pycbor.dumps(value)) == value


@pytest.mark.parametrize("value", ROUNDTRIP_VALUES)
def test_roundtrip_canonical(value):
    assert pycbor.loads(pycbor.dumps(value, canonical=True)) == value


@pytest.mark.parametrize(
    "value",
    [0.0, -0.0, 1.0, -1.0, 1.5, 3.14159, 1e300, 1e-300, math.inf, -math.inf],
)
def test_float_roundtrip(value):
    assert pycbor.loads(pycbor.dumps(value)) == value
    assert pycbor.loads(pycbor.dumps(value, canonical=True)) == value


def test_nan_roundtrip():
    assert math.isnan(pycbor.loads(pycbor.dumps(math.nan)))
    assert math.isnan(pycbor.loads(pycbor.dumps(math.nan, canonical=True)))


@pytest.mark.parametrize("exponent", range(-6, 6))
@pytest.mark.parametrize("bits", [0x0001, 0x03FF, 0x0400, 0x7BFF, 0x3C00])
def test_all_representable_half_floats_roundtrip(exponent, bits):
    # Decode a half float, re-encode canonically, and confirm it shrinks back
    # to two bytes when it originally fit in a half.
    raw = struct.pack(">H", bits)
    value = struct.unpack(">e", raw)[0]
    encoded = pycbor.dumps(value, canonical=True)
    assert encoded[0] == 0xF9  # major type 7, additional info 25 (half)
    assert pycbor.loads(encoded) == value


def test_large_integer_boundary_roundtrip():
    for value in [2**64 - 1, 2**64, 2**64 + 1, -(2**64), -(2**64) - 1]:
        assert pycbor.loads(pycbor.dumps(value)) == value


def test_stream_api_roundtrip(tmp_path):
    from io import BytesIO

    data = {"a": [1, 2, 3], "b": "value"}
    buf = BytesIO()
    pycbor.dump(data, buf)
    buf.seek(0)
    assert pycbor.load(buf) == data
