# RFC 8949 conformance

This document maps the pyCBOR implementation to the sections of
[RFC 8949](https://www.rfc-editor.org/rfc/rfc8949.html) and records what is
supported, what is optional, and what is intentionally out of scope.

## Major types (RFC 8949 §3, Table 1)

| MT | Meaning                       | Encode | Decode | Notes |
|----|-------------------------------|:------:|:------:|-------|
| 0  | unsigned integer              | ✅ | ✅ | 0 .. 2⁶⁴−1; larger values promoted to bignum (§3.4.3). |
| 1  | negative integer              | ✅ | ✅ | −2⁶⁴ .. −1; smaller values promoted to bignum. |
| 2  | byte string                   | ✅ | ✅ | Indefinite-length decode supported (§3.2.3). |
| 3  | text string (UTF-8)           | ✅ | ✅ | Invalid UTF-8 rejected on decode. Indefinite-length decode supported. |
| 4  | array                         | ✅ | ✅ | Indefinite-length decode supported. |
| 5  | map                           | ✅ | ✅ | Indefinite-length decode supported. |
| 6  | tagged item                   | ✅ | ✅ | See "Semantic tags" below. |
| 7  | simple values / floats        | ✅ | ✅ | See "Major type 7" below. |

## The initial byte and argument (§3, §3.1)

The encoder implements **preferred serialization** of the argument
(RFC 8949 §4.2.1): every integer argument and length prefix is emitted using
the shortest of the five possible forms (immediate, 1-, 2-, 4-, or 8-byte).
See `CBOREncoder._encode_head`.

The decoder reads the additional-information field per Table 1 and rejects the
reserved values 28, 29, and 30 as not well-formed (§3, Appendix C). See
`CBORDecoder._decode_length`.

## Indefinite lengths (§3.2)

- **Decode:** byte strings, text strings, arrays, and maps with additional
  information 31 are fully supported, including the `0xff` break stop code.
  Chunks of indefinite byte/text strings are validated to be definite-length
  strings of the matching major type (§3.2.3).
- **Encode:** the encoder always produces definite-length items, which is
  the preferred and deterministic form (§4.2.1). Indefinite-length *encoding*
  is therefore intentionally not offered.

## Major type 7 (§3.3)

| Additional info | Meaning                     | Support |
|-----------------|-----------------------------|---------|
| 0–19            | simple value                | `CBORSimpleValue` |
| 20 / 21         | `false` / `true`            | `bool` |
| 22              | `null`                      | `None` |
| 23              | `undefined`                 | `undefined` |
| 24              | simple value (1 byte)       | `CBORSimpleValue`; values < 32 rejected on decode as ill-formed |
| 25              | half-precision float        | `float` (via `struct` format `e`) |
| 26              | single-precision float      | `float` |
| 27              | double-precision float      | `float` |
| 31              | break stop code             | handled internally |

Floating-point **preferred serialization** (§4.2.2) is applied when
`canonical=True`: a double is emitted as a half or single float when that
shorter form round-trips to the identical value. NaN is encoded as the
canonical `0xf97e00`. Without `canonical`, floats are emitted as 64-bit
doubles.

## Semantic tags (§3.4)

Tags are represented generically by `CBORTag(number, value)`. The following
tags are additionally interpreted into/out of native Python types:

| Tag   | Meaning                         | Python type            | Section |
|-------|---------------------------------|------------------------|---------|
| 0     | date/time string (RFC 3339)     | `datetime` (aware)     | §3.4.1  |
| 1     | epoch-based date/time           | `datetime` (UTC)       | §3.4.2  |
| 2     | unsigned bignum                 | `int`                  | §3.4.3  |
| 3     | negative bignum                 | `int`                  | §3.4.3  |
| 4     | decimal fraction                | `decimal.Decimal`      | §3.4.4  |
| 5     | bigfloat                        | `decimal.Decimal`      | §3.4.4  |
| 55799 | self-described CBOR             | (transparent)          | §3.4.6  |

Any other tag is preserved as a `CBORTag` on decode, or can be intercepted via
the `tag_hook` callback. On encode, `datetime` and `Decimal` map to tags 0/1
and 4 respectively; all other tags are produced by passing a `CBORTag`.

## Deterministic encoding (§4.2)

`canonical=True` enables **Core Deterministic Encoding**:

1. Preferred serialization of all arguments — shortest integer/length forms
   (§4.2.1) and shortest floating-point forms (§4.2.2).
2. Definite-length encoding for all strings, arrays, and maps.
3. Map keys sorted in **bytewise lexicographic order of their encodings**
   (§4.2.1). The alternative "length-first" ordering of §4.2.3 is not used.

## Well-formedness and validation (§3, Appendix C)

The decoder rejects, with `CBORDecodeError`:

- premature end of input;
- reserved additional-information values (28–30);
- indefinite-length integers and tags;
- invalid UTF-8 in text strings;
- one-byte simple values below 32;
- misplaced or unexpected break stop codes;
- malformed chunks inside indefinite-length strings;
- trailing bytes after a single top-level item (via `loads`).

## Out of scope

- **CDDL** (RFC 8610) schema validation.
- **Encoding** of indefinite-length items (decode only).
- The **length-first** deterministic map ordering variant (§4.2.3).
- Preservation of a decoded item's original (non-preferred) byte encoding.
