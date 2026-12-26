# andreschirinos.com — Sitio Personal, Catálogo Vivo y Generador de CV

Repositorio fuente de [**www.andreschirinos.com**](https://www.andreschirinos.com/), diseñado con una arquitectura de **fuente única de verdad** sin información confidencial expuesta:

- **`data/profile.yaml`**: información pública estructurada (trayectoria, formación, habilidades, liderazgo, logros y referencias públicas sin teléfonos).
- **`data/projects_config.yaml`**: reglas de descubrimiento y curación de proyectos de GitHub (`andres-chirinos`, `datosbolivia`, `sociest`, `clubalgoritmos`).
- **`data/projects.json`** + **`assets/screenshots/*.webp`**: catálogo y capturas de pantalla reales en vivo, sincronizados automáticamente cada mes mediante GitHub Actions + Playwright.
- **`site/`** + **`scripts/build_site.py`**: generador del sitio estático (`dist/` → `gh-pages`), incluyendo portafolio interactivo y versión web imprimible del CV en `/cv/`.
- **`cv/`** + **`scripts/build_cv.py`**: generador modular de `cv/CV.qmd` (ES), `cv/CV_en.qmd` (EN) y `cv/projects.bib` compatible con `quarto-cv`.
- **`profile-readme/README.md`** + **`scripts/build_readme.py`**: generador del README de perfil para [`andres-chirinos/andres-chirinos`](https://github.com/andres-chirinos/andres-chirinos).

## Uso local

```bash
pip install -r requirements.txt
playwright install chromium

# 1. Sincronizar proyectos desde GitHub y capturar vistas previas en WebP
python3 scripts/sync_projects.py

# 2. Regenerar CV público (Quarto), README de perfil y sitio web estático
python3 scripts/build_cv.py
python3 scripts/build_readme.py
python3 scripts/build_site.py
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

1. Consulta los repositorios públicos con URL o GitHub Pages y captura nuevas vistas previas WebP con Playwright.
2. Actualiza `data/projects.json`, `cv/CV.qmd`, `cv/CV_en.qmd`, `cv/projects.bib` y `profile-readme/README.md`.
3. Compila y despliega `dist/` en `gh-pages` conservando el dominio personalizado `www.andreschirinos.com`.
4. *(Opcional)* Si defines el secreto `PROFILE_REPO_TOKEN` en el repositorio, sincroniza automáticamente `profile-readme/README.md` hacia `andres-chirinos/andres-chirinos`.
