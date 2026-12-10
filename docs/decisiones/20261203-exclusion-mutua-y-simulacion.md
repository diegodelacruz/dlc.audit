# 2026-12-03 Exclusión mutua, simulación de integración y punta de la rama en el cierre

Estado: aceptada. Anotación (2026-12-10): precisada por `20261210-simulacion-en-reauditoria-y-arbol-combinado.md` (simulación también en la reauditoría y árbol combinado conservado).

## Contexto

Una rama `B` se audita para integrarla a `main`, y el integrador la corrige directamente sobre `B`. Sin reglas explícitas, la auditoría podía aprobar un commit que ya no era la punta de la rama, y una `B` atrasada respecto a `main` podía aprobarse sin reflejar lo que llegaría a `main`.

## Decisión

1. **Exclusión mutua (regla 12 de `AGENTS.md`).** Mientras se audita una rama, nadie la modifica. Mientras el integrador la corrige, no se audita.
2. **Autorización explícita:** el integrador puede trabajar directamente sobre la rama auditada, salvo que el usuario indique otra (excepción a la regla 2, aprobada por el usuario el 2026-12-03).
3. **Solo lo commiteado.** Lo no commiteado no se audita y hace el informe no reproducible.
4. **Punta declarada.** El cierre declara `head_revision`. `closure` comprueba que sea la punta actual de la rama en el remoto y rechaza el cierre si cambió. Un cierre que declare una rama de auditoría se rechaza.
5. **Simulación antes de auditar.** `simulate` integra `base + rama` en un directorio temporal, sin escribir en el origen:
   - Si la rama está atrasada respecto a `base`, `simulate` se detiene (código `2`), no genera ningún run, informa al usuario y pide confirmación. Solo con su confirmación se audita con `--allow-behind`, y el resultado es informativo y no se publica.
   - Un conflicto de integración exige ramas divergentes, es decir, una rama atrasada. Por eso se detecta solo con `--allow-behind`.
   - La aprobación vale mientras el resultado de `base + rama` no cambie. Si `main` avanza, se repite el pre-chequeo.
6. **Borrar la rama.** Tras integrarla, el auditor sugiere al usuario que borre la rama. Nunca lo hace por su cuenta.

## Motivo

Las ramas cambian durante la auditoría. Sin exclusión mutua y sin comprobar la punta, el dictamen describe un commit que el integrador ya superó.

## Consecuencias

- `closure` consulta el remoto (`git ls-remote`). Sin remoto accesible, la comprobación de punta no se puede hacer y debe quedar como limitación del informe.
- Implementado: `simulate --scan` audita el árbol combinado `main + B` y cada hallazgo indica su `origen`: `rama` (archivo que `B` modifica) o `base` (heredado de `main`). Los de `base` son informativos: no bloquean el dictamen, no van a los prompts de corrección ni a la checklist, y el informe los muestra en una sección aparte (`dlc_audit/common.py`, `dlc_audit/__main__.py`, `dlc_audit/render.py`, `docs/contrato-salida.md`).
- Un hallazgo que solo exista en código de `main` no se puede corregir desde `B`; por eso se clasifica como `base` y no se exige al integrador.
- Nota (2026-12-03): las reglas nuevas `TRN-010`, `SKL-017` y `PYT-008` pasaron a severidad `low` (versión 1.1.0): son observaciones no bloqueantes hasta validarlas contra repositorios reales (`CHANGELOG.md`).
