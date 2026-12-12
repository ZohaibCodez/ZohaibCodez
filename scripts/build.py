"""Builds the profile's SVGs into assets/ (and the font subset the daily stats card uses).

Same look as the portfolio, kept quiet: ink cards with room to breathe, one red accent each,
very little text. Fonts (Dela Gothic One, Geist, Geist Mono, Mr Dafoe) are embedded as small
subsets so every card renders the same anywhere. Icons are Simple Icons (CC0).

    python scripts/build.py
"""

import base64
import io
import json
import re
import shutil
from html import escape
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "scripts" / "source"
OUT = ROOT / "assets"

INK, PAPER, RED = "#090909", "#F5F3F0", "#FF343F"
W = 900
EASE = "cubic-bezier(.22,1,.36,1)"
CALM = "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"

FONTS = {
    "display": ("dela-gothic-one.woff2", None),
    "mono": ("geist-mono.woff2", 500),
    "monob": ("geist-mono.woff2", 700),
    "sans": ("geist.woff2", 500),
    "script": ("mr-dafoe.woff2", None),
}
_fonts: dict[str, bytes] = {}
_metrics: dict[str, tuple] = {}


def font(key: str) -> TTFont:
    if key not in _fonts:
        file, wght = FONTS[key]
        f = TTFont(SRC / "fonts" / file)
        if wght and "fvar" in f:
            f = instancer.instantiateVariableFont(f, {"wght": wght})
        buf = io.BytesIO()
        f.flavor = None
        f.save(buf)
        _fonts[key] = buf.getvalue()
    return TTFont(io.BytesIO(_fonts[key]))


def width(key: str, text: str, size: float, spacing: float = 0) -> float:
    if key not in _metrics:
        f = font(key)
        _metrics[key] = (f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm)
    cmap, hmtx, upm = _metrics[key]
    return sum(hmtx[cmap.get(ord(c), cmap[32])][0] for c in text) * size / upm + spacing * len(text)


def subset_b64(key: str, chars: str) -> str:
    f = font(key)
    opts = subset.Options()
    opts.flavor = "woff2"
    opts.layout_features = ["kern", "liga"]
    sub = subset.Subsetter(opts)
    sub.populate(text="".join(sorted(set(chars + " "))))
    sub.subset(f)
    buf = io.BytesIO()
    f.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


class Svg:
    def __init__(self, w: float, h: float, label: str):
        self.w, self.h, self.label = w, h, label
        self.parts: list[str] = []
        self.defs: list[str] = []
        self.css: list[str] = []
        self.used: dict[str, set] = {}

    def add(self, *parts: str):
        self.parts.extend(parts)

    def text(self, x, y, s, key, size, fill=PAPER, anchor="start", spacing=0, opacity=None, cls=""):
        self.used.setdefault(key, set()).update(s)
        extra = (f' letter-spacing="{spacing}"' if spacing else "") + (
            f' fill-opacity="{opacity}"' if opacity is not None else ""
        ) + (f' class="{cls}"' if cls else "")
        return (
            f'<text x="{x:.1f}" y="{y:.1f}" font-family="zk{key}" font-size="{size}" '
            f'fill="{fill}" text-anchor="{anchor}"{extra}>{escape(s)}</text>'
        )

    def save(self, name: str):
        faces = "".join(
            f"@font-face{{font-family:zk{k};src:url(data:font/woff2;base64,{subset_b64(k, ''.join(v))}) format('woff2')}}"
            for k, v in sorted(self.used.items())
        )
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
            f'viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{escape(self.label)}">'
            f"<title>{escape(self.label)}</title><defs>{''.join(self.defs)}</defs>"
            f"<style>{faces}{''.join(self.css)}</style>{''.join(self.parts)}</svg>"
        )
        (OUT / name).write_text(svg, encoding="utf-8")
        print(f"assets/{name}  {len(svg) / 1024:.0f} KB")


def ground(s: Svg, glow=(0.85, 1.0), strength=0.2, radius=18):
    """Ink card, one soft red glow, faint grain, hairline edge."""
    gx, gy = glow
    s.defs.append(
        f'<radialGradient id="glow" cx="{gx}" cy="{gy}" r="0.8">'
        f'<stop offset="0" stop-color="{RED}" stop-opacity="{strength}"/>'
        f'<stop offset="1" stop-color="{RED}" stop-opacity="0"/></radialGradient>'
        '<filter id="grain" x="0" y="0" width="100%" height="100%">'
        '<feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" stitchTiles="stitch"/>'
        '<feColorMatrix values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 .55 0"/></filter>'
        f'<clipPath id="card"><rect width="{s.w}" height="{s.h}" rx="{radius}"/></clipPath>'
    )
    s.add(
        f'<g clip-path="url(#card)"><rect width="{s.w}" height="{s.h}" fill="{INK}"/>'
        f'<rect width="{s.w}" height="{s.h}" fill="url(#glow)"/>'
        f'<rect width="{s.w}" height="{s.h}" filter="url(#grain)" opacity=".06"/></g>'
        f'<rect x=".5" y=".5" width="{s.w - 1}" height="{s.h - 1}" rx="{radius}" fill="none" '
        'stroke="#F5F3F0" stroke-opacity=".08"/>'
    )


def arrow(x, y, size=10, color=RED) -> str:
    return (
        f'<path d="M{x} {y}l{size} -{size}M{x + size * 0.25} {y - size}h{size * 0.75}v{size * 0.75}" '
        f'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
    )


# ── Hero: the signature, one quiet line, one note at a time ──────────────────────────────────

NOTES = [
    "i turn ideas into apps",
    "every bug has an answer",
    "teaching machines to help",
    "always reading something",
    "discipline over motivation",
    "just one more episode",
    "few people, real ones",
    "still building, still learning",
]


def hero():
    H = 380
    s = Svg(W, H, "Zohaib Khan: developer and AI engineer from Lahore")
    ground(s, glow=(0.9, 1.05), strength=0.26)
    raw = (SRC / "signature.svg").read_text(encoding="utf-8")
    paths = re.findall(r"<path[^>]*/>", raw)
    ink = next(p for p in paths if "#090909" in p).replace("#090909", PAPER)
    crown = next(p for p in paths if "#ff343f" in p.lower())
    sw = 400
    sh = sw * 646 / 1710
    s.add(
        f'<svg x="{(W - sw) / 2:.1f}" y="74" width="{sw}" height="{sh:.1f}" viewBox="33 138 1710 646" '
        f'overflow="visible"><g class="sig">{ink}</g><g class="crown">{crown}</g></svg>',
        s.text(W / 2, 290, "DEVELOPER  ·  AI ENGINEER  ·  LAHORE", "mono", 12, anchor="middle", spacing=3.2, opacity=0.6, cls="line"),
    )
    step, start = 3.2, 3.0
    for i, note in enumerate(NOTES):
        s.add(f'<g class="n n{i}" style="animation-delay:{start + i * step:.1f}s">'
              + s.text(W / 2, 330, note, "script", 26, fill=RED, anchor="middle") + "</g>")
    share = 100 / len(NOTES)
    s.css.append(
        ".sig{animation:write 2.6s cubic-bezier(.65,0,.35,1) .3s both}"
        "@keyframes write{from{clip-path:inset(0 100% 0 0)}to{clip-path:inset(0 0 0 0)}}"
        ".crown{transform-box:fill-box;transform-origin:50% 80%;animation:pop .6s cubic-bezier(.34,1.56,.64,1) 2.6s both}"
        "@keyframes pop{from{opacity:0;transform:scale(0) rotate(-25deg)}to{opacity:1;transform:none}}"
        f".line{{animation:fade 1.2s {EASE} 2.4s both}}@keyframes fade{{from{{opacity:0}}to{{opacity:1}}}}"
        f".n{{opacity:0;animation:note {len(NOTES) * step:.1f}s ease-in-out infinite both}}"
        f"@keyframes note{{0%{{opacity:0}}{share * 0.18:.2f}%{{opacity:1}}{share * 0.82:.2f}%{{opacity:1}}{share:.2f}%{{opacity:0}}100%{{opacity:0}}}}"
        f"{CALM}@media (prefers-reduced-motion:reduce){{.n0{{opacity:1}}}}"
    )
    s.save("hero.svg")


# ── Project cards: event, name, a few words ───────────────────────────────────────────────────

PROJECTS = [
    ("physical-ai-textbook", "Panaversity hackathon", "Physical AI Textbook", "An AI robotics textbook with a RAG tutor"),
    ("examora", "Technoverse 5.0", "Examora", "Secure online exams"),
    ("agrisahayak", "Innovista · finalist", "AgriSahayak", "Crop disease from one photo"),
    ("fairgig", "SOFTEC 2026", "FairGig", "Fair pay for gig workers"),
]


def card(slug: str, event: str, name: str, line: str):
    CW, CH = 440, 210
    s = Svg(CW, CH, f"{name}, {event}: {line}")
    ground(s, glow=(1.0, 0.0), strength=0.16, radius=16)
    size = 28
    while width("display", name.upper(), size) > CW - 80:
        size -= 1
    s.add(
        s.text(36, 52, event.upper(), "monob", 10.5, fill=RED, spacing=2.2),
        s.text(36, 132, name.upper(), "display", size),
        s.text(36, 162, line, "sans", 14, opacity=0.55),
        arrow(CW - 46, 56, 11),
    )
    s.save(f"project-{slug}.svg")


# ── Toolkit: icons only ───────────────────────────────────────────────────────────────────────

ICONS = ["python", "typescript", "react", "nextdotjs", "fastapi", "nodedotjs",
         "postgresql", "docker", "langchain", "n8n", "googlegemini", "git"]


def toolkit():
    H = 116
    names = []
    s = Svg(W, H, "")
    ground(s, glow=(0.5, 1.3), strength=0.14)
    size = 30
    gap = (W - 2 * 70 - size * len(ICONS)) / (len(ICONS) - 1)
    for i, slug in enumerate(ICONS):
        raw = (SRC / "icons" / f"{slug}.svg").read_text(encoding="utf-8")
        names.append(re.search(r"<title>(.*?)</title>", raw).group(1))
        d = re.search(r'<path d="([^"]+)"', raw).group(1)
        x = 70 + i * (size + gap)
        s.add(
            f'<g class="i" style="animation-delay:{0.1 + i * 0.06:.2f}s">'
            f'<g transform="translate({x:.1f} {(H - size) / 2:.1f}) scale({size / 24})">'
            f'<path d="{d}" fill="{PAPER}" fill-opacity=".82"/></g></g>'
        )
    s.label = "Toolkit: " + ", ".join(names)
    s.css.append(
        f".i{{animation:rise .7s {EASE} both}}"
        "@keyframes rise{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}" + CALM
    )
    s.save("toolkit.svg")


# ── Social buttons: one round icon each ───────────────────────────────────────────────────────

# Drawn here on a 24-unit grid: Simple Icons has no LinkedIn mark, and email shouldn't be Gmail's.
LINKEDIN = (
    "M3 0h18a3 3 0 0 1 3 3v18a3 3 0 0 1-3 3H3a3 3 0 0 1-3-3V3a3 3 0 0 1 3-3z"
    "M5.2 9.4v9.8h3.2V9.4zM6.8 4.6a1.85 1.85 0 1 0 0 3.7 1.85 1.85 0 0 0 0-3.7z"
    "M10.4 9.4v9.8h3.2v-5.1c0-1.4.6-2.4 1.9-2.4 1.2 0 1.7.9 1.7 2.4v5.1h3.2v-5.8"
    "c0-3-1.5-4.3-3.6-4.3-1.6 0-2.6.8-3.2 1.6V9.4z"
)
ENVELOPE = (
    "M2.5 4h19A2.5 2.5 0 0 1 24 6.5v11a2.5 2.5 0 0 1-2.5 2.5h-19A2.5 2.5 0 0 1 0 17.5v-11"
    "A2.5 2.5 0 0 1 2.5 4zm.3 2.2L12 12.6l9.2-6.4zM2.2 8.1v9.4c0 .2.1.3.3.3h19c.2 0 .3-.1.3-.3V8.1"
    "L12 14.9z"
)


def crown() -> tuple[str, tuple]:
    """The red crown from the signature, and its box in the signature's own units."""
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.svgLib.path import parse_path

    raw = (SRC / "signature.svg").read_text(encoding="utf-8")
    path = next(p for p in re.findall(r"<path[^>]*/>", raw) if "#ff343f" in p.lower())
    d = re.search(r'd="([^"]+)"', path).group(1)
    pen = BoundsPen(None)
    parse_path(d, pen)
    return d, pen.bounds


def glyph_k() -> str:
    """Kaggle's mark is a bold lowercase k; Simple Icons only has its wordmark, so draw one from Geist."""
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen

    f = TTFont(SRC / "fonts" / "geist.woff2")
    f = instancer.instantiateVariableFont(f, {"wght": 800})
    gs = f.getGlyphSet()
    name = f.getBestCmap()[ord("k")]
    b = BoundsPen(gs)
    gs[name].draw(b)
    x0, y0, x1, y1 = b.bounds
    k = 22 / (y1 - y0)
    w = (x1 - x0) * k
    pen = SVGPathPen(gs)
    # Flip y (fonts grow upward), fit 22 units tall, centre on the 24-unit grid.
    gs[name].draw(TransformPen(pen, (k, 0, 0, -k, (24 - w) / 2 - x0 * k, 1 + y1 * k)))
    return pen.getCommands()


SOCIAL = [
    ("portfolio", "Portfolio"),
    ("linkedin", "LinkedIn"),
    ("instagram", "Instagram"),
    ("kaggle", "Kaggle"),
    ("huggingface", "Hugging Face"),
    ("email", "Email"),
]


def social(slug: str, label: str, i: int):
    D = 76  # room around the 60px button for the pulse ring
    s = Svg(D, D, label)
    r = 29
    c = D / 2
    delay = 0.25 + i * 0.12
    s.defs.append(
        '<linearGradient id="sheen" x1="0" y1="0" x2="1" y2="0">'
        '<stop offset="0" stop-color="#fff" stop-opacity="0"/>'
        '<stop offset=".5" stop-color="#fff" stop-opacity=".22"/>'
        '<stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>'
        f'<clipPath id="round"><circle cx="{c}" cy="{c}" r="{r}"/></clipPath>'
    )
    s.css.append(
        f".b{{transform-box:fill-box;transform-origin:center;animation:pop .7s cubic-bezier(.34,1.56,.64,1) {delay:.2f}s both}}"
        "@keyframes pop{from{opacity:0;transform:scale(.55)}to{opacity:1;transform:none}}"
        f".sheen{{animation:sweep 1.1s ease-in-out {delay + 0.6:.2f}s both}}"
        "@keyframes sweep{from{transform:translateX(-80px)}to{transform:translateX(80px)}}"
        ".ring{transform-box:fill-box;transform-origin:center;animation:ring 2.8s ease-out 1.6s infinite both}"
        "@keyframes ring{0%{opacity:.7;transform:scale(1)}70%,100%{opacity:0;transform:scale(1.26)}}"
        "@media (prefers-reduced-motion:reduce){*{animation:none!important}.ring{opacity:0}}"
    )
    if slug == "portfolio":
        d, (x0, y0, x1, y1) = crown()
        w, h = x1 - x0, y1 - y0
        k = 26 / max(w, h)
        face = (
            f'<circle cx="{c}" cy="{c}" r="{r}" fill="{RED}"/>'
            f'<g transform="translate({c - w * k / 2:.2f} {c - h * k / 2 + 1:.2f}) scale({k:.5f}) '
            f'translate({-x0:.1f} {-y0:.1f})"><path d="{d}" fill="{INK}" fill-rule="evenodd"/></g>'
        )
        s.add(f'<circle class="ring" cx="{c}" cy="{c}" r="{r}" fill="none" stroke="{RED}" stroke-width="2"/>')
    else:
        if slug == "linkedin":
            d = LINKEDIN
        elif slug == "email":
            d = ENVELOPE
        elif slug == "kaggle":
            d = glyph_k()
        else:
            raw = (SRC / "icons" / f"{slug}.svg").read_text(encoding="utf-8")
            d = re.search(r'<path d="([^"]+)"', raw).group(1)
        size = 22
        face = (
            f'<circle cx="{c}" cy="{c}" r="{r}" fill="{INK}" stroke="{PAPER}" stroke-opacity=".16" stroke-width="1.2"/>'
            f'<g transform="translate({c - size / 2} {c - size / 2}) scale({size / 24})">'
            f'<path d="{d}" fill="{PAPER}" fill-rule="evenodd"/></g>'
        )
    s.add(
        f'<g class="b">{face}<g clip-path="url(#round)"><g transform="skewX(-18)">'
        f'<rect class="sheen" x="{c - 20}" y="{c - r}" width="40" height="{2 * r}" fill="url(#sheen)"/>'
        "</g></g></g>"
    )
    s.save(f"social-{slug}.svg")


# ── Section labels, the "all projects" pill and the closing quote ─────────────────────────────


def label(text: str):
    """Red, letter-spaced, a hairline either side. No background: red reads on dark and light."""
    H = 56
    s = Svg(W, H, text.title())
    tw = width("monob", text, 12, 4.2)
    x0, x1 = (W - tw) / 2 - 22, (W + tw) / 2 + 18
    s.add(
        f'<rect class="l" x="{x0 - 120:.1f}" y="{H / 2 - 0.75}" width="120" height="1.5" fill="{RED}" fill-opacity=".55" style="transform-origin:{x0:.1f}px 0"/>',
        f'<rect class="r" x="{x1:.1f}" y="{H / 2 - 0.75}" width="120" height="1.5" fill="{RED}" fill-opacity=".55" style="transform-origin:{x1:.1f}px 0"/>',
        f'<g class="t">{s.text(W / 2 + 2.1, H / 2 + 4.5, text, "monob", 12, fill=RED, anchor="middle", spacing=4.2)}</g>',
    )
    s.css.append(
        f".l,.r{{animation:grow 1.1s {EASE} .2s both}}@keyframes grow{{from{{transform:scaleX(0)}}to{{transform:scaleX(1)}}}}"
        f".t{{animation:fade 1s {EASE} both}}@keyframes fade{{from{{opacity:0}}to{{opacity:1}}}}" + CALM
    )
    s.save(f"label-{text.lower().replace(' ', '-')}.svg")


def pill(name: str, text: str):
    h = 48
    w = round(width("monob", text, 11, 2.6) + 84)
    s = Svg(w, h, text.capitalize())
    s.add(
        f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="{h / 2 - 1}" fill="{INK}" stroke="{PAPER}" stroke-opacity=".16" stroke-width="1.2"/>',
        s.text(30, h / 2 + 4, text, "monob", 11, fill=RED, spacing=2.6),
        arrow(w - 42, h / 2 + 5, 9),
    )
    s.save(f"pill-{name}.svg")


QUOTE = ("Learning is never cumulative, it is a movement of knowing which has no beginning and no end.", "BRUCE LEE")


def wrap(key: str, text: str, size: float, max_w: float) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if cur and width(key, trial, size) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + [cur] if cur else lines


def quote():
    text, by = QUOTE
    lines = wrap("sans", text, 19, 620)
    top = 112
    H = top + 28 * (len(lines) - 1) + 66
    s = Svg(W, H, f"{text} {by.title()}")
    ground(s, glow=(0.5, 1.4), strength=0.22)
    s.add(s.text(W / 2, 86, "“", "display", 64, fill=RED, anchor="middle", cls="q"))
    for i, ln in enumerate(lines):
        s.add(f'<g class="ln" style="animation-delay:{0.2 + i * 0.12:.2f}s">'
              + s.text(W / 2, top + i * 28, ln, "sans", 19, anchor="middle", opacity=0.9) + "</g>")
    s.add(s.text(W / 2, H - 30, by, "monob", 10.5, fill=RED, anchor="middle", spacing=3.2, cls="by"))
    s.css.append(
        f".ln,.q,.by{{animation:rise .9s {EASE} both}}.by{{animation-delay:.6s}}"
        "@keyframes rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}" + CALM
    )
    s.save("quote.svg")


def stats_fonts():
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ abcdefghijklmnopqrstuvwxyz·,.%+-#:/()'&"
    data = {k: subset_b64(k, chars) for k in ("display", "mono", "monob")}
    (ROOT / "scripts" / "stats-fonts.json").write_text(json.dumps(data), encoding="utf-8")
    print(f"scripts/stats-fonts.json  {sum(map(len, data.values())) / 1024:.0f} KB")


if __name__ == "__main__":
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    hero()
    for p in PROJECTS:
        card(*p)
    toolkit()
    for i, (slug, name) in enumerate(SOCIAL):
        social(slug, name, i)
    for text in ("SELECTED WORK", "TOOLKIT", "IN NUMBERS"):
        label(text)
    pill("all-projects", "ALL PROJECTS, ON THE PORTFOLIO")
    quote()
    stats_fonts()
