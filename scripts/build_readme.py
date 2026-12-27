#!/usr/bin/env python3
"""
Genera un README de perfil claro, sin tecnicismos ni información confidencial para
https://github.com/andres-chirinos/andres-chirinos a partir de
`data/profile.yaml`, `data/projects.json`, `data/academic.json` y `data/stats.json`.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = ROOT / "data" / "profile.yaml"
PROJECTS_PATH = ROOT / "data" / "projects.json"
ACADEMIC_PATH = ROOT / "data" / "academic.json"
STATS_PATH = ROOT / "data" / "stats.json"
DEFAULT_OUT = ROOT / "profile-readme" / "README.md"


def render_profile_readme(
    profile: dict[str, Any],
    projects_payload: dict[str, Any],
    academic_payload: dict[str, Any],
    stats_payload: dict[str, Any],
) -> str:
    person = profile["person"]
    links = profile["links"]
    projects = projects_payload.get("projects", [])
    works = academic_payload.get("works", [])
    gh_stats = stats_payload.get("github", {})
    synced_date = projects_payload.get("synced_date", "")

    recent_live = [p for p in projects if p.get("live_url") and p.get("live_status") == "live"][:10]
    tools = [p for p in projects if p.get("category") == "Herramientas" and p.get("repo_url")][:6]

    orcid_badge = links["orcid"].replace("-", "--")
    openalex_url = links.get("openalex", "https://openalex.org/authors/A5132619105")
    openalex_id = links.get("openalex_id", "A5132619105")

    lines: list[str] = [
        f"# {person['display_name']}",
        "",
        f"**{person['tagline_es']}** · {person['location']}",
        "",
        (
            f"[![Sitio Web](https://img.shields.io/badge/Sitio_Web-andreschirinos.com-1B4D5C?style=flat-square&logo=googlechrome&logoColor=white)]({person['website']}) "
            f"[![LinkedIn](https://img.shields.io/badge/LinkedIn-andres--chirinos-0A66C2?style=flat-square&logo=linkedin&logoColor=white)]({links['linkedin']}) "
            f"[![Kaggle](https://img.shields.io/badge/Kaggle-andreschirinos-20BEFF?style=flat-square&logo=kaggle&logoColor=white)]({links['kaggle']}) "
            f"[![ORCID](https://img.shields.io/badge/ORCID-{orcid_badge}-A6CE39?style=flat-square&logo=orcid&logoColor=white)]({links['orcid_url']}) "
            f"[![OpenAlex](https://img.shields.io/badge/OpenAlex-{openalex_id}-C84B31?style=flat-square)]({openalex_url}) "
            f"[![CV Harvard](https://img.shields.io/badge/CV-Formato_Harvard-2B3A42?style=flat-square)]({person['website']}cv/)"
        ),
        "",
        person["summary_es"],
        "",
    ]

    if gh_stats.get("total_contributions"):
        total_c = f"{gh_stats['total_contributions']:,}".replace(",", ".")
        lines += [
            f"> **Actividad del último año:** **{total_c} contribuciones** en **{gh_stats.get('active_weeks', 0)}/{gh_stats.get('total_weeks', 52)} semanas** "
            f"· **{projects_payload.get('live_count', 0)} sitios en línea** · **{len(works)} publicaciones con DOI**.",
            "",
        ]

    lines += [
        "### En qué trabajo",
        "",
        "- **Datos públicos de Bolivia:** observatorios interactivos, mapas y buscadores abiertos sobre vivienda, justicia, ciencia, sismos, empresas y elecciones.",
        "- **Análisis e ingeniería de datos:** automatización de recolección, limpieza y consulta rápida de grandes volúmenes de información pública.",
        "- **Comunidad:** presidente y fundador de [**SOCIEST**](https://sociest.org/) (UMSA), impulsor de [**Datos Bolivia**](https://datosbolivia.github.io/) y capitán del equipo universitario de programación competitiva (ICPC South Finals 2023–2025).",
        "",
        "---",
        "",
        "## Proyectos Recientes",
        "",
        f"Ordenados del más reciente al más antiguo · Catálogo completo con vistas previas y mapa de actividad en [**{person['domain']}**]({person['website']}).",
        "",
        "| Proyecto | Qué permite ver | Actualizado | Enlaces |",
        "| :--- | :--- | :---: | :--- |",
    ]

    for p in recent_live:
        title = p["title"]
        desc = p["description_es"]
        if len(desc) > 125:
            desc = desc[:122].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
        pushed = (p.get("pushed_at") or "")[:7]
        link_bits = []
        if p.get("live_url"):
            link_bits.append(f"[Sitio]({p['live_url']})")
        if p.get("repo_url"):
            link_bits.append(f"[Código]({p['repo_url']})")
        lines.append(f"| **{title}** | {desc} | `{pushed}` | {' · '.join(link_bits)} |")

    if works:
        lines += [
            "",
            "## Publicaciones y Conjuntos de Datos",
            "",
        ]
        for w in works:
            date_lbl = w.get("publication_date") or w.get("year") or ""
            venue = w.get("venue") or "ORCID"
            kind = w.get("type_label_es", "Obra")
            link_parts = []
            if w.get("doi_url"):
                link_parts.append(f"[DOI]({w['doi_url']})")
            if w.get("openalex_url"):
                link_parts.append(f"[OpenAlex]({w['openalex_url']})")
            suffix = f" — {' · '.join(link_parts)}" if link_parts else ""
            lines.append(f"- **{w['title']}** (`{kind}` · {venue} · `{date_lbl}`){suffix}")

    if tools:
        lines += [
            "",
            "## Herramientas Abiertas",
            "",
        ]
        for p in tools:
            url = p.get("repo_url") or p.get("live_url")
            lines.append(f"- [**{p['title']}**]({url}) — {p['description_es']}")

    lines += [
        "",
        "## Habilidades",
        "",
    ]
    for sk in profile.get("skills", []):
        if sk["category_es"] == "Idiomas":
            continue
        lines.append(f"- **{sk['category_es']}:** {', '.join(sk['items'])}.")

    lines += [
        "",
        "## Reconocimientos",
        "",
    ]
    for aw in [a for a in profile.get("awards", []) if a.get("featured")][:6]:
        lines.append(f"- **{aw['title_es']}** — {aw['issuer']} ({aw['date_es']})")

    lines += [
        "",
        "---",
        "",
        "## Contacto y CV",
        "",
        f"- **Sitio personal:** [{person['website']}]({person['website']})",
        f"- **CV en formato Harvard:** [{person['website']}cv/]({person['website']}cv/)",
        f"- **ORCID / OpenAlex:** [{links['orcid']}]({links['orcid_url']}) · [{openalex_id}]({openalex_url})",
        f"- **Correo:** [{person['email_public']}](mailto:{person['email_public']})",
        f"- **Cuaderno de notas:** [{person['notebook_url']}]({person['notebook_url']})",
        "",
        f"<sub>Actualizado desde [{person['handle']}.github.io](https://github.com/{person['handle']}/{person['handle']}.github.io)"
        + (f" · {synced_date}" if synced_date else "")
        + "</sub>",
        "",
    ]

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Genera el README de perfil de GitHub.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT, help="Ruta de salida del README.md.")
    args = parser.parse_args()

    profile = yaml.safe_load(PROFILE_PATH.read_text(encoding="utf-8"))
    projects_payload = json.loads(PROJECTS_PATH.read_text(encoding="utf-8")) if PROJECTS_PATH.exists() else {"projects": []}
    academic_payload = json.loads(ACADEMIC_PATH.read_text(encoding="utf-8")) if ACADEMIC_PATH.exists() else {"works": []}
    stats_payload = json.loads(STATS_PATH.read_text(encoding="utf-8")) if STATS_PATH.exists() else {"github": {}}
    content = render_profile_readme(profile, projects_payload, academic_payload, stats_payload)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(content, encoding="utf-8")
    print(f"Wrote profile README to {args.output} ({len(content)} bytes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
