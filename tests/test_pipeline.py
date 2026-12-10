import json, sys, tempfile, unittest
from pathlib import Path
from xml.etree import ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from build_pathway import build_svg
from validate_svg import validate_svg

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.graph=json.loads((ROOT/"examples/toy_graph.json").read_text(encoding="utf-8"))
    def test_build_svg_and_validate_mapping(self):
        root,report=build_svg(self.graph)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"out.svg"
            ET.ElementTree(root).write(p,encoding="utf-8",xml_declaration=True)
            errors,warnings=validate_svg(p,self.graph)
            self.assertEqual(errors,[])
            self.assertEqual(report["drawn_entity_ids"],["PROTEIN_A","PROTEIN_B"])
            self.assertEqual(report["drawn_interaction_ids"],["INT_A_B"])
    def test_unresolved_edge_is_not_rendered(self):
        self.graph["interactions"][0]["directionality"]="unresolved"
        root,report=build_svg(self.graph)
        self.assertEqual(report["drawn_interaction_ids"],[])
        self.assertEqual(report["omitted_unresolved_interaction_ids"],["INT_A_B"])
    def test_svg_extra_edge_is_detected(self):
        root,report=build_svg(self.graph)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"out.svg"
            ET.ElementTree(root).write(p,encoding="utf-8",xml_declaration=True)
            tree=ET.parse(p); root2=tree.getroot()
            ns="{http://www.w3.org/2000/svg}"
            g=root2.find(f".//{ns}g[@id='interactions']")
            import xml.etree.ElementTree as ET2
            ET2.SubElement(g,f"{ns}path",{"id":"fake","data-interaction-id":"FAKE","data-source-id":"PROTEIN_A","data-target-id":"PROTEIN_B","d":"M0,0 L1,1"})
            tree.write(p,encoding="utf-8",xml_declaration=True)
            errors,_=validate_svg(p,self.graph)
            self.assertTrue(any("absent from resolved graph" in x for x in errors))

if __name__=="__main__": unittest.main()
