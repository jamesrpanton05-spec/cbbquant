/* CBBQuant feature module: quantlab. Loaded on demand; a failure here cannot break the rest of the site.
   Shared helpers come from the main app through window.CBBQ (live bindings). */
(function(){
if(!window.CBBQ)return;
with(window.CBBQ){
/* ---------- QuantLab: simulation hub + conference tournament simulator ---------- */
function QuantLab({go}){
  const C=[['matchup','Swords','Matchup simulator','Any two current teams: home, away or neutral, custom tempo, crowd, tip time and fatigue. Projected score, spread and win probability.'],
    ['history','History','Time machine','Every team since 2008 from season-level data. Pit a past team against today\'s, or find a team\'s historical twins. Retrospective, not a prediction.'],
    ['bracket','Network','NCAA Tournament','Build a 64-team field from current ratings and simulate it, round by round.'],
    ['conftourney','Trophy','Conference tournaments','Simulate any conference\'s tournament thousands of times: title, final and semifinal odds for every team.'],
    ['rankings','UserMinus','Player availability','Open any player and press "Test impact" to rerun a game without him. Provisional until our availability model is validated.']];
  return html`<div className="grid gap-5 max-w-[1000px]"><div><h1 className="text-2xl font-semibold">QuantLab</h1><div className="text-sm text-mute">Free simulation tools built on CBBQuant's ratings. Every result can be shared.</div></div>
   <div className="grid sm:grid-cols-2 gap-3">${C.map(([k,ic,t,d])=>html`<button key=${k} onClick=${()=>go(k)} className="text-left bg-panel hover:bg-panel2 border border-line hover:border-hoop rounded-xl p-4 grid gap-1.5"><span className="inline-flex items-center gap-2 font-semibold"><${Icon} n=${ic} s=${18}/>${t}</span><span className="text-sm text-mute">${d}</span></button>`)}</div>
   <div className="text-[11px] text-mute">Methodology and track record: <button onClick=${()=>go('methodology')} className="text-hoop">How the model works</button> · <button onClick=${()=>go('performance')} className="text-hoop">Model Performance Center</button></div></div>`}
function ConfTourney({rows,W}){
  const confs=useMemo(()=>[...new Set(rows.map(r=>r.conf).filter(Boolean))].sort(),[rows]);
  const [conf,setConf]=useState(()=>{const m=location.hash.match(/conf=([^&]+)/);return m?decodeURIComponent(m[1]):'B10'});const [n,setN]=useState(5000);const [res,setRes]=useState(null);
  const teams=useMemo(()=>rows.filter(r=>r.conf===conf).sort((a,b)=>a.tarRank-b.tarRank),[rows,conf]);
  useEffect(()=>{if(teams.length<2){setRes(null);return}
    const N=teams.length,P=1<<Math.ceil(Math.log2(N));
    const cx={venue:'N',site:-1,tip:19,crowd:100,a:{...S0},b:{...S0}};const wp=teams.map(A=>teams.map(B=>A===B?.5:project(A,B,cx,W).wp));
    const order=s=>{let o=[1];while(o.length<s){const m=o.length*2+1;o=o.flatMap(x=>[x,m-x])}return o};const slots=order(P).map(sd=>sd<=N?sd-1:-1);
    const cnt=teams.map(()=>[0,0,0]);
    for(let it=0;it<n;it++){let cur=slots.slice();
      while(cur.length>1){const nx=[];for(let i=0;i<cur.length;i+=2){const x=cur[i],y=cur[i+1];const w=x<0?y:y<0?x:(Math.random()<wp[x][y]?x:y);nx.push(w)}
        if(nx.length===4)nx.forEach(i=>i>=0&&cnt[i][2]++);if(nx.length===2)nx.forEach(i=>i>=0&&cnt[i][1]++);if(nx.length===1&&nx[0]>=0)cnt[nx[0]][0]++;cur=nx}}
    setRes({cnt,P,N});try{history.replaceState(null,'','#conftourney?conf='+encodeURIComponent(conf))}catch(e){}},[teams,n,W]);
  const pc=x=>x/n*100;
  return html`<div className="grid gap-4 max-w-[900px]"><div><h1 className="text-2xl font-semibold">Conference tournament simulator</h1>
    <div className="text-sm text-mute">Every team in the conference, seeded by current CBBQuant rating, single elimination on a neutral floor, top seeds get byes. Real formats and seeding (by conference record) differ; this shows who the ratings favor.</div></div>
   <div className="flex flex-wrap gap-2 items-center"><select value=${conf} onChange=${e=>setConf(e.target.value)} className="h-10 px-2 rounded-lg bg-panel border border-line text-sm">${confs.map(c=>html`<option key=${c} value=${c}>${c}</option>`)}</select>
    <select value=${n} onChange=${e=>setN(+e.target.value)} className="h-10 px-2 rounded-lg bg-panel border border-line text-sm">${[1000,5000,20000].map(v=>html`<option key=${v} value=${v}>${v.toLocaleString()} simulations</option>`)}</select>
    <button onClick=${()=>{navigator.clipboard&&navigator.clipboard.writeText(location.href)}} className="h-10 px-3 rounded-lg border border-line text-sm inline-flex items-center gap-1.5 hover:border-hoop"><${Icon} n="Link" s=${14}/>Copy link</button></div>
   ${res&&html`<table className="w-full text-sm"><thead><tr className="text-[11px] text-mute text-left border-b border-line"><th className="py-1.5">Seed</th><th>Team</th><th className="text-right">Semifinal</th><th className="text-right">Final</th><th className="text-right">Champion</th></tr></thead>
    <tbody>${teams.map((t,i)=>{const c=res.cnt[i];return html`<tr key=${t.id} className="border-b border-line/60"><td className="py-1.5 num text-mute">${i+1}</td><td><button onClick=${()=>OPEN(t.id)} className="inline-flex items-center gap-1.5 hover:text-hoop"><${TeamLogo} t=${t} s=${16}/>${t.name}</button></td>
     <td className="num text-right">${res.N>=4?pc(c[2]).toFixed(1)+'%':'—'}</td><td className="num text-right">${pc(c[1]).toFixed(1)}%</td><td className="num text-right font-semibold"><span className="inline-flex items-center gap-2"><span className="h-2 rounded bg-hoop/70" style=${{width:Math.max(2,pc(c[0])*1.2)+'px'}}></span>${pc(c[0]).toFixed(1)}%</span></td></tr>`})}</tbody></table>`}</div>`}
window.CBBQ_FEAT=Object.assign(window.CBBQ_FEAT||{},{QuantLab,ConfTourney});
}
})();
