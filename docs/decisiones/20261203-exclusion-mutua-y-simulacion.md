# 2026-12-03 Exclusión mutua, simulación de integración y punta de la rama en el cierre

Estado: aceptada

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
- La simulación audita el resultado de la integración solo en su pre-chequeo. Auditar el árbol combinado completo, con clasificación de hallazgos por origen (B o main), queda pendiente.
- Un hallazgo que solo exista en código de `main` no se puede corregir desde `B`; el informe debe distinguirlo cuando se implemente la clasificación.
