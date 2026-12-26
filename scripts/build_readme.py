#!/usr/bin/env python3
"""
Genera un README de perfil limpio y sin información confidencial para
https://github.com/andres-chirinos/andres-chirinos a partir de
`data/profile.yaml` y `data/projects.json`.

Uso:
    python3 scripts/build_readme.py
    python3 scripts/build_readme.py --output /ruta/al/README.md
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
DEFAULT_OUT = ROOT / "profile-readme" / "README.md"


def render_profile_readme(profile: dict[str, Any], projects_payload: dict[str, Any]) -> str:
    person = profile["person"]
    links = profile["links"]
    projects = projects_payload.get("projects", [])
    synced_date = projects_payload.get("synced_date", "")

    featured_live = [
        p for p in projects if p.get("featured") and p.get("live_url")
    ][:10]
    engineering_tools = [
        p for p in projects if p.get("category") == "Ingeniería y Herramientas" and p.get("repo_url")
    ][:6]

    orcid_badge = links["orcid"].replace("-", "--")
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
            f"[![El Cuaderno](https://img.shields.io/badge/El_Cuaderno-Notas-3D4A54?style=flat-square&logo=obsidian&logoColor=white)]({links['notebook']})"
        ),
        "",
        person["summary_es"],
        "",
        "### Qué estoy construyendo",
        "",
        "- **Datos Abiertos y ODKN (Bolivia):** paquetes de datos autoexplicativos, contratos Frictionless, observatorios estáticos offline-first y catálogo federado DataMesh.",
        "- **Ingeniería de Datos y CKAN:** pipelines ETL reproducibles en Python/DuckDB/Parquet, automatización con GitHub Actions y extensiones para CKAN 2.11 (`ckanext-odkn`, `ckanext-duckdb-datastore`).",
        "- **Comunidad y Ciencia de Datos:** presidente y fundador de [**SOCIEST**](https://sociest.org/) (UMSA), impulsor de [**Datos Bolivia**](https://datosbolivia.github.io/) y líder del equipo universitario de programación competitiva en [**Club de Algoritmos**](https://github.com/clubalgoritmos) (ICPC South Finals 2023–2025).",
        "",
        "---",
        "",
        "## Proyectos y Observatorios en Vivo",
        "",
        f"Catálogo completo con vistas previas actualizadas cada mes en [**{person['domain']}**]({person['website']}).",
        "",
        "| Proyecto | Enfoque | Enlaces |",
        "| :--- | :--- | :--- |",
    ]

    for p in featured_live:
        title = p["title"]
        desc = p["description_es"]
        if len(desc) > 138:
            desc = desc[:135].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
        link_bits = []
        if p.get("live_url"):
            link_bits.append(f"[Sitio]({p['live_url']})")
        if p.get("repo_url"):
            link_bits.append(f"[Código]({p['repo_url']})")
        lines.append(f"| **{title}** | {desc} | {' · '.join(link_bits)} |")

    lines += [
        "",
        "## Herramientas, Extensiones y Datos",
        "",
    ]
    for p in engineering_tools:
        url = p.get("repo_url") or p.get("live_url")
        lines.append(f"- [**{p['title']}**]({url}) — {p['description_es']}")

    lines += [
        "",
        "## Stack Técnico",
        "",
    ]
    for sk in profile.get("skills", []):
        if sk["category_es"] == "Idiomas":
            continue
        lines.append(f"- **{sk['category_es']}:** {', '.join(sk['items'])}.")

    lines += [
        "",
        "## Reconocimientos Recientes",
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
        f"- **Sitio personal y portafolio vivo:** [{person['website']}]({person['website']})",
        f"- **CV público imprimible:** [{person['website']}cv/]({person['website']}cv/)",
        f"- **Correo público:** [{person['email_public']}](mailto:{person['email_public']})",
        f"- **Bóveda de notas:** [{person['notebook_url']}]({person['notebook_url']})",
        "",
        f"<sub>Sincronizado desde [{person['handle']}.github.io](https://github.com/{person['handle']}/{person['handle']}.github.io)"
        + (f" · Última actualización: {synced_date}" if synced_date else "")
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
    content = render_profile_readme(profile, projects_payload)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(content, encoding="utf-8")
    print(f"Wrote profile README to {args.output} ({len(content)} bytes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
