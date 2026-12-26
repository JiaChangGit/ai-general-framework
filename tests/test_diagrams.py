import unittest
import xml.etree.ElementTree as ET

from agf import diagrams
from agf.common import AgfError


class DiagramTests(unittest.TestCase):
    def setUp(self):
        self.model = {"sources": [{"path": "src/example.c", "line": 12}],
                      "nodes": [{"id": "Caller", "label": '呼叫 "<tag>"'}, {"id": "Worker", "label": "工作"}],
                      "edges": [{"from": "Caller", "to": "Worker", "label": "call"}]}

    def test_mermaid_modes_preserve_sources(self):
        for kind, declaration in (("flowchart", "flowchart LR"), ("sequence", "sequenceDiagram"), ("state", "stateDiagram-v2")):
            result = diagrams.mermaid({**self.model, "kind": kind})
            self.assertTrue(result.startswith("---\nconfig:\n  look: neo\n"))
            self.assertIn(declaration, result)
            self.assertIn("src/example.c", result)
            self.assertIn("#quot;#lt;tag#gt;#quot;" if kind == "sequence" else "&quot;&lt;tag&gt;&quot;", result)
            self.assertNotIn('呼叫 "<tag>"', result)

    def test_sequence_semicolon_and_entity_input_are_not_statements(self):
        result = diagrams.mermaid({"kind": "sequence", "nodes": [{"id": "A", "label": '"A"<3;#59;'}], "edges": []})
        self.assertIn("#59;", result)
        self.assertNotIn("&#59;", result)
        self.assertIn("#35;59#59;", result)
        self.assertEqual(sum(line.lstrip().startswith("participant ") for line in result.splitlines()), 1)

    def test_node_limits_reject_without_truncating(self):
        for nodes in ([], [{"id": f"N{i}", "label": "節點"} for i in range(16)],
                      [{"id": "A", "label": "中文字" * 5}], [{"id": "A", "label": "<br/>"}]):
            with self.subTest(nodes=len(nodes)), self.assertRaises(AgfError):
                diagrams.mermaid({"nodes": nodes})
        self.assertEqual(diagrams.mermaid({"nodes": [{"id": "A", "label": "字" * 12}]}).count("字"), 12)

    def test_line_breaks_preserve_escaped_text_in_all_formats(self):
        model = {"nodes": [{"id": "A", "label": "輸入<br/>檢查 <x>"}], "edges": []}
        for kind in ("flowchart", "sequence", "state"):
            with self.subTest(kind=kind):
                value = diagrams.mermaid({**model, "kind": kind})
                self.assertIn("輸入<br/>檢查", value)
                self.assertNotIn("檢查 <x>", value)
        root = ET.fromstring(diagrams.drawio(model))
        self.assertEqual(root.find('.//mxCell[@id="A"]').get("value"), "輸入\n檢查 <x>")

    def test_decision_branches_require_labels_and_preserve_only_supplied_edges(self):
        model = {"nodes": [{"id": "Check", "label": "資料有效？", "shape": "decision"},
                           {"id": "Continue", "label": "繼續"}, {"id": "Return", "label": "退回"}],
                 "edges": [{"from": "Check", "to": "Continue", "label": "是"},
                           {"from": "Check", "to": "Return", "label": "否"}]}
        value = diagrams.mermaid(model)
        self.assertIn('Check{"資料有效？"}', value)
        self.assertEqual(value.count(" -->"), 2)
        self.assertIn('Check -->|"是"| Continue', value)
        root = ET.fromstring(diagrams.drawio(model))
        self.assertIn("rhombus;", root.find('.//mxCell[@id="Check"]').get("style"))
        model["edges"][1].pop("label")
        for renderer in (diagrams.mermaid, diagrams.drawio):
            with self.assertRaisesRegex(AgfError, "decision branch"):
                renderer(model)
        model["edges"][1]["label"] = "<br/>"
        with self.assertRaisesRegex(AgfError, "decision branch"):
            diagrams.mermaid(model)

    def test_unknown_edges_and_duplicate_ids_rejected(self):
        with self.assertRaises(AgfError):
            diagrams.mermaid({**self.model, "edges": [{"from": "Caller", "to": "Missing"}]})
        with self.assertRaises(AgfError):
            diagrams.drawio({**self.model, "nodes": [self.model["nodes"][0]] * 2})
        for shape in ([], {}, True):
            with self.subTest(shape=shape), self.assertRaises(AgfError):
                diagrams.mermaid({"nodes": [{"id": "A", "label": "節點", "shape": shape}]})
        with self.assertRaises(AgfError):
            diagrams.mermaid({**self.model, "kind": []})

    def test_drawio_roundtrip_and_edge_id_collision(self):
        self.model["nodes"].append({"id": "agf_edge_0", "label": "像邊線的節點"})
        value = diagrams.drawio(self.model)
        self.assertEqual(diagrams.validate_drawio(value)["status"], "STRUCTURE_VALID")
        root = ET.fromstring(value)
        self.assertIn("src/example.c", root.attrib["agf_sources"])
        self.assertEqual(root.find('.//mxCell[@id="Caller"]').get("value"), '呼叫 "<tag>"')

    def test_drawio_rejects_entity_and_invalid_reference(self):
        with self.assertRaises(AgfError):
            diagrams.validate_drawio('<!DOCTYPE a [<!ENTITY x "boom">]><mxfile/>')
        value = diagrams.drawio(self.model).replace('target="Worker"', 'target="Missing"')
        with self.assertRaises(AgfError):
            diagrams.validate_drawio(value)


if __name__ == "__main__":
    unittest.main()
