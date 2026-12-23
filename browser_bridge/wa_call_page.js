// FRIDAY Köprüsü — runs inside web.whatsapp.com itself (MAIN world, before WhatsApp's own code).
//
// While FRIDAY is on a call (armed): WhatsApp's request for a microphone gets FRIDAY's voice instead of the real
// one, and what WhatsApp plays from the other side is also handed to FRIDAY. At every other moment nothing changes:
// the owner's own calls use the owner's own microphone and nothing is listened to. It carries sound only, both ways.
(() => {
  if (window.__fridayCall) return;
  Object.defineProperty(window, '__fridayCall', {value: true});
  const md = navigator.mediaDevices;
  if (!md || !window.AudioContext) return;
  const realMic = md.getUserMedia.bind(md), realList = md.enumerateDevices.bind(md);
  const realQuery = navigator.permissions && navigator.permissions.query.bind(navigator.permissions);
  const Ctx = window.AudioContext, plug = AudioNode.prototype.connect;
  let armed = false, out = null, voice = null, room = null, ear = null, earIn = null, until = 0, sources = new Set();
  let micAsked = 0, heard = 0, realStream = null, realNode = null;
  const outputs = new Set(), players = new Set(), tapped = new WeakMap();
  const emit = m => document.dispatchEvent(new CustomEvent('friday-call-out', {detail: JSON.stringify(m)}));

  // ── FRIDAY's ear: everything WhatsApp plays, 16 kHz mono ──
  function tapStream(stream) {
    try { const s = ear.createMediaStreamSource(stream); plug.call(s, earIn); return s; } catch (e) { return null; }
  }
  function tapNode(node) {                           // WhatsApp's own sound graph, just before the loudspeaker
    if (!armed || tapped.get(node) === earIn) return;
    try { const d = node.context.createMediaStreamDestination(); plug.call(node, d); if (tapStream(d.stream)) tapped.set(node, earIn); } catch (e) {}
  }
  function tapPlayer(el) {                           // <audio>/<video> fed by a live stream; ringtones are files
    const s = el.srcObject;
    if (!armed || el.muted || !(s instanceof MediaStream) || !s.getAudioTracks().length || tapped.get(s) === earIn) return;
    if (tapStream(s)) tapped.set(s, earIn);
  }
  AudioNode.prototype.connect = function (to, ...rest) {
    const r = plug.call(this, to, ...rest);
    if (to instanceof AudioDestinationNode && this.context !== out && this.context !== ear) { outputs.add(this); tapNode(this); }
    return r;
  };
  const src = Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, 'srcObject');
  Object.defineProperty(HTMLMediaElement.prototype, 'srcObject', {...src, set(v) {
    src.set.call(this, v);
    if (v) { players.add(this); setTimeout(() => tapPlayer(this), 0); if (v.addEventListener) v.addEventListener('addtrack', () => tapPlayer(this)); }
    else players.delete(this);
  }});

  // ── FRIDAY's mouth: the "microphone" WhatsApp gets while armed ──
  md.getUserMedia = async function (want) {
    if (!armed || !want) return realMic(want);
    if (!want.audio) throw new DOMException('Requested device not found', 'NotFoundError');   // FRIDAY never opens the camera
    micAsked++;
    return new MediaStream(voice.stream.getAudioTracks().map(t => t.clone()));
  };
  md.enumerateDevices = async function () {
    const all = await realList();
    return armed && !all.some(d => d.kind === 'audioinput')
      ? [...all.filter(d => d.kind !== 'videoinput'), {deviceId: 'default', groupId: 'friday', kind: 'audioinput', label: 'FRIDAY', toJSON() { return {}; }}] : armed ? all.filter(d => d.kind !== 'videoinput') : all;
  };
  if (realQuery) navigator.permissions.query = async function (q) {
    const r = await realQuery(q);
    if (!armed || !q || q.name !== 'microphone' || r.state === 'granted') return r;
    return new Proxy(r, {get: (t, k) => k === 'state' || k === 'status' ? 'granted' : typeof t[k] === 'function' ? t[k].bind(t) : t[k]});
  };

  const bytes = b64 => { const s = atob(b64), a = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) a[i] = s.charCodeAt(i); return a; };
  function speak(b64) {                              // 24 kHz PCM16, played one after another
    const pcm = new Int16Array(bytes(b64).buffer), buf = out.createBuffer(1, pcm.length, 24000), ch = buf.getChannelData(0);
    for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i] / 32768;
    const n = out.createBufferSource(); n.buffer = buf; plug.call(n, voice); plug.call(n, room);
    until = Math.max(until, out.currentTime + 0.05);
    n.start(until); until += buf.duration;
    sources.add(n); n.onended = () => sources.delete(n);
  }
  function hush() { sources.forEach(n => { try { n.stop(); } catch (e) {} }); sources.clear(); until = 0; }
  async function arm() {
    if (armed) return;
    out = new Ctx({sampleRate: 24000}); voice = out.createMediaStreamDestination();
    room = out.createGain(); room.gain.value = 0; plug.call(room, out.destination);   // FRIDAY in the owner's room, when he listens
    ear = new Ctx({sampleRate: 16000}); earIn = ear.createGain();
    const rec = ear.createScriptProcessor(1024, 1, 1);
    rec.onaudioprocess = e => {
      const f = e.inputBuffer.getChannelData(0), p = new Int16Array(f.length); let top = 0;
      for (let i = 0; i < f.length; i++) { const v = Math.max(-1, Math.min(1, f[i])); if (Math.abs(v) > top) top = Math.abs(v); p[i] = v * 32767; }
      if (top > 0.01) heard++;
      if (!heard) return;                            // nothing has been played in this window yet
      let s = ''; const b = new Uint8Array(p.buffer); for (let i = 0; i < b.length; i++) s += String.fromCharCode(b[i]);
      emit({audio: btoa(s)});
    };
    plug.call(earIn, rec); plug.call(rec, ear.destination);
    micAsked = heard = 0; armed = true;
    outputs.forEach(tapNode); players.forEach(tapPlayer);
    out.resume().catch(() => {}); ear.resume().catch(() => {});
  }
  function disarm() {
    if (!armed) return;
    armed = false; hush();
    if (realStream) realStream.getTracks().forEach(t => t.stop());
    [out, ear].forEach(c => c.close().catch(() => {}));
    out = voice = room = ear = earIn = realStream = realNode = null;
  }
  async function handover() {                        // the owner takes the call: his own microphone into the same line
    hush();
    realStream = await realMic({audio: true});
    realNode = out.createMediaStreamSource(realStream); plug.call(realNode, voice);
  }
  document.addEventListener('friday-call-in', async ev => {
    const m = JSON.parse(ev.detail); let r = {};
    try {
      if (m.cmd === 'arm') await arm();
      else if (m.cmd === 'disarm') disarm();
      else if (m.cmd === 'audio' && armed) speak(m.data);
      else if (m.cmd === 'hush' && armed) hush();
      else if (m.cmd === 'listen' && armed) room.gain.value = m.data === 'on' ? 1 : 0;
      else if (m.cmd === 'handover' && armed) await handover();
      if (armed && out.state !== 'running') { out.resume().catch(() => {}); ear.resume().catch(() => {}); }
      r = {armed, listen: !!(armed && room.gain.value), mic: micAsked, heard, sound: armed ? out.state : '', left: armed ? Math.max(0, until - out.currentTime) : 0};
    } catch (e) { r = {error: String(e && e.message || e).slice(0, 200)}; }
    emit({n: m.n, page: r});
  });
})();
