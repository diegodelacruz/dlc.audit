# 2026-12-14 D-04 MemoriaCiclo local y clave de ciclo

Estado: aceptada. Origen: respuesta del responsable del proyecto a los Bloques 0 y 1 (2026-12-14).

## Contexto
La memoria del ciclo en remoto es la rama `audit/<run_id>` (memoria.py:202-230). En local no hay rama. L3 pide una implementación nueva de la interfaz `MemoriaCiclo` (memoria.py:189-199) sobre carpeta.

## Decisión
- Clase `MemoriaCarpetaCiclo(MemoriaCiclo)` con `leer`, `descargar`, `guardar` y `cargar` por ronda.
- Clave del ciclo: `sha1(identidad del repo + "\n" + rama)`, 16 hex. La identidad del repo se define en la decisión C.
- `ciclo.json` (solo aquí va la ruta absoluta del repo): `estado` (`abierto` o `cerrado`), `rama`, `rama_base`, `modo`, `ruta`, `identidad`, `rondas`, `creado_utc`, `actualizado_utc`.
- Escritura atómica: se escribe en `.tmp` y se hace `os.replace`. En Windows, si hay bloqueo de antivirus, se reintenta con espera corta.
- Los cambios de estado se hacen con `ciclo.lock` (decisión A).

## Motivo
Una sola interfaz para ambos modos; la clave no depende de la ruta, así sobrevive a mover el repo.

## Consecuencias
- `MemoriaRamaAuditoria` se mantiene para el modo remoto.
