// SPDX-License-Identifier: MIT
'use strict';
(async () => {
  const video = document.querySelector('video');
  const canvas = document.createElement('canvas');
  const ctx = canvas.getContext('2d', {alpha: false});
  const ticket = location.hash.slice(1);
  history.replaceState(null, '', location.pathname);
  const reply = await fetch('open', {method: 'POST', body: ticket});
  if (!reply.ok) return;
  const {o, e, p, publish} = await reply.json();
  const send = (action, body) => fetch('/' + publish + '/' + action, {method: 'POST', body});
  let done = false;
  const fail = () => {
    if (done) return;
    done = true;
    send('error', '').catch(() => {});
  };

  async function frame() {
    if (done) return;
    try {
      const width = Math.min(1280, video.videoWidth);
      const height = Math.round(width * video.videoHeight / video.videoWidth);
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
      }
      ctx.drawImage(video, 0, 0, width, height);
      const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', 0.84));
      if (!blob || !(await send('frame', blob)).ok) return fail();
      video.requestVideoFrameCallback(frame);
    } catch { fail(); }
  }

  try {
    AgoraRTC.setLogLevel(4);
    const client = AgoraRTC.createClient({mode: 'live', role: 'host', codec: 'h264'});
    let source;
    client.on('user-published', async (user, kind) => {
      if (kind !== 'video' || source || done) return;
      if (p != null && String(user.uid) !== String(p)) return;
      source = user;
      try {
        await client.subscribe(user, 'video');
        const track = user.videoTrack.getMediaStreamTrack();
        track.addEventListener('ended', fail, {once: true});
        video.srcObject = new MediaStream([track]);
        await video.play();
        video.requestVideoFrameCallback(frame);
      } catch { fail(); }
    });
    client.on('user-left', u => { if (source && source.uid === u.uid) fail(); });
    client.on('user-unpublished', (u, kind) => {
      if (kind === 'video' && source && source.uid === u.uid) fail();
    });
    client.on('connection-state-change', state => { if (state === 'DISCONNECTED') fail(); });
    if (e?.encryption_mode && e.encryption_key && e.encryption_kdf_salt) {
      const salt = Uint8Array.from(atob(e.encryption_kdf_salt), c => c.charCodeAt(0));
      await client.setEncryptionConfig(e.encryption_mode.toLowerCase().replaceAll('_', '-'),
        String(e.encryption_key), salt);
    }
    await client.join(o.appid, o.channel, o.token || null, o.uid ?? null);
  } catch { fail(); }
})().catch(() => {});
