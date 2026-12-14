# 2026-12-14 D-06 Simulación en modo local con clon local por SHA

Estado: aceptada. Origen: respuesta del responsable del proyecto a los Bloques 0 y 1 (2026-12-14).

## Contexto
`simulate` clona el origen y resuelve ramas en el clon (gitops.py:431-503). En local no debe tocar el repositorio del usuario (L4 y el encargo: sin tocar el checkout).

## Decisión
- Clon `git clone --no-checkout --no-hardlinks -- <ruta> <trabajo/simulations/...>` en carpeta nueva creada por la llamada.
- Base y rama se resuelven a SHA en el repo del usuario (solo lectura). En el clon se trabaja por SHA.
- Base por defecto: `origin/HEAD` si hay remoto. Sin remoto, `--base` es obligatorio; no se asume `main` ni `master`.
- Atraso, conflictos y `merge --no-ff` como hoy.

## Motivo
No escribir en el repo del usuario y no depender de nombres de ramas remotas.

## Consecuencias
- Clonar repos grandes es más lento; aceptable.
