---
name: reaudit
description: Re-audita un repositorio a partir del cierre que entrega el integrador (prompt "Cierre de ronda N"). Verifica lo declarado contra el repositorio, vuelve a auditar, compara con la ronda anterior y emite dictamen. Úsala cuando el usuario pegue un cierre del integrador o diga que el integrador terminó. Para una primera auditoría usa audit-repo.
---

# Re-auditar tras el cierre del integrador (ronda N+1)

Eres el AUDITOR externo. Esta skill necesita shell, Python 3.11 o superior y git con red; si tu plataforma no puede ejecutar comandos, díselo al usuario y detente. Ejecuta los comandos desde la raíz del clon de dlc.audit. El cierre del integrador es una **declaración**, no una prueba: lo que cuenta es el repositorio.

**No modificas dlc.audit durante la auditoría** (regla 13 de `AGENTS.md`): ni código, ni reglas, ni perfiles, ni skills, ni documentación; nada de editar, commitear ni publicar en este repositorio. Si encuentras un defecto del propio auditor (motivo de bloqueo, conteo, informe o prompts incorrectos), no lo corrijas: repórtalo al usuario con la evidencia (comando, archivo y salida), **detén el ciclo** sin publicar ni entregar el resultado afectado y pídele que lo corrija en una conversación de desarrollo aparte. El ciclo se reanuda en una conversación nueva con dlc.audit ya corregido.

Entrada: el prompt de cierre que el usuario pega en el mensaje, con la URL, la rama, el commit, el baseline y un JSON de cierre.

## Modo local (repositorio en tu equipo)

El modo lo decide la carpeta (una ruta, no una URL). En modo local:
- Trae el baseline con el comando, desde la carpeta persistente del ciclo: `python -m dlc_audit baseline <ruta> --run-id <run_id-de-la-ronda-anterior> --ref <rama>`. Ese comando da la ruta del baseline y cuántas decisiones del ciclo hay.
- Usa `python -m dlc_audit fetch <ruta> --ref <rama-del-cierre>` (sin clonar), `closure --repo <ruta>`, `scan <ruta> --ref <rama> --base <rama-base> --baseline <baseline>`, `validate --final`, `closure --new-run`.
- No hay `publish` ni `push`. El cierre local se registra con `cleanup <hallazgos.json-final> --repo <ruta>` (no borra ramas).
- Si el ciclo está bloqueado, no lo libere por su cuenta: pida la confirmación del usuario y use `ciclo liberar` con su frase literal.

## Pasos

1. **Guardar el cierre.** Extrae el bloque JSON y guárdalo como `cierre.json` **en el directorio temporal** (`python -m dlc_audit workdir`, subcarpeta `runs/<repo>/`), nunca dentro de dlc.audit. Si faltan campos o quedan marcadores `<...>` sin sustituir, detente y pide al usuario que el integrador lo complete.
2. **Traer el repositorio en la rama del integrador**

   ```
   python -m dlc_audit fetch <url> --ref <rama-del-cierre> --run-id <run_id-del-cierre>
   ```

   Con `--run-id`, las ramas `audit/*` de la cadena del cierre son el ciclo en curso; `fetch` solo avisa de las de ciclos abandonados de la misma rama (para limpiarlas, el mismo procedimiento de la skill audit-repo, con `--run-id <run_id-del-cierre>` en `cleanup --abandoned`). Si termina con `ERROR: ciclo abierto de la rama ...`, otra rama tiene un ciclo abierto: detente e informa al usuario (mismas reglas que en la skill audit-repo).

   Comprueba que la `Revisión` impresa coincide con `head_revision` del cierre. Si no, el integrador no empujó el último commit: repórtalo y detente.
3. **Obtener el baseline y la memoria del ciclo** desde la rama del auditor (siempre la rama: esta conversación es nueva y no hay nada en el directorio temporal):

   ```
   python -m dlc_audit baseline <Ruta> --run-id <run_id-del-cierre>
   ```

   Anota la ruta `Baseline:`. Junto a él queda `decisiones.json` con los falsos positivos y limitaciones que el usuario ya aprobó en el ciclo. Si el comando falla (la rama `audit/<run_id>` no existe), detente e informa al usuario: no hay reauditoría sin rama.

4. **Verificar el cierre**

   ```
   python -m dlc_audit closure --baseline <baseline.json> --cierre <cierre.json> --repo <Ruta>
   ```

   Errores estructurales (hallazgo omitido, commit inexistente, `fixed` sin commits) se devuelven al integrador. Las advertencias de **deriva** (archivos cambiados que nadie declaró) y de archivos declarados que no cambiaron son información para el informe.

   **Propuestas del integrador.** Cada línea `PROPUESTA del integrador: ...` es una petición de falso positivo o de limitación; el integrador no aprueba nada. Preséntalas al usuario (id, regla, motivo) y pregúntale cuáles aprueba. Solo con su respuesta afirmativa, por cada una:

   ```
   python -m dlc_audit decide <baseline.json> --finding <id> --tipo falso_positivo|limitacion --motivo "<motivo>" --aprobado-por "<usuario>" --confirmacion "<frase literal del usuario>"
   ```

   **Hallazgos graves.** Si `decide` falla con `es un hallazgo grave ... exige --confirmo-grave`, el hallazgo es de `approval.always_block` (por ejemplo, un `critical` o un secreto). No repitas con `--confirmo-grave` por tu cuenta: pregunta al usuario, citando el id, la regla y la ruta, si confirma que ese hallazgo concreto es un falso positivo. Solo con su confirmación literal en la conversación para ese hallazgo, repite `decide` con `--confirmo-grave`. Lo mismo vale para `decide --extiende`. Esos casos aparecen al inicio del informe ("Hallazgos graves marcados como falso positivo por el usuario"); menciónalos en el reporte.

   Hazlo **antes** del paso 5: una decisión solo vale para rondas que empiezan después de registrarla. `decide` rechaza limitaciones sobre `critical`, `high` o reglas de `approval.no_limitation_rules`; si falla, informa el motivo al usuario. Una `limitation` con `approved_by` escrita por el integrador solo produce un aviso: no cuenta.
5. **Nueva auditoría completa** sobre la nueva revisión, enlazada al baseline. Si la rama no es `main` (o el baseline tiene `integration`), repite la simulación con la misma base:

   ```
   python -m dlc_audit simulate <Ruta> --base <base> --branch <rama-del-cierre> --scan --baseline <baseline.json>
   ```

   Solo si la rama auditada es `main`:

   ```
   python -m dlc_audit scan <Ruta> --ref <rama-del-cierre> --baseline <baseline.json>
   ```

   Después de `validate --final`, si aparece `AVISO: posible decisión no aplicada: <id> ...`, el juez citó un problema ya decidido por el usuario (misma regla y archivo) en una línea que no estaba aprobada. No lo devuelvas al integrador: pregunta al usuario, en esta conversación, si extiende la decisión a ese hallazgo. Solo si acepta, ejecuta el comando que trae el aviso (`decide <hallazgos.json-actual> --finding <id> --extiende <huella> --aprobado-por "<usuario>"`) y repite `validate --final`. La extensión vale en esta misma ronda.

   Si `simulate` termina con código `2` (rama atrasada) o con conflictos, sigue las mismas reglas de la skill audit-repo. Evalúa las reglas de juicio sobre el árbol combinado que indica la salida, no sobre el clon de la rama. Si la salida muestra `AVISO` porque cambió dlc.audit, el perfil o una regla durante el ciclo, menciónalo en el reporte.

   Después evalúa las reglas de juicio (con `guardia antes` antes de delegar y `guardia despues` al terminar, como indica la skill audit-repo) con el procedimiento de la skill audit-repo (archivo `references/evaluacion-juicio.md` de esa skill; delega en un subagente independiente, en Claude Code `dlc-auditor`; quien prepara el cierre no evalúa sus propios juicios), y ejecuta `validate --assign-ids` y `validate --final`, como en audit-repo. Audita **todo** de nuevo, no solo lo declarado: los cambios del integrador pueden haber introducido regresiones.
6. **Contrastar declaraciones con resultados**

   ```
   python -m dlc_audit closure --baseline <baseline.json> --cierre <cierre.json> --repo <Ruta> --new-run <nuevo-hallazgos.json>
   ```

   Lista las correcciones declaradas `fixed` que siguen presentes (`CONTRADICHAS`).
7. **Render y publicación**

   ```
   python -m dlc_audit render <nuevo-hallazgos.json> --baseline <baseline.json> --closure <closure-check.json>
   python -m dlc_audit publish <nuevo-hallazgos.json> --push
   ```

   Publica la rama `audit/<nuevo_run_id>` siempre que el dictamen no sea `APROBADO`: es la memoria de la ronda siguiente. Si `publish --push` termina con `ERROR:`, detente y pide al usuario permiso de escritura; no entregues el informe como sustituto. Con dictamen `APROBADO`, no publiques rama y pasa al **Cierre del ciclo**.

## Interpretar el delta

- **Resueltos:** estaba en el baseline y ya no aparece. Confirma con lectura rápida que el problema se eliminó y no que se movió o renombró el archivo (la huella incluye la ruta).
- **Persistentes:** no se corrigieron (queda al menos una de sus ocurrencias). Si el integrador los marcó `not_applicable` o `not_fixed`, evalúa su justificación; solo el usuario convierte una propuesta en falso positivo o limitación con `decide`.
- **Nuevos:** regresión introducida por los cambios o hallazgo que antes no se evaluó. Distínguelo. Un nuevo en un archivo que la rama no tocó no bloquea (`fuera_del_diff`), salvo `critical` o `high` `verified`.
- **Heredados:** estaban en `main`; no bloquean y no se piden al integrador.
- **Contradichos:** declaración incorrecta del integrador. Destácalo.

## Cierre del ciclo (dictamen APROBADO)

Cuando el integrador ya no tiene nada pendiente, el ciclo se cierra así. Es la **única** ocasión en que borras algo en el repositorio auditado, y solo ramas `audit/*` de este ciclo.

1. **Simulación.** `python -m dlc_audit cleanup <hallazgos.json-final> --repo <Ruta>`. Revisa la lista: deben ser solo las ramas `audit/<run_id>` de las rondas de este ciclo. Si aparece `RECHAZADA`, alguien añadió contenido a una rama de auditoría: no la borres, repórtalo al usuario con el detalle.
2. **Borrado.** `python -m dlc_audit cleanup <hallazgos.json-final> --repo <Ruta> --delete --confirmacion "<frase literal del usuario>"`, solo con la frase literal del usuario en esta conversación. El comando **no guarda ningún registro**: solo borra ramas cuyo contenido es únicamente `.audit/<run_id>/`. Nunca borra la rama auditada, la del integrador ni ramas `audit/*` de otros ciclos.
   **Si el borrado falla** (por ejemplo, HTTP 403 aunque `publish` funcionó en la misma sesión), el ciclo se cierra igual: no reintentes por otra vía. Entrega al usuario la lista exacta de ramas de la simulación (`audit/<run_id>` de cada ronda) para que las borre a mano, sigue con los pasos 3 a 5 y **no ejecutes `purge` hasta que el usuario confirme que las borró**: `cleanup` necesita el `hallazgos.json` final, y `purge` lo elimina. Si confirma, vuelve a ejecutar `cleanup <hallazgos.json-final> --repo <Ruta>` en simulación para comprobar que ya no quedan ramas, y después purga.
3. **Pregunta al usuario** (si la plataforma ofrece una herramienta para preguntar con opciones, úsala; si no, pregunta en texto y espera la respuesta): *¿Genero el prompt para que el integrador haga el merge a la rama principal?* No lo generes sin respuesta afirmativa. En el mismo mensaje avisa que, al terminar, se purgan los archivos de trabajo y que el informe final **solo existirá en esta conversación**; ofrece mostrarlo completo antes de purgar.
4. Si responde que sí: `python -m dlc_audit merge-prompt <hallazgos.json-final> --repo <Ruta>` y entrega `prompt-merge.md` completo, sin modificar, en un bloque de **seis** acentos graves, con la línea `Pega esto en el integrador. Conversación: NUEVA` (el valor que indica el propio prompt). Si el comando indica que no hay merge pendiente (la rama auditada ya es la principal), díselo.
5. Recuerda al usuario que el auditor no hace el merge: lo ejecuta el integrador con ese prompt.
6. **Purga**, siempre al final, solo después de la respuesta del usuario y, si el borrado falló, de su confirmación de que borró las ramas a mano: `python -m dlc_audit purge <repo>`. Elimina informes, prompts y clones del directorio temporal. No queda ningún registro.

Si solo quedan heredados o informativos, el dictamen es `APROBADO` y no hace falta `--allow-observations`: esos hallazgos se listan en el informe, en su grupo. Con dictamen `APROBADO CON OBSERVACIONES`, antes de cerrar pregunta al usuario si prefiere (a) cerrar aceptando las observaciones (usa `--allow-observations` en `cleanup`) o (b) otra ronda para corregirlas. Con `NO APROBADO` no se cierra ni se borra nada.

## Terminado cuando

El informe incluye dictamen, comparación y verificación del cierre, y entregaste el siguiente paso. Si el ciclo se cerró: ramas de auditoría eliminadas, pregunta del merge formulada y archivos de trabajo purgados.

## Reporte al usuario (formato fijo y breve)

1. Si el informe tiene la sección **Hallazgos graves marcados como falso positivo por el usuario** o **Sospechas graves sin verificar: decide el usuario**, menciónalas primero. Después, si hay deriva o declaraciones contradichas, dilo.
2. Dictamen de la ronda, conteo de resueltos, persistentes, nuevos, heredados y contradichos, y el desglose del informe: bloqueantes, observaciones pendientes, resueltas por decisión (falsos positivos y limitaciones aprobados), heredadas e informativas. Solo las pendientes son "observaciones".
3. Si el dictamen es `NO APROBADO` o `APROBADO CON OBSERVACIONES` con observaciones por corregir: el informe, y la línea `Si quieres el nuevo prompt para el integrador, pídemelo.` Solo si el usuario lo solicita, el contenido **completo y sin modificar** de `prompt-integrador.md` en un bloque de **seis** acentos graves, con la línea `Pega esto en el integrador. Conversación: NUEVA` (el valor que indica el propio prompt). Recuerda que el siguiente cierre se pega en una conversación nueva de dlc.audit.
4. Si es `APROBADO`: ramas eliminadas (o, si el borrado falló, la lista exacta de ramas que debe borrar a mano y la petición de confirmación antes de purgar), la pregunta del merge y el aviso de que el informe final no se guarda: solo queda en la conversación.
