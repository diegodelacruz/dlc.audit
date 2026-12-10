# 2026-12-10 dlc.audit comprueba su propio estado antes de auditar

Estado: aceptada (P13).

## Contexto

Diagnóstico del 2026-12-10 (D12): `run_scan` solo registraba `auditor.revision`. dlc.audit podía auditar con reglas, perfil o skills modificados sin commit o sin push, y el resultado no era reproducible.

## Decisión

1. `scan` y `simulate --scan` se detienen con `ERROR:`, código `1` y sin generar ningún run si el clon de dlc.audit:
   - no es un repositorio git;
   - tiene cambios sin commit, incluidos los archivos sin seguimiento que no ignora `.gitignore`;
   - no tiene remoto;
   - tiene un commit que no está en ninguna rama remota conocida.
2. La comprobación reutiliza `remote_errors` (la misma que se aplica al objetivo en `20261204-solo-lo-subido-al-remoto.md`), aplicada a la raíz de dlc.audit, con mensajes propios.
3. Las pruebas que llaman a la línea de comandos sustituyen esta comprobación. La función queda cubierta por sus propias pruebas.

Lo decide el responsable del proyecto en la conversación del 2026-12-10.

## Motivo

Un informe solo es reproducible si las reglas, el perfil y las skills que lo produjeron se pueden obtener del remoto en la revisión registrada (`auditor.revision`).

## Consecuencias

- `dlc_audit/__main__.py` (`auditor_errors`).
- Pruebas: `tests/test_estado_auditor.py`.
- Para desarrollar dlc.audit y auditar a la vez hay que hacer commit y push antes de auditar.
