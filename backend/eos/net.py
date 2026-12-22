"""Outbound connections to public addresses only.

The check happens at connect time and the socket goes to the checked IP, so redirects and DNS rebinding
cannot reach this computer or the local network.
"""
import ipaddress
import select
import socket
import threading
from socketserver import BaseRequestHandler, ThreadingTCPServer
from urllib.parse import urlsplit

import httpcore
import httpx


def public_ip(host: str, port: int) -> str:
    """Resolve once and return an address, refusing the name if any answer is not public."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise ValueError(f"Cannot find {host}")
    for info in infos:
        if not ipaddress.ip_address(info[4][0].split("%")[0]).is_global:
            raise PermissionError(f"{host} is a private or local address and is blocked")
    return infos[0][4][0]


class _PublicBackend(httpcore.SyncBackend):
    def connect_tcp(self, host, port, *args, **kwargs):
        # TLS still verifies the certificate against the original host name
        return super().connect_tcp(public_ip(host, port), port, *args, **kwargs)


def client(**kwargs) -> httpx.Client:
    transport = httpx.HTTPTransport()
    transport._pool._network_backend = _PublicBackend()  # httpx has no public hook for this
    return httpx.Client(transport=transport, **kwargs)


class _Proxy(BaseRequestHandler):
    """Minimal forward proxy for the automated browser: every connection it makes is checked."""

    def handle(self):
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.request.recv(65536)
            if not chunk or len(head) > 200_000:
                return
            head += chunk
        line, _, rest = head.partition(b"\r\n")
        try:
            method, target, version = line.decode("latin1").split(" ", 2)
            url = urlsplit("//" + target if method == "CONNECT" else target)
            port = url.port or (443 if method == "CONNECT" else 80)
            upstream = socket.create_connection((public_ip(url.hostname, port), port), timeout=30)
        except (ValueError, PermissionError, OSError):
            self.request.sendall(b"HTTP/1.1 403 Blocked\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            return
        with upstream:
            if method == "CONNECT":
                self.request.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
                extra = head.partition(b"\r\n\r\n")[2]
                if extra:
                    upstream.sendall(extra)
            else:
                # one request per connection, so a later request cannot slip to a different host unchecked
                headers, _, body = rest.partition(b"\r\n\r\n")
                kept = [h for h in headers.split(b"\r\n") if not h.lower().startswith((b"connection:", b"proxy-"))]
                path = (url.path or "/") + ("?" + url.query if url.query else "")
                upstream.sendall(b"\r\n".join([f"{method} {path} {version}".encode("latin1"), *kept,
                                               b"Connection: close", b"", body]))
            pair = [self.request, upstream]
            while True:
                ready = select.select(pair, [], [], 60)[0]
                if not ready:
                    return
                for s in ready:
                    try:
                        data = s.recv(65536)
                        if not data:
                            return
                        pair[1 - pair.index(s)].sendall(data)
                    except OSError:
                        return


class _Server(ThreadingTCPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        pass  # the browser dropping a connection is normal


def start_proxy() -> _Server:
    server = _Server(("127.0.0.1", 0), _Proxy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
