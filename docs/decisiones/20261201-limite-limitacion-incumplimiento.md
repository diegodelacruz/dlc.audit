# 2026-12-01 Límite entre limitación e incumplimiento

Estado: aceptada. Anotación (2026-12-10): el registro de la aprobación en el cierre del integrador se reemplaza por `20261210-memoria-del-ciclo-y-aprobaciones.md`; el límite entre limitación e incumplimiento sigue vigente.

## Contexto

El cierre del integrador permite `not_fixed` y `partial` con una nota. Sin un criterio escrito, un control de seguridad que el código debería tener (autenticación, validación, escape, autorización) podía quedar como "limitación conocida" o marcarse `fixed` con una implementación vacía (stub) que no hace nada.

## Decisión

1. Una **limitación** es aceptable solo si es de **funcionalidad** (algo que el producto no hace) y **no afecta a un control de seguridad** que el código debería tener.
2. Un control de seguridad **ausente** o implementado como **stub** (existe el símbolo, pero no ejecuta la protección) es un **hallazgo**, no una limitación. No puede cerrarse como `fixed`, ni aceptarse como limitación.
3. La aceptación de una limitación se registra en el cierre, en el campo opcional `limitation` del hallazgo (`not_fixed` o `partial`), con: `kind` (solo `functionality` es aceptable), `approved_by` (quién la aprobó) y `approved_at` (fecha ISO `AAAA-MM-DD`), que debe ser **anterior al inicio de la ronda** en la que se evalúa el cierre.
4. En un hallazgo `fixed`, el integrador declara `control_state` cuando el hallazgo es de un control de seguridad: `implemented`, `stub` o `absent`. `closure` rechaza `fixed` con `stub` o `absent`.
5. `closure` valida la forma declarada (errores). `cross_check` valida la fecha frente al inicio de la ronda nueva. La verdad del código la sigue verificando la auditoría completa de la ronda (principio 7 de `AGENTS.md`): un stub no declarado se detecta o no según las reglas vigentes **[Inferencial]**.

## Supuesto que requiere confirmación

"Antes de iniciar la ronda" se interpreta como antes del inicio de la ronda que evalúa el cierre (`started_at` del run nuevo). Si el criterio es el inicio de la ronda que originó el hallazgo (el baseline), basta cambiar la referencia de fecha en `cross_check` **[No verificado]**.

## Motivo

- Evita cerrar un riesgo de seguridad redefiniéndolo como limitación.
- La trazabilidad (quién y cuándo) permite revisar la aceptación; la fecha previa evita aceptaciones retroactivas tras ver el resultado.
- Es coherente con las excepciones del perfil (`approved_by`, vigencia), pero vive en el cierre porque se acepta por ciclo.

## Actualización (2026-12-02)

Precisada por `20261202-fecha-aprobacion-limitacion.md`: `approved_at` pasa a `AAAA-MM-DDThh:mm:ssZ` (UTC) y el ancla es el `started_at` de la ronda que evalúa el cierre. Lo decide el responsable del proyecto.
