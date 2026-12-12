// The "Receipts" card: live numbers from GitHub, drawn in the profile's own look.
// Runs daily in .github/workflows/profile.yml. Usage: node scripts/stats.mjs [out.svg]
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const USER = "ZohaibCodez";
const out = process.argv[2] ?? "dist/stats.svg";
const here = dirname(fileURLToPath(import.meta.url));
const fonts = JSON.parse(readFileSync(join(here, "stats-fonts.json"), "utf8"));

const INK = "#090909";
const PAPER = "#F5F3F0";
const RED = "#FF343F";
const SHADES = [RED, PAPER, "#B31B25", "#8A8580", "#5C1015", "#3D3B39"];

const headers = { "User-Agent": "profile-stats", Accept: "application/vnd.github+json" };
if (process.env.GITHUB_TOKEN) headers.Authorization = `Bearer ${process.env.GITHUB_TOKEN}`;

async function api(path) {
  const res = await fetch(`https://api.github.com${path}`, { headers });
  if (!res.ok) throw new Error(`${path}: ${res.status}`);
  return res.json();
}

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
  return { total: Number(total[1].replace(/,/g, "")), days };
}

function streaks(days) {
  let longest = 0;
  let run = 0;
  for (const d of days) {
    run = d.on ? run + 1 : 0;
    longest = Math.max(longest, run);
  }
  // Today still counts as "in progress" until it ends, so a quiet today doesn't break the streak.
  let i = days.length - 1;
  if (!days[i].on) i--;
  let current = 0;
  while (i >= 0 && days[i].on) {
    current++;
    i--;
  }
  return { current, longest };
}

async function repos() {
  const all = [];
  for (let page = 1; ; page++) {
    const batch = await api(`/users/${USER}/repos?per_page=100&type=owner&page=${page}`);
    all.push(...batch);
    if (batch.length < 100) break;
  }
  const own = all.filter((r) => !r.fork);
  const stars = own.reduce((n, r) => n + r.stargazers_count, 0);
  const counts = {};
  for (const r of own) if (r.language) counts[r.language] = (counts[r.language] ?? 0) + 1;
  const sum = Object.values(counts).reduce((a, b) => a + b, 0);
  const top = Object.entries(counts)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 6)
    .map(([name, n]) => ({ name, share: n / sum }));
  return { count: own.length, stars, top };
}

const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

function text(x, y, s, font, size, { fill = PAPER, anchor = "start", spacing = 0, opacity } = {}) {
  const o = opacity === undefined ? "" : ` fill-opacity="${opacity}"`;
  const ls = spacing ? ` letter-spacing="${spacing}"` : "";
  return `<text x="${x.toFixed(1)}" y="${y}" font-family="zk${font}" font-size="${size}"${ls} fill="${fill}"${o} text-anchor="${anchor}">${esc(s)}</text>`;
}

function draw({ total, current, longest, count, stars, top }) {
  const W = 900;
  const H = 262;
  const ease = "cubic-bezier(.22,1,.36,1)";
  const metrics = [
    ["CONTRIBUTIONS", total.toLocaleString("en-US"), "in the last year"],
    ["CURRENT STREAK", current, current === 1 ? "day" : "days"],
    ["LONGEST STREAK", longest, "days, last 12 months"],
    ["PUBLIC REPOS", count, "my own, no forks"],
    ["STARS", stars, "across them"],
  ];
  const col = (W - 72) / metrics.length;
  const parts = metrics.map(([label, value, sub], i) => {
    const x = 36 + i * col;
    return (
      `<g class="m" style="animation-delay:${(0.1 + i * 0.1).toFixed(2)}s">` +
      text(x, 48, `${String(i + 1).padStart(2, "0")}  ${label}`, "monob", 10, { fill: RED, spacing: 1.6 }) +
      text(x, 98, value, "display", 40) +
      text(x, 122, sub, "mono", 11, { opacity: 0.5 }) +
      "</g>"
    );
  });

  const barY = 162;
  const barW = W - 72;
  let x = 36;
  const segs = top.map((l, i) => {
    const w = l.share * barW;
    const seg = `<rect class="s" style="animation-delay:${(0.5 + i * 0.08).toFixed(2)}s" x="${x.toFixed(1)}" y="${barY}" width="${Math.max(w - 2, 1).toFixed(1)}" height="10" fill="${SHADES[i]}"/>`;
    x += w;
    return seg;
  });
  let lx = 36;
  const legend = top.map((l, i) => {
    const label = `${l.name} ${Math.round(l.share * 100)}%`;
    const item =
      `<rect x="${lx.toFixed(1)}" y="${barY + 32}" width="8" height="8" fill="${SHADES[i]}"/>` +
      text(lx + 14, barY + 40, label, "mono", 11, { opacity: 0.75 });
    lx += 14 + label.length * 11 * 0.6 + 22;
    return item;
  });
  const updated = new Date().toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });

  const face = (k) =>
    `@font-face{font-family:zk${k};src:url(data:font/woff2;base64,${fonts[k]}) format('woff2')}`;
  const css =
    ["display", "mono", "monob"].map(face).join("") +
    `.m{animation:rise .7s ${ease} both}@keyframes rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}` +
    `.s{transform-box:fill-box;transform-origin:left;animation:grow .9s ${ease} both}@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}` +
    "@media (prefers-reduced-motion:reduce){*{animation:none!important}}";

  return (
    `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" ` +
    `aria-label="${esc(`${total} contributions in the last year, ${current} day streak, ${count} public repos, ${stars} stars`)}">` +
    `<defs><radialGradient id="glow" cx="1" cy="1" r=".8"><stop offset="0" stop-color="${RED}" stop-opacity=".22"/>` +
    `<stop offset="1" stop-color="${RED}" stop-opacity="0"/></radialGradient>` +
    `<clipPath id="card"><rect width="${W}" height="${H}" rx="16"/></clipPath>` +
    `<clipPath id="bar"><rect x="36" y="${barY}" width="${barW}" height="10" rx="5"/></clipPath></defs>` +
    `<style>${css}</style>` +
    `<g clip-path="url(#card)"><rect width="${W}" height="${H}" fill="${INK}"/><rect width="${W}" height="${H}" fill="url(#glow)"/></g>` +
    `<rect x=".5" y=".5" width="${W - 1}" height="${H - 1}" rx="16" fill="none" stroke="${PAPER}" stroke-opacity=".09"/>` +
    parts.join("") +
    `<rect x="36" y="${barY}" width="${barW}" height="10" rx="5" fill="${PAPER}" fill-opacity=".06"/>` +
    `<g clip-path="url(#bar)">${segs.join("")}</g>` +
    text(36, barY - 14, "LANGUAGES, BY REPOSITORY", "monob", 10, { spacing: 1.6, opacity: 0.55 }) +
    legend.join("") +
    text(W - 36, H - 22, `UPDATED ${updated.toUpperCase()} · REFRESHED DAILY`, "mono", 9.5, {
      anchor: "end",
      spacing: 1.4,
      opacity: 0.4,
    }) +
    "</svg>"
  );
}

const cal = await calendar();
const { current, longest } = streaks(cal.days);
const r = await repos();
mkdirSync(dirname(out), { recursive: true });
writeFileSync(out, draw({ total: cal.total, current, longest, ...r }));
console.log(`${out}: ${cal.total} contributions, streak ${current}/${longest}, ${r.count} repos, ${r.stars} stars`);
