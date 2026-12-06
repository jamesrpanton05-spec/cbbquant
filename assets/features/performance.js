/* CBBQuant feature module: performance. Loaded on demand; a failure here cannot break the rest of the site.
   Shared helpers come from the main app through window.CBBQ (live bindings). */
(function(){
if(!window.CBBQ)return;
with(window.CBBQ){
/* ---------- Model Performance Center (data/performance.json; append-only prediction log) ---------- */
function Perf({by,go}){
  const [p,setP]=useState(null);const [err,setErr]=useState(false);
  useEffect(()=>{fetch('data/performance.json',{cache:'no-cache'}).then(r=>r.ok?r.json():Promise.reject()).then(setP).catch(()=>setErr(true))},[]);
  const [led,setLed]=useState(null);
  useEffect(()=>{fetch('data/verdicts/ledger.json',{cache:'no-cache'}).then(r=>r.ok?r.json():null).then(setLed).catch(()=>{})},[]);
  if(err)return html`<div className="text-mute">Performance data isn't available right now.</div>`;if(!p)return html`<div className="text-mute">Loading…</div>`;
  const o=p.out_of_sample,a=o.all;const pct=x=>x==null?'—':x.toFixed(1)+'%';const nm=id=>by[id]?by[id].name:id;
  const Card=({l,v,s})=>html`<div className="bg-panel rounded-xl p-4"><div className="text-[11px] text-mute">${l}</div><div className="num text-2xl font-semibold">${v}</div>${s&&html`<div className="text-[11px] text-mute mt-0.5">${s}</div>`}</div>`;
  const small=a.n<100;
  const Tbl=({t,g,lab})=>{const ks=Object.keys(g||{});if(!ks.length)return null;return html`<section><h2 className="text-xs font-bold tracking-wider text-mute mb-2">${t}</h2><div className="overflow-x-auto"><table className="w-full text-sm min-w-[520px]"><thead><tr className="text-[11px] text-mute text-left border-b border-line"><th className="py-1.5">${lab}</th><th className="text-right">Games</th><th className="text-right">Straight up</th><th className="text-right">Against the line</th><th className="text-right">Margin error</th><th className="text-right">Market margin error</th></tr></thead>
    <tbody>${ks.map(k=>{const x=g[k];return html`<tr key=${k} className="border-b border-line/60"><td className="py-1.5">${k}</td><td className="num text-right">${x.n}</td><td className="num text-right">${x.su}-${x.n-x.su}</td><td className="num text-right">${x.ats?x.ats[0]+'-'+x.ats[1]+(x.ats[2]?'-'+x.ats[2]:''):'—'}</td><td className="num text-right">${x.mae_margin??'—'}</td><td className="num text-right">${x.market_mae_margin??'—'}</td></tr>`})}</tbody></table></div></section>`};
  const cal=o.calibration.filter(b=>b.n);
  return html`<div className="grid gap-6 max-w-[1000px]">
   <div><h1 className="text-2xl font-semibold">Model Performance Center</h1>
    <div className="text-sm text-mute mt-1">Every CBBQuant projection is logged with a timestamp the first time it's published, and never edited afterwards. Only projections logged <b className="text-ink">before tipoff</b> count here. Tracking since ${p.tracking_since||'—'} · ${p.predictions_logged} projections logged · ${p.pending} awaiting final scores. <button onClick=${()=>go('methodology')} className="text-hoop">How the model works →</button></div></div>
   ${small&&html`<div className="text-sm border border-hoop/40 bg-hoop/10 rounded-lg p-3">Early sample: ${a.n} graded games. Results this small swing a lot; treat them as a starting point, not proof.</div>`}
   <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
    <${Card} l="Straight-up winners" v=${a.n?pct(a.su_pct):'—'} s=${a.n?`${a.su}-${a.n-a.su}`:'No graded games yet'}/>
    <${Card} l="Against the line" v=${a.ats_pct!=null?pct(a.ats_pct):'—'} s=${a.ats?`${a.ats[0]}-${a.ats[1]}${a.ats[2]?'-'+a.ats[2]:''} (line at publication)`:''}/>
    <${Card} l="Avg. margin error" v=${a.mae_margin??'—'} s=${a.market_mae_margin!=null?`Market: ${a.market_mae_margin} pts`:''}/>
    <${Card} l="Avg. total error" v=${a.mae_total??'—'} s=${a.market_mae_total!=null?`Market: ${a.market_mae_total} pts`:''}/>
    <${Card} l="Brier score (win prob.)" v=${a.brier??'—'} s="Lower is better; 0.25 = coin flip"/>
    <${Card} l="Line moved toward us" v=${o.clv.toward+o.clv.away?`${o.clv.toward}-${o.clv.away}`:'—'} s="Our side vs. the closing line"/>
   </div>
   <section><h2 className="text-xs font-bold tracking-wider text-mute mb-2">WIN PROBABILITY CALIBRATION</h2>
    <div className="text-xs text-mute mb-2">When CBBQuant gives the favorite X%, how often does the favorite win? Bars show what happened, the line shows what we projected, with a 95% range.</div>
    <div className="grid gap-2">${cal.length?cal.map(b=>html`<div key=${b.bin[0]} className="grid grid-cols-[80px_1fr_120px] items-center gap-3 text-sm"><span className="num text-mute">${Math.round(b.bin[0]*100)}–${Math.round(b.bin[1]*100)}%</span>
      <div className="relative h-5 bg-panel2 rounded"><div className="absolute inset-y-0 left-0 bg-hoop/60 rounded" style=${{width:b.observed*100+'%'}}></div><div className="absolute inset-y-0 bg-ink/20" style=${{left:b.ci[0]*100+'%',width:(b.ci[1]-b.ci[0])*100+'%'}}></div><div className="absolute inset-y-[-3px] w-0.5 bg-ink" style=${{left:b.expected*100+'%'}}></div></div>
      <span className="num text-xs text-mute">${(b.observed*100).toFixed(0)}% won · n=${b.n}</span></div>`):html`<div className="text-sm text-mute">No graded games yet.</div>`}</div></section>
   <${Tbl} t="BY PROJECTED MARGIN" g=${o.by_margin} lab="Projected margin"/>
   <${Tbl} t="BY MONTH" g=${o.by_month} lab="Month"/>
   <${Tbl} t="BY SEASON" g=${o.by_season} lab="Season"/>
   <${Tbl} t="BY CONFERENCE (games involving the conference)" g=${o.by_conference} lab="Conference"/>
   ${led&&led.calls&&led.calls.length?html`<section><h2 className="text-xs font-bold tracking-wider text-mute mb-2">SLEEPER & FRAUD CALLS</h2>
    <div className="text-xs text-mute mb-2">Every team flagged before tip as a sleeper (better than its record) or a fraud (worse than its record or poll rank), graded against the market line we logged. Hits and misses both stay here.</div>
    <div className="grid grid-cols-2 gap-2 mb-3 max-w-[460px]">${[['sleeper','Sleeper calls','text-up'],['fraud','Fraud calls','text-down']].map(([k,l,c])=>{const r=(led.record||{})[k]||{hit:0,miss:0};return html`<div key=${k} className="bg-panel rounded-xl p-4"><div className="text-[11px] text-mute">${l}</div><div className=${'num text-2xl font-semibold '+c}>${r.hit}-${r.miss}</div><div className="text-[11px] text-mute">vs. the market line</div></div>`})}</div>
    <div className="overflow-x-auto"><table className="w-full text-sm min-w-[640px]"><thead><tr className="text-[11px] text-mute text-left border-b border-line"><th className="py-1.5">Date</th><th>Call</th><th>Team</th><th>Opponent</th><th className="text-right">Line</th><th className="text-right">Final</th><th className="text-right">vs. line</th><th className="text-right">Result</th></tr></thead>
    <tbody>${[...led.calls].reverse().map(c=>html`<tr key=${c.key} className="border-b border-line/60"><td className="py-1.5 num text-xs">${c.date}</td><td className=${c.call==='sleeper'||c.call==='quiet_contender'?'text-up':'text-down'}>${{sleeper:'Sleeper',quiet_contender:'Quiet contender',fraud:'Fraud',poll_overrated:'Poll-overrated'}[c.call]}</td><td>${c.team_name}${c.ap?html` <span className="text-mute text-xs">AP ${c.ap}</span>`:''}</td><td>${c.opp_name}</td><td className="num text-right">${sg(c.line)}</td><td className="num text-right">${c.final}</td><td className="num text-right">${sg(c.cover)}</td><td className=${'text-right font-semibold '+(c.hit?'text-up':'text-down')}>${c.hit?'Hit':'Miss'}</td></tr>`)}</tbody></table></div>
    <div className="text-[11px] text-mute mt-2">Flags come from daily snapshots frozen before the first tip (<a className="text-hoop" href="data/signals/">data/signals</a>). Full ledger: <a className="text-hoop" href="data/verdicts/ledger.json">data/verdicts/ledger.json</a>.</div></section>`:''}
   <section><h2 className="text-xs font-bold tracking-wider text-mute mb-2">EVERY LOGGED PROJECTION</h2>
    <div className="overflow-x-auto"><table className="w-full text-sm min-w-[760px]"><thead><tr className="text-[11px] text-mute text-left border-b border-line"><th className="py-1.5">Date</th><th>Game</th><th className="text-right">CBBQuant (home)</th><th className="text-right">Line</th><th className="text-right">Close</th><th className="text-right">Home win %</th><th className="text-right">Final</th><th>Logged</th></tr></thead>
    <tbody>${p.games.slice(0,300).map(g=>html`<tr key=${g.date+g.a+g.b} className="border-b border-line/60"><td className="py-1.5 num text-xs">${g.date}</td><td>${nm(g.a)} ${'at'} ${nm(g.b)}</td>
     <td className="num text-right">${sg(-g.m)}</td><td className="num text-right">${g.vs!=null?sg(g.vs):'—'}</td><td className="num text-right">${g.close!=null?sg(g.close):'—'}</td><td className="num text-right">${g.wp!=null?(g.wp*100).toFixed(0)+'%':'—'}</td>
     <td className="num text-right">${g.as!=null?`${g.as}-${g.bs}`:'—'}</td><td className="text-[11px] ${''} text-mute">${g.pregame?'Before tip':'After tip (excluded)'}${g.rev?` · ${g.rev} later update${g.rev>1?'s':''}`:''}</td></tr>`)}</tbody></table></div>
    <div className="text-[11px] text-mute mt-2">Full log: <a className="text-hoop" href="data/predictions/log.json">data/predictions/log.json</a>. Later re-projections are stored as revisions; grading always uses the first published projection. Lines are from ESPN's public scoreboard.</div></section></div>`}
function Methodology({go}){
  const S=({t,children})=>html`<section className="grid gap-2"><h2 className="text-lg font-semibold">${t}</h2><div className="text-[15px] leading-relaxed text-ink/90 grid gap-2">${children}</div></section>`;
  return html`<article className="grid gap-6 max-w-[760px]"><div><div className="text-[11px] font-bold tracking-wider text-hoop">METHODOLOGY</div><h1 className="text-3xl font-semibold">How CBBQuant works</h1></div>
   <${S} t="TAR: team ratings"><p>TAR (True Adjusted Rating) estimates how many points per 100 possessions a team would beat an average Division I team by on a neutral floor. It starts from offensive and defensive efficiency adjusted for opponent strength and venue, then removes noise the scoreboard doesn't: three-point and free-throw luck on defense (opponents' shooting a team has little control over), shooting that runs ahead of the shot quality behind it, and close-game luck.</p><p>Ratings update every morning from the previous day's box scores. Early in the season, each team's rating is pulled toward the league average and that pull fades as it plays more games, so a few lucky results can't produce an extreme rating.</p><//>
   <${S} t="pTAR: player ratings"><p>pTAR estimates how many points per 100 possessions a player adds compared with a typical starter. It starts from a box-score plus-minus estimate, then adjusts for opponent quality and shooting luck, and is pulled toward average for small samples. Players are ranked once they've appeared in enough of their team's games and played enough of its minutes.</p><//>
   <${S} t="Game projections"><p>Each projection combines the two teams' ratings, expected tempo, home-court advantage (adjusted for venue, travel and altitude), and matchup factors such as three-point defense and free-throw rate. The output is a projected score, margin, total and win probability.</p><p>When a key player is confirmed out, we show the original projection next to the adjusted one and say what changed. We never treat a lack of injury news as confirmation that a player is healthy.</p><//>
   <${S} t="How we keep score"><p>Every projection is logged with a timestamp the first time it's published and is never edited. Only projections logged before tipoff count in the <button onClick=${()=>go('performance')} className="text-hoop">Model Performance Center</button>. Lines are the market lines posted at the time of publication; we also record the last line before tipoff to show whether the market moved toward or away from us.</p><p>Historical tools in QuantLab use season-level data from 2008 onward and are labelled as retrospective: they're useful for comparison, but they are not predictions made in advance.</p><//>
   <${S} t="What we don't publish"><p>The exact weights and code behind TAR and pTAR are proprietary. Everything you need to judge whether the model is any good is public: the inputs it uses, its full prediction log, and its results.</p><//>
   <div className="text-xs text-mute">CBBQuant projections are estimates, not guarantees, and nothing on this site is betting advice.</div></article>`}
window.CBBQ_FEAT=Object.assign(window.CBBQ_FEAT||{},{Perf,Methodology});
}
})();
