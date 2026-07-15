# Changelog

All notable changes to this project are documented in this file. The format
is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and this
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-07-15

### Added

- Initial release of pyCBOR, a pure-Python implementation of
  [RFC 8949](https://www.rfc-editor.org/rfc/rfc8949.html).
- Encoder and decoder for all eight CBOR major types.
- `dumps` / `loads` and `dump` / `load` functional API plus the
  `CBOREncoder` / `CBORDecoder` classes.
- Preferred serialization and Core Deterministic Encoding (`canonical=True`).
- Automatic bignum encoding, IEEE 754 half/single/double floats, and
  indefinite-length decoding.
- Semantic tag handling for tags 0, 1, 2, 3, 4, 5, and 55799, plus
  `CBORTag`, `CBORSimpleValue`, and the `undefined` value.
- `default` and `tag_hook` extension hooks.
- Strict well-formedness validation on decode.
- Test suite covering the RFC 8949 Appendix A example vectors, encoder,
  decoder, well-formedness, and round-tripping.
