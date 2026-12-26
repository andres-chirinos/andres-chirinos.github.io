# Generador de CV Reproducible (Quarto)

Este directorio genera el **Currículum Vitae** en español (`CV.qmd`) e inglés (`CV_en.qmd`) a partir de la misma fuente estructurada que alimenta el sitio web personal y el README de perfil:

- [`../data/profile.yaml`](../data/profile.yaml): trayectoria, formación, habilidades, liderazgo, logros y referencias públicas.
- [`../data/projects.json`](../data/projects.json): catálogo de proyectos sincronizado automáticamente cada mes desde GitHub.

## Privacidad por diseño

El repositorio público **no contiene** teléfonos personales, dirección exacta, promedios privados ni teléfonos de referencias.

Para compilar localmente tu versión completa (privada) en PDF con `quarto-cv`:

1. Copia la plantilla local (ignorada automáticamente por `.gitignore`):

   ```bash
   cp cv/private.example.yaml cv/private.local.yaml
   ```

2. Edita `cv/private.local.yaml` con tus datos privados locales.
3. Regenera y compila con Quarto:

   ```bash
   python3 scripts/build_cv.py --private --render
   ```

Para generar únicamente la versión pública (apta para compartir en web):

```bash
python3 scripts/build_cv.py --render
```
