# 2026-12-14 D-08 Versiones mínimas de git y Python con error claro

Estado: aceptada. Origen: respuesta del responsable del proyecto a los Bloques 0 y 1 (2026-12-14).

## Contexto
No hay comprobación de git instalado ni de su versión. La versión de Python está declarada (README.md:34) pero no se comprueba al iniciar.

## Decisión
- Git mínimo declarado: **2.25.0**. **[No verificado]**: se confirma en el Bloque 4 con esa versión exacta; si no se prueba, queda marcado así.
- Git ausente o más antiguo: error `dlc.audit: se requiere git >= 2.25.0 (encontrado: X; o git no está instalado)`, código de salida 2, antes de cualquier operación.
- Python: `sys.version_info >= (3, 11)` al iniciar `main()`, mismo tipo de error.
- Windows: git >= 2.35.2 rechaza repositorios de otro propietario ("dubious ownership"). Se incluye la pista en el mensaje cuando el error de git lo indique. **[Inferencial]**.

## Motivo
Fallar pronto con un mensaje que indique cómo corregirlo, en vez de una traza.

## Consecuencias
- `common._git` y `gitops._run` mantienen su comportamiento de error; la comprobación va antes.
