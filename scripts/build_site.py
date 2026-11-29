#!/usr/bin/env python3
"""Build the static site in public/ from site/pages/*.html and site/static/.

Each page partial starts with a JSON header in an HTML comment:

    <!--{"slug": "serum-2-to-vital", "title": "...", "description": "...",
          "h1": "...", "lede": "...", "converter": true, "nav": "Serum 2"}-->

and continues with the page body (sections).  FAQ entries written as
<details class="faq-item"><summary>Q</summary><p>A</p></details> are also
emitted as FAQPage structured data, so the visible text and the JSON-LD can
never drift apart.

    python scripts/build_site.py            # uses SITE_URL below
    SITE_URL=https://example.com python scripts/build_site.py

Run it after editing anything under site/, then commit public/.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
OUT = ROOT / "public"

SITE_URL = os.environ.get("SITE_URL", "https://serum-to-vital.vercel.app").rstrip("/")
SITE_NAME = "Serum to Vital Converter"
REPO_URL = "https://github.com/iamkhalid2/serum-to-vital"
GOOGLE_VERIFICATION = os.environ.get("GOOGLE_SITE_VERIFICATION", "")
BING_VERIFICATION = os.environ.get("BING_SITE_VERIFICATION", "")
TODAY = os.environ.get("BUILD_DATE") or dt.date.today().isoformat()

CONVERTER = """
<section class="converter" data-converter aria-labelledby="converter-title">
  <h2 id="converter-title" class="skip">Convert Serum presets to Vital</h2>
  <div class="drop" role="button" tabindex="0" aria-describedby="drop-hint">
    <input id="preset-input" type="file" multiple accept=".fxp,.SerumPreset,.serumpreset,.wav" aria-label="Choose Serum presets to convert">
    <strong>Drop Serum presets here</strong>
    <span class="hint" id="drop-hint">.fxp (Serum 1) or .SerumPreset (Serum 2), single files or a whole pack folder. Or click to choose.</span>
  </div>
  <input id="asset-input" type="file" multiple accept=".wav" hidden>
  <div class="toolbar">
    <label for="frames">Wavetable detail
      <select id="frames">
        <option value="256" selected>Full (every frame, up to 256)</option>
        <option value="64">Balanced (64 frames)</option>
        <option value="16">Small files (16 frames)</option>
      </select>
    </label>
    <span class="spacer"></span>
    <span class="status" data-summary aria-live="polite"></span>
    <button class="btn" type="button" data-action="clear" hidden>Clear</button>
    <button class="btn" type="button" data-action="folder" disabled>Save to folder…</button>
    <button class="btn primary" type="button" data-action="zip" disabled>Download all (.zip)</button>
  </div>
  <p class="notice" role="status" hidden></p>
  <div class="results" aria-live="polite"></div>
  <p class="privacy">Presets are converted on the server over HTTPS in a temporary folder that is deleted
  as soon as your .vital file is sent back. Nothing is stored. <a href="/how-it-works#privacy">Details</a></p>
</section>
"""

LOGO = """<svg viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" rx="14" fill="var(--accent)"/><path d="M8 34c4-14 8-14 12 0s8 14 12 0" fill="none" stroke="var(--accent-ink)" stroke-width="4.5" stroke-linecap="round"/><path d="M36 32h10" stroke="var(--accent-ink)" stroke-width="4.5" stroke-linecap="round"/><path d="M42 25l7 7-7 7" fill="none" stroke="var(--accent-ink)" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"/></svg>"""


def load_pages() -> list[dict]:
    pages = []
    for path in sorted((SITE / "pages").glob("*.html")):
        text = path.read_text(encoding="utf-8")
        match = re.match(r"\s*<!--(\{.*?\})-->\s*", text, re.S)
        if not match:
            raise SystemExit(f"{path.name}: missing JSON header comment")
        meta = json.loads(match.group(1))
        meta["body"] = text[match.end():]
        meta.setdefault("order", 99)
        pages.append(meta)
    pages.sort(key=lambda p: p["order"])
    return pages


def url_for(page: dict) -> str:
    slug = page["slug"]
    return f"{SITE_URL}/" if not slug else f"{SITE_URL}/{slug}"


def faq_entries(body: str) -> list[tuple[str, str]]:
    entries = []
    for q, a in re.findall(
        r'<details class="faq-item">\s*<summary>(.*?)</summary>(.*?)</details>', body, re.S
    ):
        strip = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s))).strip()  # noqa: E731
        entries.append((strip(q), strip(a)))
    return entries


def json_ld(page: dict, pages: list[dict]) -> str:
    graph = []
    if page["slug"] == "":
        graph.append({
            "@type": "WebSite",
            "@id": f"{SITE_URL}/#website",
            "url": f"{SITE_URL}/",
            "name": SITE_NAME,
            "description": page["description"],
            "inLanguage": "en",
        })
    if page.get("converter"):
        graph.append({
            "@type": "WebApplication",
            "@id": f"{SITE_URL}/#app",
            "name": SITE_NAME,
            "url": f"{SITE_URL}/",
            "applicationCategory": "MultimediaApplication",
            "applicationSubCategory": "Synthesizer preset converter",
            "operatingSystem": "Any (runs in a web browser)",
            "browserRequirements": "Requires a current version of Chrome, Edge, Firefox or Safari",
            "isAccessibleForFree": True,
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
            "description": "Converts Xfer Serum 1 (.fxp) and Serum 2 (.SerumPreset) synth presets into "
                           "Vital (.vital) presets, including wavetables, envelopes, LFOs, filters, "
                           "effects and the modulation matrix.",
            "featureList": [
                "Serum 1 .fxp to .vital",
                "Serum 2 .SerumPreset to .vital",
                "Wavetables embedded in Serum presets carried over frame for frame",
                "Batch conversion of whole preset folders",
                "Per-preset report of what was approximated or dropped",
            ],
            "license": "https://www.gnu.org/licenses/gpl-3.0.html",
            "sameAs": [REPO_URL],
        })
        graph.append({
            "@type": "SoftwareSourceCode",
            "name": "serum-to-vital",
            "codeRepository": REPO_URL,
            "programmingLanguage": ["Python", "JavaScript"],
            "license": "https://www.gnu.org/licenses/gpl-3.0.html",
        })
    faqs = faq_entries(page["body"])
    if faqs:
        graph.append({
            "@type": "FAQPage",
            "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                for q, a in faqs
            ],
        })
    if page["slug"]:
        graph.append({
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": SITE_NAME, "item": f"{SITE_URL}/"},
                {"@type": "ListItem", "position": 2, "name": page["h1"], "item": url_for(page)},
            ],
        })
    data = {"@context": "https://schema.org", "@graph": graph}
    return json.dumps(data, ensure_ascii=False, indent=1).replace("</", "<\\/")


def nav(pages: list[dict], current: dict) -> str:
    links = []
    for p in pages:
        if not p.get("nav"):
            continue
        href = "/" + p["slug"]
        aria = ' aria-current="page"' if p is current else ""
        links.append(f'<a href="{href}"{aria}>{html.escape(p["nav"])}</a>')
    links.append(f'<a href="{REPO_URL}" rel="noopener">GitHub</a>')
    return "\n      ".join(links)


def render(page: dict, pages: list[dict]) -> str:
    esc = html.escape
    title = page["title"]
    canonical = url_for(page)
    og_image = f"{SITE_URL}/og.png"
    crumbs = ""
    if page["slug"]:
        crumbs = (f'<nav class="crumbs" aria-label="Breadcrumb"><a href="/">{SITE_NAME}</a> › '
                  f'<span>{esc(page["h1"])}</span></nav>')
    verification = ""
    if GOOGLE_VERIFICATION:
        verification += f'\n  <meta name="google-site-verification" content="{esc(GOOGLE_VERIFICATION)}">'
    if BING_VERIFICATION:
        verification += f'\n  <meta name="msvalidate.01" content="{esc(BING_VERIFICATION)}">'
    robots = "noindex, follow" if page.get("noindex") else "index, follow, max-image-preview:large, max-snippet:-1"
    script = '\n  <script src="/app.js" defer></script>' if page.get("converter") else ""
    converter = CONVERTER if page.get("converter") else ""
    canonical_tag = "" if page.get("noindex") else f'\n  <link rel="canonical" href="{canonical}">'
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(page["description"])}">
  <meta name="robots" content="{robots}">{canonical_tag}{verification}
  <meta name="theme-color" content="#f6f5f2" media="(prefers-color-scheme: light)">
  <meta name="theme-color" content="#111113" media="(prefers-color-scheme: dark)">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="{SITE_NAME}">
  <meta property="og:title" content="{esc(page.get("og_title", title))}">
  <meta property="og:description" content="{esc(page["description"])}">
  <meta property="og:url" content="{canonical}">
  <meta property="og:image" content="{og_image}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta property="og:image:alt" content="Serum to Vital Converter: convert Serum presets to Vital, wavetables included">
  <meta property="og:locale" content="en_US">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{esc(page.get("og_title", title))}">
  <meta name="twitter:description" content="{esc(page["description"])}">
  <meta name="twitter:image" content="{og_image}">
  <link rel="icon" href="/favicon.svg" type="image/svg+xml">
  <link rel="icon" href="/favicon-32.png" sizes="32x32" type="image/png">
  <link rel="apple-touch-icon" href="/apple-touch-icon.png">
  <link rel="manifest" href="/site.webmanifest">
  <link rel="stylesheet" href="/styles.css">{script}
  <script type="application/ld+json">
{json_ld(page, pages)}
  </script>
</head>
<body>
  <a class="skip" href="#main">Skip to content</a>
  <header class="site-header">
    <div class="wrap">
      <a class="brand" href="/">{LOGO}<span>{SITE_NAME}</span></a>
      <nav class="nav" aria-label="Main">
      {nav(pages, page)}
      </nav>
    </div>
  </header>
  <main id="main" class="wrap">
    {crumbs}
    <div class="hero">
      <h1>{esc(page["h1"])}</h1>
      <p class="lede">{page["lede"]}</p>
    </div>
    {converter}
    {page["body"]}
  </main>
  <footer class="site-footer">
    <div class="wrap">
      <nav aria-label="Footer">
        {nav(pages, page)}
      </nav>
      <p>Free and open source under the <a href="https://www.gnu.org/licenses/gpl-3.0.html">GPL-3.0</a>.
      The conversion engine is based on <a href="https://github.com/btesser/serum2vital">serum2vital</a> by btesser,
      with fixes from this project. Serum is a product of Xfer Records and Vital of Vital Audio;
      this site is not affiliated with, endorsed by or sponsored by either.</p>
    </div>
  </footer>
</body>
</html>
"""


def sitemap(pages: list[dict]) -> str:
    rows = []
    for p in pages:
        if p.get("noindex"):
            continue
        priority = "1.0" if p["slug"] == "" else "0.8"
        rows.append(f"  <url><loc>{url_for(p)}</loc><lastmod>{TODAY}</lastmod>"
                    f"<changefreq>monthly</changefreq><priority>{priority}</priority></url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(rows) + "\n</urlset>\n")


def llms_txt(pages: list[dict]) -> str:
    lines = [
        f"# {SITE_NAME}",
        "",
        "> Free, open-source web app that converts Xfer Serum 1 (.fxp) and Serum 2 (.SerumPreset) "
        "synthesizer presets into Vital (.vital) presets: wavetables, envelopes, LFOs, filters, "
        "effects and modulation matrix included. Serum 1 presets convert with their own embedded "
        "wavetables, so Serum does not need to be installed.",
        "",
        "## Pages",
    ]
    for p in pages:
        if not p.get("noindex"):
            lines.append(f"- [{p['h1']}]({url_for(p)}): {p['description']}")
    lines += ["", "## Source", f"- [GitHub repository]({REPO_URL}): GPL-3.0, Python backend + static frontend", ""]
    return "\n".join(lines)


def main() -> None:
    pages = load_pages()
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    for item in (SITE / "static").iterdir():
        if item.is_file():
            shutil.copy2(item, OUT / item.name)
    for page in pages:
        name = "index.html" if page["slug"] == "" else f"{page['slug']}.html"
        (OUT / name).write_text(render(page, pages), encoding="utf-8")
    (OUT / "sitemap.xml").write_text(sitemap(pages), encoding="utf-8")
    (OUT / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nDisallow: /api/\n\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")
    (OUT / "llms.txt").write_text(llms_txt(pages), encoding="utf-8")
    manifest = {
        "name": SITE_NAME, "short_name": "Serum→Vital", "start_url": "/", "display": "standalone",
        "background_color": "#111113", "theme_color": "#5b3df5",
        "icons": [
            {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"},
        ],
    }
    (OUT / "site.webmanifest").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"built {len(pages)} pages into {OUT.relative_to(ROOT)}/ for {SITE_URL}")


if __name__ == "__main__":
    main()
