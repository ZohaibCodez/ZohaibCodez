"""Builds the profile's SVGs into assets/ (and the font subset the daily stats card uses).

Same look as the portfolio: ink, paper and signal red; Dela Gothic One, Geist, Geist Mono and
Mr Dafoe, embedded as small subsets so every card renders the same on any machine. Every SVG
animates once on load and has a calm, still version for prefers-reduced-motion.

    python scripts/build.py
"""

import base64
import io
import json
import re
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

FONTS = {
    "display": ("dela-gothic-one.woff2", None),
    "mono": ("geist-mono.woff2", 500),
    "monob": ("geist-mono.woff2", 700),
    "sans": ("geist.woff2", 500),
    "sansb": ("geist.woff2", 700),
    "script": ("mr-dafoe.woff2", None),
}
_fonts: dict[str, bytes] = {}


def font_bytes(key: str) -> bytes:
    if key not in _fonts:
        file, wght = FONTS[key]
        f = TTFont(SRC / "fonts" / file)
        if wght and "fvar" in f:
            f = instancer.instantiateVariableFont(f, {"wght": wght})
        buf = io.BytesIO()
        f.flavor = None
        f.save(buf)
        _fonts[key] = buf.getvalue()
    return _fonts[key]


def font(key: str) -> TTFont:
    return TTFont(io.BytesIO(font_bytes(key)))


_metrics: dict[str, tuple] = {}


def width(key: str, text: str, size: float, spacing: float = 0) -> float:
    if key not in _metrics:
        f = font(key)
        _metrics[key] = (f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm)
    cmap, hmtx, upm = _metrics[key]
    units = sum(hmtx[cmap.get(ord(c), cmap[32])][0] for c in text)
    return units * size / upm + spacing * len(text)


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


def wrap(key: str, text: str, size: float, room: float) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and width(key, trial, size) > room:
            lines.append(line)
            line = word
        else:
            line = trial
    return [*lines, line] if line else lines


class Svg:
    """One card: collects its parts, the glyphs it uses, and its CSS."""

    def __init__(self, w: float, h: float, label: str):
        self.w, self.h, self.label = w, h, label
        self.parts: list[str] = []
        self.defs: list[str] = []
        self.css: list[str] = []
        self.used: dict[str, set] = {}

    def add(self, *parts: str):
        self.parts.extend(parts)

    def text(self, x, y, s, key, size, fill=PAPER, anchor="start", spacing=0, cls="", attrs=""):
        self.used.setdefault(key, set()).update(s)
        ls = f' letter-spacing="{spacing}"' if spacing else ""
        c = f' class="{cls}"' if cls else ""
        a = f" {attrs}" if attrs else ""
        return (
            f'<text x="{x:.1f}" y="{y:.1f}" font-family="zk{key}" font-size="{size}"{ls} '
            f'fill="{fill}" text-anchor="{anchor}"{c}{a}>{escape(s)}</text>'
        )

    def render(self) -> str:
        faces = "".join(
            f"@font-face{{font-family:zk{k};src:url(data:font/woff2;base64,{subset_b64(k, ''.join(v))}) format('woff2')}}"
            for k, v in sorted(self.used.items())
        )
        css = faces + "".join(self.css)
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
            f'viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{escape(self.label)}">'
            f"<title>{escape(self.label)}</title>"
            f"<defs>{''.join(self.defs)}</defs><style>{css}</style>{''.join(self.parts)}</svg>"
        )

    def save(self, name: str):
        OUT.mkdir(exist_ok=True)
        (OUT / name).write_text(self.render(), encoding="utf-8")
        print(f"assets/{name}  {len(self.render()) / 1024:.0f} KB")


EASE = "cubic-bezier(.22,1,.36,1)"
CALM = "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"


def ground(s: Svg, glow=(0.85, 0.1), strength=0.22, radius=16):
    """Ink card with a red smoke glow, film grain and a hairline edge."""
    gx, gy = glow
    s.defs.append(
        f'<radialGradient id="glow" cx="{gx}" cy="{gy}" r="0.75">'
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
        f'<rect width="{s.w}" height="{s.h}" filter="url(#grain)" opacity=".07"/></g>'
        f'<rect x=".5" y=".5" width="{s.w - 1}" height="{s.h - 1}" rx="{radius}" fill="none" '
        'stroke="#F5F3F0" stroke-opacity=".09"/>'
    )


def arrow(x, y, size=9, color=RED) -> str:
    """↗, drawn (none of the fonts has it)."""
    return (
        f'<path d="M{x} {y}l{size} -{size}M{x + size * 0.25} {y - size}h{size * 0.75}v{size * 0.75}" '
        f'fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
    )


def muted(opacity=0.55):
    return f'fill-opacity="{opacity}"'


# ── Hero ──────────────────────────────────────────────────────────────────────────────────────

IDENTITIES = [
    ("Developer", "i turn ideas into apps"),
    ("Problem Solver", "every bug has an answer"),
    ("AI Engineer", "teaching machines to help"),
    ("Fast Learner", "always reading something"),
    ("Fitness Freak", "discipline over motivation"),
    ("Anime Lover", "just one more episode"),
    ("Small Circle", "few people, real ones"),
    ("Jack of All Trades", "still building, still learning"),
]


def signature_paths() -> tuple[str, str]:
    raw = (SRC / "signature.svg").read_text(encoding="utf-8")
    paths = re.findall(r"<path[^>]*/>", raw)
    ink = next(p for p in paths if "#090909" in p).replace("#090909", PAPER)
    crown = next(p for p in paths if "#ff343f" in p.lower())
    return ink, crown


def hero():
    H = 420
    s = Svg(W, H, "Zohaib Khan: developer and AI engineer from Lahore")
    ground(s, glow=(0.88, 0.95), strength=0.3)
    ink, crown = signature_paths()

    s.add(
        s.text(36, 44, "A STORY IN SEVEN CHAPTERS", "mono", 11, spacing=2.6, attrs=muted()),
        s.text(W - 36, 44, "LAHORE, PAKISTAN", "mono", 11, anchor="end", spacing=2.6, attrs=muted()),
    )
    sw = 470
    sh = sw * 646 / 1710
    s.add(
        f'<svg x="{(W - sw) / 2:.1f}" y="66" width="{sw}" height="{sh:.1f}" viewBox="33 138 1710 646" '
        f'overflow="visible"><g class="sig">{ink}</g><g class="crown">{crown}</g></svg>'
    )

    n, step, start = len(IDENTITIES), 2.4, 2.9
    for i, (word, note) in enumerate(IDENTITIES):
        size = 58
        while width("display", word.upper(), size, 1) > W - 120:
            size -= 2
        s.add(
            f'<g class="w w{i}" style="animation-delay:{start + i * step:.1f}s">'
            + s.text(W / 2, 300, word.upper(), "display", size, anchor="middle", spacing=1)
            + s.text(W / 2, 346, note, "script", 34, fill=RED, anchor="middle")
            + "</g>"
        )
    cycle = n * step
    share = 100 / n
    s.css.append(
        f".sig{{animation:write 2.6s cubic-bezier(.65,0,.35,1) .35s both}}"
        "@keyframes write{from{clip-path:inset(0 100% 0 0)}to{clip-path:inset(0 0 0 0)}}"
        ".crown{transform-box:fill-box;transform-origin:50% 80%;animation:pop .6s cubic-bezier(.34,1.56,.64,1) 2.7s both}"
        "@keyframes pop{from{opacity:0;transform:scale(0) rotate(-25deg)}to{opacity:1;transform:none}}"
        f".w{{opacity:0;animation:cycle {cycle:.1f}s {EASE} infinite both}}"
        f"@keyframes cycle{{0%{{opacity:0;transform:translateY(18px)}}"
        f"{share * 0.12:.2f}%{{opacity:1;transform:none}}{share * 0.88:.2f}%{{opacity:1;transform:none}}"
        f"{share:.2f}%{{opacity:0;transform:translateY(-14px)}}100%{{opacity:0}}}}"
        ".bar{transform-box:fill-box;transform-origin:left;animation:fill 2.9s cubic-bezier(.65,0,.35,1) .2s both}"
        "@keyframes fill{from{transform:scaleX(0)}to{transform:scaleX(1)}}"
        ".blink{animation:blink 1.6s steps(1) infinite}@keyframes blink{50%{opacity:.25}}"
        f"{CALM}@media (prefers-reduced-motion:reduce){{.w0{{opacity:1}}}}"
    )
    s.add(
        s.text(36, H - 30, "DEVELOPER  ·  AI ENGINEER  ·  DATA SCIENCE @ PUCIT", "mono", 11, spacing=2, attrs=muted()),
        s.text(W - 36, H - 30, "SCROLL ↓", "monob", 11, fill=RED, anchor="end", spacing=2.4, cls="blink"),
        f'<rect class="bar" x="0" y="{H - 3}" width="{W}" height="3" fill="{RED}" clip-path="url(#card)"/>',
    )
    s.save("hero.svg")


# ── Chapter headers ───────────────────────────────────────────────────────────────────────────

CHAPTERS = [
    ("Who I am", "welcome to my world"),
    ("Journey", "the road so far"),
    ("Built", "things I've made"),
    ("Toolkit", "what I reach for"),
    ("Receipts", "the numbers"),
    ("Off the clock", "the rest of me"),
    ("Get in touch", "say hello"),
]


def chapter(i: int, title: str, note: str):
    H = 112
    s = Svg(W, H, f"Chapter {i:02d}: {title}")
    ground(s, glow=(0.0, 1.0), strength=0.14, radius=14)
    s.add(
        s.text(36, 40, f"CHAPTER {i:02d}", "monob", 11, fill=RED, spacing=3),
        s.text(W - 36, 40, f"{i:02d} / {len(CHAPTERS):02d}", "mono", 11, anchor="end", spacing=2.4, attrs=muted()),
        f'<g class="t">{s.text(34, 88, title.upper(), "display", 38, spacing=0.5)}</g>',
    )
    tw = width("display", title.upper(), 38, 0.5)
    s.add(
        f'<g class="n">{s.text(34 + tw + 22, 86, note, "script", 30, fill=RED, attrs="transform-origin=\"0 86\"")}</g>',
        f'<rect class="rule" x="36" y="{H - 14}" width="{W - 72}" height="1.5" fill="{RED}" fill-opacity=".7"/>',
    )
    s.css.append(
        f".t{{animation:rise .8s {EASE} .1s both}}.n{{animation:rise .8s {EASE} .45s both}}"
        "@keyframes rise{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}"
        f".rule{{transform-box:fill-box;transform-origin:left;animation:grow 1.2s {EASE} .2s both}}"
        "@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}" + CALM
    )
    s.save(f"chapter-{i:02d}.svg")


# ── Now: where I build ────────────────────────────────────────────────────────────────────────

NOW = [
    ("VOLTIFY", "Digital Media & IT Executive", "Company site, Building Ops (BMS), ProManager (ERP), HRM"),
    ("NOOR-E-KAINAT", "IT Manager", "Leading IT for noorekainat.org"),
    ("NOVARREN", "My software company", "Building Munshi, our first product"),
    ("PUCIT", "BS Data Science", "Since September 2024"),
]


def now():
    H = 212
    s = Svg(W, H, "Where I build right now")
    ground(s, glow=(1.0, 0.0), strength=0.16)
    col = (W - 72) / len(NOW)
    for i, (where, role, line) in enumerate(NOW):
        x = 36 + i * col
        g = [
            f'<rect x="{x:.1f}" y="34" width="3" height="26" fill="{RED}"/>',
            s.text(x + 14, 52, where, "monob", 11, fill=RED, spacing=2.2),
        ]
        y = 92
        for ln in wrap("sansb", role, 16, col - 22):
            g.append(s.text(x, y, ln, "sansb", 16))
            y += 21
        y += 6
        for ln in wrap("mono", line, 12, col - 22):
            g.append(s.text(x, y, ln, "mono", 12, attrs=muted(0.6)))
            y += 18
        s.add(f'<g class="c" style="animation-delay:{0.1 + i * 0.12:.2f}s">{"".join(g)}</g>')
    s.css.append(
        f".c{{animation:rise .8s {EASE} both}}"
        "@keyframes rise{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}" + CALM
    )
    s.save("now.svg")


# ── Journey ───────────────────────────────────────────────────────────────────────────────────

JOURNEY = [
    ("2022", "Matric, Oxford Grammar", "Learned C, then taught myself HTML, CSS and JS. 1081 / 1100.", "where the spark started"),
    ("2022 – 24", "ICS, Punjab Group", "On merit, for Rs 10 a fee. Panaversity on the side.", ""),
    ("Sep 2024", "BS Data Science, PUCIT", "C++, algorithms, statistics, and building things from scratch.", ""),
    ("Jun 2025", "First AI agents", "Multi-agent assistants with the OpenAI Agents SDK.", "this changed everything"),
    ("Aug – Sep 2025", "RAG, MCP & automation", "Document chat, MCP servers, WhatsApp agents. Anthropic MCP certified.", ""),
    ("Nov 2025", "Innovista finalist", "AgriSahayak: crop disease from one photo, built in 48 hours.", ""),
    ("Late 2025", "Voltify", "Digital Media & IT Executive. Real systems for a real company.", ""),
    ("Dec 2025", "CosmoCon'25 runner-up", "Led the team. Built Karigar in 24 hours.", ""),
    ("2026", "PIAIC certified", "Agentic AI and Model Context Protocol, Levels 1 and 2.", ""),
    ("2026", "Six hackathons", "Panaversity · SOFTEC · Code Rush · AI Techathon · Alibaba Cloud · Technoverse", "sleep is optional"),
    ("May 2026", "Built for others", "Two final-year projects, including XRayVision AI.", ""),
    ("Nov 2026", "IT Manager, Noor-e-Kainat", "Leading IT for noorekainat.org.", ""),
    ("Next", "The road ahead", "A personal AI employee in the works.", "to be continued…"),
]


def journey():
    row, top = 58, 46
    H = top + row * len(JOURNEY) + 14
    s = Svg(W, H, "Journey: from curiosity to engineering")
    ground(s, glow=(0.0, 0.0), strength=0.14)
    lx = 186
    s.add(
        f'<line x1="{lx}" y1="{top - 10}" x2="{lx}" y2="{top + row * (len(JOURNEY) - 1) + 6}" '
        'stroke="#F5F3F0" stroke-opacity=".12" stroke-width="2"/>',
        f'<line class="line" x1="{lx}" y1="{top - 10}" x2="{lx}" y2="{top + row * (len(JOURNEY) - 1) + 6}" '
        f'stroke="{RED}" stroke-width="2"/>',
    )
    for i, (when, title, story, note) in enumerate(JOURNEY):
        y = top + i * row
        last = i == len(JOURNEY) - 1
        dot = (
            f'<circle cx="{lx}" cy="{y - 5}" r="6" fill="{RED}"/>'
            if last or note
            else f'<circle cx="{lx}" cy="{y - 5}" r="5" fill="{INK}" stroke="{RED}" stroke-width="2"/>'
        )
        g = [
            s.text(36, y, when.upper(), "monob", 11, fill=RED, spacing=1.6),
            dot,
            s.text(212, y, title, "sansb", 17),
            s.text(212, y + 22, story, "mono", 12, attrs=muted(0.58)),
        ]
        if note:
            tx = 212 + width("sansb", title, 17) + 16
            g.append(s.text(tx, y + 1, note, "script", 24, fill=RED))
        if last:
            g.append(f'<circle class="ping" cx="{lx}" cy="{y - 5}" r="6" fill="none" stroke="{RED}" stroke-width="2"/>')
        s.add(f'<g class="r" style="animation-delay:{0.25 + i * 0.11:.2f}s">{"".join(g)}</g>')
    length = row * (len(JOURNEY) - 1) + 16
    s.css.append(
        f".line{{stroke-dasharray:{length};stroke-dashoffset:{length};animation:draw 1.9s cubic-bezier(.65,0,.35,1) .2s forwards}}"
        "@keyframes draw{to{stroke-dashoffset:0}}"
        f".r{{animation:rise .7s {EASE} both}}"
        "@keyframes rise{from{opacity:0;transform:translateX(-10px)}to{opacity:1;transform:none}}"
        ".ping{transform-box:fill-box;transform-origin:center;animation:ping 1.8s ease-out 2.2s infinite}"
        "@keyframes ping{from{opacity:.9;transform:scale(1)}to{opacity:0;transform:scale(2.8)}}"
        f"{CALM}@media (prefers-reduced-motion:reduce){{.line{{stroke-dashoffset:0}}.ping{{display:none}}}}"
    )
    s.save("journey.svg")


# ── Project cards ─────────────────────────────────────────────────────────────────────────────

REPO = "https://github.com/ZohaibCodez/"
PORTFOLIO = "https://mzohaib-khan.vercel.app/#built"

PROJECTS = [
    {
        "slug": "physical-ai-textbook",
        "name": "Physical AI Textbook",
        "when": "Jan 2026",
        "context": "Panaversity hackathon",
        "line": "An AI-native robotics textbook with a RAG tutor that answers from its own chapters.",
        "stack": ["Docusaurus", "FastAPI", "Qdrant"],
        "href": REPO + "physical-ai-humanoid-robotics-textbook",
    },
    {
        "slug": "examora",
        "name": "Examora",
        "when": "Nov 2026",
        "context": "Technoverse 5.0 · COMSATS Lahore",
        "line": "Secure online exams: a full-stack platform with role-based access.",
        "stack": ["React", "Express", "PostgreSQL"],
        "href": REPO + "invigil-secure-exam-management-system",
    },
    {
        "slug": "agrisahayak",
        "name": "AgriSahayak",
        "when": "Nov 2025",
        "context": "Innovista Agentic AI · finalist",
        "line": "Crop disease from one photo, built in 48 hours. A multi-agent farming assistant.",
        "stack": ["Genkit", "Gemini", "Firebase"],
        "href": REPO + "agrisahayak-ai-farming-assistant",
    },
    {
        "slug": "fairgig",
        "name": "FairGig",
        "when": "Mar 2026",
        "context": "SOFTEC 2026 · FAST-NU",
        "line": "Fair pay for gig workers.",
        "stack": ["FastAPI", "Node.js", "React"],
        "href": REPO + "fairgig-platform",
    },
    {
        "slug": "ishara-ai",
        "name": "Ishara AI",
        "when": "Oct 2026",
        "context": "Alibaba Cloud AI Hackathon · regional round",
        "line": "Sign language to Urdu.",
        "stack": [],
        "href": PORTFOLIO,
    },
    {
        "slug": "karigar",
        "name": "Karigar",
        "when": "Dec 2025",
        "context": "CosmoCon'25 · runner-up",
        "line": "Led the team. Built it in 24 hours.",
        "stack": [],
        "href": PORTFOLIO,
    },
]


def card(i: int, p: dict):
    CW, CH = 440, 236
    s = Svg(CW, CH, f"{p['name']}: {p['context']}")
    ground(s, glow=(1.0, 0.0), strength=0.2, radius=14)
    size = 30
    while width("display", p["name"].upper(), size) > CW - 56:
        size -= 1
    s.add(
        s.text(28, 44, f"{i:02d}", "display", 20, fill=RED),
        s.text(CW - 28, 42, p["when"].upper(), "mono", 11, anchor="end", spacing=1.8, attrs=muted()),
        s.text(28, 92, p["name"].upper(), "display", size),
        s.text(28, 116, p["context"].upper(), "monob", 10.5, fill=RED, spacing=1.4),
    )
    for j, ln in enumerate(wrap("sans", p["line"], 15, CW - 56)[:2]):
        s.add(s.text(28, 148 + j * 21, ln, "sans", 15, attrs=muted(0.82)))
    x = 28
    for tag in p["stack"]:
        tw = width("mono", tag, 11) + 20
        s.add(
            f'<rect x="{x}" y="186" width="{tw:.1f}" height="24" rx="12" fill="none" stroke="#F5F3F0" stroke-opacity=".22"/>',
            s.text(x + tw / 2, 202, tag, "mono", 11, anchor="middle", attrs=muted(0.75)),
        )
        x += tw + 8
    cta = "OPEN REPO" if "github.com" in p["href"] else "ON THE PORTFOLIO"
    s.add(
        s.text(CW - 44, 203, cta, "monob", 10.5, fill=RED, anchor="end", spacing=1.6),
        arrow(CW - 37, 203),
        f'<rect class="edge" x="0" y="{CH - 3}" width="{CW}" height="3" fill="{RED}" clip-path="url(#card)"/>',
    )
    s.css.append(
        ".edge{transform-box:fill-box;transform-origin:left;animation:grow 1.4s cubic-bezier(.65,0,.35,1) .3s both}"
        "@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}" + CALM
    )
    s.save(f"project-{p['slug']}.svg")


# ── Toolkit ───────────────────────────────────────────────────────────────────────────────────

TOOLKIT = [
    ("AI & AGENTS", ["OpenAI Agents SDK", "LangChain", "MCP", "RAG", "Gemini", "Genkit", "n8n", "Qdrant · FAISS"]),
    ("BACKEND", ["Python", "FastAPI", "Node.js", "Express", "NestJS", "PostgreSQL", "Prisma", "MongoDB"]),
    ("FRONTEND", ["TypeScript", "React", "Next.js", "Tailwind CSS", "GSAP", "Three.js", "Framer Motion"]),
    ("DATA", ["pandas", "NumPy", "Matplotlib", "Seaborn", "Jupyter", "MediaPipe", "Statistics"]),
    ("SYSTEMS", ["C", "C++", "Linux", "Docker", "Git", "Vercel", "Cloudflare"]),
]


def toolkit():
    H = 64 + 30 * max(len(t) for _, t in TOOLKIT) + 20
    s = Svg(W, H, "Toolkit: " + "; ".join(f"{g}: {', '.join(t)}" for g, t in TOOLKIT))
    ground(s, glow=(0.5, 1.2), strength=0.18)
    col = (W - 72) / len(TOOLKIT)
    for i, (group, tools) in enumerate(TOOLKIT):
        x = 36 + i * col
        s.add(
            s.text(x, 48, f"{i + 1:02d}", "monob", 10, fill=RED, spacing=1.5),
            s.text(x + 24, 48, group, "monob", 10.5, spacing=2.2),
            f'<rect x="{x}" y="60" width="{col - 22:.1f}" height="1" fill="#F5F3F0" fill-opacity=".14"/>',
        )
        for j, tool in enumerate(tools):
            d = 0.15 + i * 0.08 + j * 0.05
            s.add(
                f'<g class="i" style="animation-delay:{d:.2f}s">'
                f'<rect x="{x}" y="{82 + j * 30 - 4}" width="4" height="4" fill="{RED}"/>'
                + s.text(x + 14, 82 + j * 30, tool, "mono", 13, attrs=muted(0.85))
                + "</g>"
            )
    s.css.append(
        f".i{{animation:rise .6s {EASE} both}}"
        "@keyframes rise{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}" + CALM
    )
    s.save("toolkit.svg")


# ── Off the clock ─────────────────────────────────────────────────────────────────────────────

OFF = [
    ("READING", "always reading something", [
        ("The Psychology of Money", "Morgan Housel"),
        ("The Alchemist", "Paulo Coelho"),
        ("Surrounded by Idiots", "Thomas Erikson"),
    ]),
    ("WATCHING", "just one more episode", [
        ("One Piece", "fav · Roronoa Zoro"),
        ("Bleach", "fav · Byakuya Kuchiki"),
        ("Lord of the Mysteries", "fav · The Fool"),
        ("Naruto", "fav · Itachi Uchiha"),
        ("Re:Zero", "fav · Subaru Natsuki"),
    ]),
    ("LIFTING", "discipline over motivation", [
        ("Gym", ""),
        ("Discipline", ""),
        ("Consistency", ""),
        ("Strength", ""),
    ]),
    ("ON REPEAT", "", [
        ("Number One (Bankai)", "Shiro Sagisu"),
        ("Wajah Tum Ho", "Armaan Malik"),
        ("Creez", "Harkirat Sangha & Starboy X"),
        ("Palat", "Arijit Singh"),
    ]),
]


def off_clock():
    H = 112 + 40 * max(len(items) for _, _, items in OFF) + 16
    s = Svg(W, H, "Off the clock: books, anime, the gym and music")
    ground(s, glow=(0.95, 1.0), strength=0.22)
    col = (W - 72) / len(OFF)
    for i, (label, note, items) in enumerate(OFF):
        x = 36 + i * col
        s.add(s.text(x, 46, label, "monob", 10.5, fill=RED, spacing=2.4))
        if note:
            size = 22
            while width("script", note, size) > col - 26:
                size -= 1
            s.add(s.text(x, 80, note, "script", size))
        else:
            cx, cy = x + 20, 72
            s.add(
                f'<g class="spin" style="transform-origin:{cx}px {cy}px">'
                f'<circle cx="{cx}" cy="{cy}" r="20" fill="#111" stroke="#F5F3F0" stroke-opacity=".18"/>'
                f'<circle cx="{cx}" cy="{cy}" r="14" fill="none" stroke="#F5F3F0" stroke-opacity=".08"/>'
                f'<circle cx="{cx}" cy="{cy}" r="7" fill="{RED}"/>'
                f'<rect x="{cx - 1}" y="{cy - 7}" width="2" height="4" fill="{INK}"/>'
                f'<circle cx="{cx}" cy="{cy}" r="1.6" fill="{INK}"/></g>'
            )
        for j, (title, sub) in enumerate(items):
            y = 120 + j * 40
            room = col - 20
            t = title
            while width("sansb", t, 14) > room and len(t) > 4:
                t = t[:-2] + "…"
            u = sub
            while width("mono", u, 10.5) > room and len(u) > 4:
                u = u[:-2] + "…"
            sub_text = s.text(x, y + 17, u, "mono", 10.5, attrs=muted(0.5)) if u else ""
            s.add(
                f'<g class="i" style="animation-delay:{0.15 + i * 0.1 + j * 0.06:.2f}s">'
                + s.text(x, y, t, "sansb", 14)
                + sub_text
                + "</g>"
            )
    s.css.append(
        ".spin{animation:spin 1.8s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}"
        f".i{{animation:rise .6s {EASE} both}}"
        "@keyframes rise{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}" + CALM
    )
    s.save("off-the-clock.svg")


# ── Closing ───────────────────────────────────────────────────────────────────────────────────


def closing():
    H = 250
    s = Svg(W, H, "Get in touch. Let's build something extraordinary.")
    ground(s, glow=(0.5, 1.15), strength=0.34)
    a, b = "Get in ", "touch"
    size = 92
    total = width("script", a + b, size)
    x0 = (W - total) / 2
    s.add(
        f'<g class="t">{s.text(x0, 120, a, "script", size)}'
        f'{s.text(x0 + width("script", a, size), 120, b, "script", size, fill=RED)}</g>',
        f'<g class="l">{s.text(W / 2, 166, "Let's build something extraordinary.", "mono", 16, anchor="middle")}</g>',
        s.text(36, H - 26, "© 2026 ZOHAIB KHAN · MADE IN LAHORE", "mono", 10, spacing=2, attrs=muted(0.45)),
        s.text(W - 36, H - 26, "BACK TO THE START ↑", "mono", 10, anchor="end", spacing=2, attrs=muted(0.45)),
    )
    s.css.append(
        f".t{{animation:rise 1s {EASE} .1s both}}.l{{animation:rise 1s {EASE} .5s both}}"
        "@keyframes rise{from{opacity:0;transform:translateY(16px)}to{opacity:1;transform:none}}" + CALM
    )
    s.save("closing.svg")


# ── Link buttons ──────────────────────────────────────────────────────────────────────────────

LINKS = ["Portfolio", "LinkedIn", "Instagram", "Kaggle", "Hugging Face", "Email"]


def button(label: str, primary: bool):
    h = 46
    w = round(width("monob", label.upper(), 12, 2.2) + 70)
    s = Svg(w, h, label)
    fill = RED if primary else INK
    s.add(
        f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="{(h - 2) / 2}" fill="{fill}" '
        f'stroke="{RED if primary else PAPER}" stroke-opacity="{1 if primary else 0.28}" stroke-width="1.5"/>',
        s.text(24, 28.5, label.upper(), "monob", 12, fill=INK if primary else PAPER, spacing=2.2),
        arrow(w - 36, 28, 9, INK if primary else RED),
    )
    s.save(f"link-{label.lower().replace(' ', '-')}.svg")


# ── Fonts for the daily stats card (scripts/stats.mjs) ────────────────────────────────────────


def stats_fonts():
    chars = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ abcdefghijklmnopqrstuvwxyz·,.%+-#:/()'&"
    data = {k: subset_b64(k, chars) for k in ("display", "mono", "monob")}
    (ROOT / "scripts" / "stats-fonts.json").write_text(json.dumps(data), encoding="utf-8")
    print(f"scripts/stats-fonts.json  {sum(map(len, data.values())) / 1024:.0f} KB")


if __name__ == "__main__":
    hero()
    for i, (title, note) in enumerate(CHAPTERS, 1):
        chapter(i, title, note)
    now()
    journey()
    for i, p in enumerate(PROJECTS, 1):
        card(i, p)
    toolkit()
    off_clock()
    closing()
    for i, label in enumerate(LINKS):
        button(label, i == 0)
    stats_fonts()
