#!/usr/bin/env python3
"""
Genera `cv/CV.qmd` (español), `cv/CV_en.qmd` (inglés) y `cv/projects.bib`
a partir de `data/profile.yaml` y `data/projects.json`.

Seguridad y privacidad:
- Por defecto genera la versión PÚBLICA (sin teléfonos, sin dirección exacta,
  sin promedios privados ni teléfonos de referencias).
- Con `--private` (solo uso local), combina adicionalmente `cv/private.local.yaml`
  (ignorado por .gitignore) y escribe `cv/CV_private.qmd` / `cv/CV_private_en.qmd`
  para que nunca se filtre información confidencial en Git.

Uso:
    python3 scripts/build_cv.py
    python3 scripts/build_cv.py --private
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


def latex_escape(text: str) -> str:
    """Escapa caracteres especiales de LaTeX para tablas y bloques crudos."""
    replacements = {
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
    }
    out = text
    for k, v in replacements.items():
        out = out.replace(k, v)
    return out


def bib_key(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]+", "_", value.lower()).strip("_") or "proj"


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


def render_cv_es(
    profile: dict[str, Any],
    projects: list[dict[str, Any]],
    works: list[dict[str, Any]],
    private: dict[str, Any] | None = None,
) -> str:
    person = profile["person"]
    links = profile["links"]
    priv_person = (private or {}).get("person", {})
    priv_gpa = (private or {}).get("education_gpa", {})
    priv_refs = (private or {}).get("reference_contacts", {})

    address = priv_person.get("address") or person["location"]
    email = priv_person.get("email") or person["email_public"]
    phone = priv_person.get("phone")

    lines = [
        "---",
        'title: "CV"',
        "format:",
        "  quarto-cv-pdf: default",
        f'author: "{person["full_name"]}"',
        "date: last-modified",
        f'address: "{address}"',
        f'email: "{email}"',
    ]
    if phone:
        lines.append(f'phone: "{phone}"')
    lines += [
        "fontsize: 10.5pt",
        f'github: "{person["handle"]}"',
        'kaggle: "andreschirinos"',
        f'orcid: "{links["orcid"]}"',
        f'linkedin: "{person["handle"]}"',
        f'web: "{person["domain"]}"',
        "fontawesome: yes",
        "csl: apa-cv.csl",
        "validate-yaml: false",
        "---",
        "",
        "<!-- Archivo generado automáticamente por scripts/build_cv.py desde data/profile.yaml, data/projects.json y data/academic.json -->",
        "",
        "# Resumen",
        "",
        r"\begin{tabular}[t]{p{0.76\textwidth} p{0.20\textwidth}}",
        f"{latex_escape(person['summary_cv_es'])} &",
        rf"\raisebox{{-72pt}}[0pt][0pt]{{\includegraphics[width=0.82\linewidth]{{{person['portrait_cv']}}}}} \\",
        r"\end{tabular}",
        "",
        "# Experiencia Laboral",
        "",
    ]

    for exp in profile.get("experience", []):
        lines.append(f"### {exp['organization']} \\hfill {exp['location']}")
        lines.append(f"{exp['role_es']} \\hfill _{exp['period_es']}_")
        lines.append("")
        for h in exp.get("highlights_es", []):
            lines.append(f"- {h}")
        lines.append("")

    lines.append("# Formación Académica")
    lines.append("")
    for edu in profile.get("education", []):
        lines.append(f"### {edu['institution']} \\hfill {edu['location']}")
        lines.append(f"{edu['degree_es']} \\hfill _{edu['period_es']}_")
        lines.append("")
        gpa = priv_gpa.get(edu["id"])
        if gpa:
            lines.append(f"{gpa}")
            lines.append("")
        for h in edu.get("highlights_es", []):
            lines.append(f"- {h}")
        lines.append("")

    if works:
        lines.append("# Publicaciones y Conjuntos de Datos (ORCID · OpenAlex)")
        lines.append("")
        for w in works:
            venue = w.get("venue") or "ORCID"
            date_lbl = w.get("publication_date") or w.get("year") or ""
            doi_link = f"[DOI:{w['doi']}]({w['doi_url']})" if w.get("doi") else f"[Enlace]({w.get('url', '')})"
            lines.append(f"### {w['title']} \\hfill {w.get('type_label_es', 'Obra')}")
            lines.append(f"{venue} ({date_lbl}) \\hfill {doi_link}")
            lines.append("")

    lines.append("# Habilidades")
    lines.append("")
    lines.append(r"\begin{tabular}{@{} l p{0.74\textwidth} @{}}")
    lines.append(r"\hline")
    for sk in profile.get("skills", []):
        cat = latex_escape(sk["category_es"])
        items = latex_escape(", ".join(sk["items"]))
        lines.append(rf"\textbf{{{cat}}} & {items} \\")
        lines.append(r"\hline")
    lines.append(r"\end{tabular}")
    lines.append("")

    lines.append("# Liderazgo y Actividades Extracurriculares")
    lines.append("")
    for item in profile.get("leadership", []):
        lines.append(f"### {item['organization']} \\hfill {item['location']}")
        lines.append(f"{item['role_es']} \\hfill _{item['period_es']}_")
        lines.append("")
        for h in item.get("highlights_es", []):
            lines.append(f"- {h}")
        lines.append("")

    cv_projects = [p for p in projects if p.get("include_in_cv")]
    lines.append("# Proyectos Destacados")
    lines.append("")
    for p in cv_projects[:18]:
        source = p.get("source", "GitHub")
        link_parts = []
        if p.get("live_url"):
            link_parts.append(f"[Sitio]({p['live_url']})")
        if p.get("repo_url"):
            link_parts.append(f"[Repositorio]({p['repo_url']})")
        links_str = " · ".join(link_parts)
        lines.append(f"### {p['title']} \\hfill {source}")
        lines.append(f"{p['description_es']} \\hfill {links_str}")
        lines.append("")

    lines.append("# Logros y Reconocimientos")
    lines.append("")
    for aw in profile.get("awards", []):
        lines.append(f"### {aw['title_es']} \\hfill {aw['location']}")
        lines.append(f"{aw['issuer']} \\hfill _{aw['date_es']}_")
        lines.append("")

    lines.append("# Formación Adicional")
    lines.append("")
    for tr in profile.get("training", []):
        lines.append(f"### {tr['title']} \\hfill {tr['location']}")
        lines.append(f"{tr['issuer']} \\hfill _{tr['date']}_")
        lines.append("")

    lines.append("# Referencias")
    lines.append("")
    for ref in profile.get("references", []):
        lines.append(f"### {ref['name']}")
        lines.append(f"{ref['role_es']} — {ref['institution']}")
        contact = priv_refs.get(ref["id"])
        if contact and contact.get("phone_display"):
            href = contact.get("phone_href") or contact["phone_display"].replace(" ", "")
            lines.append(f"[{contact['phone_display']}](tel:{href})")
        else:
            lines.append("_Contacto directo disponible a solicitud._")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_cv_en(
    profile: dict[str, Any],
    projects: list[dict[str, Any]],
    works: list[dict[str, Any]],
    private: dict[str, Any] | None = None,
) -> str:
    person = profile["person"]
    links = profile["links"]
    priv_person = (private or {}).get("person", {})
    priv_refs = (private or {}).get("reference_contacts", {})

    address = priv_person.get("address") or person["location"]
    email = priv_person.get("email") or person["email_public"]
    phone = priv_person.get("phone")

    lines = [
        "---",
        'title: "CV"',
        "format:",
        "  quarto-cv-pdf: default",
        f'author: "{person["full_name"]}"',
        "date: last-modified",
        f'address: "{address}"',
        f'email: "{email}"',
    ]
    if phone:
        lines.append(f'phone: "{phone}"')
    lines += [
        "fontsize: 10.5pt",
        f'github: "{person["handle"]}"',
        'kaggle: "andreschirinos"',
        f'orcid: "{links["orcid"]}"',
        f'linkedin: "{person["handle"]}"',
        f'web: "{person["domain"]}"',
        "fontawesome: yes",
        "csl: apa-cv.csl",
        "validate-yaml: false",
        "---",
        "",
        "<!-- Auto-generated by scripts/build_cv.py from data/profile.yaml, data/projects.json, and data/academic.json -->",
        "",
        "# Professional Summary",
        "",
        person["summary_cv_en"],
        "",
        "# Professional Experience",
        "",
    ]

    for exp in profile.get("experience", []):
        lines.append(f"### {exp['organization']} \\hfill {exp['location']}")
        lines.append(f"{exp['role_en']} \\hfill _{exp['period_en']}_")
        lines.append("")
        for h in exp.get("highlights_en", []):
            lines.append(f"- {h}")
        lines.append("")

    lines.append("# Education")
    lines.append("")
    for edu in profile.get("education", [])[:2]:
        lines.append(f"### {edu['institution']} \\hfill {edu['location']}")
        lines.append(f"{edu['degree_en']} \\hfill _{edu['period_en']}_")
        lines.append("")
        for h in edu.get("highlights_en", []):
            lines.append(f"- {h}")
        lines.append("")

    if works:
        lines.append("# Publications & Open Datasets (ORCID · OpenAlex)")
        lines.append("")
        for w in works:
            doi_part = f" | [DOI: {w['doi']}]({w['doi_url']})" if w.get("doi") else ""
            lines.append(f"- **{w['title']}** ({w.get('year') or ''}, {w.get('venue') or 'ORCID'}){doi_part}")
        lines.append("")

    lines.append("# Technical Skills")
    lines.append("")
    for sk in profile.get("skills", []):
        lines.append(f"**{sk['category_en']}**: {', '.join(sk['items'])}.  ")
    lines.append("")

    lines.append("# Leadership")
    lines.append("")
    for item in profile.get("leadership", []):
        lines.append(f"### {item['organization']} \\hfill {item['location']}")
        lines.append(f"{item['role_en']} \\hfill _{item['period_en']}_")
        lines.append("")
        for h in item.get("highlights_es", [])[:1] if not item.get("highlights_en") else item.get("highlights_en", []):
            lines.append(f"- {h}")
        lines.append("")

    cv_projects = [p for p in projects if p.get("include_in_cv")]
    lines.append("# Selected Open-Source & Data Projects")
    lines.append("")
    for p in cv_projects[:12]:
        primary_url = p.get("live_url") or p.get("repo_url") or ""
        short_url = primary_url.replace("https://", "").replace("http://", "").rstrip("/")
        lines.append(f"**{p['title']}** | [{short_url}]({primary_url})")
        lines.append("")
        lines.append(f"- {p['description_en']}")
        lines.append("")

    lines.append("# Honors & Awards")
    lines.append("")
    for aw in [a for a in profile.get("awards", []) if a.get("featured")]:
        lines.append(f"- **{aw['title_en']}** — {aw['issuer']} ({aw['date_en']})")
    lines.append("")

    lines.append("# References")
    lines.append("")
    for ref in profile.get("references", [])[:3]:
        contact = priv_refs.get(ref["id"])
        suffix = f" · {contact['phone_display']}" if (contact and contact.get("phone_display")) else ""
        lines.append(f"- **{ref['name']}** — {ref['role_en']}{suffix}")
    lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Genera archivos Quarto CV desde datos estructurados.")
    parser.add_argument(
        "--private",
        action="store_true",
        help="Combina cv/private.local.yaml y escribe archivos cv/CV_private*.qmd (ignorados por Git).",
    )
    parser.add_argument(
        "--render",
        action="store_true",
        help="Ejecuta `quarto render` si Quarto está instalado localmente.",
    )
    args = parser.parse_args()

    profile = yaml.safe_load(PROFILE_PATH.read_text(encoding="utf-8"))
    projects_data = json.loads(PROJECTS_PATH.read_text(encoding="utf-8")) if PROJECTS_PATH.exists() else {"projects": []}
    academic_data = json.loads(ACADEMIC_PATH.read_text(encoding="utf-8")) if ACADEMIC_PATH.exists() else {"works": []}
    projects = projects_data.get("projects", [])
    works = academic_data.get("works", [])

    CV_DIR.mkdir(parents=True, exist_ok=True)

    # Siempre regeneramos los archivos públicos seguros para Git
    bib_content = build_projects_bib(projects, profile["person"]["display_name"])
    (CV_DIR / "projects.bib").write_text(bib_content, encoding="utf-8")
    pub_bib_content = build_publications_bib(works, profile["person"]["full_name"])
    (CV_DIR / "publications.bib").write_text(pub_bib_content, encoding="utf-8")

    es_public = render_cv_es(profile, projects, works, private=None)
    en_public = render_cv_en(profile, projects, works, private=None)
    (CV_DIR / "CV.qmd").write_text(es_public, encoding="utf-8")
    (CV_DIR / "CV_en.qmd").write_text(en_public, encoding="utf-8")
    targets = [CV_DIR / "CV.qmd", CV_DIR / "CV_en.qmd"]
    print(f"Generated public-safe cv/CV.qmd, cv/CV_en.qmd, cv/projects.bib, and cv/publications.bib ({len(works)} works).")

    if args.private:
        if not PRIVATE_PATH.exists():
            print(f"Warning: {PRIVATE_PATH} not found. Copy cv/private.example.yaml to cv/private.local.yaml first.")
        else:
            private_data = yaml.safe_load(PRIVATE_PATH.read_text(encoding="utf-8")) or {}
            es_priv = render_cv_es(profile, projects, works, private=private_data)
            en_priv = render_cv_en(profile, projects, works, private=private_data)
            priv_es_path = CV_DIR / "CV_private.qmd"
            priv_en_path = CV_DIR / "CV_private_en.qmd"
            priv_es_path.write_text(es_priv, encoding="utf-8")
            priv_en_path.write_text(en_priv, encoding="utf-8")
            targets = [priv_es_path, priv_en_path]
            print("Generated local-only cv/CV_private.qmd and cv/CV_private_en.qmd (gitignored).")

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
