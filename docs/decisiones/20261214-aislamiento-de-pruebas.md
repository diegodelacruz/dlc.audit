# 2026-12-14 Aislamiento de las pruebas independiente del orden de carga

Estado: aceptada. Origen: respuesta del responsable a la verificación de 6b45535 (2026-12-14).

## Contexto
El aislamiento anterior dependía de que el primer módulo de aislamiento (eliminado) se cargara primero, y varias pruebas quitaban `DLC_AUDIT_WORKDIR`, lo que dejaba la suite en la carpeta por defecto del usuario.

## Decisión
- `tests/aislamiento.py` aplica el aislamiento al importarse, una sola vez: fija `DLC_AUDIT_WORKDIR` y redirige `HOME`, `USERPROFILE`, `XDG_STATE_HOME` y `LOCALAPPDATA` a carpetas temporales.
- Todo módulo de prueba hace `from tests import aislamiento` y `aislamiento.comprobar()`, de modo que funciona con `python -m unittest discover -s tests` y con un módulo suelto (`python -m unittest tests.test_x`).
- `tests/test_integrity.py` comprueba que todo módulo de prueba lo importa y lo comprueba.
- `tests/test_zz_aislamiento.py` compara la carpeta por defecto real con la instantánea tomada antes de cambiar el entorno.

## Motivo
La seguridad del usuario no puede depender del orden en que se carguen los módulos ni de que cada prueba se acuerde de restaurar el entorno.

## Consecuencias
- Las pruebas importan `tests` como paquete de espacio de nombres; el comando documentado no cambia.
