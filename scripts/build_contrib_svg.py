#!/usr/bin/env python3
"""Build a contributions SVG from a user's public GitHub data.

Usage:
    python3 scripts/build_contrib_svg.py <username> <output.svg>

Every number in the output comes from GitHub: the public contribution
calendar and the language byte counts of the user's own (non-fork) repos.
Set GITHUB_TOKEN to lift the API rate limit (optional).
"""
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.request

# Design tokens: one cool-neutral family plus a single desaturated moonlight accent.
BG = "#0D1117"
INK = "#E6EDF3"
MUTED = "#7D8590"
HAIRLINE = "#21262D"
EMPTY = "#161B22"
ACCENT = "#A5B8CC"
MOON = "#DCE3EA"
LANG_COLORS = [ACCENT, "#6E7681", "#484F58", "#30363D"]
LEVEL_OPACITY = {1: 0.28, 2: 0.5, 3: 0.75, 4: 1.0}

SANS = "Geist, Satoshi, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"
MONO = "'Geist Mono', 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"


def get(url):
    headers = {"User-Agent": "contrib-svg-builder"}
    token = os.environ.get("GITHUB_TOKEN")
    if token and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
        return r.read().decode("utf-8")


def fetch_calendar(user):
    """Return [(date, count, level)] from the public contribution calendar."""
    page = get(f"https://github.com/users/{user}/contributions")
    cells = {}
    for tag in re.findall(r"<td\b[^>]*ContributionCalendar-day[^>]*>", page):
        date = re.search(r'data-date="([\d-]+)"', tag)
        cid = re.search(r'\bid="([^"]+)"', tag)
        level = re.search(r'data-level="(\d)"', tag)
        if date and cid:
            cells[cid.group(1)] = (date.group(1), int(level.group(1)) if level else 0)
    days = []
    for target, text in re.findall(r'<tool-tip\b[^>]*\bfor="([^"]+)"[^>]*>([^<]*)</tool-tip>', page):
        if target in cells:
            date, level = cells[target]
            m = re.match(r"\s*(\d+) contributions?", text)
            days.append((dt.date.fromisoformat(date), int(m.group(1)) if m else 0, level))
    if not days:
        sys.exit("Could not read the contribution calendar.")
    return sorted(days)


def fetch_languages(user):
    repos = json.loads(get(f"https://api.github.com/users/{user}/repos?per_page=100&type=owner"))
    totals = {}
    for repo in repos:
        if repo.get("fork"):
            continue
        for name, size in json.loads(get(repo["languages_url"])).items():
            totals[name] = totals.get(name, 0) + size
    return sorted(totals.items(), key=lambda kv: -kv[1])


def streaks(counts):
    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    tail = counts[:-1] if counts and counts[-1] == 0 else counts  # today may be still open
    current = 0
    for c in reversed(tail):
        if not c:
            break
        current += 1
    return longest, current


def smooth_path(points, floor):
    """Catmull-Rom through points as cubic Beziers, never dipping below the floor."""
    d = f"M{points[0][0]:.1f},{points[0][1]:.1f}"
    for i in range(len(points) - 1):
        p0 = points[max(i - 1, 0)]
        p1, p2 = points[i], points[i + 1]
        p3 = points[min(i + 2, len(points) - 1)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, min(floor, p1[1] + (p2[1] - p0[1]) / 6))
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, min(floor, p2[1] - (p3[1] - p1[1]) / 6))
        d += f" C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    return d


def short(d):
    return f"{d:%b} {d.day}"


def build(user, days, langs):
    esc = html.escape
    counts = [c for _, c, _ in days]
    total = sum(counts)
    longest, current = streaks(counts)

    by_weekday = [0] * 7
    for d, c, _ in days:
        by_weekday[d.weekday()] += c
    busiest_day = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][
        by_weekday.index(max(by_weekday))
    ] if total else "-"

    start = days[0][0] - dt.timedelta(days=(days[0][0].weekday() + 1) % 7)  # Sunday-first weeks
    nweeks = (days[-1][0] - start).days // 7 + 1
    weekly = [0] * nweeks
    for d, c, _ in days:
        weekly[(d - start).days // 7] += c

    W, H = 900, 316
    gx, cell, pitch = 32, 9, 11
    grid_w = nweeks * pitch - (pitch - cell)
    left_end = gx + grid_w
    rx = 677
    r_end = W - 32

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t d">',
        f'<title id="t">{esc(user)} contributions</title>',
        f'<desc id="d">{total} contributions between {short(days[0][0])}, {days[0][0].year} and '
        f'{short(days[-1][0])}, {days[-1][0].year}. Longest streak {longest} days.</desc>',
        "<style>",
        f"text{{font-family:{SANS};fill:{MUTED};font-size:12px}}",
        f".ink{{fill:{INK}}} .mono{{font-family:{MONO}}} .sm{{font-size:11px}}",
        ".h{font-size:14px;font-weight:600} .num{font-size:40px;font-weight:500;letter-spacing:-1px}",
        ".today{animation:breathe 3.2s ease-in-out infinite}",
        "@keyframes breathe{0%,100%{opacity:1}50%{opacity:.35}}",
        "@media (prefers-reduced-motion:reduce){.today{animation:none}}",
        "</style>",
        f'<rect width="{W}" height="{H}" rx="12" fill="{BG}"/>',
        # Left column header
        f'<text x="{gx}" y="44" class="ink h">Contributions</text>',
        f'<text x="{left_end}" y="44" text-anchor="end">{short(days[0][0])}, {days[0][0].year} to '
        f'{short(days[-1][0])}, {days[-1][0].year}</text>',
    ]

    # Weekly ridge: the horizon the moon rises over.
    base, ridge_h = 158, 72
    peak = max(weekly) or 1
    pts = [(gx + i * pitch + cell / 2, base - (w / peak) * ridge_h) for i, w in enumerate(weekly)]
    line = smooth_path(pts, base)
    out.append(f'<path d="{line} L{pts[-1][0]:.1f},{base} L{pts[0][0]:.1f},{base} Z" fill="{ACCENT}" fill-opacity="0.08"/>')
    out.append(f'<path d="{line}" fill="none" stroke="{ACCENT}" stroke-width="1.25" stroke-linejoin="round"/>')
    out.append(f'<line x1="{gx}" y1="{base}" x2="{left_end}" y2="{base}" stroke="{HAIRLINE}"/>')
    if max(weekly):
        i = weekly.index(max(weekly))
        mx, my = pts[i][0], pts[i][1] - 13
        out.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="5.5" fill="{MOON}"/>')
        label = f"{weekly[i]} in the week of {short(start + dt.timedelta(weeks=i))}"
        if mx > gx + grid_w / 2:
            out.append(f'<text x="{mx - 12:.1f}" y="{my + 4:.1f}" text-anchor="end">{label}</text>')
        else:
            out.append(f'<text x="{mx + 12:.1f}" y="{my + 4:.1f}">{label}</text>')

    # Month labels and day grid.
    gy = 182
    seen = set()
    for d, _, _ in days:
        if d.day <= 7 and (d.year, d.month) not in seen and (d - start).days // 7 < nweeks - 1:
            seen.add((d.year, d.month))
            x = gx + ((d - start).days // 7) * pitch
            out.append(f'<text x="{x}" y="175" class="sm">{d:%b}</text>')
    last = days[-1][0]
    for d, c, level in days:
        x = gx + ((d - start).days // 7) * pitch
        y = gy + ((d.weekday() + 1) % 7) * pitch
        cls = ' class="today"' if d == last else ""
        if level:
            out.append(f'<rect{cls} x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2" fill="{ACCENT}" fill-opacity="{LEVEL_OPACITY[level]}"/>')
        elif d == last:
            out.append(f'<rect{cls} x="{x + .5}" y="{y + .5}" width="{cell - 1}" height="{cell - 1}" rx="2" fill="{EMPTY}" stroke="{ACCENT}"/>')
        else:
            out.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2" fill="{EMPTY}"/>')

    # Legend under the grid, right-aligned to it.
    ly = 278
    lx = left_end - 5 * pitch - 30
    out.append(f'<text x="{lx - 6}" y="{ly}" text-anchor="end" class="sm">Less</text>')
    for k in range(5):
        fill = f'fill="{EMPTY}"' if k == 0 else f'fill="{ACCENT}" fill-opacity="{LEVEL_OPACITY[k]}"'
        out.append(f'<rect x="{lx + k * pitch}" y="{ly - 9}" width="{cell}" height="{cell}" rx="2" {fill}/>')
    out.append(f'<text x="{lx + 5 * pitch + 4}" y="{ly}" class="sm">More</text>')

    # Right column, split from the grid by a hairline.
    out.append(f'<line x1="645" y1="32" x2="645" y2="{H - 32}" stroke="{HAIRLINE}"/>')
    out.append(f'<text x="{rx}" y="78" class="ink mono num">{total}</text>')
    out.append(f'<text x="{rx}" y="100">contributions in the last year</text>')
    out.append(f'<line x1="{rx}" y1="118" x2="{r_end}" y2="118" stroke="{HAIRLINE}"/>')
    facts = [
        ("Longest streak", f"{longest} day{'s' if longest != 1 else ''}"),
        ("Current streak", f"{current} day{'s' if current != 1 else ''}"),
        ("Most active day", busiest_day),
    ]
    for n, (label, value) in enumerate(facts):
        y = 142 + n * 22
        out.append(f'<text x="{rx}" y="{y}">{label}</text>')
        out.append(f'<text x="{r_end}" y="{y}" text-anchor="end" class="ink mono">{esc(value)}</text>')
    out.append(f'<line x1="{rx}" y1="206" x2="{r_end}" y2="206" stroke="{HAIRLINE}"/>')

    out.append(f'<text x="{rx}" y="228">Languages by code size</text>')
    size = sum(v for _, v in langs) or 1
    top = langs[:3]
    other = size - sum(v for _, v in top)
    segments = top + ([("Other", other)] if other > 0 else [])
    bar_w = r_end - rx
    out.append(f'<clipPath id="bar"><rect x="{rx}" y="238" width="{bar_w}" height="6" rx="3"/></clipPath>')
    out.append('<g clip-path="url(#bar)">')
    x = rx
    for k, (_, v) in enumerate(segments):
        w = bar_w * v / size
        out.append(f'<rect x="{x:.2f}" y="238" width="{w + .5:.2f}" height="6" fill="{LANG_COLORS[k]}"/>')
        x += w
    out.append("</g>")
    for k, (name, v) in enumerate(top):
        y = 266 + k * 17
        out.append(f'<rect x="{rx}" y="{y - 7}" width="7" height="7" rx="1.5" fill="{LANG_COLORS[k]}"/>')
        out.append(f'<text x="{rx + 14}" y="{y}" class="ink">{esc(name)}</text>')
        out.append(f'<text x="{r_end}" y="{y}" text-anchor="end" class="mono">{100 * v / size:.1f}%</text>')

    out.append("</svg>")
    return "\n".join(out) + "\n"


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    user, path = sys.argv[1], sys.argv[2]
    svg = build(user, fetch_calendar(user), fetch_languages(user))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(svg)
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
