# 2026-12-04 Regla TRN-011: lenguaje de programación no declarado

Estado: aceptada

## Contexto

Un repositorio puede usar un lenguaje de programación que no declara en su README ni en un manifiesto (`pyproject.toml`, `package.json` o equivalente). Quien lo lee o lo integra no sabe qué lenguajes y herramientas necesita, y el informe no lo decía.

## Decisión

1. **Regla determinista `TRN-011`** en el catálogo `transversal` (aplica a cualquier repositorio, `applies_to: ["*"]`), con el detector `trn_languages` de `dlc_audit/scan.py`.
2. **Detección.** Un lenguaje se reconoce por la extensión de sus archivos, según la lista `params.languages` de la regla en el catálogo (versión 1.1.0; en la 1.0.0 estaba en el código). Se considera declarado si existe un manifiesto propio del lenguaje en cualquier carpeta, o si el README de la raíz lo nombra. Un hallazgo por lenguaje no declarado.
3. **Severidad por defecto `low`:** es documentación, no bloquea el dictamen. El perfil puede sobrescribirla (`severity_overrides`).
4. **Certeza:** `verified` si no hay README en la raíz (la ausencia es directa); `inferential` si hay README pero no nombra el lenguaje, porque puede declararlo con otras palabras.
5. **Evidencia:** primera línea no vacía de un archivo del lenguaje que no parezca contener una credencial (regla 5 de `AGENTS.md`) y, si no hay README, su ausencia.

## Motivo

Cumple el requisito del usuario de que el informe diga explícitamente cuándo un lenguaje no se declara, con evidencia verificable por `validate` y sin juicio del agente.

## Consecuencias

- Puede añadir observaciones `low` a repositorios que hoy aprueban sin observaciones. El demo pasa a 23 reglas esperadas.
- Actualización (2026-12-04, decide el responsable del proyecto): la lista de lenguajes pasa al catálogo, campo `params.languages` de `TRN-011` (versión 1.1.0), para que se pueda actualizar sin tocar código. El campo `params` se documenta en `docs/contrato-salida.md` y las condiciones de la regla, con la tabla de lenguajes, en el `README.md`; una prueba exige que la tabla del README coincida con el catálogo. Un lenguaje que no figure en la lista no se evalúa.
- La búsqueda en el README es literal: un README que nombra el lenguaje de otra forma produce un falso positivo, marcado como **[Inferencial]**.
