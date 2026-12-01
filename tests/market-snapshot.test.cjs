const { test } = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const script = fs.readFileSync(path.join(__dirname, '../docs/js/market-snapshot.js'), 'utf8');

function reader(site, main) {
  const runtime = { AbortSignal, location: new URL('https://starplune.github.io/TQQQ-Quantitative-Strategy/'),
    fetch: async url => {
      const data = url.startsWith('https:') ? main : site;
      return { ok: Boolean(data), json: async () => data };
    } };
  vm.runInNewContext(script, runtime);
  return () => runtime.latestMarketSnapshot('market_data.json', runtime.validateUsSnapshot, d => d.dates.at(-1));
}
const current = require('../docs/data/market_data.json');
const older = { ...current };
for (const k of ['dates','qqq','tqqq','tqqqLive']) older[k] = current[k].slice(0,-1);
test('refresh uses the newer verified close across the deployment boundary', async () => {
  assert.equal((await reader(older,current)()).data,current);
  assert.equal((await reader(current,older)()).data,current);
});
test('one unavailable or invalid source cannot suppress healthy prices', async () => {
  assert.equal((await reader(current,null)()).data,current);
  assert.equal((await reader(null,current)()).data,current);
  assert.equal((await reader(older,{...current, tqqq:[]})()).data,older);
  await assert.rejects(reader(null,null));
});
