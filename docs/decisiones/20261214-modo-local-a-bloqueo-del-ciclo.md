# 2026-12-14 A Bloqueo del ciclo con recuperación explícita

Estado: aceptada. Origen: respuesta del responsable del proyecto a los Bloques 0 y 1 (2026-12-14).

## Contexto
Dos procesos pueden escribir el mismo ciclo a la vez. Un proceso interrumpido puede dejar un bloqueo huérfano.

## Decisión
- `ciclo.lock` se crea con creación exclusiva (`O_EXCL` o equivalente). Contiene PID, host y fecha UTC.
- Si existe, el error indica quién lo tiene (PID, host) y desde cuándo (UTC).
- Comando nuevo `ciclo liberar <clave>` que exige `--confirmacion` con la frase literal del usuario. **Nunca se libera automáticamente.**
- Prueba de bloqueo huérfano: un `ciclo.lock` anterior bloquea, y `ciclo liberar` con la frase lo elimina.

## Motivo
Evitar corrupción de la memoria sin que el sistema decida por el usuario.

## Consecuencias
- Un bloqueo de otra máquina (carpeta sincronizada) requiere la decisión humana.

## Aplicación
- Commit 8: `memoria.Bloqueo` (creación exclusiva, PID, host y fecha UTC; error que indica el bloqueo; `liberar` exige la frase literal). Pruebas: bloqueo huérfano y frase. El comando `ciclo liberar` llega con el modo local (pendiente).
