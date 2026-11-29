/* Serum to Vital converter — browser side.
 * Sends each preset to /api/convert (Python, Vercel function), unpacks the
 * gzip "report JSON \n .vital bytes" reply, and shows what came across.
 * Files are only held in this tab's memory. */
(() => {
  'use strict';

  const API = '/api/convert';
  const MAX_UPLOAD = 4_300_000;            // the host rejects request bodies over 4.5 MB
  const CONCURRENCY = 3;
  const PRESET_RE = /\.(fxp|serumpreset)$/i;
  const WAV_RE = /\.wav$/i;
  const JSZIP_URL = 'https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js';
  const JSZIP_SRI = 'sha384-+mbV2IY1Zk/X1p/nWllGySJSUN8uMs+gUAN10Or95UBH0fpj6GfKgPmgC5EXieXG';
  const SOURCE_LABEL = {
    embedded: 'From preset',
    library: 'From your WAV',
    builtin: 'Built-in shape',
    recreated: 'Rebuilt exactly',
    approximated: 'Approximated',
    generated: 'Generated',
    placeholder: 'Stand-in',
  };
  const fileName = (ref) => (ref || '').split(/[\\/]/).pop();
  const frameText = (n) => (n ? ` · ${n} frame${n === 1 ? '' : 's'}` : '');
  function tableLine(o, source) {
    if (source === 'placeholder') return `needs ${fileName(o.reference) || 'its wavetable'} · stand-in saw for now`;
    if (source === 'approximated') return `${o.table || fileName(o.reference)} · shape from its name; add ${fileName(o.reference)} for the real table`;
    if (source === 'recreated') return `${o.table || 'Factory table'}${frameText(o.frames)} · rebuilt from formulas`;
    return `${o.table || 'Default'}${frameText(o.frames)}`;
  }
  function noiseLine(n, source) {
    if (source === 'placeholder') return `needs ${fileName(n.reference)} · Vital white noise for now`;
    if (source === 'generated') return n.reference ? `${n.name} (for ${fileName(n.reference)})` : `${n.name}`;
    return fileName(n.reference) || n.name || '';
  }

  const root = document.querySelector('[data-converter]');
  if (!root) return;
  const $ = (sel) => root.querySelector(sel);
  const els = {
    drop: $('.drop'),
    input: $('#preset-input'),
    assetInput: $('#asset-input'),
    results: $('.results'),
    frames: $('#frames'),
    zip: $('[data-action="zip"]'),
    folder: $('[data-action="folder"]'),
    clear: $('[data-action="clear"]'),
    notice: $('.notice'),
    summary: $('[data-summary]'),
  };

  const jobs = [];
  const assets = new Map();                // lower-cased file name -> File
  let active = 0;
  let nextId = 1;

  if (!('DecompressionStream' in window)) {
    showNotice('Your browser is too old for this converter (it needs DecompressionStream). ' +
      'Please update Chrome, Edge, Firefox or Safari.');
  }
  if (!('showDirectoryPicker' in window)) els.folder.hidden = true;

  /* ---------- collecting files ---------- */

  function showNotice(text) {
    els.notice.textContent = text;
    els.notice.hidden = !text;
  }

  async function entriesToFiles(entry, out) {
    if (entry.isFile) {
      await new Promise((resolve) => entry.file((f) => { out.push(f); resolve(); }, resolve));
    } else if (entry.isDirectory) {
      const reader = entry.createReader();
      for (;;) {
        const batch = await new Promise((resolve) => reader.readEntries(resolve, () => resolve([])));
        if (!batch.length) break;
        for (const child of batch) await entriesToFiles(child, out);
      }
    }
  }

  async function filesFromDrop(dt) {
    const out = [];
    const items = dt.items ? Array.from(dt.items) : [];
    const entries = items.map((it) => (it.webkitGetAsEntry ? it.webkitGetAsEntry() : null)).filter(Boolean);
    if (entries.length) {
      for (const entry of entries) await entriesToFiles(entry, out);
      return out;
    }
    return Array.from(dt.files || []);
  }

  function addFiles(files) {
    let presets = 0, wavs = 0, skipped = 0;
    for (const file of files) {
      if (file.name.startsWith('._')) { skipped++; continue; }      // macOS resource forks
      if (PRESET_RE.test(file.name)) {
        jobs.push({ id: nextId++, file, status: 'queued', attached: new Set(), report: null, bytes: null });
        presets++;
      } else if (WAV_RE.test(file.name)) {
        assets.set(file.name.toLowerCase(), file);
        wavs++;
      } else {
        skipped++;
      }
    }
    if (skipped && !presets && !wavs) {
      showNotice('Those files are not Serum presets. Drop .fxp (Serum 1) or .SerumPreset (Serum 2) files, or a folder of them.');
    } else {
      showNotice('');
    }
    if (wavs) requeueForAssets();
    render();
    pump();
  }

  /* ---------- conversion queue ---------- */

  function neededAssets(job) {
    if (!job.report) return [];
    return job.report.missing_assets.map((a) => a.file.toLowerCase());
  }

  function requeueForAssets() {
    for (const job of jobs) {
      if (job.status !== 'done') continue;
      const fresh = neededAssets(job).filter((n) => assets.has(n) && !job.attached.has(n));
      if (fresh.length) job.status = 'queued';
    }
  }

  function pump() {
    while (active < CONCURRENCY) {
      const job = jobs.find((j) => j.status === 'queued');
      if (!job) break;
      run(job);
    }
    updateToolbar();
  }

  async function run(job) {
    active++;
    job.status = 'working';
    job.error = null;
    render(job);
    try {
      const form = new FormData();
      form.append('max_frames', els.frames.value);
      form.append('preset', job.file, job.file.name);
      let size = job.file.size;
      if (size > MAX_UPLOAD) throw new Error('This preset is larger than the web service accepts (4.3 MB). Use the command-line version for it.');
      const attach = new Set(job.attached);
      for (const name of neededAssets(job)) if (assets.has(name)) attach.add(name);
      const sent = new Set();
      for (const name of attach) {
        const f = assets.get(name);
        if (!f || size + f.size > MAX_UPLOAD) continue;
        form.append('assets', f, f.name);
        size += f.size;
        sent.add(name);
      }
      const res = await fetch(API, { method: 'POST', body: form });
      if (!res.ok) {
        let message = `The converter returned an error (${res.status}).`;
        try { message = (await res.json()).error || message; } catch (_) { /* not JSON */ }
        if (res.status === 413) message = 'Upload too large for the web service (4.5 MB limit). Try fewer WAV files at once.';
        throw new Error(message);
      }
      const raw = await new Response(res.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
      const data = new Uint8Array(raw);
      const split = data.indexOf(10);
      if (split < 0) throw new Error('Unexpected reply from the converter.');
      job.report = JSON.parse(new TextDecoder().decode(data.subarray(0, split)));
      job.bytes = data.slice(split + 1);
      job.preview = null;
      job.attached = sent;
      job.status = 'done';
      // Files the user dropped earlier that this preset turns out to need.
      const fresh = neededAssets(job).filter((n) => assets.has(n) && !job.attached.has(n));
      if (fresh.length && size < MAX_UPLOAD) job.status = 'queued';
    } catch (err) {
      job.status = 'error';
      job.error = err && err.message ? err.message : String(err);
    } finally {
      active--;
      render(job);
      pump();
    }
  }

  /* ---------- rendering ---------- */

  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v == null || v === false) continue;
      if (k === 'class') node.className = v;
      else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? '' : v);
    }
    for (const c of children.flat()) if (c != null && c !== false) node.append(c.nodeType ? c : String(c));
    return node;
  }

  function render(only) {
    if (only && !jobs.includes(only)) return;     // cleared while it was converting
    const list = only ? [only] : jobs;
    for (const job of list) {
      const card = buildCard(job);
      if (job.card && job.card.isConnected) job.card.replaceWith(card);
      else els.results.append(card);
      job.card = card;
      if (job.status === 'done') drawPreviews(job);
    }
    updateToolbar();
  }

  function buildCard(job) {
    const r = job.report;
    const title = r ? r.name || job.file.name : job.file.name.replace(PRESET_RE, '');
    const metaBits = [job.file.name];
    if (r && r.author) metaBits.push(`by ${r.author}`);
    if (r) metaBits.push(r.format);

    const head = el('div', { class: 'card-head' },
      el('div', { class: 'card-title' },
        el('h3', {}, title),
        el('div', { class: 'meta' }, metaBits.join(' · ')),
        r && r.category ? el('div', { class: 'chips' }, r.category.map((c) => el('span', { class: 'chip' }, c))) : null,
      ),
      job.status === 'done'
        ? el('button', { class: 'btn primary', type: 'button', onclick: () => download(job) }, 'Download .vital')
        : el('div', { class: 'status', role: 'status' },
            job.status === 'error' ? 'Failed' : el('span', { class: 'spinner', 'aria-hidden': 'true' }),
            job.status === 'queued' ? 'Waiting…' : job.status === 'working' ? (job.report ? 'Adding your WAV files…' : 'Converting…') : ''),
    );

    const card = el('article', { class: 'card', 'aria-busy': job.status === 'working' ? 'true' : null }, head);
    if (job.status === 'error') card.append(el('div', { class: 'error' }, job.error));
    if (!r) return card;

    const oscs = el('div', { class: 'oscs' });
    r.oscillators.forEach((o, slot) => {
      const on = o.on;
      const source = on ? (o.source || 'placeholder') : 'off';
      const label = on ? (SOURCE_LABEL[source] || source) : 'Off';
      const canvas = on && o.frames ? el('canvas', { 'data-slot': slot, role: 'img',
        'aria-label': `${o.label} wavetable preview, ${o.frames} frame${o.frames === 1 ? '' : 's'}` }) : null;
      oscs.append(el('div', { class: 'osc' },
        el('div', { class: 'row' }, el('span', { class: 'label' }, o.label), el('span', { class: `badge ${source}` }, label)),
        on ? el('div', { class: 'table' }, tableLine(o, source)) : null,
        canvas,
      ));
    });
    if (r.noise && r.noise.on) {
      const source = r.noise.source || 'embedded';
      oscs.append(el('div', { class: 'osc' },
        el('div', { class: 'row' }, el('span', { class: 'label' }, 'Noise oscillator'),
          el('span', { class: `badge ${source}` }, SOURCE_LABEL[source] || source)),
        el('div', { class: 'table' }, noiseLine(r.noise, source)),
      ));
    }
    card.append(oscs);

    const missing = r.missing_assets.filter((a) => !job.attached.has(a.file.toLowerCase()));
    if (missing.length) {
      card.append(el('div', { class: 'missing' },
        el('strong', {}, 'This preset uses Serum factory files, which Serum never stores inside a preset.'),
        ' The converter fills in what it can; for the exact sound, drop these WAVs anywhere on this page (from ',
        el('code', {}, 'Documents/Xfer/Serum 2 Presets'), ' or ', el('code', {}, 'Serum Presets'),
        ', folders Tables and Noises) and it reconverts automatically:',
        el('ul', {}, missing.map((a) => el('li', {}, el('code', {}, a.reference)))),
        el('button', { class: 'btn', type: 'button', onclick: () => els.assetInput.click() }, 'Choose WAV files…'),
      ));
    }

    if (r.notes.length) {
      const order = { unsupported: 0, conflict: 1, approximation: 2, unknown: 3, info: 4 };
      const notes = [...r.notes].sort((a, b) => order[a.kind] - order[b.kind]);
      card.append(el('details', { class: 'notes' },
        el('summary', {}, `${notes.length} conversion note${notes.length === 1 ? '' : 's'} (what was approximated or dropped)`),
        el('ul', {}, notes.map((n) => el('li', {}, el('span', { class: 'kind' }, `${n.kind}: `),
          n.text.replace(/^(approximation|conflict|unsupported|unknown):\s*/i, '')))),
      ));
    }
    return card;
  }

  /* ---------- wavetable previews ---------- */

  function decodeFrame(b64) {
    const bin = atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new Float32Array(bytes.buffer);
  }

  function previewFrames(job) {
    if (job.preview) return job.preview;
    let doc;
    try { doc = JSON.parse(new TextDecoder().decode(job.bytes)); } catch (_) { return (job.preview = []); }
    job.preview = (doc.settings.wavetables || []).map((wt) => {
      try {
        const kf = wt.groups[0].components[0].keyframes;
        const picks = Math.min(kf.length, 7);
        const out = [];
        for (let i = 0; i < picks; i++) {
          const k = picks === 1 ? 0 : Math.round(i * (kf.length - 1) / (picks - 1));
          if (kf[k].wave_data) out.push(decodeFrame(kf[k].wave_data));
        }
        return out;
      } catch (_) { return []; }
    });
    return job.preview;
  }

  function drawPreviews(job) {
    const canvases = job.card.querySelectorAll('canvas[data-slot]');
    if (!canvases.length) return;
    const frames = previewFrames(job);
    const color = getComputedStyle(document.documentElement).getPropertyValue('--wave').trim() || '#5b3df5';
    requestAnimationFrame(() => canvases.forEach((canvas) => {
      const set = frames[Number(canvas.dataset.slot)] || [];
      const dpr = window.devicePixelRatio || 1;
      const w = canvas.clientWidth || 200, h = canvas.clientHeight || 64;
      canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
      const ctx = canvas.getContext('2d');
      ctx.scale(dpr, dpr);
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.25;
      const n = set.length;
      set.forEach((frame, i) => {
        // Waterfall: later frames are drawn further right/up and more opaque.
        const shift = n > 1 ? i / (n - 1) : 0;
        const x0 = shift * w * 0.18, y0 = (1 - shift) * h * 0.22;
        const fw = w * 0.82, fh = h * 0.78;
        ctx.globalAlpha = n > 1 ? 0.25 + 0.75 * shift : 1;
        ctx.beginPath();
        const step = Math.max(1, Math.floor(frame.length / fw));
        for (let s = 0; s < frame.length; s += step) {
          const x = x0 + (s / (frame.length - 1)) * fw;
          const v = Math.max(-1, Math.min(1, frame[s] || 0));
          const y = y0 + fh / 2 - v * fh * 0.45;
          if (s === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
        }
        ctx.stroke();
      });
      ctx.globalAlpha = 1;
    }));
  }

  /* ---------- saving ---------- */

  function done() { return jobs.filter((j) => j.status === 'done' && j.bytes); }

  function uniqueNames(list) {
    const seen = new Map();
    return list.map((job) => {
      const base = job.report.filename || 'preset.vital';
      const count = seen.get(base.toLowerCase()) || 0;
      seen.set(base.toLowerCase(), count + 1);
      return { job, name: count ? base.replace(/\.vital$/i, ` (${count + 1}).vital`) : base };
    });
  }

  function saveBlob(blob, name) {
    const url = URL.createObjectURL(blob);
    const a = el('a', { href: url, download: name });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30_000);
  }

  function download(job) {
    saveBlob(new Blob([job.bytes], { type: 'application/octet-stream' }), job.report.filename);
  }

  function loadJSZip() {
    if (window.JSZip) return Promise.resolve(window.JSZip);
    return new Promise((resolve, reject) => {
      const s = el('script', { src: JSZIP_URL, integrity: JSZIP_SRI, crossorigin: 'anonymous', referrerpolicy: 'no-referrer' });
      s.onload = () => resolve(window.JSZip);
      s.onerror = () => reject(new Error('Could not load the zip library.'));
      document.head.append(s);
    });
  }

  async function downloadZip() {
    const list = uniqueNames(done());
    if (!list.length) return;
    els.zip.disabled = true;
    try {
      const JSZip = await loadJSZip();
      const zip = new JSZip();
      const folder = zip.folder('Serum Converted').folder('Presets');
      for (const { job, name } of list) folder.file(name, job.bytes);
      saveBlob(await zip.generateAsync({ type: 'blob', compression: 'DEFLATE' }), 'Serum Converted.zip');
    } catch (err) {
      showNotice(err.message);
    } finally {
      updateToolbar();
    }
  }

  async function saveToFolder() {
    const list = uniqueNames(done());
    if (!list.length) return;
    let dir;
    try {
      dir = await window.showDirectoryPicker({ id: 'vital-presets', mode: 'readwrite', startIn: 'music' });
    } catch (_) { return; }                 // the user closed the picker
    let written = 0;
    for (const { job, name } of list) {
      const handle = await dir.getFileHandle(name, { create: true });
      const out = await handle.createWritable();
      await out.write(job.bytes);
      await out.close();
      written++;
    }
    showNotice(`Saved ${written} preset${written === 1 ? '' : 's'} to “${dir.name}”.`);
  }

  function updateToolbar() {
    const n = done().length;
    const busy = jobs.some((j) => j.status === 'queued' || j.status === 'working');
    els.zip.disabled = n === 0;
    els.folder.disabled = n === 0;
    els.clear.hidden = jobs.length === 0;
    if (!jobs.length) els.summary.textContent = '';
    else els.summary.textContent = `${n} of ${jobs.length} converted${busy ? '…' : ''}`;
  }

  /* ---------- wiring ---------- */

  els.input.addEventListener('change', () => { addFiles(Array.from(els.input.files)); els.input.value = ''; });
  els.assetInput.addEventListener('change', () => { addFiles(Array.from(els.assetInput.files)); els.assetInput.value = ''; });
  els.drop.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); els.input.click(); }
  });
  els.drop.addEventListener('click', (e) => { if (e.target !== els.input) els.input.click(); });

  // Accept drops anywhere on the page, not just on the box.
  let depth = 0;
  window.addEventListener('dragenter', (e) => { e.preventDefault(); depth++; els.drop.classList.add('is-over'); });
  window.addEventListener('dragleave', () => { depth = Math.max(0, depth - 1); if (!depth) els.drop.classList.remove('is-over'); });
  window.addEventListener('dragover', (e) => e.preventDefault());
  window.addEventListener('drop', async (e) => {
    e.preventDefault();
    depth = 0;
    els.drop.classList.remove('is-over');
    addFiles(await filesFromDrop(e.dataTransfer));
  });

  els.zip.addEventListener('click', downloadZip);
  els.folder.addEventListener('click', saveToFolder);
  els.clear.addEventListener('click', () => {
    jobs.length = 0;
    assets.clear();
    els.results.replaceChildren();
    showNotice('');
    updateToolbar();
  });
  updateToolbar();
})();
