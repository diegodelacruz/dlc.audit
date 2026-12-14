# 2026-12-04 Solo se audita lo commiteado y subido al remoto

Estado: aceptada para el modo remoto; reemplazada parcialmente para el modo local por `20261214-modo-local-d11-reemplazo-parcial-solo-lo-subido.md` (2026-12-14, anotado sin borrar).

## Contexto

La regla 12 de `AGENTS.md` decía "solo se audita lo commiteado", pero `scan` leía los archivos del disco: sobre una carpeta local con cambios sin commit, los auditaba y solo lo anotaba como limitación del informe. El auditor no puede auditar una máquina local; trabaja sobre lo que está en el repositorio remoto (GitHub).

## Decisión

1. `scan` (línea de comandos) se detiene con código `1`, imprime `ERROR:` y `No se generaron hallazgos.` si:
   - la carpeta no es un repositorio git;
   - hay cambios sin commit;
   - el repositorio no tiene remoto;
   - el commit actual no está contenido en ninguna rama remota conocida.
2. El mensaje pide hacer commit y push, y repetir desde `fetch <url>`.
3. La comprobación usa las referencias remotas del clon, sin red (`git branch -r --contains HEAD`).
4. `simulate --scan` no pasa por esta comprobación: audita un commit de integración simulado que, por definición, no está en el remoto, construido a partir de ramas que sí lo están.

Decide el responsable del proyecto el 2026-12-04.

## Motivo

Garantiza que el informe describe un commit que cualquiera puede obtener del remoto, y hace cumplir por código la regla 12.

## Consecuencias

- La auditoría de una carpeta local sin remoto deja de ser posible por la línea de comandos.
- **[Inferencial]** Si la rama remota se reescribe después del último `fetch`, la comprobación no lo detecta hasta el siguiente `fetch`. `closure` sí consulta el remoto para la punta declarada.
- Función `remote_errors` en `dlc_audit/common.py`; pruebas en `tests/test_scan_remoto.py`.
