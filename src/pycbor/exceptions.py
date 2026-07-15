"""Exception hierarchy for :mod:`pycbor`.

See RFC 8949 for the rules whose violation raises these errors:
https://www.rfc-editor.org/rfc/rfc8949.html
"""


class CBORError(Exception):
    """Base class for all errors raised by :mod:`pycbor`."""


class CBOREncodeError(CBORError):
    """Raised when a Python object cannot be encoded to CBOR.

    Typical causes are unsupported object types, integers outside the
    range CBOR can represent without a bignum tag, or cyclic references
    in the object graph.
    """


class CBORDecodeError(CBORError):
    """Raised when a byte stream is not well-formed CBOR.

    See RFC 8949, Section 3 ("Specification of the CBOR Encoding") and
    Appendix C ("Pseudocode") for the definition of well-formedness.
    """


class CBORTagError(CBORError):
    """Raised when a semantic tag is applied to an inappropriate value.

    See RFC 8949, Section 3.4 ("Tagging of Items").
    """
