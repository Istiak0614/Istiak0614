#!/usr/bin/env python3
"""Build the animated 'Solar System' SVGs for the GitHub profile README.

Runs with no third-party packages. With GITHUB_TOKEN set (as in the GitHub
Action) it pulls live data; otherwise it falls back to scripts/seed.json.

    python scripts/generate.py
"""
import base64
import datetime as dt
import json
import math
import os
import random
import re
import urllib.request
from html import escape
from pathlib import Path

# --------------------------------------------------------------------------
# Config: edit these to change what the profile shows
# --------------------------------------------------------------------------
USERNAME = os.environ.get("GH_USER", "Istiak0614")

ROLES = [
    "CSE Student  ·  AI/ML Enthusiast",
    "Full-Stack Developer  ·  Next.js · TypeScript · Node.js",
    "Computer Vision  ·  Python · YOLOv8 · OpenCV",
    "Aspiring Software Engineer  ·  building practical things",
]
INITIALS = "IH"  # shown on the sun until the avatar is fetched by the workflow
FOCUS = "Currently orbiting: computer vision & YOLO detection · deep learning · IoT (ESP32) · full-stack TypeScript"

# Repos shown as "moons" (in this order). Missing ones are skipped.
MOONS = [
    "fixmate-client",
    "fixmate-server",
    "studiospace-client",
    "studiospace-server",
    "fruits-detection-esp32-yolov8",
    "school-management-system",
]

TECH_ROWS = [
    ("LANGUAGES", ["python", "cplusplus", "javascript", "typescript", "html5", "css"]),
    ("WEB · FULL-STACK", ["nextdotjs", "react", "nodedotjs", "express", "tailwindcss", "shadcnui", "betterauth"]),
    ("AI · IOT · DATA", ["opencv", "ultralytics", "espressif", "mongodb", "mysql"]),
    ("TOOLS · CLOUD", ["git", "github", "linux", "vercel", "stripe", "odoo"]),
]
TECH_LABELS = {"ultralytics": "YOLOv8", "espressif": "ESP32", "cplusplus": "C++", "html5": "HTML",
               "nodedotjs": "Node.js", "nextdotjs": "Next.js", "tailwindcss": "Tailwind",
               "betterauth": "BetterAuth"}

LANG_ICON = {"TypeScript": "typescript", "Python": "python", "JavaScript": "javascript", "HTML": "html5",
             "CSS": "css", "C++": "cplusplus", "C": "c", "Java": "java", "Shell": "gnubash",
             "Jupyter Notebook": "jupyter"}
LANG_COLOR = {"TypeScript": "#3178c6", "Python": "#3776ab", "JavaScript": "#f1e05a", "HTML": "#e34c26",
              "CSS": "#8a5cf5", "C++": "#f34b7d", "C": "#9aa3ad", "Java": "#b07219", "Shell": "#89e051",
              "Jupyter Notebook": "#da5b0b"}

# Palette
BG0, BG1 = "#04060d", "#0a0f1f"
PANEL, BORDER = "#0b1124", "#1d2747"
TEXT, MUTED = "#e6edf3", "#8b96a8"
GOLD, ORANGE, CYAN, VIOLET = "#ffc857", "#ff9f1c", "#4cc9f0", "#9d7cf4"
SANS = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"
MONO = "'JetBrains Mono', 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace"

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ICONS = json.loads((ROOT / "scripts" / "icons.json").read_text())


# --------------------------------------------------------------------------
# Data
# --------------------------------------------------------------------------
LOG = []


def log(msg):
    """Print and remember a line for assets/sync-log.txt (never contains tokens)."""
    print(msg)
    LOG.append(msg)


BROWSER_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0 Safari/537.36")


def _get(url, token=None, data=None, accept="application/vnd.github+json", ua="profile-solar-system", extra=None):
    headers = {"Accept": accept, "User-Agent": ua}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if extra:
        headers.update(extra)
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def _err(e):
    """Short error text, including the API's message when there is one."""
    body = ""
    if hasattr(e, "read"):
        try:
            body = e.read().decode(errors="replace")[:160].replace("\n", " ")
        except Exception:
            pass
    return f"{type(e).__name__}: {e} {body}".strip()


def api_json(path, token, what):
    """GitHub REST call: with the token first, then anonymously (public data needs no token)."""
    url = path if path.startswith("http") else f"https://api.github.com{path}"
    for tok, how in ((token, "token"), (None, "anonymous")):
        if how == "token" and not tok:
            continue
        try:
            out = json.loads(_get(url, tok))
            log(f"ok    {what} ({how})")
            return out
        except Exception as e:
            log(f"fail  {what} ({how}): {_err(e)}")
    return None


def contributions_graphql(token):
    if not token:
        raise RuntimeError("no token")
    q = """query($u:String!){user(login:$u){contributionsCollection{contributionCalendar{
          totalContributions weeks{contributionDays{date contributionCount}}}}}}"""
    gql = json.loads(_get("https://api.github.com/graphql", token,
                          json.dumps({"query": q, "variables": {"u": USERNAME}}).encode()))
    if gql.get("errors"):
        raise RuntimeError(str(gql["errors"])[:200])
    return [d for w in gql["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
            for d in w["contributionDays"]]


def contributions_calendar_page(_token):
    html = _get(f"https://github.com/users/{USERNAME}/contributions", accept="text/html", ua=BROWSER_UA,
                extra={"X-Requested-With": "XMLHttpRequest"}).decode(errors="replace")
    tips = {}
    for m in re.finditer(r'<tool-tip[^>]*\bfor="([^"]+)"[^>]*>([^<]*)</tool-tip>', html):
        n = re.match(r"\s*(\d+)", m.group(2))
        tips[m.group(1)] = int(n.group(1)) if n else 0
    days = []
    for m in re.finditer(r"<td\b[^>]*>", html):
        tag = m.group(0)
        date = re.search(r'data-date="(\d{4}-\d\d-\d\d)"', tag)
        if not date:
            continue
        cid = re.search(r'\bid="([^"]+)"', tag)
        lvl = re.search(r'data-level="(\d)"', tag)
        count = tips.get(cid.group(1)) if cid else None
        if count is None:
            count = int(lvl.group(1)) if lvl else 0
        days.append({"date": date.group(1), "contributionCount": count})
    if not days:
        raise RuntimeError(f"no calendar cells found in {len(html)} bytes of HTML")
    return sorted(days, key=lambda x: x["date"])


def contributions_events(token):
    """Last resort: rebuild ~90 days from public events (pushes, PRs, issues, new repos)."""
    per_day = {}
    for page in (1, 2, 3):
        events = api_json(f"/users/{USERNAME}/events/public?per_page=100&page={page}", token, f"events page {page}")
        if not events:
            break
        for ev in events:
            day = ev["created_at"][:10]
            n = 0
            if ev["type"] == "PushEvent":
                n = ev["payload"].get("distinct_size") or ev["payload"].get("size") or 1
            elif ev["type"] in ("PullRequestEvent", "IssuesEvent") and ev["payload"].get("action") == "opened":
                n = 1
            elif ev["type"] == "CreateEvent" and ev["payload"].get("ref_type") == "repository":
                n = 1
            per_day[day] = per_day.get(day, 0) + n
    if not per_day:
        raise RuntimeError("no public events")
    today = dt.date.today()
    return [{"date": str(today - dt.timedelta(days=i)), "contributionCount": per_day.get(str(today - dt.timedelta(days=i)), 0)}
            for i in range(364, -1, -1)]


def fetch_contributions(token):
    for name, fn in (("GraphQL", contributions_graphql), ("calendar page", contributions_calendar_page),
                     ("public events", contributions_events)):
        try:
            days = fn(token)
            log(f"ok    contributions via {name}: {len(days)} days, {sum(x['contributionCount'] for x in days)} total")
            return days
        except Exception as e:
            log(f"fail  contributions via {name}: {_err(e)}")
    return None


def search_count(kind, q, token):
    out = api_json(f"/search/{kind}?q={q}&per_page=1", token, f"search {kind} {q}")
    return out["total_count"] if out and "total_count" in out else None


def get_avatar():
    """Profile photo as a data URI. A file at assets/avatar.(png|jpg|jpeg|webp) wins over GitHub's avatar."""
    raw = None
    for ext in ("png", "jpg", "jpeg", "webp"):
        f = ASSETS / f"avatar.{ext}"
        if f.exists():
            raw = f.read_bytes()
            log(f"ok    avatar from assets/{f.name}")
            break
    else:
        for url in (f"https://avatars.githubusercontent.com/{USERNAME}?s=200",
                    f"https://github.com/{USERNAME}.png?size=200"):
            try:
                raw = _get(url, accept="image/*", ua=BROWSER_UA)
                log(f"ok    avatar {url} ({len(raw)} bytes)")
                break
            except Exception as e:
                log(f"fail  avatar {url}: {_err(e)}")
        if not raw:
            return None
    if raw[:3] == b"\xff\xd8\xff":
        mime = "image/jpeg"
    elif raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        mime = "image/webp"
    elif raw[:6] in (b"GIF87a", b"GIF89a"):
        mime = "image/gif"
    else:
        mime = "image/png"
    return f"data:{mime};base64,{base64.b64encode(raw).decode()}"


def load_data():
    """Each source is fetched on its own, so one failure never wipes out the rest."""
    d = json.loads((ROOT / "scripts" / "seed.json").read_text())
    token = os.environ.get("PROFILE_TOKEN") or os.environ.get("GITHUB_TOKEN") or None
    log(f"token: {'PROFILE_TOKEN' if os.environ.get('PROFILE_TOKEN') else 'GITHUB_TOKEN' if token else 'none'}")

    user = api_json(f"/users/{USERNAME}", token, "user profile")
    if user:
        d.update(name=user.get("name") or d["name"], location=user.get("location") or d["location"],
                 followers=user["followers"], public_repos=user["public_repos"])

    raw = api_json(f"/users/{USERNAME}/repos?per_page=100&sort=pushed", token, "repo list")
    if raw:
        repos, lang_bytes = [], {}
        for r in raw:
            if r["fork"]:
                continue
            repos.append({"name": r["name"], "description": r["description"] or "", "language": r["language"],
                          "stars": r["stargazers_count"], "forks": r["forks_count"], "pushed_at": r["pushed_at"]})
            if r["name"] == USERNAME:
                continue
            langs = api_json(r["languages_url"], token, f"languages {r['name']}") or {}
            for lang, n in langs.items():
                lang_bytes[lang] = lang_bytes.get(lang, 0) + n
        d["repos"] = repos
        if lang_bytes:
            total = sum(lang_bytes.values())
            d["languages"] = {k: round(v * 100 / total, 1) for k, v in sorted(lang_bytes.items(), key=lambda x: -x[1])}

    d["contributions"] = fetch_contributions(token)
    d["stats"] = {"stars": sum(r["stars"] for r in d["repos"]),
                  "commits": search_count("commits", f"author:{USERNAME}", token),
                  "prs": search_count("issues", f"author:{USERNAME}+type:pr", token),
                  "issues": search_count("issues", f"author:{USERNAME}+type:issue", token),
                  "repos": d["public_repos"], "followers": d["followers"]}
    return d, None


# --------------------------------------------------------------------------
# SVG helpers
# --------------------------------------------------------------------------
def icon_color(slug):
    h = ICONS[slug]["hex"]
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    if lum < 0.22:
        return TEXT
    if lum < 0.36:  # lift dark brand colours so they read on the night sky
        r, g, b = (c + (1 - c) * 0.45 for c in (r, g, b))
        return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))
    return "#" + h


def icon(slug, x, y, size, color=None):
    if slug not in ICONS:
        return f'<circle cx="{x + size / 2}" cy="{y + size / 2}" r="{size / 2.6}" fill="{color or MUTED}"/>'
    return (f'<svg x="{x}" y="{y}" width="{size}" height="{size}" viewBox="0 0 24 24">'
            f'<path d="{ICONS[slug]["path"]}" fill="{color or icon_color(slug)}"/></svg>')


def stars(w, h, n, seed):
    rnd = random.Random(seed)
    out = []
    for _ in range(n):
        x, y = rnd.uniform(0, w), rnd.uniform(0, h)
        r = rnd.choice([0.5, 0.6, 0.8, 1.0, 1.3])
        dur = rnd.uniform(2.5, 6.5)
        lo = rnd.uniform(0.15, 0.45)
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="#fff" opacity="{lo:.2f}">'
                   f'<animate attributeName="opacity" values="{lo:.2f};1;{lo:.2f}" dur="{dur:.1f}s" '
                   f'begin="{rnd.uniform(0, 4):.1f}s" repeatCount="indefinite"/></circle>')
    return "".join(out)


def frame(w, h, body, seed, n_stars=60, title=""):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(title)}">
<title>{escape(title)}</title>
<defs>
  <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{BG1}"/><stop offset="1" stop-color="{BG0}"/></linearGradient>
  <radialGradient id="neb" cx=".8" cy=".1" r=".7"><stop offset="0" stop-color="{VIOLET}" stop-opacity=".16"/><stop offset="1" stop-color="{VIOLET}" stop-opacity="0"/></radialGradient>
  <radialGradient id="neb2" cx=".1" cy=".95" r=".6"><stop offset="0" stop-color="{CYAN}" stop-opacity=".10"/><stop offset="1" stop-color="{CYAN}" stop-opacity="0"/></radialGradient>
</defs>
<rect width="{w}" height="{h}" rx="14" fill="url(#bg)"/>
<rect width="{w}" height="{h}" rx="14" fill="url(#neb)"/>
<rect width="{w}" height="{h}" rx="14" fill="url(#neb2)"/>
{stars(w, h, n_stars, seed)}
{body}
<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="14" fill="none" stroke="{BORDER}"/>
</svg>'''


def label(x, y, text, color=GOLD, size=11, anchor="start"):
    return (f'<text x="{x}" y="{y}" font-family="{MONO}" font-size="{size}" letter-spacing="2.5" '
            f'fill="{color}" text-anchor="{anchor}" font-weight="700">{escape(text)}</text>')


def wrap(text, max_chars, max_lines):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > max_chars:
            lines.append(cur)
            cur = w
            if len(lines) == max_lines:
                break
        else:
            cur = f"{cur} {w}".strip()
    else:
        if cur:
            lines.append(cur)
        return lines
    lines[-1] = lines[-1].rstrip(".,;") + "…"
    return lines[:max_lines]


def fade_in(delay, dur=0.8):
    return (f'<animate attributeName="opacity" from="0" to="1" begin="{delay:.2f}s" dur="{dur}s" fill="freeze"/>')


def sun_core(cx, cy, r, avatar, initials):
    """The sun: glow, rotating corona and either the avatar or initials."""
    if avatar:
        face = (f'<clipPath id="sunclip"><circle cx="{cx}" cy="{cy}" r="{r}"/></clipPath>'
                f'<image href="{avatar}" xlink:href="{avatar}" x="{cx - r}" y="{cy - r}" width="{2 * r}" '
                f'height="{2 * r}" clip-path="url(#sunclip)" preserveAspectRatio="xMidYMid slice"/>')
    else:
        face = (f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="url(#sunfill)"/>'
                f'<text x="{cx}" y="{cy + r * 0.28}" text-anchor="middle" font-family="{SANS}" '
                f'font-size="{r * 0.8:.0f}" font-weight="800" fill="#3a1d00">{initials}</text>')
    return f'''
<defs>
  <radialGradient id="sunglow"><stop offset="0" stop-color="{GOLD}" stop-opacity=".55"/><stop offset=".5" stop-color="{ORANGE}" stop-opacity=".15"/><stop offset="1" stop-color="{ORANGE}" stop-opacity="0"/></radialGradient>
  <radialGradient id="sunfill" cx=".4" cy=".35"><stop offset="0" stop-color="#fff2c4"/><stop offset=".55" stop-color="{GOLD}"/><stop offset="1" stop-color="{ORANGE}"/></radialGradient>
</defs>
<circle cx="{cx}" cy="{cy}" r="{r * 2.4}" fill="url(#sunglow)">
  <animate attributeName="r" values="{r * 2.2};{r * 2.7};{r * 2.2}" dur="5s" repeatCount="indefinite"/>
</circle>
<g>
  <animateTransform attributeName="transform" type="rotate" from="0 {cx} {cy}" to="360 {cx} {cy}" dur="24s" repeatCount="indefinite"/>
  <circle cx="{cx}" cy="{cy}" r="{r + 9}" fill="none" stroke="{GOLD}" stroke-width="1.6" stroke-dasharray="3 7" opacity=".8"/>
</g>
<g>
  <animateTransform attributeName="transform" type="rotate" from="360 {cx} {cy}" to="0 {cx} {cy}" dur="40s" repeatCount="indefinite"/>
  <circle cx="{cx}" cy="{cy}" r="{r + 16}" fill="none" stroke="{ORANGE}" stroke-width="1" stroke-dasharray="1 10" opacity=".7"/>
</g>
<circle cx="{cx}" cy="{cy}" r="{r + 3}" fill="{GOLD}"/>
{face}'''


# --------------------------------------------------------------------------
# 1. Hero: animated solar system
# --------------------------------------------------------------------------
def hero(d, avatar):
    W, H = 900, 400
    cx, cy, tilt = W / 2, 200, 0.44
    langs = list(d["languages"].items())[:6]
    body = [label(28, 36, f"SOLAR SYSTEM · @{USERNAME.upper()}", MUTED, 11)]

    radii = [150, 194, 238, 282, 326, 370][:len(langs)]
    for i, ((lang, pct), r) in enumerate(zip(langs, radii)):
        phase = (i * 137) % 360
        dur = 22 + i * 9
        size = 12 + 16 * math.sqrt(pct / 100)
        col = LANG_COLOR.get(lang, CYAN)
        slug = LANG_ICON.get(lang)
        planet = (f'<circle r="{size + 6}" fill="{col}" opacity=".18"/>'
                  f'<circle r="{size}" fill="{BG1}" stroke="{col}" stroke-width="2"/>'
                  + (icon(slug, -size * 0.6, -size * 0.6, size * 1.2, col if slug != "javascript" else None) if slug else "")
                  + f'<text y="{size + 16}" text-anchor="middle" font-family="{MONO}" font-size="11" fill="{TEXT}">'
                    f'{escape(lang)} <tspan fill="{MUTED}">{pct:g}%</tspan></text>')
        body.append(f'''
<g transform="translate({cx} {cy}) scale(1 {tilt})">
  <circle r="{r}" fill="none" stroke="#2a3760" stroke-width="1" stroke-dasharray="2 5" vector-effect="non-scaling-stroke"/>
  <g><animateTransform attributeName="transform" type="rotate" from="{phase}" to="{phase + 360}" dur="{dur}s" repeatCount="indefinite"/>
    <g transform="translate({r} 0)">
      <g><animateTransform attributeName="transform" type="rotate" from="{-phase}" to="{-phase - 360}" dur="{dur}s" repeatCount="indefinite"/>
        <g transform="scale(1 {1 / tilt:.4f})">{planet}</g>
      </g>
    </g>
  </g>
</g>''')

    # moons: most recently pushed repos, on their own faint orbits
    recent = [r for r in d["repos"] if r["name"] != USERNAME][:3]
    for j, repo in enumerate(recent):
        r = [172, 260, 345][j]
        phase = 40 + j * 120
        dur = 70 + j * 25
        moon = (f'<circle r="5" fill="#cfd8e6"/><circle r="5" fill="none" stroke="#fff" stroke-opacity=".35" stroke-width="4"/>'
                f'<line x1="6" y1="0" x2="20" y2="0" stroke="{MUTED}" stroke-width=".8"/>'
                f'<text x="24" y="4" font-family="{MONO}" font-size="10.5" fill="{MUTED}">{escape(repo["name"])}</text>')
        body.append(f'''
<g transform="translate({cx} {cy}) scale(1 {tilt})">
  <g><animateTransform attributeName="transform" type="rotate" from="{phase}" to="{phase - 360}" dur="{dur}s" repeatCount="indefinite"/>
    <g transform="translate({r} 0)">
      <g><animateTransform attributeName="transform" type="rotate" from="{-phase}" to="{-phase + 360}" dur="{dur}s" repeatCount="indefinite"/>
        <g transform="scale(1 {1 / tilt:.4f})">{moon}</g>
      </g>
    </g>
  </g>
</g>''')

    initials = INITIALS
    body.append(sun_core(cx, cy, 38, avatar, initials))

    # comets = recent pushes
    comets = []
    for k, (y0, delay) in enumerate([(40, 1), (120, 6), (10, 11)]):
        comets.append(f'''
<g opacity="0">
  <animate attributeName="opacity" values="0;1;1;0;0" keyTimes="0;.05;.22;.3;1" dur="15s" begin="{delay}s" repeatCount="indefinite"/>
  <animateTransform attributeName="transform" type="translate" values="-160 {y0};{W + 60} {y0 + 210};{W + 60} {y0 + 210}" keyTimes="0;.3;1" dur="15s" begin="{delay}s" repeatCount="indefinite"/>
  <line x1="0" y1="0" x2="-120" y2="-23" stroke="url(#comet)" stroke-width="2" stroke-linecap="round"/>
  <circle r="2.6" fill="#fff"/>
</g>''')
    body.insert(0, f'<defs><linearGradient id="comet" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff"/>'
                   f'<stop offset="1" stop-color="{CYAN}" stop-opacity="0"/></linearGradient></defs>' + "".join(comets))

    body.append(f'<text x="28" y="{H - 20}" font-family="{MONO}" font-size="10.5" fill="#56627a">github.com/{USERNAME}</text>')
    body.append(f'<text x="{W - 28}" y="{H - 20}" text-anchor="end" font-family="{MONO}" font-size="10.5" fill="#56627a">'
                f'sun = me · planets = languages · moons = repos · comets = recent pushes</text>')
    return frame(W, H, "".join(body), 7, 110, f"Solar system of {USERNAME}")


# --------------------------------------------------------------------------
# 2. About card ("The Sun") with typing roles
# --------------------------------------------------------------------------
def about(d, avatar):
    W, H = 900, 250
    body = [label(36, 46, "THE SUN · ABOUT ME")]
    body.append(f'<text x="36" y="90" font-family="{SANS}" font-size="32" font-weight="800" fill="{TEXT}">{escape(d["name"])}'
                f'{fade_in(0.1)}</text>')

    # typing lines: each role gets a 4.5s slot in a looping cycle
    slot, n = 4.5, len(ROLES)
    cycle = slot * n
    for i, role in enumerate(ROLES):
        w = len(role) * 8.45 + 4
        t_in, t_hold, t_out = 1.6 / cycle, 3.6 / cycle, 4.2 / cycle
        kt = f"0;{t_in:.4f};{t_hold:.4f};{t_out:.4f};1"
        body.append(f'''
<clipPath id="type{i}"><rect x="36" y="104" height="30" width="0">
  <animate attributeName="width" values="0;{w:.0f};{w:.0f};0;0" keyTimes="{kt}" dur="{cycle}s" begin="{i * slot}s" repeatCount="indefinite"/>
</rect></clipPath>
<text x="36" y="125" font-family="{MONO}" font-size="14" fill="{CYAN}" clip-path="url(#type{i})">{escape(role)}</text>
<rect x="36" y="110" width="8" height="19" fill="{GOLD}" opacity="0">
  <animate attributeName="x" values="36;{36 + w:.0f};{36 + w:.0f};36;36" keyTimes="{kt}" dur="{cycle}s" begin="{i * slot}s" repeatCount="indefinite"/>
  <animate attributeName="opacity" values="0;1;1;0;0" keyTimes="0;.001;{t_out:.4f};{t_out + .001:.4f};1" dur="{cycle}s" begin="{i * slot}s" repeatCount="indefinite"/>
</rect>''')

    pin = ("M12 2C8.1 2 5 5.1 5 9c0 5.2 7 13 7 13s7-7.8 7-13c0-3.9-3.1-7-7-7zm0 9.5A2.5 2.5 0 1 1 12 6.5a2.5 2.5 0 0 1 0 5z")
    body.append(f'<svg x="36" y="148" width="15" height="15" viewBox="0 0 24 24"><path d="{pin}" fill="{ORANGE}"/></svg>')
    body.append(f'<text x="58" y="160" font-family="{MONO}" font-size="12.5" fill="{MUTED}">{escape(d["location"])}  ·  '
                f'{d["followers"]} follower{"s" if d["followers"] != 1 else ""}  ·  {d["public_repos"]} repositories</text>')
    lines = wrap(FOCUS, 82, 2)
    for k, ln in enumerate(lines):
        body.append(f'<text x="36" y="{192 + k * 20}" font-family="{SANS}" font-size="13.5" fill="{TEXT}" opacity="0">'
                    f'{escape(ln)}{fade_in(0.6 + k * 0.3)}</text>')

    initials = INITIALS
    body.append(sun_core(W - 130, H / 2, 62, avatar, initials).replace('id="sun', 'id="asun').replace("#sun", "#asun"))
    return frame(W, H, "".join(body), 11, 55, f"About {d['name']}")


# --------------------------------------------------------------------------
# 3. Tech stack: icons as little planets with orbiting moons
# --------------------------------------------------------------------------
def tech(d):
    W = 900
    row_h, top = 104, 64
    H = top + row_h * len(TECH_ROWS) + 12
    body = [label(36, 40, "STAR MAP · TECH STACK")]
    k = 0
    for ri, (name, slugs) in enumerate(TECH_ROWS):
        y = top + ri * row_h + 38
        body.append(label(36, y + 4, name, MUTED, 10))
        x0, x1 = 228, W - 72
        step = (x1 - x0) / max(len(slugs) - 1, 1) if len(slugs) > 1 else 0
        step = min(step, 112)
        # orbit line + travelling light pulse
        body.append(f'<line x1="{x0 - 30}" y1="{y}" x2="{x1 + 20}" y2="{y}" stroke="#223057" stroke-dasharray="2 6"/>')
        body.append(f'<circle cy="{y}" r="2.2" fill="{CYAN}"><animate attributeName="cx" values="{x0 - 30};{x1 + 20}" '
                    f'dur="{6 + ri}s" begin="{ri * 0.7}s" repeatCount="indefinite"/>'
                    f'<animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.1;.9;1" dur="{6 + ri}s" begin="{ri * 0.7}s" repeatCount="indefinite"/></circle>')
        for j, slug in enumerate(slugs):
            x = x0 + j * step
            col = icon_color(slug)
            name_txt = TECH_LABELS.get(slug, ICONS.get(slug, {}).get("title", slug))
            bob = 3 + (k % 3)
            dur_m = 4 + (k % 4) * 1.3
            body.append(f'''
<g opacity="0">{fade_in(0.15 + k * 0.06, 0.6)}
 <g><animateTransform attributeName="transform" type="translate" values="0 0;0 -{bob};0 0" dur="{3.2 + (k % 5) * 0.4:.1f}s" begin="{(k % 7) * 0.3:.1f}s" repeatCount="indefinite"/>
  <circle cx="{x}" cy="{y}" r="27" fill="{col}" opacity=".10">
    <animate attributeName="opacity" values=".06;.22;.06" dur="{3 + (k % 4)}s" repeatCount="indefinite"/>
  </circle>
  <circle cx="{x}" cy="{y}" r="22" fill="{PANEL}" stroke="{col}" stroke-opacity=".55" stroke-width="1.4"/>
  {icon(slug, x - 12, y - 12, 24)}
  <g><animateTransform attributeName="transform" type="rotate" from="{k * 47} {x} {y}" to="{k * 47 + 360} {x} {y}" dur="{dur_m:.1f}s" repeatCount="indefinite"/>
    <circle cx="{x + 28}" cy="{y}" r="2.4" fill="{col}"/>
  </g>
  <text x="{x}" y="{y + 42}" text-anchor="middle" font-family="{MONO}" font-size="10.5" fill="{MUTED}">{escape(name_txt)}</text>
 </g>
</g>''')
            k += 1
    return frame(W, H, "".join(body), 23, 70, "Tech stack")


# --------------------------------------------------------------------------
# 4. Moon (repo) cards
# --------------------------------------------------------------------------
def moon_card(repo, idx):
    W, H = 440, 150
    lang = repo["language"] or "—"
    col = LANG_COLOR.get(lang, MUTED)
    body = [label(24, 32, f"MOON {idx:02d}", GOLD, 10)]
    # little orbiting moon glyph
    body.append(f'''<circle cx="{W - 34}" cy="28" r="7" fill="#3b5bdb" opacity=".9"/>
<circle cx="{W - 34}" cy="28" r="12" fill="none" stroke="#3b5bdb" stroke-opacity=".35"/>
<g><animateTransform attributeName="transform" type="rotate" from="0 {W - 34} 28" to="360 {W - 34} 28" dur="6s" repeatCount="indefinite"/>
<circle cx="{W - 22}" cy="28" r="2.4" fill="{TEXT}"/></g>''')
    body.append(f'<text x="24" y="60" font-family="{MONO}" font-size="16" font-weight="700" fill="{TEXT}">{escape(repo["name"])}</text>')
    desc = repo["description"] or "No description yet."
    for k, ln in enumerate(wrap(desc, 58, 2)):
        body.append(f'<text x="24" y="{84 + k * 18}" font-family="{SANS}" font-size="12.5" fill="{MUTED}">{escape(ln)}</text>')
    star = "M12 2l3 6.9 7.5.7-5.7 5 1.7 7.4L12 18l-6.5 4 1.7-7.4-5.7-5 7.5-.7z"
    fork = ("M6 3a3 3 0 0 0-1 5.8v6.4a3 3 0 1 0 2 0V13h7a3 3 0 0 0 3-3V8.8a3 3 0 1 0-2 0V10a1 1 0 0 1-1 1H7V8.8A3 3 0 0 0 6 3z")
    body.append(f'<svg x="24" y="122" width="13" height="13" viewBox="0 0 24 24"><path d="{star}" fill="{MUTED}"/></svg>'
                f'<text x="42" y="133" font-family="{MONO}" font-size="12" fill="{MUTED}">{repo["stars"]}</text>'
                f'<svg x="72" y="122" width="13" height="13" viewBox="0 0 24 24"><path d="{fork}" fill="{MUTED}"/></svg>'
                f'<text x="90" y="133" font-family="{MONO}" font-size="12" fill="{MUTED}">{repo["forks"]}</text>')
    slug = LANG_ICON.get(lang)
    body.append((icon(slug, 120, 121, 14) if slug else f'<circle cx="127" cy="128" r="5" fill="{col}"/>')
                + f'<text x="141" y="133" font-family="{MONO}" font-size="12" fill="{TEXT}">{escape(lang)}</text>')
    body.append(f'<rect x="24" y="{H - 6}" width="0" height="2" fill="{col}" rx="1">'
                f'<animate attributeName="width" from="0" to="{W - 48}" dur="1.4s" begin="{0.2 + idx * 0.1:.1f}s" fill="freeze"/></rect>')
    # "hover" feel: GitHub strips CSS/JS from READMEs, so the highlight plays on a loop instead
    t0 = idx * 1.3
    body.append(f'''<defs>
  <linearGradient id="shine" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".16"/>
    <stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>
  <clipPath id="card"><rect width="{W}" height="{H}" rx="14"/></clipPath>
</defs>
<g clip-path="url(#card)">
  <rect x="-160" y="-40" width="120" height="{H + 80}" fill="url(#shine)" transform="skewX(-20)">
    <animateTransform attributeName="transform" type="translate" additive="sum"
      values="0 0;{W + 260} 0;{W + 260} 0" keyTimes="0;.28;1" dur="8s" begin="{t0:.1f}s" repeatCount="indefinite"/>
  </rect>
</g>
<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="13" fill="none" stroke="{CYAN}" stroke-width="1.8" opacity="0">
  <animate attributeName="opacity" values="0;.85;.85;0;0" keyTimes="0;.06;.2;.3;1" dur="8s" begin="{t0:.1f}s" repeatCount="indefinite"/>
</rect>
<g opacity=".55">
  <animate attributeName="opacity" values=".55;1;1;.55;.55" keyTimes="0;.06;.2;.3;1" dur="8s" begin="{t0:.1f}s" repeatCount="indefinite"/>
  <text x="{W - 46}" y="133" text-anchor="end" font-family="{MONO}" font-size="11.5" fill="{CYAN}">open repo</text>
  <g><animateTransform attributeName="transform" type="translate" values="0 0;4 -4;0 0" dur="1.6s" repeatCount="indefinite"/>
    <path d="M{W - 38} 132 l9 -9 M{W - 36} 123 h7 v7" stroke="{CYAN}" stroke-width="1.6" fill="none" stroke-linecap="round"/>
  </g>
</g>''')
    return frame(W, H, "".join(body), 100 + idx, 22, repo["name"])


# --------------------------------------------------------------------------
# 5. Planets: language bars
# --------------------------------------------------------------------------
def planets(d):
    langs = list(d["languages"].items())[:6]
    W, row = 900, 34
    H = 70 + row * len(langs) + 10
    body = [label(36, 40, "PLANETS · LANGUAGES BY CODE SIZE")]
    top = max(p for _, p in langs) or 1
    bx, bw = 220, 560
    for i, (lang, pct) in enumerate(langs):
        y = 70 + i * row
        col = LANG_COLOR.get(lang, CYAN)
        slug = LANG_ICON.get(lang)
        body.append(icon(slug, 36, y - 1, 18) if slug else f'<circle cx="45" cy="{y + 8}" r="7" fill="{col}"/>')
        body.append(f'<text x="64" y="{y + 13}" font-family="{MONO}" font-size="13" font-weight="700" fill="{TEXT}">{escape(lang)}</text>')
        body.append(f'<rect x="{bx}" y="{y + 2}" width="{bw}" height="12" rx="6" fill="#141c36"/>')
        w = max(bw * pct / 100, 8)
        body.append(f'<rect x="{bx}" y="{y + 2}" width="0" height="12" rx="6" fill="{col}">'
                    f'<animate attributeName="width" from="0" to="{w:.1f}" dur="1.6s" begin="{0.2 + i * 0.15:.2f}s" fill="freeze" '
                    f'calcMode="spline" keySplines=".2 .8 .2 1" keyTimes="0;1"/></rect>')
        body.append(f'<circle cy="{y + 8}" r="3" fill="#fff" opacity=".9"><animate attributeName="cx" from="{bx}" to="{bx + w - 6:.1f}" '
                    f'dur="1.6s" begin="{0.2 + i * 0.15:.2f}s" fill="freeze" calcMode="spline" keySplines=".2 .8 .2 1" keyTimes="0;1"/></circle>')
        body.append(f'<text x="{W - 36}" y="{y + 13}" text-anchor="end" font-family="{MONO}" font-size="12.5" fill="{MUTED}" opacity="0">'
                    f'{pct:g}%{fade_in(1.2 + i * 0.15)}</text>')
    return frame(W, H, "".join(body), 31, 45, "Languages")


# --------------------------------------------------------------------------
# 6. Orbit log: contribution heatmap + streaks
# --------------------------------------------------------------------------
def orbit_log(d):
    W, H = 900, 230
    days = d.get("contributions")
    body = [label(36, 40, "ORBIT LOG · LAST 26 WEEKS")]
    cell, gap, gx, gy = 13, 4, 36, 62
    if days:
        days = days[-26 * 7:]
        # pad so the first column starts on Sunday
        first = dt.date.fromisoformat(days[0]["date"])
        pad = (first.weekday() + 1) % 7
        cells = [None] * pad + days
        mx = max(x["contributionCount"] for x in days) or 1
        for i, c in enumerate(cells):
            col_i, row_i = divmod(i, 7)
            if col_i >= 27:
                break
            x, y = gx + col_i * (cell + gap), gy + row_i * (cell + gap)
            if c is None:
                continue
            n = c["contributionCount"]
            lvl = 0 if n == 0 else min(4, 1 + int(3 * n / mx))
            fill = ["#141c36", "#25357a", "#3b5bdb", "#748ffc", GOLD][lvl]
            tw = (f'<animate attributeName="opacity" values="1;.45;1" dur="{2 + (i % 5) * .6:.1f}s" '
                  f'begin="{2 + (i % 9) * .4:.1f}s" repeatCount="indefinite"/>' if lvl == 4 else "")
            body.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="3" fill="{fill}" opacity="0">'
                        f'{fade_in(col_i * 0.05, 0.4)}{tw}</rect>')
        counts = [x["contributionCount"] for x in d["contributions"]]
        cur = 0
        for n in reversed(counts[:-1] if counts and counts[-1] == 0 else counts):
            if n == 0:
                break
            cur += 1
        longest = run = 0
        for n in counts:
            run = run + 1 if n else 0
            longest = max(longest, run)
        year = str(dt.date.today().year)
        total_year = sum(x["contributionCount"] for x in d["contributions"] if x["date"].startswith(year))
        stats = [("DAYS IN ORBIT · CURRENT STREAK", f"{cur} day{'s' if cur != 1 else ''}"),
                 ("LONGEST ORBIT · BEST STREAK", f"{longest} day{'s' if longest != 1 else ''}"),
                 (f"REVOLUTIONS · CONTRIBUTIONS {year}", f"{total_year}")]
    else:
        for i in range(26 * 7):
            col_i, row_i = divmod(i, 7)
            body.append(f'<rect x="{gx + col_i * (cell + gap)}" y="{gy + row_i * (cell + gap)}" width="{cell}" height="{cell}" '
                        f'rx="3" fill="#141c36" opacity="0">{fade_in(col_i * 0.05, 0.4)}</rect>')
        stats = [("DAYS IN ORBIT · CURRENT STREAK", "—"), ("LONGEST ORBIT · BEST STREAK", "—"),
                 ("REVOLUTIONS · THIS YEAR", "syncing…")]
    sx = 560
    for i, (k, v) in enumerate(stats):
        y = 74 + i * 52
        body.append(f'<text x="{sx}" y="{y}" font-family="{MONO}" font-size="10" letter-spacing="1.5" fill="{MUTED}">{escape(k)}</text>')
        body.append(f'<text x="{sx}" y="{y + 26}" font-family="{SANS}" font-size="24" font-weight="800" fill="{TEXT}" opacity="0">'
                    f'{escape(v)}{fade_in(0.8 + i * 0.25)}</text>')
    legend_y = gy + 7 * (cell + gap) + 14
    body.append(f'<text x="{gx}" y="{legend_y + 10}" font-family="{MONO}" font-size="10" fill="{MUTED}">less</text>')
    for i, c in enumerate(["#141c36", "#25357a", "#3b5bdb", "#748ffc", GOLD]):
        body.append(f'<rect x="{gx + 34 + i * 16}" y="{legend_y}" width="12" height="12" rx="3" fill="{c}"/>')
    body.append(f'<text x="{gx + 34 + 5 * 16 + 4}" y="{legend_y + 10}" font-family="{MONO}" font-size="10" fill="{MUTED}">more</text>')
    return frame(W, H, "".join(body), 41, 40, "Contribution orbit log")


# --------------------------------------------------------------------------
# 7. Mission stats card (replaces the third-party stats card)
# --------------------------------------------------------------------------
def stats_card(d):
    W, H = 495, 195  # same size as the streak card so the pair lines up
    st = d.get("stats") or {}
    days = d.get("contributions") or []
    total = sum(x["contributionCount"] for x in days) if days else None

    def fmt(v):
        return "—" if v is None else f"{v:,}"
    rows = [("star", "Total stars", st.get("stars", sum(r["stars"] for r in d["repos"]))),
            ("commit", "Commits", st.get("commits")),
            ("pr", "Pull requests", st.get("prs")),
            ("issue", "Issues", st.get("issues")),
            ("repo", "Public repos", st.get("repos", d.get("public_repos")))]
    glyph = {
        "star": "M12 2l3 6.9 7.5.7-5.7 5 1.7 7.4L12 18l-6.5 4 1.7-7.4-5.7-5 7.5-.7z",
        "commit": "M12 7a5 5 0 0 1 4.9 4H22v2h-5.1a5 5 0 0 1-9.8 0H2v-2h5.1A5 5 0 0 1 12 7zm0 2a3 3 0 1 0 0 6 3 3 0 0 0 0-6z",
        "pr": "M6 3a3 3 0 0 1 1 5.8v6.4a3 3 0 1 1-2 0V8.8A3 3 0 0 1 6 3zm11 2h-2V2l-4 4 4 4V7h2a1 1 0 0 1 1 1v7.2a3 3 0 1 0 2 0V8a3 3 0 0 0-3-3z",
        "issue": "M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20zm0 2a8 8 0 1 0 0 16 8 8 0 0 0 0-16zm0 5a3 3 0 1 1 0 6 3 3 0 0 1 0-6z",
        "repo": "M5 3h13a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1h-3v2l-2-1.3L11 21v-2H6.5A2.5 2.5 0 0 1 4 16.5V4a1 1 0 0 1 1-1zm1 2v10.5c.2-.1.3-.1.5-.1H17V5H6z",
    }
    body = [label(26, 34, "MISSION STATS", GOLD, 10.5)]
    for i, (g, name, v) in enumerate(rows):
        y = 62 + i * 26
        t = 0.2 + i * 0.15
        body.append(f'<g opacity="0">{fade_in(t, 0.5)}'
                    f'<animateTransform attributeName="transform" type="translate" from="-12 0" to="0 0" begin="{t:.2f}s" dur="0.5s" fill="freeze"/>'
                    f'<svg x="26" y="{y - 12}" width="15" height="15" viewBox="0 0 24 24"><path d="{glyph[g]}" fill="{CYAN}"/></svg>'
                    f'<text x="50" y="{y}" font-family="{SANS}" font-size="13" fill="{MUTED}">{name}</text>'
                    f'<text x="275" y="{y}" text-anchor="end" font-family="{MONO}" font-size="13.5" font-weight="700" fill="{TEXT}">{fmt(v)}</text></g>')
    cx, cy, r = 392, 100, 48
    circ = 2 * math.pi * r
    body.append(
        f'<circle cx="{cx}" cy="{cy}" r="{r + 12}" fill="{GOLD}" opacity=".07">'
        f'<animate attributeName="r" values="{r + 8};{r + 16};{r + 8}" dur="4s" repeatCount="indefinite"/></circle>'
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#141c36" stroke-width="7"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{GOLD}" stroke-width="7" stroke-linecap="round" '
        f'stroke-dasharray="{circ:.1f}" stroke-dashoffset="{circ:.1f}" transform="rotate(-90 {cx} {cy})">'
        f'<animate attributeName="stroke-dashoffset" from="{circ:.1f}" to="{circ * 0.12:.1f}" dur="1.8s" begin="0.3s" '
        f'fill="freeze" calcMode="spline" keySplines=".2 .8 .2 1" keyTimes="0;1"/></circle>'
        f'<g><animateTransform attributeName="transform" type="rotate" from="0 {cx} {cy}" to="360 {cx} {cy}" dur="9s" repeatCount="indefinite"/>'
        f'<circle cx="{cx + r + 12}" cy="{cy}" r="3" fill="{CYAN}"/></g>'
        f'<text x="{cx}" y="{cy + 8}" text-anchor="middle" font-family="{SANS}" font-size="24" font-weight="800" fill="{TEXT}" opacity="0">'
        f'{fmt(total)}{fade_in(0.9)}</text>'
        f'<text x="{cx}" y="{cy + r + 32}" text-anchor="middle" font-family="{MONO}" font-size="9.5" letter-spacing="1.5" '
        f'fill="{MUTED}">CONTRIBUTIONS · 1 YEAR</text>')
    return frame(W, H, "".join(body), 51, 28, "GitHub stats")


# --------------------------------------------------------------------------
# 8. Activity graph (replaces the third-party activity graph)
# --------------------------------------------------------------------------
def activity(d):
    W, H = 900, 270
    days = (d.get("contributions") or [])[-31:]
    body = [label(36, 40, "ORBITAL ACTIVITY · LAST 31 DAYS")]
    gx, gy, gw, gh = 60, 64, 800, 150
    mx = max([x["contributionCount"] for x in days] + [4])
    for i in range(5):
        y = gy + gh - gh * i / 4
        dash = "" if i == 0 else ' stroke-dasharray="3 5"'
        body.append(f'<line x1="{gx}" y1="{y:.1f}" x2="{gx + gw}" y2="{y:.1f}" stroke="#1b2444"{dash}/>'
                    f'<text x="{gx - 10}" y="{y + 4:.1f}" text-anchor="end" font-family="{MONO}" font-size="10" '
                    f'fill="{MUTED}">{mx * i / 4:.0f}</text>')
    if not days:
        body.append(f'<text x="{W / 2}" y="{gy + gh / 2}" text-anchor="middle" font-family="{MONO}" font-size="13" fill="{MUTED}">syncing…</text>')
        return frame(W, H, "".join(body), 61, 50, "Contribution activity")
    pts = [(gx + gw * i / (len(days) - 1), gy + gh - gh * x["contributionCount"] / mx) for i, x in enumerate(days)]
    line = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    area = line + f" L{pts[-1][0]:.1f} {gy + gh} L{pts[0][0]:.1f} {gy + gh} Z"
    length = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)) + 10
    body.append(
        '<defs><linearGradient id="area" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#3b5bdb" stop-opacity=".55"/><stop offset="1" stop-color="#3b5bdb" stop-opacity="0"/>'
        '</linearGradient></defs>'
        f'<path d="{area}" fill="url(#area)" opacity="0">{fade_in(1.4, 1)}</path>'
        f'<path d="{line}" fill="none" stroke="{CYAN}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round" '
        f'stroke-dasharray="{length:.0f}" stroke-dashoffset="{length:.0f}">'
        f'<animate attributeName="stroke-dashoffset" from="{length:.0f}" to="0" dur="2.2s" begin="0.2s" fill="freeze"/></path>')
    top = max(range(len(days)), key=lambda i: days[i]["contributionCount"])
    for i, ((x, y), day) in enumerate(zip(pts, days)):
        hot = i == top and day["contributionCount"] > 0
        t = 0.2 + 2.2 * i / len(days)
        pulse = '<animate attributeName="r" values="4.5;7;4.5" dur="2s" begin="3s" repeatCount="indefinite"/>' if hot else ""
        body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{4.5 if hot else 3}" fill="{GOLD if hot else BG1}" '
                    f'stroke="{GOLD}" stroke-width="1.6" opacity="0">{fade_in(t, 0.3)}{pulse}</circle>')
        if i % 5 == 0 or i == len(days) - 1:
            dd = dt.date.fromisoformat(day["date"])
            body.append(f'<text x="{x:.1f}" y="{gy + gh + 20}" text-anchor="middle" font-family="{MONO}" font-size="10" '
                        f'fill="{MUTED}">{dd.strftime("%b")} {dd.day}</text>')
    return frame(W, H, "".join(body), 61, 50, "Contribution activity")


# --------------------------------------------------------------------------
# 9. Contact header ("transmission")
# --------------------------------------------------------------------------
def contact_header(d):
    W, H = 900, 130
    body = [label(36, 40, "TRANSMISSION · CONTACT")]
    body.append(f'<text x="36" y="80" font-family="{SANS}" font-size="26" font-weight="800" fill="{TEXT}">Let\'s connect</text>')
    body.append(f'<text x="36" y="106" font-family="{SANS}" font-size="13.5" fill="{MUTED}">'
                f'Reach out about projects, collaborations or just to say hi. The channels are open below.</text>')
    # satellite dish sending signal arcs
    sx, sy = W - 120, 72
    body.append(f'<g transform="translate({sx} {sy})">'
                f'<path d="M-22 18 A26 26 0 0 1 14 -18 Z" fill="{PANEL}" stroke="{GOLD}" stroke-width="2"/>'
                f'<line x1="-4" y1="0" x2="8" y2="-12" stroke="{GOLD}" stroke-width="2"/>'
                f'<circle cx="10" cy="-14" r="3.5" fill="{GOLD}"/>'
                f'<line x1="-10" y1="10" x2="-18" y2="30" stroke="{MUTED}" stroke-width="2"/>'
                f'<line x1="-24" y1="30" x2="-10" y2="30" stroke="{MUTED}" stroke-width="2"/></g>')
    fx, fy = sx + 10, sy - 14  # feed point the signal leaves from
    for i in range(3):
        body.append(f'<g transform="translate({fx} {fy})"><g opacity="0">'
                    f'<animateTransform attributeName="transform" type="scale" values="0.6;3" dur="2.4s" begin="{i * 0.8}s" repeatCount="indefinite"/>'
                    f'<animate attributeName="opacity" values="0;1;0" dur="2.4s" begin="{i * 0.8}s" repeatCount="indefinite"/>'
                    f'<path d="M3.5 -8.5 A9 9 0 0 1 8.5 -3.5" fill="none" stroke="{CYAN}" stroke-width="1.6" '
                    f'stroke-linecap="round" vector-effect="non-scaling-stroke"/></g></g>')
    return frame(W, H, "".join(body), 71, 45, "Contact")


# --------------------------------------------------------------------------
def main():
    try:
        d, avatar = load_data()
    except Exception as e:  # last-resort safety net: the README must never break
        log(f"fail  load_data crashed, using seed.json: {_err(e)}")
        d, avatar = json.loads((ROOT / "scripts" / "seed.json").read_text()), None
    avatar = get_avatar()
    ASSETS.mkdir(exist_ok=True)
    out = {
        "solar-system.svg": hero(d, avatar),
        "about.svg": about(d, avatar),
        "tech-stack.svg": tech(d),
        "planets.svg": planets(d),
        "orbit-log.svg": orbit_log(d),
        "stats.svg": stats_card(d),
        "activity.svg": activity(d),
        "contact.svg": contact_header(d),
    }
    by_name = {r["name"]: r for r in d["repos"]}
    for i, name in enumerate([m for m in MOONS if m in by_name], 1):
        out[f"moon-{i}.svg"] = moon_card(by_name[name], i)
    for name, svg in out.items():
        (ASSETS / name).write_text(svg, encoding="utf-8")
        print("wrote", name)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    (ASSETS / "sync-log.txt").write_text(f"Profile sync {stamp}\n\n" + "\n".join(LOG) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
