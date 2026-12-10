#!/usr/bin/env python3
"""Validate the evidence-backed intermediate biological graph (stdlib only)."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

ENTITY_TYPES = {
    "gene", "rna", "transcript", "protein", "complex", "receptor", "ligand",
    "enzyme", "small_molecule", "metabolite", "drug", "cell_type", "tissue",
    "organ", "compartment", "biological_process", "phenotype", "outcome",
    "process", "other"
}
RELATION_TYPES = {
    "activation", "inhibition", "binding", "association", "phosphorylation",
    "dephosphorylation", "ubiquitination", "cleavage", "degradation",
    "transcriptional_activation", "transcriptional_repression", "catalysis",
    "recruitment", "transport", "translocation", "secretion", "uptake",
    "internalization", "dependency", "other"
}
SIGNS = {"positive", "negative", "neutral", "not_applicable", "unknown"}
DIRECTIONS = {"directed", "undirected", "unresolved"}
MODIFICATION_TYPES = {
    "phosphorylation", "dephosphorylation", "ubiquitination", "cleavage"
}
MOVEMENT_TYPES = {"transport", "translocation", "secretion", "uptake", "internalization"}

def _nonempty(value):
    return isinstance(value, str) and bool(value.strip())

def validate_graph(data):
    errors, warnings = [], []
    if not isinstance(data, dict):
        return ["root must be a JSON object"], warnings
    for key in ("schema_version", "case_id", "sources", "compartments", "entities", "interactions", "unresolved_items"):
        if key not in data:
            errors.append(f"missing required top-level field: {key}")
    if data.get("schema_version") != "1.0":
        errors.append("schema_version must be '1.0'")
    if not _nonempty(data.get("case_id")):
        errors.append("case_id must be a non-empty string")

    for key in ("sources", "compartments", "entities", "interactions", "unresolved_items"):
        if key in data and not isinstance(data[key], list):
            errors.append(f"{key} must be an array")
    if errors and any(not isinstance(data.get(k), list) for k in ("sources", "compartments", "entities", "interactions", "unresolved_items")):
        return errors, warnings

    def unique_index(items, id_key, label):
        index = {}
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                errors.append(f"{label}[{i}] must be an object")
                continue
            ident = item.get(id_key)
            if not _nonempty(ident):
                errors.append(f"{label}[{i}] missing non-empty {id_key}")
            elif ident in index:
                errors.append(f"duplicate {id_key}: {ident}")
            else:
                index[ident] = item
        return index

    sources = unique_index(data.get("sources", []), "source_id", "sources")
    compartments = unique_index(data.get("compartments", []), "compartment_id", "compartments")
    entities = unique_index(data.get("entities", []), "entity_id", "entities")
    interactions = unique_index(data.get("interactions", []), "interaction_id", "interactions")

    for sid, src in sources.items():
        if not _nonempty(src.get("filename")):
            errors.append(f"source {sid}: filename is required")
        if not _nonempty(src.get("source_type")):
            errors.append(f"source {sid}: source_type is required")

    def check_evidence(owner, label):
        ev = owner.get("evidence")
        if not isinstance(ev, dict):
            errors.append(f"{label}: evidence must be an object")
            return
        for field in ("source_id", "locator", "excerpt"):
            if not _nonempty(ev.get(field)):
                errors.append(f"{label}: evidence.{field} must be a non-empty string")
        if _nonempty(ev.get("source_id")) and ev["source_id"] not in sources:
            errors.append(f"{label}: evidence references unknown source_id {ev['source_id']}")

    for eid, ent in entities.items():
        if not _nonempty(ent.get("label")):
            errors.append(f"entity {eid}: label is required")
        estatus = ent.get("resolution_status", "resolved")
        if estatus not in {"resolved", "ambiguous", "unresolved"}:
            errors.append(f"entity {eid}: invalid resolution_status {estatus!r}")
        elif estatus != "resolved":
            warnings.append(f"entity {eid}: identity is {estatus}; review before figure use")
        et = ent.get("entity_type")
        if et not in ENTITY_TYPES:
            errors.append(f"entity {eid}: unsupported entity_type {et!r}")
        comp = ent.get("compartment_id")
        if comp not in (None, "", "not_specified") and comp not in compartments:
            errors.append(f"entity {eid}: unknown compartment_id {comp!r}")
        check_evidence(ent, f"entity {eid}")

    # Two different nodes with the same displayed text are visually ambiguous
    # even when their IDs differ, so this is surfaced instead of drawn silently.
    seen_labels = {}
    for eid, ent in entities.items():
        key = (str(ent.get("label", "")).strip().lower(), ent.get("compartment_id") or "")
        seen_labels.setdefault(key, []).append(eid)
    for (label, _comp), owners in seen_labels.items():
        if label and len(owners) > 1:
            warnings.append(f"entities {owners} share the display label {label!r}; disambiguate before drawing")

    # Optional style fills must stay a simple string; the legend check in
    # validate_svg.py then proves the legend matches what is drawn.
    for eid, ent in entities.items():
        style = ent.get("style")
        if style is not None and not isinstance(style, dict):
            errors.append(f"entity {eid}: style must be an object")
    legend = data.get("legend")
    entries = []
    if isinstance(legend, dict):
        entries = legend.get("entries") or []
        if legend.get("entries") is not None and not isinstance(legend.get("entries"), list):
            errors.append("legend.entries must be an array")
    elif isinstance(legend, list):
        entries = legend
    elif legend is not None:
        errors.append("legend must be an object or an array")
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            errors.append(f"legend[{i}] must be an object")
            continue
        if not _nonempty(entry.get("label")):
            errors.append(f"legend[{i}]: label is required")
        fill = entry.get("fill")
        if fill is not None and not (isinstance(fill, str) and fill.startswith("#") and len(fill) in (4, 7)):
            errors.append(f"legend[{i}]: fill must be a hex colour such as #2c7bb6")

    for iid, edge in interactions.items():
        subj, obj = edge.get("subject_id"), edge.get("object_id")
        if subj not in entities:
            errors.append(f"interaction {iid}: unknown subject_id {subj!r}")
        if obj not in entities:
            errors.append(f"interaction {iid}: unknown object_id {obj!r}")
        if subj == obj:
            warnings.append(f"interaction {iid}: self-loop; confirm source explicitly supports it")
        rtype = edge.get("relation_type")
        direction = edge.get("directionality")
        sign = edge.get("regulatory_sign")
        if rtype not in RELATION_TYPES:
            errors.append(f"interaction {iid}: unsupported relation_type {rtype!r}")
        if direction not in DIRECTIONS:
            errors.append(f"interaction {iid}: directionality must be one of {sorted(DIRECTIONS)}")
        if sign not in SIGNS:
            errors.append(f"interaction {iid}: regulatory_sign must be one of {sorted(SIGNS)}")
        check_evidence(edge, f"interaction {iid}")

        # Unresolved interactions are retained for review but are never rendered.
        # Do not force an uncertain relation into a directed/undirected category.
        if direction != "unresolved":
            if rtype in {"activation", "transcriptional_activation"} and (direction != "directed" or sign != "positive"):
                errors.append(f"interaction {iid}: {rtype} requires directed + positive")
            if rtype in {"inhibition", "transcriptional_repression"} and (direction != "directed" or sign != "negative"):
                errors.append(f"interaction {iid}: {rtype} requires directed + negative")
        if rtype in {"binding", "association"} and direction != "undirected":
            errors.append(f"interaction {iid}: {rtype} must be undirected; use a distinct relation for directed processes")
        if rtype in MOVEMENT_TYPES:
            if direction != "directed":
                errors.append(f"interaction {iid}: {rtype} requires directed movement")
            fc, tc = edge.get("from_compartment"), edge.get("to_compartment")
            if not _nonempty(fc) or not _nonempty(tc):
                errors.append(f"interaction {iid}: {rtype} requires from_compartment and to_compartment")
            else:
                for c in (fc, tc):
                    if c not in compartments:
                        errors.append(f"interaction {iid}: unknown movement compartment {c!r}")
        if rtype in MODIFICATION_TYPES and sign in {"positive", "negative"} and not _nonempty(edge.get("functional_effect_evidence")):
            errors.append(f"interaction {iid}: {rtype} cannot carry positive/negative regulatory sign without functional_effect_evidence")
        status = edge.get("resolution_status", "resolved")
        if status not in {"resolved", "ambiguous", "unresolved"}:
            errors.append(f"interaction {iid}: invalid resolution_status {status!r}")
        if direction == "unresolved" or status != "resolved":
            warnings.append(f"interaction {iid}: unresolved/ambiguous item; it will not be rendered")
        if direction == "undirected" and rtype not in {"binding", "association"}:
            warnings.append(f"interaction {iid}: undirected {rtype}; confirm this is supported by the source")
        if direction == "directed" and rtype in {"binding", "association"}:
            errors.append(f"interaction {iid}: binding/association cannot be represented as directed; specify the actual directed process")

    return errors, warnings

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("graph", type=Path)
    ap.add_argument("--report", type=Path, help="write JSON validation report")
    args = ap.parse_args()
    try:
        data = json.loads(args.graph.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"ERROR: cannot read graph JSON: {exc}", file=sys.stderr)
        return 2
    errors, warnings = validate_graph(data)
    report = {"graph": str(args.graph), "valid": not errors, "errors": errors, "warnings": warnings}
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for w in warnings:
        print("WARNING:", w)
    for e in errors:
        print("ERROR:", e)
    if not errors:
        print(f"PASS: graph structure valid; {len(data.get('entities', []))} entities, {len(data.get('interactions', []))} interactions")
        return 0
    print(f"FAIL: {len(errors)} error(s), {len(warnings)} warning(s)")
    return 1

if __name__ == "__main__":
    raise SystemExit(main())
