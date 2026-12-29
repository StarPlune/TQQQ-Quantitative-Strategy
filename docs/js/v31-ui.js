window.V31UI=(()=>{
  const $=id=>document.getElementById(id), root=$('viewV31'), E=V31;
  const fmt=n=>n.toLocaleString('en-US',{maximumFractionDigits:2,minimumFractionDigits:2});
  const usd=n=>'$'+fmt(n), pct=n=>n==null?'—':(100*n).toFixed(2)+'%';
  const signed=n=>`<span class="${n<0?'negative':'positive'}">${n>0?'+':''}${pct(n)}</span>`;
  const names=E.names, alloc=E.allocation;
  const time=stamp=>new Date(stamp).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false});
  const ink=['#16706c','#5595c3','#d69b37','#325578','#9383c8'];
  const labels=['三倍纳指','纳指 100','黄金','超短期美债','管理期货'];
  const cards=items=>'<div class="metrics">'+items.map(([a,b,c])=>`<div class="card"><div class="muted">${a}</div><b>${b}</b><div class="muted">${c}</div></div>`).join('')+'</div>';
  const tb=(heads,rs)=>`<div class="scroll"><table><thead><tr>${heads.map(h=>'<th>'+h+'</th>').join('')}</tr></thead><tbody>${rs.map(r=>'<tr>'+r.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`;
  let tab,live,rows,source,charts=[],pending=0,historyPromise;
  let config={capital:10000,bps:5,start:'2019-05-08',end:''},budget=10000;
  const repo='https://github.com/StarPlune/TQQQ-Quantitative-Strategy';
  function heading(title){
    return `<div class="v-head"><div><h2>${title}</h2><div class="muted">美东收盘 ${live.quoteDate} · ${source} · 北京时间 ${time(live.updatedAt)} 更新</div></div><button id="vReload">刷新行情 ↻</button></div>
      <div id="vStale" class="note" role="alert" hidden>新一交易日的行情待核实。下方仅展示上次已验证的记录，请勿据此换仓。</div>`;
  }
  function stamp(){
    if(!live||!$('vStale'))return;
    const stale=Date.now()>=Date.parse(live.validUntil);
    $('vStale').hidden=!stale;
    if(stale&&$('vStatus'))$('vStatus').textContent='历史快照 · 待更新';
  }
  function rules(){
    return `<details class="card gap"><summary>V3.1 交易规则与数据口径</summary>
      <p><b>优先判断熔断。</b>QQQ 最近 21 个常规收盘产生 20 个简单日收益，样本标准差乘 √252。达到 30% 启动，低于 25% 解除，区间内保持。熔断目标为 50% BIL、25% GLD、25% DBMF。</p>
      <p><b>持续跟踪趋势。</b>TQQQ 的 EMA5 上穿 EMA15 转进攻，下穿 EMA30 转防御，熔断期间也更新。未熔断且趋势防御时，持有 QQQ 和 GLD 各半。</p>
      <p><b>重返进攻。</b>含信号日在内的最近 20 个交易日若发生过趋势退出或首次触发熔断，则先各持 50% TQQQ 和 GLD，否则持有 100% TQQQ。谨慎进攻从首个实际模拟持仓日开始，连续满 20 个交易日且仍满足进攻条件，下一交易日开盘升至满仓。中断清零，风险事件移出窗口不会提前升仓。</p>
      <p>信号取 Yahoo Finance 美元常规收盘，调整拆股，不计股息再投。只在目标变化时于下次常规开盘调整。比例仅适用于独立策略资金，不连接账户或代为下单。</p>
      <p><a href="${repo}/blob/main/scripts/etf_alert.py" target="_blank" rel="noopener">查看信号计算脚本</a>　<a href="./data/us-v31.json" target="_blank" rel="noopener">查看最新数据</a></p></details>`;
  }
  function cockpit(){
    const l=live.latest, w=E.weights[l.target], change=l.target!==l.before;
    const reason=l.hv?(l.vol>=.30?'波动率达到 30% 熔断线，暂停股票敞口。':'波动率已低于 30%，但仍需降至 25% 以下才解除熔断。'):
      !l.trend?'趋势处于防御，等待 EMA5 上穿 EMA15。':l.target==='CAUTION'?'近期发生风险事件，先以半仓 TQQQ 参与行情。':
      l.before==='CAUTION'?'谨慎进攻已满 20 个交易日，趋势仍处于进攻。':'趋势进攻中，按正常进攻目标持仓。';
    const delta=(l.vol-live.previousVol)*100;
    const count=l.target==='CAUTION'?l.cautionDays:(l.before==='CAUTION'&&l.target==='FULL'?20:0);
    const mark=i=>`<i class="dot" style="background:${ink[i]}"></i>${E.codes[i]}`;
    const positions=w.map((v,i)=>[v,i]).filter(([v])=>v).sort((a,b)=>b[0]-a[0]);
    root.innerHTML=heading('美股 ETF 轮动 · V3.1')+`
      <div class="groups">
        <section class="hero ${l.hv?'warn':''}">
          <div class="row"><span class="pill" id="vStatus">${change?'有新调仓信号':'无新调仓信号'}</span><span class="muted">每日收盘信号 · Bark 同源</span></div>
          <div><div class="emph">${names[l.target]}</div><p class="gap">${reason}</p></div>
          <div class="divider"><div>${change?names[l.before]+' → '+names[l.target]:'目标未变，允许持仓比例自然漂移'}</div>
          <div class="muted">${live.nextOpen?'下一常规开盘 · 北京时间 '+time(live.nextOpen):'下次开盘时间待核实'}</div></div>
        </section>
        <section class="card"><div class="row"><strong>模型目标配置</strong><label>策略资金 $ <input class="field" id="vCapital" style="display:inline;width:112px;margin:0" type="number" min="1" step="any" value="${budget}"></label></div>
          <div class="dist">${positions.map(([v,i])=>`<span style="width:${v*100}%;background:${ink[i]}"></span>`).join('')}</div>
          ${positions.map(([v,i])=>`<div class="row holding"><b>${mark(i)} <small>${labels[i]}</small></b><span>${v*100}%　<code id="vBudget${i}">${usd(v*budget)}</code></span></div>`).join('')}
          <p class="muted gap">仅用于预算换算，实际份额和持仓未接入。</p>
        </section>
      </div>
      ${cards([['QQQ · 20 日年化波动率',pct(l.vol),'较前日 '+(delta>0?'+':'')+delta.toFixed(2)+' 个百分点 · '+(l.hv?'熔断中':'未熔断')],
        ['TQQQ · 均线趋势',l.trend?'进攻':'防御','EMA 5 / 15 / 30　'+l.ema.map(fmt).join(' / ')],
        ['谨慎进攻 · 已持有',count+' / 20 日',`<div class="meter"><span style="width:${count*5}%"></span></div>${l.target==='CAUTION'?'持续进攻还需 '+(20-count)+' 日':count===20?'下次开盘升至满仓':'当前未启用谨慎进攻'}`]])}
      <div class="card"><div class="row"><h3>常规交易时段收盘价</h3><span class="muted">美元 · 美东 ${live.quoteDate}</span></div>
      ${tb(['ETF','收盘','日涨跌','原目标','新目标'],E.codes.map((c,i)=>{const [prev,now]=live.quotes[c];return [mark(i),fmt(now),signed(now/prev-1),E.weights[l.before][i]*100+'%',w[i]*100+'%']}))}</div>
      ${rules()}`;
    $('vCapital').oninput=e=>{const v=e.target.valueAsNumber; if(v>0)budget=v;
      for(const [fraction,i] of positions)$('vBudget'+i).textContent=v>0?usd(fraction*v):'—'};
  }
  function historyNote(){
    return `<details class="card gap"><summary>回测假设与上市前的替代数据</summary>
      <p>默认从 2019-05-08 五只 ETF 均有行情时开始。区间首日按前一收盘的延续目标在开盘建仓，调仓日只交易变化净额，未换仓时持仓随行情漂移。分红在除息日开盘再投资，允许碎股，忽略个人税费及汇兑。收益和回撤按美元收盘净值计算，未满一年不展示年化。</p>
      <p>1999-03-10 起预热，前 20 个交易日以 QQQ 过渡。TQQQ 在 2010-02-11 首个有效收盘前按 QQQ 每日三倍收益，扣除两倍短债融资成本和年率 1% 费用。GLD 在 2004-11-18 前以美元金价扣年率 0.4% 费用近似，BIL 在 2007-05-30 前以短债利率估算。</p>
      <p>2019-05-08 前熔断采用 75% 短债和 25% 黄金。DBMF 零成交且需要买卖时顺延。旧版对照沿用 30% / 26% 和三档单资产规则，按相同收盘信号口径、次日开盘价格和成本重算，与旧页面的成交假设有差异。</p>
      <p>历史结果包含模拟及样本内研究，无法保证未来收益。<a href="${repo}/blob/main/docs/js/v31.js" target="_blank" rel="noopener">回测引擎</a></p></details>`;
  }
  function clearCharts(){charts.forEach(x=>x.destroy());charts=[]}
  function draw(id,series,dd=false){
    const colors=['#088573','#6479aa','#ba822b'],el=$(id);
    const sample=series[0].curve.map((_,i)=>i);
    const labels=sample.map(i=>series[0].curve[i].day);
    const sets=series.map((s,i)=>({label:s.title,data:sample.map(j=>dd?s.curve[j].dd*100:s.curve[j].nav),
      borderColor:colors[i],borderWidth:i===0?2:1.3,pointRadius:0,pointHoverRadius:3,backgroundColor:colors[i],tension:0}));
    if(typeof Chart==='undefined'){
      const vals=sets.flatMap(x=>x.data),min=Math.min(...vals),max=Math.max(...vals);
      el.innerHTML=`<svg viewBox="0 0 800 220" preserveAspectRatio="none" role="img" aria-label="区间走势">${sets.map(s=>`<polyline stroke="${s.borderColor}" fill="none" stroke-width="2" points="${s.data.map((v,i)=>[800*i/(labels.length-1),210-200*(v-min)/(max-min||1)].join(',')).join(' ')}"/>`).join('')}</svg>`;
      return;
    }
    charts.push(new Chart(el.querySelector('canvas'),{type:'line',data:{labels,datasets:sets},options:{
      maintainAspectRatio:false,animation:false,normalized:true,interaction:{intersect:false,mode:'index'},
      plugins:{legend:{display:false},tooltip:{callbacks:{label:p=>p.dataset.label+' '+(dd?p.parsed.y.toFixed(2)+'%':usd(p.parsed.y))}}},
      scales:{x:{grid:{display:false},ticks:{maxTicksLimit:6,maxRotation:0,callback:function(i){return this.getLabelForValue(i).slice(0,7)}}},
        y:{type:dd?'linear':$('vScale').value,ticks:{maxTicksLimit:6,callback:v=>dd?Number(v.toFixed(1))+'%':v.toLocaleString('en-US',{notation:'compact'})}}}}}));
  }
  function lab(){
    if(!config.end)config.end=live.quoteDate;
    root.innerHTML=heading('策略回测 · V3.1')+`<form class="card gap" id="vForm">
      <div class="form">
      <label>首个持仓日<input type="date" id="vStart" class="field" required min="1999-03-11" max="${live.quoteDate}" value="${config.start}"></label>
      <label>截至美东<input type="date" id="vEnd" class="field" required max="${live.quoteDate}" value="${config.end}"></label>
      <label>初始本金（美元）<input id="vCash" type="number" class="field" required min="1" step="any" value="${config.capital}"></label>
      <label>单边成本（基点）<input id="vCost" type="number" class="field" required min="0" max="100" step="any" value="${config.bps}"></label>
      <button class="primary">运行回测</button></div>
      <div class="row gap"><div class="form">${[['2019-05-08','五只 ETF 实际行情'],['2010-02-12','TQQQ 上市后'],['1999-03-11','含模拟 · 1999 起']].map(([d,name])=>`<button type="button" data-period="${d}">${name}</button>`).join('')}</div><span class="muted">收盘判断 · 次日开盘成交</span></div></form>
      <div id="vResult"></div>${historyNote()}${rules()}`;
    function run(){
      clearCharts();
      const output=$('vResult');
      try{
        const conf={start:$('vStart').value,end:$('vEnd').value,capital:$('vCash').valueAsNumber,bps:$('vCost').valueAsNumber};
        const series=['v31','legacy','qqq'].map((method,i)=>({...E.simulate(rows,{...conf,method}),title:['V3.1','旧版 30/26','持有 QQQ'][i]}));
        const b=series[0];config=conf;
        output.innerHTML=`${conf.start<'2019-05-08'?'<p class="note">当前区间使用了上市前替代数据，详情见下方回测假设。</p>':''}
         ${cards([['复合年化',pct(b.cagr),'累计收益 '+pct(b.ret)],['最大回撤',pct(b.maxDD),'收盘净值相对历史峰值'],['期末资产',usd(b.nav),'调仓 '+Math.max(0,b.trades.length-1)+' 次 · 费用 '+usd(b.totalFees)]])}
         <div class="card"><div class="row"><h3>资产变化 · 美元</h3><select aria-label="纵轴刻度" class="field" id="vScale"><option value="logarithmic">对数刻度</option><option value="linear">线性刻度</option></select></div>
         <div class="muted">${b.curve[0].day} — ${b.curve.at(-1).day}　${series.map((s,i)=>`<span style="white-space:nowrap"><i class="dot" style="background:${['#088573','#6479aa','#ba822b'][i]}"></i>${s.title}</span>`).join('　')}</div>
         <div class="chart" id="vNav"><canvas></canvas></div>
         <h3 class="gap">V3.1 回撤</h3><div class="chart compact" id="vDD"><canvas></canvas></div></div>
         <div class="card gap"><h3>相同成交假设下的比较</h3>${tb(['方案','累计收益','复合年化','最大回撤','期末资产'],series.map(s=>[s.title,signed(s.ret),pct(s.cagr),pct(s.maxDD),usd(s.nav)]))}</div>
         <div class="card gap"><h3>年度表现 · 首尾年份按所选区间统计</h3>${tb(['年份','V3.1','年内回撤','旧版 30/26','QQQ'],Object.keys(b.annual).reverse().map(yr=>{
           const ret=series.map(s=>signed(s.annual[yr].end/s.annual[yr].begin-1));return [yr,ret[0],pct(b.annual[yr].maxDD),ret[1],ret[2]]
         }))}</div>`;
        const plot=()=>{clearCharts();draw('vNav',series);draw('vDD',[b],true)};
        $('vScale').onchange=plot;plot();
      }catch(ex){output.innerHTML='<p class="note" role="alert"></p>';output.firstChild.textContent=ex.message}
    }
    $('vForm').onsubmit=ev=>{ev.preventDefault();run()};
    root.querySelectorAll('[data-period]').forEach(b=>b.onclick=()=>{$('vStart').value=b.dataset.period;$('vEnd').value=live.quoteDate;$('vForm').requestSubmit()});
    run();
  }
  function logs(){
    const trades=E.simulate(rows).trades.reverse(),l=live.latest;
    root.innerHTML=heading('换仓日志 · V3.1')+`<div class="card gap">
      <div class="row"><h3>模型换仓记录</h3><button id="vExport">导出全部 CSV</button></div>
      <p class="muted">${live.quoteDate} 收盘 · ${l.target===l.before?'无新调仓信号':names[l.before]+' → '+names[l.target]+'，下次开盘执行'}。下表仅列已模拟成交的交易日，含首次建仓。</p>
      <div class="row gap"><label>按成交年筛选 <select class="field" id="vYear"><option value="">全部年份</option>${[...new Set(trades.map(t=>t.day.slice(0,4)))].map(y=>'<option>'+y+'</option>').join('')}</select></label>
      <a href="${repo}/blob/main/scripts/v31.py" target="_blank" rel="noopener">查看快照生成脚本 ↗</a></div>
      <div class="gap" id="vRows"></div></div>${rules()}${historyNote()}`;
    function fill(){
      $('vRows').innerHTML=tb(['信号日','成交日','原状态','新状态','波动率','目标仓位'],trades.filter(t=>t.day.startsWith($('vYear').value)).map(t=>
        [t.signal,t.day,names[t.from]||'现金',names[t.to],pct(t.vol),alloc(t.to)]));
    }
    $('vYear').onchange=fill;fill();
    $('vExport').onclick=()=>{
      const csv=[['signal_date','execution_date','from','to','vol20',...E.codes],...trades.map(t=>[t.signal,t.day,t.from||'CASH',t.to,t.vol,...E.weights[t.to]])];
      const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff'+csv.map(r=>r.join(',')).join('\n')],{type:'text/csv'}));
      a.download='V31-'+live.quoteDate+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
    };
  }
  async function show(next,force=false){
    tab=next;
    const id=++pending;
    clearCharts();
    root.innerHTML='<div class="card" role="status">正在核对 V3.1 收盘行情…</div>';
    try{
      if(!live||force||Date.now()>=Date.parse(live.validUntil)){
        const s=await latestMarketSnapshot('us-v31.json',E.validate,d=>d.quoteDate);
        if(id!==pending)return;
        if(!live||s.data.quoteDate>=live.quoteDate){
          if(config.end===live?.quoteDate)config.end=s.data.quoteDate;
          live=s.data;source=s.label;rows=null;
        }
      }
      if(tab!=='cockpit'&&!rows){
        historyPromise ||= fetch('./data/v31-history.json',{signal:AbortSignal.timeout(18000)}).then(r=>{if(!r.ok)throw Error();return r.json()});
        const hist=await historyPromise;
        if(id!==pending)return;
        rows=E.merge(hist,live);
      }
      ({cockpit,lab,logs})[tab]();
      stamp();$('vReload').onclick=()=>show(tab,true);
    }catch(err){
      if(id!==pending)return;
      historyPromise=null;root.innerHTML='<div class="note" role="alert">行情或历史数据待核实，暂不生成结论。 <button id="vRetry">重新读取</button></div>';
      $('vRetry').onclick=()=>show(tab,true);console.warn('V3.1',err.message);
    }
  }
  setInterval(stamp,30000);
  document.addEventListener('visibilitychange',()=>{
    if(!document.hidden&&live&&!root.classList.contains('hidden')&&Date.now()>=Date.parse(live.validUntil))show(tab,true);
  });
  return {show};
})();
