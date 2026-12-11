"""Gen de reuso (gu) y auditoría fortalecida (P2 de la auditoría)."""
import copy
import unittest
from app.model import default_scenario
from app.optimizer import layout, decode, optimize, audit


def reuse_delay_scenario(target=90):
    """A deja un sobrante que B puede reutilizar, pero reutilizarlo retrasa
    a B (debe esperar a que A termine de usar la tanda); producir una tanda
    nueva es más caro y desperdicia más, pero termina antes."""
    s = default_scenario()
    s['modules'] = [dict(id='M1', name='Sector único', deadline=None)]
    s['activities'] = [
        dict(id='C1', module='M1', name='Soporte', kind='soporte', demand=0, duration=10, wait=0, predecessors=[], dimensions='', status='pendiente', deadline=None),
        dict(id='A', module='M1', name='Pega de block', kind='block', demand=50, duration=60, wait=0, predecessors=['C1'], dimensions='', status='pendiente', deadline=None),
        dict(id='B', module='M1', name='Aplanado', kind='aplanado', demand=40, duration=30, wait=0, predecessors=['C1'], dimensions='', status='pendiente', deadline=None),
    ]
    s['target'] = target
    s['reuse'] = True
    s['name'] = 'Reuso con retraso'
    return s


def scales_for(s):
    demand = sum(a['demand'] for a in s['activities'] if a['status'] == 'pendiente')
    prices = {m['id']: m['price'] for m in s['materials']}
    max_price = max(sum(prices[k] * v for k, v in r['ingredients'].items()) + r['operation'] / s['mixer']['min'] for r in s['recipes'])
    return dict(cost=max(1, demand * max_price), waste=max(1, demand), delay=max(1, s['target']))


class ReuseGeneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = default_scenario()
        cls.pos, cls.size = layout(cls.base)
        cls.scales = scales_for(cls.base)
        cls.result = optimize(cls.base)

    def genome_with_gu(self, gu, base=0.5):
        g = [base] * self.size
        for aid, (off, slots) in self.pos.items():
            for slot in range(slots):
                g[off + 1 + slot * 6 + 5] = gu
        return g

    def test_genome_size_is_298(self):
        # 4 soportes (1 gen) + 6 prioridades + 48 ranuras x 6 genes.
        self.assertEqual(self.size, 298)

    def test_gu_flips_decoder_decision(self):
        """Voltear gu cambia la decisión del decodificador (caso b)."""
        reuse = decode(self.base, self.genome_with_gu(1.0), self.pos, self.scales)
        new = decode(self.base, self.genome_with_gu(0.0), self.pos, self.scales)
        self.assertGreater(reuse['metrics']['reused'], 0)
        self.assertEqual(new['metrics']['reused'], 0)
        self.assertLess(reuse['metrics']['batches'], new['metrics']['batches'])

    def test_reuse_beneficial_base_case(self):
        """En el caso base reutilizar conviene: menos tandas, costo,
        desperdicio y terminación (caso 4 de la auditoría)."""
        reuse = decode(self.base, self.genome_with_gu(1.0), self.pos, self.scales)
        new = decode(self.base, self.genome_with_gu(0.0), self.pos, self.scales)
        self.assertLess(reuse['metrics']['cost'], new['metrics']['cost'])
        self.assertLess(reuse['metrics']['waste'], new['metrics']['waste'])
        self.assertLess(reuse['metrics']['finish'], new['metrics']['finish'])

    def test_reuse_can_delay(self):
        """Reutilizar puede retrasar: en el escenario construido el reuso
        es más barato y desperdicia menos, pero termina más tarde."""
        s = reuse_delay_scenario()
        pos, size = layout(s)
        scales = scales_for(s)

        def genome(guB):
            g = [0.5] * size
            g[pos['A'][0]] = 0.1  # A antes que B
            g[pos['B'][0]] = 0.9
            # A ranura 0: fracción 0.5 -> usa 25 L de 50, sobran 25.
            off = pos['A'][0] + 1 + 0 * 6
            g[off:off + 6] = [0.0, 0.0, 0.5, 0.0, 0.0, 1.0]
            # A ranura 1: gu=0 -> tanda nueva; el sobrante queda para B.
            off = pos['A'][0] + 1 + 1 * 6
            g[off:off + 6] = [0.0, 0.0, 0.5, 1.0, 0.0, 0.0]
            for slot in range(pos['B'][1]):
                off = pos['B'][0] + 1 + slot * 6
                g[off:off + 6] = [0.0, 0.0, 0.5, 1.0, 0.0, guB]
            return g

        reuse = decode(s, genome(1.0), pos, scales)
        new = decode(s, genome(0.0), pos, scales)
        self.assertGreater(reuse['metrics']['reused'], 0)
        self.assertEqual(new['metrics']['reused'], 0)
        self.assertLess(reuse['metrics']['cost'], new['metrics']['cost'])
        self.assertLess(reuse['metrics']['waste'], new['metrics']['waste'])
        self.assertGreater(reuse['metrics']['finish'], new['metrics']['finish'])
        self.assertGreater(reuse['metrics']['delay'], new['metrics']['delay'])

    def test_ag_explores_both_options(self):
        """El AG usa el reuso cuando conviene y lo evita cuando no."""
        # Caso base: los planes reutilizan (21 y 31 L) y con cantidades
        # distintas, así que el archivo explora decisiones de reuso.
        reused = [p['metrics']['reused'] for p in self.result['plans']]
        self.assertTrue(all(v > 0 for v in reused))
        self.assertGreater(len(set(reused)), 1)
        # Escenario de reuso con retraso: el mejor plan no reutiliza y
        # termina antes que el plan forzado a reutilizar (93.2 min).
        result = optimize(reuse_delay_scenario())
        best = result['plans'][0]
        self.assertEqual(best['metrics']['reused'], 0)
        self.assertLess(best['metrics']['finish'], 93.2)
        self.assertTrue(audit(reuse_delay_scenario(), best)['valid'])


class AuditStrengthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = default_scenario()
        cls.result = optimize(cls.base)

    def plan(self):
        return copy.deepcopy(self.result['plans'][0])

    def test_audit_rejects_recipe_mismatch(self):
        """La receta de una asignación debe ser la de su tanda."""
        p = self.plan()
        x = p['allocations'][0]
        batch = next(b for b in p['batches'] if b['id'] == x['batch'])
        # Otra receta permitida para el tipo de la actividad.
        act = next(a for a in self.base['activities'] if a['id'] == x['activity'])
        other = next(r for r in self.base['recipes']
                     if r['id'] != batch['recipe'] and act['kind'] in r['allowed'])
        x['recipe'] = other['id']
        result = audit(self.base, p)
        self.assertFalse(result['valid'])
        self.assertTrue(any('Receta de asignación' in e for e in result['errors']))

    def test_audit_rejects_wrong_finish(self):
        """La terminación se recomputa desde actividades y tandas."""
        p = self.plan()
        p['metrics']['finish'] += 10
        p['metrics']['delay'] = max(0, p['metrics']['finish'] - self.base['target'])
        result = audit(self.base, p)
        self.assertFalse(result['valid'])
        self.assertTrue(any('Terminación recomputada' in e for e in result['errors']))

    def test_audit_rejects_wrong_waste_and_produced(self):
        """Desperdicio y producción se recomputan desde las tandas."""
        p = self.plan()
        p['metrics']['waste'] += 5
        p['metrics']['produced'] += 5  # el balance global viejo sigue en 0
        result = audit(self.base, p)
        self.assertFalse(result['valid'])
        self.assertTrue(any('Desperdicio recomputado' in e for e in result['errors']))
        self.assertTrue(any('Producción recomputada' in e for e in result['errors']))

    def test_audit_rejects_transfer_violation(self):
        """Entre dos asignaciones de la misma tanda debe haber un traslado."""
        p = self.plan()
        transfer = self.base['transfer']
        # Una tanda con >=2 asignaciones; mover la segunda antes del traslado.
        from collections import Counter
        counts = Counter(x['batch'] for x in p['allocations'])
        bid = next(b for b, n in counts.items() if n >= 2)
        xs = sorted([x for x in p['allocations'] if x['batch'] == bid],
                    key=lambda x: x['start'])
        first, second = xs[0], xs[1]
        # La segunda no debe ser la última asignación de su actividad.
        own = [x for x in p['allocations'] if x['activity'] == second['activity']]
        if second['end'] >= max(x['end'] for x in own):
            self.skipTest('sin segunda asignación no final para el traslado')
        shift = second['start'] - (first['end'] + transfer / 2)
        second['start'] -= shift
        second['end'] -= shift
        node = next(n for n in p['graph'] if n['id'] == second['node'])
        node['start'] = second['start']
        node['end'] = second['end']
        result = audit(self.base, p)
        self.assertFalse(result['valid'])
        self.assertTrue(any('Traslado por tanda' in e for e in result['errors']))

    def test_audit_rejects_wrong_activity_end(self):
        """El fin de cada actividad se recomputa desde sus asignaciones."""
        p = self.plan()
        finish = p['metrics']['finish']
        a = next(a for a in p['activities']
                 if a['end'] < finish and a['kind'] != 'soporte')
        a['end'] -= 5
        result = audit(self.base, p)
        self.assertFalse(result['valid'])
        self.assertTrue(any('Fin de actividad' in e for e in result['errors']))

    def test_audit_rejects_graph_mismatch(self):
        """El grafo exportado debe coincidir con asignaciones y tandas."""
        p = self.plan()
        x = p['allocations'][0]
        node = next(n for n in p['graph'] if n['id'] == x['node'])
        node['start'] += 1
        result = audit(self.base, p)
        self.assertFalse(result['valid'])
        self.assertTrue(any('Grafo:' in e for e in result['errors']))


if __name__ == '__main__':
    unittest.main()
