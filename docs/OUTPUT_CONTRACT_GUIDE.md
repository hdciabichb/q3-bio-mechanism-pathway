# Output contract handling

The case-specific `output_contract` supplied at runtime is authoritative.
This package's intermediate graph schema is not a replacement for it.

## Sequence

1. Parse `/input/case.json`.
2. Inspect the exact `output_contract` object and any accompanying schema.
3. Create a contract-shaped skeleton (locate `SKILL_DIR` as in `SKILL.md` §3):
   `"$PY" "$SKILL_DIR/scripts/contract_result.py" skeleton --case /input/case.json --out /app/output/result.json --notes /app/work/result_todo.md`
4. Fill values only from actual artifacts and actual evidence; the skeleton
   leaves unknown values as `null` on purpose.
5. Validate syntax and structure:
   `"$PY" "$SKILL_DIR/scripts/contract_result.py" check --case /input/case.json --result /app/output/result.json`
6. Before finishing, run the strict check, which also rejects leftover
   `null`/placeholder values:
   `"$PY" "$SKILL_DIR/scripts/contract_result.py" check --case /input/case.json --result /app/output/result.json --strict`
7. Keep the intermediate graph and validation reports in the work directory
   unless the case contract explicitly asks for them as output artifacts.

## Contract shapes understood

- JSON-Schema-like `{"properties": {...}, "required": [...]}`;
- `{"required": ["case_id", "status", ...]}` without `properties`: the listed
  names are the fields (the `required` key is **not** treated as a field name);
- a `{"fields": [{"name": ..., "type": ...}, ...]}` list;
- a plain `name -> spec` mapping;
- a bare list of field names, e.g.
  `["case_id", "status", "editable_source", "export_artifact",
  "content_map", "compliance_checks", "exceptions"]`: every listed name becomes
  a top-level key of the skeleton (value `null`), and the checker requires each
  key to be present and non-null under `--strict`;
- a prose (string) contract: reported as `shape: prose`. Field names are **not
  invented**; the notes file lists the identifiers the prose mentions so they
  can be mirrored by hand, and the check prints `PASS (limited)` saying that
  only `case_id` was verified.

Unknown shapes are copied as null-valued keys and reported as `shape: opaque`;
the checker then verifies presence, the exact `case_id` and placeholder removal,
but cannot verify per-field types it never saw.

## What `--strict` rejects

- a missing contract field;
- a `null`/placeholder value left behind by the skeleton;
- an **empty array or empty object** on a required field, because "exports: []"
  would otherwise pass while the figure had not actually been exported.
  Fields whose emptiness is a legitimate answer — `exceptions`, `warnings`,
  `errors`, `notes`, `conflicts`, `unresolved*`, `limitations` — are exempt.

Never guess required fields or status enums. Never use a generic example result
as an official case result.
