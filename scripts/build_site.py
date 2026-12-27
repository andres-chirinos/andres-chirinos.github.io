#!/usr/bin/env python3
"""
Compila el sitio web estático en `dist/` a partir de:
- `data/profile.yaml`
- `data/projects.json`
- `site/*.j2`, `site/styles.css`, `site/app.js`
- `assets/img/` y `assets/screenshots/`

Preserva automáticamente `CNAME` (`www.andreschirinos.com`) y `.nojekyll` para GitHub Pages.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = ROOT / "data" / "profile.yaml"
PROJECTS_PATH = ROOT / "data" / "projects.json"
ACADEMIC_PATH = ROOT / "data" / "academic.json"
SITE_SRC = ROOT / "site"
ASSETS_SRC = ROOT / "assets"
DIST_DIR = ROOT / "dist"


def main() -> int:
    profile = yaml.safe_load(PROFILE_PATH.read_text(encoding="utf-8"))
    projects_payload = json.loads(PROJECTS_PATH.read_text(encoding="utf-8"))
    academic_payload = (
        json.loads(ACADEMIC_PATH.read_text(encoding="utf-8"))
        if ACADEMIC_PATH.exists()
        else {"works": [], "works_count": 0, "orcid": {}, "openalex": {}}
    )
    projects = projects_payload.get("projects", [])
    cv_projects = [p for p in projects if p.get("include_in_cv")][:16]

    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    (DIST_DIR / "assets").mkdir(parents=True, exist_ok=True)
    (DIST_DIR / "cv").mkdir(parents=True, exist_ok=True)

    # Copy static assets
    shutil.copy2(SITE_SRC / "styles.css", DIST_DIR / "assets" / "styles.css")
    shutil.copy2(SITE_SRC / "app.js", DIST_DIR / "assets" / "app.js")
    if (ASSETS_SRC / "img").exists():
        shutil.copytree(ASSETS_SRC / "img", DIST_DIR / "assets" / "img", dirs_exist_ok=True)
    if (ASSETS_SRC / "screenshots").exists():
        shutil.copytree(ASSETS_SRC / "screenshots", DIST_DIR / "assets" / "screenshots", dirs_exist_ok=True)

    env = Environment(
        loader=FileSystemLoader(str(SITE_SRC)),
        autoescape=select_autoescape(["html", "j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )

    context = {
        "profile": profile,
        "projects": projects,
        "cv_projects": cv_projects,
        "projects_meta": projects_payload,
        "academic": academic_payload,
    }

    index_html = env.get_template("index.html.j2").render(**context)
    (DIST_DIR / "index.html").write_text(index_html, encoding="utf-8")

    cv_html = env.get_template("cv.html.j2").render(**context)
    (DIST_DIR / "cv" / "index.html").write_text(cv_html, encoding="utf-8")

    # Export public JSON catalogs for machine-readability / integrations
    shutil.copy2(PROJECTS_PATH, DIST_DIR / "projects.json")
    if ACADEMIC_PATH.exists():
        shutil.copy2(ACADEMIC_PATH, DIST_DIR / "academic.json")

    # GitHub Pages custom domain + disable Jekyll processing
    (DIST_DIR / "CNAME").write_text(f"{profile['person']['domain']}\n", encoding="utf-8")
    (DIST_DIR / ".nojekyll").write_text("", encoding="utf-8")

    print(
        f"Built static site in {DIST_DIR} "
        f"({len(projects)} projects, {academic_payload.get('works_count', 0)} works, CNAME={profile['person']['domain']})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
