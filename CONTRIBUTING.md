# Contributing to pyCBOR

Thanks for your interest in improving pyCBOR! This project implements
[RFC 8949](https://www.rfc-editor.org/rfc/rfc8949.html), so correctness
against the specification is the top priority.

## Getting started

```bash
git clone https://github.com/davidepanato/pyCBOR.git
cd pyCBOR
python -m pip install -e ".[test]"
pytest
```

## Guidelines

- **Cite the RFC.** When you change encoding/decoding behaviour, reference the
  relevant RFC 8949 section in the code comment and the pull request.
- **Add tests.** New behaviour needs coverage. If your change concerns a
  behaviour illustrated in RFC 8949 Appendix A, add the example vector to
  `tests/test_rfc_appendix_a.py`.
- **Keep it dependency-free.** The runtime package must not add third-party
  dependencies.
- **Match the style.** Follow the surrounding code; keep public functions
  documented with docstrings that point back to the specification.

## Reporting bugs

Please open an issue with a minimal reproduction: the input value or hex
byte string, the output you got, and the output you expected (ideally with a
reference to the relevant RFC 8949 section).
