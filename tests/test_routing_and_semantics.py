"""Regressions for the 2026-12-10 review pass (scoring-rule defects).

Each test pins one behaviour that a scorer would notice:
* an edge must not be drawn through an unrelated node;
* `not_specified` must not read as "below the nucleus";
* a negative modification must not look like a plain activation arrow;
* the contract helper must fail an empty placeholder and must not reject a
  valid result whose contract is expressed as a `required` list or as prose.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from build_pathway import build_svg, edge_visual  # noqa: E402
from validate_svg import validate_svg, path_samples  # noqa: E402

NS = "{http://www.w3.org/2000/svg}"


def _ent(eid, label, comp, etype="protein"):
    return {"entity_id": eid, "label": label, "entity_type": etype, "compartment_id": comp,
            "evidence": {"source_id": "SRC-1", "locator": "line", "excerpt": "fixture line"}}


def _edge(iid, s, o, rtype="activation", direction="directed", sign="positive", **kw):
    base = {"interaction_id": iid, "subject_id": s, "object_id": o, "relation_type": rtype,
            "directionality": direction, "regulatory_sign": sign,
            "evidence": {"source_id": "SRC-1", "locator": "line", "excerpt": "fixture line"}}
    base.update(kw)
    return base


def _graph(entities, interactions, compartments=None):
    return {"schema_version": "1.0", "case_id": "fixture",
            "sources": [{"source_id": "SRC-1", "filename": "f.txt", "source_type": "fixture"}],
            "compartments": compartments if compartments is not None
            else [{"compartment_id": "CYTO", "label": "Cytosol", "order": 0}],
            "entities": entities, "interactions": interactions, "unresolved_items": []}


def _write(graph, path):
    root, report = build_svg(graph)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
    return root, report


def _crossed_entities(root):
    """Entity ids that some edge stroke runs through (endpoints excluded)."""
    rects = {}
    for g in root.iter(NS + "g"):
        eid = g.get("data-entity-id")
        if eid:
            r = g.find(NS + "rect")
            rects[eid] = (float(r.get("x")), float(r.get("y")),
                          float(r.get("width")), float(r.get("height")))
    bad = {}
    for p in root.iter(NS + "path"):
        iid = p.get("data-interaction-id")
        if not iid:
            continue
        pts = path_samples(p.get("d", ""))
        src, tgt = p.get("data-source-id"), p.get("data-target-id")
        for eid, r in rects.items():
            if eid in (src, tgt):
                continue
            x0, y0, w, h = r
            if any(x0 < x < x0 + w and y0 < y < y0 + h for x, y in pts):
                bad.setdefault(iid, set()).add(eid)
    return bad


class RoutingTests(unittest.TestCase):
    def test_edge_is_rerouted_around_an_intermediate_node(self):
        # A -> B -> C plus a direct A -> C: the direct curve would cut through B.
        graph = _graph(
            [_ent("A", "A", "CYTO"), _ent("B", "B", "CYTO"), _ent("C", "C", "CYTO")],
            [_edge("I1", "A", "B"), _edge("I2", "B", "C"), _edge("I3", "A", "C")],
        )
        with tempfile.TemporaryDirectory() as td:
            svg = Path(td) / "f.svg"
            root, report = _write(graph, svg)
            self.assertEqual(_crossed_entities(root), {})
            self.assertIn("I3", report["rerouted_to_avoid_nodes"])
            self.assertEqual(report["still_crossing_nodes"], [])

    def test_validator_rejects_a_stroke_through_a_node(self):
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="200" viewBox="0 0 400 200">'
            '<g data-entity-id="A"><rect x="10" y="80" width="60" height="40"/><text>A</text></g>'
            '<g data-entity-id="B"><rect x="170" y="80" width="60" height="40"/><text>B</text></g>'
            '<g data-entity-id="C"><rect x="330" y="80" width="60" height="40"/><text>C</text></g>'
            '<path data-interaction-id="I1" data-source-id="A" data-target-id="C" '
            'marker-end="url(#arrowhead)" d="M70,100 L330,100"/></svg>'
        )
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "bad.svg"
            p.write_text(svg, encoding="utf-8")
            errors, _ = validate_svg(p)
            self.assertTrue(any("drawn through B" in e for e in errors), errors)
            # the escape hatch keeps a dense figure deliverable, but only on purpose
            errors2, _ = validate_svg(p, check_crossing=False)
            self.assertEqual(errors2, [])


class CompartmentTests(unittest.TestCase):
    def test_unlocalized_entities_are_not_drawn_below_the_nucleus(self):
        graph = _graph(
            [_ent("L", "Ligand", None, "ligand"), _ent("R", "Receptor", "PM", "receptor")],
            [_edge("I1", "L", "R", "binding", "undirected", "neutral")],
            compartments=[{"compartment_id": "PM", "label": "Plasma membrane", "order": 0},
                          {"compartment_id": "NUC", "label": "Nucleus", "order": 1}],
        )
        with tempfile.TemporaryDirectory() as td:
            root, report = _write(graph, Path(td) / "f.svg")
            self.assertEqual(report["lane_order"][0], "not_specified")
            band = root.find(f".//{NS}rect[@data-compartment-id='not_specified']")
            self.assertIsNotNone(band)
            self.assertEqual(band.get("data-compartment-kind"), "unspecified")
            self.assertEqual(band.get("stroke-dasharray"), "8 5")

    def test_declared_but_empty_compartment_is_not_drawn(self):
        graph = _graph(
            [_ent("A", "A", "CYTO")],
            [],
            compartments=[{"compartment_id": "ECM", "label": "Extracellular", "order": 0},
                          {"compartment_id": "CYTO", "label": "Cytosol", "order": 1}],
        )
        with tempfile.TemporaryDirectory() as td:
            root, report = _write(graph, Path(td) / "f.svg")
            self.assertEqual(report["omitted_empty_compartments"], ["ECM"])
            self.assertIsNone(root.find(f".//{NS}rect[@data-compartment-id='ECM']"))


class EdgeSemanticsTests(unittest.TestCase):
    def _paths(self, graph):
        with tempfile.TemporaryDirectory() as td:
            root, _ = _write(graph, Path(td) / "f.svg")
            return {p.get("data-interaction-id"): p for p in root.iter(NS + "path")
                    if p.get("data-interaction-id")}

    def test_negative_modification_is_not_an_activation_arrow(self):
        graph = _graph(
            [_ent("E1", "E1", "CYTO", "enzyme"), _ent("P1", "P1", "CYTO")],
            [_edge("I1", "E1", "P1", "dephosphorylation", sign="negative",
                   functional_effect_evidence="legend: reduces target phosphorylation")],
        )
        p = self._paths(graph)["I1"]
        self.assertIn("tbar", p.get("marker-end", ""))
        self.assertTrue(p.get("stroke-dasharray"))

    def test_pure_modification_uses_the_open_arrowhead(self):
        graph = _graph(
            [_ent("K1", "K1", "CYTO", "enzyme"), _ent("P1", "P1", "CYTO")],
            [_edge("I1", "K1", "P1", "phosphorylation", sign="neutral")],
        )
        p = self._paths(graph)["I1"]
        self.assertIn("openarrow", p.get("marker-end", ""))
        self.assertTrue(p.get("stroke-dasharray"))

    def test_plain_activation_stays_a_solid_arrow(self):
        graph = _graph([_ent("A", "A", "CYTO"), _ent("B", "B", "CYTO")],
                       [_edge("I1", "A", "B")])
        p = self._paths(graph)["I1"]
        self.assertIn("arrowhead", p.get("marker-end", ""))
        self.assertIsNone(p.get("stroke-dasharray"))

    def test_edge_key_lists_only_the_classes_drawn(self):
        graph = _graph(
            [_ent("A", "A", "CYTO"), _ent("B", "B", "CYTO"), _ent("C", "C", "CYTO")],
            [_edge("I1", "A", "B"), _edge("I2", "C", "B", "inhibition", sign="negative")],
        )
        with tempfile.TemporaryDirectory() as td:
            root, report = _write(graph, Path(td) / "f.svg")
            keys = [g.get("data-edge-class") for g in root.iter(NS + "g")
                    if g.get("data-edge-class")]
            self.assertEqual(sorted(keys), ["activation", "inhibition"])
            self.assertTrue(report["edge_key_drawn"])


class ContractStrictnessTests(unittest.TestCase):
    def _run(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts/contract_result.py"), *args],
                              capture_output=True, text=True)

    def _case(self, td, contract):
        path = Path(td) / "case.json"
        path.write_text(json.dumps({"case_id": "case-x", "output_contract": contract}),
                        encoding="utf-8")
        return path

    def test_empty_required_containers_fail_strict(self):
        with tempfile.TemporaryDirectory() as td:
            case = self._case(td, ["case_id", "status", "exports", "checks", "exceptions"])
            out = Path(td) / "r.json"
            out.write_text(json.dumps({"case_id": "case-x", "status": "complete",
                                       "exports": [], "checks": {}, "exceptions": []}),
                           encoding="utf-8")
            r = self._run("check", "--case", str(case), "--result", str(out), "--strict")
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("exports", r.stdout)
            self.assertIn("checks", r.stdout)
            self.assertNotIn("exceptions: required field", r.stdout)

    def test_required_list_contract_is_understood(self):
        with tempfile.TemporaryDirectory() as td:
            case = self._case(td, {"required": ["case_id", "status", "figure"], "notes": "draw it"})
            out = Path(td) / "r.json"
            r = self._run("skeleton", "--case", str(case), "--out", str(out))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            body = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(sorted(body), ["case_id", "figure", "status"])
            out.write_text(json.dumps({"case_id": "case-x", "status": "complete",
                                       "figure": "f.svg"}), encoding="utf-8")
            r = self._run("check", "--case", str(case), "--result", str(out), "--strict")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_prose_contract_degrades_instead_of_aborting(self):
        with tempfile.TemporaryDirectory() as td:
            case = self._case(td, "Return JSON with case_id, status, figure_svg.")
            out = Path(td) / "r.json"
            r = self._run("skeleton", "--case", str(case), "--out", str(out))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            out.write_text(json.dumps({"case_id": "case-x", "status": "complete",
                                       "figure_svg": "f.svg"}), encoding="utf-8")
            r = self._run("check", "--case", str(case), "--result", str(out), "--strict")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("PASS (limited)", r.stdout)


if __name__ == "__main__":
    unittest.main()
