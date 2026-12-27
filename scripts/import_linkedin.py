#!/usr/bin/env python3
"""
Importador local y seguro desde la exportación oficial de datos de LinkedIn.

Por qué es local y no un scraper en GitHub Actions:
- LinkedIn bloquea bots/scrapers sin sesión (HTTP 999 / authwall / CAPTCHA) y
  restringe su API oficial de perfil/experiencia a socios autorizados.
- En cambio, cualquier usuario puede descargar en 1 minuto su exportación oficial
  en LinkedIn: Configuración y privacidad -> Privacidad de los datos -> Obtener una
  copia de tus datos (selecciona Positions, Education, Certifications, Skills, Honors).

Este script lee ese archivo ZIP (o carpeta descomprimida), filtra estrictamente
cualquier campo confidencial y muestra o fusiona las novedades en `data/profile.yaml`.

Uso:
    python3 scripts/import_linkedin.py /ruta/a/Basic_LinkedInDataExport.zip
    python3 scripts/import_linkedin.py /ruta/a/Basic_LinkedInDataExport.zip --apply
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import zipfile
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = ROOT / "data" / "profile.yaml"


def read_csv_from_source(source: Path, filename: str) -> list[dict[str, str]]:
    if source.is_file() and source.suffix.lower() == ".zip":
        with zipfile.ZipFile(source, "r") as zf:
            matches = [n for n in zf.namelist() if Path(n).name.lower() == filename.lower()]
            if not matches:
                return []
            raw = zf.read(matches[0]).decode("utf-8-sig", errors="ignore")
            return list(csv.DictReader(io.StringIO(raw)))
    if source.is_dir():
        for path in source.rglob("*"):
            if path.is_file() and path.name.lower() == filename.lower():
                with path.open("r", encoding="utf-8-sig", errors="ignore") as f:
                    return list(csv.DictReader(f))
    return []


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "item"


def format_period(start: str, end: str) -> str:
    s = (start or "").strip()
    e = (end or "").strip()
    if s and e:
        return f"{s} – {e}"
    if s:
        return f"{s} – En curso"
    return e or "Actualidad"


def main() -> int:
    parser = argparse.ArgumentParser(description="Importa novedades públicas desde una exportación oficial de LinkedIn.")
    parser.add_argument("source", type=Path, help="Ruta al .zip o carpeta extraída de LinkedIn Data Export.")
    parser.add_argument("--apply", action="store_true", help="Aplica los cambios en data/profile.yaml (sin --apply solo muestra vista previa).")
    args = parser.parse_args()

    if not args.source.exists():
        print(f"Error: no existe {args.source}")
        return 1

    profile = yaml.safe_load(PROFILE_PATH.read_text(encoding="utf-8"))

    existing_exp = {
        (e.get("organization", "").lower(), e.get("role_es", "").lower())
        for e in profile.get("experience", [])
    }
    existing_training = {t.get("title", "").lower() for t in profile.get("training", [])}
    existing_awards = {a.get("title_es", "").lower() for a in profile.get("awards", [])}

    positions = read_csv_from_source(args.source, "Positions.csv")
    certifications = read_csv_from_source(args.source, "Certifications.csv")
    honors = read_csv_from_source(args.source, "Honors.csv")

    new_exp: list[dict[str, Any]] = []
    for row in positions:
        org = (row.get("Company Name") or "").strip()
        role = (row.get("Title") or "").strip()
        if not org or not role:
            continue
        if (org.lower(), role.lower()) in existing_exp:
            continue
        desc = (row.get("Description") or "").strip()
        bullets = [line.lstrip("•-* ").strip() for line in desc.splitlines() if line.strip()] or [
            f"Rol desempeñado en {org}."
        ]
        period = format_period(row.get("Started On", ""), row.get("Finished On", ""))
        new_exp.append(
            {
                "id": slugify(f"{org}-{role}")[:40],
                "organization": org,
                "location": (row.get("Location") or profile["person"]["location"]).strip(),
                "role_es": role,
                "role_en": role,
                "period_es": period,
                "period_en": period.replace("En curso", "Present"),
                "highlights_es": bullets[:4],
                "highlights_en": bullets[:4],
            }
        )

    new_certs: list[dict[str, Any]] = []
    for row in certifications:
        name = (row.get("Name") or "").strip()
        authority = (row.get("Authority") or "").strip()
        if not name or name.lower() in existing_training:
            continue
        new_certs.append(
            {
                "title": name,
                "issuer": authority or "Certificación",
                "location": "Virtual",
                "date": (row.get("Started On") or "").strip() or "Reciente",
            }
        )

    new_honors: list[dict[str, Any]] = []
    for row in honors:
        title = (row.get("Title") or "").strip()
        if not title or title.lower() in existing_awards:
            continue
        issued = (row.get("Issued On") or "").strip() or "Reciente"
        new_honors.append(
            {
                "title_es": title,
                "title_en": title,
                "issuer": (row.get("Issuer") or "Reconocimiento").strip(),
                "location": profile["person"]["location"],
                "date_es": issued,
                "date_en": issued,
                "featured": False,
            }
        )

    print(
        f"Novedades detectadas desde LinkedIn: "
        f"{len(new_exp)} experiencias, {len(new_certs)} certificaciones, {len(new_honors)} reconocimientos."
    )
    for item in new_exp:
        print(f"  + [Experiencia] {item['organization']} — {item['role_es']} ({item['period_es']})")
    for item in new_certs:
        print(f"  + [Certificación] {item['title']} — {item['issuer']} ({item['date']})")
    for item in new_honors:
        print(f"  + [Reconocimiento] {item['title_es']} — {item['issuer']} ({item['date_es']})")

    if not args.apply:
        print("\nModo vista previa (--dry-run). Ejecuta con `--apply` para escribir en data/profile.yaml.")
        return 0

    if new_exp:
        profile["experience"] = new_exp + profile.get("experience", [])
    if new_certs:
        profile["training"] = new_certs + profile.get("training", [])
    if new_honors:
        profile["awards"] = new_honors + profile.get("awards", [])

    PROFILE_PATH.write_text(yaml.safe_dump(profile, sort_keys=False, allow_unicode=True), encoding="utf-8")
    print(f"Actualizado {PROFILE_PATH}. Ahora ejecuta `python3 scripts/build_cv.py && python3 scripts/build_site.py`.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
