import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer
from app import server, store
from app.model import default_scenario

class APITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();store.DATA=Path(cls.tmp.name);store.SQLITE_DB=store.DATA/'test.sqlite3';store.init_db(default_scenario)
        cls.http=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
        cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True);cls.thread.start()
        cls.url=f'http://127.0.0.1:{cls.http.server_port}'
    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown();cls.http.server_close();cls.tmp.cleanup()
    def request(self,path,method='GET',data=None,headers=None):
        headers=headers or {}
        if data is not None:headers['Content-Type']='application/json'
        req=urllib.request.Request(self.url+path,method=method,data=json.dumps(data).encode() if data is not None else None,headers=headers)
        try:response=urllib.request.urlopen(req)
        except urllib.error.HTTPError as e:response=e
        body=response.read();value=json.loads(body) if 'application/json' in response.headers.get('Content-Type','') else body.decode('utf-8-sig')
        status,headers=response.status,response.headers
        response.close()
        return status,value,headers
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

if __name__=='__main__':unittest.main()
