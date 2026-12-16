import http.client
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

import config
from control import CarController
from dashboard import Dashboard, validate, private_ip


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.cfg = SimpleNamespace(**{k:v for k,v in vars(config).items() if k.isupper()})
        self.car = CarController(self.cfg)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/"trim.json"
        self.panel = Dashboard(False,False,0)
        self.addCleanup(self.panel.close)
        self.tick()

    def tick(self, throttle=0):
        inputs = (self.cfg.STICK_CENTER,throttle,0,True,0,False,.01,time.monotonic())
        out = self.car.update(*inputs)
        self.panel.tick(self.car,out,inputs,.01,inputs[-1],False,
                        lambda:self.car.alignment.save(self.path))

    def request(self,data=None,token=True):
        conn = http.client.HTTPConnection('127.0.0.1',self.panel.port,timeout=2)
        try:
            if data is None:
                conn.request('GET','/state')
            else:
                conn.request('POST','/tune',json.dumps(data),
                             {'X-Pit-Key':self.panel.key if token else 'bad'})
            r=conn.getresponse()
            return r.status,json.loads(r.read())
        finally:
            conn.close()

    def tune(self, moving=False):
        replies=[]
        worker=threading.Thread(target=lambda:replies.append(self.request(dict(
            level=0,gain=.71,bias=-.05))))
        worker.start()
        for _ in range(100):
            if not self.panel.pending.empty():
                break
            time.sleep(.002)
        self.tick(1 if moving else 0)
        worker.join()
        return replies[0][1]

    def test_hotspot_access(self):
        self.assertEqual(private_ip('192.168.43.222'), '192.168.43.222')
        for bad in ('0.0.0.0', '127.0.0.1', '8.8.8.8', 'example.com'):
            with self.assertRaises(ValueError):
                private_ip(bad)
        self.panel.access = 'session-key'
        self.assertEqual(self.request()[0],403)
        self.assertEqual(self.request(dict(level=0,gain=.6,bias=0))[0],403)
        link = http.client.HTTPConnection('127.0.0.1',self.panel.port, timeout=2)
        try:
            link.request('GET','/state', headers={'X-Pit-Access':'session-key'})
            res = link.getresponse()
            self.assertEqual(res.status,200)
            self.assertTrue(json.loads(res.read())['ready'])
        finally:
            link.close()

    def test_persistence(self):
        code,s=self.request()
        self.assertEqual(code,200)
        self.assertTrue(s['ready'])
        self.assertIn('Saved',self.tune())
        loaded=CarController(self.cfg)
        loaded.alignment.load(self.path)
        self.assertEqual(loaded.alignment.gain,.71)
        self.assertEqual(loaded.alignment.offsets,[-.05,0,0])
        self.assertTrue(loaded.alignment.manual[0])

    def test_recheck_motion(self):
        self.assertIn('Rejected',self.tune(True))
        self.assertFalse(self.path.exists())

    def test_preview_and_validation(self):
        self.panel.dry=True
        self.assertIn('Preview',self.tune())
        self.assertFalse(self.path.exists())
        self.assertEqual(self.request({},False)[0],403)
        for bad in [dict(level=True,gain=.5,bias=0),dict(level=0,gain=float('nan'),bias=0),
                    dict(level=0,gain=.5,bias=.51),dict(level=0,gain=.5,bias=0,throttle=1)]:
            self.assertFalse(validate(bad))
