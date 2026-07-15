"""CBOR decoder: parse CBOR byte strings into Python objects.

Implements the decoding rules of RFC 8949
(https://www.rfc-editor.org/rfc/rfc8949.html). The decoder validates
well-formedness (Section 3, Appendix C) and interprets a set of the
standard semantic tags (Section 3.4).
"""

from __future__ import annotations

import re
import struct
from datetime import datetime, timezone
from decimal import Decimal
from io import BytesIO
from typing import Any, BinaryIO, Callable

from .exceptions import CBORDecodeError
from .types import CBORSimpleValue, CBORTag, break_marker, undefined

__all__ = ["CBORDecoder", "load", "loads"]

# RFC 3339 date/time as used by tag 0. Python's fromisoformat handles most of
# this in 3.11+, but we normalise a trailing "Z" first for portability.
_RFC3339 = re.compile(r"Z$")


class CBORDecoder:
    """Stateful decoder that reads CBOR from a binary stream.

    Parameters
    ----------
    fp:
        A readable binary file-like object.
    tag_hook:
        Optional callable ``(decoder, CBORTag) -> Any`` used to interpret
        tags the decoder does not handle natively. If it returns the tag
        unchanged, the raw :class:`~pycbor.types.CBORTag` is produced.
    immutable:
        If true, decode arrays as tuples and maps as
        ``tuple`` of pairs wrapped so results can be used as dict keys.
    """

    def __init__(
        self,
        fp: BinaryIO,
        *,
        tag_hook: Callable[["CBORDecoder", CBORTag], Any] | None = None,
        immutable: bool = False,
    ) -> None:
        self._fp = fp
        self._read = fp.read
        self.tag_hook = tag_hook
        self.immutable = immutable

    # -- low-level reads -----------------------------------------------------

    def _read_exact(self, n: int) -> bytes:
        data = self._read(n)
        if len(data) < n:
            raise CBORDecodeError(
                f"premature end of stream (expected {n} bytes, got {len(data)})"
            )
        return data

    # -- public entry points -------------------------------------------------

    def decode(self) -> Any:
        """Decode and return a single CBOR data item."""
        value = self._decode_item()
        if value is break_marker:
            raise CBORDecodeError("unexpected break stop code")
        return value

    # -- core dispatch -------------------------------------------------------

    def _decode_item(self) -> Any:
        initial = self._read(1)
        if not initial:
            raise CBORDecodeError("premature end of stream")
        byte = initial[0]
        major_type = byte >> 5
        info = byte & 0x1F
        handler = _MAJOR_HANDLERS[major_type]
        return handler(self, info)

    def _decode_length(self, info: int) -> "int | None":
        """Return the argument for *info*, or ``None`` for indefinite length.

        See RFC 8949, Section 3 (Table 1) for the meaning of the additional
        information values.
        """
        if info < 24:
            return info
        if info == 24:
            return self._read_exact(1)[0]
        if info == 25:
            return struct.unpack(">H", self._read_exact(2))[0]
        if info == 26:
            return struct.unpack(">I", self._read_exact(4))[0]
        if info == 27:
            return struct.unpack(">Q", self._read_exact(8))[0]
        if info == 31:
            return None  # indefinite length
        raise CBORDecodeError(f"reserved additional information value {info}")

    # -- major type 0 and 1 --------------------------------------------------

    def _decode_unsigned(self, info: int) -> int:
        length = self._decode_length(info)
        if length is None:
            raise CBORDecodeError("integers cannot have indefinite length")
        return length

    def _decode_negative(self, info: int) -> int:
        length = self._decode_length(info)
        if length is None:
            raise CBORDecodeError("integers cannot have indefinite length")
        return -1 - length

    # -- major type 2: byte strings ------------------------------------------

    def _decode_bytes(self, info: int) -> bytes:
        length = self._decode_length(info)
        if length is None:
            return self._decode_indefinite_bytes()
        return self._read_exact(length)

    def _decode_indefinite_bytes(self) -> bytes:
        chunks = bytearray()
        while True:
            initial = self._read_exact(1)[0]
            if initial == 0xFF:
                break
            if initial >> 5 != 2 or (initial & 0x1F) == 31:
                raise CBORDecodeError(
                    "indefinite byte string chunks must be definite byte strings"
                )
            chunks += self._decode_bytes(initial & 0x1F)
        return bytes(chunks)

    # -- major type 3: text strings ------------------------------------------

    def _decode_text(self, info: int) -> str:
        length = self._decode_length(info)
        if length is None:
            return self._decode_indefinite_text()
        data = self._read_exact(length)
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise CBORDecodeError("invalid UTF-8 in text string") from exc

    def _decode_indefinite_text(self) -> str:
        parts = []
        while True:
            initial = self._read_exact(1)[0]
            if initial == 0xFF:
                break
            if initial >> 5 != 3 or (initial & 0x1F) == 31:
                raise CBORDecodeError(
                    "indefinite text string chunks must be definite text strings"
                )
            parts.append(self._decode_text(initial & 0x1F))
        return "".join(parts)

    # -- major type 4: arrays ------------------------------------------------

    def _decode_array(self, info: int) -> Any:
        length = self._decode_length(info)
        result: list = []
        if length is None:
            while True:
                item = self._decode_item()
                if item is break_marker:
                    break
                result.append(item)
        else:
            for _ in range(length):
                item = self._decode_item()
                if item is break_marker:
                    raise CBORDecodeError("unexpected break in definite array")
                result.append(item)
        return tuple(result) if self.immutable else result

    # -- major type 5: maps --------------------------------------------------

    def _decode_map(self, info: int) -> Any:
        length = self._decode_length(info)
        result: dict = {}
        if length is None:
            while True:
                key = self._decode_item()
                if key is break_marker:
                    break
                value = self._decode_item()
                if value is break_marker:
                    raise CBORDecodeError("unexpected break where map value expected")
                result[self._make_hashable(key)] = value
        else:
            for _ in range(length):
                key = self._decode_item()
                if key is break_marker:
                    raise CBORDecodeError("unexpected break in definite map")
                value = self._decode_item()
                result[self._make_hashable(key)] = value
        return result

    @staticmethod
    def _make_hashable(key: Any) -> Any:
        if isinstance(key, list):
            return tuple(key)
        if isinstance(key, dict):
            return tuple(sorted(key.items()))
        return key

    # -- major type 6: tags --------------------------------------------------

    def _decode_tag(self, info: int) -> Any:
        tag_number = self._decode_length(info)
        if tag_number is None:
            raise CBORDecodeError("tags cannot have indefinite length")
        value = self._decode_item()
        if value is break_marker:
            raise CBORDecodeError("unexpected break as tagged value")

        semantic = _SEMANTIC_TAGS.get(tag_number)
        if semantic is not None:
            return semantic(self, value)

        tag = CBORTag(tag_number, value)
        if self.tag_hook is not None:
            return self.tag_hook(self, tag)
        return tag

    # semantic tag interpreters (RFC 8949, Section 3.4)

    def _tag_datetime_string(self, value: Any) -> datetime:
        if not isinstance(value, str):
            raise CBORDecodeError("tag 0 (date/time) requires a text string")
        text = _RFC3339.sub("+00:00", value)
        try:
            return datetime.fromisoformat(text)
        except ValueError as exc:
            raise CBORDecodeError(f"invalid RFC 3339 date/time: {value!r}") from exc

    def _tag_epoch_datetime(self, value: Any) -> datetime:
        if not isinstance(value, (int, float)):
            raise CBORDecodeError("tag 1 (epoch date/time) requires a number")
        return datetime.fromtimestamp(value, tz=timezone.utc)

    def _tag_positive_bignum(self, value: Any) -> int:
        if not isinstance(value, bytes):
            raise CBORDecodeError("tag 2 (bignum) requires a byte string")
        return int.from_bytes(value, "big")

    def _tag_negative_bignum(self, value: Any) -> int:
        if not isinstance(value, bytes):
            raise CBORDecodeError("tag 3 (bignum) requires a byte string")
        return -1 - int.from_bytes(value, "big")

    def _tag_decimal_fraction(self, value: Any) -> Decimal:
        if not isinstance(value, (list, tuple)) or len(value) != 2:
            raise CBORDecodeError("tag 4 (decimal fraction) requires a 2-array")
        exponent, mantissa = value
        if not isinstance(exponent, int) or not isinstance(mantissa, int):
            raise CBORDecodeError("decimal fraction elements must be integers")
        return Decimal(mantissa) * (Decimal(10) ** exponent)

    def _tag_bigfloat(self, value: Any) -> Decimal:
        if not isinstance(value, (list, tuple)) or len(value) != 2:
            raise CBORDecodeError("tag 5 (bigfloat) requires a 2-array")
        exponent, mantissa = value
        if not isinstance(exponent, int) or not isinstance(mantissa, int):
            raise CBORDecodeError("bigfloat elements must be integers")
        return Decimal(mantissa) * (Decimal(2) ** exponent)

    def _tag_self_described(self, value: Any) -> Any:
        # Tag 55799 is a no-op marker meaning "this is CBOR".
        return value

    # -- major type 7: simple values and floats ------------------------------

    def _decode_simple(self, info: int) -> Any:
        if info < 20:
            return CBORSimpleValue(info)
        if info == 20:
            return False
        if info == 21:
            return True
        if info == 22:
            return None
        if info == 23:
            return undefined
        if info == 24:
            simple = self._read_exact(1)[0]
            if simple < 32:
                raise CBORDecodeError(
                    "one-byte simple values below 32 are not well-formed"
                )
            return CBORSimpleValue(simple)
        if info == 25:
            return self._decode_float16()
        if info == 26:
            return struct.unpack(">f", self._read_exact(4))[0]
        if info == 27:
            return struct.unpack(">d", self._read_exact(8))[0]
        if info == 31:
            return break_marker
        raise CBORDecodeError(f"reserved simple/float additional information {info}")

    def _decode_float16(self) -> float:
        # struct supports IEEE 754 half-precision via the 'e' format.
        return struct.unpack(">e", self._read_exact(2))[0]


# Dispatch table indexed by major type (0-7).
_MAJOR_HANDLERS: tuple[Callable[[CBORDecoder, int], Any], ...] = (
    CBORDecoder._decode_unsigned,
    CBORDecoder._decode_negative,
    CBORDecoder._decode_bytes,
    CBORDecoder._decode_text,
    CBORDecoder._decode_array,
    CBORDecoder._decode_map,
    CBORDecoder._decode_tag,
    CBORDecoder._decode_simple,
)

# Semantic tag interpreters keyed by tag number (RFC 8949, Section 3.4).
_SEMANTIC_TAGS: dict[int, Callable[[CBORDecoder, Any], Any]] = {
    0: CBORDecoder._tag_datetime_string,
    1: CBORDecoder._tag_epoch_datetime,
    2: CBORDecoder._tag_positive_bignum,
    3: CBORDecoder._tag_negative_bignum,
    4: CBORDecoder._tag_decimal_fraction,
    5: CBORDecoder._tag_bigfloat,
    55799: CBORDecoder._tag_self_described,
}


def load(fp: BinaryIO, **kwargs: Any) -> Any:
    """Read and decode a single CBOR data item from *fp*."""
    return CBORDecoder(fp, **kwargs).decode()


def loads(data: bytes, **kwargs: Any) -> Any:
    """Decode a single CBOR data item from *data*.

    Raises :class:`~pycbor.exceptions.CBORDecodeError` if *data* contains
    trailing bytes after the first well-formed data item.
    """
    with BytesIO(data) as buf:
        decoder = CBORDecoder(buf, **kwargs)
        value = decoder.decode()
        remaining = buf.read()
        if remaining:
            raise CBORDecodeError(
                f"{len(remaining)} trailing byte(s) after top-level item"
            )
        return value
