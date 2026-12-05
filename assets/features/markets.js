/* CBBQuant feature module: markets. Loaded on demand; a failure here cannot break the rest of the site.
   Shared helpers come from the main app through window.CBBQ (live bindings). */
(function(){
if(!window.CBBQ)return;
with(window.CBBQ){
/* ---------- Markets: CBBQuant's line vs. the posted market, with line movement ---------- */
/* ---------- Availability: reported absences, original vs. adjusted projections ---------- */
function Availability({by}){
  const [d,setD]=useState(null);const [err,setErr]=useState(false);
  useEffect(()=>{fetch('data/availability/today.json',{cache:'no-cache'}).then(r=>r.ok?r.json():Promise.reject()).then(setD).catch(()=>setErr(true))},[]);
  if(err)return html`<div className="text-mute">The availability report hasn't run yet.</div>`;if(!d)return html`<div className="text-mute">Loading…</div>`;
  const nm=id=>by[id]?by[id].name:id;
  const byTeam={};for(const r of d.reported)(byTeam[r.team]=byTeam[r.team]||[]).push(r);
  const SC={'MISSED LAST GAME':'bg-panel2 text-ink',PROBABLE:'bg-up/10 text-up',AVAILABLE:'bg-up/20 text-up',OUT:'bg-down/20 text-down',DOUBTFUL:'bg-down/10 text-down',QUESTIONABLE:'bg-hoop/15 text-hoop',GTD:'bg-hoop/10 text-hoop'};
  return html`<div className="grid gap-6 max-w-[1000px]">
   <div><h1 className="text-2xl font-semibold">Availability</h1><div className="text-sm text-mute mt-1">Reported injuries, suspensions and absences, with what they do to today's projections. Updated ${new Date(d.updated).toLocaleString()}. A player missing from these reports is <b className="text-ink">not</b> confirmed healthy; we only show what has been reported.</div></div>
   <div className="grid md:grid-cols-2 gap-2">${[['verified','Verified reports','Team and conference availability reports (out, doubtful, questionable, probable, available).'],['statistical','Statistical signals','Our own inference from box scores, e.g. a rotation player who missed his last game. Kept separate from reporting.']].map(([k,t,x])=>{const v=d.validation[k]||{};const ok=d.status[k]==='validated';return html`<div key=${k} className=${'text-sm rounded-lg p-3 border '+(ok?'border-up/40 bg-up/10':'border-hoop/40 bg-hoop/10')}><div className="font-semibold">${t}: ${ok?'validated':'provisional'}</div><div className="text-xs text-mute">${x}</div><div className="text-xs mt-1">${v.n?`${v.n} graded games · error ${v.mae_original} → ${v.mae_adjusted} pts${v.upper95!=null?` · 95% bound on change ${v.upper95>0?'+':''}${v.upper95}`:''}${v.n_needed?` · ~${v.n_needed} games needed to confirm a ${v.target_gain}-pt gain`:''}`:`No graded games yet. Becomes official only after a statistical test shows it reduces error (at least ${v.min_n||30} games).`}</div></div>`})}</div>
   <section><h2 className="text-xs font-bold tracking-wider text-mute mb-2">TODAY'S PROJECTIONS: ORIGINAL VS. ADJUSTED</h2>
    ${d.games.length?d.games.map(g=>html`<div key=${g.a+g.b} className="border-b border-line py-3 grid gap-1.5">
      <div className="flex flex-wrap items-baseline justify-between gap-2"><div className="font-semibold">${nm(g.a)} at ${nm(g.b)}</div>
       <div className="num text-sm text-right">Original (official): ${nm(g.b)} ${sg(-g.m)}${g.delta_verified?html` · With verified reports: <b className="text-hoop">${sg(-g.m_verified)}</b>`:''}${g.delta_signal?html` · Adding statistical signals: <b>${sg(-g.m_adj)}</b>`:''}</div></div>
      <div className="grid gap-1">${g.players.map((p,k)=>html`<div key=${k} className="text-xs text-mute"><span className=${'font-bold px-1 rounded mr-1 '+(SC[p.status]||'')}>${p.category||p.status}</span><span className="text-ink">${p.player}</span> (${nm(p.team)})${p.note?` · ${p.note}`:''} · ${p.impact!=null?`worth ${p.full_impact} pts when out × ${Math.round(p.sit_prob*100)}% chance he sits = ${p.impact} pts`:p.why} · ${p.source}, ${new Date(p.at).toLocaleDateString()}</div>`)}</div></div>`):html`<div className="text-sm text-mute">No reported absences affect today's projected games.</div>`}</section>
   <section><h2 className="text-xs font-bold tracking-wider text-mute mb-2">ALL REPORTED PLAYERS</h2>
    <div className="grid md:grid-cols-2 gap-x-8">${Object.entries(byTeam).sort((a,b)=>nm(a[0]).localeCompare(nm(b[0]))).map(([t,L])=>html`<div key=${t} className="py-2 border-b border-line/60"><button onClick=${()=>OPEN(t)} className="text-sm font-semibold hover:text-hoop">${nm(t)}</button>
     ${L.map((r,k)=>html`<div key=${k} className="text-xs text-mute mt-0.5"><span className=${'font-bold px-1 rounded mr-1 '+(SC[r.status]||'')}>${r.category||r.status}</span>${r.pid?html`<button onClick=${()=>OPENP(r.pid)} className="text-ink hover:text-hoop">${r.name}</button>`:html`<span className="text-ink">${r.name}</span>`}${r.note?` · ${r.note}`:''} · since ${new Date(r.since).toLocaleDateString()}${r.news&&r.news.length?html` · <a href=${r.news[r.news.length-1].url} target="_blank" rel="noopener noreferrer" className="text-hoop">${r.news[r.news.length-1].pub}</a>`:''}</div>`)}</div>`)}</div></section>
   <section className="text-xs text-mute grid gap-1"><div><b className="text-ink">How the adjustment works.</b> A player's impact is his pTAR value over a replacement-level player, scaled by his share of team minutes (the minutes go to bench players). We multiply it by the chance he sits given his status. Those chances start as stated assumptions and switch to observed rates once each status has 20 confirmed outcomes:</div>
    <div className="num">${Object.entries(d.rates).map(([k,r])=>`${k}: ${Math.round(r.used*100)}% (${r.basis}${r.n?`, ${r.n} observed`:''})`).join(' · ')}</div>
    <div>Sources: ESPN's injury report and owner-confirmed entries set injury statuses (ESPN's report currently lists ${d.sources_live?d.sources_live['ESPN injury report']:0} college players). "Missed last game" is a fact from box scores: a rotation player (20+ minutes a game) who didn't appear in his team's latest game. We don't know why, and the chance he misses the next one is the rate we've observed across the season. Publisher headlines appear as links but never change a status on their own.</div></section></div>`}
function Markets({by,data}){
  const [hist,setHist]=useState(null);const [srt,setSrt]=useState('edge');
  useEffect(()=>{fetch(`data/odds/${isoDay(ctDate())}.json`,{cache:'no-cache'}).then(r=>r.ok?r.json():null).then(setHist).catch(()=>setHist(null))},[]);
  const mv=useMemo(()=>{const o={};if(hist&&hist.games)for(const g of Object.values(hist.games)){const p=(g.pts||[]).filter(x=>x.spread!=null);if(p.length)o[g.away+'@'+g.home]={open:p[0].spread,now:p[p.length-1].spread,n:p.length,prov:p[p.length-1].prov,tot:(g.pts||[]).map(x=>x.total).filter(x=>x!=null)}}return o},[hist]);
  const fmt=x=>x==null?'—':x===0?'PK':(x>0?'+':'−')+Math.abs(x).toFixed(1);
  const rows=(data.games||[]).filter(g=>by[g.a]&&by[g.b]).map(g=>{const model=-g.m;const mk=g.vs;const edge=mk==null?null:g.m+mk;const h=mv[g.a+'@'+g.b];
    return {g,model,mk,edge,side:edge==null||Math.abs(edge)<.5?null:(edge>0?g.b:g.a),te:g.vt==null||g.tt==null?null:g.tt-g.vt,h}});
  const list=[...rows].sort((a,b)=>srt==='edge'?Math.abs(b.edge??-1)-Math.abs(a.edge??-1):srt==='move'?Math.abs(b.h?b.h.now-b.h.open:0)-Math.abs(a.h?a.h.now-a.h.open:0):(by[a.g.a].tarRank+by[a.g.b].tarRank)-(by[b.g.a].tarRank+by[b.g.b].tarRank));
  const withLine=rows.filter(r=>r.mk!=null).length;const big=rows.filter(r=>r.edge!=null&&Math.abs(r.edge)>=3).length;
  const T=id=>html`<button onClick=${()=>OPEN(id)} className="inline-flex items-center gap-1.5 hover:text-hoop"><${TeamLogo} t=${by[id]} s=${16}/><span className="truncate">${by[id].name}</span></button>`;
  return html`<div className="grid gap-4">
   <div><h1 className="text-2xl font-semibold">Markets</h1><div className="text-xs text-mute">CBBQuant's projected line for every game today next to the posted market line, and how the market has moved. Spreads are from the home team's side (negative = home favored). ${withLine} of ${rows.length} games have a posted line${data.record&&data.record.w!=null?html` · season record against the line: <span className="text-ink">${data.record.w}-${data.record.l}</span>`:''}.</div></div>
   <div className="grid grid-cols-3 gap-2 max-w-[560px]">${[['Games',rows.length],['With a line',withLine],['Gap of 3+ pts',big]].map(([l,v])=>html`<div key=${l} className="bg-panel rounded-lg p-3"><div className="text-[11px] text-mute">${l}</div><div className="num text-xl font-semibold">${v}</div></div>`)}</div>
   <div className="flex gap-1 text-sm">${[['edge','Biggest gap'],['move','Line movement'],['rank','Best matchups']].map(([k,l])=>html`<button key=${k} onClick=${()=>setSrt(k)} className=${'h-9 px-3 rounded-lg '+(srt===k?'bg-panel2 text-hoop':'text-mute hover:text-ink')}>${l}</button>`)}</div>
   <div className="overflow-x-auto"><table className="w-full text-sm min-w-[760px]"><thead><tr className="text-[11px] text-mute text-left border-b border-line">
     <th className="py-2">Matchup</th><th>Tip</th><th className="text-right">CBBQuant</th><th className="text-right">Market</th><th className="text-right">Gap</th><th className="pl-4">Model side</th><th className="text-right">Open → now</th><th className="text-right">Total: model / market</th><th className="text-right">Home win %</th></tr></thead>
    <tbody>${list.map(({g,model,mk,edge,side,te,h})=>html`<tr key=${g.a+g.b} className="border-b border-line/60">
     <td className="py-2"><div className="grid gap-0.5">${T(g.a)}<span className="text-[11px] text-mute">${g.neutral?'vs.':'at'}</span>${T(g.b)}</div></td>
     <td className="text-mute text-xs">${g.time||''}</td>
     <td className="num text-right">${fmt(model)}</td><td className="num text-right">${fmt(mk)}</td>
     <td className=${'num text-right font-semibold '+(edge!=null&&Math.abs(edge)>=3?'text-hoop':'')}>${edge==null?'—':Math.abs(edge).toFixed(1)}</td>
     <td className="pl-4">${side?html`<span className="text-xs">${by[side].name}</span>`:html`<span className="text-xs text-mute">${mk==null?'No line':'Agrees'}</span>`}</td>
     <td className="num text-right text-xs">${h?html`${fmt(h.open)} → ${fmt(h.now)}${h.now!==h.open?html` <span className=${h.now<h.open?'text-up':'text-down'}>${h.now<h.open?'▼':'▲'}</span>`:''}`:'—'}</td>
     <td className="num text-right text-xs">${g.tt!=null?g.tt.toFixed(1):'—'} / ${g.vt!=null?g.vt.toFixed(1):'—'}${te!=null&&Math.abs(te)>=4?html` <span className="text-hoop">${te>0?'O':'U'}</span>`:''}</td>
     <td className="num text-right">${g.wp!=null?(g.wp*100).toFixed(0)+'%':'—'}</td></tr>`)}</tbody></table></div>
   <div className="text-[11px] text-mute">Market lines: as listed on ESPN's public scoreboard (provider shown in game detail). Line movement is recorded every 15 minutes during game hours from the first line we see. CBBQuant numbers are projections, not guarantees; nothing here is betting advice.</div></div>`}
window.CBBQ_FEAT=Object.assign(window.CBBQ_FEAT||{},{Markets,Availability});
}
})();
