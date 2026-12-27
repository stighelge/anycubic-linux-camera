# SPDX-License-Identifier: MIT
"""No printer, browser, camera data or network outside 127.0.0.1."""
import contextlib
import http.client
import json
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'camera'))
import bridge


class TestBridge(unittest.TestCase):
    def setUp(self):
        self.server = bridge.Bridge(Path('not-used'))
        self.addCleanup(self.server.server_close)
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.server.shutdown)
        launch = patch.object(bridge.Stream, 'launch', lambda *_: None)
        launch.start()
        self.addCleanup(launch.stop)
        self.url = '/' + self.server.viewer + '/'

    def request(self, path, data=None, status=200, origin='null'):
        with contextlib.closing(http.client.HTTPConnection(self.server.host, timeout=2)) as conn:
            conn.request('GET' if data is None else 'POST',path,body=data,headers={'Origin':origin})
            r=conn.getresponse()
            self.assertEqual(r.status,status)
            return json.loads(r.read() or '{}')

    def start(self):
        sid=self.request(self.url+'start', '{"o":{"appid":"TEST","channel":"TEST"}}')['id']
        self.assertEqual(sid,self.server.current.sid)
        return sid

    def test_bad_input_and_cross_origin(self):
        self.request(self.url+'start',b'{}',400)
        self.request(self.url+'start',b'broken',400)
        self.request('/invalid/start',b'{}',410)
        self.request(self.url+'start',b'{}',400,'https://example.org')
        self.assertIsNone(self.server.current)

    def test_session_scope(self):
        sid=self.start()
        old=self.server.current
        ticket=old.ticket
        self.request('/view/open',ticket,404)
        data=self.request('/view/open',ticket,origin=self.server.base)
        self.assertEqual(data['publish'],old.publisher)
        self.assertIsNone(old.args)
        self.request('/view/open',ticket,404,self.server.base)
        self.request(self.url+'start','{"o":{"appid":"TEST","channel":"TEST"}}',409)
        self.request(self.url+'stop',sid,204)
        self.assertNotEqual(self.start(), sid)
        self.request(self.url+'stop',sid,404)
        self.request('/'+old.publisher+'/frame',b'\xff\xd8x\xff\xd9',404,self.server.base)
        self.request(self.url+sid+'/status',status=410)
        self.assertEqual(self.server.current.seq,0)

    def test_live_stream_and_freeze(self):
        sid=self.start()
        s=self.server.current
        route='/'+s.publisher+'/frame'
        self.request(route,b'invalid',400,self.server.base)
        with contextlib.closing(http.client.HTTPConnection(self.server.host,timeout=2)) as video:
            video.request('GET',self.url+sid+'/video')
            response=video.getresponse()
            self.assertEqual(response.status,200)
            self.assertTrue(response.getheader('Content-Type').startswith('multipart/x-mixed-replace'))
            for i in range(3):
                frame=b'\xff\xd8'+bytes([i])+b'\xff\xd9'
                self.request(route,frame,204,self.server.base)
                self.assertEqual(response.readline(),b'--acnextframe\r\n')
                self.assertEqual(response.readline(),b'Content-Type: image/jpeg\r\n')
                self.assertEqual(response.readline(),b'Content-Length: 5\r\n')
                self.assertEqual(response.readline(),b'\r\n')
                self.assertEqual(response.read(7),frame+b'\r\n')
            self.assertEqual(self.request(self.url+sid+'/status'),{'state':'playing','frames':3})
            s.updated-=bridge.STALE+1
            self.server.watchdog()
            self.assertEqual(response.read(),b'--acnextframe--\r\n')
            self.assertFalse(s.frame)
            self.assertIsNone(self.server.current)

    def test_orphan_and_timeout(self):
        self.start()
        self.server.current.seen-=bridge.ABANDONED+1
        self.server.watchdog()
        self.assertIsNone(self.server.current)
        self.start()
        self.server.current.started-=bridge.START_TIMEOUT+1
        self.server.watchdog()
        self.assertIsNone(self.server.current)


if __name__=='__main__':
    unittest.main()
