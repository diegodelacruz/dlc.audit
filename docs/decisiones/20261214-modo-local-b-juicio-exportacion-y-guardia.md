# 2026-12-14 B Juicio local con exportación por blobs y guardia del repositorio del usuario

Estado: aceptada. Origen: respuesta del responsable del proyecto a los Bloques 0 y 1 (2026-12-14).

## Contexto
El subagente de juicio lee archivos con herramientas de disco. En modo local, el repositorio del usuario no debe quedar expuesto como entrada de juicio ni modificarse.

## Decisión
- El subagente de juicio recibe **solo** la ruta de la exportación por blobs (D-02). Nunca la ruta del repositorio del usuario.
- La guardia (guardia.py) toma una instantánea antes y después del juicio de:
  - el repositorio del usuario: `git status --porcelain` y la punta de todas las ramas locales;
  - dlc.audit: estado de git.
- Cualquier diferencia rechaza la ronda.

## Motivo
Aislar el juicio y demostrar que no tocó nada.

## Consecuencias
- La guardia actual (guardia.py:17-22) se amplía a las ramas del repo del usuario.
