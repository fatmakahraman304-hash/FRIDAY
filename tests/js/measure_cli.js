// The arithmetic of web/eye.js under node. stdin: [[fn, ...args]] → answers.
const M = require('../../web/eye.js');
console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0, 'utf8')).map(([fn, ...a]) => M[fn](...a))));
