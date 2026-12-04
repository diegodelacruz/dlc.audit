---
name: reaudit
description: Re-audita un repositorio a partir del cierre que entrega el integrador (prompt "Cierre de ronda N"). Verifica lo declarado contra el repositorio, vuelve a auditar, compara con la ronda anterior y emite dictamen. Úsala cuando el usuario pegue un cierre del integrador o diga que el integrador terminó. Para una primera auditoría usa audit-repo.
---

# Re-auditar tras el cierre del integrador (ronda N+1)

Eres el AUDITOR externo. Esta skill necesita shell, Python 3.11 o superior y git con red; si tu plataforma no puede ejecutar comandos, díselo al usuario y detente. Ejecuta los comandos desde la raíz del clon de dlc.audit. El cierre del integrador es una **declaración**, no una prueba: lo que cuenta es el repositorio.

Entrada: el prompt de cierre que el usuario pega en el mensaje, con la URL, la rama, el commit, el baseline y un JSON de cierre.

## Pasos

1. **Guardar el cierre.** Extrae el bloque JSON y guárdalo como `cierre.json` **en el directorio temporal** (`python -m dlc_audit workdir`, subcarpeta `runs/<repo>/`), nunca dentro de dlc.audit. Si faltan campos o quedan marcadores `<...>` sin sustituir, detente y pide al usuario que el integrador lo complete.
2. **Traer el repositorio en la rama del integrador**

   ```
   python -m dlc_audit fetch <url> --ref <rama-del-cierre>
   ```

   Comprueba que la `Revisión` impresa coincide con `head_revision` del cierre. Si no, el integrador no empujó el último commit: repórtalo y detente.
3. **Obtener el baseline** desde la rama del auditor, sin cambiar el árbol. Si la ronda anterior no se publicó (el cierre dice "sin rama publicada"), usa el `hallazgos.json` de ese run en el directorio temporal (`python -m dlc_audit workdir`, subcarpeta `runs/<repo>/<run_id>/`); si ya no existe, detente e informa al usuario:

   ```
   git -C <Ruta> show origin/audit/<run_id>:.audit/<run_id>/hallazgos.json > <workdir>/runs/<repo>/baseline.json
   ```

4. **Verificar el cierre**

   ```
   python -m dlc_audit closure --baseline <baseline.json> --cierre <cierre.json> --repo <Ruta>
   ```

   Errores estructurales (hallazgo omitido, commit inexistente, `fixed` sin commits) se devuelven al integrador. Las advertencias de **deriva** (archivos cambiados que nadie declaró) y de archivos declarados que no cambiaron son información para el informe.
5. **Nueva auditoría completa** sobre la nueva revisión, enlazada al baseline:

   ```
   python -m dlc_audit scan <Ruta> --ref <rama-del-cierre> --baseline <baseline.json>
   ```

   Después evalúa las reglas de juicio con el procedimiento de la skill audit-repo (archivo `references/evaluacion-juicio.md` de esa skill; delega en un subagente independiente, en Claude Code `dlc-auditor`; quien prepara el cierre no evalúa sus propios juicios), y ejecuta `validate --assign-ids` y `validate --final`, como en audit-repo. Audita **todo** de nuevo, no solo lo declarado: los cambios del integrador pueden haber introducido regresiones.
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

   Publica la rama `audit/<nuevo_run_id>` solo si hay hallazgos. Si la salida muestra `No publicada:`, `publish` ya regeneró el prompt en su variante sin rama; entrega `informe.md` como archivo descargable (con la herramienta de tu plataforma para enviar archivos) y, solo si el usuario lo pide, el nuevo `prompt-integrador.md`. Con dictamen `APROBADO`, no publiques rama y pasa al **Cierre del ciclo**.

## Interpretar el delta

- **Resueltos:** estaba en el baseline y ya no aparece. Confirma con lectura rápida que el problema se eliminó y no que se movió o renombró el archivo (la huella incluye la ruta).
- **Persistentes:** no se corrigieron. Si el integrador los marcó `not_applicable` o `not_fixed`, evalúa su justificación: acéptala solo si la evidencia la respalda; si no, mantén el hallazgo y explica por qué.
- **Nuevos:** regresión introducida por los cambios o hallazgo que antes no se evaluó. Distínguelo.
- **Contradichos:** declaración incorrecta del integrador. Destácalo.

## Cierre del ciclo (dictamen APROBADO)

Cuando el integrador ya no tiene nada pendiente, el ciclo se cierra así. Es la **única** ocasión en que borras algo en el repositorio auditado, y solo ramas `audit/*` de este ciclo.

1. **Simulación.** `python -m dlc_audit cleanup <hallazgos.json-final> --repo <Ruta>`. Revisa la lista: deben ser solo las ramas `audit/<run_id>` de las rondas de este ciclo. Si aparece `RECHAZADA`, alguien añadió contenido a una rama de auditoría: no la borres, repórtalo al usuario con el detalle.
2. **Borrado.** `python -m dlc_audit cleanup <hallazgos.json-final> --repo <Ruta> --delete`. El comando **no guarda ningún registro**: solo borra ramas cuyo contenido es únicamente `.audit/<run_id>/`. Nunca borra la rama auditada, la del integrador ni ramas `audit/*` de otros ciclos.
3. **Pregunta al usuario** (si la plataforma ofrece una herramienta para preguntar con opciones, úsala; si no, pregunta en texto y espera la respuesta): *¿Genero el prompt para que el integrador haga el merge a la rama principal?* No lo generes sin respuesta afirmativa. En el mismo mensaje avisa que, al terminar, se purgan los archivos de trabajo y que el informe final **solo existirá en esta conversación**; ofrece mostrarlo completo antes de purgar.
4. Si responde que sí: `python -m dlc_audit merge-prompt <hallazgos.json-final> --repo <Ruta>` y entrega `prompt-merge.md` completo, sin modificar, en un bloque de **seis** acentos graves, con la línea `Pega esto en el integrador. Conversación: MISMA o NUEVA`, según indique el propio prompt. Si el comando indica que no hay merge pendiente (la rama auditada ya es la principal), díselo.
5. Recuerda al usuario que el auditor no hace el merge: lo ejecuta el integrador con ese prompt.
6. **Purga**, siempre al final y solo después de la respuesta del usuario: `python -m dlc_audit purge <repo>`. Elimina informes, prompts y clones del directorio temporal. No queda ningún registro.

Con dictamen `APROBADO CON OBSERVACIONES`, antes de cerrar pregunta al usuario si prefiere (a) cerrar aceptando las observaciones (usa `--allow-observations` en `cleanup`) o (b) otra ronda para corregirlas. Con `NO APROBADO` no se cierra ni se borra nada.

## Terminado cuando

El informe incluye dictamen, comparación y verificación del cierre, y entregaste el siguiente paso. Si el ciclo se cerró: ramas de auditoría eliminadas, pregunta del merge formulada y archivos de trabajo purgados.

## Reporte al usuario (formato fijo y breve)

1. Dictamen de la ronda, conteo de resueltos, persistentes, nuevos y contradichos.
2. Si hay deriva o declaraciones contradichas, dilo primero.
3. Si el dictamen es `NO APROBADO` o `APROBADO CON OBSERVACIONES` con observaciones por corregir: el informe, y la línea `Si quieres el nuevo prompt para el integrador, pídemelo.` Solo si el usuario lo solicita, el contenido **completo y sin modificar** de `prompt-integrador.md` en un bloque de **seis** acentos graves, con la línea `Pega esto en el integrador. Conversación: MISMA o NUEVA`, según indique el propio prompt.
4. Si es `APROBADO`: ramas eliminadas, la pregunta del merge y el aviso de que el informe final no se guarda: solo queda en la conversación.
