# 2026-12-14 Q8: H-12 y H-13 se difieren al modo local (multiplataforma)

Estado: aceptada. Origen: Respuesta del responsable del proyecto a la verificación Bloque 0 (2026-12-14).

## Decisión
H-12 (clones temporales fuera de `workdir` en Windows) y H-13 (codificación de la salida de git en Windows) **no se corrigen en esta rama**. Se tratan en el desarrollo del modo local multiplataforma.

## Motivo
Requieren ejecutar en Windows, que no está disponible en esta verificación. Son [Inferencial] hasta probarlos.

## Alcance ampliado (Bloque 0)
H-12 también afecta a `simulate` sin `--scan` (`gitops.py`). H-13 incluye `common._git` y `demo.py`. Ambos quedan anotados para ese desarrollo.
