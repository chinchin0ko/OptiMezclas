"""Estimador de demanda de mortero a partir de dimensiones (P1 geometría)."""
import copy
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer
from app import core, server, store
from app.model import default_scenario, estimate_demand, validate, ValidationError


class EstimateTests(unittest.TestCase):
    def test_block_control(self):
        # Verificado a mano: muro 5x3 m, vanos 2 m2, block 40x20, junta 1, espesor 15.
        out = estimate_demand('block', {'largo': 5, 'alto': 3, 'vanos': 2,
                                        'pieza_largo': 40, 'pieza_alto': 20,
                                        'junta': 1, 'espesor': 15})
        self.assertEqual(out['demand'], 135.9)
        self.assertEqual(out['area_neta'], 13)
        self.assertAlmostEqual(out['rendimiento'], 10.45, places=2)

    def test_aplanado(self):
        # Muro 4x2.5 m, vanos 1 m2, espesor 2 cm: 9 m2 x 20 L/m2 = 180 L.
        out = estimate_demand('aplanado', {'largo': 4, 'alto': 2.5,
                                           'vanos': 1, 'espesor': 2})
        self.assertEqual(out, {'demand': 180.0, 'area_neta': 9.0,
                               'rendimiento': 20.0})
        # Sin vanos, el campo es opcional (por defecto 0).
        out = estimate_demand('aplanado', {'largo': 3, 'alto': 2.4,
                                           'espesor': 1.5})
        self.assertEqual(out['demand'], 108.0)

    def test_ladrillo(self):
        # Verificado a mano: muro 6x2.8 m, vanos 1.5 m2, ladrillo 24x12,
        # junta 1.5, espesor 12: 15.3 m2 x 18.82 L/m2 = 288.0 L.
        out = estimate_demand('ladrillo', {'largo': 6, 'alto': 2.8,
                                           'vanos': 1.5, 'pieza_largo': 24,
                                           'pieza_alto': 12, 'junta': 1.5,
                                           'espesor': 12})
        self.assertEqual(out['demand'], 288.0)
        self.assertEqual(out['area_neta'], 15.3)
        self.assertAlmostEqual(out['rendimiento'], 18.82, places=2)

    def test_validation_errors(self):
        good = {'largo': 5, 'alto': 3, 'vanos': 2, 'pieza_largo': 40,
                'pieza_alto': 20, 'junta': 1, 'espesor': 15}
        # Vanos iguales o mayores que el área del muro.
        for vanos in (15, 20):
            bad = dict(good, vanos=vanos)
            with self.assertRaises(ValidationError, msg=f'vanos={vanos}'):
                estimate_demand('block', bad)
        # Valores negativos o cero donde se exige > 0.
        for key, value in (('largo', -1), ('alto', 0), ('vanos', -0.5),
                           ('pieza_largo', 0), ('junta', -1), ('espesor', 0)):
            bad = dict(good, **{key: value})
            with self.assertRaises(ValidationError, msg=f'{key}={value}'):
                estimate_demand('block', bad)
        # Campo faltante según el tipo.
        with self.assertRaises(ValidationError):
            estimate_demand('block', {k: v for k, v in good.items()
                                      if k != 'pieza_largo'})
        with self.assertRaises(ValidationError):
            estimate_demand('aplanado', {'largo': 4, 'alto': 2.5, 'vanos': 1})
        # Soporte no lleva geometría; la geometría debe ser un objeto.
        with self.assertRaises(ValidationError):
            estimate_demand('soporte', good)
        with self.assertRaises(ValidationError):
            estimate_demand('block', 'Volumen de prueba')
        with self.assertRaises(ValidationError):
            estimate_demand('muro', good)

    def test_base_case_unchanged(self):
        # Sin geometría, el caso base valida igual y sus demandas no cambian.
        s = default_scenario()
        self.assertIs(validate(s), s)
        self.assertEqual([a['demand'] for a in s['activities']
                          if a['kind'] != 'soporte'],
                         [53, 39, 46, 72, 67, 58])
        self.assertEqual(sum(a['demand'] for a in s['activities']), 335)

    def test_validate_with_geometry(self):
        s = default_scenario()
        b1 = next(a for a in s['activities'] if a['id'] == 'B1')
        b1['geometry'] = {'largo': 5, 'alto': 3, 'vanos': 2,
                          'pieza_largo': 40, 'pieza_alto': 20,
                          'junta': 1, 'espesor': 15}
        self.assertIs(validate(s), s)
        # La demanda sigue siendo la autoritativa: la geometría no la cambia.
        self.assertEqual(b1['demand'], 53)
        # Geometría inválida o en soporte: la validación la rechaza.
        s2 = default_scenario()
        c1 = next(a for a in s2['activities'] if a['id'] == 'C1')
        c1['geometry'] = {'largo': 1, 'alto': 1, 'espesor': 2}
        with self.assertRaises(ValidationError):
            validate(s2)
        s3 = default_scenario()
        b1 = next(a for a in s3['activities'] if a['id'] == 'B1')
        b1['geometry'] = {'largo': 2, 'alto': 2, 'vanos': 4,
                          'pieza_largo': 40, 'pieza_alto': 20,
                          'junta': 1, 'espesor': 15}
        with self.assertRaises(ValidationError):
            validate(s3)


class EstimateAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        store.DATA = Path(cls.tmp.name)
        store.SQLITE_DB = store.DATA / 'geometry.sqlite3'
        store.init_db()
        cls.http = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        cls.thread = threading.Thread(target=cls.http.serve_forever,
                                      daemon=True)
        cls.thread.start()
        cls.url = f'http://127.0.0.1:{cls.http.server_port}'
        status, data, headers = cls.request_raw(
            '/api/auth/register', 'POST',
            {'username': 'geometria', 'email': 'geo@example.mx',
             'password': 'secreto123'})
        assert status == 201, (status, data)
        cls.cookie = headers.get('Set-Cookie', '').split(';')[0]

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        cls.tmp.cleanup()

    @classmethod
    def request_raw(cls, path, method='GET', data=None, headers=None):
        headers = dict(headers or {})
        if data is not None:
            headers['Content-Type'] = 'application/json'
        req = urllib.request.Request(
            cls.url + path, method=method,
            data=json.dumps(data).encode() if data is not None else None,
            headers=headers)
        try:
            response = urllib.request.urlopen(req)
        except urllib.error.HTTPError as e:
            response = e
        body = response.read()
        value = json.loads(body) if 'application/json' in \
            response.headers.get('Content-Type', '') else body.decode('utf-8-sig')
        status, headers = response.status, response.headers
        response.close()
        return status, value, headers

    def request(self, path, method='GET', data=None, headers=None, auth=True):
        headers = dict(headers or {})
        if auth and not headers.get('Cookie'):
            headers['Cookie'] = type(self).cookie
        return type(self).request_raw(path, method, data, headers)

    def test_estimate_endpoint(self):
        code, out, _ = self.request('/api/estimate', 'POST',
                                    {'kind': 'block',
                                     'geometry': {'largo': 5, 'alto': 3,
                                                  'vanos': 2,
                                                  'pieza_largo': 40,
                                                  'pieza_alto': 20,
                                                  'junta': 1,
                                                  'espesor': 15}})
        self.assertEqual(code, 200)
        self.assertEqual(out['demand'], 135.9)
        self.assertEqual(out['area_neta'], 13)
        self.assertAlmostEqual(out['rendimiento'], 10.45, places=2)
        self.assertEqual(out['unit'], 'L')

    def test_estimate_endpoint_errors(self):
        # Geometría inválida: 400. Sin sesión: 401.
        code, _, _ = self.request('/api/estimate', 'POST',
                                  {'kind': 'aplanado',
                                   'geometry': {'largo': 2, 'alto': 2,
                                                'vanos': 4, 'espesor': 2}})
        self.assertEqual(code, 400)
        code, _, _ = self.request('/api/estimate', 'POST',
                                  {'kind': 'block', 'geometry': {}},
                                  auth=False)
        self.assertEqual(code, 401)

    def test_validate_accepts_geometry(self):
        s = default_scenario()
        b1 = next(a for a in s['activities'] if a['id'] == 'B1')
        b1['geometry'] = {'largo': 5, 'alto': 3, 'vanos': 2,
                          'pieza_largo': 40, 'pieza_alto': 20,
                          'junta': 1, 'espesor': 15}
        code, out, _ = self.request('/api/validate', 'POST', s)
        self.assertEqual(code, 200)
        self.assertEqual(out, {'valid': True})


if __name__ == '__main__':
    unittest.main()
