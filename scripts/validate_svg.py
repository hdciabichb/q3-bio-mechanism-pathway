#!/usr/bin/env python3
"""Validate SVG structure, graph-to-SVG mapping and legend consistency (stdlib only)."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

SVG_NS = "{http://www.w3.org/2000/svg}"
MODIFICATION_TYPES = {"phosphorylation", "dephosphorylation", "ubiquitination", "cleavage"}


def local(tag):
    return tag.split("}", 1)[-1]


def _num(v):
    try:
        return float(str(v).strip().replace("px", ""))
    except (TypeError, ValueError):
        return None


def path_samples(d, per_curve=18):
    """Absolute M/L/C/Q path -> polyline, enough to test box collisions."""
    import re
    toks = re.findall(r"[MLCQ]|-?\d+(?:\.\d+)?", d or "")
    pts, cur, i = [], None, 0

    def bez(p0, p1, p2, p3, n):
        out = []
        for k in range(1, n + 1):
            t = k / n
            u = 1 - t
            out.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                        u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
        return out

    while i < len(toks):
        c = toks[i]
        i += 1
        try:
            if c == "M" or c == "L":
                cur = (float(toks[i]), float(toks[i + 1]))
                i += 2
                pts.append(cur)
            elif c == "C":
                p1 = (float(toks[i]), float(toks[i + 1]))
                p2 = (float(toks[i + 2]), float(toks[i + 3]))
                p3 = (float(toks[i + 4]), float(toks[i + 5]))
                i += 6
                pts.extend(bez(cur, p1, p2, p3, per_curve))
                cur = p3
            elif c == "Q":
                p1 = (float(toks[i]), float(toks[i + 1]))
                p2 = (float(toks[i + 2]), float(toks[i + 3]))
                i += 4
                for k in range(1, per_curve + 1):
                    t = k / per_curve
                    u = 1 - t
                    pts.append((u * u * cur[0] + 2 * u * t * p1[0] + t * t * p2[0],
                                u * u * cur[1] + 2 * u * t * p1[1] + t * t * p2[1]))
                cur = p2
            else:
                break
        except (IndexError, ValueError):
            break
    return pts


def seg_hits(p, q, rect):
    x0, y0, w, h = rect
    x1, y1 = x0 + w, y0 + h
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for denom, numer in ((-dx, p[0] - x0), (dx, x1 - p[0]),
                         (-dy, p[1] - y0), (dy, y1 - p[1])):
        if denom == 0:
            if numer < 0:
                return False
        else:
            t = numer / denom
            if denom < 0:
                if t > t1:
                    return False
                t0 = max(t0, t)
            else:
                if t < t0:
                    return False
                t1 = min(t1, t)
    return True


def nodes_crossed(points, boxes):
    """Entity boxes a stroke runs through (its own endpoints excluded by caller)."""
    hit = set()
    for i in range(len(points) - 1):
        for eid, r in boxes.items():
            if eid in hit:
                continue
            if seg_hits(points[i], points[i + 1], r):
                hit.add(eid)
    return hit


def validate_svg(svg_path, graph=None, check_crossing=True):
    errors, warnings = [], []
    try:
        root = ET.parse(svg_path).getroot()
    except Exception as exc:
        return [f"SVG XML parse failed: {exc}"], warnings
    if local(root.tag) != "svg":
        errors.append("root element is not <svg>")
    vb = root.get("viewBox")
    if not vb:
        errors.append("root SVG has no viewBox")
    else:
        try:
            vals = [float(x) for x in vb.replace(",", " ").split()]
            if len(vals) != 4 or vals[2] <= 0 or vals[3] <= 0:
                errors.append("root SVG viewBox must contain four values with positive width/height")
            else:
                w = _num(root.get("width"))
                h = _num(root.get("height"))
                if w is not None and abs(w - vals[2]) > 0.5:
                    warnings.append(f"width attribute ({w}) differs from viewBox width ({vals[2]})")
                if h is not None and abs(h - vals[3]) > 0.5:
                    warnings.append(f"height attribute ({h}) differs from viewBox height ({vals[3]})")
        except ValueError:
            errors.append("root SVG viewBox contains non-numeric values")
    ids = {}
    for el in root.iter():
        ident = el.get("id")
        if ident:
            if ident in ids:
                errors.append(f"duplicate SVG id: {ident}")
            ids[ident] = el
        if local(el.tag) in {"script", "foreignObject"}:
            errors.append(f"unsupported/risky SVG element: {local(el.tag)}")
        if local(el.tag) == "image":
            href = el.get("href") or el.get("{http://www.w3.org/1999/xlink}href") or ""
            if href.startswith(("http://", "https://", "data:")):
                errors.append("external or embedded raster image found; "
                              "this package's SVG handoff expects editable vector objects")

    entity_objects, edge_objects = {}, {}
    entity_rects = {}
    for el in root.iter():
        eid = el.get("data-entity-id")
        iid = el.get("data-interaction-id")
        if eid:
            if eid in entity_objects:
                errors.append(f"duplicate data-entity-id: {eid}")
            entity_objects[eid] = el
            rect = None
            for child in el.iter():
                if local(child.tag) == "rect" and child.get("x") is not None:
                    rect = child
                    break
            if rect is not None:
                vals = [_num(rect.get(k)) for k in ("x", "y", "width", "height")]
                if all(v is not None for v in vals):
                    entity_rects[eid] = (vals[0], vals[1], vals[2], vals[3])
        if iid:
            if iid in edge_objects:
                errors.append(f"duplicate data-interaction-id: {iid}")
            edge_objects[iid] = el
            if not el.get("data-source-id") or not el.get("data-target-id"):
                errors.append(f"edge {iid} missing data-source-id/data-target-id")

    if check_crossing and entity_rects:
        for iid, el in edge_objects.items():
            src, tgt = el.get("data-source-id"), el.get("data-target-id")
            others = {k: (v[0] - 1, v[1] - 1, v[2] + 2, v[3] + 2)
                      for k, v in entity_rects.items() if k not in {src, tgt}}
            pts = path_samples(el.get("d", ""))
            crossed = nodes_crossed(pts, others)
            if crossed:
                errors.append(f"edge {iid} ({src}->{tgt}) is drawn through "
                              f"{', '.join(sorted(crossed))}: the reader cannot tell "
                              f"which node the stroke belongs to")

    # every entity group must actually carry readable, non-empty text
    for eid, group in entity_objects.items():
        texts = [t for t in group.iter() if local(t.tag) == "text"]
        if not texts:
            errors.append(f"entity {eid}: no <text> label; the node would be unreadable")
            continue
        if not any((t.text or "").strip() for t in texts):
            errors.append(f"entity {eid}: label text is empty")
        label_text = "".join((t.text or "") for t in texts)
        if label_text.rstrip().endswith("\u2026"):
            warnings.append(f"entity {eid}: label was shortened for layout; verify the full name in the graph")

    if graph is not None:
        graph_entities = {e["entity_id"] for e in graph.get("entities", [])}
        graph_edges = {e["interaction_id"]: e for e in graph.get("interactions", [])
                       if e.get("directionality") != "unresolved"
                       and e.get("resolution_status", "resolved") == "resolved"}
        for eid in sorted(graph_entities - set(entity_objects)):
            errors.append(f"graph entity not represented in SVG: {eid}")
        for eid in sorted(set(entity_objects) - graph_entities):
            errors.append(f"SVG entity absent from graph: {eid}")
        for iid in sorted(set(graph_edges) - set(edge_objects)):
            errors.append(f"resolved graph interaction not represented in SVG: {iid}")
        for iid in sorted(set(edge_objects) - set(graph_edges)):
            errors.append(f"SVG interaction absent from resolved graph: {iid}")

        for iid, el in edge_objects.items():
            if iid not in graph_edges:
                continue
            edge = graph_edges[iid]
            if el.get("data-source-id") != edge.get("subject_id"):
                errors.append(f"edge {iid}: SVG source does not match graph")
            if el.get("data-target-id") != edge.get("object_id"):
                errors.append(f"edge {iid}: SVG target does not match graph")
            marker = el.get("marker-end", "")
            dash = el.get("stroke-dasharray", "")
            rtype = edge.get("relation_type")
            sign = edge.get("regulatory_sign")
            functional = bool(str(edge.get("functional_effect_evidence") or "").strip())
            if edge.get("directionality") == "undirected":
                if marker:
                    errors.append(f"edge {iid}: undirected relationship must not have an arrow marker")
                continue
            if rtype in {"inhibition", "transcriptional_repression"}:
                if "tbar" not in marker:
                    errors.append(f"edge {iid}: inhibitory relationship must terminate with a T-bar")
            elif rtype in MODIFICATION_TYPES:
                # a modification never borrows the plain activation arrow unless
                # the graph records a functional effect for it
                if sign == "negative" and functional:
                    if "tbar" not in marker:
                        errors.append(f"edge {iid}: negative modification must end in a T-bar, not an activation arrow")
                elif sign == "positive" and functional:
                    if "arrowhead" not in marker:
                        errors.append(f"edge {iid}: positive modification must show a directed arrowhead")
                elif "openarrow" not in marker:
                    errors.append(f"edge {iid}: modification without functional evidence must use the open "
                                  f"modification arrowhead (an activation arrow would claim regulation)")
                if not dash:
                    errors.append(f"edge {iid}: modification must be drawn dashed so it stays "
                                  f"distinguishable from regulation")
            else:
                if "arrowhead" not in marker:
                    errors.append(f"edge {iid}: directed {rtype} relationship must show direction (arrowhead)")
                if dash:
                    warnings.append(f"edge {iid}: directed {rtype} is dashed; dashes are reserved for modifications")

        # legend must match the encodings that are actually used
        legend = graph.get("legend")
        entries = []
        if isinstance(legend, dict):
            entries = legend.get("entries") or []
        elif isinstance(legend, list):
            entries = legend
        if entries:
            used = set()
            for group in entity_objects.values():
                for rect in group.iter():
                    if local(rect.tag) == "rect" and rect.get("fill"):
                        used.add(rect.get("fill").strip().lower())
            legend_fills = {(e.get("fill") or "").strip().lower() for e in entries if e.get("fill")}
            for fill in sorted(legend_fills - used):
                errors.append(f"legend colour {fill} is defined but not used by any entity")
            for fill in sorted(used - legend_fills - {"none", "#eef4ff", "#f2f4f7", ""}):
                errors.append(f"entity fill {fill} is not covered by the legend")
        elif any((e.get("style") or {}).get("fill") for e in graph.get("entities", [])):
            warnings.append("entities carry fill encodings but the graph defines no legend")

    if not entity_objects:
        warnings.append("no graph-mapped entity objects found")
    if not edge_objects:
        warnings.append("no graph-mapped interaction objects found")
    return errors, warnings


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("svg", type=Path)
    ap.add_argument("--graph", type=Path)
    ap.add_argument("--report", type=Path)
    ap.add_argument("--no-crossing-check", action="store_true",
                    help="skip the node-crossing check (only for a dense figure where "
                         "no clean route exists; record the exception in result.json)")
    a = ap.parse_args()
    graph = None
    if a.graph:
        try:
            graph = json.loads(a.graph.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"ERROR: cannot read graph JSON: {exc}", file=sys.stderr)
            return 2
    errors, warnings = validate_svg(a.svg, graph, check_crossing=not a.no_crossing_check)
    report = {"svg": str(a.svg), "graph": str(a.graph) if a.graph else None,
              "crossing_check": not a.no_crossing_check,
              "valid": not errors, "errors": errors, "warnings": warnings}
    if a.report:
        a.report.parent.mkdir(parents=True, exist_ok=True)
        a.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for w in warnings:
        print("WARNING:", w)
    for e in errors:
        print("ERROR:", e)
    if errors:
        print(f"FAIL: {len(errors)} error(s)")
        return 1
    print(f"PASS: SVG XML, graph mapping and legend checks passed "
          f"({len(errors)} errors, {len(warnings)} warnings)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
