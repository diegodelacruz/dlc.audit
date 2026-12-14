# 2026-12-14 Modo local: prompts y baseline por la CLI; L7 en remoto

Estado: aceptada. Origen: respuesta del responsable al punto de control 3 y a la tanda de cierre (2026-12-14).

## Decisiones
- **Prompts locales.** El integrador local (`templates/prompt-integrador-local.md.tmpl`) no hace push: hace commit en su rama local y comunica el SHA completo con `git rev-parse HEAD`. El prompt de merge local (`templates/prompt-merge-local.md.tmpl`) integra con `git merge --no-ff`, `--squash` o `--ff-only` en el repositorio del usuario, sin `origin`, sin push y sin borrar ramas `audit/*` (no existen en local). El prompt de merge se elige por el modo del run.
- **Baseline local por la CLI.** `baseline <ruta> --run-id <id> --ref <rama>` trae el baseline y las decisiones desde la carpeta persistente del ciclo. Sin `--ref`, sigue leyendo la rama `audit/` del remoto.
- **L7 (D-12, remoto).** Cuando el borrado de ramas es rechazado (o solo se simula), `cleanup` lista las ramas a borrar a mano con el enlace `https://github.com/<owner>/<repo>/branches` (owner y repo sacados de la URL saneada, sin credenciales). Ese listado no bloquea el cierre: el código de salida es 0 si el único motivo es el borrado manual. Si el remoto no es GitHub, no hay enlace y se indica.

## Motivo
El integrador local no tiene remoto ni permiso de escritura en `audit/`; el borrado manual es el camino normal en la sesión remota (D-12); la reauditoría local debe poder hacerse por la CLI, sin acceso directo a la carpeta del ciclo.

## Consecuencias
- Pruebas: `tests/test_prompts_local.py`, `tests/test_baseline_local.py`, `tests/test_l7_borrado_manual.py`.
- Skills `audit-repo` y `reaudit` documentan el modo local (sincronizadas con `skills sync`).
