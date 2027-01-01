"""Standalone, unauthenticated panel diagnostics for Linux Python 3.8+."""
import base64
import hashlib
import http.client
import os
import signal
import socket
import ssl
import statistics
import sys
import time
from urllib.parse import urlsplit


def deadline(*_):
    raise TimeoutError("sample deadline")


def check(stream, target, mode):
    if mode == "https":
        request = "POST /agent/check HTTP/1.1\r\nContent-Length: 0\r\nConnection: close"
    else:
        key = base64.b64encode(os.urandom(16)).decode()
        request = ("GET /agent/check-wss HTTP/1.1\r\nConnection: Upgrade\r\nUpgrade: websocket"
                   f"\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: {key}")
    stream.sendall(f"{request}\r\nHost: {target.netloc}\r\n\r\n".encode())
    with http.client.HTTPResponse(stream) as reply:
        reply.begin()
        if mode == "https":
            return reply.status == 200 and reply.read(18) == b"lightnet-agent-ok"
        digest = hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()
        return (reply.status == 101 and reply.getheader("Upgrade", "").lower() == "websocket"
                and reply.getheader("Connection", "").lower() == "upgrade"
                and reply.getheader("Sec-WebSocket-Accept") == base64.b64encode(digest).decode()
                and reply.fp.read(4) == b"\x81\x02ok")


def main(url, mode):
    target = urlsplit(url)
    if mode not in ("tls", "https", "wss") or target.scheme != "https" or not target.hostname:
        raise SystemExit("Invalid test")
    ctx = ssl.create_default_context()
    if mode == "tls":
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    signal.signal(signal.SIGALRM, deadline)
    samples = []
    for i in range(5):
        stage = "DNS/TCP"
        start = time.monotonic()
        signal.alarm(10)
        try:
            with socket.create_connection((target.hostname, target.port or 443), 6) as sock:
                tcp = time.monotonic()
                stage = "TLS"
                with ctx.wrap_socket(sock, server_hostname=target.hostname) as stream:
                    tls = time.monotonic()
                    stage = mode.upper()
                    if mode != "tls" and not check(stream, target, mode):
                        raise ValueError("unexpected response")
                    total = (time.monotonic() - start) * 1000
                    samples.append(total)
                    print(f"{i+1} {stage} OK DNS/TCP={(tcp-start)*1000:.0f} TLS={(tls-tcp)*1000:.0f} total={total:.0f} ms", flush=True)
        except (OSError, ValueError, http.client.HTTPException) as exc:
            print(i+1, stage, type(exc).__name__, str(exc)[:100], flush=True)
        finally:
            signal.alarm(0)
        if i < 4:
            time.sleep(.5)
    print(f"{mode} success={len(samples)}/5")
    if samples:
        print("min/median/max ms:", *(round(x, 1) for x in (min(samples), statistics.median(samples), max(samples))))
    return int(len(samples) != 5)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
