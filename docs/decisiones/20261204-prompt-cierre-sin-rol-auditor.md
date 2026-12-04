# 2026-12-04 El prompt del integrador no contiene instrucciones de auditor

Estado: aceptada

## Contexto

La plantilla `templates/prompt-integrador.md.tmpl` reunía en un solo documento dos roles:

- el prompt para el integrador (situación, hallazgos, permisos y pasos), y
- una plantilla de cierre que incluía órdenes dirigidas al auditor ("Rol: eres el AUDITOR externo", "Ejecuta la skill `reaudit`", pasos de `closure` y `publish`).

Al pegar el prompt en el integrador, este recibía órdenes que no le correspondían. Además, la plantilla de cierre que debía devolver mezclaba su propio cierre con las instrucciones del auditor.

`docs/protocolo.md` ya describía que el prompt de cierre (B) lo genera el integrador a partir de una plantilla incluida en A. La plantilla no separaba bien los dos roles.

## Decisión

1. `render` genera un único `prompt-integrador.md` que contiene solo instrucciones del integrador: situación, hallazgos, permisos, pasos y una sección "Prompt de cierre para el auditor".
2. La sección de cierre es una plantilla de datos: cabecera `# Cierre de ronda N` con `CONVERSACIÓN`, repositorio, rama, baseline, resumen del integrador y el JSON prellenado con un id por hallazgo. No contiene instrucciones de rol ni pasos de auditoría.
3. El paso 6 del prompt del integrador pide al integrador que genere ese prompt de cierre, lo entregue completo en un bloque y indique al usuario la conversación en la que debe pegarlo (`CONVERSACIÓN: MISMA|NUEVA`, según el perfil).
4. Las instrucciones del auditor las aporta la skill `reaudit`, que se activa al recibir un cierre. No hacen falta en el prompt del integrador ni en el de cierre.
5. Cambio de contenido, no de contrato: los campos de `hallazgos.json`, el JSON de cierre y las reglas de validación no cambian.

## Motivo

Cada agente debe recibir solo sus instrucciones. El integrador no debe actuar como auditor, y el auditor recibe del cierre solo los datos que necesita.

Prueba de regresión: `tests/test_roles_prompts.py` comprueba que el prompt del integrador no contiene órdenes de auditor y que el prompt de cierre contiene solo datos y el JSON.

Decide el responsable del proyecto el 2026-12-04.
