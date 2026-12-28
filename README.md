# Serum to Vital Converter

**Convert Serum presets to Vital offline.** The hosted conversion API is retired.
Your files stay on your computer. [Conversion guides](https://serum-to-vital.vercel.app)

## Run it locally

With Python 3.10 or newer, [download the source](https://github.com/iamkhalid2/serum-to-vital/archive/refs/heads/main.zip),
unzip it and open a terminal in that folder. Use `python` on Windows or `python3` on macOS.

```sh
python -m pip install -r requirements.txt
python -m serum2vital "path/to/presets" --out ./out --max-frames 256
```

For external WAV files, add `--serum-root "path/to/Serum Presets"`. Pass
`--report report.json` to save a conversion report. Existing files are skipped.

## Features

- **Serum 1 (.fxp) and Serum 2 (.SerumPreset) to Vital (.vital)**
- **Real wavetables, no Serum install needed.** Serum 1 and Serum 2 presets
  carry the user tables their oscillators play; the converter copies them frame
  for frame (up to Vital's 256 frames), including tables edited inside Serum.
- **Factory tables filled in.** Serum never stores factory tables or noise in a
  preset. Tables made of textbook shapes are rebuilt from formulas (Basic
  Shapes matches a real copy bit for bit), tables named after a shape are
  approximated, and coloured or generated noise is synthesised.
- **Batch conversion** of full folders with per-preset notes and missing asset names.

## Development

Run `python -m pytest` after installing `pytest` and `numpy`. Run
`python scripts/build_site.py` to regenerate `public/` from `site/`.
The public deployment contains only static guides. Do not deploy a conversion function.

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
4. **Static guides and tests** (`site/`,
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
