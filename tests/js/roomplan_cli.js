// web/roomplan.js under node. stdin: {plans, corners} → the same cleaned plans as core/room_plan.py gives, their sizes and drawing files.
const RP = require('../../web/roomplan.js');
const inp = JSON.parse(require('fs').readFileSync(0, 'utf8')), said = fn => { try { return fn(); } catch (e) { return { why: e.message }; } };
console.log(JSON.stringify({ plans: inp.plans.map(p => said(() => RP.clean(p))), corners: inp.corners.map(c => said(() => RP.fromCorners(c))), told: inp.plans.map(p => said(() => RP.told(RP.clean(p)))),
  svg: said(() => RP.svg(RP.drawing(RP.clean(inp.plans[0])))), dxf: Buffer.from(RP.dxf([RP.drawing(RP.clean(inp.plans[0])), RP.drawing(RP.clean(inp.plans[0]), 'proposal')])).toString('base64'), ask: RP.ask('$& kapı 90', false, null) }));
