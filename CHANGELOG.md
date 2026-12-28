# Changelog

## 2.0.0 (2026-12-28)

- Native offline converter for macOS (Apple silicon and Intel) and Windows x64.
- Drag files or folders into a queue, add missing WAVs and inspect per-preset reports.
- Export individual Vital files or a ZIP pack. Existing files are preserved.
- Removed the hosted upload endpoint and its response-size limits. Downloads are hosted on GitHub.

## 1.1.0 (2026-11-29)

Format research done independently of the upstream code (sources in
`docs/FORMATS.md`), and the engine fixed wherever it disagreed.

- Serum 2 presets: tables stored in the preset (`embeddedWTData`) are read,
  generated noise types (`kParamNoiseType`, e.g. White) are synthesised, and
  embedded noise is copied. Previously these showed as missing.
- Serum 2 table position is read on its 1–256 scale; it was treated as a frame
  index, which pinned short tables to their last frame.
- Serum 1: the second stream is parsed in full (tables, AnaMark tuning,
  embedded noise) with every byte accounted for; a preset carrying tuning or
  noise no longer loses its embedded tables. Non-interpolated tables play as
  steps on the frame Serum plays. Names saved in the Windows code page decode.
- Factory tables, which Serum never stores in presets: Basic Shapes is rebuilt
  from formulas (bit-exact on every unedited frame of a real copy), tables named
  after a shape are approximated, unknown ones get a stand-in saw instead of a
  sine, and noise named by colour is generated.
- Vital keyframes span the full 0–256 range.
- Serum 2 checksum (MD5 of the zstd frame) verified and mismatches reported;
  truncated files raise a clear error; 2.1's word-valued switches are read.
- Web app: new source badges (Rebuilt exactly, Approximated, Generated,
  Stand-in) and accurate copy about what presets store.

## 1.0.0 (2026-11-29)

First release of serum-to-vital: a web app and API around a modified copy of
the serum2vital engine (upstream commit `b67d9d3`).

- Serum 1 presets convert with the wavetables embedded in the `.fxp` (second
  zlib stream, sized at `0x4968`/`0x496C`), no Serum folder required.
- Sub-oscillator built-in shapes no longer need a Serum folder.
- Reports list each oscillator's wavetable source and the exact files a fuller
  conversion needs; no warnings for switched-off oscillators or noise.
- Web app: batch drag-and-drop, wavetable previews, missing-file upload with
  automatic reconversion, zip download and save-to-folder.
- Vercel deployment: static site plus one Python function; gzip framing keeps
  full-resolution presets under the 4.5 MB response limit.
