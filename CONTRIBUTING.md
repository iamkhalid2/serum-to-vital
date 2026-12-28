# Contributing

Bug reports are most useful with the preset's name and pack, the Serum version
that saved it, and what sounded different in Vital. Please do not attach
commercial presets to public issues.

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -r desktop/requirements.txt pytest numpy
.venv/bin/python -m pytest
.venv/bin/python -m serum2vital.desktop
.venv/bin/python scripts/build_site.py && .venv/bin/python scripts/dev_server.py
```

- Engine changes go in `serum2vital/` with a test in `tests/`. Use synthetic
  presets (see `tests/test_embedded_wavetables.py::build_fxp`) rather than
  third-party preset files.
- Page changes go in `site/pages/` or `site/static/`; run
  `scripts/build_site.py` and commit the regenerated `public/`.
- Format discoveries belong in `docs/FORMATS.md` with how they were verified.

By contributing you agree that your contribution is licensed under
GPL-3.0-or-later.
