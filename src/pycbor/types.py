"""Semantic helper types used by the CBOR encoder and decoder.

These mirror concepts from RFC 8949 that do not have a direct, unambiguous
Python counterpart: tagged items (Section 3.4), simple values (Section 3.3),
and the ``undefined`` simple value (Section 3.3).
"""

from __future__ import annotations

from typing import Any

__all__ = [
    "CBORTag",
    "CBORSimpleValue",
    "CBORUndefined",
    "undefined",
    "break_marker",
]


class CBORTag:
    """A CBOR tagged data item (major type 6).

    A tag consists of an unsigned integer *tag number* and a single
    enclosed data item (*value*). Tags give additional semantics to the
    enclosed item, for example tag 0 marks a text string as an RFC 3339
    date/time.

    See RFC 8949, Section 3.4 ("Tagging of Items") and the IANA
    "CBOR Tags" registry.
    """

    __slots__ = ("tag", "value")

    def __init__(self, tag: int, value: Any) -> None:
        if not isinstance(tag, int) or isinstance(tag, bool):
            raise TypeError("CBOR tag number must be an int")
        if tag < 0 or tag > 0xFFFFFFFFFFFFFFFF:
            raise ValueError("CBOR tag number must fit in an unsigned 64-bit integer")
        self.tag = tag
        self.value = value

    def __eq__(self, other: object) -> bool:
        if isinstance(other, CBORTag):
            return self.tag == other.tag and self.value == other.value
        return NotImplemented

    def __hash__(self) -> int:
        return hash((self.tag, self.value))

    def __repr__(self) -> str:
        return f"CBORTag({self.tag}, {self.value!r})"


class CBORSimpleValue:
    """A CBOR simple value (major type 7) that has no other Python mapping.

    The simple values ``20`` (false), ``21`` (true), ``22`` (null) and
    ``23`` (undefined) are represented by :data:`False`, :data:`True`,
    :data:`None` and :data:`undefined` respectively. Every other simple
    value in the ranges 0-19 and 32-255 is represented by this class.

    See RFC 8949, Section 3.3 ("Floating-Point Numbers and Values with No
    Content").
    """

    __slots__ = ("value",)

    def __init__(self, value: int) -> None:
        if not isinstance(value, int) or isinstance(value, bool):
            raise TypeError("Simple value must be an int")
        if value < 0 or value > 255:
            raise ValueError("Simple value must be between 0 and 255")
        if 24 <= value <= 31:
            # Reserved: these encodings are used for the length prefixes and
            # the "break" stop code and MUST NOT be used as simple values.
            raise ValueError("Simple values 24-31 are reserved")
        self.value = value

    def __eq__(self, other: object) -> bool:
        if isinstance(other, CBORSimpleValue):
            return self.value == other.value
        if isinstance(other, int) and not isinstance(other, bool):
            return self.value == other
        return NotImplemented

    def __hash__(self) -> int:
        return hash(self.value)

    def __repr__(self) -> str:
        return f"CBORSimpleValue({self.value})"


class CBORUndefined:
    """Singleton for the CBOR ``undefined`` simple value (major type 7, 23).

    See RFC 8949, Section 3.3.
    """

    __slots__ = ()
    _instance: "CBORUndefined | None" = None

    def __new__(cls) -> "CBORUndefined":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "undefined"

    def __bool__(self) -> bool:
        return False


#: The single :class:`CBORUndefined` instance.
undefined = CBORUndefined()


class _Break:
    """Internal sentinel representing the CBOR "break" stop code (0xff)."""

    __slots__ = ()

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return "<break>"


#: Internal sentinel returned by the decoder when it reads a break stop code.
break_marker = _Break()
