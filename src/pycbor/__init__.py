"""pycbor: a pure-Python implementation of CBOR (RFC 8949).

CBOR — the Concise Binary Object Representation — is a data format whose
design goals include small code size, small message size, and
extensibility without version negotiation. It is defined by
`RFC 8949 <https://www.rfc-editor.org/rfc/rfc8949.html>`_.

The public API mirrors the :mod:`json` and :mod:`pickle` modules:

>>> import pycbor
>>> pycbor.dumps([1, [2, 3]])
b'\\x82\\x01\\x82\\x02\\x03'
>>> pycbor.loads(b'\\x82\\x01\\x82\\x02\\x03')
[1, [2, 3]]
"""

from __future__ import annotations

from .decoder import CBORDecoder, load, loads
from .encoder import CBOREncoder, dump, dumps
from .exceptions import (
    CBORDecodeError,
    CBOREncodeError,
    CBORError,
    CBORTagError,
)
from .types import (
    CBORSimpleValue,
    CBORTag,
    CBORUndefined,
    undefined,
)

__version__ = "0.1.0"

__all__ = [
    "__version__",
    # functional API
    "dump",
    "dumps",
    "load",
    "loads",
    # classes
    "CBOREncoder",
    "CBORDecoder",
    "CBORTag",
    "CBORSimpleValue",
    "CBORUndefined",
    "undefined",
    # exceptions
    "CBORError",
    "CBOREncodeError",
    "CBORDecodeError",
    "CBORTagError",
]
