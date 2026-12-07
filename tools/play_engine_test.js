// Statistical tests for the Play Mode engine (assets/game/engine.js). Run: node tools/play_engine_test.js [games per matchup]
const fs=require('fs'),E=require('../assets/game/engine.js');
const D=JSON.parse(fs.readFileSync('data.json'));const LG={eff:105,t:71,sigma:11.2,...D.league};const rows=D.teams;const L=E.league(rows);
const erf=x=>{const t=1/(1+.3275911*Math.abs(x));const y=1-(((((1.061405429*t-1.453152027)*t)+1.421413741)*t-.284496736)*t+.254829592)*t*Math.exp(-x*x);return x>=0?y:-y};
const Phi=z=>.5*(1+erf(z/Math.SQRT2));
const prof={};const P=id=>prof[id]||(prof[id]=E.teamProfile(rows.find(r=>r.id===id),JSON.parse(fs.readFileSync(`data/teams/${id}.json`)),L));
function proj(A,B,venue){const poss=A.adjT*B.adjT/LG.t;const h=venue==='A'?A.hca:venue==='B'?-B.hca:0;
  const pA=(A.adjO+B.adjD-LG.eff)*poss/100+h/2,pB=(B.adjO+A.adjD-LG.eff)*poss/100-h/2;return {pA,pB,poss,m:pA-pB,wp:Phi((pA-pB)/LG.sigma)}}
module.exports={P,proj,rows,L,E,Phi,LG};
if(require.main===module){
const N=+process.argv[2]||400;let r=E.makeRng('pairs');const top=rows.filter(x=>x.w+x.l>=5);
const pairs=[];for(let i=0;i<60;i++){const a=top[Math.floor(r()*top.length)],b=top[Math.floor(r()*top.length)];if(a.id!==b.id)pairs.push([a,b,['A','B','N'][i%3]])}
let sW=0,sP=0,sb=0,errs=0,ot=0,g=0,mm=0,tot=0,totP=0,mSq=0,mSqP=0,bins={};const dev=[];
for(const [a,b,v] of pairs){const pr=proj(a,b,v);const A=P(a.id),B=P(b.id);let w=0,ms=0,ts=0,m2=0;
  for(let k=0;k<N;k++){const G=E.play(A,B,pr,L,{seed:`${a.id}-${b.id}-${k}`,venue:v});const e=E.reconcile(G);if(e.length){errs++;if(errs<4)console.log(e)}
    const m=G.score.A-G.score.B;if(m>0)w++;ms+=m;m2+=(m-pr.m)**2;ts+=G.score.A+G.score.B;if(G.ot)ot++;g++}
  const wr=w/N;sW+=wr;sP+=pr.wp;mm+=ms/N-pr.m;tot+=ts/N;totP+=pr.pA+pr.pB;mSq+=m2/N;dev.push([a.name,b.name,v,+pr.wp.toFixed(3),+wr.toFixed(3),+(ms/N).toFixed(1),+pr.m.toFixed(1)]);
  const bi=Math.min(9,Math.floor(Math.max(pr.wp,1-pr.wp)*10));(bins[bi]=bins[bi]||[0,0,0]);bins[bi][0]++;bins[bi][1]+=Math.max(pr.wp,1-pr.wp);bins[bi][2]+=pr.wp>=.5?wr:1-wr}
const n=pairs.length;console.log({games:g,reconcileErrors:errs,meanMarginBias:+(mm/n).toFixed(2),marginSD:+Math.sqrt(mSq/n).toFixed(2),targetSD:LG.sigma,
  meanTotal:+(tot/n).toFixed(1),projTotal:+(totP/n).toFixed(1),otRate:+(ot/g).toFixed(3),meanWin:+(sW/n).toFixed(3),meanProj:+(sP/n).toFixed(3)});
for(const k of Object.keys(bins).sort())console.log('fav bin',k/10,'n',bins[k][0],'model',(bins[k][1]/bins[k][0]).toFixed(3),'sim',(bins[k][2]/bins[k][0]).toFixed(3));
}
if(require.main===module){
  // reproducibility: same seed and tactics -> identical game; a tactic change at minute 30 leaves the first 30 minutes identical
  const a=rows.find(x=>x.id==='illinois')||rows[0],b=rows.find(x=>x.id==='duke')||rows[1],pr=proj(a,b,'A');
  const g1=E.play(P(a.id),P(b.id),pr,L,{seed:'replay-1'}),g2=E.play(P(a.id),P(b.id),pr,L,{seed:'replay-1'});
  const g3=E.play(P(a.id),P(b.id),pr,L,{seed:'replay-1',tactics:{A:[{t:1800,tac:{defense:'pressure'}}],B:[]}});
  const pre=x=>JSON.stringify(x.events.filter(e=>e.t<1800).map(e=>[e.type,e.sA,e.sB,e.clock]));
  console.log('reproducible:',JSON.stringify(g1.events)===JSON.stringify(g2.events),'| prefix kept after mid-game tactic change:',pre(g1)===pre(g3));
  // overtime and blowout rates for near-even matchups (|model margin| < 3)
  let n=0,ot=0,top=rows.filter(x=>x.w+x.l>=5),rr=E.makeRng('even');
  for(let i=0;i<4000&&n<6000;i++){const x=top[Math.floor(rr()*top.length)],y=top[Math.floor(rr()*top.length)];if(x.id===y.id)continue;const p=proj(x,y,'N');if(Math.abs(p.m)>=3)continue;
    for(let k=0;k<30;k++){const G=E.play(P(x.id),P(y.id),p,L,{seed:i+'e'+k});n++;if(G.ot)ot++}}
  console.log('near-even games',n,'overtime rate',(ot/n).toFixed(3));
}
if(require.main===module){
  // the live box score rebuilt from events matches the engine's final box score for every player and stat
  let bad=0,n=0;const top=rows.filter(x=>x.w+x.l>=5);const rr=E.makeRng('box');
  for(let i=0;i<300;i++){const x=top[Math.floor(rr()*top.length)],y=top[Math.floor(rr()*top.length)];if(x.id===y.id)continue;const G=E.play(P(x.id),P(y.id),proj(x,y,'N'),L,{seed:'bx'+i});n++;
    const B=E.boxAt(G,G.events.length);for(const s of ['A','B'])for(const [pid,p] of Object.entries(G.pbox[s]))for(const k of ['pts','fgm','fga','tpm','tpa','ftm','fta','reb','ast','stl','blk','tov','pf'])if(B[s][pid][k]!==p[k]){bad++;if(bad<3)console.log('boxAt mismatch',k,p.name,B[s][pid][k],p[k])}
    for(const s of ['A','B'])for(const [pid,p] of Object.entries(G.pbox[s]))if(Math.abs(B[s][pid].min-p.min)>1){bad++;if(bad<3)console.log('min mismatch',p.name,B[s][pid].min,p.min)}}
  console.log('live box score check:',n,'games,',bad,'mismatches');
}
