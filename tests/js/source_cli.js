// web/source.js under node. stdin: {facts, questions} → ranks; or {steps} → what the wall answers.
const { Source, searchFacts, sameMeaning, ROWS } = require('../../web/source.js');
const inp = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const out = {};
if (inp.questions) out.ranks = inp.questions.map(([q, key]) => searchFacts(inp.facts, q, 8).findIndex(r => r[1] === key) + 1);
if (inp.words) out.words = inp.words.map(w => [...sameMeaning(w)].sort());
if (inp.hold) out.hold = inp.hold.map(w => Source.holdWords(w));
if (inp.rows) out.rows = ROWS.trim().split('\n');
if (inp.steps) { let t = 1e6; out.steps = inp.steps.map(([what, a, b]) => { t += 1000 * (what === 'wait' ? a : 1);
  if (what === 'said') return Source.userSaid(a, t), null; if (what === 'read') return Source.read(t), null; if (what === 'outside') return Source.outside(a, b, t);
  if (what === 'answered') return Source.answered(t), null; if (what === 'own') return Source.own(t); if (what === 'reset') return Source.reset(), null; if (what === 'wait') return null; return Source.judge(a, b, t); }).filter(x => x !== null); }
console.log(JSON.stringify(out));
