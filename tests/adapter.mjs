// SPDX-License-Identifier: MIT
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {EventEmitter} from 'node:events';

const window = new EventTarget();
const shown = new Set();
const video = {isConnected:true, after:element => shown.add(element)};
const document = {createElement(kind) {
  return {kind,style:{},naturalWidth:kind==='img'?640:0,remove(){shown.delete(this)},removeAttribute(){}};
}};
const calls = [];
async function fetch(url, init) {
  const route = url.split('test/')[1];
  calls.push([route,init.body]);
  return {ok:true, status:route==='stop'?204:200, json:async ()=>
    route==='start'?{id:'session'}:{state:'playing',frames:calls.length}};
}
const scope={window,document,fetch,AbortSignal,clearTimeout,setTimeout:(fn,n)=>setTimeout(fn, n===20000?n:10)};
const script=readFileSync(new URL('../camera/camera.js',import.meta.url),'utf8');
vm.runInNewContext(script+';camera("http://test")',scope);
const queue=window.webpackChunkorca_ac_web;
const manager='./src/utils/AgoraConnectionManager.js';
const camera='babel-loader!/CameraModuleV3.vue?vue&type=script&lang=js';
const component={computed:{linuxCloudCameraUnsupported(){return this.printerType==='cloud'}},
  methods:{startShengwangStream(printer){
    this.agoraManager.videoElement=video;
    return this.agoraManager.connect(printer.id,{shengwangRtcSupport:true});
  }}};
class Manager extends EventEmitter {
  _fetchToken(id){this.options={appid:'test',channel:id}}
  setState(s){this.emit(s)}
  disconnect(){this.emit('disconnected')}
}
const load=([ids,modules])=>modules[camera]({}, {}, ()=>({AgoraConnectionManager:Manager}));
queue.push=load;
queue.push([['test'],{[manager]:()=>{},[camera]:(m,exports)=>{exports.default=component}}]);
assert.equal(queue.push,load);
const check=component.computed.linuxCloudCameraUnsupported;
assert.equal(check.call({printerType:'lan'}),false);
assert.equal(check.call({printerType:'cloud',shengwangRdtSupport:false}),true);
assert.equal(check.call({printerType:'cloud',shengwangRdtSupport:true}),false);
let playing=false;
const ui={handleAgoraConnected(){playing=true},handleAgoraDisconnected(){playing=false},
  handleAgoraError(){throw Error('unexpected failure')},handleAgoraStateChange(){}};
await component.methods.startShengwangStream.call(ui,{id:42});
assert.equal(playing,true);
assert.equal(shown.size,1);
assert.equal([...shown][0].src,'http://test/session/video');
ui.agoraManager.disconnect();
await new Promise(resolve=>setTimeout(resolve,30));
assert.equal(shown.size,0);
assert.equal(playing,false);
assert.deepEqual(calls.map(([route])=>route),['start','session/status','stop']);
assert.equal(calls.at(-1)[1],'session');

// An unknown Workbench version must load normally, without the camera.
for (const broken of [() => { throw Error('moved'); }, () => ({}), () => ({AgoraConnectionManager: class {}})]) {
  const other = new EventTarget();
  vm.runInNewContext(script + ';camera("http://test")', {...scope, window: other});
  const plain = {computed: {linuxCloudCameraUnsupported() { return true; }}, methods: {startShengwangStream() {}}};
  const before = plain.methods.startShengwangStream;
  let loaded = 0;
  other.webpackChunkorca_ac_web.push = ([, modules]) => { loaded++; modules[camera]?.({}, {}, broken); };
  other.webpackChunkorca_ac_web.push([['x'], {unrelated() {}}]);
  other.webpackChunkorca_ac_web.push([['y'], {[manager]: () => {}, [camera]: (m, exports) => { exports.default = plain; }}]);
  assert.equal(loaded, 2);
  assert.equal(plain.methods.startShengwangStream, before);
}
console.log('Workbench adapter OK');
