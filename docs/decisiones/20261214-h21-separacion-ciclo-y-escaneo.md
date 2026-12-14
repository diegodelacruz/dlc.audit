# 2026-12-14 H-21: la orquestación del ciclo y de scan salen de __main__.py y scan.py

Estado: aceptada. Origen: pendiente de H-21 y respuesta del responsable al Bloque 2 (punto de control 1, 2026-12-14).

## Contexto
`__main__.py` mezclaba la CLI con todos los comandos del ciclo (27 funciones). `scan.py` mezclaba los detectores con la orquestación del escaneo (`run_scan`, excepciones). El modo local necesita tocar esas orquestaciones sin mezclarlas con las reglas.

## Decisión
- `dlc_audit/ciclo.py`: comandos del ciclo (`cmd_*`, `auditor_errors`, `destino_baseline`, `_integration_run` y helpers).
- `dlc_audit/escaneo.py`: `run_scan`, `active_exceptions` y `apply_exceptions`.
- `dlc_audit/__main__.py`: solo el analizador de argumentos y `main()`.
- `dlc_audit/scan.py`: solo detectores, reglas y `DETECTORS`.
- Refactor sin cambio de comportamiento. Se verificó con la suite completa y con la salida de `scan` sobre un repositorio de prueba fijo, idéntica byte a byte antes y después.
- Las pruebas importan desde los módulos nuevos; los parches de `auditor_errors` apuntan a `dlc_audit.ciclo`.

## Motivo
Separar responsabilidades antes de añadir el modo local (H-21 y el encargo de este bloque).

## Consecuencias
- `validate.py` importa `apply_exceptions` desde `escaneo`.
- Los parches de prueba se actualizaron al módulo donde vive el código. No se relajó ninguna aserción.
