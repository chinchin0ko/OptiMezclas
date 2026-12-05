import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer
from app import core, server, store
from app.model import default_scenario

class APITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();store.DATA=Path(cls.tmp.name);store.SQLITE_DB=store.DATA/'test.sqlite3';store.init_db()
        cls.http=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True);cls.thread.start()
        cls.url=f'http://127.0.0.1:{cls.http.server_port}'
        # Cuenta de pruebas: el resto de las llamadas usan su sesión.
        status,data,headers=cls.request_raw('/api/auth/register','POST',{'username':'tester','email':'tester@example.mx','password':'secreto123'})
        assert status==201,(status,data)
        cls.cookie=headers.get('Set-Cookie','').split(';')[0]
    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown();cls.http.server_close();cls.tmp.cleanup()
    @classmethod
    def request_raw(cls,path,method='GET',data=None,headers=None):
        headers=dict(headers or {})
        if data is not None:headers['Content-Type']='application/json'
        req=urllib.request.Request(cls.url+path,method=method,data=json.dumps(data).encode() if data is not None else None,headers=headers)
        try:response=urllib.request.urlopen(req)
        except urllib.error.HTTPError as e:response=e
        body=response.read();value=json.loads(body) if 'application/json' in response.headers.get('Content-Type','') else body.decode('utf-8-sig')
        status,headers=response.status,response.headers
        response.close()
        return status,value,headers
    def request(self,path,method='GET',data=None,headers=None,auth=True):
        headers=dict(headers or {})
        if auth and not headers.get('Cookie'):
            headers['Cookie']=type(self).cookie
        return type(self).request_raw(path,method,data,headers)
    def test_health_static_and_csp(self):
        code,data,_=self.request('/api/health');self.assertEqual(code,200);self.assertEqual(data['app'],'OptiMezclas')
        code,html,headers=self.request('/');self.assertEqual(code,200);self.assertIn('OptiMezclas',html);self.assertIn("frame-ancestors 'none'",headers['Content-Security-Policy'])
        self.assertEqual(self.request('/../server.py')[0],404)
    def test_crud_and_validation(self):
        s=default_scenario();s['name']='Prueba de persistencia'
        code,data,_=self.request('/api/scenarios','POST',s);self.assertEqual(code,201);sid=data['id']
        self.assertEqual(self.request('/api/scenarios/'+sid)[1]['scenario'],s)
        s['target']=300;self.assertEqual(self.request('/api/scenarios/'+sid,'PUT',s)[0],200)
        self.assertEqual(self.request('/api/scenarios/'+sid)[1]['scenario']['target'],300)
        self.assertEqual(self.request('/api/scenarios/'+sid,'DELETE')[0],200)
        self.assertEqual(self.request('/api/scenarios/'+sid)[0],404)
        s['target']=-1;self.assertEqual(self.request('/api/validate','POST',s)[0],400)
    def test_cross_origin_write_rejected(self):
        self.assertEqual(self.request('/api/scenarios','POST',default_scenario(),{'Origin':'https://example.com'})[0],403)
    def test_run_snapshot_and_exports(self):
        s=default_scenario();s['ga']['generations']=5
        code,data,_=self.request('/api/runs','POST',s);self.assertEqual(code,202);rid=data['id']
        for _ in range(100):
            r=self.request('/api/runs/'+rid)[1]
            if r['status']!='running':break
            time.sleep(.02)
        self.assertEqual(r['status'],'completed');self.assertEqual(r['scenario'],s);self.assertTrue(r['result']['plans'])
        code,export,headers=self.request('/api/runs/'+rid+'/export.json');self.assertEqual(code,200);self.assertEqual(export,r);self.assertIn('attachment',headers['Content-Disposition'])
        code,csv,_=self.request('/api/runs/'+rid+'/export.csv');self.assertEqual(code,200);self.assertIn('asignacion',csv);self.assertIn('resumen',csv)
        listed=self.request('/api/runs')[1];self.assertEqual(listed[0]['id'],rid);self.assertTrue(listed[0]['summary'])
    def test_delete_scenario_removes_its_runs(self):
        # Borrar un escenario borra también sus experimentos,
        # incluidas las variantes ("Nombre · ...").
        s=default_scenario();s['name']='Prueba borrar';s['ga']['generations']=5
        code,data,_=self.request('/api/scenarios','POST',s);self.assertEqual(code,201);sid=data['id']
        code,data,_=self.request('/api/runs','POST',s);self.assertEqual(code,202)
        s2=dict(s);s2['name']='Prueba borrar · sin reaprovechamiento';s2['reuse']=False
        for _ in range(20):
            code,data,_=self.request('/api/runs','POST',s2)
            if code!=409:break
            time.sleep(0.5)
        self.assertEqual(code,202)
        for _ in range(20):
            rows=self.request('/api/runs')[1]
            done={r['name'] for r in rows if r['status']=='completed'}
            if {'Prueba borrar','Prueba borrar · sin reaprovechamiento'}<=done:
                break
            time.sleep(0.5)
        self.assertEqual(self.request('/api/scenarios/'+sid,'DELETE')[0],200)
        self.assertEqual(self.request('/api/scenarios/'+sid)[0],404)
        names=[r['name'] for r in self.request('/api/runs')[1]]
        self.assertNotIn('Prueba borrar',names)
        self.assertNotIn('Prueba borrar · sin reaprovechamiento',names)
    def test_run_sync_mode_completes_inline(self):
        # Modo Vercel: el POST corre el optimizador en la misma llamada
        # (sin progreso/cancelación contra la base de datos) y al
        # responder el experimento ya está completado.
        old=core.SYNC_RUNS;core.SYNC_RUNS=True
        try:
            s=default_scenario();s['name']='Prueba modo sincrono';s['ga']['generations']=5
            for _ in range(20):
                code,data,_=self.request('/api/runs','POST',s)
                if code!=409:break
                time.sleep(0.5)
            self.assertEqual(code,202);rid=data['id']
            r=self.request('/api/runs/'+rid)[1];self.assertEqual(r['status'],'completed');self.assertTrue(r['result']['plans'])
        finally:
            core.SYNC_RUNS=old

class AuthTests(unittest.TestCase):
    """Cuentas: registro, login, sesiones y aislamiento por usuario."""
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();store.DATA=Path(cls.tmp.name);store.SQLITE_DB=store.DATA/'auth.sqlite3';store.init_db()
        cls.http=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True);cls.thread.start()
        cls.url=f'http://127.0.0.1:{cls.http.server_port}'
    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown();cls.http.server_close();cls.tmp.cleanup()
    @classmethod
    def request_raw(cls,path,method='GET',data=None,headers=None):
        headers=dict(headers or {})
        if data is not None:headers['Content-Type']='application/json'
        req=urllib.request.Request(cls.url+path,method=method,data=json.dumps(data).encode() if data is not None else None,headers=headers)
        try:response=urllib.request.urlopen(req)
        except urllib.error.HTTPError as e:response=e
        body=response.read();value=json.loads(body) if 'application/json' in response.headers.get('Content-Type','') else body.decode('utf-8-sig')
        status,headers=response.status,response.headers
        response.close()
        return status,value,headers
    def register(self,username,email='u@example.mx',password='secreto123'):
        status,data,headers=self.request_raw('/api/auth/register','POST',{'username':username,'email':email,'password':password})
        cookie=headers.get('Set-Cookie','').split(';')[0] if status==201 else ''
        return status,data,cookie
    def login(self,login,password='secreto123'):
        status,data,headers=self.request_raw('/api/auth/login','POST',{'login':login,'password':password})
        cookie=headers.get('Set-Cookie','').split(';')[0] if status==200 else ''
        return status,data,cookie
    def test_register_login_logout_me(self):
        self.assertEqual(self.request_raw('/api/auth/me')[0],401)
        status,data,cookie=self.register('ana','ana@example.mx')
        self.assertEqual(status,201);self.assertEqual(data['user']['username'],'ana')
        self.assertIn('session=',cookie)
        self.assertIn('HttpOnly',self.request_raw('/api/auth/register','POST',{'username':'ana2','email':'ana2@example.mx','password':'secreto123'})[2].get('Set-Cookie',''))
        code,me,_=self.request_raw('/api/auth/me',headers={'Cookie':cookie});self.assertEqual(code,200);self.assertEqual(me['user']['username'],'ana')
        self.assertEqual(self.request_raw('/api/auth/logout','POST',{},headers={'Cookie':cookie})[0],200)
        self.assertEqual(self.request_raw('/api/auth/me',headers={'Cookie':cookie})[0],401)
        status,data,cookie=self.login('ana');self.assertEqual(status,200);self.assertTrue(cookie)
        status,data,_=self.login('ana@example.mx');self.assertEqual(status,200)
        self.assertEqual(self.login('ana','mal')[0],401)
        self.assertEqual(self.login('nadie')[0],401)
    def test_register_validation_and_duplicates(self):
        self.assertEqual(self.register('bo','bo@example.mx','corto')[0],400)
        self.assertEqual(self.register('bob','no-es-correo')[0],400)
        self.assertEqual(self.register('b b','bb@example.mx')[0],400)
        self.assertEqual(self.request_raw('/api/auth/register','POST',{'username':'solo'})[0],400)
        self.assertEqual(self.register('carla','carla@example.mx')[0],201)
        self.assertEqual(self.register('carla','otra@example.mx')[0],409)
        self.assertEqual(self.register('carla2','carla@example.mx')[0],409)
    def test_unauthenticated_api_rejected(self):
        for path in ('/api/scenarios','/api/runs','/api/default'):
            self.assertEqual(self.request_raw(path)[0],401,path)
        self.assertEqual(self.request_raw('/api/scenarios','POST',default_scenario())[0],401)
        self.assertEqual(self.request_raw('/api/health')[0],200)
    def test_users_are_isolated(self):
        _,_,cookie_a=self.register('usera','a@example.mx')
        _,_,cookie_b=self.register('userb','b@example.mx')
        s=default_scenario();s['name']='Solo de A'
        code,data,_=self.request_raw('/api/scenarios','POST',s,headers={'Cookie':cookie_a});self.assertEqual(code,201);sid=data['id']
        listed=self.request_raw('/api/scenarios',headers={'Cookie':cookie_b})[1]
        self.assertNotIn(sid,[row['id'] for row in listed])
        self.assertEqual(self.request_raw('/api/scenarios/'+sid,headers={'Cookie':cookie_b})[0],404)
        self.assertEqual(self.request_raw('/api/scenarios/'+sid,'PUT',s,headers={'Cookie':cookie_b})[0],404)
        self.assertEqual(self.request_raw('/api/scenarios/'+sid,'DELETE',headers={'Cookie':cookie_b})[0],404)
        s['ga']['generations']=5
        code,data,_=self.request_raw('/api/runs','POST',s,headers={'Cookie':cookie_a});self.assertEqual(code,202);rid=data['id']
        listed=self.request_raw('/api/runs',headers={'Cookie':cookie_b})[1]
        self.assertNotIn(rid,[row['id'] for row in listed])
        self.assertEqual(self.request_raw('/api/runs/'+rid,headers={'Cookie':cookie_b})[0],404)
    def test_first_user_claims_legacy_data(self):
        # Datos de antes del login, sin dueño.
        legacy=default_scenario();legacy['name']='Caso viejo sin dueño'
        with store.connect() as db:
            db.execute('INSERT INTO scenarios VALUES (?,?,?,?,?)',
                       ('legacy1',legacy['name'],'2026-01-01T00:00:00',
                        json.dumps(legacy),None))
            db.execute('INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?,?)',
                       ('runlegacy','Caso viejo','2026-01-01T00:00:00',
                        'completed',0,50,json.dumps(legacy),None,None,None))
        status,data,cookie=self.register('primero','primero@example.mx')
        self.assertEqual(status,201)
        listed=self.request_raw('/api/scenarios',headers={'Cookie':cookie})[1]
        names=[row['name'] for row in listed]
        self.assertIn('Caso viejo sin dueño',names)
        self.assertIn(legacy['name'],names)
        # Reclamó el caso viejo: no se le crea otro caso base encima.
        self.assertEqual(len(listed),1)
        runs=self.request_raw('/api/runs',headers={'Cookie':cookie})[1]
        self.assertIn('runlegacy',[row['id'] for row in runs])

if __name__=='__main__':unittest.main()
