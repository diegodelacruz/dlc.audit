# Contrato de salida

Versión del contrato: `1.0` (campo `schema_version`). Las claves JSON van en inglés; los textos, en español.

## Estructura de carpetas de una auditoría

> Estos archivos existen **solo** en el directorio de trabajo temporal (fuera de este repositorio) y en la rama `audit/<run_id>` del repositorio auditado mientras dura el ciclo. Este repositorio no guarda informes.

```
<directorio-de-trabajo-temporal>/runs/<repo>/<run_id>/
	hallazgos.json        # fuente de verdad
	informe.md            # generado
	prompt-integrador.md  # prompt A, generado
	prompts/
		INDEX.md
		01-<grupo>.md
```

La misma carpeta se publica en la rama `audit/<run_id>` del repositorio auditado como `.audit/<run_id>/` (con `target.path` anonimizado).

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
| `coverage` | objeto | `files_total`, `files_by_domain`, `excluded` |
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
| `origen` | enum | Solo en simulaciones de integración: `rama` (archivo que modifica la rama) o `base` (heredado de la base; informativo, no bloquea ni se corrige en la rama) |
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
| `findings[]` | Un elemento por hallazgo del baseline: `id`, `status` (`fixed`, `not_applicable`, `not_fixed`, `partial`), `commits`, `files`, `verification`, `note` |
| `findings[].control_state` | Opcional en `fixed`: `implemented`, `stub` o `absent`. `stub` y `absent` se rechazan |
| `findings[].limitation` | Opcional en `not_fixed` o `partial`: `{kind: "functionality", approved_by, approved_at}`. Ver `protocolo.md` |
| `out_of_scope_changes[]` | Objetos `{"path": "<ruta relativa>", "reason": "<motivo>"}` de archivos cambiados que ningún hallazgo cubre; `commit` es opcional. `file` se acepta como alias de `path` con un aviso informativo; una entrada sin ruta o sin `reason` genera aviso, no error |

`closure` genera `closure-check.json`: `errors`, `warnings` (deriva, archivos declarados que no cambiaron, commits fuera de rango), `changed_files`, `claims`, `statuses` (estado declarado por hallazgo) y `contradicted` (declarados `fixed` que la nueva auditoría sigue detectando). Entre rondas los hallazgos se vinculan por id y, si no coincide, por regla, tipo de evidencia y ruta; un `partial` se muestra como persistente.

## Cierre del ciclo

- `cleanup` no escribe nada en disco: borra las ramas `audit/*` del ciclo e informa por pantalla.
- `purge <repo>` elimina `runs/<repo>/`, `clones/<repo>/` y `demo/<repo>/` del directorio de trabajo.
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

`informe.md` incluye "Cumplimiento de requisitos oficiales" cuando alguna regla del run tiene `requirements`. Estado por requisito: `CUMPLE`, `NO_CUMPLE`, `NO_APLICA` o `NO_VERIFICADO`. `CUMPLE` significa que las reglas vinculadas se evaluaron sin hallazgos; no sustituye la verificación humana. No afecta al dictamen.

## Perfil (`profiles/<nombre>.json`)

Selecciona catálogos, deshabilita reglas, sobrescribe severidades, define exclusiones por glob y las convenciones que se inyectan en los prompts por dominio. Además:

| Clave | Uso |
|---|---|
| `approval` | `block_on`: severidades que impiden la aprobación; `unverified_blocks`: si los no verificados bloquean (por defecto no) |
| `merge` | `strategy` del prompt de merge: `no-ff` (por defecto), `squash` o `ff-only` |
| `accepted_exceptions` | Lista de excepciones aceptadas por el usuario. Campos: `id`, `repo` (nombre del objetivo o `*`), `rule_id`, `paths` (globs), `reason`, `approved_by`, `valid_from`, `valid_to` (opcional). `scan` no informa un hallazgo si toda su evidencia coincide con los globs de una excepción vigente de su misma regla. Cada excepción usada se declara en `limitations` y en `coverage.accepted_exceptions`; nunca se omite en silencio. Solo aplica a hallazgos de `scan`; el agente que evalúa reglas de juicio respeta las excepciones listadas en `coverage.accepted_exceptions` |
| `handoff` | Por rol (`integrator`, `auditor`): `conversation` (`MISMA` o `NUEVA`) y `reason`. Se imprimen en la cabecera de cada prompt |
