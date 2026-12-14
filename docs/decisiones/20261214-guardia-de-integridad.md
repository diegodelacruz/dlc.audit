# 2026-12-14 P5: guardia de integridad de la evaluación de juicio (H-11)

Estado: aceptada. Origen: Respuesta del responsable del proyecto a la verificación Bloque 0 (2026-12-14).

## Decisión
Se añade el comando `python -m dlc_audit guardia antes|despues <hallazgos.json> --repo <Ruta>`. El orquestador lo ejecuta antes de delegar el juicio y después. Compara `git status --porcelain` del objetivo y de dlc.audit. `validate` falla si la guardia detectó cambios o si falta `despues`. El subagente `dlc-auditor` pierde `Bash`: la validación la ejecuta el orquestador.

## Límites (declarados)
La guardia **no ve** escrituras fuera del clon, ni en archivos ignorados por git, ni cambios que el subagente haga y deshaga antes de `despues`. Reduce el riesgo; no lo elimina.

## Pruebas
`tests/test_h11_guardia.py`.
