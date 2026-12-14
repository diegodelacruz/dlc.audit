# 2026-12-14 D-10 Workflow de CI con matriz de sistemas y versiones de Python

Estado: aceptada. Origen: respuesta del responsable del proyecto a los Bloques 0 y 1 (2026-12-14).

## Contexto
El repositorio no tiene CI. Las pruebas deben ejecutarse en Windows, macOS y Linux.

## Decisión
- Archivo `.github/workflows/pruebas.yml`.
- Matriz: `windows-latest`, `macos-latest`, `ubuntu-latest` por Python `3.11` y `3.x` (la estable más reciente).
- Pasos: checkout, setup-python, `git --version` y `python -m unittest discover -s tests`.
- Permisos de solo lectura (`contents: read`), sin secretos y sin ejecutar nada de repositorios externos.
- **Acciones fijadas por SHA de commit completo**, con la versión en comentario (por ejemplo `# v4`). No se usan etiquetas `@v4`/`@v5`. Los SHA se obtienen de la publicación oficial de cada acción en el momento de crear el archivo (Bloque 4) **[No verificado]** hasta entonces.

## Motivo
Reproducibilidad y menor superficie de riesgo en la cadena de suministro.

## Consecuencias
- El workflow se crea en el Bloque 4, no en el Bloque 2.
- **[No verificado]**: configuración de `core.autocrlf` en los runners de Windows; se comprueba en la primera ejecución.
