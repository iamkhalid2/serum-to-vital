# Serum to Vital

Convert Serum 1 `.fxp` and Serum 2 `.SerumPreset` presets into `.vital` files on your computer.
Drop in a folder, keep embedded wavetables and export a ZIP pack or separate presets.
The app runs offline. You don't need Python or Serum to use the packaged downloads.

## Download

[Mac · Apple silicon](https://github.com/iamkhalid2/serum-to-vital/releases/latest/download/Serum-to-Vital-macOS-Apple-Silicon.zip) &nbsp; · &nbsp;
[Mac · Intel](https://github.com/iamkhalid2/serum-to-vital/releases/latest/download/Serum-to-Vital-macOS-Intel.zip) &nbsp; · &nbsp;
[Windows · x64](https://github.com/iamkhalid2/serum-to-vital/releases/latest/download/Serum-to-Vital-Windows-x64.zip)

On **macOS 13 or newer**, extract the ZIP and move the app into Applications.
On **Windows**, extract the ZIP and keep the executable and its `_internal` folder together.
These independent builds lack publisher verification. macOS and Windows may show warnings.
See [release notes and checksums](https://github.com/iamkhalid2/serum-to-vital/releases/latest).

![Serum to Vital desktop app](site/static/desktop.png)

1. Drop presets or a folder onto the window. WAV files in a pack are matched by filename.
2. Choose your destination and click **Convert** or **Export ZIP**. Existing files are kept.
3. Select a preset and choose **Report** to see approximations. Supply missing files with **Add WAVs** and convert again.
4. Open a `.vital` file in Vital or extract the pack under your Vital data folder.

The hosted upload API has been retired. [Conversion guides](https://serum-to-vital.mkhalid2829.workers.dev) remain available.

## Run it locally

To run from source, use Python 3.13 and a virtual environment. Install the desktop dependencies and launch the app.

```sh
python -m pip install ".[desktop]"
python -m serum2vital.desktop
```

For the command line, only the engine dependencies are needed.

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
The public deployment contains static pages only. Downloads go directly to GitHub.

To package a native app, use Python 3.13 on the target platform, install
`desktop/requirements.txt` and run `python desktop/package.py`. The build checks
the packaged executable with both preset formats and compares individual and ZIP
outputs against the engine. The **Desktop builds** workflow runs this on macOS
for both chip families and on Windows x64. Source archives are attached to each
release by GitHub.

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
