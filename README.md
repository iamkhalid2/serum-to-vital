# Serum to Vital Converter

**Convert Xfer Serum presets to Vital, free and in your browser:**
**<https://serum-to-vital.vercel.app>**

Drop Serum 1 `.fxp` or Serum 2 `.SerumPreset` files (or a whole pack folder)
and download Vital `.vital` presets with the wavetables, envelopes, LFOs,
filters, effects and modulation matrix carried over. Every preset comes with a
report of where each wavetable came from and what Vital could only approximate.

![Serum to Vital Converter](site/static/og.png)

## Features

- **Serum 1 (.fxp) and Serum 2 (.SerumPreset) to Vital (.vital)**
- **Real wavetables, no Serum install needed.** Serum 1 and Serum 2 presets
  carry the user tables their oscillators play; the converter copies them frame
  for frame (up to Vital's 256 frames), including tables edited inside Serum.
- **Factory tables filled in.** Serum never stores factory tables or noise in a
  preset. Tables made of textbook shapes are rebuilt from formulas (Basic
  Shapes matches a real copy bit for bit), tables named after a shape are
  approximated, and coloured or generated noise is synthesised.
- **Missing-file assistant.** Anything that still cannot be rebuilt is named on
  the results card; drop the WAV and the preset reconverts.
- **Batch conversion** of folders, download as a zip laid out as a Vital pack,
  or save straight into a folder (Chrome/Edge).
- **Wavetable previews** and per-preset fidelity notes.
- **Private by design:** uploads are converted in a temporary folder and
  deleted at the end of the request; nothing is stored or logged.

## How it is built

| Part | What it is |
|------|------------|
| `api/convert.py` | Python serverless function (Vercel). Multipart upload in, gzip of `report JSON \n .vital` out, so presets with full wavetables fit Vercel's 4.5 MB response limit; wavetables are thinned only if a response would still be too large. |
| `serum2vital/` | The conversion engine (Python, standard library + `zstandard`/`cbor2` for Serum 2). |
| `site/` | Page sources (`site/pages/*.html`) and static assets; `scripts/build_site.py` renders them into `public/` with per-page metadata, JSON-LD, sitemap, robots.txt and llms.txt. |
| `public/` | The generated static site that Vercel serves. Commit it after running the build. |
| `tests/` | Engine tests, embedded-wavetable tests on synthetic presets, and HTTP tests of the API. |

### Run it locally

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt pytest pillow
.venv/bin/python -m pytest                 # 324 tests
.venv/bin/python scripts/build_site.py     # renders public/
.venv/bin/python scripts/dev_server.py     # http://127.0.0.1:8000, same API handler as Vercel
```

The engine also works from the command line, without the web app:

```bash
.venv/bin/python -m serum2vital "path/to/presets" --out ./out --max-frames 256
```

### Deploy

The repository deploys to Vercel as-is (`vercel.json`: no build step, static
output in `public/`, one Python function). After changing anything in `site/`,
run `scripts/build_site.py` (set `SITE_URL` if you use your own domain) and
commit `public/`.

## Changes from the upstream engine

The engine is based on [btesser/serum2vital](https://github.com/btesser/serum2vital)
(GPL-3.0), whose parameter mappings were measured against both synths. This
project adds:

1. **Embedded wavetables.** The second zlib stream in a Serum 1 `.fxp`, which
   the upstream docs list as an unknown constant block, is the raw float32 frames
   of oscillators A and B, sized by two uint32s at `0x4968`/`0x496C` in the state
   blob. They are now read and preferred over library files
   (`serum1.read_embedded_tables`, documented in `docs/FORMATS.md`).
2. **Sub-oscillator shapes without a Serum folder.** Built-in shapes no
   longer require `--serum-root`.
3. **Accurate reports.** Per-oscillator wavetable sources, a list of missing
   files, no warnings about noise samples or tables of switched-off oscillators,
   and wavetable names without Windows path separators.
4. **Web app, API and tests** (`api/`, `site/`, `tests/test_api.py`,
   `tests/test_embedded_wavetables.py`).

See [NOTICE.md](NOTICE.md) for attribution and the list of modified files.

## Not affiliated

Serum is a product of Xfer Records and Vital of Vital Audio. This project is
not affiliated with, endorsed by or sponsored by either. You need your own
copies of the presets you convert.

## License

GPL-3.0-or-later; see [LICENSE](LICENSE). The engine and the Vital parameter
table it is generated from (from [mtytel/vital](https://github.com/mtytel/vital))
are GPL-3.0 as well.
