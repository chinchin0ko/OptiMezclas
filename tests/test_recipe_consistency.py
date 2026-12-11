"""Consistencia de receta por actividad (P2 de la auditoría).

El formulario exige una dosificación consistente por frente: cada
actividad usa UNA sola receta, fijada por su primer fragmento. En las
ranuras siguientes gm/gr son condicionalmente neutros: la tanda nueva
usa la receta fijada y el reuso solo admite sobrantes de esa receta.
"""
import copy
import glob
import json
import unittest
from pathlib import Path
from app.model import default_scenario
from app.optimizer import layout, decode, optimize, audit


def scales_for(s):
    demand = sum(a['demand'] for a in s['activities'] if a['status'] == 'pendiente')
    prices = {m['id']: m['price'] for m in s['materials']}
    max_price = max(sum(prices[k] * v for k, v in r['ingredients'].items()) + r['operation'] / s['mixer']['min'] for r in s['recipes'])
    return dict(cost=max(1, demand * max_price), waste=max(1, demand), delay=max(1, s['target']))


def recipes_of(plan, aid):
    return {x['recipe'] for x in plan['allocations'] if x['activity'] == aid}


def recipe_filter_scenario():
    """A fija MA-2 y deja sobrantes; B fija MA-1 con tanda nueva y en su
    segunda ranura (gu=1.0) debe saltar los sobrantes MA-2 —que vencen
    antes— y reutilizar su propia tanda MA-1."""
    s = default_scenario()
    s['modules'] = [dict(id='M1', name='Sector único', deadline=None)]
    s['activities'] = [
        dict(id='C1', module='M1', name='Soporte', kind='soporte', demand=0, duration=10, wait=0, predecessors=[], dimensions='', status='pendiente', deadline=None),
        dict(id='A', module='M1', name='Pega de block', kind='block', demand=50, duration=30, wait=0, predecessors=['C1'], dimensions='', status='pendiente', deadline=None),
        dict(id='B', module='M1', name='Pega de block', kind='block', demand=40, duration=30, wait=0, predecessors=['C1'], dimensions='', status='pendiente', deadline=None),
    ]
    s['target'] = 300
    s['reuse'] = True
    s['name'] = 'Filtro de receta en reuso'
    return s


def filter_genome(pos, size):
    g = [0.5] * size
    g[pos['C1'][0]] = 0.0
    g[pos['A'][0]] = 0.1  # A antes que B
    g[pos['B'][0]] = 0.9
    # A ranura 0: MA-2, usa 25 L de 50, sobran 25 en su tanda.
    off = pos['A'][0] + 1 + 0 * 6
    g[off:off + 6] = [0.0, 0.9, 0.5, 0.0, 0.0, 1.0]
    # A ranura 1: gu=0, tanda nueva MA-2, usa los 25 L restantes.
    off = pos['A'][0] + 1 + 1 * 6
    g[off:off + 6] = [0.0, 0.9, 0.15, 1.0, 0.0, 0.0]
    # B ranura 0: gu=0, tanda nueva MA-1, usa 20 L de 40.
    off = pos['B'][0] + 1 + 0 * 6
    g[off:off + 6] = [0.0, 0.0, 0.5, 0.0, 0.0, 0.0]
    # B ranura 1: gu=1, debe saltar los sobrantes MA-2 y reutilizar
    # su propia tanda MA-1.
    off = pos['B'][0] + 1 + 1 * 6
    g[off:off + 6] = [0.0, 0.0, 0.5, 1.0, 0.0, 1.0]
    return g


class RecipeConsistencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = default_scenario()
        cls.pos, cls.size = layout(cls.base)
        cls.scales = scales_for(cls.base)
        cls.result = optimize(cls.base)

    def test_genome_size_still_298(self):
        # La restricción no cambia el cromosoma: 6 genes por ranura.
        self.assertEqual(self.size, 298)

    def test_one_recipe_per_activity_in_optimizer_plans(self):
        """(a) Cada actividad con mortero usa exactamente una receta
        en los 3 planes del optimizador."""
        self.assertEqual(len(self.result['plans']), 3)
        for p in self.result['plans']:
            self.assertTrue(p['audit']['valid'])
            for a in p['activities']:
                if a['kind'] != 'soporte' and a['status'] != 'terminada':
                    self.assertEqual(len(recipes_of(p, a['id'])), 1, a['id'])
                    self.assertEqual(len(a['recipes']), 1, a['id'])

    def test_new_batch_forced_to_fixed_recipe(self):
        """(b1) B1 fija MA-1 en su primera ranura; la segunda ranura
        tiene gm/gr que elegirían MB-1, pero la tanda nueva usa MA-1."""
        g = [0.5] * self.size
        g[self.pos['B1'][0]] = 0.1  # B1 temprano, mezcladora libre
        # B1 ranura 0: MA-1, usa 26.5 L de 53.
        off = self.pos['B1'][0] + 1 + 0 * 6
        g[off:off + 6] = [0.0, 0.0, 0.5, 0.0, 0.0, 0.0]
        # B1 ranura 1: gm=0.9 elegiría tipo M-B (MB-1); gu=0, tanda nueva.
        off = self.pos['B1'][0] + 1 + 1 * 6
        g[off:off + 6] = [0.9, 0.0, 0.5, 1.0, 0.0, 0.0]
        p = decode(self.base, g, self.pos, self.scales)
        self.assertEqual(recipes_of(p, 'B1'), {'MA-1'})
        b1_batches = [b for b in p['batches'] if b['owner'] == 'B1']
        self.assertEqual(len(b1_batches), 2)
        self.assertTrue(all(b['recipe'] == 'MA-1' for b in b1_batches))
        self.assertTrue(audit(self.base, p)['valid'])

    def test_reuse_skips_different_recipe_leftover(self):
        """(b2) B fija MA-1; en su segunda ranura debe saltar los
        sobrantes MA-2 (que vencen antes) y reutilizar su MA-1."""
        s = recipe_filter_scenario()
        pos, size = layout(s)
        p = decode(s, filter_genome(pos, size), pos, scales_for(s))
        self.assertEqual(recipes_of(p, 'B'), {'MA-1'})
        # B reutilizó su propia tanda MA-1 (los dos fragmentos salen de
        # la misma tanda): no se produjo una cuarta tanda y `reused` es
        # False porque es su propia tanda, no una transferencia.
        b_allocs = [x for x in p['allocations'] if x['activity'] == 'B']
        self.assertEqual(len(b_allocs), 2)
        self.assertEqual(len(p['batches']), 3)
        self.assertEqual(len({x['batch'] for x in b_allocs}), 1)
        bid = b_allocs[0]['batch']
        self.assertEqual(next(b for b in p['batches']
                              if b['id'] == bid)['recipe'], 'MA-1')
        ma2 = [b for b in p['batches'] if b['recipe'] == 'MA-2']
        self.assertEqual(len(ma2), 2)
        self.assertTrue(all(x['batch'] not in {b['id'] for b in ma2}
                            for x in b_allocs))
        # Los sobrantes MA-2 quedaron intactos: B no los tocó.
        self.assertEqual(sorted(round(b['remaining'], 1) for b in ma2),
                         [5.0, 25.0])
        self.assertTrue(audit(s, p)['valid'])

    def test_audit_rejects_two_recipes_in_activity(self):
        """(c) La auditoría rechaza un plan con dos recetas en la misma
        actividad."""
        p = copy.deepcopy(self.result['plans'][0])
        # Una actividad con >=2 asignaciones; cambiar la receta de una.
        from collections import Counter
        counts = Counter(x['activity'] for x in p['allocations'])
        aid = next(a for a, n in counts.items() if n >= 2)
        act = next(a for a in self.base['activities'] if a['id'] == aid)
        x = next(x for x in p['allocations'] if x['activity'] == aid)
        other = next(r for r in self.base['recipes']
                     if r['id'] != x['recipe'] and act['kind'] in r['allowed'])
        x['recipe'] = other['id']
        result = audit(self.base, p)
        self.assertFalse(result['valid'])
        self.assertTrue(any('Receta por actividad' in e for e in result['errors']))

    def test_seed_scenarios_keep_one_recipe(self):
        """Los 6 escenarios seed siguen dando 3 planes válidos, cada
        actividad con una sola receta."""
        root = Path(__file__).resolve().parent.parent
        for path in sorted(glob.glob(str(root / 'seed' / 'scenarios' / '*.json'))):
            with self.subTest(scenario=Path(path).name):
                s = json.loads(Path(path).read_text(encoding='utf-8'))
                result = optimize(s)
                self.assertEqual(len(result['plans']), 3, path)
                for p in result['plans']:
                    self.assertTrue(p['audit']['valid'], path)
                    for a in p['activities']:
                        if a['kind'] != 'soporte' and a['status'] != 'terminada':
                            self.assertEqual(len(recipes_of(p, a['id'])), 1,
                                             (path, a['id']))


if __name__ == '__main__':
    unittest.main()
