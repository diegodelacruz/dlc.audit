# 2026-12-10 Simulación en cada ronda y árbol combinado conservado

Estado: aceptada (P16, P17, P2 y P3 del ciclo auditor-integrador). Precisa `20261203-exclusion-mutua-y-simulacion.md` y el punto 4 de `20261204-solo-lo-subido-al-remoto.md`, que siguen vigentes en lo demás.

## Contexto

Diagnóstico del 2026-12-10 (D1, D2, D9 y sorpresas S1 y S2):

- `simulate` fallaba sobre el clon que deja `fetch` cuando la rama solo existe en el remoto: al clonar un clon solo se copian sus ramas locales (`gitops.py`, `_resolve_branch`).
- El árbol combinado se borraba al terminar y `target.path` del run apuntaba a `"(local)"` o al checkout actual del origen, no a lo auditado: ni el evaluador de juicio ni `validate` podían leerlo.
- `simulate` no aceptaba `--baseline`: un run de integración siempre era ronda 1. La skill `reaudit` usaba `scan --baseline`, sin simulación, y los hallazgos heredados de `main` perdían el `origen` y pasaban a bloquear.
- `origen` se asignaba en `simulate`, antes de la evaluación de juicio: los hallazgos de juicio nunca lo recibían.

## Decisión

1. **P16.** `simulate` resuelve las ramas en este orden: las ramas de seguimiento remoto del origen (lo subido al remoto), las ramas del origen y, por último, una rama local. Funciona sobre el clon de `fetch`.
2. **P17.** El árbol combinado se conserva en el directorio de trabajo (`<workdir>/integracion/<repo>/<sello>/<repo>/`) durante el ciclo, y `target.path` apunta a él. Su remoto `origin` es la URL real del repositorio, para que `publish` cree la rama `audit/<run_id>` en el repositorio auditado. `purge <repo>` lo elimina.
3. **P2.** `simulate` acepta `--baseline`. El run sale como ronda N+1, con `baseline_run_id`. La skill `reaudit` repite la simulación contra la misma base cuando el baseline tiene `integration`; si no la tiene y la rama no es la principal, simula contra la rama principal.
4. **P3.** `integration.branch_files` (archivos que aporta la rama) se guarda en el run. `validate --assign-ids` asigna `origen` a **todos** los hallazgos, incluidos los de juicio, después de la evaluación.

Lo decide el responsable del proyecto en la conversación del 2026-12-10.

## Motivo

Sin simulación en la ronda 2 y sin `origen` en los hallazgos de juicio, el código heredado de `main` bloqueaba la rama del integrador, que no lo había tocado: era una causa directa del círculo vicioso entre auditor e integrador.

## Consecuencias

- `dlc_audit/gitops.py` (`simulate_integration`), `dlc_audit/__main__.py` (`cmd_simulate`, `_integration_run`, `purge`), `dlc_audit/validate.py`.
- Pruebas: `tests/test_simulacion_ciclo.py`.
- El árbol combinado ocupa disco hasta `purge`.
