# Contrato de salida

Versión del contrato: `1.0` (campo `schema_version`). Las claves JSON van en inglés; los textos, en español.

## Estructura de carpetas de una auditoría

> Estos archivos existen **solo** en el directorio de trabajo temporal (fuera de este repositorio) y en la rama `audit/<run_id>` del repositorio auditado mientras dura el ciclo. Este repositorio no guarda informes.

```
<directorio-de-trabajo-temporal>/runs/<repo>/<run_id>/
	hallazgos.json        # fuente de verdad
	decisiones.json       # memoria del ciclo: falsos positivos y limitaciones aprobados por el usuario
	informe.md            # generado
	prompt-integrador.md  # prompt A, generado
	prompts/
		INDEX.md
		01-<grupo>.md
```

La misma carpeta se publica en la rama `audit/<run_id>` del repositorio auditado como `.audit/<run_id>/` (con `target.path` anonimizado). En modo remoto la publicación es obligatoria: si `publish --push` no puede escribir, termina con error y no hay variante sin rama (decisión `decisiones/20261210-rama-de-auditoria-obligatoria.md`). `python -m dlc_audit baseline <clon> --run-id <id>` trae `hallazgos.json` y `decisiones.json` de la rama a `runs/<repo>/baseline-<id>/`.

Con `simulate --scan`, el árbol combinado se conserva en `<directorio-de-trabajo-temporal>/integracion/<repo>/...` y `target.path` apunta a él; `purge` lo elimina.

`run_id` = `YYYYMMDDTHHMMSSZ-<repo>` en la ronda 1 y `YYYYMMDDTHHMMSSZ-r<N>-<repo>` desde la ronda 2.

## Documento del run (`hallazgos.json`)

| Campo | Tipo | Descripción |
|---|---|---|
| `schema_version` | string | `1.0` |
| `run_id` | string | Identificador único del run |
| `auditor` | objeto | `name`, `version`, `revision` (commit de dlc.audit) |
| `profile` | objeto | `name`, `version` |
| `round` | entero | 1 en la primera auditoría; baseline + 1 después |
| `baseline_run_id` | string o null | Run anterior con el que se compara |
| `target` | objeto | `name`, `path`, `revision` (commit auditado), `dirty` (bool), `url` (sin credenciales), `ref` (rama auditada) |
| `started_at`, `finished_at` | string ISO 8601 UTC | Marcas de tiempo |
| `coverage` | objeto | `files_total`, `files_by_domain`, `excluded`, `accepted_exceptions` (usadas) y `exceptions_vigentes` (todas las vigentes para este objetivo, para filtrar también los hallazgos de juicio) |
| `integration` | objeto | Solo con `simulate --scan`: `base`, `branch`, `base_revision`, `branch_revision`, `merged`, `behind`, `simulated`, `branch_files` (archivos que la rama cambia respecto a la base) |
| `ciclo` | objeto | Contexto del ciclo. Incluye `cadena` (lista de `run_id` de todas las rondas del ciclo, usada por el prompt de merge; decisión `20261214-cadena-de-rondas-en-el-run`). Además: `origen` (`auditor_revision`, `profile_version`, `rule_versions` del inicio del ciclo), `baseline_run_id`, `baseline_revision`, `baseline_findings` (compactos) y `diff_files` (archivos cambiados desde el baseline). Lo escribe `scan` o `simulate` |
| `scan_base` | objeto | Solo con `scan` (H-05, decisión `20261214-scan-rama-atrasada-bloquea`): `base` (rama contra la que se mide), `branch` (rama auditada) y `behind` (commits que le faltan a la rama). Con `behind > 0` solo existe si se usó `--allow-behind` con confirmación |
| `confirmaciones` | lista | Frases literales del usuario que permitieron acciones sensibles en este run: `[{accion, frase, fecha}]`, con `fecha` en UTC. Incluye las de `simulate --allow-behind`, `scan --allow-behind` y las pendientes de `fetch --allow-open-cycle` del clon (ver abajo) |
| `rules` | lista | Estado de cada regla del perfil (ver abajo) |
| `executive_summary` | string | Lo redacta el agente; obligatorio en `--final` |
| `limitations` | lista de string | Qué no se revisó y por qué |
| `findings` | lista | Hallazgos |

### `rules[]`

| Campo | Valores |
|---|---|
| `id`, `version` | Regla y versión aplicada |
| `method` | `deterministic` (la evalúa `scan`) o `judgment` (la evalúa el agente) |
| `status` | `evaluated`, `not_applicable`, `pending` |
| `note` | Motivo si `not_applicable` |

En `--final` no puede quedar ninguna regla en `pending`.

### `findings[]`

| Campo | Tipo | Descripción |
|---|---|---|
| `id` | string | `<RULE>-<huella>`; estable entre runs (ver Huella) |
| `rule_id`, `rule_version` | string | Debe existir en el catálogo |
| `severity` | enum | `critical`, `high`, `medium`, `low`, `info` |
| `confidence` | enum | `verified`, `inferential`, `unverified` |
| `title` | string | Corto |
| `description` | string | Qué ocurre y por qué importa |
| `evidence` | lista | Al menos una (ver abajo) |
| `recommendation` | string | Qué cambiar |
| `effort` | enum | `S` (< 1 h), `M` (< 1 día), `L` (> 1 día) |
| `change_group` | string | Agrupa hallazgos en un mismo prompt de cambio |
| `detected_by` | enum | `scan` o `agent` |
| `origen` | enum | Solo en simulaciones de integración, para **todos** los hallazgos (también los de juicio; lo asigna `validate --assign-ids`): `rama` (archivo que modifica la rama) o `base` (heredado de la base; informativo, no bloquea ni se corrige en la rama) |
| `occurrences` | lista | Opcional: `[{line, key}]`, todas las líneas del archivo de la primera evidencia donde ocurre el mismo problema. `key` = sha1 de la línea normalizada (10 caracteres), `null` si la evidencia está redactada; `validate --assign-ids` la calcula y `validate` la comprueba. El hallazgo persiste mientras quede alguna `key` |
| `bloqueo` | objeto | Calculado por el código, nunca a mano: `{bloquea, motivo}`. `motivo` (si no bloquea): `falso_positivo`, `heredado`, `severidad`, `no_verificado`, `limitacion_aceptada`, `regla_cambiada`, `fuera_del_diff`, `max_rondas`. Dictamen, informe y prompts usan solo este campo (decisión `decisiones/20261210-bloqueo-calculado-y-dictamen.md`) |
| `status` | enum | `open` en Fase 1 |

### `evidence[]`

| Campo | Descripción |
|---|---|
| `type` | `file` (cita de código), `absence` (algo que debería existir y no existe) o `file_size` (el archivo existe y el hallazgo es su tamaño, sin línea que citar) |
| `path` | Ruta relativa al repositorio objetivo, con `/` |
| `line_start`, `line_end` | Solo `file` |
| `size_bytes` | Solo `file_size`: entero; `validate` lo compara con el tamaño real en disco |
| `excerpt` | Solo `file`: texto literal de esas líneas (se compara sin espacios) |
| `redacted` | `true` si el extracto oculta un secreto; no se compara el texto |
| `note` | Opcional |

## Cierre del integrador (`cierre.json`, prompt B)

| Campo | Descripción |
|---|---|
| `run_id`, `base_revision` | Deben coincidir con el baseline |
| `head_revision` | Último commit empujado; debe existir y descender de `base_revision` |
| `branch` | Rama que se re-auditará |
| `findings[]` | Un elemento por hallazgo del baseline. Un `fixed` exige `commits`, `files` y `verification` (error si falta cualquiera; decisión `20261214-fixed-exige-commits-files-verification`). Campos: `id`, `status` (`fixed`, `not_applicable`, `not_fixed`, `partial`), `commits`, `files`, `verification`, `note` |
| `findings[].control_state` | Opcional en `fixed`: `implemented`, `stub` o `absent`. `stub` y `absent` se rechazan |
| `findings[].proposal` | Opcional: `{"tipo": "falso_positivo"|"limitacion", "motivo": "..."}`. Es una **propuesta**; solo el usuario la aprueba con `decide`. `closure` la lista en `proposals`; una propuesta mal formada es un aviso |
| `findings[].limitation` | Obsoleto como aprobación: un `approved_by` o `approved_at` del integrador se degrada a propuesta con un aviso (decisión `decisiones/20261210-memoria-del-ciclo-y-aprobaciones.md`) |
| `out_of_scope_changes[]` | Objetos `{"path": "<ruta relativa>", "reason": "<motivo>"}` de archivos cambiados que ningún hallazgo cubre; `commit` es opcional. `file` se acepta como alias de `path` con un aviso informativo; una entrada sin ruta o sin `reason` genera aviso, no error |

`closure` genera `closure-check.json`: `errors`, `warnings` (deriva, archivos declarados que no cambiaron, commits fuera de rango), `changed_files`, `claims`, `statuses` (estado declarado por hallazgo), `proposals` (propuestas del integrador) y `contradicted` (declarados `fixed` que la nueva auditoría sigue detectando; con `occurrences`, si queda alguna de las líneas declaradas). El cierre debe cubrir los hallazgos corregibles del baseline; los heredados, falsos positivos, limitaciones aceptadas y demás no corregibles son opcionales. Entre rondas los hallazgos se vinculan por id y, si no coincide, por regla, tipo de evidencia y ruta; un `partial` se muestra como persistente.

## Memoria del ciclo (`decisiones.json`)

```json
{"schema_version": "1.0", "decisiones": [
	{"huella": "<id>", "rule_id": "...", "path": "...", "tipo": "falso_positivo|limitacion",
	 "motivo": "...", "approved_by": "...", "approved_at": "AAAA-MM-DDThh:mm:ssZ", "run_id": "...",
	 "evidence": {"type": "file", "path": "...", "line_start": 1, "line_end": 1, "excerpt": "..."},
	 "occurrences": [{"line": 1, "key": "<line_key>"}],
	 "extiende": "<huella>", "confirmo_grave": true}
]}
```

- Solo la escribe `decide` (el código fija `approved_at` en UTC). Se publica en `.audit/<run_id>/` y se hereda con `--baseline`.
- Una decisión vale para la misma huella y solo si `approved_at` es anterior a `started_at` de la ronda; si `started_at` no es válido, no se aplica ninguna.
- `evidence` y `occurrences` son la evidencia y todas las líneas aprobadas. La decisión cubre también un hallazgo de la misma regla y ruta con otra huella si todas sus líneas (extracto y `occurrences`) tienen una `key` aprobada.
- `extiende` (opcional) marca una extensión registrada con `decide <hallazgos.json-actual> --extiende <huella>`: vale en la misma ronda (`run_id`) si la decisión extendida es válida. Es la única excepción a `approved_at` < `started_at`.
- `confirmacion` (obligatorio en toda decisión desde la decisión `20261214-confirmacion-literal-del-usuario`): la frase literal que el usuario escribió en la conversación. `decide` la exige junto a `--aprobado-por`, y también `--extiende`.
- `decisiones.json` puede tener además `confirmaciones`: `[{"accion", "frase", "fecha"}]` para los borrados (`cleanup --delete`, `--abandoned --delete`) y los `--allow-*` que no son decisiones. `decide` y `guardar` conservan esa lista.
- `confirmo_grave` (solo en falsos positivos sobre hallazgos de `approval.always_block`) lo escribe `decide --confirmo-grave`. Sin esa marca, un falso positivo no silencia un hallazgo grave. `informe.md` los lista al inicio, en "Hallazgos graves marcados como falso positivo por el usuario".
- `validate` avisa `posible decisión no aplicada` cuando un hallazgo coincide con una decisión vigente solo por regla y ruta.
- `decide` rechaza una limitación sobre `critical`, `high` o una regla de `approval.no_limitation_rules`.

## Cierre del ciclo

- `cleanup` no escribe nada en disco: borra las ramas `audit/*` del ciclo e informa por pantalla.
- `cleanup --delete` y `cleanup --abandoned --delete` exigen `--confirmacion "<frase literal del usuario>"`. La frase se guarda en `decisiones.json` (ciclo) o se imprime (abandonadas, sin run). Una rama `audit/*` ilegible cuenta como abandonada: solo se borra si su nombre exacto está en `--ramas` (decisión `20261214-rama-ilegible-limpieza-por-nombre`).
- `cleanup` devuelve en `refused` cada rama cuyo borrado falló y conserva en `deleted` las ya borradas (H-07).
- `cleanup --abandoned --repo <clon> --branch <rama> [--run-id <id>]` lista las ramas `audit/*` de ciclos abandonados de la misma rama; con `--delete --ramas <lista>` borra exactamente esa lista, confirmada por el usuario. Nunca toca otras ramas ni el ciclo en curso.
- `purge <repo>` elimina `runs/<repo>/`, `clones/<repo>/`, `demo/<repo>/`, `integracion/<repo>/` y `simulations/<repo>/` del directorio de trabajo.
- `merge-prompt` genera `prompt-merge.md` (prompt C) junto al run final. No se genera si la rama auditada ya es la principal.

## Severidad

| Nivel | Criterio |
|---|---|
| `critical` | Compromiso inmediato: secreto expuesto, ejecución arbitraria, inyección explotable |
| `high` | Riesgo serio de seguridad, pérdida de datos o fallo silencioso |
| `medium` | Deuda que degrada mantenibilidad, trazabilidad o resiliencia |
| `low` | Convención, higiene |
| `info` | Observación sin acción obligatoria |

## Certeza (`confidence`)

| Valor | Marca en el informe | Cuándo |
|---|---|---|
| `verified` | Verificado | La evidencia demuestra el hallazgo sin interpretación |
| `inferential` | **[Inferencial]** | Detección heurística o juicio apoyado en la evidencia |
| `unverified` | **[No verificado]** | Sospecha que requiere confirmar con el equipo; se reporta, no se prioriza |

`verified` exige evidencia que `validate` haya comprobado contra el archivo real.

## Huella (identificador estable)

`id = <rule_id>-<sha1(rule_id | type | path | extracto normalizado)[:10]>` usando la **primera** evidencia. No incluye números de línea, así que sobrevive a cambios de posición. Sirve para reconciliar runs: un `id` presente en el baseline y ausente ahora se considera **resuelto**.

Dos hallazgos de la misma regla con el mismo archivo y extracto colisionan; `validate` lo rechaza.

## Reglas del catálogo (`rules/*.json`)

| Campo | Descripción |
|---|---|
| `id`, `version` | `DOM-NNN`, SemVer |
| `title`, `description` | Qué se verifica y por qué |
| `domain` | `transversal`, `skills-agentes`, `sql-plsql`, `python`, `javascript`, `node`, `react`, `vue`, `angular`, `nextjs` |
| `applies_to` | `["*"]` o lista de dominios que deben estar presentes en el objetivo |
| `severity`, `effort` | Valores por defecto (el perfil puede sobrescribir severidad) |
| `method`, `detector` | `deterministic` + función de `scan`, o `judgment` |
| `remediation`, `acceptance` | Qué cambiar y cuándo se considera corregido (alimenta los prompts) |
| `valid_from`, `valid_to` | Vigencia; `valid_to: null` = abierta |
| `source`, `source_verified` | Origen; `false` si el criterio no se ha contrastado con la fuente |
| `params` | Opcional. Parámetros del detector, propios de cada regla; cambiarlos exige subir la `version` de la regla. Hoy solo `TRN-011`: `params.languages`, lista de objetos con `name`, `extensions` (lista), `manifests` (nombres o globs), `readme_pattern` (expresión regular), y opcionales `case_sensitive` (booleano) y `manifest_contains` (lista de `{"file", "text"}`) |
| `requirements` | Opcional. IDs de requisitos oficiales de `docs/cumplimiento/` (por ejemplo `S-03`, `A-03`) que respalda la regla. Alimenta la sección de cumplimiento del informe |

## Sección de cumplimiento del informe

`informe.md` incluye, antes del resumen ejecutivo, la sección "Sospechas graves sin verificar: decide el usuario" cuando hay hallazgos `critical` o `high` con certeza `unverified`. No cambia el dictamen.

`informe.md` incluye "Cumplimiento de requisitos oficiales" cuando alguna regla del run tiene `requirements`. Estado por requisito: `CUMPLE`, `NO_CUMPLE`, `NO_APLICA` o `NO_VERIFICADO`. `CUMPLE` significa que las reglas vinculadas se evaluaron sin hallazgos; no sustituye la verificación humana. No afecta al dictamen.

## Perfil (`profiles/<nombre>.json`)

Selecciona catálogos, deshabilita reglas, sobrescribe severidades, define exclusiones por glob y las convenciones que se inyectan en los prompts por dominio. Además:

| Clave | Uso |
|---|---|
| `approval` | `block_on`: severidades que impiden la aprobación; `unverified_blocks`: si los no verificados bloquean (por defecto no); `always_block`: `[{severity, confidence[]}]` que siguen bloqueando fuera del diff, en `max_rondas` o con su regla cambiada (por defecto `critical` con cualquier certeza y `high` `verified`); `no_limitation_rules`: globs de reglas que no admiten limitación (por defecto `STB-*`, `TRN-001`) |
| `merge` | `strategy` del prompt de merge: `no-ff` (por defecto), `squash` o `ff-only` |
| `accepted_exceptions` | Lista de excepciones aceptadas por el usuario. Campos: `id`, `repo` (nombre del objetivo o `*`), `rule_id`, `paths` (globs), `reason`, `approved_by`, `valid_from`, `valid_to` (opcional). `scan` no informa un hallazgo si toda su evidencia coincide con los globs de una excepción vigente de su misma regla. Cada excepción usada se declara en `limitations` y en `coverage.accepted_exceptions`; nunca se omite en silencio. Aplica a los hallazgos de `scan` y, en `validate`, también a los de juicio (con `coverage.exceptions_vigentes`) |
| `observaciones` | Política de observaciones (decisión `20261214-politica-de-observaciones-en-perfil`): `no_corregibles` (motivos que no se piden al integrador) y `grupos` (`clave`, `titulo`, `motivos`, en el orden del informe). Sin esta clave se usan los valores por defecto del código |
| `handoff` | Por rol (`integrator`, `auditor`): `conversation` (`MISMA` o `NUEVA`) y `reason`. Se imprimen en la cabecera de cada prompt. El perfil `default` (1.8.0) usa `NUEVA` para ambos |

## Guardia de integridad (`guardia.json`)

Decisión `20261214-guardia-de-integridad`. `python -m dlc_audit guardia antes <hallazgos.json> --repo <clon>` guarda en el directorio del run:

```json
{"antes": {"objetivo": "<ruta>", "objetivo_status": ["..."], "auditor_status": ["..."], "fecha": "AAAA-MM-DDThh:mm:ssZ"}}
```

`guardia despues` añade `despues`, `cambios` (diferencias de `git status --porcelain`) y, si falla, `error`. `validate` muestra como errores los `cambios`, el `error` o la falta de `despues`. Límite: no ve escrituras fuera del clon ni en archivos ignorados.

## Modo, origen y exportación del run (modo local)

- `modo`: `"remoto"` o `"local"`, derivado de la carpeta (nunca declarado).
- `origen`: remoto, `{"tipo": "remoto", "url": "<saneada>"}`; local, `{"tipo": "local", "nombre": "<repo>", "identidad": "<commit raíz menor>"}`. Sin ruta absoluta en el run publicable.
- `exportacion`: `{"carpeta", "revision", "archivos", "bytes"}`. Copia por blobs del commit auditado (solo archivos legibles, por debajo de `MAX_TEXT_BYTES`). `publish` la redacta como `"(local)"`. Un run nuevo sin `exportacion` no se valida (error claro); los runs anteriores validan contra el disco.
- `scan_base`: `{"base", "behind", "branch"}` (la rama auditada, también en local).

## Ficheros del modo local

| Fichero | Dónde | Contenido |
|---|---|---|
| `ciclo.json` | `<base>/ciclos/<clave>/` | `estado` (`abierto`/`cerrado`/`abandonado`), `modo`, `rama`, `identidad`, `ruta` (solo aquí), `creado_utc`, `actualizado_utc`, `cerrado_utc`, `abandonado_utc`, `motivo_abandono`, `frase_abandono` (solo con `abandonado`), `confirmaciones_pendientes` |
| `ciclo.lock` | `<base>/ciclos/<clave>/` | `pid`, `host`, `fecha` (UTC); existe solo mientras hay un proceso que cambia el ciclo |
| `rondas/<run_id>/hallazgos.json` y `decisiones.json` | `<base>/ciclos/<clave>/` | Memoria de la ronda |
| `dlc-audit-origen.json` | `.git/` del clon remoto de dlc.audit | `modo` (`remoto`) y `url` saneada |

La clave del ciclo es `sha1(identidad + "\n" + rama)` con 16 caracteres hexadecimales. La identidad es el commit raíz menor entre todas las referencias del repositorio.

## Pendientes de `fetch --allow-open-cycle`

`fetch --allow-open-cycle --confirmacion "<frase>"` guarda la confirmación en `.git/dlc-audit-confirmaciones.json` del clon, fuera del árbol de trabajo. El siguiente `scan` o `simulate --scan` sobre ese clon la incorpora a `confirmaciones` del run (con `fecha` UTC) y elimina el archivo pendiente. `purge` elimina el clon y, con él, el pendiente.
