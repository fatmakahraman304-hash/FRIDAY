// Hands the microphone's samples to web/app.js (addModule).
class P extends AudioWorkletProcessor {
  process(i) { const c = i[0] && i[0][0]; if (c) this.port.postMessage(c.slice(0)); return true; }
}
registerProcessor('jp', P);
