# SPDX-License-Identifier: MIT
"""Loopback-only, single viewer bridge. Never write channel data or video to disk."""
import contextlib
import http.server
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = Path(__file__).resolve().parent
FLAGS = ['--headless=new', '--no-first-run', '--no-default-browser-check',
         '--disable-extensions', '--disable-sync', '--mute-audio', '--disable-background-networking',
         '--disable-background-timer-throttling', '--disable-renderer-backgrounding',
         '--autoplay-policy=no-user-gesture-required', '--password-store=basic']
STALE, START_TIMEOUT, ABANDONED = 6, 23, 16


def key():
    return secrets.token_urlsafe(24)


def log(event):
    # All callers supply fixed event names, never exception messages or URLs.
    print(time.strftime('%H:%M:%S'), event, file=sys.stderr, flush=True)


class Stream:
    def __init__(self, args):
        self.sid, self.ticket, self.publisher = key(), key(), key()
        self.args = args
        self.status = 'starting'
        self.started = self.seen = time.monotonic()
        self.updated = 0
        self.frame = b''
        self.seq = 0
        self.proc = self.profile = None

    def launch(self, base):
        exe = shutil.which('chromium') or shutil.which('google-chrome-stable') or shutil.which('brave')
        if not exe:
            raise FileNotFoundError()
        self.profile = tempfile.TemporaryDirectory(prefix='ac2-', dir=os.getenv('XDG_RUNTIME_DIR') or None)
        self.proc = subprocess.Popen(
            [exe, *FLAGS, '--user-data-dir=' + self.profile.name, base + '/view/#' + self.ticket],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True, close_fds=True)

    def close(self):
        if self.proc and self.proc.poll() is None:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(self.proc.pid, signal.SIGTERM)
                try:
                    self.proc.wait(2)
                except subprocess.TimeoutExpired:
                    os.killpg(self.proc.pid, signal.SIGKILL)
                    self.proc.wait()
        if self.profile:
            with contextlib.suppress(OSError):
                self.profile.cleanup()

    def check(self, now):
        if now - self.seen > ABANDONED:
            return 'abandoned'
        if self.proc is not None and self.proc.poll() is not None:
            return 'closed'
        if self.seq and now - self.updated > STALE:
            return 'stale'
        if not self.seq and now - self.started > START_TIMEOUT:
            return 'timeout'
        return None


class Bridge(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 16

    def __init__(self, sdk):
        super().__init__(('127.0.0.1', 0), Request)
        self.host = '127.0.0.1:' + str(self.server_port)
        self.base = 'http://' + self.host
        self.viewer = key()
        self.sdk = sdk
        self.changed = threading.Condition()
        self.current = None

    def handle_error(self, request, address):
        log('request failed')

    def stop(self, stream, reason):
        with self.changed:
            if stream is None or stream is not self.current:
                return
            self.current = None
            stream.args = None
            stream.frame = b''
            self.changed.notify_all()
        log(reason)
        stream.close()

    def start(self, args):
        with self.changed:
            if self.current:
                return 409, {}
            s = self.current = Stream(args)
            try:
                s.launch(self.base)
            except OSError:
                self.stop(s, 'failed to start browser')
                return 503, {}
            log('starting')
            return 200, {'id': s.sid}

    def watchdog(self):
        with self.changed:
            s = self.current
            reason = s and s.check(time.monotonic())
        if reason:
            self.stop(s, reason)


class Request(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    timeout = 5

    def log_message(self, *args):
        pass

    def send_headers(self, status, mime, length=None):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        if length is not None:
            self.send_header('Content-Length', str(length))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        origin = self.headers.get('Origin')
        if origin in ('null', 'pages://localhost'):
            self.send_header('Access-Control-Allow-Origin', origin)
        self.end_headers()

    def reply(self, status, data=b'', mime='application/json'):
        if not isinstance(data, bytes):
            data = json.dumps(data, separators=(',', ':')).encode()
        self.send_headers(status, mime, len(data))
        self.wfile.write(data)

    def route(self):
        if self.headers.get('Host') != self.server.host:
            return []
        if self.headers.get('Origin') not in (None, 'null', 'pages://localhost', self.server.base):
            return []
        return self.path.split('/')[1:]

    def do_GET(self):
        path = self.route()
        if len(path) == 2 and path[0] == 'view':
            files = {'': (HERE/'receiver.html', 'text/html; charset=utf-8'),
                     'receiver.js': (HERE/'receiver.js', 'text/javascript'),
                     'agora.js': (self.server.sdk, 'text/javascript')}
            if path[1] in files:
                file, mime = files[path[1]]
                return self.reply(200, file.read_bytes(), mime)
        if len(path) != 3 or path[0] != self.server.viewer:
            return self.reply(404)
        with self.server.changed:
            s = self.server.current
            if not s or s.sid != path[1]:
                return self.reply(410)
            if path[2] == 'status':
                s.seen = time.monotonic()
                result = {'state': s.status, 'frames': s.seq}
            elif path[2] != 'video':
                return self.reply(404)
        if path[2] == 'status':
            return self.reply(200, result)
        self.mjpeg(s)

    def mjpeg(self, s):
        # Never enqueue frames. A slow viewer gets only the most recent one.
        self.close_connection = True
        self.send_headers(200, 'multipart/x-mixed-replace; boundary=acnextframe')
        last = 0
        try:
            while True:
                with self.server.changed:
                    self.server.changed.wait_for(lambda: s.seq != last or s is not self.server.current, 10)
                    if s is not self.server.current or s.seq == last:
                        break
                    last, frame = s.seq, s.frame
                self.wfile.write(b'--acnextframe\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n' % len(frame))
                self.wfile.write(frame)
                self.wfile.write(b'\r\n')
            self.wfile.write(b'--acnextframe--\r\n')
        except (ConnectionError, socket.timeout):
            self.server.stop(s, 'viewer closed')

    def do_POST(self):
        path = self.route()
        try:
            n = int(self.headers.get('Content-Length', -1))
        except ValueError:
            n = -1
        if len(path) != 2 or not 0 <= n <= (4194304 if path[1] == 'frame' else 32768):
            self.close_connection = True
            return self.reply(400)
        data = self.rfile.read(n)
        auth, action = path
        srv = self.server
        if auth == srv.viewer and action == 'start':
            try:
                args = json.loads(data)
                if not isinstance(args, dict) or not isinstance(args.get('o'), dict) or not args['o'].get('appid') or not args['o'].get('channel'):
                    return self.reply(400)
            except (ValueError, RecursionError):
                return self.reply(400)
            return self.reply(*srv.start(args))
        with srv.changed:
            s = srv.current
            if not s:
                return self.reply(410)
            if auth == srv.viewer and action == 'stop' and data == s.sid.encode():
                reason = 'stopped'
            elif self.headers.get('Origin') != srv.base:
                return self.reply(404)
            elif auth == 'view' and action == 'open' and s.args and data == s.ticket.encode():
                args, s.args = s.args, None
                s.ticket = None
                return self.reply(200, dict(args, publish=s.publisher))
            elif auth == s.publisher and action == 'frame':
                if not data.startswith(b'\xff\xd8') or not data.endswith(b'\xff\xd9'):
                    return self.reply(400)
                if not s.seq:
                    log('playing')
                s.frame, s.updated = data, time.monotonic()
                s.status = 'playing'
                s.seq += 1
                srv.changed.notify_all()
                return self.reply(204)
            elif auth == s.publisher and action == 'error':
                reason = 'receiver failed'
            else:
                return self.reply(404)
        srv.stop(s, reason)
        self.reply(204)


def main():
    parent = os.pidfd_open(int(sys.argv[1]))
    server = Bridge(Path(sys.argv[2]))
    import select
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(server.base + '/' + server.viewer, flush=True)
    sys.stdout.close()
    try:
        while not select.select([parent], [], [], 0.5)[0]:
            server.watchdog()
    finally:
        server.shutdown()
        server.stop(server.current, 'exited')
        server.server_close()
        os.close(parent)


if __name__ == '__main__':
    main()
