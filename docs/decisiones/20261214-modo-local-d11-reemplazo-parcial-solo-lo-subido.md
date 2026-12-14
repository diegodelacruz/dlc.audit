# 2026-12-14 D-11 Reemplazo parcial de 20261204-solo-lo-subido-al-remoto para el modo local

Estado: aceptada. Origen: respuesta del responsable del proyecto a los Bloques 0 y 1 (2026-12-14).

## Contexto
La decisión 20261204 exige que `scan` audite solo lo commiteado y subido al remoto, y rechaza las carpetas locales.

## Decisión
- Para el **modo local** se reemplaza: se audita un commit de un repositorio git local, sin push (L2, ajustada en `20261214-modo-local-l2-cambios-sin-commit.md`).
- Para el **modo remoto** la decisión 20261204 sigue vigente.
- La decisión 20261204 no se borra. Se anota aquí el reemplazo parcial.

## Motivo
El modo local necesita auditar el repositorio del usuario sin remoto (L6).

## Consecuencias
- AGENTS.md (§2 reglas 1, 2, 11; §4) y `docs/protocolo.md` se ajustan en el Bloque 3.
