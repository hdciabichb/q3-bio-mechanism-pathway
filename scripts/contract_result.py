#!/usr/bin/env python3
"""Create or check ``result.json`` against the case's own ``output_contract``.

Two modes, both offline and stdlib-only:

``skeleton``
    Read the case file, keep ``case_id`` and emit a structurally valid
    ``result.json`` in which every declared field exists but every unknown value
    is ``null`` (or ``[]`` / ``{}``). Nothing is invented: a null means "not yet
    established from evidence", and ``--strict`` will refuse to pass it.

``check``
    Verify that a finished ``result.json`` still carries the original
    ``output_contract`` fields, the exact ``case_id``, the declared types, the
    allowed enum values and, with ``--strict``, that no placeholder is left.

The contract is read with a few common shapes accepted (JSON-Schema-like
``properties``, a ``required`` list without ``properties``, a ``fields`` list, a
plain name -> spec mapping, or a bare list of field names) because the real
challenge contract is only known at run time. A prose (string) contract is
reported as ``shape: prose`` and the check says explicitly that it only verified
``case_id`` instead of pretending to have checked fields it never saw.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PLACEHOLDER_STRINGS = {"", "todo", "tbd", "unknown", "n/a", "null", "none"}
# A required field that is legitimately empty ("no exceptions were raised").
# Every other required field must carry real content under --strict, otherwise
# an empty list/dict would sail through and "strict" would mean nothing.
MAY_BE_EMPTY = {"exceptions", "exception", "warnings", "errors", "notes", "conflicts",
                "unresolved", "unresolved_items", "limitations", "issues", "todo"}


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def find_contract(case: dict):
    for key in ("output_contract", "outputContract", "contract"):
        val = case.get(key)
        if isinstance(val, (dict, list)):
            return val, key
        if isinstance(val, str) and val.strip():
            return val, key
    return None, None


def find_case_id(case: dict):
    for key in ("case_id", "caseId", "id", "case"):
        val = case.get(key)
        if isinstance(val, str) and val.strip():
            return val
    return None


def _empty_container(value):
    return (isinstance(value, list) and not value) or (isinstance(value, dict) and not value)


def _null_for(spec):
    if isinstance(spec, dict):
        t = spec.get("type")
        if t == "array" or isinstance(spec.get("items"), dict):
            return []
        if t == "object" or isinstance(spec.get("properties"), dict):
            base = {k: _null_for(v) for k, v in (spec.get("properties") or {}).items()}
            for req in spec.get("required") or []:
                base.setdefault(req, None)
            return base
        if t in {"integer", "number"}:
            return None
        if t == "boolean":
            return None
        if isinstance(spec.get("enum"), list) and spec["enum"]:
            return None
        return None
    if isinstance(spec, list):
        return []
    return None


def skeleton(contract):
    """Best-effort structural mirror of the contract with null values."""
    shape = "opaque"
    out = {}
    if isinstance(contract, str):
        # prose contract: field names are not machine-readable, so nothing is
        # invented. The checker reports that it verified only ``case_id``.
        return out, "prose"
    if isinstance(contract, dict):
        props = contract.get("properties")
        if isinstance(props, dict):
            shape = "json-schema"
            out = {k: _null_for(v) for k, v in props.items()}
            for req in contract.get("required") or []:
                out.setdefault(req, None)
            return out, shape
        req = contract.get("required")
        if isinstance(req, list) and req and all(isinstance(x, str) for x in req):
            # {"required": [...], ...} without properties: those names are the
            # fields. Treating the keys themselves as fields produced a result
            # demanding a literal "required" key, which fails a correct result.
            shape = "required-list"
            for name in req:
                out[name] = None
            opt = contract.get("optional")
            if isinstance(opt, list):
                for name in opt:
                    if isinstance(name, str):
                        out.setdefault(name, None)
            return out, shape
        fields = contract.get("fields")
        if isinstance(fields, list):
            shape = "fields-list"
            for f in fields:
                if isinstance(f, dict) and isinstance(f.get("name"), str):
                    out[f["name"]] = _null_for(f)
                elif isinstance(f, str):
                    out[f] = None
            return out, shape
        if contract and all(isinstance(v, (dict, str, list)) for v in contract.values()):
            shape = "name-spec-map"
            for k, v in contract.items():
                out[k] = _null_for(v) if not isinstance(v, str) else None
                if isinstance(v, str) and v.strip():
                    # a literal default / description rather than a type
                    out.setdefault(k, None)
            return out, shape
    if isinstance(contract, list):
        # e.g. "output_contract": ["case_id", "status", "editable_source", ...]
        shape = "field-name-list"
        out = {str(item): None for item in contract
               if isinstance(item, str) and item.strip()}
        return out, shape
    return out, shape


def contract_field_hints(prose: str):
    """Field names mentioned in a prose contract, for the notes file only."""
    names = re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", prose)
    seen, out = set(), []
    for n in names:
        low = n.lower()
        if low in seen or low in {"the", "and", "must", "json", "output", "include", "with"}:
            continue
        seen.add(low)
        if "_" in n or low in {"case_id", "status", "figure", "exports", "legend"}:
            out.append(n)
    return out[:24]


def check_types(name, value, spec, errors, warnings, strict, path="$"):
    if isinstance(spec, dict):
        stype = spec.get("type")
        enum = spec.get("enum")
        if stype == "object" or isinstance(spec.get("properties"), dict):
            if not isinstance(value, dict):
                errors.append(f"{path}.{name}: expected object, got {type(value).__name__}")
                return
            props = spec.get("properties") or {}
            for req in spec.get("required") or []:
                if req not in value:
                    errors.append(f"{path}.{name}: missing required field {req!r}")
            for k, sub in props.items():
                if k in value:
                    check_types(k, value[k], sub, errors, warnings, strict, f"{path}.{name}")
        elif stype == "array" or isinstance(spec.get("items"), dict):
            if not isinstance(value, list):
                errors.append(f"{path}.{name}: expected array, got {type(value).__name__}")
            else:
                items = spec.get("items") or {}
                if isinstance(items, dict) and (items.get("properties") or items.get("required")
                                                or items.get("type") == "object"):
                    for idx, item in enumerate(value):
                        if not isinstance(item, dict):
                            errors.append(f"{path}.{name}[{idx}]: expected an object")
                            continue
                        for req in items.get("required") or []:
                            if req not in item:
                                errors.append(f"{path}.{name}[{idx}]: missing required field {req!r}")
                        for k, sub in (items.get("properties") or {}).items():
                            if k in item:
                                check_types(k, item[k], sub, errors, warnings, strict,
                                            f"{path}.{name}[{idx}]")
        elif stype in {"string", "integer", "number", "boolean"}:
            if value is None:
                # an unfilled skeleton slot: reported by the strict check below,
                # not treated as a type violation here
                pass
            else:
                py = {"string": str, "integer": int, "number": (int, float), "boolean": bool}[stype]
                if not isinstance(value, py) or (stype in {"integer", "number"} and isinstance(value, bool)):
                    errors.append(f"{path}.{name}: expected {stype}, got {type(value).__name__}")
        if enum and value is not None and value not in enum:
            errors.append(f"{path}.{name}: {value!r} is not one of {enum}")
    if strict:
        if value is None:
            errors.append(f"{path}.{name}: still null (placeholder) in strict mode")
        elif isinstance(value, str) and value.strip().lower().rstrip(".") in PLACEHOLDER_STRINGS:
            errors.append(f"{path}.{name}: still a placeholder string {value!r}")
        elif _empty_container(value) and name not in MAY_BE_EMPTY:
            errors.append(f"{path}.{name}: required field is an empty "
                          f"{'array' if isinstance(value, list) else 'object'} — nothing was filled in")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="mode", required=True)

    sk = sub.add_parser("skeleton", help="write a contract-shaped result.json with null values")
    sk.add_argument("--case", type=Path, required=True)
    sk.add_argument("--out", type=Path, required=True)
    sk.add_argument("--notes", type=Path, help="write a list of fields that still need evidence")
    sk.add_argument("--report", type=Path)

    ck = sub.add_parser("check", help="validate a finished result.json against the contract")
    ck.add_argument("--case", type=Path, required=True)
    ck.add_argument("--result", type=Path, required=True)
    ck.add_argument("--strict", action="store_true", help="fail on null/placeholder values")
    ck.add_argument("--report", type=Path)

    a = ap.parse_args()

    try:
        case = load_json(a.case)
    except Exception as exc:
        print(f"ERROR: cannot read case file: {exc}", file=sys.stderr)
        return 2
    contract, contract_key = find_contract(case)
    if contract is None:
        print("ERROR: no output_contract found in the case file; refusing to invent one.", file=sys.stderr)
        return 2
    case_id = find_case_id(case)
    if not case_id:
        print("ERROR: no case_id found in the case file.", file=sys.stderr)
        return 2

    if a.mode == "skeleton":
        body, shape = skeleton(contract)
        result = {"case_id": case_id}
        result.update({k: v for k, v in body.items() if k != "case_id"})
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        pending = sorted(result.keys())
        if a.notes:
            a.notes.parent.mkdir(parents=True, exist_ok=True)
            lines = [f"# Fields to fill from evidence ({shape})", ""]
            lines += [f"- `{k}`" for k in pending if k != "case_id"]
            if shape == "prose":
                hints = contract_field_hints(str(contract))
                lines += ["", "## Field names mentioned in the prose contract (verify by hand)", ""]
                lines += [f"- `{h}`" for h in hints] or ["- (none detected)"]
            a.notes.write_text("\n".join(lines) + "\n", encoding="utf-8")
        report = {"mode": "skeleton", "contract_key": contract_key, "shape": shape,
                  "case_id": case_id, "out": str(a.out), "fields": pending}
        if a.report:
            a.report.parent.mkdir(parents=True, exist_ok=True)
            a.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"skeleton written: {a.out} ({len(pending)} top-level fields, contract shape={shape})")
        if shape == "prose":
            print("WARNING: the contract is prose, not a machine-readable schema; field names were "
                  "NOT invented. Mirror the fields named in the task and expect the check to verify "
                  "only case_id.")
        print("values are null on purpose: fill them only from the supplied sources and actual artifacts")
        return 0

    try:
        result = load_json(a.result)
    except Exception as exc:
        print(f"ERROR: cannot read result.json: {exc}", file=sys.stderr)
        return 2
    errors, warnings = [], []
    if not isinstance(result, dict):
        print("ERROR: result.json must be a JSON object", file=sys.stderr)
        return 2
    rid = result.get("case_id")
    if rid != case_id:
        errors.append(f"case_id mismatch: result has {rid!r}, case declares {case_id!r}")

    body, shape = skeleton(contract)
    props = {}
    if isinstance(contract, dict) and isinstance(contract.get("properties"), dict):
        props = contract["properties"]
    for key, spec in body.items():
        if key == "case_id":
            continue
        if key not in result:
            errors.append(f"missing contract field: {key}")
            continue
        if key in props:
            check_types(key, result[key], props[key], errors, warnings, a.strict)
        elif a.strict:
            if result[key] is None:
                errors.append(f"{key}: still null (placeholder) in strict mode")
            elif _empty_container(result[key]) and key not in MAY_BE_EMPTY:
                errors.append(f"{key}: required field is an empty "
                              f"{'array' if isinstance(result[key], list) else 'object'} — nothing was filled in")
    extra = sorted(set(result) - set(body) - {"case_id"})
    if extra:
        warnings.append(f"fields not in the contract (allowed only if the contract permits them): {extra}")

    report = {"mode": "check", "strict": a.strict, "contract_shape": shape, "case_id": case_id,
              "limited": shape == "prose", "valid": not errors, "errors": errors, "warnings": warnings}
    if a.report:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        a.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for w in warnings:
        print("WARNING:", w)
    for e in errors:
        print("ERROR:", e)
    if errors:
        print(f"FAIL: {len(errors)} contract problem(s)")
        return 1
    if shape == "prose":
        print("PASS (limited): the contract is prose, so only the exact case_id could be "
              "verified; check every field named in task.md by hand and say so in result.json.")
        return 0
    print(f"PASS: result.json matches the case contract ({shape}, strict={a.strict})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
