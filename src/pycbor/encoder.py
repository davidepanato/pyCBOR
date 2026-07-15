"""CBOR encoder: serialize Python objects to CBOR byte strings.

Implements the encoding rules of RFC 8949
(https://www.rfc-editor.org/rfc/rfc8949.html), including the preferred
serialization and Core Deterministic Encoding of Section 4.2.
"""

from __future__ import annotations

import math
import struct
from collections import OrderedDict
from datetime import date, datetime, timezone
from decimal import Decimal
from fractions import Fraction
from io import BytesIO
from typing import Any, BinaryIO, Callable

from .exceptions import CBOREncodeError
from .types import CBORSimpleValue, CBORTag, CBORUndefined

__all__ = ["CBOREncoder", "dump", "dumps"]

# Major types, shifted into the high three bits of the initial byte.
# See RFC 8949, Section 3 ("Specification of the CBOR Encoding").
MT_UNSIGNED = 0 << 5  # major type 0: unsigned integer
MT_NEGATIVE = 1 << 5  # major type 1: negative integer
MT_BYTES = 2 << 5     # major type 2: byte string
MT_TEXT = 3 << 5      # major type 3: text string
MT_ARRAY = 4 << 5     # major type 4: array
MT_MAP = 5 << 5       # major type 5: map
MT_TAG = 6 << 5       # major type 6: tag
MT_SIMPLE = 7 << 5    # major type 7: simple / float

BREAK = 0xFF  # the "break" stop code

# Well-known tag numbers (RFC 8949, Section 3.4 and the IANA registry).
TAG_DATETIME_STRING = 0
TAG_EPOCH_DATETIME = 1
TAG_POSITIVE_BIGNUM = 2
TAG_NEGATIVE_BIGNUM = 3
TAG_DECIMAL_FRACTION = 4
TAG_BIGFLOAT = 5
TAG_SELF_DESCRIBED = 55799


class CBOREncoder:
    """Stateful encoder that writes CBOR to a binary stream.

    Parameters
    ----------
    fp:
        A writable binary file-like object.
    datetime_as_timestamp:
        If true, encode :class:`datetime.datetime` values as tag 1
        (epoch-based) instead of tag 0 (RFC 3339 string).
    canonical:
        Enable RFC 8949 Section 4.2 "Core Deterministic Encoding":
        shortest-form integers and floats, definite-length items, and
        map keys sorted in bytewise lexicographic order of their encodings.
    default:
        Optional callable invoked for objects the encoder does not know how
        to serialize. It receives ``(encoder, value)`` and should call an
        ``encode_*`` method (or :meth:`encode`) to emit the replacement.
    """

    def __init__(
        self,
        fp: BinaryIO,
        *,
        datetime_as_timestamp: bool = False,
        canonical: bool = False,
        default: Callable[["CBOREncoder", Any], None] | None = None,
    ) -> None:
        self._fp = fp
        self._write = fp.write
        self.datetime_as_timestamp = datetime_as_timestamp
        self.canonical = canonical
        self.default = default
        # Track object ids currently being encoded to detect reference cycles.
        self._active: set[int] = set()

    # -- head / length prefix ------------------------------------------------

    def _encode_head(self, major_type: int, length: int) -> None:
        """Emit an initial byte plus argument for *length* under *major_type*.

        Implements the "preferred serialization" of the argument: the
        smallest of the five possible encodings is always chosen
        (RFC 8949, Section 4.2.1).
        """
        if length < 0:
            raise CBOREncodeError("length/argument must be non-negative")
        if length < 24:
            self._write(bytes((major_type | length,)))
        elif length < 0x100:
            self._write(bytes((major_type | 24, length)))
        elif length < 0x10000:
            self._write(struct.pack(">BH", major_type | 25, length))
        elif length < 0x100000000:
            self._write(struct.pack(">BI", major_type | 26, length))
        elif length < 0x10000000000000000:
            self._write(struct.pack(">BQ", major_type | 27, length))
        else:
            raise CBOREncodeError("argument does not fit in 64 bits")

    # -- dispatch ------------------------------------------------------------

    def encode(self, value: Any) -> None:
        """Encode a single Python object to the underlying stream."""
        encoder = self._find_encoder(value)
        if encoder is None:
            if self.default is not None:
                self.default(self, value)
                return
            raise CBOREncodeError(
                f"cannot encode object of type {type(value).__name__!r}"
            )
        encoder(self, value)

    def _find_encoder(
        self, value: Any
    ) -> "Callable[[CBOREncoder, Any], None] | None":
        # bool must be checked before int (bool is a subclass of int).
        if value is None:
            return CBOREncoder.encode_none
        if value is True or value is False:
            return CBOREncoder.encode_bool
        typ = type(value)
        encoder = _ENCODERS.get(typ)
        if encoder is not None:
            return encoder
        # Fall back to a subclass-aware lookup for user-derived types.
        for base, enc in _ENCODERS.items():
            if isinstance(value, base):
                return enc
        return None

    # -- major type 0 and 1: integers ---------------------------------------

    def encode_int(self, value: int) -> None:
        """Encode an integer (RFC 8949, Section 3.1, major types 0 and 1).

        Integers outside the 64-bit range are automatically encoded as
        bignums (tags 2 and 3, RFC 8949, Section 3.4.3).
        """
        if value >= 0:
            if value > 0xFFFFFFFFFFFFFFFF:
                return self._encode_bignum(value)
            self._encode_head(MT_UNSIGNED, value)
        else:
            # Negative integer n is encoded as the unsigned value -1 - n.
            unsigned = -1 - value
            if unsigned > 0xFFFFFFFFFFFFFFFF:
                return self._encode_bignum(value)
            self._encode_head(MT_NEGATIVE, unsigned)

    def _encode_bignum(self, value: int) -> None:
        if value >= 0:
            tag = TAG_POSITIVE_BIGNUM
            magnitude = value
        else:
            tag = TAG_NEGATIVE_BIGNUM
            magnitude = -1 - value
        length = (magnitude.bit_length() + 7) // 8
        payload = magnitude.to_bytes(length, "big")
        self._encode_head(MT_TAG, tag)
        self.encode_bytes(payload)

    # -- major type 2 and 3: strings ----------------------------------------

    def encode_bytes(self, value: bytes) -> None:
        """Encode a byte string (RFC 8949, Section 3.1, major type 2)."""
        self._encode_head(MT_BYTES, len(value))
        self._write(value)

    def encode_bytearray(self, value: bytearray) -> None:
        self.encode_bytes(bytes(value))

    def encode_string(self, value: str) -> None:
        """Encode a UTF-8 text string (RFC 8949, Section 3.1, major type 3)."""
        encoded = value.encode("utf-8")
        self._encode_head(MT_TEXT, len(encoded))
        self._write(encoded)

    # -- major type 4: arrays ------------------------------------------------

    def encode_array(self, value: Any) -> None:
        """Encode a definite-length array (RFC 8949, major type 4)."""
        obj_id = id(value)
        if obj_id in self._active:
            raise CBOREncodeError("cyclic reference detected while encoding")
        self._active.add(obj_id)
        try:
            self._encode_head(MT_ARRAY, len(value))
            for item in value:
                self.encode(item)
        finally:
            self._active.discard(obj_id)

    # -- major type 5: maps --------------------------------------------------

    def encode_map(self, value: dict) -> None:
        """Encode a definite-length map (RFC 8949, major type 5).

        With ``canonical=True`` the keys are sorted in the bytewise
        lexicographic order of their encodings (RFC 8949, Section 4.2.1).
        """
        obj_id = id(value)
        if obj_id in self._active:
            raise CBOREncodeError("cyclic reference detected while encoding")
        self._active.add(obj_id)
        try:
            self._encode_head(MT_MAP, len(value))
            if self.canonical:
                items = []
                for key in value:
                    key_bytes = dumps(
                        key,
                        canonical=True,
                        datetime_as_timestamp=self.datetime_as_timestamp,
                    )
                    items.append((key_bytes, key))
                items.sort(key=lambda pair: pair[0])
                for key_bytes, key in items:
                    self._write(key_bytes)
                    self.encode(value[key])
            else:
                for key, val in value.items():
                    self.encode(key)
                    self.encode(val)
        finally:
            self._active.discard(obj_id)

    # -- major type 6: tags --------------------------------------------------

    def encode_tag(self, value: CBORTag) -> None:
        """Encode a tagged item (RFC 8949, Section 3.4, major type 6)."""
        self._encode_head(MT_TAG, value.tag)
        self.encode(value.value)

    # -- major type 7: simple values and floats ------------------------------

    def encode_none(self, value: None) -> None:
        """Encode ``null`` (RFC 8949, Section 3.3, simple value 22)."""
        self._write(b"\xf6")

    def encode_bool(self, value: bool) -> None:
        """Encode ``true``/``false`` (RFC 8949, simple values 21/20)."""
        self._write(b"\xf5" if value else b"\xf4")

    def encode_undefined(self, value: CBORUndefined) -> None:
        """Encode ``undefined`` (RFC 8949, Section 3.3, simple value 23)."""
        self._write(b"\xf7")

    def encode_simple_value(self, value: CBORSimpleValue) -> None:
        """Encode a simple value (RFC 8949, Section 3.3, major type 7)."""
        if value.value < 24:
            self._write(bytes((MT_SIMPLE | value.value,)))
        else:
            self._write(bytes((MT_SIMPLE | 24, value.value)))

    def encode_float(self, value: float) -> None:
        """Encode a floating-point number (RFC 8949, Section 3.3).

        With ``canonical=True`` the shortest of the half/single/double
        encodings that round-trips exactly is used (preferred
        serialization, RFC 8949, Section 4.2.2). Otherwise the value is
        always emitted as a 64-bit double.
        """
        if self.canonical:
            self._encode_float_shortest(value)
        else:
            self._write(struct.pack(">Bd", MT_SIMPLE | 27, value))

    def _encode_float_shortest(self, value: float) -> None:
        # NaN is emitted in its canonical half-precision form (0xf97e00).
        if value != value:
            self._write(b"\xf9\x7e\x00")
            return
        # Try double -> single without loss of value.
        packed64 = struct.pack(">d", value)
        try:
            packed32 = struct.pack(">f", value)
        except (OverflowError, struct.error):
            packed32 = None
        if packed32 is not None and struct.unpack(">f", packed32)[0] == value:
            # Try single -> half without loss of value.
            try:
                packed16 = struct.pack(">e", value)
            except (OverflowError, struct.error):
                packed16 = None
            if packed16 is not None and struct.unpack(">e", packed16)[0] == value:
                self._write(b"\xf9" + packed16)
            else:
                self._write(b"\xfa" + packed32)
        else:
            self._write(b"\xfb" + packed64)

    # -- semantic Python types ----------------------------------------------

    def encode_datetime(self, value: datetime) -> None:
        """Encode a datetime as tag 0 or tag 1 (RFC 8949, Section 3.4.1/2)."""
        if value.tzinfo is None:
            raise CBOREncodeError(
                "datetime must be timezone-aware to encode unambiguously"
            )
        if self.datetime_as_timestamp:
            self._encode_head(MT_TAG, TAG_EPOCH_DATETIME)
            timestamp = value.timestamp()
            if timestamp == int(timestamp):
                self.encode_int(int(timestamp))
            else:
                self.encode_float(timestamp)
        else:
            self._encode_head(MT_TAG, TAG_DATETIME_STRING)
            text = value.isoformat()
            # RFC 3339 uses "Z" for UTC; isoformat emits "+00:00".
            if text.endswith("+00:00"):
                text = text[:-6] + "Z"
            self.encode_string(text)

    def encode_date(self, value: date) -> None:
        """Encode a date as a full-date string under tag 1004 (RFC 8943)."""
        self._encode_head(MT_TAG, 1004)
        self.encode_string(value.isoformat())

    def encode_decimal(self, value: Decimal) -> None:
        """Encode a Decimal as a decimal fraction (RFC 8949, Section 3.4.4)."""
        if value.is_nan() or value.is_infinite():
            # Special values have no decimal-fraction form; use a float.
            return self.encode_float(float(value))
        sign, digits, exponent = value.as_tuple()
        mantissa = int("".join(map(str, digits)))
        if sign:
            mantissa = -mantissa
        self._encode_head(MT_TAG, TAG_DECIMAL_FRACTION)
        self._encode_head(MT_ARRAY, 2)
        self.encode_int(exponent)
        self.encode_int(mantissa)

    def encode_fraction(self, value: Fraction) -> None:
        raise CBOREncodeError(
            "Fraction has no standard CBOR representation; convert it first"
        )


def _make_registry() -> "dict[type, Callable[[CBOREncoder, Any], None]]":
    return {
        int: CBOREncoder.encode_int,
        bytes: CBOREncoder.encode_bytes,
        bytearray: CBOREncoder.encode_bytearray,
        str: CBOREncoder.encode_string,
        list: CBOREncoder.encode_array,
        tuple: CBOREncoder.encode_array,
        dict: CBOREncoder.encode_map,
        OrderedDict: CBOREncoder.encode_map,
        float: CBOREncoder.encode_float,
        CBORTag: CBOREncoder.encode_tag,
        CBORSimpleValue: CBOREncoder.encode_simple_value,
        CBORUndefined: CBOREncoder.encode_undefined,
        datetime: CBOREncoder.encode_datetime,
        date: CBOREncoder.encode_date,
        Decimal: CBOREncoder.encode_decimal,
        Fraction: CBOREncoder.encode_fraction,
    }


_ENCODERS = _make_registry()


def dump(obj: Any, fp: BinaryIO, **kwargs: Any) -> None:
    """Encode *obj* as CBOR and write the bytes to *fp*.

    Keyword arguments are forwarded to :class:`CBOREncoder`.
    """
    CBOREncoder(fp, **kwargs).encode(obj)


def dumps(obj: Any, **kwargs: Any) -> bytes:
    """Encode *obj* as CBOR and return the bytes.

    Keyword arguments are forwarded to :class:`CBOREncoder`.
    """
    with BytesIO() as buf:
        CBOREncoder(buf, **kwargs).encode(obj)
        return buf.getvalue()
