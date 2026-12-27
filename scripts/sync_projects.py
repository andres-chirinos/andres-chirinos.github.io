#!/usr/bin/env python3
"""
Sincroniza proyectos públicos de GitHub (repositorios con URL o GitHub Pages +
repositorios comunitarios seleccionados), enriquece metadatos y captura vistas
previas reales en WebP usando Playwright.

Uso:
    python3 scripts/sync_projects.py
    python3 scripts/sync_projects.py --skip-screenshots
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
SCREENSHOTS_DIR = ROOT / "assets" / "screenshots"
CONFIG_PATH = DATA_DIR / "projects_config.yaml"
OUTPUT_PATH = DATA_DIR / "projects.json"

ERROR_TITLE_MARKERS = (
    "site not found",
    "page not found",
    "404 not found",
    "there isn't a github pages site here",
    "404 ·",
    "this site can't be reached",
)


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.lower()).strip("-")
    return slug or "project"


def gh_api_json(endpoint: str, paginate: bool = False) -> Any:
    """Llama a la API REST de GitHub usando GITHUB_TOKEN o el CLI `gh` como respaldo."""
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token or not shutil.which("gh"):
        return _urllib_github_get(endpoint, token=token, paginate=paginate)

    cmd = ["gh", "api", endpoint]
    if paginate:
        cmd.append("--paginate")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"gh api {endpoint} failed: {proc.stderr.strip()}")
    raw = proc.stdout.strip()
    if not raw:
        return []
    if paginate:
        # `gh api --paginate` concatenates JSON arrays like `[...][...]`
        decoder = json.JSONDecoder()
        items: list[Any] = []
        idx = 0
        while idx < len(raw):
            while idx < len(raw) and raw[idx].isspace():
                idx += 1
            if idx >= len(raw):
                break
            chunk, end = decoder.raw_decode(raw, idx)
            if isinstance(chunk, list):
                items.extend(chunk)
            else:
                items.append(chunk)
            idx = end
        return items
    return json.loads(raw)


def _urllib_github_get(endpoint: str, token: str | None, paginate: bool) -> Any:
    base = f"https://api.github.com/{endpoint.lstrip('/')}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "andres-chirinos-portfolio-sync/1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    results: list[Any] = []
    url: str | None = base
    while url:
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
                link = resp.headers.get("Link", "")
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"GitHub API HTTP {exc.code} for {url}") from exc

        if not paginate:
            return payload
        if isinstance(payload, list):
            results.extend(payload)
        else:
            results.append(payload)

        next_match = re.search(r'<([^>]+)>;\s*rel="next"', link)
        url = next_match.group(1) if next_match else None
    return results


def fetch_readme_summary(full_name: str) -> str | None:
    """Extrae el primer párrafo descriptivo limpio del README.md si falta descripción."""
    try:
        data = gh_api_json(f"repos/{full_name}/readme")
    except Exception:
        return None
    content = data.get("content") if isinstance(data, dict) else None
    if not content:
        return None
    try:
        text = base64.b64decode(content).decode("utf-8", errors="ignore")
    except Exception:
        return None

    # Strip YAML frontmatter if present
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            fm = parts[1]
            m = re.search(r'^\s*description:\s*["\']?(.+?)["\']?\s*$', fm, re.MULTILINE)
            if m:
                return m.group(1).strip()
            text = parts[2]

    in_code = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not line:
            continue
        if line.startswith(("#", "![", "[![", "<", "|", "---", "***", ">")):
            continue
        # Clean markdown syntax
        clean = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
        clean = re.sub(r"[*_`]+", "", clean).strip()
        if len(clean) >= 28:
            return clean[:220].rstrip(" ,;:") + ("…" if len(clean) > 220 else "")
    return None


def normalize_live_url(
    repo: dict[str, Any],
    primary_owner: str,
    custom_domain: str,
    override_url: str | None = None,
) -> str | None:
    if override_url:
        return override_url.strip()

    owner = (repo.get("owner") or {}).get("login", "")
    name = repo.get("name", "")
    hp = (repo.get("homepage") or "").strip()

    if hp and ("deprecated" in hp.lower() or " " in hp):
        hp = ""
    if hp and not re.match(r"^https?://", hp, re.IGNORECASE):
        hp = f"https://{hp}"

    # Ignore homepages that just point back to the root personal site
    if hp.rstrip("/") in ("https://andreschirinos.com", "http://andreschirinos.com", "https://www.andreschirinos.com", "http://www.andreschirinos.com"):
        hp = ""

    if hp:
        # Upgrade personal domain or github.io to canonical HTTPS custom domain
        if hp.startswith("http://www.andreschirinos.com/"):
            hp = "https://" + hp[len("http://"):]
        if hp.startswith(f"https://{primary_owner}.github.io/") and owner.lower() == primary_owner.lower():
            suffix = hp[len(f"https://{primary_owner}.github.io/"):]
            hp = f"{custom_domain.rstrip('/')}/{suffix}"
        if hp.startswith("http://datosbolivia.github.io/"):
            hp = "https://" + hp[len("http://"):]
        return hp

    if repo.get("has_pages"):
        if owner.lower() == primary_owner.lower():
            return f"{custom_domain.rstrip('/')}/{name}/"
        return f"https://{owner}.github.io/{name}/"

    return None


def infer_category(repo: dict[str, Any], description: str) -> str:
    text = " ".join(
        [
            repo.get("full_name", ""),
            description,
            " ".join(repo.get("topics") or []),
            repo.get("language") or "",
        ]
    ).lower()
    if any(k in text for k in ("charla", "conocimiento", "competitive", "cuaderno", "islp", "sociest")):
        return "Comunidad y Educación"
    if any(k in text for k in ("observatorio", "dashboard", "monitor", "visor", "portales", "elecciones", "ciencia", "turisbol", "pasajes", "p2p", "usdt")):
        return "Observatorios y Dashboards"
    if any(k in text for k in ("odkn", "datamesh", "datos", "censo", "ine", "bcb", "seprec", "sismo", "gtfs", "normas", "anh", "asfi", "obscd", "inmobiliaria", "air-quality", "crawl")):
        return "Datos Abiertos y ODKN"
    return "Ingeniería y Herramientas"


def pretty_title(repo_name: str) -> str:
    cleaned = repo_name.replace("-", " ").replace("_", " ").strip()
    if not cleaned:
        return repo_name
    return cleaned[0].upper() + cleaned[1:]


def capture_screenshots(projects: list[dict[str, Any]]) -> None:
    """Captura vistas previas WebP (960x600) de los sitios vivos usando Playwright."""
    from playwright.sync_api import sync_playwright

    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    executable_path = None
    for candidate in ("/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser"):
        if Path(candidate).exists():
            executable_path = candidate
            break

    with sync_playwright() as p:
        launch_kwargs: dict[str, Any] = {
            "headless": True,
            "args": [
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--hide-scrollbars",
            ],
        }
        if executable_path:
            # Prefer Playwright bundled chromium if installed; fallback to system Chrome
            try:
                browser = p.chromium.launch(**launch_kwargs)
            except Exception:
                launch_kwargs["executable_path"] = executable_path
                browser = p.chromium.launch(**launch_kwargs)
        else:
            browser = p.chromium.launch(**launch_kwargs)

        context = browser.new_context(
            viewport={"width": 1280, "height": 800},
            device_scale_factor=1.5,
            color_scheme="light",
            locale="es-BO",
            ignore_https_errors=True,
            user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
        )

        for project in projects:
            live_url = project.get("live_url")
            if not live_url or project.get("skip_screenshot"):
                project["screenshot"] = None
                project["live_status"] = "external" if live_url else "none"
                continue

            slug = project["slug"]
            out_file = SCREENSHOTS_DIR / f"{slug}.webp"
            rel_path = f"assets/screenshots/{slug}.webp"
            page = context.new_page()
            try:
                resp = page.goto(live_url, wait_until="domcontentloaded", timeout=22000)
                status = resp.status if resp else 0
                try:
                    page.wait_for_load_state("networkidle", timeout=6500)
                except Exception:
                    pass
                page.wait_for_timeout(1200)

                title = (page.title() or "").strip().lower()
                body_sample = ""
                try:
                    body_sample = (page.inner_text("body") or "")[:400].lower()
                except Exception:
                    pass

                is_error_page = (
                    (status >= 400)
                    or any(m in title for m in ERROR_TITLE_MARKERS)
                    or ("there isn't a github pages site here" in body_sample)
                    or ("gone to sleep due to inactivity" in body_sample)
                    or ("wake it back up" in body_sample)
                    or ("wake this app back up" in body_sample)
                )

                if is_error_page:
                    print(f"  [skip-error] {slug}: HTTP {status} title={title!r} ({live_url})")
                    project["live_status"] = "unreachable"
                    if out_file.exists():
                        out_file.unlink()
                    project["screenshot"] = None
                else:
                    png_bytes = page.screenshot(type="png", full_page=False)
                    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
                    img = img.resize((960, 600), Image.Resampling.LANCZOS)
                    img.save(out_file, "WEBP", quality=82, method=6)
                    project["screenshot"] = rel_path
                    project["live_status"] = "live"
                    project["captured_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
                    size_kb = out_file.stat().st_size / 1024
                    print(f"  [ok] {slug}: {size_kb:.1f} KB <- {live_url}")
            except Exception as exc:
                print(f"  [warn] {slug}: {type(exc).__name__}: {str(exc)[:100]} ({live_url})")
                project["live_status"] = "unreachable"
                project["screenshot"] = rel_path if out_file.exists() else None
            finally:
                page.close()

        context.close()
        browser.close()


def cleanup_stale_screenshots(projects: list[dict[str, Any]]) -> None:
    if not SCREENSHOTS_DIR.exists():
        return
    keep = {Path(p["screenshot"]).name for p in projects if p.get("screenshot")}
    for file in SCREENSHOTS_DIR.glob("*.webp"):
        if file.name not in keep:
            file.unlink()
            print(f"  [cleanup] removed stale screenshot {file.name}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Sincroniza proyectos de GitHub y captura screenshots.")
    parser.add_argument("--skip-screenshots", action="store_true", help="No ejecutar Playwright; conservar capturas existentes.")
    parser.add_argument("--limit", type=int, default=0, help="Limitar cantidad de capturas (útil para pruebas).")
    parser.add_argument("--only", nargs="*", default=[], help="Capturar solo los slugs indicados.")
    args = parser.parse_args()

    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    primary_owner: str = config["primary_owner"]
    custom_domain: str = config["custom_pages_domain"]
    exclude: set[str] = {r.lower() for r in config.get("exclude_repos", [])}
    overrides: dict[str, dict[str, Any]] = config.get("overrides", {})
    extra_repos: list[str] = config.get("extra_repos", [])
    external_projects: list[dict[str, Any]] = config.get("external_projects", [])

    print(f"Fetching public repositories for {primary_owner}...")
    owner_repos = gh_api_json(f"users/{primary_owner}/repos?type=owner&per_page=100&sort=pushed", paginate=True)

    selected: dict[str, dict[str, Any]] = {}
    for repo in owner_repos:
        full_name = repo.get("full_name", "")
        if not full_name or full_name.lower() in exclude:
            continue
        if repo.get("fork") or repo.get("archived") or repo.get("private"):
            continue
        ov = overrides.get(full_name, {})
        live_url = normalize_live_url(repo, primary_owner, custom_domain, ov.get("live_url"))
        if live_url or full_name in extra_repos:
            selected[full_name] = repo

    # Fetch extra repos (community orgs + featured non-pages repos)
    for full_name in extra_repos:
        if full_name in selected or full_name.lower() in exclude:
            continue
        try:
            repo = gh_api_json(f"repos/{full_name}")
            if not repo.get("private"):
                selected[full_name] = repo
        except Exception as exc:
            print(f"  [warn] Could not fetch {full_name}: {exc}")

    projects: list[dict[str, Any]] = []
    for full_name, repo in selected.items():
        ov = overrides.get(full_name, {})
        live_url = normalize_live_url(repo, primary_owner, custom_domain, ov.get("live_url"))

        desc_es = ov.get("description_es") or (repo.get("description") or "").strip()
        if not desc_es:
            desc_es = fetch_readme_summary(full_name) or f"Repositorio abierto {full_name}."
        desc_en = ov.get("description_en") or (repo.get("description") or "").strip() or desc_es

        slug = slugify(full_name.replace(f"{primary_owner}/", ""))
        category = ov.get("category") or infer_category(repo, desc_es)
        owner_login = (repo.get("owner") or {}).get("login", primary_owner)
        existing_shot = SCREENSHOTS_DIR / f"{slug}.webp"

        projects.append(
            {
                "id": full_name,
                "slug": slug,
                "owner": owner_login,
                "repo_name": repo.get("name", ""),
                "title": ov.get("title") or pretty_title(repo.get("name", full_name)),
                "category": category,
                "description_es": desc_es,
                "description_en": desc_en,
                "live_url": live_url,
                "repo_url": repo.get("html_url"),
                "language": repo.get("language") or "Web",
                "topics": list(dict.fromkeys((repo.get("topics") or []) + ov.get("topics", []))),
                "stars": int(repo.get("stargazers_count") or 0),
                "pushed_at": (repo.get("pushed_at") or "")[:10],
                "featured": bool(ov.get("featured", False)),
                "include_in_cv": bool(ov.get("include_in_cv", False)),
                "skip_screenshot": bool(ov.get("skip_screenshot", False)),
                "source": "GitHub",
                "screenshot": f"assets/screenshots/{slug}.webp" if existing_shot.exists() else None,
                "live_status": "live" if (live_url and existing_shot.exists()) else ("none" if not live_url else "pending"),
            }
        )

    # Append curated external projects
    for ext in external_projects:
        slug = ext.get("slug") or slugify(ext["id"])
        existing_shot = SCREENSHOTS_DIR / f"{slug}.webp"
        projects.append(
            {
                "id": ext["id"],
                "slug": slug,
                "owner": ext.get("source", "Web"),
                "repo_name": ext["id"],
                "title": ext["title"],
                "category": ext["category"],
                "description_es": ext["description_es"],
                "description_en": ext.get("description_en", ext["description_es"]),
                "live_url": ext.get("live_url"),
                "repo_url": ext.get("repo_url"),
                "language": ext.get("language", "Web"),
                "topics": ext.get("topics", []),
                "stars": 0,
                "pushed_at": ext.get("updated_at") or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                "featured": bool(ext.get("featured", False)),
                "include_in_cv": bool(ext.get("include_in_cv", False)),
                "skip_screenshot": bool(ext.get("skip_screenshot", False)),
                "source": ext.get("source", "Web"),
                "screenshot": f"assets/screenshots/{slug}.webp" if existing_shot.exists() else None,
                "live_status": "external" if ext.get("skip_screenshot") else ("live" if existing_shot.exists() else "pending"),
            }
        )

    # Ordenar estrictamente de más reciente a más antiguo (fecha de último push/actualización descendente)
    projects.sort(
        key=lambda p: (
            -(int(p["pushed_at"].replace("-", "")) if p.get("pushed_at") else 0),
            0 if p.get("live_url") else 1,
            p["title"].lower(),
        )
    )

    print(f"Discovered {len(projects)} projects ({sum(1 for p in projects if p.get('live_url'))} with live URL).")

    if not args.skip_screenshots:
        if args.only:
            only_set = set(args.only)
            target = [p for p in projects if p["slug"] in only_set]
        else:
            target = projects[: args.limit] if args.limit > 0 else projects
        print("Capturing live screenshots with Playwright...")
        capture_screenshots(target)
        cleanup_stale_screenshots(projects)

    # Remove internal helper key before writing JSON
    for p in projects:
        p.pop("skip_screenshot", None)

    summary = {
        "synced_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "synced_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "primary_owner": primary_owner,
        "total_public_repos": len(owner_repos),
        "catalog_count": len(projects),
        "live_count": sum(1 for p in projects if p.get("live_url")),
        "screenshots_count": sum(1 for p in projects if p.get("screenshot")),
        "categories": config.get("categories", []),
        "projects": projects,
    }

    OUTPUT_PATH.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT_PATH} ({summary['catalog_count']} projects, {summary['screenshots_count']} screenshots).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
