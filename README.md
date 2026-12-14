# dlc.audit

Auditor **externo e independiente** para un flujo de dos roles:

- **Integrador:** el agente que construye, modifica y corrige repositorios.
- **Auditor (este repositorio):** valida lo que hizo el integrador, sin ser juez y parte.

Recibe el **enlace** de un repositorio, lo audita, publica una rama `audit/<run_id>` con las observaciones y te entrega el informe. Si lo pides, también te entrega el prompt para el integrador. Cuando el integrador termina, te entrega un prompt de cierre que pegas aquí, y el auditor verifica y vuelve a auditar. Cada ronda son **dos pegados**.

```
Tú -> [enlace] -> AUDITOR -> prompt A -> Tú -> INTEGRADOR -> prompt B (cierre) -> Tú -> AUDITOR -> dictamen
```

Detalle y garantías: [docs/protocolo.md](docs/protocolo.md).

> **Estado:** v1 incompleta. El núcleo y el protocolo funcionan con Claude Code, pero la prueba de punta a punta en esa plataforma está pendiente del usuario. Codex, ChatGPT y Antigravity son instalables; su ejecución es **[No verificado]** hasta que alguien la pruebe. Ver [docs/alcance.md](docs/alcance.md).

## Modo local (repositorio en tu equipo)

Para auditar un repositorio que está en su equipo, indique la **ruta** (no una URL). El modo se deriva de la carpeta: `fetch <ruta> --ref <rama>` abre el ciclo sin clonar, `scan <ruta> --ref <rama> --base <rama-base>` audita el commit de la rama y `closure`, `cleanup` y `purge --ciclo` cierran el ciclo. No hay `publish` ni `push` en modo local, y dlc.audit no escribe nada en su repositorio. Detalle y pasos de prueba manual en `docs/protocolo.md` y `docs/prueba-extremo-a-extremo.md`.

## Cambio incompatible: `DLC_AUDIT_WORKDIR` y la carpeta de trabajo

Desde el commit 8 de la rama del modo local:

| | Antes | Ahora |
|---|---|---|
| Valor por defecto (todos los modos) | Carpeta temporal del sistema: `<temporal>/dlc-audit` | Carpeta persistente por sistema operativo: Windows `%LOCALAPPDATA%\dlc-audit`; macOS `~/Library/Application Support/dlc-audit`; Linux `$XDG_STATE_HOME/dlc-audit` o `~/.local/state/dlc-audit` |
| `DLC_AUDIT_WORKDIR` | Carpeta de trabajo (clones, runs, paquetes…) | Carpeta **base**. El trabajo va en `<base>/trabajo/` y la memoria de los ciclos locales en `<base>/ciclos/` |

Quien fijaba `DLC_AUDIT_WORKDIR` para apuntar a una carpeta de trabajo debe apuntarla ahora a la base; las subcarpetas (`runs`, `clones`, `demo`, `simulations`, `packages`, `integracion`, `exportaciones`) se crean dentro de `trabajo/`. `purge` valida también la base.

## Qué audita (Fase 1)

| Dominio | Ejemplos de reglas |
|---|---|
| Transversal | Secretos, README, CHANGELOG, `.gitignore`, pruebas y CI, valores fijos de entorno |
| Skills y agentes de Claude | Frontmatter, nombres, descripciones, herramientas del subagente, permisos, enlaces rotos |
| SQL, PL/SQL y APEX | Formato, SQL dinámico, `when others then null`, idempotencia, auditoría, parametrización |
| Python, FastAPI, Glue | Dependencias, excepciones, SQL interpolado, rutas S3 fijas, llamadas peligrosas |
| JavaScript y TypeScript | Ejecución dinámica, comandos del shell, dependencias sin bloqueo, `Math.random` en seguridad, secretos con prefijo público |
| Node.js (Express, NestJS) | Autenticación y autorización de rutas, validación de entrada, CORS con credenciales |
| React, Vue, Angular, Next.js | `dangerouslySetInnerHTML`, `v-html`, `bypassSecurityTrust*`, tokens en almacenamiento del navegador, rutas de servidor de Next.js |

El catálogo completo está en `rules/*.json` (69 reglas). Qué queda fuera: `docs/alcance.md`. Cobertura por regla y prueba: [docs/cobertura.md](docs/cobertura.md).

## Requisitos

- Python 3.11 o superior (python.org). Sin dependencias externas.
- Git en el `PATH`.
- Una plataforma de agentes con shell: Claude Code, Codex, Antigravity o ChatGPT con Skills. Ver [Plataformas](#plataformas).

## Condiciones para auditar

- **Solo se audita lo que está en el repositorio remoto** (por ejemplo, GitHub). El auditor no audita una máquina local. `scan` se detiene con error, sin generar hallazgos, si:
  - la carpeta no es un repositorio git;
  - hay cambios sin commit;
  - el repositorio no tiene remoto;
  - el commit actual no está en ninguna rama remota (falta el push).
- Lo normal es auditar con `fetch <url>`, que clona desde el remoto: así las cuatro condiciones se cumplen.
- La comprobación de "está en el remoto" usa las referencias remotas del clon, sin red. Tras un `fetch` están al día **[Inferencial]**: si alguien reescribe la rama remota después, la comprobación no lo detecta hasta el siguiente `fetch`.


### Regla TRN-011: lenguaje no declarado

El informe dice explícitamente cuándo el repositorio usa un lenguaje de programación que no declara.

- **Cómo se reconoce un lenguaje:** por la extensión de sus archivos.
- **Cuándo cuenta como declarado:** si existe en cualquier carpeta un manifiesto del lenguaje, o si el README de la raíz lo nombra (patrón `readme_pattern` del catálogo).
- **Severidad por defecto:** `low` (no bloquea). Se cambia en `profiles/default.json`, clave `severity_overrides`.
- **Certeza:** `verified` si no hay README en la raíz; `inferential` (**[Inferencial]**) si hay README pero no nombra el lenguaje, porque puede declararlo con otras palabras.
- **Evidencia:** la primera línea no vacía de un archivo del lenguaje (se omiten las que parecen credenciales) y, si no hay README, su ausencia.
- **Catálogo actualizable:** la lista vive en `rules/transversal.json`, regla `TRN-011`, campo `params.languages`. Para añadir o cambiar un lenguaje se edita ese JSON (`name`, `extensions`, `manifests`, `readme_pattern`, opcionales `case_sensitive` y `manifest_contains`), se sube la `version` de la regla y se actualiza esta tabla: una prueba falla si no coinciden. Un lenguaje que no figure en la lista no se evalúa.

| Lenguaje | Extensiones | Manifiestos que lo declaran |
|---|---|---|
| Python | `.py` | `pyproject.toml`, `setup.py`, `setup.cfg`, `requirements*.txt`, `Pipfile` |
| SQL / PL/SQL | `.fnc`, `.pck`, `.pkb`, `.pks`, `.plb`, `.pls`, `.prc`, `.sql`, `.trg`, `.vw` | ninguno (solo el README) |
| JavaScript | `.cjs`, `.js`, `.jsx`, `.mjs` | `package.json` |
| TypeScript | `.ts`, `.tsx` | `tsconfig.json`, `package.json` que contenga `"typescript"` |
| Java | `.java` | `pom.xml`, `build.gradle`, `build.gradle.kts` |
| Kotlin | `.kt`, `.kts` | `build.gradle.kts` |
| Go | `.go` | `go.mod` |
| Rust | `.rs` | `Cargo.toml` |
| C# | `.cs` | `*.csproj`, `*.sln` |
| Ruby | `.rb` | `Gemfile`, `*.gemspec` |
| PHP | `.php` | `composer.json` |
| Shell | `.bash`, `.sh`, `.zsh` | ninguno (solo el README) |
| PowerShell | `.ps1`, `.psm1` | ninguno (solo el README) |
| C++ | `.cc`, `.cpp`, `.cxx`, `.hh`, `.hpp` | `CMakeLists.txt` |
| C | `.c` | `CMakeLists.txt` |
| Swift | `.swift` | `Package.swift` |
| Scala | `.scala` | `build.sbt` |

## Plataformas

Las skills siguen el estándar abierto *Agent Skills*. Se abre la plataforma **dentro de un clon de este repositorio** y descubre las skills sola.

| Plataforma | Dónde las encuentra | Estado |
|---|---|---|
| Claude Code | `.claude/skills/` | Probable de punta a punta (L2) |
| Codex | `.agents/skills/` | Instalable (L1). Ejecución **[No verificado]** |
| Antigravity | `.agents/skills/` | Instalable (L1). Ejecución **[No verificado]** |
| ChatGPT | Subida del paquete `python -m dlc_audit skills package` | Instalable (L1). Ejecución **[No verificado]**; exige un plan con Skills habilitadas |

Detalle, fuentes y límites: [docs/multiplataforma.md](docs/multiplataforma.md). La fuente única es `skills/`; las copias en `.claude/skills/` y `.agents/skills/` se generan con `python -m dlc_audit skills sync` y **no se editan a mano**.

## Uso

Para liberar un bloqueo huérfano de un ciclo local (solo con la frase literal del usuario; nunca automático):

```bash
python -m dlc_audit ciclo liberar <clave-del-ciclo> --confirmacion "<frase literal del usuario>"
```

Para abandonar un ciclo local que no llegará a un dictamen `APROBADO` (no toca el repositorio del usuario; libera la rama para otros ciclos; después `purge --ciclo` borra su memoria):

```bash
python -m dlc_audit ciclo abandonar <clave-del-ciclo> --motivo "<motivo>" --confirmacion "<frase literal del usuario>"
```

### Ronda 1

En la plataforma, dentro de este repositorio (en Claude Code se invoca como `/audit-repo`):

```
/audit-repo https://github.com/<usuario>/<repositorio> [rama-o-commit]
```

El auditor clona, audita, valida, genera informe y prompts, publica la rama `audit/<run_id>` y te devuelve el informe. Pide el **prompt A** cuando quieras pasar las correcciones al integrador. Cada prompt trae su indicación `CONVERSACIÓN` (con el perfil `default`, `NUEVA`). Pega el prompt A en el integrador. La rama `audit/<run_id>` es obligatoria: guarda la memoria del ciclo para que cada ronda empiece en una conversación nueva. Solo una rama en ciclo a la vez: `fetch` avisa si otra rama tiene un ciclo abierto.

### Cierre del integrador y ronda 2

El integrador responde con el **prompt B** (cierre). Pégalo en una conversación nueva del auditor:

```
/reaudit
<pega aquí el cierre completo>
```

El auditor trae el baseline de la rama `audit/<run_id>`, verifica lo declarado contra el repositorio, te presenta las propuestas del integrador (falso positivo o limitación) para que decidas, audita todo de nuevo, compara con la ronda anterior y emite el dictamen. Si no es `APROBADO`, te entrega el informe y, si lo pides, un nuevo prompt A.

### Cierre del ciclo

Con `APROBADO`, el auditor **elimina las ramas `audit/*` del ciclo**, te **pregunta si genera el prompt de merge** a la rama principal y, al terminar, **purga sus archivos de trabajo**. El merge lo ejecuta el integrador con ese prompt; el auditor no modifica nada más del repositorio auditado.

> **Este repositorio no guarda informes de auditoría, bajo ningún concepto.** Los archivos de trabajo van a la carpeta de trabajo de dlc.audit (`python -m dlc_audit workdir`: `<base>/trabajo`; la base es la carpeta persistente del sistema, ver *Cambio incompatible* más abajo), el código rechaza cualquier ruta dentro de este repositorio y el informe final solo queda en la conversación. Una prueba automática lo verifica.

### Manual (sin skills)

```
python -m dlc_audit fetch <url> [--ref <rama>]   # --allow-open-cycle exige --confirmacion "<frase literal del usuario>"
python -m dlc_audit scan <ruta-clon> --ref <rama> [--base <rama>]   # si la rama es distinta de la base y está atrasada: error, salvo --allow-behind --confirmacion "<frase literal del usuario>"
# evaluar reglas pending (agente dlc-auditor) y completar executive_summary
python -m dlc_audit guardia antes <hallazgos.json> --repo <ruta-clon>      # antes de delegar el juicio
python -m dlc_audit guardia despues <hallazgos.json> --repo <ruta-clon>    # después: falla si cambió el objetivo o dlc.audit
python -m dlc_audit validate <hallazgos.json> --assign-ids
python -m dlc_audit validate <hallazgos.json> --final
python -m dlc_audit render <hallazgos.json>
python -m dlc_audit publish <hallazgos.json> --push
# ronda 2 (conversación nueva)
python -m dlc_audit baseline <ruta-clon> --run-id <run_id>             # baseline y decisiones desde audit/<run_id>
python -m dlc_audit decide <baseline.json> --finding <id> --tipo falso_positivo --motivo "<motivo>" --aprobado-por "<usuario>" --confirmacion "<frase literal del usuario>"
python -m dlc_audit decide <hallazgos.json> --finding <id> --extiende <huella> --aprobado-por "<usuario>" --confirmacion "<frase literal del usuario>"   # misma ronda
# Falso positivo sobre un hallazgo grave (critical o high verified): añade --confirmo-grave, solo con tu confirmación literal.
python -m dlc_audit closure --baseline <baseline.json> --cierre <cierre.json> --repo <ruta-clon>
python -m dlc_audit simulate <ruta-clon> --base main --branch <rama> --scan --baseline <baseline.json>
# cierre del ciclo (dictamen APROBADO)
python -m dlc_audit cleanup <final.json> --repo <ruta-clon>            # simulación
python -m dlc_audit cleanup <final.json> --repo <ruta-clon> --delete --confirmacion "<frase literal del usuario>"   # borra audit/*; no guarda registros
python -m dlc_audit cleanup --abandoned --repo <ruta-clon> --branch <rama>                            # ciclos abandonados: simulación
python -m dlc_audit cleanup --abandoned --repo <ruta-clon> --branch <rama> --delete --ramas <lista> --confirmacion "<frase literal del usuario>"   # nombres exactos confirmados por el usuario
python -m dlc_audit merge-prompt <final.json> --repo <ruta-clon>       # solo si aceptas
python -m dlc_audit revision <baseline.json>                           # prompt inmutable para una auditoría completa (sin huecos)
python -m dlc_audit purge <nombre-repo>                                 # último paso: borra archivos de trabajo
# skills
python -m dlc_audit skills check                                        # portabilidad y sincronía
python -m dlc_audit skills sync                                         # regenera las copias desde skills/
# prueba de punta a punta
python -m dlc_audit demo                                                # repositorio ficticio con defectos conocidos
```

Requisito: permiso de **escritura** en el repositorio auditado, solo para crear y borrar ramas `audit/<run_id>`.

## Garantías de diseño

- **No se modifica nada del repositorio auditado.** Solo se crean ramas `audit/<run_id>` (con archivos bajo `.audit/<run_id>/`) y, al aprobar, se borran las del ciclo; las de ciclos abandonados de la misma rama, solo con `cleanup --abandoned` y tu confirmación. `publish` aborta si el diff toca otra ruta; `cleanup` aborta si una rama contiene otra cosa; nunca hay force push ni merge de ramas de auditoría.
- **El cierre del integrador se verifica, no se cree:** commits, archivos, deriva (cambios no declarados) y correcciones declaradas que siguen presentes.
- **Dictamen explícito** y configurable (`approval` en el perfil).
- **Cumplimiento por requisito oficial:** el informe incluye una matriz con `CUMPLE`, `NO_CUMPLE`, `NO_APLICA` o `NO_VERIFICADO`, calculada desde reglas enlazadas a `docs/cumplimiento/`.
- **Prompts autosuficientes** con indicación `MISMA` o `NUEVA` conversación (`handoff` en el perfil).
- **Evidencia verificada:** `validate` comprueba que cada cita exista en el archivo real; una cita inventada se rechaza.
- **Certeza explícita:** `verified`, `inferential` (**[Inferencial]**), `unverified` (**[No verificado]**).
- **Secretos redactados** en informe y prompts.
- **Idempotente:** mismo objetivo y revisión producen los mismos ids de hallazgo.
- **Parametrizado:** reglas versionadas y con vigencia en `rules/`; perfiles en `profiles/`.

## Estructura

```
AGENTS.md                reglas para agentes
CHANGELOG.md             historial de cambios
.gitignore               exclusiones; incluye las carpetas de informes, que nunca se versionan
docs/                    protocolo, alcance, multiplataforma, contrato de salida, metodología, criterios, cobertura y guion de prueba
docs/cumplimiento/       requisitos oficiales de cada plataforma, con citas literales y fuente
docs/decisiones/         registro de decisiones de diseño, con índice
rules/                   catálogos de reglas (JSON, versionados)
profiles/                perfiles: catálogos, severidades, convenciones de prompts
templates/               plantillas de informe y de prompts (integrador, cambio y merge)
dlc_audit/               CLI: scan, validate, render, fetch, publish, closure, cleanup, merge-prompt, revision, purge, workdir, skills, demo, ciclo (liberar); `requisitos.py` carga los requisitos oficiales (Python, solo biblioteca estándar)
skills/                  fuente única de las skills portables (audit-repo, reaudit)
.claude/skills/          copia generada para Claude Code (no editar)
.agents/skills/          copia generada para Codex y Antigravity (no editar)
.claude/agents/          subagente opcional dlc-auditor (solo Claude Code)
.github/workflows/      CI: pruebas en Windows, macOS y Linux con Python 3.11 y 3.x (pruebas.yml)
tests/                   pruebas (unittest)
```

## Pruebas

```
python -m unittest discover -s tests
```

## Documentación

- [Protocolo auditor-integrador](docs/protocolo.md)
- [Multiplataforma](docs/multiplataforma.md)
- [Prueba de punta a punta en Claude Code](docs/prueba-extremo-a-extremo.md)
- [Cumplimiento de plataformas (fuentes y citas)](docs/cumplimiento/plataformas.md)
- [Registro de decisiones](docs/decisiones/README.md)
- [Criterios de octubre y su estado](docs/criterios.md)
- [Alcance y fases](docs/alcance.md)
- [Contrato de salida](docs/contrato-salida.md)
- [Metodología](docs/metodologia.md)
- [Changelog](CHANGELOG.md)
