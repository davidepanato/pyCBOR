# pyCBOR

A pure-Python implementation of **CBOR** — the Concise Binary Object
Representation — as defined by
[RFC 8949](https://www.rfc-editor.org/rfc/rfc8949.html).

CBOR is a binary data serialization format designed for small code size,
small message size, and extensibility without version negotiation. It shares
its data model with JSON but is more compact and can represent binary data,
big integers, precise timestamps, and arbitrary tagged values.

pyCBOR has **no runtime dependencies** and its public API mirrors the standard
library `json` and `pickle` modules (`dumps`/`loads`, `dump`/`load`).

## Features

- Full support for all eight CBOR **major types** (RFC 8949 §3).
- **Preferred serialization** and **Core Deterministic Encoding** (RFC 8949
  §4.2), including shortest-form integers/floats and sorted map keys.
- Automatic **bignum** encoding for integers outside the 64-bit range
  (tags 2 / 3, §3.4.3).
- IEEE 754 **half-, single-, and double-precision** floats (§3.3).
- **Indefinite-length** byte strings, text strings, arrays, and maps on
  decode (§3.2), with break-code handling.
- Native handling of common **semantic tags**: date/time strings (0),
  epoch timestamps (1), bignums (2/3), decimal fractions (4), bigfloats (5),
  and the self-describe tag (55799).
- Round-tripping of `datetime`, `Decimal`, `bytes`, and the CBOR
  `undefined` and simple values.
- Strict **well-formedness validation** on decode (§3, Appendix C), with a
  clear exception hierarchy.
- Extension hooks: `default` for encoding unknown objects and `tag_hook`
  for interpreting custom tags.

## Installation

```bash
pip install pycbor-rfc8949
```

Or from source:

```bash
git clone https://github.com/davidepanato/pyCBOR.git
cd pyCBOR
pip install -e ".[test]"
```

Requires Python 3.9 or newer.

## Quick start

```python
import pycbor

# Encode Python objects to CBOR bytes
data = {"name": "pyCBOR", "version": [0, 1, 0], "stable": False}
encoded = pycbor.dumps(data)
print(encoded.hex())

# Decode CBOR bytes back to Python objects
decoded = pycbor.loads(encoded)
assert decoded == data
```

### Streams

```python
from io import BytesIO
import pycbor

buf = BytesIO()
pycbor.dump([1, 2, 3], buf)
buf.seek(0)
assert pycbor.load(buf) == [1, 2, 3]
```

### Deterministic (canonical) encoding

Pass `canonical=True` for RFC 8949 §4.2 Core Deterministic Encoding —
shortest-form numbers and map keys sorted in bytewise lexicographic order of
their encodings. This produces byte-for-byte reproducible output.

```python
import pycbor

pycbor.dumps({"b": 1, "a": 2}, canonical=True).hex()
# 'a2616102616101'  -> key "a" precedes key "b"

pycbor.dumps(1.5, canonical=True).hex()
# 'f93e00'  -> 2-byte half float instead of an 8-byte double
```

### Tags and semantic types

```python
from datetime import datetime, timezone
from decimal import Decimal
import pycbor
from pycbor import CBORTag

# datetime -> tag 0 (RFC 3339 string) by default, tag 1 (epoch) optionally
dt = datetime(2013, 3, 21, 20, 4, tzinfo=timezone.utc)
pycbor.dumps(dt).hex()                              # 'c074...5a'
pycbor.dumps(dt, datetime_as_timestamp=True).hex()  # 'c11a514b67b0'

# Decimal -> tag 4 (decimal fraction)
pycbor.loads(pycbor.dumps(Decimal("273.15")))       # Decimal('273.15')

# Arbitrary tags round-trip through CBORTag
pycbor.loads(pycbor.dumps(CBORTag(1234, [1, 2, 3])))  # CBORTag(1234, [1, 2, 3])
```

### Custom types with `default`

```python
import pycbor

class Point:
    def __init__(self, x, y):
        self.x, self.y = x, y

def default(encoder, value):
    if isinstance(value, Point):
        encoder.encode([value.x, value.y])
    else:
        raise pycbor.CBOREncodeError(f"cannot encode {value!r}")

pycbor.dumps(Point(1, 2), default=default).hex()  # '820102'
```

### Interpreting custom tags with `tag_hook`

```python
import pycbor

def tag_hook(decoder, tag):
    if tag.tag == 23:   # expected base16 conversion
        return tag.value.hex()
    return tag

pycbor.loads(bytes.fromhex("d74401020304"), tag_hook=tag_hook)  # '01020304'
```

## Type mapping

| Python                         | CBOR                                    | RFC 8949 |
|--------------------------------|-----------------------------------------|----------|
| `int` (0 .. 2⁶⁴−1)             | unsigned integer (major type 0)         | §3.1     |
| `int` (−2⁶⁴ .. −1)             | negative integer (major type 1)         | §3.1     |
| `int` (outside 64-bit range)   | bignum (tag 2 / 3)                       | §3.4.3   |
| `bytes`, `bytearray`           | byte string (major type 2)              | §3.1     |
| `str`                          | text string, UTF-8 (major type 3)       | §3.1     |
| `list`, `tuple`                | array (major type 4)                    | §3.1     |
| `dict`, `OrderedDict`          | map (major type 5)                      | §3.1     |
| `CBORTag`                      | tagged item (major type 6)              | §3.4     |
| `bool`                         | simple value 20 / 21                    | §3.3     |
| `None`                         | simple value 22 (null)                  | §3.3     |
| `undefined`                    | simple value 23                         | §3.3     |
| `CBORSimpleValue`              | other simple values                     | §3.3     |
| `float`                        | half / single / double float            | §3.3     |
| `datetime`                     | tag 0 (string) or tag 1 (epoch)         | §3.4.1–2 |
| `decimal.Decimal`              | tag 4 (decimal fraction)                | §3.4.4   |

On decode, tag 5 bigfloats also become `Decimal`, and immutable decoding
(`immutable=True`) yields tuples for arrays.

## API reference

| Function / class                       | Purpose                                  |
|----------------------------------------|------------------------------------------|
| `pycbor.dumps(obj, **opts) -> bytes`   | Encode to a byte string.                 |
| `pycbor.dump(obj, fp, **opts)`         | Encode to a binary stream.               |
| `pycbor.loads(data, **opts) -> object` | Decode a single item from bytes.         |
| `pycbor.load(fp, **opts) -> object`    | Decode a single item from a stream.      |
| `pycbor.CBOREncoder`                   | Stateful encoder.                        |
| `pycbor.CBORDecoder`                   | Stateful decoder.                        |
| `pycbor.CBORTag(tag, value)`           | A tagged data item.                      |
| `pycbor.CBORSimpleValue(value)`        | A simple value (major type 7).           |
| `pycbor.undefined`                     | The `undefined` simple value.            |

**Encoder options:** `canonical`, `datetime_as_timestamp`, `default`.
**Decoder options:** `tag_hook`, `immutable`.

**Exceptions:** `CBORError` (base) → `CBOREncodeError`, `CBORDecodeError`,
`CBORTagError`.

See [`docs/rfc-conformance.md`](docs/rfc-conformance.md) for a section-by-section
mapping between this implementation and RFC 8949.

## Development

```bash
pip install -e ".[test]"
pytest            # run the test suite (includes the RFC 8949 Appendix A vectors)
```

The test suite in [`tests/`](tests/) reproduces the full example table from
[RFC 8949 Appendix A](https://www.rfc-editor.org/rfc/rfc8949.html#name-examples-of-encoded-cbor-da)
and adds encoder, decoder, well-formedness, and round-trip tests.

## License

[MIT](LICENSE)

## References

- [RFC 8949 — Concise Binary Object Representation (CBOR)](https://www.rfc-editor.org/rfc/rfc8949.html)
- [RFC 8610 — CDDL: Concise Data Definition Language](https://www.rfc-editor.org/rfc/rfc8610.html)
- [IANA CBOR Tags registry](https://www.iana.org/assignments/cbor-tags/cbor-tags.xhtml)
