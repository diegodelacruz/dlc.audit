# 2026-12-10 Decisión aprobada y hallazgo citado con otro extracto

Estado: propuesta, sin implementar. Pendiente de confirmación del responsable del proyecto (Bloque 4, caso e).

## Contexto

`decisiones.json` guarda cada falso positivo o limitación por la huella completa del hallazgo (P4, `20261210-memoria-del-ciclo-y-aprobaciones.md`). La huella incluye el extracto normalizado de la primera evidencia.

Comportamiento actual, comprobado en `tests/test_e2e_ciclo.py` (`test_e_falso_positivo_citado_con_otro_extracto_bloquea_hoy`):

1. En la ronda 1, el juez cita `config.py:1` (`TRN-005`) y el usuario lo aprueba como falso positivo.
2. En la ronda 2, el juez cita el mismo problema en `config.py:2`, con otro extracto.
3. La huella cambia y la decisión no se aplica.
4. `match_findings` lo empareja con el del baseline por (regla, tipo, ruta), así que no es "nuevo": no aplica `fuera_del_diff`.
5. Un `medium` `verified` bloquea y el dictamen vuelve a `NO APROBADO`. El círculo se reabre por una diferencia de cita, no de código.

Aplicar la decisión por (regla, ruta) sin más silenciaría casos distintos de la misma regla en el mismo archivo. Eso es justo lo que prohíbe la prueba `test_p4_new_case_of_same_rule_in_same_file_is_not_silenced`.

## Propuesta

1. **La decisión guarda la evidencia aprobada.** `decide` copia en la entrada de `decisiones.json` la primera evidencia (`path`, `line_start`, `excerpt`) y las `occurrences` del hallazgo. Así el juez de la ronda siguiente puede citar exactamente lo mismo; `evaluacion-juicio.md` ya pide no reformular.
2. **Se aplica también a otras ocurrencias aprobadas.** La decisión se aplica a un hallazgo de la misma regla y ruta cuya línea citada tiene una `key` (`line_key`) incluida en las `occurrences` aprobadas. Es el mismo problema en una línea que el usuario ya vio. Si la línea no estaba aprobada, no se aplica.
3. **Aviso en lugar de silencio.** Si un hallazgo coincide con una decisión por (regla, ruta) pero no por huella ni por `key`, `validate` emite `AVISO: posible decisión no aplicada (<huella aprobada>)`. La skill `reaudit` pregunta al usuario, en la misma conversación, si extiende la decisión con `decide --finding <nuevo id>`. El usuario resuelve con una pregunta, sin otra ronda del integrador.
4. Pruebas: el caso e pasaría a "no bloquea" solo con los puntos 2 o 3. `test_p4_new_case_of_same_rule_in_same_file_is_not_silenced` debe seguir pasando.

## Motivo

Mantiene el principio de P4 (nunca se silencia en silencio un caso distinto) y evita que una diferencia de cita del juez reabra el ciclo.
