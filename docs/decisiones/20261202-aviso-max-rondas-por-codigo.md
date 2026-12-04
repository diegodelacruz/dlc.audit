# 2026-12-02 Aplicar `max_rondas` por código como aviso

Estado: aceptada

## Contexto

La decisión `20261201-maximo-de-rondas.md` fija `max_rondas` = 3, pero el valor solo vive en `docs/protocolo.md`. El código no lo conoce, así que nada avisa cuando un ciclo supera la tercera ronda.

## Decisión

1. `profiles/default.json` añade la clave `max_rondas` con valor `3`. La versión del perfil sube de `1.5.0` a `1.6.0` porque cambia su contenido.
2. Cuando la ronda de un run supera `max_rondas` (`round > max_rondas`), se emite un aviso en dos puntos:
   - `render`, al generar el informe y los prompts de ese run.
   - `closure --new-run`, al verificar el cierre contra la re-auditoría.
3. El aviso no corta el flujo: el comando termina con código `0` y el aviso se imprime como `AVISO:`. La ronda 3 no genera aviso; la ronda 4 sí.
4. El valor se lee del perfil con el que se generó el run (`profile.name` del run). Si el perfil no define `max_rondas`, no hay aviso.
5. `docs/protocolo.md` deja de decir "solo documentado" y apunta al aviso por código.

## Motivo

El límite debe ser visible en el propio flujo de trabajo y no depender de que el auditor lo recuerde. Un aviso, en lugar de un bloqueo, respeta la decisión de que el usuario elige entre cerrar aceptando limitaciones o ampliar el límite con una decisión escrita.

## Reglas afectadas

Ninguna regla de `rules/` cambia. Es un cambio de perfil y de comandos de la CLI.

## Fuera de alcance

- No se bloquea `closure` ni `render` por superar el máximo.
- No se decide qué ocurre en la ronda 4: sigue siendo decisión del usuario, como indica `20261201-maximo-de-rondas.md`.
