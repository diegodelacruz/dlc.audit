# Protocolo auditor-integrador

## Roles

| Rol | Quién | Hace | No hace |
|---|---|---|---|
| Integrador | Agente (Claude Code, Codex u otro) en el repositorio de trabajo | Construye, modifica y elimina. Corrige lo que el auditor observa | No audita su propio trabajo; no decide si un hallazgo es válido |
| Auditor | Este repositorio (`dlc.audit`) | Audita por enlace, publica observaciones, verifica el cierre y dictamina | No modifica nada del repositorio auditado salvo crear y, al cerrar, borrar ramas `audit/*` |
| Usuario | Tú | Traslada dos mensajes entre agentes y aprueba falsos positivos y limitaciones (`decide`) | |

Hay dos roles: auditor e integrador. El usuario no es un tercer rol: decide y traslada los mensajes entre ambos. El auditor es externo y aislado para que el repositorio modificado no sea juez y parte.

## Qué lee, escribe, revisa y modifica cada rol

Esta tabla es la regla de trabajo de cada rol. Lo que no aparece en "puede" está prohibido.

| | Integrador | Auditor (dlc.audit) | Usuario |
|---|---|---|---|
| **Lee** | El repositorio de trabajo; la rama `audit/<run_id>` (`informe.md`, `hallazgos.json`, `prompts/`); el prompt A | El repositorio auditado en solo lectura; el cierre (prompt B); el `hallazgos.json` y `decisiones.json` de la ronda anterior, siempre desde la rama `audit/<run_id>` (`baseline`) | Todo lo que los agentes entregan en el chat |
| **Escribe** | Commits sobre la rama auditada (excepción autorizada de la regla 2 de `AGENTS.md`) o, si el usuario lo indica, en otra rama creada desde la revisión auditada; cada commit cita los ids de hallazgo | Solo crea la rama `audit/<run_id>` (con `.audit/<run_id>/` como único contenido) y, al aprobar, borra las ramas `audit/*` del ciclo | Nada en los repositorios; traslada prompts y decide |
| **Revisa** | Cada hallazgo contra el código actual antes de cambiarlo; si no aplica, lo declara con motivo | Estructura, estándares y seguridad estática, con evidencia literal (`ruta:línea`) | Dictamen y observaciones que el auditor entrega |
| **Modifica** | La rama en la que trabaja, solo mientras no está en auditoría (regla 12), y el checklist en el cierre (`status`, `commits`, `files`, `verification`) | Nada del repositorio auditado. Nada de su propio repositorio con informes (regla 1 de `AGENTS.md`) | Decisiones: aceptar observaciones, pedir otra ronda, pedir el merge |
| **No hace nunca** | Escribir en `audit/*`; modificar la rama mientras se audita; incorporar `.audit/`; forzar el push; fusionar a la rama principal sin el prompt C | Ejecutar código, pruebas o servicios del objetivo; conectarse a servidores, bases de datos o APIs; juzgar si el repositorio funciona; fusionar | Ejecutar el merge por el agente sin el prompt C |

### Checklist: quién marca qué

- El informe trae una casilla por hallazgo. El integrador **no edita el informe**: marca el estado en su cierre.
- `fixed` exige `commits`, `files` y `verification` (una verificación que el auditor pueda repetir). Su ausencia es un error del cierre, y el cierre reporta todos los campos que faltan en una pasada (decisión `decisiones/20261214-fixed-exige-commits-files-verification.md`).
- Cualquier otro estado (`not_applicable`, `not_fixed`, `partial`) exige una observación (`note`).
- El auditor confirma cada marca contra el repositorio. Una marca sin evidencia se devuelve como no verificada en la siguiente ronda.

## Exclusión mutua y simulación de integración

Regla 12 de `AGENTS.md`. Solo se audita lo commiteado y subido al remoto: `scan` se detiene con error y sin hallazgos si hay cambios sin commit, si no hay remoto o si el commit no está en ninguna rama remota (decisión `decisiones/20261204-solo-lo-subido-al-remoto.md`). Pasos para auditar una rama que quiere integrarse a `main` (por ejemplo `B`):

1. **Pre-chequeo:** `python -m dlc_audit simulate <repositorio> --base main --branch B`.
   - Si `B` está atrasada respecto a `main`, `simulate` termina con código `2`, **no** analiza nada y no genera ningún run. El auditor informa al usuario (commits que faltan) y pide confirmación para continuar. Solo si el usuario confirma se repite con `--allow-behind`.
   - Si hay conflictos de integración, el resultado es bloqueo y se listan los archivos en conflicto. No se audita hasta resolverlos.
   - Si la integración es limpia, se obtiene el commit simulado `main + B`.
   - Con `--scan`, el análisis se hace sobre el árbol combinado `main + B` (el dictamen describe lo que llegaría a `main`). Si `B` contiene todo `main`, el árbol combinado es el de `B`.
2. **Auditoría:** se audita `B` y se registra el commit simulado. La aprobación vale mientras `main + B` no cambie. Un run de `B` atrasada es informativo: `publish` lo rechaza.
3. **Corrección:** el integrador trabaja directamente sobre `B` (autorizado por el usuario), salvo que el usuario indique otra rama. Mientras se audita `B`, nadie la modifica; mientras el integrador la corrige, no se audita.
4. **Cierre:** el integrador declara la punta exacta de `B` en `head_revision`. `closure` comprueba que esa es la punta actual; si `B` cambió después, el cierre se rechaza.
5. **Re-auditoría** de la nueva punta con `simulate --scan --baseline <hallazgos.json>`: se audita otra vez `main + B`, no `B` sola (decisión `decisiones/20261210-simulacion-en-reauditoria-y-arbol-combinado.md`). Si `main` avanzó mientras tanto, el pre-chequeo vuelve a detectarlo.
6. **Merge:** solo con `APROBADO`, el integrador ejecuta el prompt de merge. Después, el usuario decide si borra `B`; el auditor no lo hace.

**Atraso en `scan` (decisiones `20261214-scan-rama-atrasada-bloquea` y `20261214-base-de-scan-rama-por-defecto`).** Si la rama auditada es distinta de la base, `scan` mide cuántos commits le faltan a la rama respecto a la base (HEAD de origin, o `--base`). Con `behind > 0` termina con error; solo con `--allow-behind` y la frase del usuario se audita, y el run registra `scan_base`. Si la rama auditada es la propia base, no se compara ni se exige `--base`. Sin HEAD de origin y sin `--base`, `scan` termina con error y pide `--base <rama>`.

**Una sola rama en ciclo a la vez** (P12, decisión `decisiones/20261210-conversacion-nueva-y-una-rama-en-ciclo.md`). Puede haber varias ramas de trabajo en paralelo, pero solo una en ciclo de auditoría; las demás esperan a que esa se integre a `main`. `fetch` termina con error si el remoto tiene ramas `audit/*` sin limpiar de otra rama del mismo repositorio; solo continúa con `--allow-open-cycle`, que la skill usa únicamente tras la confirmación explícita del usuario. Las ramas `audit/*` de ciclos abandonados de la misma rama solo generan un aviso (en la reauditoría, `--run-id` identifica la cadena del ciclo en curso). Con la confirmación explícita del usuario se limpian con `cleanup --abandoned` (simulación, lista confirmada y `--delete --ramas`); nunca toca ciclos de otras ramas ni el ciclo en curso (decisión `decisiones/20261210-limpieza-de-ciclos-abandonados.md`).

En la reauditoría, cuando el baseline tiene `integration`, se repite con la misma base. El árbol combinado se conserva en el directorio temporal (`integracion/<repo>/...`) para que la evaluación de juicio lea los mismos archivos que `scan`, y solo los archivos que la rama cambió (`integration.branch_files`) cuentan como diff.

## Ciclo (2 mensajes por ronda)

```
 Usuario            Auditor (dlc.audit)                      Integrador
    |  enlace            |                                        |
    |------------------->| fetch, scan, evaluación, validate      |
    |                    | render, publish audit/<run_id>         |
    |<-------------------| informe; PROMPT A si el usuario lo pide|
    |  PROMPT A          |                                        |
    |--------------------------------------------------------------->| lee la rama audit/<run_id>
    |                    |                                        | corrige en su rama, push
    |<---------------------------------------------------------------| PROMPT B = cierre (JSON)
    |  PROMPT B          |                                        |
    |------------------->| baseline (desde audit/<run_id>)       |
    |                    | closure; propuestas -> usuario; decide |
    |                    | scan + evaluación completos de nuevo   |
    |                    | dictamen; si no aprueba: publish y     |
    |<-------------------| informe; nuevo PROMPT A si se pide     |
```

Por defecto, el auditor entrega solo el informe (dictamen, resumen y hallazgos). El prompt A se entrega solo si el usuario lo solicita; `render` lo genera siempre y queda en la rama `audit/<run_id>`, así que pedirlo no exige otra auditoría.

Cada ronda se repite cuando el usuario lo decide: ni el auditor ni el integrador inician una ronda por su cuenta. El ciclo termina con el dictamen `APROBADO` o, si el usuario lo acepta, `APROBADO CON OBSERVACIONES`. Cada ronda cuesta exactamente dos pegados: A al integrador y B al auditor.

**Memoria del ciclo.** Cada conversación empieza vacía; lo que debe sobrevivir viaja en la rama `audit/<run_id>`: `hallazgos.json` (con `ciclo`: origen, baseline y archivos del diff) y `decisiones.json` (falsos positivos y limitaciones aprobados por el usuario). `python -m dlc_audit baseline <clon> --run-id <id>` los trae al directorio temporal. Por eso la rama es obligatoria (P15).

## Límite de rondas

Parámetro del protocolo: **`max_rondas`**, número máximo de rondas por ciclo (una ronda = una auditoría completa con su dictamen).

| Parámetro | Valor | Estado |
|---|---|---|
| `max_rondas` | **3** | Decisión `decisiones/20261201-maximo-de-rondas.md`. Clave `max_rondas` de `profiles/default.json`; `render` y `closure --new-run` emiten `AVISO` cuando la ronda supera el máximo (decisión `decisiones/20261202-aviso-max-rondas-por-codigo.md`). El aviso no bloquea el flujo |

Al llegar a `max_rondas` sin dictamen `APROBADO`, el auditor no abre otra ronda por su cuenta: informa al usuario el estado y las opciones (cerrar aceptando limitaciones o ampliar el límite con una decisión escrita). En la ronda `max_rondas`, solo bloquean los hallazgos de `approval.always_block` (`critical` con cualquier certeza; `high` `verified`); el resto pasa a observaciones con motivo `max_rondas`.

### Criterios de cierre cuando se aceptan limitaciones

Un ciclo puede cerrarse con hallazgos remanentes solo si se cumplen **todos**:

1. Cada hallazgo remanente es una limitación aprobada por el usuario en `decisiones.json` (`decide`, con `approved_at` anterior a `started_at` de la ronda; decisión `decisiones/20261210-memoria-del-ciclo-y-aprobaciones.md`).
2. Ningún remanente es un control de seguridad ausente o un stub, ni de una regla de `approval.no_limitation_rules` (por defecto, `STB-*` y `TRN-001`).
3. Ningún remanente es `critical` o `high`: `decide` lo rechaza.
4. La auditoría completa de la última ronda no encontró contradicciones (`contradicted` vacío) y `validate --final` pasa. No se exige cero hallazgos nuevos: los nuevos fuera del diff son informativos (P1) y lo grave sigue bloqueando por `approval.always_block` (decisión `decisiones/20261210-cierre-con-limitaciones-sin-cero-nuevos.md`).
5. El informe final declara cada limitación aceptada en `limitations` y el dictamen es `APROBADO CON OBSERVACIONES`; nunca `APROBADO`.

## Cierre del ciclo

Con dictamen `APROBADO`:

1. **Limpieza (automática, con confirmación):** `cleanup --delete` exige `--confirmacion "<frase literal del usuario>"`, la frase literal del usuario. El auditor elimina del remoto las ramas `audit/*` del ciclo. No guarda ningún registro. Las ramas se identifican siguiendo `baseline_run_id` desde el run final; no se borra ninguna otra. Antes de borrar cada una se comprueba que contiene únicamente `.audit/<run_id>/`; si alguien le añadió código, se rechaza y se informa. **Si el borrado falla** (por ejemplo, HTTP 403), el ciclo se cierra igual: el auditor lista las ramas exactas para que el usuario las borre a mano (decisión `decisiones/20261211-cierre-con-borrado-manual-de-ramas.md`).
2. **Pregunta al usuario:** ¿genera el prompt de merge a la rama principal?
3. **Purga:** al final, `purge` elimina de este equipo los archivos de trabajo (informes, prompts, clones). Es el último paso y solo se ejecuta después de la respuesta del usuario, para poder mostrar el informe final en la conversación si lo pide. Si el borrado falló, `purge` espera además a que el usuario confirme que borró las ramas: `cleanup` necesita el `hallazgos.json` final para comprobarlo, y `purge` lo elimina.
4. **Prompt C (merge), solo si se acepta:** lo ejecuta el integrador. Sus nombres de ramas y worktrees son literales, tomados de la cadena de rondas del run (`ciclo.cadena`), y no ordena borrar la rama integrada: eso lo decide el usuario (decisión `20261214-merge-sin-borrado-de-rama-b`). Se detiene si la rama tiene commits posteriores a la auditoría o si la rama principal avanzó (el resultado del merge no habría sido auditado), no fuerza el push, y retira worktrees y ramas locales de la auditoría.

Con `APROBADO CON OBSERVACIONES` se pregunta antes: cerrar aceptándolas u otra ronda. Con `NO APROBADO` no se borra nada.

El auditor **no hace** el merge: no modifica nada del repositorio auditado.

**Conservar una rama con observaciones.** Si una rama con observaciones debe conservarse (por ejemplo, una rama `audit/<run_id>` antes de su limpieza o una rama de trabajo antes de borrarla tras el merge), el auditor puede sugerir al usuario que haga una copia de la rama o un fork del repositorio, siempre que quede accesible para quien deba consultarla. El auditor sugiere; el usuario decide y la ejecuta. El auditor nunca borra ramas por su cuenta: la única eliminación que realiza es `cleanup --delete` de las ramas `audit/*` del ciclo, como paso del cierre aprobado, y nunca la de una rama que el usuario decidió conservar.

## Los dos prompts

| | Prompt A (auditor al integrador) | Prompt B (integrador al auditor, "cierre") |
|---|---|---|
| Generado por | `render` en el auditor | El propio integrador, a partir de la plantilla incluida en A |
| Archivo | `.audit/<run_id>/prompt-integrador.md` | Se entrega en el chat |
| Cuándo se entrega | Solo si el usuario lo solicita; por defecto se entrega el informe | Al terminar la corrección |
| Contenido | Solo instrucciones del integrador: dictamen, tabla de hallazgos, pasos y plantilla de cierre prellenada con un id por hallazgo | Solo datos: repositorio, rama, baseline, resumen del integrador y JSON de cierre (estado, commits, archivos, verificación por hallazgo). Sin instrucciones de rol: las aplica la skill `reaudit` del auditor |
| Detalle completo | En la rama `audit/<run_id>` (evidencia, qué hacer, criterios de aceptación) | Se comprueba contra el repositorio |
| Conversación | Indicada en la cabecera; el perfil `default` indica `NUEVA` | Indicada en la cabecera; el perfil `default` indica `NUEVA` |

Ambos son **autosuficientes**: funcionan en la misma conversación o en una nueva. Son **inmutables**: el usuario los copia y pega sin editarlos, así que no contienen marcadores que deba completar. El prompt de revisión completa (`python -m dlc_audit revision <baseline.json>`) se genera desde el baseline y falla si falta la URL o la rama. La cabecera `CONVERSACIÓN` indica cuál usar y por qué. El valor por defecto se define en `profiles/default.json`, clave `handoff`.

Requisito para el auditor en conversación nueva: abrir la sesión en el repositorio `dlc.audit`, donde están las skills. Toda conversación nueva es posible porque la memoria del ciclo viaja en la rama `audit/<run_id>` (decisión `decisiones/20261210-conversacion-nueva-y-una-rama-en-ciclo.md`).

## La rama del auditor

- Nombre: `audit/<run_id>`. Se crea a partir de la revisión auditada.
- Contenido: solo `.audit/<run_id>/` (`informe.md`, `hallazgos.json`, `decisiones.json`, `prompt-integrador.md`, `prompts/`).
- **Obligatoria en modo remoto** (P15, decisión `decisiones/20261210-rama-de-auditoria-obligatoria.md`). Si `publish --push` no puede escribir, se detiene con error y el auditor pide al usuario permiso de escritura. No hay entrega ni reauditoría sin rama.
- **Nunca se fusiona.** Es un canal de transporte. El integrador la lee con `git worktree` o con herramientas de GitHub y trabaja sobre la rama auditada o la que indique el usuario.
- Una rama nueva por ronda; nunca se reutiliza ni se fuerza.
- El campo `target.path` se anonimiza (`(local)`) antes de publicar.

## Garantías de independencia

| Garantía | Mecanismo |
|---|---|
| El auditor no toca el código | `publish` crea la rama en un clon temporal y aborta si el diff contra la revisión auditada toca algo fuera de `.audit/<run_id>/` |
| La rama auditada no cambia | No hay push a ella; no hay force push |
| El borrado es acotado | `cleanup` solo borra ramas del ciclo con nombre `audit/<run_id>` y contenido exclusivo de `.audit/<run_id>/`; no archiva nada; el dictamen debe ser `APROBADO` |
| El auditor no cree al integrador | `closure` contrasta cada declaración (commits, archivos) con el repositorio |
| No se esconden cambios | Cualquier archivo cambiado que nadie declaró se reporta como **deriva** |
| No se declara lo no hecho | Un `fixed` cuyo hallazgo sigue detectándose se reporta como **contradicho** |
| El auditor no confía solo en el delta | Cada ronda es una auditoría completa, no solo de lo declarado |
| La evaluación de juicio no cambia el objetivo ni dlc.audit | `guardia antes` antes de delegar y `guardia despues` al terminar; `validate` falla si cambió algo. No ve escrituras fuera del clon ni en archivos ignorados (decisión `20261214-guardia-de-integridad`) |
| El usuario confirma las acciones sensibles con su propia frase | `--confirmacion` guarda la frase literal y el informe la muestra junto a quién y cuándo. El código no puede verificar que la escribió el usuario (decisión `20261214-confirmacion-literal-del-usuario`) |
| El integrador no puede contaminar el árbol auditado | La presencia de `.audit/` en su rama se reporta; `.audit/` se excluye del escaneo |

## Limitación o incumplimiento

Decisión: `decisiones/20261201-limite-limitacion-incumplimiento.md`.

- Una **limitación** solo es aceptable si es de **funcionalidad** y **no afecta a un control de seguridad** que el código debería tener.
- Un control de seguridad **ausente** o un **stub** (existe el símbolo pero no protege) es un **hallazgo**: no se cierra como `fixed` ni se acepta como limitación.
- **El integrador solo propone.** En el cierre añade `proposal` al hallazgo: `{"tipo": "falso_positivo"|"limitacion", "motivo": "..."}`. `closure` la lista como `PROPUESTA del integrador`. Un `approved_by` o `approved_at` escrito por el integrador no cuenta como aprobación: `closure` emite un aviso.
- **El usuario aprueba** en la conversación del auditor: `python -m dlc_audit decide <hallazgos.json> --finding <id> --tipo falso_positivo|limitacion --motivo "..." --aprobado-por "<usuario>" --confirmacion "<frase literal del usuario>"`. El código fija `approved_at` (UTC). La decisión vale desde la ronda siguiente a su registro, para la misma huella, mientras dure el ciclo.
- `decide` rechaza una limitación sobre un hallazgo `critical` o `high` o de una regla de `approval.no_limitation_rules`.
- Un falso positivo sobre un hallazgo de `approval.always_block` exige `decide --confirmo-grave`, que el auditor usa solo con la confirmación literal del usuario para ese hallazgo concreto. Sin esa marca, la decisión no silencia el hallazgo. El informe muestra esos casos al inicio: "Hallazgos graves marcados como falso positivo por el usuario".
- `decide` guarda la evidencia y todas las ocurrencias aprobadas (línea y `key`). La decisión cubre otro extracto de la misma regla y archivo solo si todas sus líneas estaban aprobadas. Si coincide solo por regla y ruta, `validate` avisa (`posible decisión no aplicada`) y el auditor pregunta al usuario si la extiende con `decide --extiende`, que vale en esa misma ronda; no vuelve al integrador (decisión `decisiones/20261210-decision-por-huella-y-extracto-distinto.md`).
- En un `fixed` sobre un control de seguridad, `control_state` es `implemented`; `stub` o `absent` se rechazan.
- Un stub que el integrador no declara solo lo detecta la auditoría completa de la ronda **[Inferencial]**.

## Confirmaciones del usuario

Decisión `20261214-confirmacion-literal-del-usuario`. Exigen `--confirmacion` con la frase literal del usuario: `decide` (también `--extiende` y `--confirmo-grave`), `cleanup --delete`, `cleanup --abandoned --delete`, `fetch --allow-open-cycle`, `simulate --allow-behind` y `scan --allow-behind`. La frase se normaliza, tiene al menos 8 caracteres y no puede ser un marcador `<...>`.

- `decide` la guarda en la decisión; los borrados y los `--allow-*` la guardan en `decisiones.json` o en `confirmaciones` del run.
- `fetch --allow-open-cycle` no tiene run: la frase se guarda en `.git/dlc-audit-confirmaciones.json` del clon (dentro del workdir) y el siguiente `scan` o `simulate --scan` la incorpora a `confirmaciones`, con fecha UTC.
- El informe muestra cada frase junto a `approved_by` y la fecha.
- Límite: deja rastro y eleva la exigencia. **No garantiza** que el agente no haya inventado la frase; el control real es la conversación con el usuario.

## Dictamen

Configurable en `profiles/default.json`, clave `approval`.

Cada hallazgo lleva el campo calculado `bloqueo` = `{bloquea, motivo}` (decisión `decisiones/20261210-bloqueo-calculado-y-dictamen.md`). Dictamen, informe y prompts usan solo ese campo.

| Dictamen | Condición |
|---|---|
| `APROBADO` | Sin hallazgos, o solo falsos positivos aprobados, heredados de la base o informativos (fuera del diff, regla cambiada en el ciclo). Estos últimos siguen listados en su grupo del informe |
| `APROBADO CON OBSERVACIONES` | Hay hallazgos, pero ninguno bloquea. El informe separa: observaciones pendientes (las únicas que cuenta como "observaciones"), resueltas por decisión, heredadas e informativas |
| `NO APROBADO` | Al menos un hallazgo con `bloqueo.bloquea = true` |

Motivos por los que un hallazgo **no** bloquea, en orden de evaluación:

| Motivo | Significado |
|---|---|
| `falso_positivo` | El usuario lo aprobó como falso positivo (`decide`) |
| `heredado` | Ya estaba en la base (`main`); es deuda previa, no de la rama. Se evalúa antes que `severidad` y `no_verificado` (decisión `20261210-heredado-antes-que-severidad.md`). No cuenta como observación del dictamen (decisión `20261214-dictamen-heredados-aprobado.md`) |
| `severidad` | Su severidad no está en `approval.block_on` |
| `no_verificado` | Certeza `unverified` con `approval.unverified_blocks: false` (no bloquea ni siquiera si es `critical`) |
| `limitacion_aceptada` | El usuario aceptó la limitación (`decide`) |
| `regla_cambiada` | La versión de su regla cambió durante el ciclo (`AVISO`) |
| `fuera_del_diff` | Nuevo en una ronda posterior y en un archivo que la rama no tocó |
| `max_rondas` | Ronda `max_rondas` alcanzada |

Los tres últimos no se aplican a los hallazgos de `approval.always_block` (`critical` con cualquier certeza; `high` `verified`).

**Deuda grave heredada.** Los `critical` o `high` con motivo `heredado` no bloquean esta rama. El informe los muestra en la sección "Deuda grave heredada de la base", separados de las sospechas, con la recomendación de abrir un ciclo propio sobre `main` (decisión `20261214-deuda-heredada.md`).

**Sospechas graves sin verificar.** Los hallazgos `critical` o `high` `unverified` no bloquean, pero el informe los muestra al inicio, en "Sospechas graves sin verificar: decide el usuario", y las skills los mencionan primero en el resumen.

**Ocurrencias.** Un hallazgo agrupa todas sus líneas en `occurrences`. El integrador corrige todas; persiste mientras quede alguna de las líneas declaradas.

## Estados del cierre (`status`)

| Valor | Significado | Exige |
|---|---|---|
| `fixed` | Corregido | `commits`, `files`, `verification` (error si falta cualquiera) |
| `not_applicable` | El integrador sostiene que no aplica | `note` con evidencia |
| `not_fixed` | No se corrigió | `note` con el motivo |
| `partial` | Corrección parcial | `note`, y `commits`/`files` de lo hecho |

La decisión sobre `not_applicable` y `not_fixed` es del auditor: si la evidencia no respalda al integrador, el hallazgo persiste.

## Modo local (repositorio en el equipo)

Decisiones: `docs/decisiones/20261214-modo-local-*.md` y `20261214-aislamiento-de-pruebas.md`.

- **Entrada.** Una **ruta** del equipo es modo local; una URL `https`, `ssh` o `git@` es modo remoto. El modo lo decide la entrada: `scan` no acepta ningún flag de modo. Una carpeta de trabajo de dlc.audit con metadatos de origen (`.git/dlc-audit-origen.json`, escritos por `fetch` y `simulate` remotos) es remota; el repositorio del usuario, fuera de la carpeta de trabajo, es local y necesita un ciclo abierto.
- **Sin escrituras en el repositorio del usuario.** dlc.audit lee commits y referencias; no hace commits, ramas, checkouts ni push en él. Un clon de trabajo de simulación se crea sin checkout y sin hardlinks.
- **Ciclo.** `fetch <ruta> --ref <rama>` abre el ciclo de la rama en la carpeta persistente (`<base>/ciclos/<clave>/`). Solo un ciclo abierto por repositorio (exclusión mutua, P12).
- **Análisis.** `scan` audita el commit de la rama. Los cambios sin commit del checkout detienen el análisis solo si el checkout es la rama auditada; los archivos sin seguimiento son aviso. La limitación lista los archivos que no se auditaron.
- **Cierre.** `closure` compara la punta declarada con `refs/heads/<rama>` del repositorio del usuario (exclusión mutua en vivo). `cleanup` cierra el ciclo; no borra ramas (no hay ramas `audit/`). `purge <repo> --ciclo --confirmacion "<frase>"` borra la memoria de los ciclos cerrados o abandonados. `ciclo abandonar <clave> --motivo "<texto>" --confirmacion "<frase>"` abandona un ciclo local abierto: no toca el repositorio del usuario, libera la rama para otros ciclos y marca el ciclo como `abandonado`; `fetch` no reabre un ciclo abandonado en silencio.
- **Memoria y bloqueo.** Las rondas viven en `<ciclo>/rondas/<run_id>/`. `fetch`, `scan`, `closure`, `decide` y `purge --ciclo` toman `ciclo.lock`. Un bloqueo huérfano se informa y solo se libera con `ciclo liberar <clave> --confirmacion "<frase literal>"`.
- **Integrador local.** Trabaja en su rama local, hace commit y comunica el SHA completo (`git rev-parse HEAD`). No hay push. El merge local usa `git merge --no-ff` en el repositorio del usuario.
- **Reauditoría.** `baseline <ruta> --run-id <id> --ref <rama>` trae el baseline y las decisiones de la carpeta del ciclo.
- **Guardia del juicio.** `guardia` compara el estado de git y las puntas de todas las ramas del repositorio del usuario antes y después del juicio.
- **Resolución temporal.** `started_at` y `approved_at` llevan microsegundos (UTC): una decisión aprobada justo antes de iniciar la ronda se aplica.

Modo remoto: sin cambios de principio; el borrado manual de ramas está listado con su enlace (`cleanup`), y no bloquea el cierre.

## Riesgos y límites [Inferencial]

- **Permisos:** publicar la rama exige escritura en el repositorio auditado. Sin ella, `publish --push` se detiene con error y el auditor pide permiso de escritura al usuario; no hay flujo sin rama (decisión `decisiones/20261210-rama-de-auditoria-obligatoria.md`, que reemplaza en ese punto a `20261203-validacion-estructural-checklist-y-entrega-md.md`).
- **Versión del auditor:** `scan` exige que `dlc.audit` esté limpio y su commit en una rama remota (decisión `decisiones/20261210-estado-del-auditor.md`). Si el auditor, el perfil o una regla cambian durante el ciclo, la ronda emite `AVISO`. Durante una auditoría el auditor no modifica `dlc.audit`: un defecto del propio auditor se reporta, el ciclo se detiene y se corrige en una conversación de desarrollo aparte (regla 13 de `AGENTS.md`; decisión `decisiones/20261211-auditor-no-se-modifica-durante-auditoria.md`).
- **Ramas `audit/*`:** una por ronda; se eliminan al cerrar el ciclo. Si el ciclo se abandona sin `APROBADO`, quedan hasta que se limpian con `cleanup --abandoned` (simulación, lista exacta confirmada por el usuario y frase literal con `--confirmacion`) o se borran a mano. Una rama cuyo `hallazgos.json` no es legible cuenta como abandonada, con aviso, y solo se borra por nombre confirmado (decisiones `20261210-limpieza-de-ciclos-abandonados` y `20261214-rama-ilegible-limpieza-por-nombre`).
- **No hay registros tras el cierre.** Este repositorio no guarda informes: el informe de cada ronda vive en la rama `audit/*` del repositorio auditado mientras dura el ciclo, y el informe final solo en la conversación. Al cerrar, `purge` elimina los archivos de trabajo. La trazabilidad que perdura es la del repositorio auditado (los commits de corrección y el merge del integrador).
- **Permiso de borrado:** eliminar ramas remotas exige escritura; si el remoto lo rechaza (puede ocurrir aunque `publish` haya funcionado en la misma sesión), `cleanup` falla y se informa sin reintentar por otra vía. El ciclo se cierra igual: el usuario borra a mano las ramas listadas y `purge` se ejecuta solo tras su confirmación.
- **Repositorios privados en la nube:** requieren adjuntar el repositorio a la sesión con acceso de escritura.
- **Archivos renombrados** durante la corrección cambian la huella y aparecen como resuelto más nuevo.
- **Confianza en el integrador:** el cierre es un dato, no una orden; sus textos se tratan como no confiables.
