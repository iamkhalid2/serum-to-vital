# Notice

This project contains a modified copy of **serum2vital**
(<https://github.com/btesser/serum2vital>, commit `b67d9d3`), licensed under the
GNU General Public License v3.0 or later. The whole project is distributed
under the same licence; see `LICENSE`.

serum2vital in turn includes Vital's parameter table generated from
`synth_parameters.cpp` in <https://github.com/mtytel/vital> (GPL-3.0), Serum's
parameter list from 0xdevalias' reverse-engineering notes
(<https://gist.github.com/0xdevalias/135a18e979ac8e302ebbc700a50a8d74>), and
the Serum 2 container layout matching
<https://github.com/KennethWussmann/serum-preset-packager>. See `tools/NOTICE.md`
for the validation tools' third-party notices.

## Modifications (2026-11-29, serum-to-vital)

| File | Change |
|------|--------|
| `serum2vital/serum1.py` | Reads the second zlib stream of the `.fxp` chunk as the embedded oscillator A/B wavetables (`decompress_streams`, `read_embedded_tables`, `Serum1Patch.embedded_tables`); constants for the size fields at `0x4968`. |
| `serum2vital/mapping.py` | `Conversion` carries embedded tables, per-oscillator wavetable sources, the noise sample source and missing assets. |
| `serum2vital/convert.py` | Wavetables resolved in the order embedded → library → built-in → placeholder; built-in shapes no longer need a Serum folder; missing files reported per oscillator and only when audible; clean table names. |
| `serum2vital/serum1.py` (1.1) | Full second-stream parser (`read_embedded_data`: tables, interpolation bytes, tuning, noise, with full byte accounting); cp1252 fallback for names. |
| `serum2vital/serum2.py` (1.1) | Header checksum check, truncation errors, `Params` coercion for word-valued switches. |
| `serum2vital/mapping.py` (1.1) | Serum 2 embedded tables and noise, generated noise types, table position on the 1–256 scale. |
| `serum2vital/wavetables.py` (1.1) | Keyframes over Vital's 0–256 range; stepped (interpolation "none") tables; `keyframe_plan`. |
| `serum2vital/convert.py` (1.1) | Asset chain embedded → library → built-in → recreated → approximated → stand-in; noise chain embedded → library → generated → Vital white noise. |
| New (1.1) | `serum2vital/synthesis.py` (factory table recipes, name approximations, coloured noise), `tests/test_asset_resolution.py`. |
| `docs/FORMATS.md` | Documents the embedded streams, Serum 2 storage keys, checksum, schema versions, factory-table rule and Vital keyframe semantics, with sources. |
| `pyproject.toml` | Project name, version, URLs and dependencies for this project. |
| `README.md`, `CHANGELOG.md`, `CONTRIBUTING.md` | Replaced with this project's own. |
| New | `api/`, `site/`, `public/`, `scripts/`, `tests/test_api.py`, `tests/test_embedded_wavetables.py`, `wrangler.json`, `requirements.txt`, `.github/workflows/ci.yml`. |

The upstream `marketing/` artwork, changelog and contributing guide are not
included.

## Modifications (2026-12-28, 2.0.0)

The upload service was removed. The standalone Qt interface, file queue and pack writer
live in `serum2vital/{desktop,controls,art,batch}.py`. `convert.py` now accepts
explicitly selected local WAVs. `desktop/` builds and checks the executable.
The static website links to GitHub Releases. See the Licenses folder in each
archive for the bundled runtime and library notices.
