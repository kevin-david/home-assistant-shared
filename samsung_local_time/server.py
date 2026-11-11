"""Local replacement for the observed Samsung HTTP connectivity/time response."""
import ipaddress
import json
import os
import signal
import socket
import sys
import threading
import time
from datetime import UTC, datetime
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

# Reject an obviously wrong host clock; this is not an NTP synchronization check.
# The floor is the release date of this package, after the tested credentials.
MINIMUM_TIME = datetime(2026, 11, 11, tzinfo=UTC).timestamp()


class TimeHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def setup(self):
        super().setup()
        self.connection.settimeout(3)
        # A total deadline also closes clients that drip bytes below the timeout.
        self.deadline = threading.Timer(5, self.close_request)
        self.deadline.start()

    def close_request(self):
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def finish(self):
        self.deadline.cancel()
        super().finish()

    def log_message(self, *args):
        pass  # Request URLs and headers may contain private data.

    def do_GET(self):
        if self.path == "/health":
            self.send_reply(200)
        elif self.client_address[0] not in self.server.allowed_clients:
            self.send_reply(403)
        elif self.headers.get("Host") != "info.cspserver.net" or self.path != "/api/v1/connect-test":
            self.send_reply(404)
        elif time.time() < MINIMUM_TIME:
            self.send_reply(503)
        else:
            self.send_reply(200, formatdate(time.time(), usegmt=True))

    def do_POST(self):
        self.send_reply(405)

    do_PUT = do_POST
    do_DELETE = do_POST
    do_HEAD = do_POST
    do_OPTIONS = do_POST
    do_PATCH = do_POST

    def send_error(self, code, message=None, explain=None):
        self.send_reply(code)

    def send_reply(self, status, date=None):
        # send_response() would add an uncontrolled Date, including on failures.
        self.send_response_only(status)
        if date is not None:
            self.send_header("Date", date)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        if getattr(self, "path", None) != "/health":
            print(json.dumps({"client": self.client_address[0], "status": status, "date": date}),
                  file=self.server.request_log, flush=True)


class TimeServer(HTTPServer):
    # A synchronous server bounds resource use; only two small appliance requests
    # normally arrive every tens of seconds. Each client has a three-second limit.
    def __init__(self, address, allowed_clients, request_log=sys.stdout):
        self.allowed_clients = set(allowed_clients)
        self.request_log = request_log
        super().__init__(address, TimeHandler)


def main():
    options = json.loads(Path("/data/options.json").read_text())
    clients = {str(ipaddress.IPv4Address(value)) for value in options["allowed_clients"]}
    if not clients:
        raise ValueError("Configure at least one allowed client (the router SNAT address)")
    # Supervisor writes options.json as root:root 0600. Read it once, then shed
    # privileges before opening the listener; no HA credentials are requested.
    if os.geteuid() == 0:
        os.setgroups([])
        os.setgid(65534)
        os.setuid(65534)
    # Supervisor's init forwards SIGTERM. Exit through the server context manager.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    with TimeServer(("0.0.0.0", 18080), clients) as server:
        print("Samsung local time responder listening on port 18080", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
