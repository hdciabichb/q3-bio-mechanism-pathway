import json, sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from validate_graph import validate_graph

class GraphValidationTests(unittest.TestCase):
    def setUp(self):
        self.graph=json.loads((ROOT/"examples/toy_graph.json").read_text(encoding="utf-8"))
    def test_synthetic_graph_valid(self):
        errors,warnings=validate_graph(self.graph)
        self.assertEqual(errors,[])
    def test_duplicate_entity_id_fails(self):
        self.graph["entities"].append(dict(self.graph["entities"][0]))
        errors,_=validate_graph(self.graph)
        self.assertTrue(any("duplicate entity_id" in x for x in errors))
    def test_unknown_edge_target_fails(self):
        self.graph["interactions"][0]["object_id"]="MISSING"
        errors,_=validate_graph(self.graph)
        self.assertTrue(any("unknown object_id" in x for x in errors))
    def test_phosphorylation_not_auto_activation(self):
        edge=self.graph["interactions"][0]
        edge["relation_type"]="phosphorylation"
        edge["regulatory_sign"]="positive"
        errors,_=validate_graph(self.graph)
        self.assertTrue(any("functional_effect_evidence" in x for x in errors))
    def test_unresolved_direction_warns(self):
        self.graph["interactions"][0]["directionality"]="unresolved"
        errors,warnings=validate_graph(self.graph)
        self.assertEqual(errors,[])
        self.assertTrue(any("unresolved/ambiguous" in x for x in warnings))

if __name__=="__main__": unittest.main()
