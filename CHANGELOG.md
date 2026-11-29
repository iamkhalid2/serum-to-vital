# Changelog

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
