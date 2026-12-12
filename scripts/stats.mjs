// Three live numbers from GitHub, drawn in the profile's own look.
// Runs daily in .github/workflows/profile.yml. Usage: node scripts/stats.mjs [out.svg]
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const USER = "ZohaibCodez";
const out = process.argv[2] ?? "dist/stats.svg";
const here = dirname(fileURLToPath(import.meta.url));
const fonts = JSON.parse(readFileSync(join(here, "stats-fonts.json"), "utf8"));

const INK = "#090909";
const PAPER = "#F5F3F0";
const RED = "#FF343F";

const headers = { "User-Agent": "profile-stats", Accept: "application/vnd.github+json" };
if (process.env.GITHUB_TOKEN) headers.Authorization = `Bearer ${process.env.GITHUB_TOKEN}`;

async function calendar() {
  const res = await fetch(`https://github.com/users/${USER}/contributions`, {
    headers: { "User-Agent": "profile-stats" },
  });
  if (!res.ok) throw new Error(`contributions: ${res.status}`);
  const html = await res.text();
  const total = html.match(/([\d,]+)\s+contributions?\s+in the last year/);
  const days = [...html.matchAll(/data-date="(\d{4}-\d{2}-\d{2})"[^>]*data-level="(\d)"/g)]
    .map(([, date, level]) => ({ date, on: level !== "0" }))
    .sort((a, b) => a.date.localeCompare(b.date));
  if (!total || days.length < 300) throw new Error("could not read the contribution calendar");
  let longest = 0;
  let run = 0;
  for (const d of days) {
    run = d.on ? run + 1 : 0;
    longest = Math.max(longest, run);
  }
  return { total: Number(total[1].replace(/,/g, "")), longest };
}

async function stars() {
  let n = 0;
  for (let page = 1; ; page++) {
    const res = await fetch(`https://api.github.com/users/${USER}/repos?per_page=100&type=owner&page=${page}`, {
      headers,
    });
    if (!res.ok) throw new Error(`repos: ${res.status}`);
    const batch = await res.json();
    for (const r of batch) if (!r.fork) n += r.stargazers_count;
    if (batch.length < 100) return n;
  }
}

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

function text(x, y, s, font, size, { fill = PAPER, spacing = 0, opacity } = {}) {
  const o = opacity === undefined ? "" : ` fill-opacity="${opacity}"`;
  const ls = spacing ? ` letter-spacing="${spacing}"` : "";
  return `<text x="${x}" y="${y}" font-family="zk${font}" font-size="${size}"${ls} fill="${fill}"${o} text-anchor="middle">${esc(s)}</text>`;
}

function draw({ total, longest, starCount }) {
  const W = 900;
  const H = 200;
  const items = [
    [total.toLocaleString("en-US"), "CONTRIBUTIONS, LAST YEAR"],
    [longest, "LONGEST STREAK, DAYS"],
    [starCount, "STARS ON MY REPOS"],
  ];
  const col = W / items.length;
  const body = items
    .map(([value, label], i) => {
      const x = col * i + col / 2;
      const divider =
        i > 0 ? `<rect x="${col * i}" y="62" width="1" height="76" fill="${PAPER}" fill-opacity=".08"/>` : "";
      return (
        divider +
        `<g class="m" style="animation-delay:${(0.1 + i * 0.12).toFixed(2)}s">` +
        text(x, 108, value, "display", 46) +
        text(x, 140, label, "mono", 10.5, { spacing: 2.4, opacity: 0.5 }) +
        "</g>"
      );
    })
    .join("");
  const face = (k) => `@font-face{font-family:zk${k};src:url(data:font/woff2;base64,${fonts[k]}) format('woff2')}`;
  return (
    `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" ` +
    `aria-label="${esc(`${total} contributions in the last year, longest streak ${longest} days, ${starCount} stars`)}">` +
    `<defs><radialGradient id="glow" cx=".5" cy="1.3" r=".8"><stop offset="0" stop-color="${RED}" stop-opacity=".18"/>` +
    `<stop offset="1" stop-color="${RED}" stop-opacity="0"/></radialGradient>` +
    `<clipPath id="card"><rect width="${W}" height="${H}" rx="18"/></clipPath></defs>` +
    `<style>${["display", "mono"].map(face).join("")}` +
    ".m{animation:rise .8s cubic-bezier(.22,1,.36,1) both}" +
    "@keyframes rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}" +
    "@media (prefers-reduced-motion:reduce){*{animation:none!important}}</style>" +
    `<g clip-path="url(#card)"><rect width="${W}" height="${H}" fill="${INK}"/><rect width="${W}" height="${H}" fill="url(#glow)"/></g>` +
    `<rect x=".5" y=".5" width="${W - 1}" height="${H - 1}" rx="18" fill="none" stroke="${PAPER}" stroke-opacity=".08"/>` +
    body +
    "</svg>"
  );
}

const { total, longest } = await calendar();
const starCount = await stars();
mkdirSync(dirname(out), { recursive: true });
writeFileSync(out, draw({ total, longest, starCount }));
console.log(`${out}: ${total} contributions, longest streak ${longest}, ${starCount} stars`);
