/* CBBQuant feature module: studio. Loaded on demand; a failure here cannot break the rest of the site.
   Shared helpers come from the main app through window.CBBQ (live bindings). */
(function(){
if(!window.CBBQ)return;
with(window.CBBQ){
/* ---------- Content Studio (internal): branded graphics from verified CBBQuant data, exported as PNG ---------- */
const FMTS={portrait:[1080,1350,'Instagram post'],story:[1080,1920,'Instagram Story'],x:[1600,900,'X / Twitter']};
const imgCache={};const loadImg=src=>imgCache[src]||(imgCache[src]=new Promise(r=>{const i=new Image();i.onload=()=>r(i);i.onerror=()=>r(null);i.src=src}));
const logoImg=t=>{const id=logoId(t);return id?loadImg(logoSrc(id,256)):Promise.resolve(null)};
async function drawStudio(cv,spec,fmt){
  const [W,H]=FMTS[fmt];cv.width=W;cv.height=H;const c=cv.getContext('2d');const S=Math.min(W,H)/1080;const F=(w,px,mono)=>`${w} ${Math.round(px*S)}px ${mono?"'JetBrains Mono',monospace":"Inter,system-ui,sans-serif"}`;
  try{await document.fonts.ready}catch(e){}
  c.fillStyle='#07090c';c.fillRect(0,0,W,H);const g=c.createRadialGradient(W*.85,H*.05,0,W*.85,H*.05,W*.9);g.addColorStop(0,'rgba(255,122,26,.16)');g.addColorStop(1,'rgba(255,122,26,0)');c.fillStyle=g;c.fillRect(0,0,W,H);
  c.fillStyle='#ff7a1a';c.fillRect(0,0,W,12*S);
  const pad=64*S;let y=pad+40*S;c.textBaseline='alphabetic';
  c.fillStyle='#8b98a8';c.font=F(700,24);c.fillText('CBBQUANT · BEYOND THE BOX SCORE',pad,y);
  if(spec.kicker){c.fillStyle='#ff7a1a';c.font=F(800,26);const kw=c.measureText(spec.kicker).width;c.fillText(spec.kicker,W-pad-kw,y)}
  y+=74*S;c.fillStyle='#e6edf3';let ts=64;c.font=F(800,ts);while(c.measureText(spec.title).width>W-2*pad&&ts>34){ts-=2;c.font=F(800,ts)}c.fillText(spec.title,pad,y);
  if(spec.sub){y+=46*S;c.fillStyle='#8b98a8';c.font=F(500,28);c.fillText(spec.sub,pad,y)}
  y+=40*S;const top=y,bottom=H-pad-50*S;
  if(spec.kind==='list'){
    const cols=spec.rows.length>14&&W>H?2:spec.rows.length>13&&fmt==='portrait'?2:1;const per=Math.ceil(spec.rows.length/cols);const colW=(W-2*pad-(cols-1)*40*S)/cols;const rh=Math.min(96*S,(bottom-top)/per);
    for(let i=0;i<spec.rows.length;i++){const r=spec.rows[i];const col=Math.floor(i/per),row=i%per;const x=pad+col*(colW+40*S),yy=top+row*rh;
      c.fillStyle=row%2?'rgba(255,255,255,.025)':'rgba(255,255,255,.05)';c.fillRect(x,yy,colW,rh-6*S);
      const mid=yy+rh/2;let xx=x+16*S;c.fillStyle='#8b98a8';c.font=F(700,Math.min(30,rh/S*.36),1);c.fillText(r.rank??'',xx,mid+10*S);xx+=58*S*(rh/(96*S))**.3;
      if(r.team){const im=await logoImg(r.team);const ls=rh*.62;if(im)c.drawImage(im,xx,mid-ls/2,ls,ls);xx+=ls+16*S}
      c.font=F(800,Math.min(34,rh/S*.4),1);const vw=c.measureText(r.value).width;c.fillStyle='#e6edf3';let fs=Math.min(32,rh/S*.38);c.font=F(700,fs);const maxw=colW-(xx-x)-vw-36*S;let lab=r.label;while(c.measureText(lab).width>maxw&&lab.length>4)lab=lab.slice(0,-2)+'…';c.fillText(lab,xx,mid+(r.sub?-2:10)*S);
      if(r.sub){c.fillStyle='#8b98a8';c.font=F(500,fs*.62);c.fillText(r.sub,xx,mid+24*S)}
      c.textAlign='right';c.fillStyle=r.color||'#ff7a1a';c.font=F(800,Math.min(34,rh/S*.4),1);c.fillText(r.value,x+colW-16*S,mid+(r.vsub?-2:10)*S);
      if(r.vsub){c.fillStyle='#8b98a8';c.font=F(500,fs*.6,1);c.fillText(r.vsub,x+colW-16*S,mid+24*S)}c.textAlign='left'}}
  if(spec.kind==='versus'){
    const L=spec.left,R=spec.right;const cy=top+(bottom-top)*(H>W*1.5?.32:.3);const ls=Math.min(260*S,(bottom-top)*.38);
    for(const [t,cx] of [[L,W*.27],[R,W*.73]]){const im=await logoImg(t.team);if(im)c.drawImage(im,cx-ls/2,cy-ls/2,ls,ls);else{c.fillStyle=(t.team&&t.team.color)||'#1e2733';c.beginPath();c.arc(cx,cy,ls*.42,0,7);c.fill();c.fillStyle='#e6edf3';c.textAlign='center';c.font=F(800,ls/S*.3);c.fillText(t.name.split(' ').filter(w=>!/^\d/.test(w)).map(w=>w[0]).join('').slice(0,3).toUpperCase(),cx,cy+ls*.1);c.textAlign='left'}c.textAlign='center';c.fillStyle='#e6edf3';let fs=40;c.font=F(800,fs);while(c.measureText(t.name).width>W*.42&&fs>22){fs-=2;c.font=F(800,fs)}c.fillText(t.name,cx,cy+ls/2+52*S);
      c.fillStyle='#8b98a8';c.font=F(500,24);c.fillText(t.meta||'',cx,cy+ls/2+88*S);c.fillStyle='#ff7a1a';c.font=F(800,96,1);c.fillText(t.score??'',cx,cy+ls/2+190*S)}
    c.fillStyle='#8b98a8';c.font=F(800,40);c.textAlign='center';c.fillText(spec.mid||'VS',W/2,cy+14*S);
    const by=cy+ls/2+250*S;if(spec.wp!=null&&by<bottom-60*S){const bw=W-2*pad;c.fillStyle='#1e2733';c.fillRect(pad,by,bw,22*S);c.fillStyle='#ff7a1a';c.fillRect(pad,by,bw*spec.wp,22*S);
      c.font=F(700,26,1);c.textAlign='left';c.fillStyle='#e6edf3';c.fillText(`${Math.round(spec.wp*100)}%`,pad,by+62*S);c.textAlign='right';c.fillText(`${Math.round((1-spec.wp)*100)}%`,W-pad,by+62*S);c.textAlign='center';c.fillStyle='#8b98a8';c.font=F(600,22);c.fillText('WIN PROBABILITY',W/2,by+62*S)}
    if(spec.lines){c.textAlign='center';c.fillStyle='#e6edf3';c.font=F(600,28);spec.lines.forEach((l,i)=>c.fillText(l,W/2,Math.min(bottom-10*S,by+120*S+i*42*S)))}c.textAlign='left'}
  if(spec.kind==='compare'){
    const ph=Math.min(300*S,(bottom-top)*.32);for(const [p,cx] of [[spec.left,W*.27],[spec.right,W*.73]]){let im=p.photo?await loadImg(p.photo):null;if(!im)im=await logoImg(p.team);if(im){const r=im.width/im.height;const h=ph,w=h*r;c.drawImage(im,cx-w/2,top,w,h)}
      c.textAlign='center';c.fillStyle='#e6edf3';let fs=36;c.font=F(800,fs);while(c.measureText(p.name).width>W*.44&&fs>20){fs-=2;c.font=F(800,fs)}c.fillText(p.name,cx,top+ph+48*S);c.fillStyle='#8b98a8';c.font=F(500,22);c.fillText(p.meta,cx,top+ph+82*S)}
    const st=spec.stats;const y0=top+ph+120*S;const rh=Math.min(64*S,(bottom-y0)/st.length);
    st.forEach(([lab,a,b,fmtv,hi],i)=>{const yy=y0+i*rh+rh/2;c.textAlign='center';c.fillStyle='#8b98a8';c.font=F(600,22);c.fillText(lab,W/2,yy+8*S);const better=hi===false?a<b:a>b;
      c.font=F(800,34,1);c.fillStyle=a===b?'#e6edf3':better?'#2fd27a':'#e6edf3';c.textAlign='right';c.fillText(fmtv(a),W*.36,yy+12*S);c.fillStyle=a===b?'#e6edf3':!better?'#2fd27a':'#e6edf3';c.textAlign='left';c.fillText(fmtv(b),W*.64,yy+12*S)});c.textAlign='left'}
  c.fillStyle='#1e2733';c.fillRect(pad,H-pad-34*S,W-2*pad,2*S);c.font=F(800,24);const bw=c.measureText('@CBBQUANT · cbbquant.com').width;c.fillStyle='#8b98a8';let ff=22;c.font=F(600,ff);while(spec.foot&&c.measureText(spec.foot).width>W-2*pad-bw-30*S&&ff>14){ff--;c.font=F(600,ff)}c.fillText(spec.foot||'',pad,H-pad+2*S);c.textAlign='right';c.fillStyle='#e6edf3';c.font=F(800,24);c.fillText('@CBBQUANT · cbbquant.com',W-pad,H-pad+2*S);c.textAlign='left'}
const STUDIO_T=[['top25','The CBBQuant 25'],['tarmovers','Stock Up / Stock Down'],['scores','The Quant Report'],['ptarmovers','Player Stock Watch'],['preview','Game of the Day'],['historical','What If? Historical Matchups'],['confpower','Conference Power Index'],['upsets','Upset Watch'],['ncaa','March Madness Monitor'],['mvm','Model vs. Market'],['weekend','Weekend Preview'],['playercomp','Player comparison'],['recap','Postgame recap']];
/* captions: built only from the numbers on the graphic */
const TAGS='#CollegeBasketball #CBB #MarchMadness #CBBQuant';
function captionsFor(tpl,spec){if(!spec||spec.err)return null;const name=(STUDIO_T.find(x=>x[0]===tpl)||[])[1]||spec.title;
  let lines=[];if(spec.kind==='list')lines=spec.rows.slice(0,5).map(r=>`${r.rank!=null&&r.rank!==''?r.rank+'. ':''}${r.label}${r.sub?' ('+r.sub+')':''}: ${r.value}`);
  if(spec.kind==='versus')lines=[`${spec.left.name} ${spec.left.score??''} · ${spec.right.name} ${spec.right.score??''}`,...(spec.lines||[]),...(spec.wp!=null?[`Win probability: ${spec.left.name} ${Math.round(spec.wp*100)}%`]:[])];
  if(spec.kind==='compare')lines=spec.stats.slice(0,4).map(([l,a,b,f])=>`${l}: ${spec.left.name} ${f(a)} · ${spec.right.name} ${f(b)}`);
  const ig=`${name.toUpperCase()} | ${spec.sub||''}\n\n${lines.join('\n')}\n\n${spec.foot?spec.foot+'\n':''}Full ratings and projections free at cbbquant.com (link in bio).\nFollow @cbbquant: the game, beyond the box score.\n\n${TAGS}`;
  let x=`${name}: ${lines.slice(0,3).join(' · ')}`;if(x.length>250)x=x.slice(0,247)+'…';x+=' cbbquant.com';
  return {instagram:ig,x}}

function Studio({rows,by,data,W}){
  const qp=new URLSearchParams((location.hash.split('?')[1])||'');
  const [tpl,setTpl]=useState(qp.get('tpl')||'top25');const [fmt,setFmt]=useState(qp.get('fmt')||'portrait');const [sel,setSel]=useState({});const [msg,setMsg]=useState('');const cv=useRef(null);
  const [P]=usePlayers();const [h]=useHist();const [ph,setPh]=useState(null);const [perf,setPerf]=useState(null);const [photos,setPhotos]=useState({});
  useEffect(()=>{fetch('data/players/history.json').then(r=>r.ok?r.json():{}).then(setPh).catch(()=>setPh({}));loadPerf().then(setPerf);fetch('social/player-index/photos/approved.json').then(r=>r.ok?r.json():{}).then(setPhotos).catch(()=>{})},[]);
  const ranked=useMemo(()=>[...rows].sort((a,b)=>a.tarRank-b.tarRank),[rows]);const date=data.asOf||'';const cx={venue:'N',site:-1,tip:19,crowd:100,a:{...S0},b:{...S0}};
  const games=(data.games||[]).filter(g=>by[g.a]&&by[g.b]).map(g=>gameView(g,by,W)).filter(Boolean);
  const spec=useMemo(()=>{try{
    if(tpl==='top25')return {kind:'list',kicker:'TOP 25',title:'CBBQuant Top 25',sub:`True Adjusted Rating · ${date}`,rows:ranked.slice(0,25).map(t=>({rank:t.tarRank,team:t,label:t.name,value:sg(t.tar),vsub:t.prevRank&&t.prevRank!==t.tarRank?(t.prevRank>t.tarRank?'▲':'▼')+Math.abs(t.prevRank-t.tarRank):''})),foot:'Ratings: points per 100 possessions vs. an average D-I team'};
    if(tpl==='tarmovers'){const mv=rows.filter(r=>r.prevRank&&r.tarRank<=100).map(r=>[r.prevRank-r.tarRank,r]);const up=[...mv].sort((a,b)=>b[0]-a[0]).filter(x=>x[0]>0).slice(0,5),dn=[...mv].sort((a,b)=>a[0]-b[0]).filter(x=>x[0]<0).slice(0,5);
      if(!up.length&&!dn.length)return {err:'No ranking changes since the last update.'};return {kind:'list',kicker:'MOVERS',title:'Biggest TAR movers',sub:`Top-100 teams · change since last update · ${date}`,rows:[...up,...dn].map(([n,t])=>({rank:t.tarRank,team:t,label:t.name,sub:`was No. ${t.prevRank}`,value:(n>0?'▲':'▼')+Math.abs(n),color:n>0?'#2fd27a':'#ff5c5c'}))}}
    if(tpl==='ptarmovers'){if(!P||!ph)return {err:'Loading…'};const ds=[...new Set(Object.values(ph).flatMap(x=>x.map(y=>y[0])))].sort();if(ds.length<2)return {err:'The player rankings archive needs at least two days of snapshots (started Dec 4, 2026).'};
      const [d0,d1]=ds.slice(-2);const mv=Object.entries(ph).map(([pid,x])=>{const a=x.find(y=>y[0]===d0),b=x.find(y=>y[0]===d1);return a&&b&&b[1]<=100?[a[1]-b[1],pid,b]:null}).filter(Boolean).sort((a,b)=>b[0]-a[0]);
      return {kind:'list',kicker:'pTAR',title:'Player ranking movers',sub:`${d0} → ${d1} · top 100`,rows:[...mv.slice(0,5),...mv.slice(-5).reverse()].filter(x=>x[0]!==0).map(([n,pid,b])=>{const p=P.byId[pid];return {rank:b[1],team:p&&by[p.t],label:p?p.n:pid,sub:p&&by[p.t]?by[p.t].name:'',value:(n>0?'▲':'▼')+Math.abs(n),color:n>0?'#2fd27a':'#ff5c5c'}})}}
    if(tpl==='preview'||tpl==='historical'){let v;if(tpl==='preview'){v=games.find(x=>x.key===sel.game)||[...games].sort((a,b)=>b.ex-a.ex)[0];if(!v)return {err:'No games on today\'s slate.'}}else{if(!h)return {err:'Loading history…'};const cs=curStats(rows);const pick=id=>h.rows.find(x=>x.id===id);const a=pick(sel.ha)||h.rows.find(x=>x.y===2008&&x.rd===6),b=pick(sel.hb)||h.rows.filter(x=>x.rd===6).slice(-1)[0];
        const A=histToTeam(a,cs,rows),B=histToTeam(b,cs,rows);const p=project(A,B,cx,W);v={A,B,p,g:{neutral:true},hasV:false,hist:[a,b]}}
      const p=v.p;const L={team:v.A,name:v.A.name,meta:tpl==='historical'?`${v.hist[0].w}-${v.hist[0].l} · ${RDS[v.hist[0].rd]}`:`No. ${v.A.tarRank} · ${v.A.w}-${v.A.l}`,score:Math.round(p.pA)},R={team:v.B,name:v.B.name,meta:tpl==='historical'?`${v.hist[1].w}-${v.hist[1].l} · ${RDS[v.hist[1].rd]}`:`No. ${v.B.tarRank} · ${v.B.w}-${v.B.l}`,score:Math.round(p.pB)};
      const fav=p.m>=0?v.A:v.B;return {kind:'versus',kicker:tpl==='historical'?'WHAT IF?':'GAME OF THE DAY',title:tpl==='historical'?'What If? Historical Matchup':'Game of the Day',sub:tpl==='historical'?'Neutral floor · season-level ratings, retrospective':`${v.g.neutral?'Neutral site':'at '+v.B.name} · ${v.g.time||''} · ${date}`,left:L,right:R,mid:v.g.neutral?'VS':'AT',wp:p.wp,
        lines:[`Projected: ${fav.name} by ${Math.abs(p.m).toFixed(1)} · Total ${(p.pA+p.pB).toFixed(1)}`].concat(v.hasV?[`Market: ${v.B.name} ${sg(v.g.vs)}`]:[]),foot:tpl==='historical'?'Projection, not a result. Teams from 2008+ season data.':'CBBQuant projection · not betting advice'}}
    if(tpl==='mvm'){const L=games.filter(v=>v.hasV&&Math.abs(v.vGap)>=2).sort((a,b)=>Math.abs(b.vGap)-Math.abs(a.vGap)).slice(0,fmt==='x'?8:8);if(!L.length)return {err:'No games today with a 2+ point gap between CBBQuant and the market line.'};
      return {kind:'list',kicker:'MODEL VS. MARKET',title:'Model vs. Market',sub:`Biggest gaps between CBBQuant and the line · ${date}`,rows:L.map(v=>({team:v.vTeam,label:`${v.A.name} ${v.g.neutral?'vs.':'at'} ${v.B.name}`,sub:`CBBQuant ${v.B.name} ${sg(-v.p.m)} · Line ${sg(v.g.vs)}`,value:Math.abs(v.vGap).toFixed(1)+' pts'})),foot:'Projections, not betting advice'}}
    if(tpl==='weekend'){if(!games.length)return {err:'No games on the current slate.'};const top=[...games].sort((a,b)=>b.ex-a.ex).slice(0,8);
      return {kind:'list',kicker:'WEEKEND PREVIEW',title:'Weekend Preview',sub:`Must-watch games · CBBQuant projections · ${date}`,rows:top.map(v=>{const fav=v.p.m>=0?v.A:v.B;return {team:fav,label:`${v.A.name} ${v.g.neutral?'vs.':'at'} ${v.B.name}`,sub:`${fav.name} ${Math.round(Math.max(v.fp,1-v.fp)*100)}% · ${v.g.time||''}`,value:`${Math.round(v.p.pA)}-${Math.round(v.p.pB)}`}}),foot:'Away score first · projections from current ratings'}}
    if(tpl==='scores'){if(!games.length)return {err:'No games on today\'s slate.'};const top=[...games].sort((a,b)=>b.ex-a.ex).slice(0,fmt==='x'?8:10);
      return {kind:'list',kicker:'PROJECTIONS',title:'Predicted scores',sub:`Today's best games · ${date}`,rows:top.map(v=>{const fav=v.p.m>=0?v.A:v.B;return {team:fav,label:`${v.A.name} ${v.g.neutral?'vs.':'at'} ${v.B.name}`,sub:`${fav.name} ${Math.round(Math.max(v.fp,1-v.fp)*100)}% to win`,value:`${Math.round(v.p.pA)}-${Math.round(v.p.pB)}`}}),foot:'Away score first · CBBQuant projections'}}
    if(tpl==='upsets'){const u=games.filter(v=>v.fp<.68&&v.dog.tarRank-v.fav.tarRank>=20).sort((a,b)=>a.fp-b.fp).slice(0,8);if(!u.length)return {err:'No games meet the upset-alert bar today (underdog 32%+ and 20+ spots lower).'};
      return {kind:'list',kicker:'UPSET ALERT',title:'Upset alert',sub:`Underdogs with a real chance · ${date}`,rows:u.map(v=>({rank:v.dog.tarRank,team:v.dog,label:v.dog.name,sub:`vs. No. ${v.fav.tarRank} ${v.fav.name}`,value:`${Math.round((1-v.fp)*100)}%`})),foot:'Underdog win probability · CBBQuant'}}
    if(tpl==='confpower'){const m={};for(const r of rows)if(r.conf)(m[r.conf]=m[r.conf]||[]).push(r.tar);const L=Object.entries(m).filter(([,v])=>v.length>=6).map(([k,v])=>[k,v.reduce((a,b)=>a+b,0)/v.length,v.length]).sort((a,b)=>b[1]-a[1]).slice(0,fmt==='x'?16:12);
      return {kind:'list',kicker:'CONFERENCES',title:'Conference power rankings',sub:`Average team rating · ${date}`,rows:L.map(([k,a,n],i)=>({rank:i+1,label:k,sub:`${n} teams`,value:sg(a)})),foot:'Average CBBQuant rating of each conference'}}
    if(tpl==='ncaa'){const f=ranked.slice(0,64);const order=s=>{let o=[1];while(o.length<s){const m=o.length*2+1;o=o.flatMap(x=>[x,m-x])}return o};const slots=order(64).map(x=>x-1);const wp={};const pw=(i,j)=>{const k=i+'_'+j;return wp[k]??(wp[k]=project(f[i],f[j],cx,W).wp)};
      const cnt=new Array(64).fill(0),ff=new Array(64).fill(0);const N=3000;for(let it=0;it<N;it++){let cur=slots;while(cur.length>1){const nx=[];for(let i=0;i<cur.length;i+=2)nx.push(Math.random()<pw(cur[i],cur[i+1])?cur[i]:cur[i+1]);if(nx.length===4)nx.forEach(i=>ff[i]++);cur=nx}cnt[cur[0]]++}
      const L=f.map((t,i)=>[t,cnt[i]/N,ff[i]/N]).sort((a,b)=>b[1]-a[1]).slice(0,10);return {kind:'list',kicker:'IF IT STARTED TODAY',title:'National title odds',sub:`64-team field seeded by current rating · ${N.toLocaleString()} simulations`,rows:L.map(([t,c,q])=>({rank:t.tarRank,team:t,label:t.name,sub:`Final Four ${(q*100).toFixed(0)}%`,value:(c*100).toFixed(1)+'%'})),foot:'Simplified bracket from current ratings; the real field is chosen in March'}}
    if(tpl==='recap'){if(!perf)return {err:'Loading…'};const done=perf.games.filter(g=>g.as!=null&&by[g.a]&&by[g.b]);if(!done.length)return {err:'No graded finals yet.'};const g=done.find(x=>x.date+x.a+x.b===sel.recap)||done[0];
      const A=by[g.a],B=by[g.b];const right=(g.m>0)===(g.bs>g.as);return {kind:'versus',kicker:'FINAL',title:'Postgame recap',sub:`${g.date} · ${g.pregame?'pregame projection logged before tip':''}`,left:{team:A,name:A.name,meta:`No. ${A.tarRank}`,score:g.as},right:{team:B,name:B.name,meta:`No. ${B.tarRank}`,score:g.bs},mid:'FINAL',
        lines:[`CBBQuant projected ${g.m>=0?B.name:A.name} by ${Math.abs(g.m).toFixed(1)}${g.wp!=null?` (${Math.round(Math.max(g.wp,1-g.wp)*100)}%)`:''}`,right?'✓ Model had the winner':'✗ Model missed the winner'].concat(g.vs!=null?[`Market: ${B.name} ${sg(g.vs)}`]:[]),foot:'Graded in the Model Performance Center'}}
    if(tpl==='playercomp'){if(!P)return {err:'Loading players…'};const el=P.rows.filter(p=>p.rk).sort((a,b)=>a.rk-b.rk);const a=P.byId[sel.pa]||el[0],b=P.byId[sel.pb]||el[1];const ph_=p=>{const n=String(p.pid).replace('espn:','');return photos&&(photos[n]||photos[p.pid])?`social/player-index/photos/std/${n}.png`:null};
      const f1=v=>v==null?'—':(+v).toFixed(1);return {kind:'compare',kicker:'HEAD TO HEAD',title:'Player comparison',sub:`Season to date · ${date}`,left:{name:a.n,team:by[a.t],meta:`${by[a.t]?by[a.t].name:''} · No. ${a.rk}`,photo:ph_(a)},right:{name:b.n,team:by[b.t],meta:`${by[b.t]?by[b.t].name:''} · No. ${b.rk}`,photo:ph_(b)},
        stats:[['pTAR',a.ptar,b.ptar,v=>sg(v)],['Points',a.ppg,b.ppg,f1],['Rebounds',a.rpg,b.rpg,f1],['Assists',a.apg,b.apg,f1],['True shooting %',a.ts,b.ts,f1],['Usage %',a.usg,b.usg,f1],['Turnover %',a.tov,b.tov,f1,false]],foot:'pTAR: points per 100 possessions vs. a typical starter'}}
  }catch(e){return {err:'Could not build this graphic: '+e.message}}},[tpl,fmt,sel,rows,P,ph,h,perf,photos,data]);
  useEffect(()=>{window.__studio={ready:false,err:spec&&spec.err||null};if(spec&&!spec.err&&cv.current)drawStudio(cv.current,spec,fmt).then(()=>{window.__studio={ready:true,png:cv.current.toDataURL('image/png'),captions:captionsFor(tpl,spec),tpl,fmt,title:spec.title}})},[spec,fmt]);
  const cap=captionsFor(tpl,spec);
  const exportPng=()=>{cv.current.toBlob(b=>{const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download=`cbbquant-${tpl}-${fmt}-${isoDay(ctDate())}.png`;a.click();setMsg('Downloaded.')},'image/png')};
  const pick=(k,opts)=>html`<select value=${sel[k]||''} onChange=${e=>setSel({...sel,[k]:e.target.value})} className="h-10 px-2 rounded-lg bg-panel border border-line text-sm max-w-[260px]">${opts}</select>`;
  const pl=P?P.rows.filter(p=>p.rk).sort((a,b)=>a.rk-b.rk).slice(0,400):[];
  return html`<div className="grid gap-4"><div><h1 className="text-2xl font-semibold">Content Studio</h1><div className="text-sm text-mute">Internal tool. Pick a template and format; every number comes from today's verified CBBQuant data. Player photos appear only when owner-approved; otherwise team logos are used.</div></div>
   <div className="flex flex-wrap gap-2 items-center"><select value=${tpl} onChange=${e=>setTpl(e.target.value)} className="h-10 px-2 rounded-lg bg-panel border border-line text-sm">${STUDIO_T.map(([k,l])=>html`<option key=${k} value=${k}>${l}</option>`)}</select>
    <div className="flex rounded-lg border border-line overflow-hidden text-sm">${Object.entries(FMTS).map(([k,[,, l]])=>html`<button key=${k} onClick=${()=>setFmt(k)} className=${'px-3 h-10 '+(fmt===k?'bg-panel2 text-hoop':'text-mute')}>${l}</button>`)}</div>
    ${tpl==='preview'&&pick('game',games.map(v=>html`<option key=${v.key} value=${v.key}>${v.A.name} at ${v.B.name}</option>`))}
    ${tpl==='playercomp'&&[pick('pa',pl.map(p=>html`<option key=${p.pid} value=${p.pid}>${p.rk}. ${p.n}</option>`)),pick('pb',[html`<option key="" value="">(No. 2)</option>`,...pl.map(p=>html`<option key=${p.pid} value=${p.pid}>${p.rk}. ${p.n}</option>`)])]}
    ${tpl==='historical'&&h&&[pick('ha',h.rows.filter(x=>x.rd>=3).sort((a,b)=>b.y-a.y).map(x=>html`<option key=${x.id} value=${x.id}>${x.y} ${hName(x)} (${RDS[x.rd]})</option>`)),pick('hb',h.rows.filter(x=>x.rd>=3).sort((a,b)=>b.y-a.y).map(x=>html`<option key=${x.id} value=${x.id}>${x.y} ${hName(x)} (${RDS[x.rd]})</option>`))]}
    ${tpl==='recap'&&perf&&pick('recap',perf.games.filter(g=>g.as!=null&&by[g.a]&&by[g.b]).map(g=>html`<option key=${g.date+g.a+g.b} value=${g.date+g.a+g.b}>${g.date} ${by[g.a].name} at ${by[g.b].name}</option>`))}
    <button onClick=${exportPng} disabled=${!spec||spec.err} className="h-10 px-4 rounded-lg bg-hoop text-black font-semibold text-sm disabled:opacity-40">Export PNG</button><span className="text-xs text-mute">${msg}</span></div>
   ${spec&&spec.err?html`<div className="text-sm text-mute border border-line rounded-lg p-4">${spec.err}</div>`:html`<div className="grid lg:grid-cols-[540px_1fr] gap-4 items-start"><canvas ref=${cv} className="w-full max-w-[540px] h-auto rounded-lg border border-line"></canvas>
    ${cap&&html`<div className="grid gap-3"><div><div className="text-xs font-bold tracking-wider text-mute mb-1">INSTAGRAM CAPTION</div><textarea readOnly value=${cap.instagram} className="w-full h-56 bg-panel border border-line rounded-lg p-2 text-sm"></textarea></div><div><div className="text-xs font-bold tracking-wider text-mute mb-1">X POST (${cap.x.length} chars)</div><textarea readOnly value=${cap.x} className="w-full h-24 bg-panel border border-line rounded-lg p-2 text-sm"></textarea></div></div>`}</div>`}</div>`}

window.CBBQ_FEAT=Object.assign(window.CBBQ_FEAT||{},{Studio});
}
})();
