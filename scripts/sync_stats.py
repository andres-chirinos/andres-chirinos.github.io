#!/usr/bin/env python3
"""
Obtiene estadísticas públicas reales de actividad en GitHub (mapa de calor de 52 semanas,
commits, pull requests, días activos, racha máxima y lenguajes principales) mediante la API
GraphQL de GitHub y genera `data/stats.json`.

Funciona con `GITHUB_TOKEN` (GitHub Actions) o con el CLI `gh` localmente.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = ROOT / "data" / "profile.yaml"
PROJECTS_PATH = ROOT / "data" / "projects.json"
OUTPUT_PATH = ROOT / "data" / "stats.json"

LEVEL_MAP = {
    "NONE": 0,
    "FIRST_QUARTILE": 1,
    "SECOND_QUARTILE": 2,
    "THIRD_QUARTILE": 3,
    "FOURTH_QUARTILE": 4,
}

MONTH_SHORT_ES = {
    1: "Ene", 2: "Feb", 3: "Mar", 4: "Abr", 5: "May", 6: "Jun",
    7: "Jul", 8: "Ago", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dic",
}

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalRepositoryContributions
      contributionCalendar {
        totalContributions
        weeks {
          firstDay
          contributionDays {
            date
            contributionCount
            contributionLevel
            weekday
          }
        }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        stargazerCount
        primaryLanguage { name color }
      }
    }
  }
}
"""


def run_graphql(login: str) -> dict[str, Any]:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token or not shutil.which("gh"):
        body = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": login}}).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/vnd.github+json",
            "User-Agent": "andres-chirinos-stats-sync/1.0",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request("https://api.github.com/graphql", data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=25) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        if payload.get("errors"):
            raise RuntimeError(f"GraphQL errors: {payload['errors']}")
        return payload["data"]["user"]

    proc = subprocess.run(
        ["gh", "api", "graphql", "-F", f"login={login}", "-f", f"query={GRAPHQL_QUERY}"],
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(proc.stdout)
    if payload.get("errors"):
        raise RuntimeError(f"GraphQL errors: {payload['errors']}")
    return payload["data"]["user"]


def format_date_es(iso_date: str) -> str:
    try:
        dt = datetime.strptime(iso_date, "%Y-%m-%d")
        return f"{dt.day} {MONTH_SHORT_ES[dt.month].lower()} {dt.year}"
    except Exception:
        return iso_date


def main() -> int:
    profile = yaml.safe_load(PROFILE_PATH.read_text(encoding="utf-8"))
    login = profile["person"]["handle"]

    print(f"Fetching GitHub GraphQL activity stats for {login}...")
    user = run_graphql(login)
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]

    weeks_out: list[dict[str, Any]] = []
    all_days: list[dict[str, Any]] = []
    month_labels: list[dict[str, Any]] = []
    seen_month = None

    for idx, week in enumerate(cal["weeks"]):
        days_out = []
        for d in week["contributionDays"]:
            level = LEVEL_MAP.get(d["contributionLevel"], 0)
            entry = {
                "date": d["date"],
                "label": format_date_es(d["date"]),
                "count": int(d["contributionCount"]),
                "level": level,
                "weekday": int(d["weekday"]),
            }
            days_out.append(entry)
            all_days.append(entry)

        first_day = week.get("firstDay") or (days_out[0]["date"] if days_out else "")
        if first_day:
            ym = first_day[:7]
            if ym != seen_month:
                seen_month = ym
                if not month_labels or (idx - month_labels[-1]["week_index"]) >= 3:
                    month_num = int(first_day[5:7])
                    month_labels.append({"week_index": idx, "label": MONTH_SHORT_ES[month_num]})

        weeks_out.append({"first_day": first_day, "days": days_out})

    active_days = sum(1 for d in all_days if d["count"] > 0)
    active_weeks = sum(1 for w in weeks_out if any(d["count"] > 0 for d in w["days"]))
    longest_streak = 0
    current_streak = 0
    for d in all_days:
        if d["count"] > 0:
            current_streak += 1
            if current_streak > longest_streak:
                longest_streak = current_streak
        else:
            current_streak = 0

    busiest = max(all_days, key=lambda d: d["count"]) if all_days else {"date": "", "label": "", "count": 0}

    # Monthly bar breakdown (últimos 12 meses)
    monthly_counter: dict[str, int] = {}
    for d in all_days:
        ym = d["date"][:7]
        monthly_counter[ym] = monthly_counter.get(ym, 0) + d["count"]
    monthly_series = []
    max_month = max(monthly_counter.values()) if monthly_counter else 1
    for ym in sorted(monthly_counter.keys())[-12:]:
        m_num = int(ym[5:7])
        val = monthly_counter[ym]
        monthly_series.append(
            {
                "ym": ym,
                "label": MONTH_SHORT_ES[m_num],
                "count": val,
                "pct": round((val / max_month) * 100, 1) if max_month else 0,
            }
        )

    # Languages across original public repos
    repo_nodes = (user.get("repositories") or {}).get("nodes") or []
    lang_counts: Counter[str] = Counter()
    lang_colors: dict[str, str] = {}
    total_stars = 0
    for r in repo_nodes:
        total_stars += int(r.get("stargazerCount") or 0)
        pl = r.get("primaryLanguage")
        if pl and pl.get("name"):
            name = pl["name"]
            if name == "Jupyter Notebook":
                name = "Python (Notebooks)"
            lang_counts[name] += 1
            lang_colors.setdefault(name, pl.get("color") or "#174b5b")

    total_lang_repos = sum(lang_counts.values()) or 1
    top_languages = [
        {
            "name": name,
            "count": count,
            "pct": round((count / total_lang_repos) * 100, 1),
            "color": lang_colors.get(name, "#174b5b"),
        }
        for name, count in lang_counts.most_common(6)
    ]

    # Category breakdown from projects.json
    category_breakdown = []
    if PROJECTS_PATH.exists():
        pdata = json.loads(PROJECTS_PATH.read_text(encoding="utf-8"))
        projs = pdata.get("projects", [])
        cat_counts = Counter(p.get("category", "Otros") for p in projs)
        total_p = len(projs) or 1
        for cat in pdata.get("categories", list(cat_counts.keys())):
            c = cat_counts.get(cat, 0)
            if c > 0:
                category_breakdown.append(
                    {
                        "name": cat,
                        "count": c,
                        "pct": round((c / total_p) * 100, 1),
                    }
                )

    stats = {
        "synced_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "synced_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "github": {
            "total_contributions": int(cal["totalContributions"]),
            "total_commits": int(cc["totalCommitContributions"]),
            "total_prs": int(cc["totalPullRequestContributions"]),
            "total_issues": int(cc["totalIssueContributions"]),
            "repos_created_year": int(cc["totalRepositoryContributions"]),
            "original_public_repos": int((user.get("repositories") or {}).get("totalCount") or len(repo_nodes)),
            "followers": int((user.get("followers") or {}).get("totalCount") or 0),
            "stars": total_stars,
            "active_days": active_days,
            "active_weeks": active_weeks,
            "total_weeks": len(weeks_out),
            "longest_streak_days": longest_streak,
            "busiest_day": busiest,
        },
        "heatmap": {
            "month_labels": month_labels,
            "weeks": weeks_out,
        },
        "monthly_activity": monthly_series,
        "languages": top_languages,
        "categories": category_breakdown,
    }

    OUTPUT_PATH.write_text(json.dumps(stats, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"Wrote {OUTPUT_PATH}: {stats['github']['total_contributions']} contributions, "
        f"{active_days} active days, streak={longest_streak}d."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
