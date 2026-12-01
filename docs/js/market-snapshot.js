/* Read verified public snapshots. A Pages deployment can lag behind main. */
async function latestMarketSnapshot(filename, validate, sessionDate) {
  const local = { url: './data/' + filename, label: '网站快照' };
  const sources = [local];
  if (location.hostname === 'starplune.github.io' && location.pathname.startsWith('/TQQQ-Quantitative-Strategy/')) {
    sources.push({ url: 'https://raw.githubusercontent.com/StarPlune/TQQQ-Quantitative-Strategy/main/docs/data/' + filename, label: '仓库快照' });
  }
  async function read(source) {
    const response = await fetch(source.url + '?t=' + Date.now(), { cache: 'no-store', signal: AbortSignal.timeout(9000) });
    if (!response.ok) throw new Error('行情请求失败');
    const data = await response.json();
    validate(data);
    return { data, label: source.label, date: sessionDate(data) };
  }
  const responses = await Promise.allSettled(sources.map(read));
  const snapshots = responses.filter(response => response.status === 'fulfilled').map(response => response.value);
  if (!snapshots.length) throw new Error('读取或校验已发布行情失败');
  snapshots.sort((a, b) => b.date.localeCompare(a.date) || (Date.parse(b.data.updatedAt) || 0) - (Date.parse(a.data.updatedAt) || 0));
  return snapshots[0];
}

function validateUsSnapshot(data) {
  const dates = data.dates;
  const positive = value => Number.isFinite(value) && value > 0;
  if (!Array.isArray(dates) || dates.length < 30 ||
      !dates.every((date, i) => /^\d{4}-\d{2}-\d{2}$/.test(date) && (!i || date > dates[i - 1])) ||
      !['qqq', 'tqqq', 'tqqqLive'].every(key => Array.isArray(data[key]) && data[key].length === dates.length) ||
      !data.qqq.every(positive) || !data.tqqq.every(positive) ||
      !data.tqqqLive.every(value => value === null || positive(value)) || !positive(data.tqqqLive.at(-1))) {
    throw new Error('美股行情日期或收盘价无效');
  }
}
