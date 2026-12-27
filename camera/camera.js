// SPDX-License-Identifier: MIT
// Called once at document start by workbench.c on the local Workbench only.
function camera(endpoint) {
  'use strict';
  const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
  async function call(route, payload, timeout = 4500) {
    const signal = AbortSignal.timeout(timeout);
    const init = {credentials: 'omit', referrerPolicy: 'no-referrer', signal};
    if (payload !== undefined) Object.assign(init, {method: 'POST', body: payload});
    const response = await fetch(endpoint + '/' + route, init);
    if (!response.ok) throw new Error('Camera unavailable');
    return response.status === 204 ? null : response.json();
  }

  function player(Manager) {
    const control = new Manager();
    let closed = false, session, img, note, ready;
    const firstFrame = new Promise(resolve => { ready = resolve; });
    const clear = () => {
      img?.remove();
      img?.removeAttribute('src');
      img = null;
      note?.remove();
      note = null;
      const old = session;
      session = null;
      if (old) return call('stop', old).catch(() => {});
    };
    const cancel = () => {
      closed = true;
      ready();
      window.removeEventListener('pagehide', cancel);
      clear();
    };
    control.on('disconnected', cancel);
    window.addEventListener('pagehide', cancel, {once: true});

    const place = (kind) => {
      const el = document.createElement(kind);
      el.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;object-fit:contain;' +
        'pointer-events:none;background:#080808;color:#fff;display:grid;place-items:center';
      control.videoElement.after(el);
      return el;
    };

    // Get a fresh, authorized session through Anycubic on every retry.
    async function attempt(printerId, options) {
      const auth = new Manager();
      let timer;
      try {
        await Promise.race([
          auth._fetchToken(printerId, options.shengwangRtcSupport),
          new Promise((_, reject) => { timer = setTimeout(reject, 20000); })
        ]);
      } finally { clearTimeout(timer); }
      if (closed) return;
      const {id} = await call('start', JSON.stringify({
        o: auth.options, e: auth.encryption, p: auth.printerUid
      }));
      session = id;
      if (closed) return clear();
      let broken = false, previous = 0, last = Date.now();
      while (!closed && control.videoElement.isConnected) {
        const status = await call(id + '/status');
        if (closed) return;
        if (status.frames !== previous) {
          previous = status.frames;
          last = Date.now();
        }
        if (broken || (previous && Date.now() - last > 7000)) break;
        if (status.state === 'playing' && !img) {
          img = place('img');
          img.alt = '';
          img.onerror = () => { broken = true; };
          img.src = endpoint + '/' + id + '/video';
        }
        if (img && img.naturalWidth && note) {
          note.remove();
          note = null;
          control.setState('connected');
          ready();
        }
        if (img && !img.naturalWidth && Date.now() - started > 30000) break;
        await sleep(img?.naturalWidth ? 1000 : 250);
      }
    }

    let started;
    async function watch(printerId, options) {
      control.setState('connecting');
      control.isPlaying = true;
      let failures = 0;
      while (!closed && control.videoElement?.isConnected) {
        note = place('div');
        note.textContent = failures ? 'Reconnecting to camera …' : 'Connecting to camera …';
        started = Date.now();
        try { await attempt(printerId, options); } catch { /* never log session data */ }
        if (closed) return;
        if (Date.now() - started > 60000) failures = 0;
        await clear();
        if (closed || ++failures > 3) break;
        // Keep the Stop action available when reconnecting after a frame loss.
        note = place('div');
        note.textContent = 'Reconnecting to camera …';
        await sleep(1000 * 2 ** (failures - 1));
        note?.remove();
      }
      if (!closed) fail();
    }
    function fail() {
      if (closed) return;
      control.isPlaying = false;
      control.setState('failed');
      control.emit('error', {message: 'Camera unavailable'});
    }
    control.connect = (printerId, options) => {
      watch(printerId, options).catch(fail);
      return firstFrame;
    };
    return control;
  }

  function install(component, Manager) {
    const methods = component?.methods;
    const check = component?.computed?.linuxCloudCameraUnsupported;
    if (!check || !methods?.startShengwangStream || !Manager?.prototype?._fetchToken) return;
    const originalStart = methods.startShengwangStream;
    component.computed.linuxCloudCameraUnsupported = function () {
      if (this.printerType === 'cloud' && this.shengwangRdtSupport) return false;
      return check.call(this);
    };
    methods.startShengwangStream = function (printer) {
      if (this.agoraManager) {
        this.agoraManager.off('disconnected', this.handleAgoraDisconnected);
        this.agoraManager.disconnect();
      }
      const manager = player(Manager);
      this.agoraManager = manager;
      manager.on('stateChange', this.handleAgoraStateChange);
      manager.on('connected', this.handleAgoraConnected);
      manager.on('disconnected', this.handleAgoraDisconnected);
      manager.on('error', this.handleAgoraError);
      // Keep Anycubic's own provider, printer selection, video target and stop logic.
      return originalStart.call(this, printer);
    };
  }

  // Intercept only the camera factory as the lazy Workbench chunk is registered.
  // Leave WebRTC, WebSocket, LAN, AWS and all other Vue components untouched.
  const chunks = window.webpackChunkorca_ac_web ||= [];
  let push = chunks.push;
  const manager = './src/utils/AgoraConnectionManager.js';
  Object.defineProperty(chunks, 'push', {
    configurable: true,
    get() { return push; },
    set(loader) {
      push = function (chunk) {
        const modules = chunk?.[1];
        if (modules?.[manager]) {
          const id = Object.keys(modules).find(k => k.includes('babel-loader') &&
            k.endsWith('/CameraModuleV3.vue?vue&type=script&lang=js'));
          if (id) {
            const original = modules[id];
            modules[id] = function (module, exports, require) {
              const value = original.apply(this, arguments);
              // A changed Workbench must keep working, only without the camera.
              try { install(exports.default, require(manager).AgoraConnectionManager); } catch { /* unknown version */ }
              return value;
            };
            Object.defineProperty(chunks, 'push', {value: loader, writable: true, configurable: true});
          }
        }
        return loader.apply(this, arguments);
      };
    }
  });
}
