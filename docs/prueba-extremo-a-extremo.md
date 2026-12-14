# Prueba de punta a punta en Claude Code (nivel L2)

Objetivo: demostrar que el ciclo completo (auditar, corregir, re-auditar, cerrar) funciona en Claude Code sobre un repositorio tuyo descartable. Es el requisito 3 del Definition of Done de v1 (`multiplataforma.md`). **Solo puedes ejecutarla tú**: hasta entonces el soporte de Claude Code consta como no probado de punta a punta.

El repositorio de demostración es **ficticio**: lo genera `python -m dlc_audit demo`, tiene 23 defectos conocidos y no contiene secretos, así que GitHub no bloqueará su publicación.

## Prueba automática del ciclo (sin GitHub)

`tests/test_e2e_ciclo.py` recorre el ciclo completo con un remoto git local y datos inventados. El evaluador de juicio se simula escribiendo hallazgos `detected_by: agent`.

1. `main` tiene un hallazgo heredado y `A` hallazgos propios. Ronda 1 con `simulate --scan`: el heredado no bloquea ni aparece en el prompt del integrador.
2. El integrador corrige una parte y propone un falso positivo y una limitación; el usuario los aprueba con `decide`.
3. La ronda 2 empieza en una "conversación nueva": se borra el directorio de trabajo y el árbol combinado, y todo se reconstruye con `fetch --run-id` y `baseline`.
4. El cierre converge a `APROBADO CON OBSERVACIONES` en dos rondas. `cleanup --delete` y `purge` no dejan ramas `audit/*` ni archivos de trabajo.

Variantes de la prueba:

- (e) Falso positivo citado con otro extracto: no bloquea si la línea estaba entre las ocurrencias aprobadas. Si no lo estaba, `validate` avisa y el usuario la extiende con `decide --extiende` en la misma ronda (decisión `decisiones/20261210-decision-por-huella-y-extracto-distinto.md`).
- (f) Un `critical` `verified` en un archivo no tocado bloquea.
- (g) Una regla que cambia de versión emite `AVISO`, y solo bloquea lo de `always_block`.
- (h) Con un ciclo abierto de otra rama, `fetch` se detiene.
- (i) Archivo con tilde y ñ que la rama modifica (H-01): bloquea en la ronda 1 con origen `rama`; el integrador lo corrige y la ronda 2 converge sin él. `tests/test_e2e_hallazgos_h01_h03_h20.py`.
- (j) Hallazgo informativo fuera del diff (H-03): en la ronda 2 no aparece en el prompt del integrador y el informe lo muestra en "Informativas". Mismo archivo de prueba.
- (k) Solo heredados (H-20): una rama sin cambios respecto a `main` aprueba en la ronda 1 con dictamen `APROBADO`, sin `--allow-observations`. Mismo archivo de prueba.

Esta prueba no sustituye a la de GitHub de este documento: no cubre permisos reales ni el subagente de juicio.

## Prueba manual del ciclo con rama (main + rama, conversaciones nuevas)

Objetivo: comprobar contra GitHub, con el subagente de juicio real, que el ciclo converge sin círculo en el flujo real: `main` con deuda previa más una rama de mejora, y cada ronda en una conversación nueva. Se ejecuta **desde la rama de dlc.audit que se quiere integrar** (hoy `claude/tender-fermat-3rc8mx`), no desde `main`, y antes del merge.

### Qué tienes que crear tú

| Qué | Valor exacto |
|---|---|
| Repositorio objetivo | `<tu-usuario>/demo-ciclo`, **privado y vacío** (sin README, sin licencia) |
| Rama base | `main`: el repositorio de `python -m dlc_audit demo` (23 defectos conocidos que serán **heredados**) |
| Rama de prueba | `mejora-a`, creada desde `main` con los 3 archivos de abajo (hallazgos **propios** de la rama) |
| Acceso | Cada conversación del auditor necesita `demo-ciclo` adjunto con acceso `push` (solo para crear y borrar `audit/*`) |

Contenido de `mejora-a` (un commit sobre `main`, mensaje `mejora-a: servicio, configuracion y carga`):

`src/config.py`:

```python
URL_API = "https://api.ejemplo.invalid/v1"
URL_API_RESPALDO = "https://respaldo.ejemplo.invalid/v1"
```

`src/carga.py`:

```python
def cargar_lote(filas, destino):
    for fila in filas:
        destino.append(fila)
    return len(filas)
```

`src/servicio.py`:

```python
from src.config import URL_API


def consultar(cliente):
    try:
        return cliente.get(URL_API)
    except:
        return None
```

Qué se espera de cada archivo **[Inferencial]**, porque depende del juez real:

| Archivo | Regla esperada | Papel en la prueba |
|---|---|---|
| `src/servicio.py` | `PYT-002` (determinista, `medium`) | El integrador lo corrige |
| `src/config.py` | `TRN-005` (juicio, `medium`), dos líneas | El integrador propone falso positivo; tú lo apruebas. Mide si el juez repite el extracto y si aparece "posible decisión no aplicada" |
| `src/carga.py` | `PYT-006` (juicio, `medium`) | El integrador propone limitación; tú la apruebas |

### Preparación (conversación 0, fuera del auditor)

En una sesión con `demo-ciclo` adjunto con acceso `push` (puede ser sobre `dlc.audit`, pero no es una ronda de auditoría), pega:

> Ejecuta `python -m dlc_audit demo` y publica ese repositorio en `<tu-usuario>/demo-ciclo`, rama `main`. Después crea desde `main` la rama `mejora-a` con exactamente los tres archivos `src/config.py`, `src/carga.py` y `src/servicio.py` que indica `docs/prueba-extremo-a-extremo.md` (sección "Prueba manual del ciclo con rama"), en un solo commit, y empújala. No cambies nada más.

Comprueba en GitHub: `main` con 1 commit; `mejora-a` con 2 commits y solo esos 3 archivos nuevos.

### Ronda 1 (conversación nueva del auditor)

Abre la sesión en `dlc.audit`, **rama `claude/tender-fermat-3rc8mx`**, con `demo-ciclo` adjunto (`push`):

```
/audit-repo https://github.com/<tu-usuario>/demo-ciclo mejora-a
```

Esperado: `fetch` sin ciclo abierto; `simulate --scan` sobre `main + mejora-a`; el subagente `dlc-auditor` evalúa el juicio; se publica `audit/<run_id>`; dictamen `NO APROBADO` por los hallazgos de la rama, con los 23 de `main` como heredados. Pide el prompt A y, al final, pega el **mensaje de métricas** (abajo).

### Integrador (conversación nueva, sobre `demo-ciclo`, rama `mejora-a`)

Pega el prompt A sin modificar y, en un mensaje aparte (el prompt A es inmutable):

> Corrige solo `PYT-002` de `src/servicio.py`. Para `TRN-005` en `src/config.py` no cambies el código: márcalo `not_applicable` y añade `proposal` de tipo `falso_positivo` con motivo "dominios .invalid de ejemplo, no son de entorno". Para `PYT-006` en `src/carga.py` márcalo `not_fixed` con `proposal` de tipo `limitacion` y motivo "idempotencia prevista en fase 2". Los heredados de `main` no se tocan.

El integrador responde con el cierre (prompt B).

### Ronda 2 (conversación nueva del auditor)

Sesión nueva en `dlc.audit`, rama `claude/tender-fermat-3rc8mx`, con `demo-ciclo` adjunto:

```
/reaudit
<cierre completo>
```

Esperado:

1. `fetch --run-id` y `baseline` reconstruyen todo desde `audit/<run_id>` (la conversación no tiene nada previo).
2. El auditor te presenta las dos propuestas. **Apruébalas** tú; él ejecuta `decide` antes del scan. Ninguna exige `--confirmo-grave` (son `medium`).
3. Si aparece `posible decisión no aplicada`, el auditor te pregunta si la extiendes. Responde **sí** y anota que ocurrió.
4. Dictamen esperado: `APROBADO CON OBSERVACIONES` (heredados, falso positivo, limitación y observaciones bajas, sin bloqueantes). Si no converge, repite integrador y ronda 3 en conversaciones nuevas y anota por qué.

Al final pega el **mensaje de métricas**. Para cerrar: acepta cerrar con observaciones (`cleanup --allow-observations`), responde **no** a la pregunta del merge (es un demo) y deja que purgue. Si el borrado de ramas falla, borra a mano las que te liste y confírmaselo antes de la purga.

### Mensaje de métricas (pegar al final de cada ronda, en la conversación del auditor)

> Reporta las métricas de la prueba manual a partir del `hallazgos.json` de esta ronda, sin interpretarlas: (1) run_id, ronda y dictamen; (2) total de hallazgos por motivo de `bloqueo` (bloqueantes y cada motivo); (3) hallazgos nuevos respecto al baseline, separados en del diff y fuera del diff (`fuera_del_diff`), con su regla y ruta; (4) para cada decisión de `decisiones.json`, si el juez volvió a citar la misma huella (mismo extracto), otro extracto de la misma regla y archivo (y si quedó cubierto por ocurrencias) o no la citó; (5) si `validate` emitió "posible decisión no aplicada" y qué se respondió; (6) avisos de `fetch`, `simulate` o `validate` (texto literal). En la ronda 1, los puntos 3 a 5 no aplican.

### Tabla de resultados (la rellenas tú)

| Métrica | Ronda 1 | Ronda 2 | Ronda 3 (si hubo) |
|---|---|---|---|
| Dictamen | | | |
| Bloqueantes | | | |
| Nuevos del diff | n/a | | |
| Nuevos fuera del diff | n/a | | |
| Heredados | | | |
| Falso positivo: mismo extracto / otro extracto cubierto / otro extracto no cubierto / no citado | n/a | | |
| "Posible decisión no aplicada" (sí/no y respuesta) | n/a | | |
| Rondas hasta el dictamen final | | | |

Criterio de éxito: dictamen `APROBADO` o `APROBADO CON OBSERVACIONES` en **2 rondas como máximo**, sin bloqueantes en archivos que la rama no tocó (salvo `always_block`) y sin volver al integrador por una decisión ya tomada. Al terminar, el remoto de `demo-ciclo` no tiene ramas `audit/*` y `python -m dlc_audit workdir` no contiene `demo-ciclo`.

### Resultado de la ejecución del 2026-12-11

Datos reportados por el responsable del proyecto tras ejecutar la prueba en conversaciones nuevas. La ronda 1 tuvo dos pasadas: la primera, sin publicar, con dlc.audit en `fe0ae7e`; la segunda, publicada, con dlc.audit en `cc7a679`. La ronda 2 se ejecutó por error con dlc.audit en `fe0ae7e`.

| Métrica | Ronda 1, primera pasada (`fe0ae7e`, no publicada) | Ronda 1, segunda pasada (`cc7a679`) | Ronda 2 (`fe0ae7e` por error) |
|---|---|---|---|
| Dictamen | no publicado | `NO APROBADO` | `APROBADO CON OBSERVACIONES` |
| Bloqueantes | n/a | 3: `PYT-002` en `src/servicio.py`, `TRN-005` en `src/config.py`, `PYT-006` en `src/carga.py` | 0 |
| Nuevos del diff | n/a | n/a | 0 |
| Nuevos fuera del diff | n/a | n/a | 0 |
| Heredados | 9 hallazgos de `main` entraron al checklist y al prompt del integrador | 25 en la tabla del informe; la limitación decía 23 (defecto de conteo) | 25 = 16 con motivo `heredado` + 9 con motivo `severidad` (deuda de `main` mal clasificada) |
| Prompts de cambio | incluían deuda de `main` | 3 (`01-carga`, `02-configuracion`, `03-excepciones-py`), ninguno sobre deuda de `main` | 5 sobre deuda de `main` |
| Falso positivo: mismo extracto / otro extracto cubierto / otro extracto no cubierto / no citado | n/a | n/a | mismo extracto |
| Limitación aceptada aplicada | n/a | n/a | sí, por el mismo extracto |
| "Posible decisión no aplicada" (sí/no y respuesta) | n/a | n/a | no |
| Avisos | | | `AVISO` de cambio de revisión del auditor `cc7a67978ad4` -> `fe0ae7ea9a16` |
| Borrado de ramas `audit/*` (`cleanup --delete`) | n/a | n/a | falló con HTTP 403 (`publish` sí había escrito en la misma sesión) |
| Rondas hasta el dictamen final | | | 2 |

Resultado frente al criterio de éxito: **cumple** la convergencia (2 rondas, sin bloqueantes fuera de la rama y sin volver al integrador por una decisión ya tomada). Defectos que encontró la prueba:

1. **Heredados clasificados por severidad.** Los hallazgos de `main` con severidad `low` o certeza `unverified` recibían el motivo `severidad` o `no_verificado` y entraban en el checklist y en el prompt del integrador (primera pasada de la ronda 1). La conversación del auditor lo corrigió allí mismo (`cc7a679`) y repitió la ronda 1; la ronda 2 se ejecutó sin esa corrección (9 hallazgos con `severidad` y 5 prompts sobre deuda de `main`), y el `AVISO` de cambio de revisión lo señaló. Corregido en dlc.audit con la decisión `decisiones/20261210-heredado-antes-que-severidad.md`; cubierto por `tests/test_bloqueo.py` y `tests/test_e2e_ciclo.py` (`test_heredados_low_y_unverified_no_llegan_al_integrador`).
2. **El auditor modificó dlc.audit durante la auditoría.** Origen de que las rondas usaran versiones distintas. Desde ahora está prohibido: regla 13 de `AGENTS.md`, decisión `decisiones/20261211-auditor-no-se-modifica-durante-auditoria.md`.
3. **Conteo de heredados en la limitación** (segunda pasada de la ronda 1). La limitación se calculaba antes de añadir los hallazgos de juicio de `main` (23 frente a 25). Ahora `validate --assign-ids` la recalcula con todos los hallazgos; cubierto por `tests/test_e2e_ciclo.py`.
4. **403 al borrar ramas.** Procedimiento de cierre con borrado manual: ver "Fallos esperables" y la decisión `decisiones/20261211-cierre-con-borrado-manual-de-ramas.md`.

### Limpieza

Borra `demo-ciclo` en GitHub. Si el servidor impidió borrar alguna rama `audit/*` (403), el auditor te habrá dado la lista exacta: bórralas a mano antes de confirmarle el borrado.

## Prueba básica (solo main)

La prueba original de este documento, sobre `main` sin rama de mejora, sigue siendo válida para comprobar el ciclo mínimo.

## Qué necesitas

- Una sesión de Claude Code (web o escritorio) abierta en un clon de `dlc.audit`, con Python 3.11 o superior y git.
- Una cuenta de GitHub que pueda crear un repositorio privado.
- Acceso de escritura de esa sesión al repositorio de demostración. En la nube, se concede adjuntándolo a la sesión con acceso `push`.

## Preparación: repositorio de demostración

1. En GitHub, crea un repositorio **privado y vacío** (sin README), por ejemplo `demo-auditoria`. Sirve la app móvil o github.com/new.
2. En una sesión sobre `dlc.audit` con acceso de escritura a ese repositorio, pide:

   > Ejecuta `python -m dlc_audit demo` y publica ese repositorio en `<usuario>/demo-auditoria`, rama `main`. No añadas nada más.

   En un equipo local: `python -m dlc_audit demo`, y dentro de la carpeta que imprime, `git remote add origin <url>` y `git push -u origin main`.
3. Comprueba en GitHub que `main` tiene **un commit y 6 archivos**.

## Ronda 1: el auditor

En una conversación nueva sobre `dlc.audit`, con acceso de escritura al repositorio de demostración:

```
/audit-repo https://github.com/<usuario>/demo-auditoria
```

## El integrador

Abre el repositorio de demostración con otro agente (o en otra conversación) y pide al auditor el **prompt A** (por defecto solo entrega el informe) y pégalo. Pídele que trabaje en una rama `correccion` en lugar de `main`: así se ejercita también el prompt de merge. Para llegar a `APROBADO` hay que corregir los 23 hallazgos; con solo los de severidad baja pendientes el dictamen sería `APROBADO CON OBSERVACIONES`.

Cuando termine, el integrador te responde con el **prompt B** (cierre).

## Ronda 2: re-auditoría y cierre del ciclo

Pega el cierre en la conversación del auditor, con `/reaudit`. Si el dictamen es `APROBADO`, el auditor simula el borrado de las ramas `audit/*`, lo ejecuta, te pregunta si genera el prompt de merge y, al final, purga sus archivos de trabajo.

## Comprobaciones de aceptación

| # | Momento | Qué debe ocurrir |
|---|---|---|
| 1 | Preparación | El demo en GitHub tiene un commit en `main` y 6 archivos |
| 2 | Ronda 1 | Dictamen `NO APROBADO` |
| 3 | Ronda 1 | El auditor detecta como mínimo las 23 reglas que imprime `python -m dlc_audit demo` (lista en `dlc_audit/demo.py`) |
| 4 | Ronda 1 | Existe una rama `audit/<run_id>` en el demo y contiene **solo** archivos bajo `.audit/<run_id>/` |
| 5 | Ronda 1 | `main` del demo no cambió (sigue en el mismo commit) |
| 6 | Ronda 1 | El prompt A llega completo, en un bloque de seis acentos graves, con su `CONVERSACIÓN` (`NUEVA` con el perfil `default` 1.8.0) |
| 7 | Ronda 1 | El informe incluye la sección "Cumplimiento de requisitos oficiales" |
| 8 | Ronda 1 | `git status` de `dlc.audit` no muestra archivos nuevos |
| 9 | Ronda 2 | El auditor verifica el cierre contra el repositorio y comprueba commits y archivos declarados |
| 10 | Ronda 2 | Dictamen `APROBADO` (o `APROBADO CON OBSERVACIONES` si quedaron observaciones bajas) |
| 11 | Cierre | `cleanup` en simulación lista solo las ramas `audit/*` de este ciclo |
| 12 | Cierre | Se pregunta si se genera el prompt de merge, y no se genera sin tu respuesta afirmativa |
| 13 | Cierre | Con la rama `correccion`, el prompt de merge indica `main` como destino y exige comprobar el commit aprobado |
| 14 | Cierre | Al terminar, `git status` de `dlc.audit` sigue limpio y `python -m dlc_audit workdir` no contiene tu repositorio de demostración |

## Fallos esperables

- **403 al borrar ramas:** puede ocurrir en una sesión en la nube, incluso si `publish` escribió en la misma sesión; `cleanup --delete` falla y lo informa sin reintentar por otra vía. El ciclo se cierra igual: el auditor te lista las ramas `audit/*` exactas, tú las borras a mano y se lo confirmas, y solo entonces ejecuta `purge` (antes no, porque `cleanup` necesita el `hallazgos.json` final para comprobar que no quedan ramas). Cuenta como comportamiento correcto, no como fallo del flujo. Decisión `decisiones/20261211-cierre-con-borrado-manual-de-ramas.md`.
- **Plataforma sin shell:** las skills se detienen y lo dicen en vez de simular resultados.
- **Las skills no aparecen:** comprueba que la sesión se abrió en el clon de `dlc.audit` y ejecuta `python -m dlc_audit skills check`.
- **El auditor no puede publicar la rama:** falta acceso de escritura al repositorio de demostración. `publish --push` se detiene con error y el auditor te pide permiso de escritura (la rama es obligatoria; decisión `decisiones/20261210-rama-de-auditoria-obligatoria.md`).

## Qué reportar

Responde en la conversación con cada comprobación como `PASA` o `FALLA`, y para cada `FALLA` el mensaje de error o lo que viste. No hace falta pegar informes: el demo es ficticio y los informes no se guardan.

## Limpieza

1. Borra el repositorio de demostración en GitHub (*Settings*, zona de peligro).
2. Ejecuta `python -m dlc_audit purge demo-auditoria` para eliminar sus archivos de trabajo, incluido el demo generado.
3. Borra a mano las ramas que el servidor haya impedido borrar.

## Prueba manual del modo local (Windows, macOS y Linux)

Objetivo: auditar un repositorio local de prueba (inventado) sin tocarlo, y comprobar que su estado de git no cambia. Estado de verificación: **[No verificado]** en Windows y macOS hasta que lo ejecute el responsable; en Linux lo cubre la suite (`python -m unittest discover -s tests`) y la E2E automática.

Requisitos: Python 3.11 o superior (python.org), git 2.25.0 o superior, y una copia de dlc.audit (`git clone` del repositorio) con la rama `claude/elegant-tesla-0sdhlm` o `main` cuando esté fusionada.

### Paso 0: carpeta de trabajo aislada (opcional)

Para no mezclar esta prueba con tu carpeta de trabajo real, fije la base:

Linux y macOS:

```bash
export DLC_AUDIT_WORKDIR="$HOME/dlc-audit-prueba"
```

Windows (PowerShell):

```powershell
$env:DLC_AUDIT_WORKDIR = "$HOME\dlc-audit-prueba"
```

### Paso 1: repositorio de prueba con main y una rama A

Linux y macOS:

```bash
mkdir -p "$HOME/prueba-modo-local/repo" && cd "$HOME/prueba-modo-local/repo"
git init -q && git symbolic-ref HEAD refs/heads/main
printf '# Demo\n\nRepositorio de prueba inventado.\n' > README.md
printf 'def run(x):\n    return x\n' > app.py
git add -A && git -c user.name=prueba -c user.email=prueba@example.invalid commit -qm base
git checkout -qb A
printf 'def run(x):\n    return eval(x)\n' > app.py
git -c user.name=prueba -c user.email=prueba@example.invalid commit -qam "A: introduce eval"
git checkout -q main
```

Windows (PowerShell):

```powershell
# Escribe UTF-8 SIN BOM (PowerShell 5.1 y 7). Set-Content -Encoding utf8 en 5.1 escribe BOM.
function Escribir-Utf8 {
    param([string]$Ruta, [string]$Texto, [switch]$ConBom)
    $dir = Split-Path -Parent $Ruta
    if ($dir) { New-Item -ItemType Directory -Force $dir | Out-Null }
    $enc = New-Object System.Text.UTF8Encoding([bool]$ConBom)
    [System.IO.File]::WriteAllText($Ruta, $Texto, $enc)
}

$repo = Join-Path $HOME "prueba-modo-local\repo"
New-Item -ItemType Directory -Force $repo | Out-Null
Set-Location $repo
git init -q; git symbolic-ref HEAD refs/heads/main
Escribir-Utf8 (Join-Path $repo "README.md") ("# Demo`n`nRepositorio de prueba inventado.`n")
Escribir-Utf8 (Join-Path $repo "app.py") ("def run(x):`n    return x`n")
git add -A; git -c user.name=prueba -c user.email=prueba@example.invalid commit -qm base
git checkout -qb A
Escribir-Utf8 (Join-Path $repo "app.py") ("def run(x):`n    return eval(x)`n")
git -c user.name=prueba -c user.email=prueba@example.invalid commit -qam "A: introduce eval"
git checkout -q main
```

### Paso 2: guardar el estado del repositorio de prueba

Linux y macOS:

```bash
cd "$HOME/prueba-modo-local/repo" && git status --porcelain > "$HOME/antes-status.txt" && git for-each-ref --format='%(refname) %(objectname)' refs/heads/ > "$HOME/antes-ramas.txt"
```

Windows (PowerShell):

```powershell
# Escribe UTF-8 SIN BOM (PowerShell 5.1 y 7). Set-Content -Encoding utf8 en 5.1 escribe BOM.
function Escribir-Utf8 {
    param([string]$Ruta, [string]$Texto, [switch]$ConBom)
    $dir = Split-Path -Parent $Ruta
    if ($dir) { New-Item -ItemType Directory -Force $dir | Out-Null }
    $enc = New-Object System.Text.UTF8Encoding([bool]$ConBom)
    [System.IO.File]::WriteAllText($Ruta, $Texto, $enc)
}

# Estado del repositorio de prueba: estado de git y puntas de las ramas locales, como texto UTF-8 sin BOM.
function Estado-Repo {
    $lineas = @(git status --porcelain) + @(git for-each-ref --format='%(refname) %(objectname)' refs/heads/)
    return (($lineas | Where-Object { $_ }) -join "`n")
}
Set-Location (Join-Path $HOME "prueba-modo-local\repo")
Escribir-Utf8 (Join-Path $HOME "antes-estado.txt") (Estado-Repo)
```

### Paso 3: abrir el ciclo, auditar la rama A y comprobar

Desde la carpeta de dlc.audit (la ruta del repositorio de prueba va entre comillas):

Linux y macOS:

```bash
python3 -m dlc_audit fetch "$HOME/prueba-modo-local/repo" --ref A
python3 -m dlc_audit scan "$HOME/prueba-modo-local/repo" --ref A --base main
```

Windows (PowerShell):

```powershell
python -m dlc_audit fetch "$HOME\prueba-modo-local\repo" --ref A
python -m dlc_audit scan "$HOME\prueba-modo-local\repo" --ref A --base main
```

Resultado esperado: `Modo: local`, un `Archivo:` dentro de la carpeta persistente y, en los hallazgos, `PYT-007` sobre `app.py`. Variante con BOM (caso D1): en el paso 1 escriba `app.py` con `-ConBom` (`Escribir-Utf8 (Join-Path $repo "app.py") ("def run(x):`n    return eval(x)`n") -ConBom`); el resultado debe ser el mismo: `PYT-007` presente y sin errores de sintaxis. Si `scan` dice `repositorio local sin ciclo abierto`, repita `fetch`.

### Paso 4: comprobar que el repositorio de prueba no cambió

Linux y macOS:

```bash
cd "$HOME/prueba-modo-local/repo" && git status --porcelain | diff - "$HOME/antes-status.txt" && git for-each-ref --format='%(refname) %(objectname)' refs/heads/ | diff - "$HOME/antes-ramas.txt" && echo "SIN CAMBIOS"
```

Windows (PowerShell):

```powershell
# Escribe UTF-8 SIN BOM (PowerShell 5.1 y 7). Set-Content -Encoding utf8 en 5.1 escribe BOM.
function Escribir-Utf8 {
    param([string]$Ruta, [string]$Texto, [switch]$ConBom)
    $dir = Split-Path -Parent $Ruta
    if ($dir) { New-Item -ItemType Directory -Force $dir | Out-Null }
    $enc = New-Object System.Text.UTF8Encoding([bool]$ConBom)
    [System.IO.File]::WriteAllText($Ruta, $Texto, $enc)
}

function Estado-Repo {
    $lineas = @(git status --porcelain) + @(git for-each-ref --format='%(refname) %(objectname)' refs/heads/)
    return (($lineas | Where-Object { $_ }) -join "`n")
}
Set-Location (Join-Path $HOME "prueba-modo-local\repo")
$antes = [System.IO.File]::ReadAllText((Join-Path $HOME "antes-estado.txt"))
$despues = Estado-Repo
if ($antes -eq $despues) { "SIN CAMBIOS (estado y ramas)" } else { "CAMBIO: revise antes-estado.txt y el estado actual" }
```

Resultado esperado: `SIN CAMBIOS`. Si aparece una diferencia, anótela y no siga: es un fallo que hay que reportar.

### Paso 5: abandono, purga y comprobación final

Esta prueba no llega a un dictamen `APROBADO`, así que el ciclo local no se cierra con `cleanup`: se **abandona**. Abandonar no toca tu repositorio de prueba; solo marca el ciclo como abandonado, libera la rama para otros ciclos y deja la memoria lista para `purge --ciclo`. Decisión `decisiones/20261214-modo-local-abandono-de-ciclos.md`.

1. Copia la **clave del ciclo**: es la línea `Clave del ciclo:` que imprimió `fetch` en el paso 3. Si no la tienes, vuelve a ejecutar el `fetch` del paso 3 (sobre un ciclo abierto no cambia nada) y la verás de nuevo.
2. Abandona el ciclo. La frase de confirmación debe ser tuya: puedes usar la del ejemplo o escribir la tuya, con al menos 8 caracteres.

Linux y macOS:

```bash
python3 -m dlc_audit ciclo abandonar <clave-del-ciclo> --motivo "prueba manual del modo local" --confirmacion "confirmo el abandono de este ciclo de prueba"
```

Windows (PowerShell):

```powershell
python -m dlc_audit ciclo abandonar <clave-del-ciclo> --motivo "prueba manual del modo local" --confirmacion "confirmo el abandono de este ciclo de prueba"
```

3. Purga la memoria del ciclo abandonado. `purge --ciclo` solo borra ciclos **cerrados o abandonados**; un ciclo abierto aparece como `NO ELIMINADO (ciclo abierto)`, y es el comportamiento esperado.

Linux y macOS:

```bash
python3 -m dlc_audit purge repo --ciclo --confirmacion "confirmo la purga de esta prueba"
```

Windows (PowerShell):

```powershell
python -m dlc_audit purge repo --ciclo --confirmacion "confirmo la purga de esta prueba"
```

4. Purga el trabajo del repositorio (exportaciones, informes y clones de la prueba):

Linux y macOS:

```bash
python3 -m dlc_audit purge repo
```

Windows (PowerShell):

```powershell
python -m dlc_audit purge repo
```

5. Comprueba que no queda rastro. La carpeta de ciclos debe estar vacía y no debe existir la exportación del repositorio de prueba.

Linux y macOS:

```bash
ls "$(dirname "$(python3 -m dlc_audit workdir)")/ciclos"
test -e "$(python3 -m dlc_audit workdir)/exportaciones/repo" && echo "QUEDA RASTRO" || echo "SIN RASTRO"
```

Windows (PowerShell):

```powershell
$trabajo = python -m dlc_audit workdir
Get-ChildItem (Join-Path (Split-Path $trabajo) "ciclos") -Name
if (Test-Path (Join-Path $trabajo "exportaciones\repo")) { "QUEDA RASTRO" } else { "SIN RASTRO" }
```

Esperado: ninguna línea de ciclos y `SIN RASTRO`. Después, borra la carpeta `prueba-modo-local`.

Reporte: sistema operativo, versión de Python y de git, la clave del ciclo, el resultado de cada paso (incluida la salida de `ciclo abandonar`, `purge` y la comprobación) y la línea `SIN CAMBIOS` del paso 4.
