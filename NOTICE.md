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
| `docs/FORMATS.md` | Documents the embedded wavetable stream and its size fields. |
| `pyproject.toml` | Project name, version, URLs and dependencies for this project. |
| `README.md`, `CHANGELOG.md`, `CONTRIBUTING.md` | Replaced with this project's own. |
| New | `api/`, `site/`, `public/`, `scripts/`, `tests/test_api.py`, `tests/test_embedded_wavetables.py`, `vercel.json`, `requirements.txt`, `.github/workflows/ci.yml`. |

The upstream `marketing/` artwork, changelog and contributing guide are not
included.
