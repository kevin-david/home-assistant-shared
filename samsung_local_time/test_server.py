import contextlib
import http.client
import io
import json
import socket
import threading
import time
import unittest
from email.utils import parsedate_to_datetime
from unittest.mock import patch

from server import TimeServer


class ResponderTests(unittest.TestCase):
    def setUp(self):
        self.log = io.StringIO()
        self.server = TimeServer(("127.0.0.1", 0), {"127.0.0.1"}, self.log)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def request(self, path="/api/v1/connect-test", host="info.cspserver.net", method="GET"):
        with contextlib.closing(http.client.HTTPConnection(*self.server.server_address, timeout=2)) as connection:
            connection.request(method, path, headers={"Host": host})
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()

    def test_serves_current_date_and_empty_body(self):
        status, headers, body = self.request()
        self.assertEqual((status, body), (200, b""))
        self.assertEqual(headers["Content-Length"], "0")
        self.assertLess(abs(parsedate_to_datetime(headers["Date"]).timestamp() - time.time()), 3)

    def test_rejects_other_hosts_paths_queries_and_methods(self):
        for arguments, expected in (({"host": "api.cspserver.net"}, 404),
                                    ({"path": "/api/v1/connect-test?secret=canary"}, 404),
                                    ({"method": "POST"}, 405)):
            with self.subTest(arguments=arguments):
                self.assertEqual(self.request(**arguments)[0], expected)
        self.assertNotIn("canary", self.log.getvalue())

    def test_rejects_unapproved_client(self):
        self.server.allowed_clients = {"192.0.2.1"}
        self.assertEqual(self.request()[0], 403)

    def test_unsane_clock_is_not_advertised_but_health_stays_live(self):
        with patch("server.time.time", return_value=0):
            status, headers, _ = self.request()
            self.assertEqual(status, 503)
            self.assertNotIn("Date", headers)
            self.assertEqual(self.request(path="/health")[0], 200)

    def test_logs_only_selected_fields(self):
        self.request()
        record = json.loads(self.log.getvalue())
        self.assertEqual(record["status"], 200)
        self.assertEqual(set(record), {"client", "status", "date"})

    def test_slow_header_client_is_disconnected(self):
        with contextlib.closing(socket.create_connection(self.server.server_address, timeout=7)) as client:
            stopped = threading.Event()

            def drip_header():
                while not stopped.is_set():
                    try:
                        client.sendall(b"G")
                    except OSError:
                        return
                    stopped.wait(0.25)

            sender = threading.Thread(target=drip_header)
            start = time.monotonic()
            sender.start()
            try:
                try:
                    self.assertEqual(client.recv(1), b"")
                except ConnectionResetError:
                    pass
                self.assertLess(time.monotonic() - start, 6)
            finally:
                stopped.set()
                sender.join()


if __name__ == "__main__":
    unittest.main()
