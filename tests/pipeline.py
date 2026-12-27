# SPDX-License-Identifier: MIT
"""Real headless Chromium, real Agora SDK file, drawn test picture. No printer and no Agora session."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import time
import threading
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'camera'))
import bridge

# Keep the SDK's own client, but let join() publish a canvas instead of calling Agora.
FAKE = '''
;(() => {
  const create = AgoraRTC.createClient.bind(AgoraRTC);
  AgoraRTC.createClient = config => {
    const client = create(config), on = {};
    client.on = (name, fn) => { on[name] = fn; };
    client.subscribe = async () => {};
    client.join = async (appid, channel) => {
      if (appid !== 'TEST' || channel !== 'TEST') throw Error('wrong session');
      const canvas = document.createElement('canvas'), ctx = canvas.getContext('2d');
      canvas.width = 1920; canvas.height = 1080;
      let n = 0;
      setInterval(() => { ctx.fillStyle = ['#c33', '#3c3', '#33c'][n++ % 3]; ctx.fillRect(0, 0, 1920, 1080); }, 100);
      const track = canvas.captureStream(10).getVideoTracks()[0];
      const user = uid => ({uid, videoTrack: {getMediaStreamTrack: () => track}});
      on['user-published'](user(1), 'video');
      on['user-published'](user(7), 'video');
    };
    return client;
  };
})();
'''


def main():
    with tempfile.TemporaryDirectory() as tmp:
        sdk = Path(tmp)/'agora.js'
        sdk.write_text(Path(sys.argv[1]).read_text() + FAKE)
        server = bridge.Bridge(sdk)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = server.base + '/' + server.viewer
        body = json.dumps({'o': {'appid': 'TEST', 'channel': 'TEST'}, 'p': 7}).encode()
        try:
            began = time.monotonic()
            sid = json.load(urllib.request.urlopen(url + '/start', body, 5))['id']
            pid, profile = server.current.proc.pid, server.current.profile.name
            with urllib.request.urlopen(url + '/' + sid + '/video', timeout=20) as video:
                sizes = []
                while len(sizes) < 20:
                    line = video.readline()
                    if line.startswith(b'Content-Length'):
                        video.readline()
                        frame = video.read(int(line.split(b':')[1]))
                        assert frame[:2] == b'\xff\xd8' and frame[-2:] == b'\xff\xd9'
                        sof = frame.find(b'\xff\xc0')
                        sizes.append((int.from_bytes(frame[sof+7:sof+9]), int.from_bytes(frame[sof+5:sof+7])))
                        if len(sizes) == 1:
                            first = time.monotonic() - began
            assert set(sizes) == {(1280, 720)}, sizes
            urllib.request.urlopen(url + '/stop', sid.encode(), 10)
            assert server.current is None and not Path(profile).exists()
            left = subprocess.run(['pgrep', '-g', str(pid)], capture_output=True, text=True).stdout.split()
            assert not left, left
            print(f'Browser pipeline OK: 20 frames at 1280x720, first after {first:.1f} s, nothing left running')
        finally:
            server.stop(server.current, 'test ended')
            server.shutdown()
            server.server_close()


if __name__ == '__main__':
    main()
