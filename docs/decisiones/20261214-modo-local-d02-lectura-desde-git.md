# 2026-12-14 D-02 Análisis desde objetos git en ambos modos

Estado: aceptada. Origen: respuesta del responsable del proyecto a los Bloques 0 y 1 (2026-12-14).

## Contexto
El análisis leía el disco del clon (scan.py:41-51, 107-131). Eso hace depender los resultados de `core.autocrlf`, de mayúsculas del sistema de archivos, de los enlaces simbólicos y de los tamaños en bytes del disco.

## Decisión
- El análisis y la evaluación de juicio leen el **commit**, en ambos modos:
  - manifiesto con `git ls-tree -r -z --long <commit>` (modo, tipo, tamaño del objeto y ruta en bytes);
  - contenido con `git cat-file --batch` en binario.
- Texto: UTF-8 explícito y finales de línea normalizados (`\r\n` y `\r` a `\n`), igual que `read_text`.
- Tamaño: el del objeto de git. Aplican `MAX_TEXT_BYTES` y `file_size` sobre ese tamaño.
- Symlinks (modo 120000): no se siguen. Se registran con su destino como contenido y `type: symlink` en la cobertura.
- Exclusiones: `fnmatchcase` sobre rutas POSIX (distingue mayúsculas en todos los sistemas).
- Submódulos (160000) y archivos LFS: no se analizan y van a `limitations`.
- Rutas no UTF-8: limitación.
- Exportación para el juicio: el agente `dlc-auditor` necesita disco. Se exporta el commit **por blobs** (escritura binaria, sin checkout) a `<base>/trabajo/exportaciones/<repo>/<revision>/`.
- Los clones de trabajo y las exportaciones se crean con `-c core.autocrlf=false -c core.safecrlf=false`.

## Motivo
Que el resultado dependa solo del commit. Confirmado por el responsable en el Bloque 0 (C3) y el Bloque 1 (diferencia 2, en ambos modos).

## Consecuencias
- El modo remoto cambia también: deja de leer el disco del clon.
- Los tamaños de LF y CRLF difieren (son blobs distintos). Las huellas no dependen del tamaño (ver la prueba de huellas estables del Bloque 2, decisión D-02).

## Estado de implementación (2026-12-14)
- Commit 4: el análisis lee el commit (`manifiesto`, `recorrer` y `contenidos` en `dlc_audit/objetos.py`); `scan` y `escaneo` ya no recorren el disco cuando hay repositorio git. Sin repositorio git, se mantiene el recorrido de disco (caso sin commit).
- Exclusiones con `fnmatchcase`; orden del recorrido igual que `os.walk`; `.git/` ya no aparece en `coverage.excluded` porque no forma parte del commit.
- Commit 7: exportación por blobs del commit (`exportacion.carpeta` del run, en `workdir()/exportaciones/<repo>/<commit>`). El juicio y `validate` leen esa carpeta, no el clon. `publish` la redacta como `(local)`. `purge` la elimina. Colisiones de mayúsculas: error (`tests/test_exportacion.py`).
- Pendiente: la guardia del juicio sobre el repositorio del usuario (decisión B) y la exportación en modo local.
