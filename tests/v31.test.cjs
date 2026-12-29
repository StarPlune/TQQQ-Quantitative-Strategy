const test=require('node:test'),assert=require('node:assert/strict');
const E=require('../docs/js/v31.js'),data=require('../docs/data/us-v31.json');
const hist=require('../docs/data/v31-history.json');
const rows=E.merge(hist,data);
test('live and historical feeds join on the exact day and state',()=>{
  assert.equal(rows.at(-1)[0],data.quoteDate);
  assert.equal(rows.at(-1)[1],data.latest.target);
  assert.ok(data.alert.body.includes(data.quoteDate));
  assert.deepEqual(Object.keys(data.quotes),E.codes);
  const b=structuredClone(data); b.latest.hv=!b.latest.hv;
  assert.throws(()=>E.validate(b));
  const stale=structuredClone(data);stale.tail.pop();assert.throws(()=>E.validate(stale));
});
test('reproduce independent 1999–2026-12-14 next-open study with net costs',()=>{
  const sim=E.simulate(rows,{capital:1,end:'2026-12-14'});
  assert.ok(Math.abs(sim.nav/366.714666378287-1)<1e-6);
  assert.ok(Math.abs(sim.maxDD+.39793694476560426)<1e-6);
  assert.equal(sim.trades.length,321);
  assert.equal(sim.trades.filter(r=>r.from==='CAUTION'&&r.to==='FULL').length,45);
  assert.ok(sim.trades.every(t=>t.signal<t.day));
  assert.ok(!sim.trades.some(t=>['2020-10-22','2020-10-23'].includes(t.day)));
});
test('cutoff cannot trade today’s close. Costs and benchmarks behave independently',()=>{
  const o={start:'2019-05-08'},sim=E.simulate(rows,o);
  assert.equal(sim.curve.at(-1).held,data.latest.before);
  assert.ok(E.simulate(rows,{...o,bps:0}).nav>sim.nav);
  assert.equal(E.simulate(rows,{...o,method:'qqq'}).trades.length,1);
  assert.ok(E.simulate(rows,{...o,method:'legacy'}).trades.every(t=>['BILL','FULL','WARM'].includes(t.to)));
  assert.throws(()=>E.simulate(rows,{start:'2099-01-01'}));
  assert.throws(()=>E.simulate(rows,{bps:-1}));
});
