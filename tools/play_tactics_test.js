// Coach Mode balance test: each tactic is applied for team A for the whole game against an opponent on default settings.
// Pass: no tactic improves win probability in (nearly) every matchup and none has a large average edge.
const {E,P,proj,rows,L}=require('./play_engine_test.js');
const N=+process.argv[2]||150;let r=E.makeRng('tac');const top=rows.filter(x=>x.w+x.l>=5);const pairs=[];
for(let i=0;i<40;i++){const a=top[Math.floor(r()*top.length)],b=top[Math.floor(r()*top.length)];if(a.id!==b.id)pairs.push([a,b])}
const opts=[['tempo','slow'],['tempo','fast'],['offense','inside'],['offense','perimeter'],['defense','zone'],['defense','press'],['boards','crash'],['boards','getback'],['depth','tight'],['depth','deep']];
const res={};
for(const [a,b] of pairs){const pr=proj(a,b,'N'),A=P(a.id),B=P(b.id);
  const run=tac=>{let w=0,pts=0;for(let k=0;k<N;k++){const G=E.play(A,B,pr,L,{seed:`${a.id}${b.id}${k}`,tactics:{A:tac?[{t:0,tac}]:[],B:[]}});w+=G.winner==='A';pts+=G.score.A-G.score.B}return [w/N,pts/N]};
  const [w0,m0]=run(null);
  for(const [k,v] of opts){const [w,m]=run({[k]:v});(res[k+':'+v]=res[k+':'+v]||[]).push({dw:w-w0,dm:m-m0,fav:pr.wp>.5,wp:pr.wp})}}
for(const [k,x] of Object.entries(res)){const dm=x.map(y=>y.dm),dw=x.map(y=>y.dw);const mean=a=>a.reduce((s,v)=>s+v,0)/a.length;
  const fav=x.filter(y=>y.wp>.6),dog=x.filter(y=>y.wp<.4);
  console.log(k.padEnd(18),'avg margin',mean(dm).toFixed(2).padStart(6),'avg win',(mean(dw)*100).toFixed(1).padStart(5)+'pp','helps in',(x.filter(y=>y.dm>0).length+'/'+x.length).padStart(6),
   'fav win',(fav.length?(mean(fav.map(y=>y.dw))*100).toFixed(1):'-')+'pp','dog win',(dog.length?(mean(dog.map(y=>y.dw))*100).toFixed(1):'-')+'pp')}
