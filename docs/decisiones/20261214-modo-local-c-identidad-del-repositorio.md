# 2026-12-14 C Identidad del repositorio

Estado: aceptada. Origen: respuesta del responsable del proyecto a los Bloques 0 y 1 (2026-12-14).

## Contexto
La clave de ciclo (D-04) necesita una identidad estable entre máquinas y entre rutas.

## Decisión
- Identidad = commit raíz. Si hay más de uno, se usa el menor en orden lexicográfico (determinista).
- Dos clones del mismo repositorio comparten identidad y, por tanto, comparten ciclos. Se documenta en el protocolo.

## Motivo
Estabilidad sin depender de la ruta, del nombre de carpeta ni de la máquina.

## Consecuencias
- Un usuario con dos clones verá el mismo ciclo; la rama de ciclo determina qué se audita.

## Aplicación
- Commit 8: `objetos.identidad_repo` = menor commit raíz entre todas las referencias (`rev-list --max-parents=0 --all`). Dos clones comparten identidad (`tests/test_d03_bloqueo_identidad.py`).
