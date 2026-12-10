import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from build_pathway import build_svg, compute_ranks, wrap_text  # noqa: E402
from validate_svg import validate_svg  # noqa: E402

NS = "{http://www.w3.org/2000/svg}"


def base_graph():
    graph = json.loads((ROOT / "examples/toy_graph.json").read_text(encoding="utf-8"))
    graph["compartments"] = [
        {"compartment_id": "CYTO", "label": "Cytosol", "order": 1},
        {"compartment_id": "NUC", "label": "Nucleus", "order": 0},
    ]
    graph["entities"][0]["compartment_id"] = "NUC"
    graph["entities"][1]["compartment_id"] = "CYTO"
    return graph


class LayoutTests(unittest.TestCase):
    def test_declared_compartment_order_is_respected(self):
        graph = base_graph()
        _, report = build_svg(graph)
        self.assertEqual(report["lane_order"][:2], ["NUC", "CYTO"])

    def test_unresolved_entity_is_marked_dashed(self):
        graph = base_graph()
        graph["entities"][0]["resolution_status"] = "ambiguous"
        root, report = build_svg(graph)
        self.assertIn(graph["entities"][0]["entity_id"], report["unresolved_entity_ids"])
        group = root.find(f".//{NS}g[@data-entity-id='{graph['entities'][0]['entity_id']}']")
        self.assertIsNotNone(group)
        self.assertEqual(group.get("data-resolution-status"), "ambiguous")
        rect = group.find(f"{NS}rect")
        self.assertEqual(rect.get("stroke-dasharray"), "6 4")

    def test_parallel_edges_between_same_pair_are_separated(self):
        graph = base_graph()
        second = json.loads(json.dumps(graph["interactions"][0]))
        second["interaction_id"] = "INT_A_B_2"
        second["relation_type"] = "phosphorylation"
        second["label"] = "P"
        graph["interactions"].append(second)
        root, _ = build_svg(graph)
        paths = [p for p in root.iter(f"{NS}path") if p.get("data-interaction-id")]
        self.assertEqual(len(paths), 2)
        self.assertNotEqual(paths[0].get("d"), paths[1].get("d"))

    def test_feedback_loop_rank_is_not_collapsed(self):
        graph = base_graph()
        graph["interactions"].append({
            "interaction_id": "INT_B_A", "subject_id": "PROTEIN_B", "object_id": "PROTEIN_A",
            "relation_type": "inhibition", "directionality": "directed", "regulatory_sign": "negative",
            "evidence": {"source_id": "SRC-DEMO", "locator": "loop", "excerpt": "synthetic loop"},
        })
        ranks, info = compute_ranks([e["entity_id"] for e in graph["entities"]], graph["interactions"])
        self.assertNotEqual(ranks["PROTEIN_A"], ranks["PROTEIN_B"])
        self.assertTrue(info["back_edges"])

    def test_cjk_line_does_not_start_with_closing_bracket(self):
        lines, _ = wrap_text("表皮生长因子受体（EGFR/HER1）", 120, 13)
        for ln in lines[1:]:
            self.assertFalse(ln.startswith("）"), lines)
        self.assertTrue(any("（" in ln for ln in lines), lines)

    def test_cjk_labels_use_cjk_first_font_stack(self):
        # cairo resolves only the first available family, so a stack starting
        # with DejaVu Sans drops CJK glyphs. CJK text must select a CJK-first
        # stack; ASCII text keeps the default stack.
        graph = base_graph()
        graph["entities"][0]["label"] = "表皮生长因子受体"
        root, _ = build_svg(graph)
        cjk_el = root.find(f".//{NS}g[@data-entity-id='{graph['entities'][0]['entity_id']}']//{NS}text")
        ascii_el = root.find(f".//{NS}g[@data-entity-id='{graph['entities'][1]['entity_id']}']//{NS}text")
        self.assertTrue(cjk_el.get("font-family", "").startswith("Noto Sans CJK SC"))
        self.assertFalse(ascii_el.get("font-family", "").startswith("Noto Sans CJK SC"))


class LegendAndSvgTests(unittest.TestCase):
    def test_missing_legend_coverage_is_an_error(self):
        graph = base_graph()
        graph["legend"] = {"title": "x", "entries": [{"fill": "#2c7bb6", "label": "down"}]}
        graph["entities"][0]["style"] = {"fill": "#d7191c"}
        graph["entities"][1]["style"] = {"fill": "#2c7bb6"}
        root, _ = build_svg(graph)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "out.svg"
            ET.ElementTree(root).write(p, encoding="utf-8", xml_declaration=True)
            errors, _ = validate_svg(p, graph)
            self.assertTrue(any("not covered by the legend" in e for e in errors), errors)

    def test_unused_legend_entry_is_an_error(self):
        graph = base_graph()
        graph["legend"] = [{"fill": "#2c7bb6", "label": "down"}, {"fill": "#d7191c", "label": "up"}]
        graph["entities"][0]["style"] = {"fill": "#2c7bb6"}
        graph["entities"][1]["style"] = {"fill": "#2c7bb6"}
        root, _ = build_svg(graph)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "out.svg"
            ET.ElementTree(root).write(p, encoding="utf-8", xml_declaration=True)
            errors, _ = validate_svg(p, graph)
            self.assertTrue(any("defined but not used" in e for e in errors), errors)

    def test_undirected_binding_has_no_arrowhead(self):
        graph = base_graph()
        graph["interactions"][0]["relation_type"] = "binding"
        graph["interactions"][0]["directionality"] = "undirected"
        graph["interactions"][0]["regulatory_sign"] = "neutral"
        root, _ = build_svg(graph)
        path = [p for p in root.iter(f"{NS}path") if p.get("data-interaction-id")][0]
        self.assertIsNone(path.get("marker-end"))


class ContractResultTests(unittest.TestCase):
    def _run(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts/contract_result.py"), *args],
                              capture_output=True, text=True)

    def test_skeleton_then_check(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            case = td / "case.json"
            case.write_text(json.dumps({
                "case_id": "case-42",
                "output_contract": {
                    "properties": {
                        "summary": {"type": "string"},
                        "status": {"type": "string", "enum": ["complete", "partial"]},
                        "counts": {"type": "object", "properties": {"entities": {"type": "integer"}}},
                    },
                    "required": ["summary", "status"],
                },
            }), encoding="utf-8")
            out = td / "result.json"
            r = self._run("skeleton", "--case", str(case), "--out", str(out))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            body = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(body["case_id"], "case-42")
            self.assertIsNone(body["summary"])

            r = self._run("check", "--case", str(case), "--result", str(out))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            r = self._run("check", "--case", str(case), "--result", str(out), "--strict")
            self.assertEqual(r.returncode, 1)
            self.assertIn("still null", r.stdout)

            body.update({"summary": "filled", "status": "partial", "counts": {"entities": 3}})
            out.write_text(json.dumps(body), encoding="utf-8")
            r = self._run("check", "--case", str(case), "--result", str(out), "--strict")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

            body["case_id"] = "wrong"
            out.write_text(json.dumps(body), encoding="utf-8")
            r = self._run("check", "--case", str(case), "--result", str(out))
            self.assertEqual(r.returncode, 1)
            self.assertIn("case_id mismatch", r.stdout)

    def test_list_shaped_contract_fields_are_kept(self):
        # Regression: a bare list of field names (the shape used by some official
        # output contracts) must produce a skeleton with every declared field and
        # a strict check must reject results that drop or leave one null.
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            case = td / "case.json"
            case.write_text(json.dumps({
                "case_id": "case-list-7",
                "output_contract": [
                    "case_id", "status", "editable_source", "export_artifact",
                    "content_map", "compliance_checks", "exceptions",
                ],
            }), encoding="utf-8")
            out = td / "result.json"
            r = self._run("skeleton", "--case", str(case), "--out", str(out))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            body = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(body["case_id"], "case-list-7")
            for field in ("status", "editable_source", "export_artifact",
                          "content_map", "compliance_checks", "exceptions"):
                self.assertIn(field, body, f"skeleton dropped declared field {field}")
                self.assertIsNone(body[field])

            # strict check must fail while the skeleton is unfilled
            r = self._run("check", "--case", str(case), "--result", str(out), "--strict")
            self.assertEqual(r.returncode, 1)
            self.assertIn("still null", r.stdout)

            # a filled result passes; dropping one contract field fails
            body["status"] = "complete"
            body["editable_source"] = {"path": "figure.svg", "objects": 21}
            body["export_artifact"] = {"path": "figure.png", "dpi": 300}
            body["content_map"] = {"EGFR": {"source_id": "SRC-1", "locator": "p1"}}
            body["compliance_checks"] = {"graph": "pass", "svg": "pass"}
            body["exceptions"] = []  # legitimately empty: no exception was raised
            out.write_text(json.dumps(body), encoding="utf-8")
            r = self._run("check", "--case", str(case), "--result", str(out), "--strict")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

            body.pop("compliance_checks")
            out.write_text(json.dumps(body), encoding="utf-8")
            r = self._run("check", "--case", str(case), "--result", str(out), "--strict")
            self.assertEqual(r.returncode, 1)
            self.assertIn("missing contract field: compliance_checks", r.stdout)


class RendererChainTests(unittest.TestCase):
    def test_chain_reports_why_every_backend_failed(self):
        import render_svg

        def boom_a(svg, out, dpi):
            raise RuntimeError("backend A missing")

        def boom_b(svg, out, dpi):
            raise RuntimeError("backend B missing")

        with tempfile.TemporaryDirectory() as td:
            svg = Path(td) / "a.svg"
            svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"/>', encoding="utf-8")
            with self.assertRaises(RuntimeError) as ctx:
                render_svg.attempt((boom_a, boom_b), svg, Path(td) / "a.png", 96)
            msg = str(ctx.exception)
            self.assertIn("backend A missing", msg)
            self.assertIn("backend B missing", msg)


if __name__ == "__main__":
    unittest.main()
