#!/usr/bin/env python3
"""
Sincroniza producción académica y afiliaciones públicas desde:
1. ORCID Public API (https://pub.orcid.org/v3.0/<orcid>/record) — abierto, sin API key.
2. OpenAlex API (https://api.openalex.org/authors/<id>) — perfil gratuito + enriquecimiento
   de obras por DOI (gratuito) y búsqueda opcional con `OPENALEX_API_KEY`.

Escribe `data/academic.json`, ordenado de más reciente a más antiguo.

Uso:
    python3 scripts/sync_academic.py
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = ROOT / "data" / "profile.yaml"
OUTPUT_PATH = ROOT / "data" / "academic.json"

TYPE_LABELS_ES = {
    "preprint": "Preprint",
    "data-set": "Dataset",
    "dataset": "Dataset",
    "journal-article": "Artículo",
    "article": "Artículo",
    "conference-paper": "Ponencia",
    "book-chapter": "Capítulo",
    "report": "Reporte",
    "software": "Software",
}


def http_get_json(url: str, headers: dict[str, str] | None = None) -> Any:
    req_headers = {
        "Accept": "application/json",
        "User-Agent": "andres-chirinos-portfolio-sync/1.0 (https://www.andreschirinos.com/)",
    }
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def normalize_doi(raw: str | None) -> str | None:
    if not raw:
        return None
    doi = raw.strip()
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi, flags=re.IGNORECASE)
    return doi.lower() if doi else None


def parse_orcid_date(date_obj: dict[str, Any] | None) -> str:
    if not date_obj:
        return ""
    y = ((date_obj.get("year") or {}).get("value") or "").strip()
    m = ((date_obj.get("month") or {}).get("value") or "").strip()
    d = ((date_obj.get("day") or {}).get("value") or "").strip()
    if not y:
        return ""
    if m and d:
        return f"{y}-{m.zfill(2)}-{d.zfill(2)}"
    if m:
        return f"{y}-{m.zfill(2)}"
    return y


def date_sort_key(date_str: str) -> str:
    if not date_str:
        return "0000-00-00"
    parts = date_str.split("-")
    y = parts[0].zfill(4)
    m = parts[1].zfill(2) if len(parts) > 1 else "00"
    d = parts[2].zfill(2) if len(parts) > 2 else "00"
    return f"{y}-{m}-{d}"


def fetch_orcid_record(orcid_id: str) -> dict[str, Any]:
    url = f"https://pub.orcid.org/v3.0/{orcid_id}/record"
    data = http_get_json(url)
    acts = data.get("activities-summary") or {}

    works: list[dict[str, Any]] = []
    for group in (acts.get("works") or {}).get("group") or []:
        summaries = group.get("work-summary") or []
        if not summaries:
            continue
        ws = summaries[0]
        title = (((ws.get("title") or {}).get("title") or {}).get("value") or "").strip()
        if not title:
            continue

        doi = None
        for ext in (ws.get("external-ids") or {}).get("external-id") or []:
            if (ext.get("external-id-type") or "").lower() == "doi":
                doi = normalize_doi(ext.get("external-id-value"))
                if doi:
                    break

        pub_date = parse_orcid_date(ws.get("publication-date"))
        work_type = (ws.get("type") or "other").lower()
        venue = ((ws.get("journal-title") or {}).get("value") or "").strip()
        work_url = ((ws.get("url") or {}).get("value") or "").strip()
        if not venue and work_url:
            if "kaggle.com" in work_url:
                venue = "Kaggle"
            elif "zenodo.org" in work_url:
                venue = "Zenodo"
        if not work_url and doi:
            work_url = f"https://doi.org/{doi}"

        works.append(
            {
                "title": title,
                "type": work_type,
                "type_label_es": TYPE_LABELS_ES.get(work_type, work_type.replace("-", " ").title()),
                "publication_date": pub_date,
                "year": pub_date[:4] if pub_date else "",
                "venue": venue or "ORCID",
                "doi": doi,
                "doi_url": f"https://doi.org/{doi}" if doi else None,
                "url": work_url or (f"https://doi.org/{doi}" if doi else None),
                "openalex_url": None,
                "cited_by_count": None,
                "authors": [],
                "sources": ["ORCID"],
            }
        )

    def extract_affiliations(section_key: str, summary_key: str) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for g in (acts.get(section_key) or {}).get("affiliation-group") or []:
            summaries = g.get("summaries") or []
            if not summaries or summary_key not in summaries[0]:
                continue
            s = summaries[0][summary_key]
            out.append(
                {
                    "organization": ((s.get("organization") or {}).get("name") or "").strip(),
                    "role": (s.get("role-title") or "").strip(),
                    "department": (s.get("department-name") or "").strip(),
                    "start_date": parse_orcid_date(s.get("start-date")),
                    "end_date": parse_orcid_date(s.get("end-date")) or "Presente",
                }
            )
        out.sort(key=lambda x: date_sort_key(x["start_date"]), reverse=True)
        return out

    person = data.get("person") or {}
    keywords = [k.get("content") for k in (person.get("keywords") or {}).get("keyword") or [] if k.get("content")]

    return {
        "orcid_id": orcid_id,
        "orcid_url": f"https://orcid.org/{orcid_id}",
        "keywords": keywords,
        "works": works,
        "employments": extract_affiliations("employments", "employment-summary"),
        "educations": extract_affiliations("educations", "education-summary"),
        "memberships": extract_affiliations("memberships", "membership-summary"),
    }


def fetch_openalex(openalex_id: str, existing_works: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    api_key = os.environ.get("OPENALEX_API_KEY", "").strip()
    key_q = f"&api_key={urllib.parse.quote(api_key)}" if api_key else ""
    key_first = f"?api_key={urllib.parse.quote(api_key)}" if api_key else ""

    author_summary: dict[str, Any] = {
        "id": openalex_id,
        "url": f"https://openalex.org/authors/{openalex_id}",
        "works_count": None,
        "cited_by_count": None,
        "h_index": None,
        "affiliations": [],
        "topics": [],
    }

    # 1. Singleton author GET (siempre gratuito en OpenAlex)
    try:
        oa = http_get_json(f"https://api.openalex.org/authors/{openalex_id}{key_first}")
        author_summary.update(
            {
                "display_name": oa.get("display_name"),
                "works_count": oa.get("works_count"),
                "cited_by_count": oa.get("cited_by_count"),
                "h_index": (oa.get("summary_stats") or {}).get("h_index"),
                "affiliations": [
                    a.get("institution", {}).get("display_name")
                    for a in (oa.get("affiliations") or [])
                    if (a.get("institution") or {}).get("display_name")
                ],
                "topics": [
                    t.get("display_name")
                    for t in (oa.get("topics") or [])[:6]
                    if t.get("display_name")
                ],
            }
        )
        print(f"  [ok] OpenAlex author {openalex_id}: works_count={author_summary['works_count']}, cited_by={author_summary['cited_by_count']}")
    except Exception as exc:
        print(f"  [warn] OpenAlex author fetch failed: {exc}")

    # 2. Enriquecer obras de ORCID mediante singleton GET por DOI (siempre gratuito)
    works_by_doi: dict[str, dict[str, Any]] = {}
    works_by_title: dict[str, dict[str, Any]] = {}
    merged = list(existing_works)

    for w in merged:
        if w.get("doi"):
            works_by_doi[w["doi"]] = w
        works_by_title[re.sub(r"\W+", "", w["title"].lower())] = w

    for w in merged:
        doi = w.get("doi")
        if not doi:
            continue
        doi_encoded = urllib.parse.quote(f"https://doi.org/{doi}", safe=":/")
        try:
            oa_work = http_get_json(f"https://api.openalex.org/works/{doi_encoded}{key_first}")
            w["openalex_url"] = oa_work.get("id")
            w["cited_by_count"] = oa_work.get("cited_by_count")
            if oa_work.get("publication_date") and len(oa_work["publication_date"]) > len(w.get("publication_date", "")):
                w["publication_date"] = oa_work["publication_date"]
                w["year"] = oa_work["publication_date"][:4]
            authors = [
                (a.get("author") or {}).get("display_name")
                for a in (oa_work.get("authorships") or [])
                if (a.get("author") or {}).get("display_name")
            ]
            if authors:
                w["authors"] = authors
            venue = ((oa_work.get("primary_location") or {}).get("source") or {}).get("display_name")
            if venue and w.get("venue") in ("", "ORCID"):
                w["venue"] = venue
            if "OpenAlex" not in w["sources"]:
                w["sources"].append("OpenAlex")
            print(f"  [ok] OpenAlex DOI enriched: {doi} (citations={w['cited_by_count']})")
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                print(f"  [info] OpenAlex DOI {doi}: HTTP {exc.code}")
        except Exception as exc:
            print(f"  [info] OpenAlex DOI {doi}: {exc}")

    # 3. Intentar listar todas las obras del autor desde OpenAlex (descubre obras aún no cargadas a ORCID)
    try:
        oa_works_url = (
            f"https://api.openalex.org/works?filter=authorships.author.id:{openalex_id}"
            f"&sort=publication_date:desc&per-page=50{key_q}"
        )
        oa_list = http_get_json(oa_works_url)
        for item in oa_list.get("results") or []:
            title = (item.get("title") or "").strip()
            if not title:
                continue
            doi = normalize_doi(item.get("doi"))
            norm_title = re.sub(r"\W+", "", title.lower())
            existing = (works_by_doi.get(doi) if doi else None) or works_by_title.get(norm_title)
            authors = [
                (a.get("author") or {}).get("display_name")
                for a in (item.get("authorships") or [])
                if (a.get("author") or {}).get("display_name")
            ]
            venue = ((item.get("primary_location") or {}).get("source") or {}).get("display_name") or "OpenAlex"
            landing = (item.get("primary_location") or {}).get("landing_page_url") or (item.get("open_access") or {}).get("oa_url")
            pub_date = item.get("publication_date") or (str(item.get("publication_year")) if item.get("publication_year") else "")
            if existing:
                existing["openalex_url"] = item.get("id")
                existing["cited_by_count"] = item.get("cited_by_count")
                if authors:
                    existing["authors"] = authors
                if pub_date and len(pub_date) > len(existing.get("publication_date", "")):
                    existing["publication_date"] = pub_date
                    existing["year"] = pub_date[:4]
                if "OpenAlex" not in existing["sources"]:
                    existing["sources"].append("OpenAlex")
            else:
                wtype = (item.get("type") or "article").lower()
                new_work = {
                    "title": title,
                    "type": wtype,
                    "type_label_es": TYPE_LABELS_ES.get(wtype, wtype.replace("-", " ").title()),
                    "publication_date": pub_date,
                    "year": pub_date[:4] if pub_date else "",
                    "venue": venue,
                    "doi": doi,
                    "doi_url": f"https://doi.org/{doi}" if doi else None,
                    "url": landing or (f"https://doi.org/{doi}" if doi else item.get("id")),
                    "openalex_url": item.get("id"),
                    "cited_by_count": item.get("cited_by_count"),
                    "authors": authors,
                    "sources": ["OpenAlex"],
                }
                merged.append(new_work)
                if doi:
                    works_by_doi[doi] = new_work
                works_by_title[norm_title] = new_work
        print(f"  [ok] OpenAlex works list synced ({len(oa_list.get('results') or [])} items).")
    except urllib.error.HTTPError as exc:
        print(f"  [info] OpenAlex works filter skipped (HTTP {exc.code}; define OPENALEX_API_KEY para mayor cuota).")
    except Exception as exc:
        print(f"  [info] OpenAlex works filter skipped: {exc}")

    # Ordenar estrictamente de más reciente a más antiguo
    merged.sort(key=lambda w: (date_sort_key(w.get("publication_date", "")), w["title"].lower()), reverse=True)
    return author_summary, merged


def main() -> int:
    profile = yaml.safe_load(PROFILE_PATH.read_text(encoding="utf-8"))
    links = profile.get("links") or {}
    orcid_id = links.get("orcid")
    openalex_id = links.get("openalex_id")

    orcid_data: dict[str, Any] = {"works": [], "employments": [], "educations": [], "memberships": [], "keywords": []}
    if orcid_id:
        print(f"Fetching ORCID record {orcid_id}...")
        try:
            orcid_data = fetch_orcid_record(orcid_id)
            print(
                f"  [ok] ORCID: {len(orcid_data['works'])} works, "
                f"{len(orcid_data['employments'])} employments, "
                f"{len(orcid_data['educations'])} educations."
            )
        except Exception as exc:
            print(f"  [warn] ORCID fetch failed: {exc}")

    openalex_author: dict[str, Any] = {}
    works = orcid_data["works"]
    if openalex_id:
        print(f"Fetching OpenAlex profile {openalex_id}...")
        openalex_author, works = fetch_openalex(openalex_id, works)

    payload = {
        "synced_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "synced_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "orcid": {
            "id": orcid_id,
            "url": f"https://orcid.org/{orcid_id}" if orcid_id else None,
            "keywords": orcid_data.get("keywords", []),
            "employments": orcid_data.get("employments", []),
            "educations": orcid_data.get("educations", []),
            "memberships": orcid_data.get("memberships", []),
        },
        "openalex": openalex_author,
        "works_count": len(works),
        "works": works,
    }

    OUTPUT_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT_PATH} ({len(works)} publications/datasets).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
