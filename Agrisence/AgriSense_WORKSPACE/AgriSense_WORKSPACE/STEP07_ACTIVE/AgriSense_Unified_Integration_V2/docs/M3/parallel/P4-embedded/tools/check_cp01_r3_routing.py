"""Bounded host routing checks; no api.app import, model loading or output IO."""
import importlib.util
import json
from pathlib import Path
import sys
import unittest

# Resolve by tracked backend marker rather than assuming invocation cwd.
ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'config/workflow_graph.json').is_file())
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location('p4_review_graph', ROOT / 'services/workflow_graph.py')
graph = importlib.util.module_from_spec(spec)
spec.loader.exec_module(graph)
from models.crop_model_router import CropModelRouter

class RoutingReview(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / 'config/workflow_graph.json').read_text())

    def test_six_exact_plans(self):
        self.assertEqual(graph.validate_graph(self.data)['plans_validated'], 6)

    def test_preplant_control_refused(self):
        self.data['plans']['greenhouse:recommend_crop']['sequence'].append('rule4')
        with self.assertRaises(graph.WorkflowGraphError): graph.validate_graph(self.data)

    def test_open_field_greenhouse_refused(self):
        self.data['plans']['open_field:monitor_existing_crop']['sequence'] += ['climate_model', 'rule3']
        with self.assertRaises(graph.WorkflowGraphError): graph.validate_graph(self.data)

    def test_rule5_dependency_order_refused(self):
        seq = self.data['plans']['greenhouse:monitor_existing_crop']['sequence']
        seq[seq.index('rule5')], seq[seq.index('disease_model')] = 'disease_model', 'rule5'
        with self.assertRaises(graph.WorkflowGraphError): graph.validate_graph(self.data)

    def test_unknown_graph_node_refused(self):
        self.data['plans']['greenhouse:monitor_existing_crop']['sequence'].append('unknown_driver')
        with self.assertRaises(graph.WorkflowGraphError): graph.validate_graph(self.data)

    def test_unknown_crop_no_default_fallback(self):
        with self.assertRaises(KeyError): CropModelRouter().get_pipeline('not_registered')

    def test_registered_horizons(self):
        rows = CropModelRouter().list_crops()
        self.assertEqual({x['id'] for x in rows}, {'tomato', 'cucumber'})
        self.assertTrue(all(x['forecast_horizon_minutes'] == 10 for x in rows))

if __name__ == '__main__': unittest.main(verbosity=2)
