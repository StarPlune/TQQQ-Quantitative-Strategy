/* Each row is a US session. Its close signal can trade only at the next regular open.
   [date, nextTarget, vol20, trend, 5 overnight returns, 5 intraday returns, DBMF blocked].
   Returns are in billionths. The order is TQQQ, QQQ, GLD, BIL, DBMF. */
const V31 = (() => {
  const codes=['TQQQ','QQQ','GLD','BIL','DBMF'];
  const weights={FULL:[1,0,0,0,0],CAUTION:[.5,0,.5,0,0],TRANS:[0,.5,.5,0,0],
    HV:[0,0,.25,.5,.25],EARLY:[0,0,.25,.75,0],WARM:[0,1,0,0,0],BILL:[0,0,0,1,0]};
  const names={FULL:'正常进攻', CAUTION:'谨慎进攻', TRANS:'过渡', HV:'熔断防御', EARLY:'熔断 · 早期替代', WARM:'QQQ', BILL:'短债'};
  const allocation=key=>weights[key].map((x,i)=>x?codes[i]+' '+x*100+'%':'').filter(Boolean).join(' · ');
  function check(ok,msg='行情校验失败'){if(!ok)throw new Error(msg)}
  const date=x=>/^\d{4}-\d\d-\d\d$/.test(x)&&Number.isFinite(Date.parse(x));
  const positive=n=>Number.isFinite(n)&&n>0;
  function validate(s) {
    const l=s.latest, tail=s.tail;
    check(s.version==='V3.1'&&date(s.quoteDate)&&l.date===s.quoteDate&&s.anchor==='2026-12-14'&&
      Number.isFinite(Date.parse(s.validUntil))&&Number.isFinite(Date.parse(s.updatedAt))&&
      (s.nextOpen===null||Number.isFinite(Date.parse(s.nextOpen)))&&
      codes.every(c=>s.quotes[c].length===2&&s.quotes[c].every(positive)));
    check(l.ema.length===3&&l.ema.every(positive)&&Number.isFinite(l.vol)&&l.vol>=0&&
      Number.isFinite(s.previousVol)&&['HV','CAUTION','TRANS','FULL'].includes(l.target)&&
      l.hv===(l.target==='HV')&&l.hv===(l.vol>=(l.before==='HV'?.25:.30))&&
      (l.hv||l.trend===(l.target!=='TRANS'))&&
      (l.target==='CAUTION'?l.cautionDays>=0&&l.cautionDays<20:l.cautionDays===0));
    check(tail.length>0&&tail.at(-1)[0]===l.date&&tail.at(-1)[1]===l.target&&tail.at(-1)[2]===l.vol&&
      (tail.at(-2)?.[1]||'HV')===l.before&&tail[0][0]>s.anchor);
    validateRows(tail);
  }
  function validateRows(rows) {
    check(rows.every((r,i)=>r.length===15&&date(r[0])&&(!i||r[0]>rows[i-1][0])&&
      ['FULL','HV','WARM','CAUTION','TRANS'].includes(r[1])&&
      (Number.isFinite(r[2])||r[1]==='WARM')&&[0,1].includes(r[3])&&
      r.slice(4,14).every(v=>Number.isInteger(v)&&v> -1e9)&&[0,1].includes(r[14])),'回测日序列异常');
  }
  function merge(frozen,s){
    validate(s);validateRows(frozen);
    check(frozen.length===6985&&frozen.at(-1)[0]===s.anchor&&frozen.at(-1)[1]==='HV','历史与增量衔接失败');
    return frozen.concat(s.tail);
  }
  function legacy(rows) {
    let hv=false;
    return rows.map(([,key,v,bull])=>{
      hv=v!==null&&v>=(hv?.26:.30);
      return hv?'BILL':bull&&key!=='WARM'?'FULL':'WARM';
    });
  }
  function simulate(rows,{start,end,capital=10000,bps=5,method='v31'}={}) {
    const startIdx=Math.max(1,rows.findIndex(r=>!start||r[0]>=start));
    const last=rows.findLastIndex(r=>!end||r[0]<=end);
    check(positive(capital)&&Number.isFinite(bps)&&bps>=0&&bps<=100,'请输入有效本金和 0 至 100 基点的单边成本');
    check((!start||start<=rows.at(-1)[0])&&last>startIdx,'所选区间至少需要两个交易日');
    const old=method==='legacy'?legacy(rows):null;
    const trades=[],curve=[],annual={},fee=bps/10000;
    let held=null,pos=codes.map(()=>0),nav=capital,peak=capital,maxDD=0,totalFees=0;
    const sum=a=>a.reduce((x,y)=>x+y,0);
    for(let i=startIdx;i<=last;i++){
      const row=rows[i],prev=rows[i-1],day=row[0];
      const yr=day.slice(0,4);
      if(!annual[yr])annual[yr]={begin:nav,peak:nav,maxDD:0,end:nav};
      const y=annual[yr];
      let next=old?old[i-1]:method==='qqq'?'WARM':method==='tqqq'?'FULL':prev[1];
      if(next==='HV'&&day<'2019-05-08')next='EARLY';
      if(row[14]&&(next==='HV'||held==='HV')&&next!==held)next=held;
      pos=pos.map((v,j)=>v*(1+row[4+j]/1e9));
      if(held!==next){
        const gross=held?sum(pos):capital, w=weights[next];
        let after=gross;
        for(let n=0;n<9;n++) after=gross-fee*sum(w.map((x,j)=>Math.abs(x*after-pos[j])));
        totalFees+=gross-after;
        pos=w.map(x=>x*after);
        trades.push({signal:prev[0],day,from:held,to:next,fee:gross-after,vol:prev[2]});
        held=next;
      }
      pos=pos.map((v,j)=>v*(1+row[9+j]/1e9));
      nav=held?sum(pos):capital;
      peak=Math.max(peak,nav);const dd=nav/peak-1;
      maxDD=Math.min(maxDD,dd);
      y.peak=Math.max(y.peak,nav);y.maxDD=Math.min(y.maxDD,nav/y.peak-1);y.end=nav;
      curve.push({day,nav,dd,held});
    }
    const days=(Date.parse(curve.at(-1).day)-Date.parse(curve[0].day))/86400000;
    return {curve,trades,annual,nav,maxDD,totalFees,cagr:days>=365?(nav/capital)**(365.2425/days)-1:null,ret:nav/capital-1};
  }
  return {codes,weights,names,allocation,validate,merge,simulate};
})();
if(typeof module!=='undefined')module.exports=V31;
