# 2026-12-14 D-09 Hooks portables y codificación única de la salida de git

Estado: aceptada. Origen: respuesta del responsable del proyecto a los Bloques 0 y 1 (2026-12-14).

## Contexto
`core.hooksPath=/dev/null` (gitops.py:20) no es una ruta nativa de Windows. `text=True` sin `encoding` (gitops.py:30; common.py:206-208; guardia.py:18; demo.py:75) usa la codificación local y puede lanzar excepciones (H-13).

## Decisión
- `core.hooksPath` apunta a una carpeta vacía creada dentro de `workdir()`.
- Un único helper de git que pide bytes y decodifica con `utf-8` y `errors="replace"`. Sustituye las cuatro llamadas.
- En `main()` se reconfiguran stdout y stderr con `encoding="utf-8"`, `errors="replace"` cuando existe `reconfigure`.

## Motivo
Salida y rutas idénticas en Windows, macOS y Linux.

## Consecuencias
- Se verifica en el CI (decisión D-10).
