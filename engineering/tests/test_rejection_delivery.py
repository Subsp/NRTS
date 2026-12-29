"""A denial must be sent first, even for a slow or incomplete small browser post."""
from email.message import Message
import http.client
from http.server import ThreadingHTTPServer
import json
from types import SimpleNamespace
from threading import Thread
from unittest import TestCase
from unittest.mock import Mock, call, patch

from nrts.engineering.host import Handler


class Delivery(TestCase):
    def listener(self, *lengths, **headers):
        msg=Message()
        for length in lengths:msg['Content-Length']=length
        for k,v in headers.items():msg[k]=v
        return SimpleNamespace(headers=msg,reply=Mock(),connection=Mock(),rfile=Mock())

    def test_refuses_before_discarding_and_never_parses(self):
        h=self.listener('11')
        def read(n):
            h.reply.assert_called_once_with(403,dict(error='拒绝'))
            return b'account' if n==11 else b'body'
        h.rfile.read1.side_effect=read
        with patch('nrts.engineering.host.json.loads',side_effect=AssertionError):
            Handler.reject_post(h,'拒绝')
        self.assertEqual(h.rfile.read1.call_args_list,[call(11),call(4)])
        self.assertTrue(all(0<c.args[0]<=.151 for c in h.connection.settimeout.call_args_list))

    def test_no_wait_for_unframed_large_or_ambiguous(self):
        for h in (self.listener(),self.listener('0'),self.listener('abc'),self.listener('8193'),
                  self.listener('8','8'),self.listener('8',**{'Transfer-Encoding':'chunked'}),
                  self.listener('8',Expect='100-continue')):
            Handler.reject_post(h,'拒绝')
            h.reply.assert_called_once_with(403,dict(error='拒绝'))
            h.rfile.read1.assert_not_called()

    def test_timeout_or_eof_never_causes_second_response(self):
        for condition in (TimeoutError(),ConnectionAbortedError(),b''):
            h=self.listener('300')
            h.rfile.read1.side_effect=[condition]
            Handler.reject_post(h,'拒绝')
            h.reply.assert_called_once_with(403,dict(error='拒绝'))
            h.rfile.read1.assert_called_once_with(300)

    def test_browser_receives_denial_on_loopback(self):
        with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
            server.addr='127.0.0.1:'+str(server.server_port)
            server.origin='http://'+server.addr
            server.desk=None
            thread=Thread(target=server.serve_forever,daemon=True)
            thread.start()
            try:
                for path in ('/api','/tools'):
                    with self.subTest(path=path):
                        client=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
                        try:
                            client.request('POST',path,b'{"op":"info"}',headers={'Content-Type':'application/json'})
                            response=client.getresponse()
                            self.assertEqual(response.status,403)
                            self.assertIn('error',json.loads(response.read()))
                        finally:client.close()
            finally:
                server.shutdown()
                thread.join(5)
