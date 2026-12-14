# Changelog

Formato: [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).

## [Unreleased]

### Añadido (abandono de ciclos locales, defecto de la prueba manual en Windows)

- `ciclo abandonar <clave> --motivo "<texto>" --confirmacion "<frase literal>"`: abandona un ciclo local abierto sin tocar el repositorio del usuario. Un ciclo abandonado no bloquea otras ramas, `fetch` no lo reabre en silencio y `purge --ciclo` lo borra con la frase del usuario. `fetch` imprime la clave del ciclo. Decisión `20261214-modo-local-abandono-de-ciclos.md`; pruebas en `tests/test_abandono_local.py`.
- La guía de prueba manual local (paso 5) usa el abandono, la purga y una comprobación final sin rastro, en bash y PowerShell.

### Añadido (codificaciones no soportadas)

- Un archivo que empieza con BOM UTF-16 o UTF-32 no se analiza ni se exporta: se declara la limitación `<ruta>: codificación UTF-16/UTF-32 no soportada; no se analizó.` Un archivo UTF-8 con BOM se analiza normalmente (`tests/test_codificacion.py`). Decisión `20261214-codificaciones-no-soportadas.md`.


### Corregido (D2 y D3, prueba manual en Windows)

- D2: la prueba manual escribe UTF-8 sin BOM en PowerShell 5.1 y 7 (`WriteAllText` con `UTF8Encoding($false)`). Se documenta la variante con BOM.
- D3: la comparación del estado acepta el estado vacío (`ReadAllText`) y compara también las puntas de `refs/heads/`, igual que en Linux y macOS.

### Corregido (D1, BOM UTF-8 en Windows)

- Un archivo con BOM (EF BB BF) se analizaba mal: el BOM llegaba al texto, `ast.parse` daba error de sintaxis y no se ejecutaba ninguna regla PYT. Ahora `common.texto_utf8` es el único punto de decodificación del análisis, la exportación y `validate`: quita el BOM y normaliza los finales de línea. Un archivo con y sin BOM dan los mismos hallazgos y las mismas huellas (`tests/test_bom.py`). Los JSON, las plantillas, las skills y el catálogo se leen con `utf-8-sig`.

### Documentación (Bloque 3)

- `docs/protocolo.md`: modo local (entrada, ciclo, análisis, cierre, memoria, bloqueo, integrador local, reauditoría, guardia).
- `docs/contrato-salida.md`: `modo`, `origen`, `exportacion`, ficheros del modo local y clave del ciclo.
- `AGENTS.md` versión 1.15: reglas 1 y 2 con el modo local; §4 con el flujo local.
- `docs/prueba-extremo-a-extremo.md`: prueba manual del modo local en Windows, macOS y Linux (**[No verificado]** en Windows y macOS).
- README: sección Modo local.

### Añadido (prompts y skills locales, baseline local, L7, resolución temporal)

- Prompts locales: integrador sin push (commit y `git rev-parse HEAD`) y merge con `git merge --no-ff` en el repositorio del usuario.
- `baseline <ruta> --run-id <id> --ref <rama>` en modo local (carpeta persistente del ciclo).
- `cleanup` remoto lista las ramas a borrar a mano con el enlace de GitHub; no bloquea el cierre (L7).
- Resolución temporal con microsegundos (UTC) en `started_at` y `approved_at`; la limitación de segundos se quita.
- Skills `audit-repo` y `reaudit` con el modo local.

### Añadido (E2E del ciclo local, punto 6)

- `tests/test_e2e_local.py`: ronda 1 local; el integrador corrige en la rama A con commit y declara `fixed` con sus archivos; propone un falso positivo; cierre con `closure`; exclusión mutua en vivo (la rama se mueve después de declarar el cierre, en un repositorio de prueba); `decide`; ronda 2 leída solo desde la carpeta persistente; `validate --final`; `closure --new-run`; `cleanup` (APROBADO, ciclo cerrado); `purge --ciclo` y `purge` sin rastro.
- Resolución temporal con microsegundos (UTC) en `started_at` y `approved_at`: una decisión aprobada justo antes de iniciar la ronda se aplica (`docs/decisiones/20261214-resolucion-temporal-microsegundos.md`).

### Cambiado (aislamiento independiente del orden de carga)

- `tests/aislamiento.py` aplica el aislamiento al importarse (una sola vez): fija `DLC_AUDIT_WORKDIR` y redirige `HOME`, `USERPROFILE`, `XDG_STATE_HOME` y `LOCALAPPDATA` a carpetas temporales. Todo módulo de prueba hace `from tests import aislamiento` y `aislamiento.comprobar()`.
- `tests/test_integrity.py` comprueba que todo módulo de prueba lo importa y lo comprueba.
- Un módulo ejecutado solo (`python -m unittest tests.test_modo_local`) deja la carpeta por defecto intacta.

### Corregido (aislamiento de la suite y bloqueo en cierres)

- **Aislamiento.** La causa era que varias pruebas quitaban `DLC_AUDIT_WORKDIR` y la suite caía al valor por defecto, la carpeta del usuario. Ahora el primer módulo de aislamiento (sustituido después por `tests/aislamiento.py`) redirigía también `HOME`, `USERPROFILE`, `XDG_STATE_HOME` y `LOCALAPPDATA`, y las pruebas restauran el valor de la suite con `tests/aislamiento.py`. `tests/test_zz_aislamiento.py` compara rutas, tamaños y mtime de la carpeta por defecto real con la instantánea de la carga.
- **Bloqueo.** `closure`, `decide` y `purge --ciclo` toman `ciclo.lock` en los ciclos locales. Prueba con un proceso hijo real (`tests/test_bloqueo_cierres.py`).

### Añadido (cierre del ciclo local)

- `publish` de un run local se rechaza: no se publica ninguna rama en modo local.
- `cleanup` de un run local aprobado marca el ciclo como `cerrado`; no borra ramas (D-12 en local).
- `purge <repo> --ciclo --confirmacion "<frase>"` borra la memoria de los ciclos locales cerrados del repositorio; los abiertos no se tocan.
- Pruebas: `tests/test_cierre_local.py`.

### Cambiado (punto de control 3, revisión por el responsable)

- `scan` deriva el modo de la carpeta; se elimina `--modo` (D-01 revisada). Metadatos de origen en el `.git` del clon remoto (`dlc-audit-origen.json`).
- Exportación del commit: solo los archivos legibles (texto por debajo de `MAX_TEXT_BYTES`), con AVISO del número de archivos y bytes.
- `validate` solo usa el respaldo en disco para runs anteriores sin el campo `exportacion`; un run nuevo sin exportación da error claro.
- Bloqueo del ciclo (`ciclo.lock`) en `fetch` local y `scan` local; nuevo comando `ciclo liberar <clave> --confirmacion "<frase>"`.
- Aislamiento de pruebas: el primer módulo de aislamiento fija `DLC_AUDIT_WORKDIR` para toda la suite (se carga primero por orden alfabético de `discover`; un `__init__.py` en tests no se ejecuta con `discover -s tests`); `tests/test_zz_aislamiento.py` verifica que nada escribió en la carpeta por defecto.

### Añadido (commit 10: modo local en fetch, scan, simulate y closure)

- `fetch <ruta>` abre el ciclo de una rama local sin clonar (`dlc_audit/modo_local.py`). Sin rama y con cabeza desacoplada, error.
- `scan --modo local --ref RAMA --base BASE`: audita el commit de la rama; los cambios del checkout solo detienen si el checkout es la rama auditada (L2 ajustada); los archivos sin seguimiento son aviso. Hallazgos en la carpeta del ciclo.
- `simulate <ruta>` local: ramas locales resueltas a SHA y clon sin checkout; el repositorio del usuario no cambia.
- `closure` con baseline local compara la punta con `refs/heads/<rama>` (L4).
- Pruebas: `tests/test_modo_local.py` (la carpeta del usuario no cambia: HEAD, ramas, estado y archivos).

### Cambio incompatible (commit 9): `DLC_AUDIT_WORKDIR` es la base

- **Antes:** `DLC_AUDIT_WORKDIR` era la carpeta de trabajo, y por defecto era `<temporal del sistema>/dlc-audit` (en todos los modos).
- **Ahora:** `DLC_AUDIT_WORKDIR` es la carpeta base. El trabajo va en `<base>/trabajo/` y la memoria de los ciclos locales en `<base>/ciclos/`. Por defecto la base es la carpeta persistente del sistema: Windows `%LOCALAPPDATA%\dlc-audit`, macOS `~/Library/Application Support/dlc-audit`, Linux `$XDG_STATE_HOME/dlc-audit` o `~/.local/state/dlc-audit`.
- **Migración:** quien fijaba `DLC_AUDIT_WORKDIR=/ruta/x` debe fijar `DLC_AUDIT_WORKDIR=/ruta/x` como base; el trabajo antiguo en `/ruta/x/runs` queda en `/ruta/x/trabajo/runs`. Ningún dato se mueve solo.
- Explicado en README (sección *Cambio incompatible*).

### Añadido (commit 8: carpeta persistente, bloqueo, identidad y aviso de ruta)

- Carpeta persistente por sistema operativo (`base_dlc_audit`); `workdir()` pasa a `<base>/trabajo` y `ciclos_dir()` a `<base>/ciclos` (D-03).
- `memoria.Bloqueo` con `ciclo.lock` (creación exclusiva, PID, host y fecha; bloqueo huérfano informado y liberable solo con frase) y `MemoriaCarpetaCiclo` (A, D-04).
- `objetos.identidad_repo` (C) y aviso de ruta larga (D).

### Añadido (commit 7: exportación del commit para el juicio)

- `exportacion.carpeta` del run: copia por blobs del commit auditado. El juicio y `validate` la leen; el clon no. `publish` la redacta; `purge` la elimina. Rutas que solo difieren en mayúsculas: error (`tests/test_exportacion.py`).

### Pruebas (riesgo 4 en publish)

- `tests/test_riesgo4_publish.py`: un fallo de push con limpieza bloqueada conserva el error de git y deja el fallo de limpieza como nota. Sobre el código del commit 150ab67 esta prueba falla (la ocultación se reproduce).

### Cambiado (D-01: modo por entrada y texto de cambios sin commit)

- `clasificar_origen`: URL remota o ruta local. El modo remoto rechaza las rutas con un mensaje de modo local. `file://` se decodifica; un host remoto en `file://` se rechaza (`tests/test_d01_modo.py`).
- La limitación de cambios sin commit ahora dice que el commit se audita y lista los archivos que NO se auditaron, con los nuevos como "sin seguimiento" (`tests/test_c3_objetos.py`).
- Las pruebas del modo remoto con repositorios locales usan un parche de prueba de la clasificación (`tests/modo_remoto.py`); no existe en producción.

### Cambiado (C3: el análisis lee el commit desde git)

- `dlc_audit/objetos.py`: manifiesto (`ls-tree`) y contenido (`cat-file --batch`) del commit. `scan` y `escaneo` lo usan cuando hay repositorio git; sin él, se mantiene el disco.
- Los enlaces simbólicos cuentan como archivos con su destino; los submódulos y las rutas no UTF-8 van a `limitations`; `.git/` deja de aparecer en `coverage.excluded`.
- Las exclusiones comparan rutas POSIX con `fnmatchcase`. El resultado no depende de `core.autocrlf` (`tests/test_c3_objetos.py`).
- Pendiente: exportación por blobs para el juicio y lectura de `validate` desde el commit (decisión d02).

### Corregido (commit 3: entorno, UTF-8 y limpieza)

- **C5 versiones mínimas.** Python 3.11 y git 2.25.0 se comprueban al iniciar; error claro con código 2. Git ausente da un mensaje, no una traza. `tests/test_commit3_entorno.py`.
- **H-13 codificación.** Todas las llamadas a `subprocess` usan `encoding="utf-8"` y `errors="replace"`; la salida de la consola se reconfigura igual. Prueba estática sobre todo el paquete.
- **Hooks portables (d09).** `core.hooksPath` apunta a una carpeta vacía dentro del workdir en lugar de `/dev/null`.
- **Riesgo 4.** `limpiar_carpeta` no oculta el error principal de `publish` ni de `simulate` (`docs/decisiones/20261214-limpieza-sin-ocultar-error-principal.md`).

### Cambiado (H-21, sin cambio de comportamiento)

- La orquestación del ciclo pasa a `dlc_audit/ciclo.py` y la de scan a `dlc_audit/escaneo.py`. `__main__.py` solo tiene la CLI. Verificado con la suite y con la salida de `scan` idéntica byte a byte. `docs/decisiones/20261214-h21-separacion-ciclo-y-escaneo.md`.

### Corregido (modo local, Bloque 2, commit 1)

Decisiones: `docs/decisiones/20261214-modo-local-d07-proteccion-borrado.md` y `20261214-modo-local-c-identidad-del-repositorio.md`.

- **C1 ruta de Windows.** `repo_name` separa también por `\` y nunca devuelve una ruta, una unidad ni un UNC. Antes, `simulate --scan` con una ruta local de Windows podía borrar la carpeta del usuario. `tests/test_c1_borrado.py`.
- **C2 baseline y fetch.** El destino del baseline sale de `repo_name` corregido (`destino_baseline`).
- **Protección general de borrado.** `borrar_arbol` es el único punto de borrado recursivo: solo borra dentro de las raíces permitidas, nunca enlaces ni raíces, y quita el bit de solo lectura (H-12). `skills sync` solo puede borrar en `.claude/skills` y `.agents/skills`.
- **simulate.** Borra solo el clon que crea la propia llamada; una carpeta ya existente se detiene sin borrarla.
- **H-12 parcial.** `publish` y `simulate` crean sus carpetas temporales dentro de `workdir()`.

### Corregido (revisión independiente de main @ 7b5f92d, bloque 1)

Cada corrección tiene su prueba, escrita antes de la corrección y comprobada en rojo. Decisiones en `docs/decisiones/20261214-*.md`.

- **H-01 rutas no ASCII.** `git diff --name-only` y `ls-tree` usan `-z`: los archivos con tilde o ñ ya coinciden con su hallazgo y bloquean. `tests/test_h01_rutas_no_ascii.py`, `tests/test_e2e_hallazgos_h01_h03_h20.py`.
- **H-02 placeholders de secretos.** Solo valores exactos o marcadores de valor completo; se quitan `test*`, `example*`, `dummy*` y `your*`. TRN-001 pasa a 1.1.0. `tests/test_h02_placeholders.py`.
- **H-03 informativos.** `fuera_del_diff` y `regla_cambiada` no se piden al integrador ni se exigen en el cierre. `tests/test_h03_informativos.py`, `tests/test_e2e_hallazgos_h01_h03_h20.py`.
- **H-19 / H-20 dictamen.** Un `critical` o `high` heredado aparece en "Deuda grave heredada de la base". Los heredados y los informativos no bloquean ni son observación pendiente: solo ellos dan `APROBADO`. `tests/test_h19_h20_dictamen.py`.
- **H-09 `fixed`.** Exige `commits`, `files` y `verification` (error), y el cierre reporta todos los que faltan a la vez. `tests/test_h09_fixed_campos.py`.
- **H-06 confirmación literal.** `decide`, los borrados y los `--allow-*` exigen `--confirmacion`; la frase se guarda y el informe la muestra. `tests/test_h06_confirmacion.py`, `tests/test_fetch_confirmacion.py`.
- **H-05 atraso.** `scan` compara la rama con su base (HEAD de origin o `--base`); con atraso, error salvo `--allow-behind` con confirmación. `tests/test_h05_scan_atrasada.py`.
- **H-04 merge sin huecos.** El prompt de merge no tiene marcadores `<...>`, no ordena borrar la rama integrada y usa nombres literales de la cadena de rondas. `tests/test_h04_merge_sin_huecos.py`.
- **H-07 borrado parcial.** Un fallo al borrar una rama no pierde lo ya borrado: se acumula en `refused`. `tests/test_h07_borrado_parcial.py`.
- **H-08 rama ilegible.** Una rama `audit/*` cuyo `hallazgos.json` no es legible cuenta como abandonada, con aviso, y solo se borra por nombre exacto confirmado. `tests/test_h08_rama_ilegible.py`.
- **H-10 credenciales en URL.** Se quitan en cualquier parte del texto, no solo al inicio. `tests/test_h10_saneado_url.py`.
- **H-14 plantilla de revisión.** La comprobación de marcadores se hace sobre la plantilla, no sobre los títulos. `tests/test_h14_plantilla.py`.
- **H-15 fecha.** Las reglas se evalúan con la fecha UTC. `tests/test_h15_fecha_utc.py`.
- **H-16 remoto.** El cierre avisa si no hay remoto y distingue un fallo de red de una rama inexistente. `tests/test_h16_remoto.py`.
- **H-17 y H-18.** La skill cita `origen: base`; el índice de decisiones refleja el reemplazo parcial de `20261203`.
- **H-21 política en el perfil.** `NO_CORREGIBLES` y los grupos del informe están en `profiles/default.json` (1.10.0), con valores por defecto en código. `tests/test_h21_politica_en_perfil.py`.

### Añadido (bloque 1)

- Comando `python -m dlc_audit guardia antes|despues`: instantánea de `git status` del objetivo y de dlc.audit antes y después del juicio (decisión `20261214-guardia-de-integridad`). `dlc_audit/guardia.py`, `tests/test_h11_guardia.py`.
- `scan --base`, `scan --allow-behind` y `scan --confirmacion`; el run registra `scan_base`.
- `run["ciclo"]["cadena"]` con las rondas del ciclo.
- Sección "Confirmaciones del usuario" en el informe.
- Las frases de `fetch --allow-open-cycle` se incorporan al siguiente run (`tests/test_fetch_confirmacion.py`).

### Cambiado (bloque 1)

- El subagente `dlc-auditor` no tiene `Bash`: la validación la ejecuta el orquestador, que usa `guardia`.
- `fixed` sin `files` o `verification` es un error, no un aviso.
- `cleanup --delete`, `cleanup --abandoned --delete`, `decide`, `fetch --allow-open-cycle`, `simulate --allow-behind` y `scan --allow-behind` exigen `--confirmacion`.
- Las pruebas de dictamen, de bloqueo y del prompt del integrador se actualizaron a las decisiones 20261214 (los heredados y los informativos ya no piden observaciones ni aparecen en el prompt del integrador).


### Corregido

- **`heredado` antes que `severidad`.** Los hallazgos de la base con severidad `low` o certeza `unverified` se clasificaban como `severidad` o `no_verificado` y entraban en el checklist y en el prompt del integrador como si fueran de la rama. Ahora `heredado` se evalúa justo después de `falso_positivo`. Decisión `docs/decisiones/20261210-heredado-antes-que-severidad.md`; prueba `tests/test_bloqueo.py`.
- **Conteo de heredados en la limitación.** La limitación "N hallazgo(s) heredado(s)" se calculaba en `simulate` antes de añadir los hallazgos de juicio de `main`, y no coincidía con la tabla del informe (23 frente a 25 en la prueba manual). Ahora `validate --assign-ids` la recalcula con todos los hallazgos (`validate.limitacion_heredados`).
- Prueba E2E con un heredado `low` y otro `unverified`: quedan como `heredado`, no generan prompts de cambio ni aparecen en el prompt del integrador (`tests/test_e2e_ciclo.py`).

### Añadido (2026-12-11)

- **Regla 13 de `AGENTS.md` (1.14): el auditor no modifica dlc.audit durante una auditoría.** Un defecto del propio auditor se reporta, el ciclo se detiene y se corrige en una conversación de desarrollo aparte. Skills `audit-repo` y `reaudit` actualizadas. Decisión `docs/decisiones/20261211-auditor-no-se-modifica-durante-auditoria.md`.
- **Cierre con borrado manual de ramas.** Si `cleanup --delete` falla (por ejemplo, HTTP 403), el ciclo se cierra igual: el auditor lista las ramas exactas, el usuario las borra y `purge` se ejecuta solo tras su confirmación. Decisión `docs/decisiones/20261211-cierre-con-borrado-manual-de-ramas.md`.
- Resultado de la prueba manual del ciclo con rama en `docs/prueba-extremo-a-extremo.md`. `docs/protocolo.md` y `docs/contrato-salida.md` reflejan el orden de motivos con `heredado` después de `falso_positivo`.

### Cambiado (ciclo auditor-integrador, 2026-12-10)

- **Bloqueo calculado (P18, P1, P5, P10, P14).** Cada hallazgo lleva `bloqueo` = `{bloquea, motivo}`, calculado en `dlc_audit/bloqueo.py`; dictamen, informe y prompts usan solo ese campo. Motivos: `falso_positivo`, `severidad`, `no_verificado`, `heredado`, `limitacion_aceptada`, `regla_cambiada`, `fuera_del_diff`, `max_rondas`. `approval.always_block` (`critical` con cualquier certeza, `high` `verified`) sigue bloqueando fuera del diff, en `max_rondas` y con regla cambiada. Un `critical` `unverified` no bloquea. Si cambian dlc.audit, el perfil o una regla durante el ciclo, la ronda emite `AVISO`. Decisión `docs/decisiones/20261210-bloqueo-calculado-y-dictamen.md`; pruebas `tests/test_bloqueo.py`.
- **Reauditoría sobre el árbol combinado (P16, P17, P2, P3).** `simulate --scan --baseline` repite la simulación en la ronda N+1; el árbol combinado se conserva en `integracion/<repo>/` para que el juicio lea lo mismo que `scan`; la rama se resuelve como `upstream/`, `origin/` o local; todos los hallazgos reciben `origen`. Decisión `docs/decisiones/20261210-simulacion-en-reauditoria-y-arbol-combinado.md`; pruebas `tests/test_simulacion_ciclo.py`.
- **Memoria del ciclo y aprobaciones (P4, P8).** `decisiones.json` en la rama `audit/<run_id>`, heredado con `--baseline`; comandos `baseline` (trae baseline y decisiones desde la rama) y `decide` (el usuario aprueba falsos positivos y limitaciones). El integrador solo propone (`proposal` en el cierre); su `approved_by`/`approved_at` se degrada a aviso. El cierre solo exige los hallazgos corregibles. Decisión `docs/decisiones/20261210-memoria-del-ciclo-y-aprobaciones.md`; pruebas `tests/test_memoria_ciclo.py`, `tests/test_operacion_ciclo.py`.
- **Excepciones y ocurrencias (P6, P7).** Las excepciones vigentes del perfil (`coverage.exceptions_vigentes`) también filtran los hallazgos de juicio; `occurrences` agrupa todas las líneas de un mismo problema y la persistencia se mide por ellas. Decisión `docs/decisiones/20261210-excepciones-en-juicio-y-ocurrencias.md`; pruebas `tests/test_excepciones_ocurrencias.py`.
- **Estado del auditor (P13).** `scan` y `simulate --scan` exigen que dlc.audit esté limpio y su commit en una rama remota. Decisión `docs/decisiones/20261210-estado-del-auditor.md`; pruebas `tests/test_estado_auditor.py`.
- **Rama de auditoría obligatoria (P15).** Si `publish --push` no puede escribir, se detiene con error y pide permiso de escritura. `AGENTS.md` 1.11: la frase de la regla 11 sobre la entrega sin rama queda anotada como reemplazada. Decisión `docs/decisiones/20261210-rama-de-auditoria-obligatoria.md`; pruebas en `tests/test_validacion_estructura.py`.
- **Conversación nueva y una rama en ciclo (P9, P11, P12).** Perfil `default` 1.8.0: `handoff` `NUEVA` para ambos roles, y `approval.always_block` y `approval.no_limitation_rules` explícitos. `fetch` avisa si hay un ciclo abierto de otra rama (`gitops.open_cycles`). Decisión `docs/decisiones/20261210-conversacion-nueva-y-una-rama-en-ciclo.md`; pruebas `tests/test_operacion_ciclo.py`.
- **Sospechas graves sin verificar.** `informe.md` muestra al inicio los hallazgos `critical` o `high` `unverified` ("Sospechas graves sin verificar: decide el usuario"); las skills los mencionan primero.
- Plantilla del integrador: el integrador ya no escribe `approved_by`/`approved_at`; propone con `proposal` y el usuario decide con `decide`. Las tablas indican "Bloquea" con su motivo y las ocurrencias de cada hallazgo.
- Skills `audit-repo` y `reaudit`, `references/evaluacion-juicio.md`, `docs/protocolo.md` y `docs/contrato-salida.md` actualizados con el flujo anterior.

- **P12 con bloqueo duro.** `fetch` termina con error si otra rama del mismo repositorio tiene un ciclo abierto; solo continúa con `--allow-open-cycle` (tras confirmación explícita del usuario). Avisa sin bloquear de las ramas `audit/*` de ciclos abandonados de la misma rama; `--run-id` identifica la cadena del ciclo en curso en la reauditoría. Pruebas en `tests/test_operacion_ciclo.py`.
- Cierre con limitaciones: ya no se exigen cero hallazgos nuevos. Decisión `docs/decisiones/20261210-cierre-con-limitaciones-sin-cero-nuevos.md`.
- `AGENTS.md` 1.12: el punto 8 de "Code Review Rules" aclara que P0 a P3 son prioridades de comentarios de revisión de PR, sin relación con la severidad de los hallazgos.
- Prueba de extremo a extremo automática del ciclo (`tests/test_e2e_ciclo.py`, Bloque 4).
- **Decisiones por ocurrencias (caso e).** `decide` guarda la evidencia y todas las ocurrencias aprobadas. La decisión cubre otro extracto de la misma regla y archivo si sus líneas estaban aprobadas. Si coincide solo por regla y ruta, `validate` avisa `posible decisión no aplicada` y `decide --extiende` la extiende en la misma ronda. Decisión `docs/decisiones/20261210-decision-por-huella-y-extracto-distinto.md`; pruebas `tests/test_memoria_ciclo.py` y `tests/test_e2e_ciclo.py`.
- **`cleanup --abandoned`.** Borra ramas `audit/*` de ciclos abandonados de la misma rama, con simulación, verificación de contenido y la lista confirmada por el usuario (`--ramas`). `AGENTS.md` 1.13 anota la regla 2 como modificada. Decisión `docs/decisiones/20261210-limpieza-de-ciclos-abandonados.md`; pruebas en `tests/test_operacion_ciclo.py`.
- **Salvaguarda de hallazgos graves.** `decide` (y `--extiende`) de tipo falso positivo sobre un hallazgo de `approval.always_block` exige `--confirmo-grave`; sin esa marca en `decisiones.json`, el falso positivo no silencia el hallazgo. El informe los lista al inicio ("Hallazgos graves marcados como falso positivo por el usuario"). Decisión `docs/decisiones/20261210-memoria-del-ciclo-y-aprobaciones.md`, punto 10; pruebas `ConfirmacionGraveTests`.
- **Conteo de observaciones.** El informe separa bloqueantes, observaciones pendientes, resueltas por decisión, heredadas e informativas. "Hay N observación(es)" solo cuenta las pendientes. Pruebas en `tests/test_operacion_ciclo.py` y `tests/test_e2e_ciclo.py`.

### Corregido

- `purge <repo>` no eliminaba la salida de `simulate` (`simulations/<rama>-sobre-<base>.json`). Ahora `simulate` la escribe en `simulations/<repo>/` y `purge` la elimina. Lo detectó la prueba de extremo a extremo.

### Retirado

- `render --sin-rama`, la regeneración del prompt en `publish` y `push_error` en la salida de `publish` (añadidos en este mismo ciclo de cambios, ver "Añadido"): sustituidos por la rama obligatoria (P15).
- Error de `cross_check` por aprobación posterior al inicio de la ronda: las aprobaciones ya no vienen del cierre.

### Cambiado

- Los prompts que el usuario pega son inmutables (`AGENTS.md` regla 10, v1.10): sin marcadores ni datos por completar. Decisión `docs/decisiones/20261204-prompts-inmutables.md`.
- Nuevo comando `revision`: genera el prompt de auditoría completa desde un baseline, con todos sus hallazgos. Falla si falta la URL o la rama. Plantilla `templates/prompt-revision.md.tmpl`; pruebas en `tests/test_roles_prompts.py`.
- El prompt del integrador (`templates/prompt-integrador.md.tmpl`) ya no contiene instrucciones de auditor. La sección "Prompt de cierre para el auditor" solo trae datos y el JSON prellenado; el paso 6 pide al integrador generarlo. Decisión `docs/decisiones/20261204-prompt-cierre-sin-rol-auditor.md`; prueba `tests/test_roles_prompts.py`.

### Añadido

- Decisión `docs/decisiones/20261202-stb-003-aceptado-como-limite.md`: STB-003 se mantiene en `low`, inferencial, sin bloqueo ni análisis de flujo; se reevalúa tras la auditoría real pendiente.
- `TRN-011` 1.1.0: la lista de lenguajes pasa del código al catálogo (`params.languages`), actualizable sin tocar `scan.py`. Campo `params` documentado en `docs/contrato-salida.md`; condiciones y tabla de lenguajes en el `README.md`, con prueba de coincidencia.
- `render --sin-rama`: variante del prompt del integrador que remite a `informe.md` entregado como archivo cuando la rama de auditoría no se publicó. `publish --push` la genera automáticamente si el push falla. Skills `audit-repo` y `reaudit` (baseline desde el directorio temporal) y `docs/protocolo.md`.
- `scan` se detiene sin hallazgos si la carpeta no es git, hay cambios sin commit, no hay remoto o el commit no está en una rama remota (regla 12 de `AGENTS.md`). Decisión `docs/decisiones/20261204-solo-lo-subido-al-remoto.md`; pruebas `test_scan_remoto`; condiciones en el `README.md`.
- Regla `TRN-011` (determinista, `low`): lenguaje de programación usado que ni el README de la raíz ni un manifiesto declaran. Certeza `verified` sin README e `inferential` con README que no lo nombra. Detector `trn_languages`, pruebas `test_lenguaje_no_declarado`, decisión `docs/decisiones/20261204-lenguaje-no-declarado.md`. El README declara 48 reglas; el demo espera 23; C5 de `docs/criterios.md`: 35 de 48 contrastadas.
- Simulación de integración: cada hallazgo indica su `origen` (`rama` o `base`). El informe separa los hallazgos de la rama de los heredados de la base.
- `simulate --scan`: audita el árbol combinado `main + rama` y genera el run de la rama (la revisión registrada es la de la rama). Una rama atrasada produce un run informativo que `publish` rechaza. Pruebas `test_integracion_arbol`.
- Comando `simulate`: integra una rama en otra en un directorio temporal, detecta ramas atrasadas y conflictos, y nunca escribe en el origen. Decisión `docs/decisiones/20261203-exclusion-mutua-y-simulacion.md`.
- `closure` comprueba que la rama del integrador sigue en la punta declarada (exclusión mutua) y rechaza cierres que declaren una rama de auditoría.
- Regla 12 de `AGENTS.md` (exclusión mutua) y excepción autorizada a la regla 2 (el integrador trabaja sobre la rama auditada).
- Reglas `TRN-010` (enlace roto en documentación Markdown, determinista), `SKL-017` (AGENTS.md ausente o CLAUDE.md sin referencia a él, determinista) y `PYT-008` (módulo que mezcla responsabilidades, juicio). Decisión `docs/decisiones/20261203-validacion-estructural-checklist-y-entrega-md.md`.
- Sección "Checklist para el integrador" en `informe.md`: una casilla por hallazgo.
- `publish --push` sin permiso de escritura no falla: devuelve `push_error` y el informe se entrega en `.md`.
- `STB-007` (juicio, `high`): confirmación por juicio de un control stub. Los candidatos deterministas siguen en `low`. Las señales STB excluyen rutas de prueba (patrón común `TEST_PATH_RE`). Corrige falsos positivos: métodos abstractos y de `Protocol`, validadores que lanzan excepciones y llamadas resueltas entre módulos. Decisión `docs/decisiones/20261202-confirmacion-juicio-stb-y-rutas-de-prueba.md`.
- Reglas `STB-001` a `STB-006` (versión 1.0.0, `rules/transversal.json`) para controles de validación o autorización stub. `STB-001` a `STB-004` son deterministas con severidad `low` y certeza inferencial: no bloquean. `STB-005` y `STB-006` son de juicio. Detectores `stb_*` en `scan`, pruebas en `tests/test_stub_controls.py`. El paso de `low` a `high` tras la confirmación del juicio aún no está implementado.
- Diseño aceptado de la detección de controles stub (`docs/decisiones/20261202-deteccion-controles-stub-aceptada.md`): STB-005 y STB-006 solo como juicio, reglas en `rules/transversal.json`, una lista de nombres común. Sin implementar.
- Política de bloqueo de las señales de control stub (opción b, `docs/decisiones/20261202-politica-bloqueo-senales-stub.md`): las señales sin confirmar quedan en `low`; `high` o `medium` solo con confirmación del juicio. Sin cambios en el código.
- Revisión 2 de la propuesta de controles stub: corrige que un hallazgo `inferential` sí bloquea la aprobación según `is_blocking`, precisa las señales S4 y S5 y añade criterios de aceptación. Sigue sin reglas nuevas.
- `closure`: la fecha de aprobación de una limitación pasa a fecha y hora UTC (`AAAA-MM-DDThh:mm:ssZ`). Se compara con `started_at` de la ronda que evalúa el cierre, sin importar en qué ronda se originó el hallazgo ni en cuál se aprobó. Una fecha sin hora se rechaza. Decisión `docs/decisiones/20261202-fecha-aprobacion-limitacion.md`. Pruebas en `tests/test_limitaciones.py`.
- Propuesta de detección de controles stub (`docs/decisiones/20261202-deteccion-controles-stub.md`, estado `propuesta`): señales deterministas candidatas y reglas `STB-*` candidatas con su método. No añade reglas.
- `max_rondas` aplicado por código (decisión `docs/decisiones/20261202-aviso-max-rondas-por-codigo.md`): `profiles/default.json` 1.6.0 declara `max_rondas` = 3. `render` y `closure --new-run` emiten `AVISO` cuando la ronda supera el máximo, sin bloquear. Pruebas en `tests/test_max_rondas.py`.
- `docs/protocolo.md`: sección "Límite de rondas" con el parámetro `max_rondas` (valor 3, decisión `docs/decisiones/20261201-maximo-de-rondas.md`) y los criterios de cierre cuando se aceptan limitaciones; referenciada desde `docs/alcance.md`.
- `docs/cobertura.md`: tabla de las 58 reglas con dominio, detector o método y pruebas que las cubren. `tests/test_cobertura.py` verifica que cada regla de `rules/*.json` aparece en la tabla con su dominio y método correctos, que las pruebas citadas existen, que las reglas de juicio quedan `pending` y cubre el detector de `SQL-011`, que no tenía prueba.
- Límite entre limitación e incumplimiento (decisión `docs/decisiones/20261201-limite-limitacion-incumplimiento.md`, sección en `docs/protocolo.md`): `closure` rechaza un `fixed` con `control_state` `stub` o `absent`, y una `limitation` que no sea de funcionalidad, sin `approved_by` o sin `approved_at`; `cross_check` rechaza una aprobación no anterior al inicio de la ronda. Pruebas en `tests/test_limitaciones.py`.
- Dominios JavaScript, TypeScript, Node.js y frameworks de front-end (decisión `docs/decisiones/20261201-dominios-javascript-node-frontend.md`):
  - `rules/javascript.json` (`JSS-001` a `JSS-006`), `rules/node.json` (`NOD-001` a `NOD-003`) y `rules/frontend.json` (`REA-001`, `REA-002`, `VUE-001`, `NG-001`, `NXT-001`): 14 reglas, 9 deterministas y 5 de juicio.
  - `scan`: detectores `js_*`, `node_cors`, `react_dangerous_html`, `vue_v_html` y `angular_bypass`; dominios de framework a partir de las dependencias de cada `package.json`.
  - `docs/cumplimiento/javascript.md`: fuentes oficiales consultadas el 2026-12-01 (OWASP, Node.js, npm, MDN, React, Vue, Angular, Next.js) con citas literales. Lo no verificado se marca **[No verificado]**.
  - Perfil `default` 1.5.0 con los tres catálogos y convenciones de prompt para JavaScript. Pruebas en `tests/test_javascript.py`.
- Perfil `default` 1.4.0: excepciones aceptadas `EXC-002` (SKL-015, 31 rutas exactas de uso solo en Claude Code) y `EXC-003` (SQL-004, un script ya ejecutado), ambas por rutas exactas. Prueba `ProfileExceptionsTests` sobre la forma de las excepciones del perfil.
- Perfil `default` 1.3.0: clave `accepted_exceptions` para declarar excepciones aceptadas por el usuario (regla, objetivo, globs, motivo, aprobador y vigencia). `scan` no informa esos hallazgos en rondas futuras y los declara en `limitations` y `coverage.accepted_exceptions`. Primera excepción: `EXC-001` (archivos zip de más de 1 MB, regla `TRN-007`, acotada por rutas de fixtures y upstreams vendorizados).

### Cambiado

- Referencias personales sustituidas por "responsable del proyecto" en `docs/decisiones/` y en `tests/test_limitaciones.py`. Las decisiones no se borran: solo cambia la atribución.
- `docs/decisiones/20261019-bootstrap-main.md`: se retira el nombre del repositorio de origen y se usa una descripción genérica.
- `README.md`: la plantilla `templates/prompt-cambio.md.tmpl` se describe como "cambio" (antes "detalle"); la sección Estructura incluye `requisitos.py` y `docs/cobertura.md`.
- `AGENTS.md`: nueva sección "Code Review Rules" con los criterios de revisión de pull requests.
- Decisión `20261202-deteccion-controles-stub.md`: estado `reemplazada por 20261202-deteccion-controles-stub-aceptada.md` (archivo e índice).
- Integración de la línea `claude/auditorias-js-frontend-backend` (JavaScript, reglas STB, `max_rondas`, limitaciones, cobertura) con la línea de `main` (validación estructural, exclusión mutua, `origen`, TRN-011). Catálogo de 69 reglas; C5 de `docs/criterios.md`: 46 de 69 contrastadas; filas de cobertura para `TRN-010`, `TRN-011`, `SKL-017` y `PYT-008`; el índice de decisiones ya no dice "sin implementar" en las decisiones STB. Secciones de `[Unreleased]` unificadas sin cambiar su contenido.
- Decisión `20261203-exclusion-mutua-y-simulacion.md`: las consecuencias reflejan que la clasificación por `origen` está implementada y anotan el paso de TRN-010, SKL-017 y PYT-008 a `low` (1.1.0).
- `docs/protocolo.md`: el auditor puede sugerir una copia o un fork de una rama con observaciones que deba conservarse; el usuario decide y el auditor nunca borra ramas por su cuenta.
- Entrega por defecto: la auditoría entrega solo el informe; el prompt del integrador se entrega cuando el usuario lo pide (`AGENTS.md` 1.9, `docs/protocolo.md`, `README.md`, skills `audit-repo` y `reaudit`, indicación del prompt de cierre). `render` lo sigue generando. Las skills ya no nombran una herramienta propietaria para enviar archivos.
- Alineación de decisiones (2026-12-04): el integrador trabaja sobre la rama auditada salvo que el usuario indique otra (`docs/protocolo.md`, plantilla del prompt del integrador, `AGENTS.md` regla 2); el ciclo se repite cuando el usuario lo decide; el criterio C2 refleja que el auditor no necesita credenciales para auditar; los riesgos del protocolo describen la entrega en `.md`; `simulate` con rama atrasada no genera ningún run (documentado).
- `informe.md`: cada hallazgo incluye el criterio de aceptación de su regla, para que el informe baste aunque la rama de auditoría no se publique.
- TRN-010, SKL-017 y PYT-008 pasan a severidad `low` (versión 1.1.0): son observaciones no bloqueantes hasta validarlas contra repositorios reales.
- Alcance: validación estructural, de estándares y de seguridad estática. El auditor no evalúa funcionamiento (regla 11 de `AGENTS.md`, versión 1.7).
- La plantilla del integrador explica cómo se marca el checklist en el cierre.
- El demo y las pruebas de skills incluyen `AGENTS.md` donde aplica; el README declara 47 reglas.
- `JSS-003` pasa a severidad `low` y versión 1.1.0 (reduce el ruido de los rangos de versión habituales en npm). Los hallazgos nuevos llevan `rule_version` 1.1.0. Casos positivos y negativos adicionales para los detectores `js_*`, `node_cors`, `react_dangerous_html`, `vue_v_html` y `angular_bypass` en `tests/test_javascript.py`.
- Skills: las reglas de juicio se evalúan mediante el subagente independiente `dlc-auditor` cuando la plataforma lo ofrece, y quien prepara el cierre no evalúa sus propios juicios (`skills/audit-repo/references/evaluacion-juicio.md`, `audit-repo` y `reaudit`). Copias regeneradas con `skills sync`.
- El prompt de cierre muestra la forma `{"path": ..., "reason": ...}` de `out_of_scope_changes` y la añade a las reglas del cierre.
- `docs/contrato-salida.md`: documenta `file_size`, `size_bytes` y la forma de `out_of_scope_changes[]`.
- Decisión `docs/decisiones/20261127-evidencia-file-size-y-forma-out-of-scope.md`.

### Eliminado

- Perfil `default` 1.7.0: se retiran las excepciones `EXC-001`, `EXC-002` y `EXC-003`. Apuntaban a rutas que no existen en este repositorio. La decisión `20261126-excepciones-aceptadas-en-el-perfil.md` se anota; el mecanismo sigue vigente.

### Corregido

- `purge --all` solo borra sus subcarpetas (`runs`, `clones`, `demo`, `simulations`, `packages`) y se niega si el directorio de trabajo es la raíz, el directorio personal, un ancestro de ellos o el propio repositorio (`purge_root_is_safe`).
- `publish` valida `run_id` con `RUN_ID_RE` antes de usarlo en rutas; un identificador no válido se rechaza sin llamar a git.
- Señales `STB` (decisión `docs/decisiones/20261202-correccion-ids-y-nombres-stb.md`): las funciones de control idénticas en un archivo se agrupan en un hallazgo (antes producían ids duplicados que `validate` rechazaba); el prefijo de nombre respeta el límite de palabra (`author` o `checkpoint` ya no cuentan); `while True` ya no se marca como condición constante. `STB-001` a `STB-004` pasan a 1.0.1. Pruebas en `tests/test_stub_controls.py`.
- Comparación entre rondas (decisión `docs/decisiones/20261201-vinculo-de-hallazgos-entre-rondas.md`): `render._delta` y `closure.cross_check` vinculaban por `id`, que depende del texto citado, y un mismo hallazgo con otra cita aparecía como nuevo y como resuelto. Ahora se vinculan por id y, si no coincide, por regla, tipo de evidencia y ruta (`common.match_findings`). Un `partial` del cierre se muestra como persistente. `cross_check` acepta el baseline (opcional) y `closure-check.json` incluye `statuses`. Pruebas en `tests/test_comparacion.py`.
- `TRN-006` (pruebas y CI) no se aplicaba a repositorios JavaScript, así que un proyecto sin pruebas no recibía el hallazgo. Ahora aplica también a `javascript` (versión 1.1.0) y reconoce pruebas `*.test.js`, `*.spec.ts` y `__tests__/`. Pruebas en `tests/test_javascript.py`.
- `scan`: `mask_sql` vaciaba las cadenas con espacios, de modo que una cadena al inicio o al final de línea producía falsos positivos de `SQL-001` (sangría con espacios) y `SQL-003` (coma al final). Ahora el contenido de las cadenas se sustituye por guiones bajos y se conservan sus comillas, para que una cadena pegada a una palabra (`immediate'...'`) no funda ambos tokens ni oculte la detección de `SQL-006`. Prueba `MaskedLiteralsTests`.
- TRN-007: el detector `large_files` emitía evidencia `absence` sobre un archivo existente y el validador la rechazaba. Ahora emite el tipo `file_size` (`path`, `size_bytes`, `note`), que `validate` comprueba contra el tamaño real. Los ids de TRN-007 cambian respecto a versiones anteriores. La regla conserva su versión (solo cambia el formato de evidencia).
- `closure`: acepta `file` como alias de `path` en `out_of_scope_changes` (aviso informativo) y avisa, sin fallar, de entradas mal formadas o sin `reason`. Se acabaron los avisos falsos de deriva.

## [0.8.2] - 2026-11-26

Cierra las observaciones de la re-auditoría de integridad del commit `6f542dd` (veredicto `ÍNTEGRO CON OBSERVACIONES`; 12 correcciones resueltas, sin regresiones).

### Corregido

- `docs/contrato-salida.md`: `purge` también elimina `demo/<repo>/` (AUD-13).
- `tests/test_integrity.py`: el detector de imports sin usar ya no acepta como usado un nombre que solo aparece entre comillas en el archivo (AUD-14). La parte del hallazgo que decía que no contaba el uso como atributo no era cierta: `ast.walk` ya visita el nombre dentro de `os.getcwd()`.
- `CHANGELOG.md`: la cifra de 0.8.1 distingue los 11 hallazgos del candidato condicional (AUD-15).

### Añadido

- `tests/test_integrity.py`: los IDs de requisitos (`S-`, `A-`, `O-`, `G-`) citados en documentos vigentes deben existir en `docs/cumplimiento/`.


## [0.8.1] - 2026-11-26

Corrige los hallazgos de la auto-auditoría de integridad del commit `3db7ab0` (11 hallazgos más 1 candidato condicional: 12 puntos, todos confirmados).

### Corregido

- `README.md`: el banner de estado ya no dice que Codex, ChatGPT y Antigravity son "obligatorias en v1" (AUD-01) y la sección Estructura lista todo el árbol, incluidos `CHANGELOG.md`, `.gitignore`, `docs/cumplimiento/`, `docs/decisiones/` y todos los subcomandos de la CLI (AUD-09).
- `docs/alcance.md`: dos estados desactualizados sobre las ramas de octubre; la etiqueta de archivo no se pudo crear y la recuperación es `refs/pull/1/head` (AUD-02). C4 y C8 pasan a la Fase 2 del roadmap y las demás brechas a los pendientes (AUD-04); la alternativa de entregar el detalle en el prompt consta como pendiente (AUD-05).
- `docs/decisiones/`: las tres decisiones "Reemplazada" nombran su reemplazo en el campo `Estado` y en el índice (AUD-03).
- `docs/multiplataforma.md`: el diagrama ya no cita `reaudit/references/`, que no existe (AUD-06), y el enlace a las citas apunta a los archivos que las contienen (AUD-10).
- `docs/cumplimiento/anthropic.md`: una línea en blanco partía la tabla de fuentes (AUD-11).
- `docs/metodologia.md`: el diagrama ya no sugiere una carpeta `work/` del repositorio (AUD-12).
- Cinco imports sin usar en `dlc_audit/closure.py` y tres archivos de pruebas (AUD-07) y un docstring con el término retirado "archivado" (AUD-08).

### Añadido

- `tests/test_integrity.py`: convierte las comprobaciones mecánicas de la auditoría en pruebas permanentes (enlaces, rutas citadas, comandos documentados, estructura del README, tablas, imports sin usar, versión y changelog, IDs de reglas, documentos huérfanos y archivos basura).
- `tests/test_docs.py`: el campo `Estado` de una decisión reemplazada debe nombrar su reemplazo.


## [0.8.0] - 2026-11-26

### Añadido

- Comando `demo`: genera un repositorio ficticio con 21 defectos conocidos y sin secretos (para que GitHub no bloquee su publicación) con el que probar el ciclo completo.
- `docs/prueba-extremo-a-extremo.md`: guion de la prueba de nivel L2 en Claude Code, con 14 comprobaciones de aceptación, fallos esperables, qué reportar y limpieza.
- `docs/decisiones/20261126-cierre-de-ramas-de-octubre.md`: cierre del PR #1 y destino de las ramas antiguas.
- `tests/test_demo.py`: el demo produce exactamente las reglas esperadas, no contiene secretos y es corregible por completo hasta `APROBADO`.

### Cambiado

- `purge <repo>` también elimina la carpeta del demo en el directorio de trabajo.
- El PR #1 (rama de octubre) se cierra sin fusionar tras el portado selectivo.


## [0.7.0] - 2026-11-26

### Añadido

- Reglas nuevas: `SKL-013` (nombre con palabra o valor reservado), `SKL-014` (etiquetas tipo XML en `name` o `description`), `SKL-015` (frontmatter fuera de la especificación abierta), `SKL-016` (`bypassPermissions` en ajustes de proyecto), `TRN-008` (contradicciones, criterio C7) y `TRN-009` (datos personales, criterio C9). El catálogo pasa de 38 a 44 reglas.
- Campo `requirements` en las reglas: enlaza cada regla con los requisitos de `docs/cumplimiento/` que la respaldan.
- Sección "Cumplimiento de requisitos oficiales" en el informe, con `CUMPLE`, `NO_CUMPLE`, `NO_APLICA` o `NO_VERIFICADO` por requisito (criterio C10).
- `docs/cumplimiento/anthropic.md`: requisitos A-14 a A-24 (subagentes, permisos, ajustes y hooks de Claude Code) con citas literales.
- `tests/test_rules_catalog.py`: trazabilidad regla a requisito, detectores nuevos y estados de la matriz.

### Cambiado

- Reglas versionadas a 1.1.0 y contrastadas con su fuente: `SKL-001` a `SKL-004`, `SKL-006` a `SKL-009`. Las reglas sin contrastar pasan de 21 a 13.
- `SKL-008` solo marca los permisos `Bash` y `Bash(*)` (A-17). Ya no marca `bypassPermissions` ni `Bash(*:*)`.
- `render_report` y `render_integrator_prompt` crean la carpeta de salida si no existe.

### Corregido

- `SKL-008` marcaba `defaultMode: bypassPermissions` en ajustes de proyecto como riesgo alto, pero Claude Code no aplica ese modo desde ajustes de proyecto o locales (A-20). Ahora es un hallazgo menor aparte (`SKL-016`).


## [0.6.0] - 2026-11-26

### Añadido

- `docs/cumplimiento/`: requisitos oficiales de Agent Skills, Anthropic, OpenAI (Codex y ChatGPT) y Google (Antigravity), releídos el 2026-11-26 con **citas literales**, URL, estado y la forma en que se leyó cada página.
- `docs/decisiones/`: registro de decisiones con índice. Se portan 9 de las 10 decisiones de la rama de octubre, con su estado actual y el motivo, y se añaden las decisiones de hoy (sin informes en este repositorio; protocolo auditor-integrador).
- `docs/criterios.md`: trazabilidad de los criterios C1 a C12 y la taxonomía de octubre hacia el diseño actual, con sus brechas.
- `AGENTS.md` v1.5: reglas para requisitos oficiales y decisiones.

### Corregido

- `docs/multiplataforma.md`: el plugin de Codex ya no se declara "innecesario" (la documentación recomienda carpetas directas y presenta el plugin como distribución), y se añade la razón fuerte para limitar el frontmatter a `name` y `description`: la subida a claude.ai y a la API falla con campos fuera de su lista.


## [0.5.0] - 2026-11-26

### Añadido

- Fuente única de skills en `skills/` (`audit-repo`, `reaudit`) con el procedimiento de evaluación en `skills/audit-repo/references/evaluacion-juicio.md`.
- Comando `skills` (`check`, `sync`, `package`): valida la portabilidad (frontmatter solo con `name` y `description`, nombres sin "claude" ni "anthropic", descripciones de hasta 1.024 caracteres sin etiquetas XML, sin herramientas propietarias, enlaces válidos), verifica y regenera las copias de `.claude/skills/` y `.agents/skills/`, y empaqueta un `.zip` para ChatGPT en el directorio temporal.
- `tests/test_skills.py`: falla si una copia se edita a mano o se desincroniza, o si el propio repositorio incumple reglas de skills.
- `.agents/` pertenece al dominio `skills-agentes` en el escaneo.
- `docs/multiplataforma.md`: definición del soporte multiplataforma (bloque 1) con matriz verificada el 2026-11-26, requisitos del host, reglas de portabilidad y plan por bloques.
- `docs/decisiones/20261126-multiplataforma-alcance-y-modo.md`: primer registro de decisión.

### Cambiado

- Las skills son portables: sin `argument-hint`, `$ARGUMENTS` ni `AskUserQuestion`; exigen shell, Python 3.11+ y git, y detienen el flujo si la plataforma no puede ejecutar comandos.
- `.claude/agents/dlc-auditor.md` pasa a ser un atajo delgado que apunta a la referencia compartida.
- `AGENTS.md` v1.4: reglas de edición y portabilidad de las skills.

### Corregido

- La descripción de `audit-repo` contenía `<run_id>` y `<enlace>`, que cuentan como etiquetas XML (prohibidas por Anthropic en `description`).
- `AGENTS.md`: regla 2 ya no dice que `cleanup` archiva registros.

### Pendiente

- Bloques 3 a 5 de `docs/multiplataforma.md`: portado desde la rama de octubre, catálogo de reglas y cierre de ramas.

## [0.4.0] - 2026-11-26

### Cambiado (incompatible)

- **Este repositorio ya no guarda informes de auditoría, bajo ningún concepto.** Los archivos de trabajo (`hallazgos.json`, informes, prompts, cierres, clones) van al directorio temporal del sistema (`DLC_AUDIT_WORKDIR` para cambiarlo); el código rechaza cualquier ruta dentro de este repositorio (`PolicyError`).
- `cleanup` ya no archiva los registros antes de borrar las ramas `audit/*` ni escribe `ciclo-*.json`.
- `merge-prompt` ya no depende de un archivo de ciclo: las instrucciones de limpieza del integrador no requieren estado.
- `fetch` clona por defecto en el directorio temporal.

### Añadido

- `purge`: elimina los archivos de trabajo de un repositorio auditado; último paso de cada ciclo.
- `workdir`: muestra el directorio de trabajo.
- `tests/test_no_reports.py`: falla si hay archivos con aspecto de informe versionados, si un JSON versionado es un run de auditoría o si un ciclo completo deja archivos dentro del repositorio.

### Eliminado

- `audits/` (carpeta de informes) y su `.gitkeep`.

## [0.3.1] - 2026-11-26

### Corregido

- `TRN-001`: si una línea contenía varias credenciales, solo se redactaba la primera y las demás llegaban al informe. Ahora se redactan todas y hay una evidencia por línea.
- `publish`: ya no publica archivos sueltos de la carpeta del run; solo `hallazgos.json`, `informe.md`, `prompt-integrador.md` y `prompts/*.md`.
- `fetch`: rechaza reutilizar `work/<nombre>` si el origen es otro repositorio con el mismo nombre.
- Datos no confiables hacia git: `ref`, SHAs del cierre del integrador y `baseline_run_id` leídos de ramas remotas se validan antes de usarse (evita inyección de opciones).
- Pruebas de endurecimiento (`tests/test_hardening.py`).

## [0.3.0] - 2026-11-26

### Añadido

- Cierre del ciclo: `cleanup` archiva los registros y elimina del remoto las ramas `audit/*` del ciclo aprobado (cadena por `baseline_run_id`), con simulación por defecto, dictamen `APROBADO` obligatorio y rechazo de ramas que contengan algo distinto de `.audit/<run_id>/`.
- `merge-prompt`: prompt autosuficiente para que el integrador integre la rama aprobada; se detiene si la rama tiene commits no auditados o si la rama principal avanzó; estrategia configurable (`merge` del perfil).
- Las skills preguntan al usuario si genera el prompt de merge; no lo generan sin respuesta afirmativa.
- Pruebas del cierre de ciclo (archivado, borrado acotado, rama manipulada, rama ajena, dictamen no aprobado).

### Cambiado

- `run_id` incluye segundos y, desde la ronda 2, el número de ronda (`...-r2-...`): evita colisiones entre rondas consecutivas.
- Regla inviolable 1 de `AGENTS.md`: únicas escrituras remotas permitidas = crear y, al cerrar el ciclo, borrar ramas `audit/<run_id>`.
- Perfil `default` v1.2.0 (`merge`).

## [0.2.0] - 2026-11-26

### Añadido

- Protocolo auditor-integrador en rondas de dos mensajes (`docs/protocolo.md`).
- `fetch`: clona por enlace con hooks de git desactivados y fija la revisión auditada.
- `publish`: crea la rama `audit/<run_id>` con archivos bajo `.audit/<run_id>/`; guardián que aborta si el diff toca otra ruta; sin force push; anonimiza la ruta local.
- `closure`: verifica el cierre del integrador contra el repositorio (commits, archivos, deriva, declaraciones contradichas).
- `prompt-integrador.md`: prompt único autosuficiente con plantilla de cierre prellenada e indicación `CONVERSACIÓN: MISMA|NUEVA`.
- Dictamen (`APROBADO`, `APROBADO CON OBSERVACIONES`, `NO APROBADO`) configurable en `approval` del perfil.
- Campos `round`, `baseline_run_id`, `target.url` y `target.ref` en el run.
- Pruebas del protocolo completo en dos rondas con un remoto git local.

### Cambiado

- Skills `audit-repo` (entrada por URL, publica la rama) y `reaudit` (parte del cierre del integrador).
- Regla inviolable 1 de `AGENTS.md`: el auditor no modifica el código; su única escritura es la rama de auditoría. Reemplaza "solo lectura estricta".
- Los prompts de detalle ya no se pegan uno a uno: el integrador los lee de la rama del auditor.
- Perfil `default` v1.1.0 (`approval`, `handoff`, exclusión de `.audit/`).

## [0.1.0] - 2026-11-26

### Añadido

- Núcleo `dlc_audit` (solo biblioteca estándar): `scan`, `validate`, `render`.
- Catálogos versionados con vigencia: transversal (7), skills y agentes (12), SQL/PL-SQL (12), Python (7).
- Perfil `default` con severidades y convenciones por dominio para los prompts de cambio.
- Validación de evidencia contra el archivo real, huella estable de hallazgos y control de reglas pendientes.
- Informe `.md` con comparación contra baseline y prompts de cambio agrupados por hallazgo.
- Subagente `dlc-auditor` y skills `audit-repo` y `reaudit`.
- Documentación: alcance, contrato de salida, metodología y `AGENTS.md`.
- Pruebas de extremo a extremo con `unittest`.
