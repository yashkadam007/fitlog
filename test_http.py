import http.client
import json
import os
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import server


class HttpTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.enterContext(patch.object(server, 'DB', root / 'test.db'))
        self.enterContext(patch.dict(os.environ, FITLOG_HOSTS="test"))
        server.init()
        self.path = str(root / 'test.sock')
        httpd = server.Server(self.path, server.Handler)
        thread = threading.Thread(target=httpd.serve_forever, args=(0.03,), daemon=True)
        thread.start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)

    def request(self, method, path, body=None, **headers):
        c = http.client.HTTPConnection('test')
        c.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        c.sock.connect(self.path)
        try:
            c.request(method, path, body, headers)
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def test_record_then_reload(self):
        body = json.dumps(dict(op="log",date="2025-10-03",kind="run",km=5,title="Easy"))
        self.assertEqual(self.request("POST","/api/edit",body)[0],403)
        self.assertEqual(self.request("GET","/api/state",Origin="https://invalid.test")[0],403)
        self.assertEqual(self.request("POST","/api/edit",body,**{"X-Fitlog":"1"})[0],200)
        loaded = json.loads(self.request("GET","/api/state")[1])
        self.assertEqual(loaded["entries"][0]["km"],5)

    def test_import_twice(self):
        data = b'title,start_time,end_time,exercise_title,weight_kg,reps,set_type\nPush,"02 Jan 2024, 07:00","02 Jan 2024, 07:45",Press,20,8,normal\n'
        for _ in range(2):
            self.assertEqual(self.request("POST","/api/hevy",data,**{"X-Fitlog":"1"})[0],200)
        loaded = json.loads(self.request("GET","/api/state")[1])
        self.assertEqual(len(loaded["entries"]),1)
