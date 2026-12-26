/* How soon FRIDAY answers on the phone: the end of a sentence is noticed here and told to the server at once, which otherwise waits
 * about 0.8 s of silence first. The same rules as core/pace.py, where they are explained; tests/test_pace.py keeps the two alike. */
(function (root) {
  'use strict';
  const PAUSE = 0.5, MOST = 0.8, STEP = 0.1, CALM = 8, GOES_ON = 1.2, LEAST_VOICE = 3, FLOOR_BLOCKS = 90;
  const OPEN = new Set(('ve veya ya yada ama fakat ancak lakin cunku yani sey sonra once bir bu su o ile icin gibi eger ki hem en daha cok mesela ornegin hatta ayrica ' +
    'diye kadar gore dogru ii iii ee eee e aa sen ben bana sana onu bunu sunu the a and or but to of').split(' '));
  const LEADS_ON = /(?:[iu]p|ken|arak|erek|inca|ince|unca)$/, PLAIN = { 'ı': 'i', 'ö': 'o', 'ü': 'u', 'ç': 'c', 'ş': 's', 'ğ': 'g', 'â': 'a', 'î': 'i', 'û': 'u' };
  const fold = t => String(t).replace(/I/g, 'ı').replace(/İ/g, 'i').toLowerCase().replace(/[ıöüçşğâîû]/g, c => PLAIN[c]);
  const round = v => Math.round(v * 100) / 100;
  function unfinished(text) {
    text = String(text).trim();
    if (/(?:\.\.\.|[…,:-])$/.test(text)) return true;
    if (/[?!]$/.test(text)) return false;
    const words = fold(text).match(/[\p{L}\p{N}]+/gu) || [];
    if (!words.length) return false;
    const last = words[words.length - 1];
    return OPEN.has(last) || (last.length > 3 && words.length > 1 && LEADS_ON.test(last));
  }
  class Pace {
    constructor(pause) {
      this.pause = typeof pause === 'number' && pause === pause ? Math.min(MOST, Math.max(PAUSE, pause)) : PAUSE;
      this.levels = []; this.run = 0; this.open = false; this.quiet = 0; this.since = null; this.good = 0; this.said = ''; this.changed = false;
    }
    feed(int16, rate = 16000) {
      if (!int16.length) return false;
      let sum = 0; for (let i = 0; i < int16.length; i++) sum += int16[i] * int16[i];
      return this.block(Math.sqrt(sum / int16.length), int16.length / rate);
    }
    block(level, seconds) {
      this.levels.push(level); if (this.levels.length > FLOOR_BLOCKS) this.levels.shift();
      const floor = [...this.levels].sort((a, b) => a - b)[Math.floor(this.levels.length / 10)];
      const voice = level > (this.open ? Math.max(90, 1.8 * floor) : Math.max(150, 3 * floor));
      this.run = voice ? this.run + 1 : 0;
      if (this.since !== null) this.since += seconds;
      if (voice && this.open) { this.quiet = 0; return false; }
      if (this.run >= LEAST_VOICE) { this.begin(); return false; }
      if (!this.open) return false;
      this.quiet += seconds;
      if (this.quiet < this.pause - 1e-6 || unfinished(this.said)) return false;
      this.open = false; this.run = 0; this.since = 0;
      return true;
    }
    begin() {
      if (this.since !== null && this.since < GOES_ON) {
        this.good = 0;
        if (this.pause < MOST) { this.pause = Math.min(MOST, round(this.pause + STEP)); this.changed = true; }
      }
      this.open = true; this.quiet = 0; this.since = null; this.said = '';
    }
    words(text) { if (this.open) this.said = String(text || ''); }
    answered() {
      this.open = false;
      if (this.since === null) return;
      this.since = null;
      if (++this.good >= CALM && this.pause > PAUSE) { this.pause = Math.max(PAUSE, round(this.pause - STEP / 2)); this.changed = true; this.good = 0; }
    }
  }
  root.FridayPace = { Pace, unfinished };
})(typeof self !== 'undefined' ? self : globalThis);
