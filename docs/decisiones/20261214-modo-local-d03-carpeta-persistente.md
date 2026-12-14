# 2026-12-14 D-03 Carpeta persistente y directorio base por sistema operativo

Estado: aceptada. Origen: respuesta del responsable del proyecto a los Bloques 0 y 1 (2026-12-14).

## Contexto
El directorio de trabajo es `tempfile.gettempdir()/dlc-audit` (common.py:71). Un directorio temporal no es persistente: el sistema puede borrarlo entre conversaciones, y el modo local necesita memoria persistente (L3).

## Decisión
Directorio base `<base>`, salvo que `DLC_AUDIT_WORKDIR` lo sustituya:

| Sistema | Ruta por defecto |
|---|---|
| Windows | `%LOCALAPPDATA%\dlc-audit` |
| macOS | `~/Library/Application Support/dlc-audit` |
| Linux | `$XDG_STATE_HOME/dlc-audit`; si no existe la variable, `~/.local/state/dlc-audit` |

Estructura:

```
<base>/
  ciclos/<clave>/          persistente; no se purga hasta cerrar el ciclo
    ciclo.json
    ciclo.lock
    rondas/<run_id>/       hallazgos.json, decisiones.json, informe.md, prompt-*.md, guardia.json
  trabajo/                 purgable: clones, exportaciones, simulaciones, publicación, runs, demo
```

`workdir` imprime `<base>` y las subcarpetas.

## Motivo
La memoria del ciclo debe sobrevivir a conversaciones nuevas (L3) y el resto de archivos de trabajo debe poder purgarse.

## Consecuencias
- Si el usuario borra `ciclos/`, se pierde la memoria del ciclo. Se avisa en el informe.
- `purge` respeta `ciclos/` salvo `--ciclo` con confirmación literal.

## Aplicación
- Commit 8: `common.base_dlc_audit` (Windows: `%LOCALAPPDATA%\dlc-audit`, con respaldo `AppData\Local`; macOS: `~/Library/Application Support/dlc-audit`; Linux: `$XDG_STATE_HOME` o `~/.local/state`). `DLC_AUDIT_WORKDIR` fija la base. `workdir()` = base/trabajo; `ciclos_dir()` = base/ciclos. `purge` valida la base (`tests/test_d03_bloqueo_identidad.py`).
