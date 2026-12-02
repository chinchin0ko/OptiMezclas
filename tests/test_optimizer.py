import copy
import json
import math
import unittest
from app.model import default_scenario, validate, ValidationError
from app.optimizer import optimize, audit, Graph

class OptimizerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=default_scenario(); cls.result=optimize(cls.base)
    def test_base_has_three_feasible_distinct_plans(self):
        plans=self.result['plans']; self.assertEqual(len(plans),3)
        self.assertEqual(len({json.dumps((p['activities'],p['batches'],p['allocations']),sort_keys=True) for p in plans}),3)
        self.assertEqual(sorted(p['score'] for p in plans),[p['score'] for p in plans])
        for p in plans:
            self.assertTrue(audit(self.base,p)['valid'])
            self.assertAlmostEqual(p['metrics']['demand'],335)
            self.assertGreaterEqual(p['metrics']['produced'],340)
            self.assertAlmostEqual(p['metrics']['produced'],335+p['metrics']['waste'])
    def test_reproducible_seed(self):
        self.assertEqual(self.result,optimize(self.base))
    def test_no_reuse(self):
        s=copy.deepcopy(self.base); s['reuse']=False
        result=optimize(s); self.assertTrue(result['plans'])
        for p in result['plans']:
            self.assertTrue(audit(s,p)['valid']);self.assertEqual(p['metrics']['reused'],0)
            self.assertGreaterEqual(p['metrics']['produced'],360)  # 60+40+50+80+70+60
    def test_stock_is_hard_constraint(self):
        s=copy.deepcopy(self.base)
        for m in s['materials']:m['stock']=0
        result=optimize(s);self.assertEqual(result['plans'],[])
        self.assertTrue(any('Inventario' in k for k in result['rejections']))
    def test_expiration_is_hard_constraint(self):
        s=copy.deepcopy(self.base)
        for r in s['recipes']:r['life']=0.001
        result=optimize(s);self.assertFalse(result['plans'])
    def test_mixer_window_is_hard_constraint(self):
        s=copy.deepcopy(self.base);s['mixer']['end']=1
        self.assertFalse(optimize(s)['plans'])
    def test_multiple_mixers_and_crews(self):
        s=copy.deepcopy(self.base);s['mixer']['count']=2;s['crews']=2
        result=optimize(s);self.assertTrue(result['plans'])
        for p in result['plans']:self.assertTrue(audit(s,p)['valid'])
    def test_completed_activities_do_not_consume_again(self):
        s=copy.deepcopy(self.base)
        for a in s['activities']:a['status']='terminada'
        result=optimize(s);self.assertTrue(result['plans'])
        p=result['plans'][0];self.assertEqual(p['metrics']['cost'],0);self.assertEqual(p['metrics']['produced'],0);self.assertEqual(p['metrics']['finish'],0)
        self.assertEqual(len(result['plans']),1)
    def test_delay_from_common_target(self):
        for p in self.result['plans']:self.assertAlmostEqual(p['metrics']['delay'],max(0,p['metrics']['finish']-self.base['target']))
    def test_history_elitism(self):
        best=[h['best'] for h in self.result['history'] if h['best'] is not None]
        self.assertTrue(all(b<=a+1e-9 for a,b in zip(best,best[1:])))
    def test_inventory_and_cost_once(self):
        for p in self.result['plans']:
            self.assertAlmostEqual(p['metrics']['cost'],sum(m['cost'] for m in p['materials'])+p['metrics']['operation_cost'])
            self.assertTrue(all(m['used']<=m['stock'] for m in p['materials']))
    def test_audit_detects_tampering(self):
        p=copy.deepcopy(self.result['plans'][0]);p['allocations'][0]['volume']+=10
        self.assertFalse(audit(self.base,p)['valid'])
        p=copy.deepcopy(self.result['plans'][0]);p['metrics']['cost']*=2
        self.assertFalse(audit(self.base,p)['valid'])
    def test_cpm_known_graph_with_wait_and_resource(self):
        g=Graph();g.add('A',10);g.add('B',5,[('A',3)]);g.add('C',4);g.add('D',2,[('B',0),('C',0)])
        end,nodes,path=g.cpm(['D']);self.assertEqual(end,20);self.assertEqual(path,['A','B','D'])
        by_id={n['id']:n for n in nodes};self.assertEqual(by_id['C']['slack'],14);self.assertTrue(by_id['A']['critical'])
    def test_cancel(self):self.assertTrue(optimize(self.base,cancel=lambda:True)['cancelled'])

class ValidationTests(unittest.TestCase):
    def check_invalid(self,change):
        s=default_scenario();change(s)
        with self.assertRaises(ValidationError):validate(s)
    def test_cycle(self):self.check_invalid(lambda s:s['activities'][0].update(predecessors=['A1']))
    def test_unknown_predecessor(self):self.check_invalid(lambda s:s['activities'][0].update(predecessors=['NO']))
    def test_support_not_mortar(self):self.check_invalid(lambda s:s['activities'][0].update(demand=10))
    def test_nonfinite(self):self.check_invalid(lambda s:s.update(target=math.nan))
    def test_negative_inventory(self):self.check_invalid(lambda s:s['materials'][0].update(stock=-1))
    def test_missing_recipe_compatibility(self):self.check_invalid(lambda s:[r.update(allowed=['block']) for r in s['recipes']])
    def test_invalid_capacity_increment(self):self.check_invalid(lambda s:s['mixer'].update(max=99))
    def test_zero_weights(self):self.check_invalid(lambda s:s['ga'].update(weights=dict(cost=0,waste=0,delay=0)))
    def test_completed_has_pending_predecessor(self):self.check_invalid(lambda s:s['activities'][4].update(status='terminada'))
    def test_limits(self):self.check_invalid(lambda s:s['ga'].update(population=150,generations=300))
    def test_schema(self):
        for invalid in ({},[],None,{'name':'x'}):
            with self.assertRaises(ValidationError):validate(invalid)

if __name__=='__main__':unittest.main()
