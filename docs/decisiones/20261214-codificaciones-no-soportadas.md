# 2026-12-14 Codificaciones UTF-16 y UTF-32 no soportadas

Estado: aceptada. Origen: respuesta del responsable (2026-12-14).

## Contexto
El análisis decodifica todo como UTF-8. Un archivo en UTF-16 o UTF-32 produce texto con bytes nulos intercalados: no hay hallazgos fiables y, si se exporta, se entrega un contenido ilegible al juicio.

## Decisión
- Un archivo se considera UTF-16 o UTF-32 si empieza con su BOM: `FF FE` o `FE FF` (UTF-16), `FF FE 00 00` o `00 00 FE FF` (UTF-32). UTF-32 se comprueba antes que UTF-16, porque `FF FE 00 00` empieza igual que el BOM de UTF-16 LE.
- Estos archivos no se decodifican, no generan hallazgos y no entran en la exportación. Se registra una limitación por archivo: `<ruta>: codificación UTF-16/UTF-32 no soportada; no se analizó.`
- La comprobación está en el mismo punto de decodificación que `texto_utf8` (`common.texto_analizable`), usado por el escaneo desde Git y desde disco.
- Un archivo UTF-8 con BOM (EF BB BF) se analiza normalmente.

## Límites conocidos
- UTF-16 o UTF-32 sin BOM no se detecta: se decodifica como UTF-8 y puede producir texto basura. [No verificado] frecuencia de este caso en los repositorios auditados.

## Consecuencias
- `tests/test_codificacion.py` cubre la limitación, la exclusión de la exportación y el caso UTF-8 con BOM.
