# andreschirinos.com — Sitio Personal, Catálogo Vivo, ORCID/OpenAlex y Generador de CV

Repositorio fuente de [**www.andreschirinos.com**](https://www.andreschirinos.com/), diseñado con una arquitectura de **fuente única de verdad** sin información confidencial expuesta:

- **`data/profile.yaml`**: información pública estructurada (trayectoria, formación, habilidades, liderazgo, logros y referencias públicas sin teléfonos).
- **`data/projects_config.yaml`**: reglas de descubrimiento y curación de proyectos de GitHub (`andres-chirinos`, `datosbolivia`, `sociest`, `clubalgoritmos`).
- **`data/projects.json`** + **`assets/screenshots/*.webp`**: catálogo ordenado **de más reciente a más antiguo** con capturas reales en vivo, sincronizado cada mes mediante GitHub Actions + Playwright.
- **`data/academic.json`**: publicaciones, datasets, DOIs y temas de investigación sincronizados automáticamente desde **ORCID** (`0009-0004-1628-6135`) y **OpenAlex** (`A5132619105`).
- **`site/`** + **`scripts/build_site.py`**: generador del sitio estático (`dist/` → `gh-pages`), incluyendo portafolio interactivo, sección de publicaciones y CV web imprimible en `/cv/`.
- **`cv/`** + **`scripts/build_cv.py`**: generador modular de `cv/CV.qmd` (ES), `cv/CV_en.qmd` (EN), `cv/projects.bib` y `cv/publications.bib` compatible con `quarto-cv`.
- **`profile-readme/README.md`** + **`scripts/build_readme.py`**: generador del README de perfil para [`andres-chirinos/andres-chirinos`](https://github.com/andres-chirinos/andres-chirinos).
- **`scripts/import_linkedin.py`**: importador local y seguro desde la exportación oficial de datos de LinkedIn (sin scraping frágil).

## Uso local

```bash
pip install -r requirements.txt
playwright install chromium

# 1. Sincronizar proyectos de GitHub (con capturas) y publicaciones de ORCID + OpenAlex
python3 scripts/sync_projects.py
python3 scripts/sync_academic.py

# 2. Regenerar CV público (Quarto), README de perfil y sitio web estático
python3 scripts/build_cv.py
python3 scripts/build_readme.py
python3 scripts/build_site.py
```

## Importar novedades desde LinkedIn (local y seguro)

LinkedIn bloquea scrapers automáticos en CI y restringe su API de perfil a socios empresariales. Para mantener sincronizada tu trayectoria desde LinkedIn sin depender de scraping:

1. En LinkedIn ve a **Configuración y privacidad → Privacidad de los datos → Obtener una copia de tus datos** y descarga tu archivo ZIP (`Positions`, `Certifications`, `Honors`).
2. Previsualiza y aplica las novedades públicas en `data/profile.yaml`:

```bash
python3 scripts/import_linkedin.py ~/Descargas/Basic_LinkedInDataExport.zip
python3 scripts/import_linkedin.py ~/Descargas/Basic_LinkedInDataExport.zip --apply
```

## Compilar CV privado localmente (sin exponer datos sensibles)

El repositorio público excluye teléfonos, dirección exacta, promedios académicos y contactos directos de referencias. Para generar tu PDF privado localmente:

```bash
cp cv/private.example.yaml cv/private.local.yaml
# Edita cv/private.local.yaml (ignorado automáticamente por .gitignore)
python3 scripts/build_cv.py --private --render
```

## Automatización mensual

El flujo [`.github/workflows/monthly-sync.yml`](.github/workflows/monthly-sync.yml) se ejecuta el día 1 de cada mes (o manualmente desde *Actions*):

1. Consulta GitHub, ordena los proyectos del más reciente al más antiguo y captura nuevas vistas previas WebP con Playwright.
2. Consulta **ORCID** y **OpenAlex** para actualizar `data/academic.json` (opcionalmente puedes añadir un secreto gratuito `OPENALEX_API_KEY` para ampliar cuota de descubrimiento de obras aún no cargadas a ORCID).
3. Actualiza `cv/CV.qmd`, `cv/CV_en.qmd`, `cv/projects.bib`, `cv/publications.bib` y `profile-readme/README.md`.
4. Compila y despliega `dist/` en `gh-pages` conservando el dominio personalizado `www.andreschirinos.com`.
5. *(Opcional)* Si defines el secreto `PROFILE_REPO_TOKEN`, sincroniza automáticamente `profile-readme/README.md` hacia `andres-chirinos/andres-chirinos`.
