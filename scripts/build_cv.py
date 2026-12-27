#!/usr/bin/env python3
"""
Genera el CV en formato Harvard clásico (`cv/CV.qmd` en español y `cv/CV_en.qmd` en inglés)
junto con `cv/projects.bib` y `cv/publications.bib` a partir de `data/profile.yaml`,
`data/projects.json` y `data/academic.json`.

Características del formato Harvard:
- Una sola columna, sin fotografía (estándar ATS e internacional).
- Encabezado centrado con nombre en mayúsculas y línea de contacto limpia.
- Secciones en orden Harvard: Educación -> Experiencia (método STAR/XYZ con métricas) ->
  Proyectos -> Publicaciones -> Liderazgo -> Habilidades -> Reconocimientos.
- Privacidad por diseño: por defecto omite teléfonos, dirección exacta, promedios privados
  y teléfonos de referencias. Con `--private` (solo local) combina `cv/private.local.yaml`.

Uso:
    python3 scripts/build_cv.py
    python3 scripts/build_cv.py --private --render
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = ROOT / "data" / "profile.yaml"
PROJECTS_PATH = ROOT / "data" / "projects.json"
ACADEMIC_PATH = ROOT / "data" / "academic.json"
CV_DIR = ROOT / "cv"
PRIVATE_PATH = CV_DIR / "private.local.yaml"


def bib_key(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]+", "_", value.lower()).strip("_") or "item"


def build_projects_bib(projects: list[dict[str, Any]], author_name: str) -> str:
    entries: list[str] = []
    for p in projects:
        if not p.get("include_in_cv"):
            continue
        url = p.get("live_url") or p.get("repo_url") or ""
        title = p["title"].replace("{", "").replace("}", "")
        desc = p["description_es"].replace("{", "").replace("}", "")
        year = (p.get("pushed_at") or "2026")[:4]
        key = bib_key(p["slug"])
        entries.append(
            f"@misc{{{key},\n"
            f"  author = {{{{{author_name}}}}},\n"
            f"  title = {{{{{title}: {desc}}}}},\n"
            f"  year = {{{year}}},\n"
            f"  url = {{{url}}},\n"
            f"  note = {{{p.get('source', 'GitHub')}}}\n"
            f"}}\n"
        )
    return "\n".join(entries)


def build_publications_bib(works: list[dict[str, Any]], fallback_author: str) -> str:
    entries: list[str] = []
    for w in works:
        title = w["title"].replace("{", "").replace("}", "")
        authors = " and ".join(w.get("authors") or [fallback_author])
        year = w.get("year") or "2026"
        key = bib_key(f"{year}_{title[:32]}")
        doi_line = f"  doi = {{{w['doi']}}},\n" if w.get("doi") else ""
        url_line = f"  url = {{{w['url']}}},\n" if w.get("url") else ""
        entries.append(
            f"@misc{{{key},\n"
            f"  author = {{{authors}}},\n"
            f"  title = {{{{{title}}}}},\n"
            f"  year = {{{year}}},\n"
            f"  publisher = {{{w.get('venue') or 'ORCID'}}},\n"
            f"{doi_line}{url_line}"
            f"}}\n"
        )
    return "\n".join(entries)


def harvard_frontmatter(profile: dict[str, Any], private: dict[str, Any] | None) -> list[str]:
    person = profile["person"]
    links = profile["links"]
    priv_person = (private or {}).get("person", {})

    address = priv_person.get("address") or person["location"]
    email = priv_person.get("email") or person["email_public"]
    phone = priv_person.get("phone")

    fm = [
        "---",
        "format:",
        "  pdf:",
        "    template: harvard-cv.tex",
        "    pdf-engine: pdflatex",
        f'author: "{person["full_name"]}"',
        f'address: "{address}"',
        f'email: "{email}"',
    ]
    if phone:
        fm.append(f'phone: "{phone}"')
    fm += [
        f'web: "{person["domain"]}"',
        f'github: "{person["handle"]}"',
        f'linkedin: "{person["handle"]}"',
        f'orcid: "{links["orcid"]}"',
        "fontsize: 10.5pt",
        "---",
        "",
    ]
    return fm


def render_harvard_es(
    profile: dict[str, Any],
    projects: list[dict[str, Any]],
    works: list[dict[str, Any]],
    private: dict[str, Any] | None = None,
) -> str:
    priv_gpa = (private or {}).get("education_gpa", {})
    priv_refs = (private or {}).get("reference_contacts", {})

    lines = harvard_frontmatter(profile, private)
    lines.append("<!-- CV en formato Harvard generado automáticamente por scripts/build_cv.py -->")
    lines.append("")

    # 1. Educación (primero en formato Harvard universitario)
    lines.append("# Educación")
    lines.append("")
    for edu in profile.get("education", []):
        lines.append(f"**{edu['institution']}** \\hfill {edu['location']}  ")
        gpa = priv_gpa.get(edu["id"])
        deg = f"*{edu['degree_es']}*" + (f" · {gpa}" if gpa else "")
        lines.append(f"{deg} \\hfill {edu['period_es']}")
        lines.append("")
        for h in edu.get("highlights_es", []):
            lines.append(f"- {h}")
        lines.append("")

    # 2. Experiencia (STAR / XYZ con métricas)
    lines.append("# Experiencia")
    lines.append("")
    for exp in profile.get("experience", []):
        lines.append(f"**{exp['organization']}** \\hfill {exp['location']}  ")
        lines.append(f"*{exp['role_es']}* \\hfill {exp['period_es']}")
        lines.append("")
        for h in exp.get("highlights_es", []):
            lines.append(f"- {h}")
        lines.append("")

    # 3. Proyectos seleccionados (ordenados de más reciente a más antiguo)
    cv_projects = [p for p in projects if p.get("include_in_cv")][:10]
    lines.append("# Proyectos Seleccionados")
    lines.append("")
    for p in cv_projects:
        url = p.get("live_url") or p.get("repo_url") or ""
        year = (p.get("pushed_at") or "")[:4]
        lines.append(f"**[{p['title']}]({url})** \\hfill {year}")
        lines.append("")
        lines.append(f"- {p['description_es']}")
        lines.append("")

    # 4. Publicaciones y Conjuntos de Datos (ORCID · OpenAlex)
    if works:
        lines.append("# Publicaciones y Conjuntos de Datos")
        lines.append("")
        for w in works:
            doi_str = f" · [DOI: {w['doi']}]({w['doi_url']})" if w.get("doi") else ""
            lines.append(f"**{w['title']}** — {w.get('venue') or 'ORCID'}{doi_str} \\hfill {w.get('year') or ''}")
            lines.append("")

    # 5. Liderazgo y Actividades
    lines.append("# Liderazgo y Actividades")
    lines.append("")
    for item in profile.get("leadership", []):
        lines.append(f"**{item['organization']}** \\hfill {item['location']}  ")
        lines.append(f"*{item['role_es']}* \\hfill {item['period_es']}")
        lines.append("")
        for h in item.get("highlights_es", []):
            lines.append(f"- {h}")
        lines.append("")

    # 6. Habilidades e Idiomas
    lines.append("# Habilidades e Idiomas")
    lines.append("")
    for sk in profile.get("skills", []):
        lines.append(f"**{sk['category_es']}:** {', '.join(sk['items'])}.  ")
    lines.append("")

    # 7. Reconocimientos
    lines.append("# Reconocimientos")
    lines.append("")
    for aw in [a for a in profile.get("awards", []) if a.get("featured")]:
        lines.append(f"**{aw['title_es']}** — {aw['issuer']} \\hfill {aw['date_es']}  ")
    lines.append("")

    # 8. Referencias (solo cuando se compila con --private o nota estándar)
    if priv_refs:
        lines.append("# Referencias")
        lines.append("")
        for ref in profile.get("references", []):
            contact = priv_refs.get(ref["id"])
            tel = f" · {contact['phone_display']}" if (contact and contact.get("phone_display")) else ""
            lines.append(f"**{ref['name']}** — {ref['role_es']} ({ref['institution']}){tel}  ")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_harvard_en(
    profile: dict[str, Any],
    projects: list[dict[str, Any]],
    works: list[dict[str, Any]],
    private: dict[str, Any] | None = None,
) -> str:
    priv_gpa = (private or {}).get("education_gpa", {})
    lines = harvard_frontmatter(profile, private)
    lines.append("<!-- Classic Harvard Resume auto-generated by scripts/build_cv.py -->")
    lines.append("")

    lines.append("# Education")
    lines.append("")
    for edu in profile.get("education", [])[:2]:
        lines.append(f"**{edu['institution']}** \\hfill {edu['location']}  ")
        gpa = priv_gpa.get(edu["id"])
        deg = f"*{edu['degree_en']}*" + (f" · {gpa}" if gpa else "")
        lines.append(f"{deg} \\hfill {edu['period_en']}")
        lines.append("")
        for h in edu.get("highlights_en", []):
            lines.append(f"- {h}")
        lines.append("")

    lines.append("# Experience")
    lines.append("")
    for exp in profile.get("experience", []):
        lines.append(f"**{exp['organization']}** \\hfill {exp['location']}  ")
        lines.append(f"*{exp['role_en']}* \\hfill {exp['period_en']}")
        lines.append("")
        for h in exp.get("highlights_en", []):
            lines.append(f"- {h}")
        lines.append("")

    cv_projects = [p for p in projects if p.get("include_in_cv")][:8]
    lines.append("# Selected Projects")
    lines.append("")
    for p in cv_projects:
        url = p.get("live_url") or p.get("repo_url") or ""
        year = (p.get("pushed_at") or "")[:4]
        lines.append(f"**[{p['title']}]({url})** \\hfill {year}")
        lines.append("")
        lines.append(f"- {p['description_en']}")
        lines.append("")

    if works:
        lines.append("# Publications & Datasets")
        lines.append("")
        for w in works:
            doi_str = f" · [DOI: {w['doi']}]({w['doi_url']})" if w.get("doi") else ""
            lines.append(f"**{w['title']}** — {w.get('venue') or 'ORCID'}{doi_str} \\hfill {w.get('year') or ''}")
            lines.append("")

    lines.append("# Leadership & Activities")
    lines.append("")
    for item in profile.get("leadership", []):
        lines.append(f"**{item['organization']}** \\hfill {item['location']}  ")
        lines.append(f"*{item['role_en']}* \\hfill {item['period_en']}")
        lines.append("")
        for h in item.get("highlights_en", []):
            lines.append(f"- {h}")
        lines.append("")

    lines.append("# Skills & Languages")
    lines.append("")
    for sk in profile.get("skills", []):
        lines.append(f"**{sk['category_en']}:** {', '.join(sk['items'])}.  ")
    lines.append("")

    lines.append("# Honors & Awards")
    lines.append("")
    for aw in [a for a in profile.get("awards", []) if a.get("featured")]:
        lines.append(f"**{aw['title_en']}** — {aw['issuer']} \\hfill {aw['date_en']}  ")
    lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Genera archivos Quarto CV en formato Harvard.")
    parser.add_argument("--private", action="store_true", help="Combina cv/private.local.yaml para uso local (gitignored).")
    parser.add_argument("--render", action="store_true", help="Ejecuta `quarto render` si Quarto está instalado.")
    args = parser.parse_args()

    profile = yaml.safe_load(PROFILE_PATH.read_text(encoding="utf-8"))
    projects_data = json.loads(PROJECTS_PATH.read_text(encoding="utf-8")) if PROJECTS_PATH.exists() else {"projects": []}
    academic_data = json.loads(ACADEMIC_PATH.read_text(encoding="utf-8")) if ACADEMIC_PATH.exists() else {"works": []}
    projects = projects_data.get("projects", [])
    works = academic_data.get("works", [])

    CV_DIR.mkdir(parents=True, exist_ok=True)
    (CV_DIR / "projects.bib").write_text(build_projects_bib(projects, profile["person"]["display_name"]), encoding="utf-8")
    (CV_DIR / "publications.bib").write_text(build_publications_bib(works, profile["person"]["full_name"]), encoding="utf-8")

    (CV_DIR / "CV.qmd").write_text(render_harvard_es(profile, projects, works, private=None), encoding="utf-8")
    (CV_DIR / "CV_en.qmd").write_text(render_harvard_en(profile, projects, works, private=None), encoding="utf-8")
    targets = [CV_DIR / "CV.qmd", CV_DIR / "CV_en.qmd"]
    print(f"Generated Harvard-format cv/CV.qmd, cv/CV_en.qmd, cv/projects.bib, and cv/publications.bib ({len(works)} works).")

    if args.private:
        if not PRIVATE_PATH.exists():
            print(f"Warning: {PRIVATE_PATH} not found. Copy cv/private.example.yaml to cv/private.local.yaml first.")
        else:
            private_data = yaml.safe_load(PRIVATE_PATH.read_text(encoding="utf-8")) or {}
            priv_es = CV_DIR / "CV_private.qmd"
            priv_en = CV_DIR / "CV_private_en.qmd"
            priv_es.write_text(render_harvard_es(profile, projects, works, private=private_data), encoding="utf-8")
            priv_en.write_text(render_harvard_en(profile, projects, works, private=private_data), encoding="utf-8")
            targets = [priv_es, priv_en]
            print("Generated local-only Harvard cv/CV_private.qmd and cv/CV_private_en.qmd (gitignored).")

    if args.render:
        if not shutil.which("quarto"):
            print("Quarto CLI no está instalado en este entorno. Ejecuta `quarto render cv/CV.qmd` localmente.")
            return 0
        for qmd in targets:
            print(f"Rendering {qmd.name} with Quarto...")
            subprocess.run(["quarto", "render", qmd.name], cwd=CV_DIR, check=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
