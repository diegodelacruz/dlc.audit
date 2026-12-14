# Cobertura por dominio

Tabla de las reglas vigentes de `rules/*.json`: dominio, detector o método de evaluación y pruebas que las cubren. La prueba `tests/test_cobertura.py` falla si una regla del catálogo no aparece aquí, si el dominio o el método no coinciden con el catálogo, o si una fila cita una prueba inexistente.

- **Detector:** regla determinista; la evalúa `scan` (`dlc_audit/scan.py`).
- **Juicio:** regla evaluada por el agente con evidencia literal (procedimiento en `skills/audit-repo/references/evaluacion-juicio.md`). Ninguna prueba automatizada evalúa el criterio; solo se comprueba que `scan` las deja `pending` para que no se omitan.
- La columna de pruebas es un índice de los archivos de `tests/` que ejercitan la regla (por su id o por su detector). No mide cobertura de líneas **[Inferencial]**.

Al añadir o versionar una regla, añade su fila en el mismo cambio.

| Regla | Dominio | Detector o método | Pruebas |
|---|---|---|---|
| `TRN-001` | `transversal` | `secrets` | `test_audit.py`, `test_hardening.py`, `test_h02_placeholders.py` (placeholders solo por valor completo, versión 1.1.0) |
| `TRN-002` | `transversal` | `readme` | `test_rules_catalog.py` |
| `TRN-003` | `transversal` | `changelog` | `test_audit.py` |
| `TRN-004` | `transversal` | `gitignore` | `test_audit.py`, `test_closing.py` |
| `TRN-005` | `transversal` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_audit.py`, `test_cobertura.py` |
| `TRN-006` | `transversal` | `tests_ci` | `test_audit.py`, `test_javascript.py` |
| `TRN-007` | `transversal` | `large_files` | `test_audit.py`, `test_trn007_cierre.py` |
| `TRN-008` | `transversal` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_rules_catalog.py`, `test_cobertura.py` |
| `TRN-009` | `transversal` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_rules_catalog.py`, `test_cobertura.py` |
| `TRN-010` | `transversal` | `trn_links` | `test_validacion_estructura.py` |
| `TRN-011` | `transversal` | `trn_languages` | `test_lenguaje_no_declarado.py`, `test_demo.py` |
| `SKL-001` | `skills-agentes` | `skl_frontmatter` | `test_audit.py`, `test_rules_catalog.py` |
| `SKL-002` | `skills-agentes` | `skl_name` | `test_audit.py` |
| `SKL-003` | `skills-agentes` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_audit.py`, `test_rules_catalog.py`, `test_cobertura.py` |
| `SKL-004` | `skills-agentes` | `skl_desc_length` | `test_rules_catalog.py` |
| `SKL-005` | `skills-agentes` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_cobertura.py` |
| `SKL-006` | `skills-agentes` | `skl_agent_tools` | `test_audit.py` |
| `SKL-007` | `skills-agentes` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_cobertura.py` |
| `SKL-008` | `skills-agentes` | `skl_permissions` | `test_audit.py`, `test_rules_catalog.py` |
| `SKL-009` | `skills-agentes` | `skl_length` | `test_rules_catalog.py` |
| `SKL-010` | `skills-agentes` | `skl_links` | `test_audit.py` |
| `SKL-011` | `skills-agentes` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_cobertura.py` |
| `SKL-012` | `skills-agentes` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_cobertura.py` |
| `SKL-013` | `skills-agentes` | `skl_reserved_names` | `test_rules_catalog.py` |
| `SKL-014` | `skills-agentes` | `skl_xml_tags` | `test_rules_catalog.py` |
| `SKL-015` | `skills-agentes` | `skl_unknown_fields` | `test_rules_catalog.py` |
| `SKL-016` | `skills-agentes` | `skl_bypass` | `test_rules_catalog.py` |
| `SKL-017` | `skills-agentes` | `skl_agents_md` | `test_validacion_estructura.py`, `test_demo.py` |
| `SQL-001` | `sql-plsql` | `sql_indent` | `test_audit.py` |
| `SQL-002` | `sql-plsql` | `sql_case` | `test_audit.py` |
| `SQL-003` | `sql-plsql` | `sql_commas` | `test_audit.py` |
| `SQL-004` | `sql-plsql` | `sql_where` | `test_audit.py` |
| `SQL-005` | `sql-plsql` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_audit.py`, `test_cobertura.py` |
| `SQL-006` | `sql-plsql` | `sql_dynamic` | `test_audit.py` |
| `SQL-007` | `sql-plsql` | `sql_when_others` | `test_audit.py` |
| `SQL-008` | `sql-plsql` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_cobertura.py` |
| `SQL-009` | `sql-plsql` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_cobertura.py` |
| `SQL-010` | `sql-plsql` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_cobertura.py` |
| `SQL-011` | `sql-plsql` | `sql_select_star` | `test_cobertura.py` |
| `SQL-012` | `sql-plsql` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_cobertura.py` |
| `PYT-001` | `python` | `py_requirements` | `test_audit.py` |
| `PYT-002` | `python` | `py_except` | `test_audit.py` |
| `PYT-003` | `python` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_audit.py`, `test_cobertura.py` |
| `PYT-004` | `python` | `py_sql_interpolation` | `test_audit.py` |
| `PYT-005` | `python` | `py_s3_hardcode` | `test_audit.py` |
| `PYT-006` | `python` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_cobertura.py` |
| `PYT-007` | `python` | `py_dangerous_calls` | `test_audit.py` |
| `PYT-008` | `python` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_validacion_estructura.py`, `test_cobertura.py` |
| `JSS-001` | `javascript` | `js_dynamic_exec` | `test_javascript.py` |
| `JSS-002` | `javascript` | `js_shell_injection` | `test_javascript.py` |
| `JSS-003` | `javascript` | `js_deps` | `test_javascript.py` |
| `JSS-004` | `javascript` | `js_weak_random` | `test_javascript.py` |
| `JSS-005` | `javascript` | `js_public_env_secret` | `test_javascript.py` |
| `JSS-006` | `javascript` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_javascript.py`, `test_cobertura.py` |
| `NOD-001` | `node` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_javascript.py`, `test_cobertura.py` |
| `NOD-002` | `node` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_javascript.py`, `test_cobertura.py` |
| `NOD-003` | `node` | `node_cors` | `test_javascript.py` |
| `REA-001` | `react` | `react_dangerous_html` | `test_javascript.py` |
| `REA-002` | `react` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_javascript.py`, `test_cobertura.py` |
| `VUE-001` | `vue` | `vue_v_html` | `test_javascript.py` |
| `NG-001` | `angular` | `angular_bypass` | `test_javascript.py` |
| `NXT-001` | `nextjs` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_javascript.py`, `test_cobertura.py` |
| `STB-001` | `transversal` | `stb_empty_control` | `test_stub_controls.py` |
| `STB-002` | `transversal` | `stb_always_true` | `test_stub_controls.py` |
| `STB-003` | `transversal` | `stb_discarded_result` | `test_stub_controls.py` |
| `STB-004` | `transversal` | `stb_passthrough_middleware` | `test_stub_controls.py` |
| `STB-005` | `transversal` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_stub_controls.py`, `test_cobertura.py` |
| `STB-006` | `transversal` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_stub_controls.py`, `test_cobertura.py` |
| `STB-007` | `transversal` | juicio (subagente `dlc-auditor`; la prueba verifica que `scan` la deja `pending`) | `test_stub_controls.py`, `test_cobertura.py` |
