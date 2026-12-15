#!/usr/bin/env python3
"""Generate live animated SVG telemetry cards for the ModernYar GitHub organization."""

from __future__ import annotations

import base64
import html
import json
import os
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone

ORG = "ModernYar"

# Core ModernYar engineering roster (merged with any public org members at runtime)
CORE_TEAM = [
    {
        "login": "Arbabpouri",
        "role": "Founder & Back-End Engineer",
        "stack": "Python • FastAPI • Django • Telethon",
        "accent": "#2dd4bf",
    },
    {
        "login": "CodeWizard-Amir",
        "role": "Full-Stack Web Engineer",
        "stack": "React • Next.js • TypeScript • Laravel",
        "accent": "#06b6d4",
    },
    {
        "login": "M-A-Felegari",
        "role": ".NET Software Engineer",
        "stack": "C# • .NET • ASP.NET • TypeScript",
        "accent": "#38bdf8",
    },
]

LANG_COLORS = {
    "Python": "#3572A5",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "C#": "#178600",
    "PHP": "#4F5D95",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Blade": "#f7523f",
    "Shell": "#89e051",
    "Dockerfile": "#384d54",
}

DEFAULT_LANG_COLOR = "#64748b"


def github_get(path: str, token: str | None) -> dict | list:
    """Perform a GitHub REST API GET request."""
    url = f"https://api.github.com/{path.lstrip('/')}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "ModernYar-Live-Dashboard",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_avatar_data_uri(avatar_url: str) -> str:
    """Download avatar image and encode as base64 data URI for GitHub SVG camo compatibility."""
    sep = "&" if "?" in avatar_url else "?"
    sized_url = f"{avatar_url}{sep}s=120"
    req = urllib.request.Request(sized_url, headers={"User-Agent": "ModernYar-Live-Dashboard"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read()
        ctype = resp.headers.get("Content-Type", "image/jpeg").split(";")[0].strip()
    b64 = base64.b64encode(raw).decode("ascii")
    return f"data:{ctype};base64,{b64}"


def format_relative(iso_ts: str, now_utc: datetime) -> str:
    """Format an ISO-8601 UTC timestamp into a concise human-readable delta."""
    dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
    diff = max(0, int((now_utc - dt).total_seconds()))
    if diff < 3600:
        mins = max(1, diff // 60)
        return f"{mins}m ago"
    if diff < 86400:
        return f"{diff // 3600}h ago"
    days = diff // 86400
    if days < 30:
        return f"{days}d ago"
    return dt.strftime("%Y-%m-%d")


def collect_data(token: str | None) -> dict:
    """Collect live public metrics from GitHub for ModernYar and its core engineers."""
    now_utc = datetime.now(timezone.utc)
    org_info = github_get(f"orgs/{ORG}", token)
    org_repos = github_get(f"orgs/{ORG}/repos?type=public&per_page=100", token)
    public_members = github_get(f"orgs/{ORG}/public_members?per_page=100", token)

    roster = [dict(m) for m in CORE_TEAM]
    known_logins = {m["login"].lower() for m in roster}
    for pm in public_members:
        if pm["login"].lower() not in known_logins:
            roster.append(
                {
                    "login": pm["login"],
                    "role": "Core Contributor",
                    "stack": "Software Engineering",
                    "accent": "#2dd4bf",
                }
            )
            known_logins.add(pm["login"].lower())

    lang_counts: Counter[str] = Counter()
    total_team_repos = 0
    total_team_stars = 0
    total_team_followers = 0
    latest_event: tuple[str, str, str] | None = None  # (iso, login, repo)

    members_data = []
    for member in roster:
        login = member["login"]
        user = github_get(f"users/{login}", token)
        repos = github_get(f"users/{login}/repos?per_page=100&type=owner", token)
        own_repos = [r for r in repos if not r.get("fork")]

        member_langs: Counter[str] = Counter()
        stars = 0
        for r in own_repos:
            stars += int(r.get("stargazers_count", 0))
            lang = r.get("language")
            if lang:
                member_langs[lang] += 1
                lang_counts[lang] += 1

        total_team_repos += len(own_repos)
        total_team_stars += stars
        total_team_followers += int(user.get("followers", 0))

        # Check latest public activity
        try:
            events = github_get(f"users/{login}/events/public?per_page=10", token)
            for ev in events:
                ts = ev.get("created_at")
                repo_name = (ev.get("repo") or {}).get("name", "")
                if ts and repo_name:
                    if latest_event is None or ts > latest_event[0]:
                        latest_event = (ts, login, repo_name)
                    break
        except urllib.error.URLError:
            pass

        avatar_uri = ""
        if user.get("avatar_url"):
            try:
                avatar_uri = fetch_avatar_data_uri(user["avatar_url"])
            except Exception:
                avatar_uri = ""

        members_data.append(
            {
                "login": login,
                "name": user.get("name") or login,
                "role": member["role"],
                "stack": member["stack"],
                "accent": member["accent"],
                "repos": len(own_repos),
                "stars": stars,
                "followers": int(user.get("followers", 0)),
                "top_langs": [k for k, _ in member_langs.most_common(3)],
                "avatar_uri": avatar_uri,
            }
        )

    org_stars = sum(int(r.get("stargazers_count", 0)) for r in org_repos)
    return {
        "now_utc": now_utc,
        "org_followers": int(org_info.get("followers", 0)),
        "org_public_repos": int(org_info.get("public_repos", len(org_repos))),
        "org_stars": org_stars,
        "team_count": len(members_data),
        "team_public_repos": total_team_repos,
        "team_public_stars": total_team_stars,
        "team_followers": total_team_followers,
        "lang_counts": lang_counts,
        "latest_event": latest_event,
        "members": members_data,
    }


def render_org_dashboard(data: dict) -> str:
    """Render the main live ModernYar organization telemetry SVG."""
    now_utc: datetime = data["now_utc"]
    tehran_tz = timezone(timedelta(hours=3, minutes=30))
    now_tehran = now_utc.astimezone(tehran_tz)
    sync_label = f"Synced {now_utc.strftime('%Y-%m-%d %H:%M UTC')} • {now_tehran.strftime('%H:%M IRST')}"

    if data["latest_event"]:
        ts, ev_login, ev_repo = data["latest_event"]
        short_repo = ev_repo.split("/")[-1]
        pulse_text = f"Latest public activity: @{ev_login} on {short_repo} ({format_relative(ts, now_utc)})"
    else:
        pulse_text = "All core engineering systems operational"

    # Build top language breakdown (up to 6 languages + Other)
    lang_counts: Counter[str] = data["lang_counts"]
    total_lang_repos = max(1, sum(lang_counts.values()))
    top_langs = lang_counts.most_common(5)
    other_count = total_lang_repos - sum(c for _, c in top_langs)
    segments = list(top_langs)
    if other_count > 0:
        segments.append(("Other", other_count))

    bar_x = 32
    bar_y = 204
    bar_w = 816
    bar_h = 12
    bar_rects = []
    cur_x = float(bar_x)
    for i, (lang, count) in enumerate(segments):
        seg_w = (count / total_lang_repos) * bar_w
        if i == len(segments) - 1:
            seg_w = (bar_x + bar_w) - cur_x
        color = LANG_COLORS.get(lang, DEFAULT_LANG_COLOR)
        bar_rects.append(
            f'<rect x="{cur_x:.2f}" y="{bar_y}" width="{max(0.0, seg_w):.2f}" height="{bar_h}" fill="{color}"/>'
        )
        cur_x += seg_w

    legend_items = []
    lx = 32
    for lang, count in segments:
        pct = (count / total_lang_repos) * 100
        color = LANG_COLORS.get(lang, DEFAULT_LANG_COLOR)
        label = f"{html.escape(lang)} {pct:.1f}%"
        legend_items.append(
            f'<circle cx="{lx + 5}" cy="237" r="4.5" fill="{color}"/>'
            f'<text x="{lx + 15}" y="241" fill="#cbd5e1" font-size="11.5" font-weight="500" class="sans">{label}</text>'
        )
        lx += 134

    cards = [
        ("ORG FOLLOWERS", str(data["org_followers"]), "github.com/ModernYar", "#2dd4bf"),
        ("CORE ENGINEERS", str(data["team_count"]), "Backend • Web • .NET", "#06b6d4"),
        ("TEAM PUBLIC REPOS", str(data["team_public_repos"]), "Active Open Footprint", "#38bdf8"),
        ("COMBINED STARS", str(data["team_public_stars"] + data["org_stars"]), f"{data['team_followers']} Team Followers", "#3b82f6"),
    ]

    stat_blocks = []
    for idx, (title, value, sub, accent) in enumerate(cards):
        cx = 32 + idx * 208
        cy = 72
        stat_blocks.append(
            f'<rect x="{cx}" y="{cy}" width="192" height="90" rx="12" fill="#0d1b2e" stroke="#1e3a5f" stroke-width="1"/>'
            f'<rect x="{cx}" y="{cy}" width="192" height="3" rx="1.5" fill="{accent}"/>'
            f'<text x="{cx + 16}" y="{cy + 25}" fill="#94a3b8" font-size="10.5" font-weight="600" letter-spacing="1.2" class="mono">{html.escape(title)}</text>'
            f'<text x="{cx + 16}" y="{cy + 58}" fill="#f8fafc" font-size="28" font-weight="800" class="sans">{html.escape(value)}</text>'
            f'<text x="{cx + 16}" y="{cy + 78}" fill="{accent}" font-size="11" font-weight="500" class="mono">{html.escape(sub)}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 880 300" fill="none">
  <defs>
    <linearGradient id="dashBg" x1="0" y1="0" x2="880" y2="300" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#07101e"/>
      <stop offset="50%" stop-color="#0b172a"/>
      <stop offset="100%" stop-color="#081424"/>
    </linearGradient>
    <linearGradient id="dashBorder" x1="0" y1="0" x2="880" y2="300" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#2dd4bf" stop-opacity="0.55"/>
      <stop offset="50%" stop-color="#06b6d4" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="#3b82f6" stop-opacity="0.55"/>
    </linearGradient>
    <clipPath id="barClip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="6"/>
    </clipPath>
    <style>
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Inter, sans-serif; }}
      .mono {{ font-family: 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
      .pulse {{ animation: livePulse 2s ease-in-out infinite; }}
      @keyframes livePulse {{
        0%, 100% {{ opacity: 1; }}
        50% {{ opacity: 0.35; }}
      }}
    </style>
  </defs>

  <rect x="1" y="1" width="878" height="298" rx="18" fill="url(#dashBg)" stroke="url(#dashBorder)" stroke-width="1.5"/>

  <!-- Header -->
  <text x="32" y="38" fill="#f8fafc" font-size="17" font-weight="700" class="sans">ModernYar Live Organization Telemetry</text>
  <text x="32" y="56" fill="#64748b" font-size="11.5" class="mono">Real-time GitHub API metrics across ModernYar &amp; core engineers</text>

  <!-- Live Badge -->
  <rect x="752" y="20" width="96" height="26" rx="13" fill="#06282b" stroke="#0d9488" stroke-width="1"/>
  <circle class="pulse" cx="769" cy="33" r="4" fill="#2dd4bf"/>
  <text x="807" y="37" text-anchor="middle" fill="#5eead4" font-size="11" font-weight="700" letter-spacing="1" class="mono">LIVE</text>

  <!-- Stat Cards -->
  {''.join(stat_blocks)}

  <!-- Language Footprint -->
  <text x="32" y="191" fill="#e2e8f0" font-size="12.5" font-weight="600" class="sans">Core Team Public Language Footprint</text>
  <text x="848" y="191" text-anchor="end" fill="#64748b" font-size="11" class="mono">{total_lang_repos} repositories analyzed</text>
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="6" fill="#1e293b"/>
  <g clip-path="url(#barClip)">
    {''.join(bar_rects)}
  </g>
  {''.join(legend_items)}

  <!-- Footer Pulse -->
  <line x1="32" y1="260" x2="848" y2="260" stroke="#1e293b" stroke-width="1"/>
  <circle class="pulse" cx="38" cy="280" r="3.5" fill="#2dd4bf"/>
  <text x="50" y="284" fill="#94a3b8" font-size="11" class="mono">{html.escape(pulse_text)}</text>
  <text x="848" y="284" text-anchor="end" fill="#64748b" font-size="10.5" class="mono">{html.escape(sync_label)}</text>
</svg>
"""


def render_member_card(member: dict) -> str:
    """Render an individual clickable live team member SVG card."""
    login = html.escape(member["login"])
    name = html.escape(member["name"])
    role = html.escape(member["role"])
    stack = html.escape(member["stack"])
    accent = member["accent"]
    clip_id = f"av_{''.join(c for c in member['login'] if c.isalnum())}"

    avatar_block = ""
    if member["avatar_uri"]:
        avatar_block = (
            f'<clipPath id="{clip_id}"><circle cx="48" cy="48" r="24"/></clipPath>'
            f'<circle cx="48" cy="48" r="26" fill="#081220" stroke="{accent}" stroke-width="2"/>'
            f'<image href="{member["avatar_uri"]}" x="24" y="24" width="48" height="48" clip-path="url(#{clip_id})" preserveAspectRatio="xMidYMid slice"/>'
        )
    else:
        initials = html.escape(member["name"][:2].upper())
        avatar_block = (
            f'<circle cx="48" cy="48" r="25" fill="#0d2238" stroke="{accent}" stroke-width="2"/>'
            f'<text x="48" y="53" text-anchor="middle" fill="#f8fafc" font-size="16" font-weight="700" class="sans">{initials}</text>'
        )

    name_size = 12.6 if len(member["name"]) > 18 else 14.5
    lang_pills = []
    px = 18
    for lang in member["top_langs"][:3]:
        lcolor = LANG_COLORS.get(lang, DEFAULT_LANG_COLOR)
        pw = max(48, int(len(lang) * 6.2 + 22))
        if px + pw > 266:
            break
        lang_pills.append(
            f'<rect x="{px}" y="139" width="{pw}" height="22" rx="11" fill="#0d1b2e" stroke="#1e3a5f" stroke-width="1"/>'
            f'<circle cx="{px + 10}" cy="150" r="3.4" fill="{lcolor}"/>'
            f'<text x="{px + 18}" y="154" fill="#cbd5e1" font-size="10.2" font-weight="500" class="sans">{html.escape(lang)}</text>'
        )
        px += pw + 6

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="280" height="180" viewBox="0 0 280 180" fill="none">
  <defs>
    <linearGradient id="mBg" x1="0" y1="0" x2="280" y2="180" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#07101e"/>
      <stop offset="100%" stop-color="#0b172a"/>
    </linearGradient>
    <style>
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Inter, sans-serif; }}
      .mono {{ font-family: 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
    </style>
  </defs>

  <rect x="1" y="1" width="278" height="178" rx="16" fill="url(#mBg)" stroke="#1e3a5f" stroke-width="1.4"/>
  <rect x="1" y="1" width="278" height="4" rx="2" fill="{accent}"/>

  {avatar_block}

  <text x="82" y="42" fill="#f8fafc" font-size="{name_size}" font-weight="700" class="sans">{name}</text>
  <text x="82" y="59" fill="{accent}" font-size="11.2" font-weight="600" class="mono">@{login}</text>

  <text x="18" y="94" fill="#e2e8f0" font-size="12" font-weight="600" class="sans">{role}</text>
  <text x="18" y="112" fill="#94a3b8" font-size="11" class="sans">{stack}</text>

  <text x="18" y="129" fill="#64748b" font-size="10.2" class="mono">{member["repos"]} repos • {member["stars"]} stars • {member["followers"]} followers</text>

  {''.join(lang_pills)}
</svg>
"""


def main() -> None:
    out_dir = os.environ.get("OUTPUT_DIR", "dist")
    os.makedirs(out_dir, exist_ok=True)
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")

    data = collect_data(token)

    with open(os.path.join(out_dir, "org-dashboard.svg"), "w", encoding="utf-8") as f:
        f.write(render_org_dashboard(data))

    for member in data["members"]:
        slug = member["login"].lower()
        with open(os.path.join(out_dir, f"team-{slug}.svg"), "w", encoding="utf-8") as f:
            f.write(render_member_card(member))

    print(f"Generated live dashboard and {len(data['members'])} team cards in {out_dir}/")


if __name__ == "__main__":
    main()
