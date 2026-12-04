# 2026-12-04 Regla TRN-011: lenguaje de programación no declarado

Estado: aceptada

## Contexto

Un repositorio puede usar un lenguaje de programación que no declara en su README ni en un manifiesto (`pyproject.toml`, `package.json` o equivalente). Quien lo lee o lo integra no sabe qué lenguajes y herramientas necesita, y el informe no lo decía.

## Decisión

1. **Regla determinista `TRN-011`** en el catálogo `transversal` (aplica a cualquier repositorio, `applies_to: ["*"]`), con el detector `trn_languages` de `dlc_audit/scan.py`.
2. **Detección.** Un lenguaje se reconoce por la extensión de sus archivos (tabla `LANGUAGES` de `scan.py`). Se considera declarado si existe un manifiesto propio del lenguaje en cualquier carpeta, o si el README de la raíz lo nombra. Un hallazgo por lenguaje no declarado.
3. **Severidad por defecto `low`:** es documentación, no bloquea el dictamen. El perfil puede sobrescribirla (`severity_overrides`).
4. **Certeza:** `verified` si no hay README en la raíz (la ausencia es directa); `inferential` si hay README pero no nombra el lenguaje, porque puede declararlo con otras palabras.
5. **Evidencia:** primera línea no vacía de un archivo del lenguaje que no parezca contener una credencial (regla 5 de `AGENTS.md`) y, si no hay README, su ausencia.

## Motivo

Cumple el requisito del usuario de que el informe diga explícitamente cuándo un lenguaje no se declara, con evidencia verificable por `validate` y sin juicio del agente.

## Consecuencias

- Puede añadir observaciones `low` a repositorios que hoy aprueban sin observaciones. El demo pasa a 23 reglas esperadas.
- La tabla de lenguajes y sus patrones está en el código, como el resto de extensiones del escáner. Un lenguaje que no figure en ella no se evalúa. Moverla a parámetros de la regla exigiría ampliar el esquema del catálogo (`docs/contrato-salida.md`).
- La búsqueda en el README es literal: un README que nombra el lenguaje de otra forma produce un falso positivo, marcado como **[Inferencial]**.
