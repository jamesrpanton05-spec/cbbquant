/* CBBQuant feature module: studio. Loaded on demand; a failure here cannot break the rest of the site.
   Shared helpers come from the main app through window.CBBQ (live bindings). */
(function(){
if(!window.CBBQ)return;
with(window.CBBQ){
/* ---------- Content Studio (internal): branded graphics from verified CBBQuant data, exported as PNG ---------- */
const FMTS={portrait:[1080,1350,'Instagram post'],story:[1080,1920,'Instagram Story'],x:[1600,900,'X / Twitter']};
const imgCache={};const loadImg=src=>imgCache[src]||(imgCache[src]=new Promise(r=>{const i=new Image();i.onload=()=>r(i);i.onerror=()=>r(null);i.src=src}));
const isDark=t=>{try{const id=logoId(t);return !!(LOGOS&&LOGOS[id]&&LOGOS[id].dark)}catch(e){return false}};
const loadPhoto=async p=>p?((await loadImg(p))||(await loadImg(p.replace('photos/std/','photos/')))):null;
const logoImg=t=>{const id=logoId(t);return id?loadImg(logoSrc(id,256)):Promise.resolve(null)};
(function(){try{if(!document.getElementById('cbbq-display-font')){const l=document.createElement('link');l.id='cbbq-display-font';l.rel='stylesheet';l.href='https://fonts.googleapis.com/css2?family=Anton&display=swap';document.head.appendChild(l)}}catch(e){}})();
const DISP=px=>`${Math.round(px)}px Anton, Impact, 'Arial Narrow', sans-serif`;
const tcol=t=>(t&&(t.campus||t.color))||'#1e2733';
const shade=(hex,f)=>{const m=/^#?([0-9a-f]{6})$/i.exec(hex||'');if(!m)return hex;const n=parseInt(m[1],16);const ch=k=>Math.max(0,Math.min(255,Math.round(((n>>k)&255)*f)));return `rgb(${ch(16)},${ch(8)},${ch(0)})`};
function fitDisp(c,text,maxW,maxPx,minPx){let px=maxPx;c.font=DISP(px);while(c.measureText(text).width>maxW&&px>minPx){px-=2;c.font=DISP(px)}return px}
function wrapDisp(c,text,maxW,maxPx,minPx,maxLines){/* largest size at which the headline fits in maxLines */
  const words=text.split(' ');for(let px=maxPx;px>=minPx;px-=4){c.font=DISP(px);const lines=[];let cur='';for(const w of words){const t=cur?cur+' '+w:w;if(c.measureText(t).width<=maxW)cur=t;else{if(cur)lines.push(cur);cur=w}}if(cur)lines.push(cur);if(lines.length<=maxLines&&lines.every(l=>c.measureText(l).width<=maxW))return {px,lines}}
  c.font=DISP(minPx);return {px:minPx,lines:[text]}}
const logoTone=im=>{/* mean colour of the logo's opaque pixels, cached per image */
  if(im.__tone!==undefined)return im.__tone;try{const k=48,o=document.createElement('canvas');o.width=o.height=k;const q=o.getContext('2d');q.drawImage(im,0,0,k,k);const d=q.getImageData(0,0,k,k).data;let r=0,g=0,b=0,n=0;for(let i=0;i<d.length;i+=4)if(d[i+3]>160){r+=d[i];g+=d[i+1];b+=d[i+2];n++}im.__tone=n?[r/n,g/n,b/n]:null}catch(e){im.__tone=null}return im.__tone};
const hexRgb=h=>{const m=/^#?([0-9a-f]{6})$/i.exec(h||'');if(!m)return null;const n=parseInt(m[1],16);return [(n>>16)&255,(n>>8)&255,n&255]};
const silhouette=(im,iw,ih,col)=>{const o=document.createElement('canvas');o.width=Math.ceil(iw);o.height=Math.ceil(ih);const q=o.getContext('2d');q.drawImage(im,0,0,iw,ih);q.globalCompositeOperation='source-in';q.fillStyle=col;q.fillRect(0,0,o.width,o.height);return o};
const hiLogo=async t=>{const id=logoId(t);if(!id)return null;return (await loadImg(`assets/logos/${id}-hi.png`))||(await logoImg(t))};
const trimBox=im=>{/* visible (non-transparent) bounds of a logo, so every logo is sized and centred on its ink, not its padding */
  if(im.__bb)return im.__bb;let bb={sx:0,sy:0,sw:im.width,sh:im.height};try{const k=200,sc=k/Math.max(im.width,im.height),ow=Math.max(1,Math.round(im.width*sc)),oh=Math.max(1,Math.round(im.height*sc));const o=document.createElement('canvas');o.width=ow;o.height=oh;const q=o.getContext('2d');q.drawImage(im,0,0,ow,oh);const d=q.getImageData(0,0,ow,oh).data;let x0=ow,y0=oh,x1=-1,y1=-1;
    for(let yy=0;yy<oh;yy++)for(let xx=0;xx<ow;xx++)if(d[(yy*ow+xx)*4+3]>24){if(xx<x0)x0=xx;if(xx>x1)x1=xx;if(yy<y0)y0=yy;if(yy>y1)y1=yy}
    if(x1>=x0&&y1>=y0)bb={sx:x0/sc,sy:y0/sc,sw:(x1-x0+1)/sc,sh:(y1-y0+1)/sc}}catch(e){}return im.__bb=bb};
const lum=c=>{const f=v=>{v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4)};return .2126*f(c[0])+.7152*f(c[1])+.0722*f(c[2])};
const contrastRatio=(a,b)=>{const x=lum(a),y=lum(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05)};
let STUDIO_QA=null;
function gridQA(spec,M){/* pre-publish checks for the ranking grid; anything left in issues blocks scheduling */
  const q={checks:0,fixes:[],issues:[]};const bad=m=>q.issues.push(m);const N=spec.tiles.length;
  if(spec.expect&&N!==spec.expect)bad(`expected ${spec.expect} tiles, got ${N}`);
  spec.tiles.forEach((t,i)=>{q.checks++;if(t.rank!==i+1)bad(`tile ${i+1} shows rank ${t.rank}`)});
  const ids=spec.tiles.map(t=>t.team&&t.team.id);if(new Set(ids).size!==ids.length)bad('duplicate team in grid');
  for(const m of M){q.checks+=5;const nm=m.name||m.id;
    if(!m.loaded){bad(`${nm}: logo missing`);continue}
    m.fixes.forEach(f=>q.fixes.push(`${nm}: ${f}`));if(m.outlined)q.fixes.push(`${nm}: outline for contrast`);
    if(Math.abs(m.cx-(m.x+m.w/2))>.75)bad(`${nm}: off horizontal centre`);
    if(Math.abs(m.cy-m.cyN)>.75)bad(`${nm}: off vertical centre`);
    if(m.dx<m.x+m.w*.04||m.dx+m.iw>m.x+m.w*.96||m.dy+m.ih>m.y+m.h*.995||m.dy<m.y+m.h*.195)bad(`${nm}: logo outside safe area`);
    const lo=m.iw*m.ih/Math.min(m.w,m.h)**2,hi=m.iw*m.ih/(m.w*m.h);if(lo<.12)bad(`${nm}: logo too small (${(lo*100).toFixed(0)}%)`);if(hi>.6)bad(`${nm}: logo too large (${(hi*100).toFixed(0)}% of tile)`);
    if(!m.outlined&&m.contrast!=null&&m.contrast<1.12)bad(`${nm}: logo blends into tile`)}
  const ws=M.filter(m=>m.loaded).map(m=>m.w),hs=M.filter(m=>m.loaded).map(m=>m.h);if(ws.length&&(Math.max(...ws)-Math.min(...ws)>.5||Math.max(...hs)-Math.min(...hs)>.5))bad('tiles not uniform');
  q.ok=!q.issues.length;return q}
const TILE_ADJ={byu:{dy:-.045},uconn:{scale:1.15},kansas:{glow:true}};/* owner-approved per-logo touch-ups */
async function tileFit(c,t,x,y,w,h){/* power-ranking tile: bright team colour, logo trimmed to its ink, equal visual weight, one shared centre point */
  const base=tcol(t);const g=c.createLinearGradient(x,y,x+w*.35,y+h);g.addColorStop(0,shade(base,1.12));g.addColorStop(1,shade(base,.62));c.fillStyle=g;c.fillRect(x,y,w,h);
  const hl=c.createRadialGradient(x+w*.5,y+h*.6,0,x+w*.5,y+h*.6,w*.75);hl.addColorStop(0,'rgba(255,255,255,.10)');hl.addColorStop(1,'rgba(255,255,255,0)');c.fillStyle=hl;c.fillRect(x,y,w,h);
  const vg=c.createLinearGradient(x,y+h*.7,x,y+h);vg.addColorStop(0,'rgba(0,0,0,0)');vg.addColorStop(1,'rgba(0,0,0,.18)');c.fillStyle=vg;c.fillRect(x,y,w,h);
  const im=await hiLogo(t);
  if(!im){c.fillStyle='rgba(255,255,255,.9)';c.font=DISP(h*.42);c.textAlign='center';c.fillText((t.name||'').split(' ').map(q=>q[0]).join('').slice(0,3).toUpperCase(),x+w/2,y+h*.75);c.textAlign='left';return {id:logoId(t),name:t.name,loaded:false,x,y,w,h,fixes:[]}}
  const adj=TILE_ADJ[logoId(t)]||{};const bb=trimBox(im);const BW=w*.82,BH=h*.66,A=w*h*.40;let sc=Math.min(BW/bb.sw,BH/bb.sh,Math.sqrt(A/(bb.sw*bb.sh)))*(adj.scale||1);const fixes=[];
  const cyN=y+h*(.6+(adj.dy||0));{/* auto-revise: stay inside the tile (4% margin) and clear of the corner chips */
    const maxW=w*.9,maxH=Math.min(2*(cyN-(y+h*.2)),2*(y+h*.99-cyN));const k=Math.min(1,maxW/(bb.sw*sc),maxH/(bb.sh*sc));if(k<.999){sc*=k;fixes.push('shrunk to fit tile')}}
  const iw=bb.sw*sc,ih=bb.sh*sc,dx=x+w/2-iw/2,dy=cyN-ih/2;
  const tone=logoTone(im),bg=hexRgb(base);const cr=tone&&bg?contrastRatio(tone,bg):null;const clash=!!(tone&&bg&&(Math.hypot(tone[0]-bg[0],tone[1]-bg[1],tone[2]-bg[2])<120));
  const dk=(()=>{try{const id=logoId(t);return !!(LOGOS&&LOGOS[id]&&LOGOS[id].dark)}catch(e){return false}})();
  const crop=(col)=>{const o=document.createElement('canvas');o.width=Math.ceil(iw);o.height=Math.ceil(ih);const q=o.getContext('2d');q.drawImage(im,bb.sx,bb.sy,bb.sw,bb.sh,0,0,iw,ih);if(col){q.globalCompositeOperation='source-in';q.fillStyle=col;q.fillRect(0,0,o.width,o.height)}return o};
  c.save();c.beginPath();c.rect(x,y,w,h);c.clip();
  if(clash||dk){const sil=crop('#fff'),r=Math.max(3,3.5*(w/200));c.save();c.shadowColor='rgba(0,0,0,.4)';c.shadowBlur=10*(w/200);c.shadowOffsetY=3*(w/200);for(let k=0;k<16;k++){const an=k*Math.PI/8;c.drawImage(sil,dx+Math.cos(an)*r,dy+Math.sin(an)*r,iw,ih)}c.restore()}
  c.save();if(adj.glow){c.shadowColor='rgba(255,255,255,.55)';c.shadowBlur=14*(w/200)}else if(!clash&&!dk){c.shadowColor='rgba(0,0,0,.35)';c.shadowBlur=12*(w/200);c.shadowOffsetY=4*(w/200)}
  c.drawImage(im,bb.sx,bb.sy,bb.sw,bb.sh,dx,dy,iw,ih);c.restore();c.restore();
  return {id:logoId(t),name:t.name,loaded:true,x,y,w,h,dx,dy,iw,ih,cx:dx+iw/2,cy:dy+ih/2,cyN,contrast:cr,outlined:clash||dk,fixes}}
async function tileLogo(c,t,x,y,w,h,zoom){/* team-colour tile with the logo; low-contrast logos get a darker backdrop + white outline */
  const im=await logoImg(t);const tone=im?logoTone(im):null,bg=hexRgb(tcol(t));const clash=!!(tone&&bg&&Math.hypot(tone[0]-bg[0],tone[1]-bg[1],tone[2]-bg[2])<120);
  const g=c.createLinearGradient(x,y,x+w,y+h);g.addColorStop(0,shade(tcol(t),1.05));g.addColorStop(1,shade(tcol(t),.55));c.fillStyle=g;c.fillRect(x,y,w,h);if(im){const dk=(()=>{try{const id=logoId(t);return LOGOS&&LOGOS[id]&&LOGOS[id].dark}catch(e){return false}})();c.save();c.beginPath();c.rect(x,y,w,h);c.clip();const a=im.width/im.height;let iw,ih;if(zoom==='fit'){const bw=w*.8,bh=h*.6;iw=Math.min(bw,bh*a);ih=iw/a}else{const sz=h*(zoom||1.35);iw=a>=1?sz:sz*a;ih=a>=1?sz/a:sz}const cxp=zoom==='fit'?.5:.55,cyp=zoom==='fit'?.62:.58;if(dk){c.shadowColor='rgba(255,255,255,.95)';c.shadowBlur=18*(w/300)}c.globalAlpha=.95;if(clash&&!dk){const sil=silhouette(im,iw,ih,'#fff'),r=Math.max(3,4*(w/200));c.save();c.shadowColor='rgba(0,0,0,.45)';c.shadowBlur=8*(w/200);for(let k=0;k<16;k++){const an=k*Math.PI/8;c.drawImage(sil,x+w*cxp-iw/2+Math.cos(an)*r,y+h*cyp-ih/2+Math.sin(an)*r,iw,ih)}c.restore()}c.drawImage(im,x+w*cxp-iw/2,y+h*cyp-ih/2,iw,ih);if(dk)c.drawImage(im,x+w*cxp-iw/2,y+h*cyp-ih/2,iw,ih);c.restore()}
  else{c.fillStyle='rgba(255,255,255,.85)';c.font=DISP(h*.5);c.textAlign='center';c.fillText((t.name||'').split(' ').map(w=>w[0]).join('').slice(0,3).toUpperCase(),x+w/2,y+h*.68);c.textAlign='left'}}
let DRAW_SEQ=0;
async function drawStudio(target,spec,fmt){const seq=++DRAW_SEQ;STUDIO_QA=null;const cv=document.createElement('canvas');
  const [W,H]=FMTS[fmt];const SS=spec.kind==='grid'?2:1;cv.width=W*SS;cv.height=H*SS;const c=cv.getContext('2d');if(SS>1)c.scale(SS,SS);const S=Math.min(W,H)/1080;const F=(w,px,mono)=>`${w} ${Math.round(px*S)}px ${mono?"'JetBrains Mono',monospace":"Inter,system-ui,sans-serif"}`;
  try{await document.fonts.ready}catch(e){}
  c.fillStyle='#07090c';c.fillRect(0,0,W,H);const g=c.createRadialGradient(W*.85,H*.05,0,W*.85,H*.05,W*.9);g.addColorStop(0,'rgba(255,122,26,.16)');g.addColorStop(1,'rgba(255,122,26,0)');c.fillStyle=g;c.fillRect(0,0,W,H);
  c.fillStyle='#ff7a1a';c.fillRect(0,0,W,12*S);
  const pad=64*S;let y=pad+40*S;c.textBaseline='alphabetic';
  if(!spec.nobrand&&!['cover','finalcard','statline','scorebar','performers'].includes(spec.kind))c.fillStyle='#8b98a8',c.font=F(700,24),c.fillText('CBBQUANT · BEYOND THE BOX SCORE',pad,y);
  if(spec.kicker){c.fillStyle='#ff7a1a';c.font=F(800,26);const kw=c.measureText(spec.kicker).width;c.fillText(spec.kicker,W-pad-kw,y)}
  y+=74*S;c.fillStyle='#e6edf3';if(['grid','pairs','leaders','rankrows','statgrid'].includes(spec.kind)){try{await document.fonts.load(DISP(80))}catch(e){}const px=fitDisp(c,spec.title,W-2*pad,spec.nobrand?150*S:96*S,48*S);c.textAlign='center';c.fillText(spec.title,W/2,y+18*S);c.textAlign='left';y+=20*S}else{let ts=64;c.font=F(800,ts);while(c.measureText(spec.title).width>W-2*pad&&ts>34){ts-=2;c.font=F(800,ts)}c.fillText(spec.title,pad,y)}
  if(spec.sub){y+=46*S;c.fillStyle='#8b98a8';let sf=28;c.font=F(500,sf);while(c.measureText(spec.sub).width>W-2*pad&&sf>16){sf--;c.font=F(500,sf)}c.fillText(spec.sub,pad,y)}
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
    for(const [t,cx] of [[L,W*.27],[R,W*.73]]){const im=(t===L&&spec.photo?await loadPhoto(spec.photo):null)||await logoImg(t.team);if(im)c.drawImage(im,cx-ls/2,cy-ls/2,ls,ls);else{c.fillStyle=(t.team&&t.team.color)||'#1e2733';c.beginPath();c.arc(cx,cy,ls*.42,0,7);c.fill();c.fillStyle='#e6edf3';c.textAlign='center';c.font=F(800,ls/S*.3);c.fillText(t.name.split(' ').filter(w=>!/^\d/.test(w)).map(w=>w[0]).join('').slice(0,3).toUpperCase(),cx,cy+ls*.1);c.textAlign='left'}c.textAlign='center';c.fillStyle='#e6edf3';let fs=40;c.font=F(800,fs);while(c.measureText(t.name).width>W*.42&&fs>22){fs-=2;c.font=F(800,fs)}c.fillText(t.name,cx,cy+ls/2+52*S);
      c.fillStyle='#8b98a8';c.font=F(500,24);c.fillText(t.meta||'',cx,cy+ls/2+88*S);c.fillStyle='#ff7a1a';c.font=F(800,96,1);c.fillText(t.score??'',cx,cy+ls/2+190*S)}
    c.fillStyle='#8b98a8';c.font=F(800,40);c.textAlign='center';c.fillText(spec.mid||'VS',W/2,cy+14*S);
    const by=cy+ls/2+250*S;if(spec.wp!=null&&by<bottom-60*S){const bw=W-2*pad;c.fillStyle='#1e2733';c.fillRect(pad,by,bw,22*S);c.fillStyle='#ff7a1a';c.fillRect(pad,by,bw*spec.wp,22*S);
      c.font=F(700,26,1);c.textAlign='left';c.fillStyle='#e6edf3';c.fillText(`${Math.round(spec.wp*100)}%`,pad,by+62*S);c.textAlign='right';c.fillText(`${Math.round((1-spec.wp)*100)}%`,W-pad,by+62*S);c.textAlign='center';c.fillStyle='#8b98a8';c.font=F(600,22);c.fillText('WIN PROBABILITY',W/2,by+62*S)}
    if(spec.lines){c.textAlign='center';c.fillStyle='#e6edf3';c.font=F(600,28);spec.lines.forEach((l,i)=>c.fillText(l,W/2,Math.min(bottom-10*S,by+120*S+i*42*S)))}c.textAlign='left'}
  if(spec.kind==='scatter'){ /* logos at true coordinates, axes, quadrant notes, collision-aware labels */
    const P=spec.points;const L=pad+100*S,R=W-pad-10*S,T=top+10*S,B=bottom-(spec.explain?140:70)*S;
    const xs=P.map(p=>p.x),ys=P.map(p=>p.y);const pad_=(a,b)=>{const d=(b-a)||1;return [a-d*.08,b+d*.08]};
    let [x0,x1]=pad_(Math.min(...xs),Math.max(...xs)),[y0,y1]=pad_(Math.min(...ys),Math.max(...ys));if(spec.invY)[y0,y1]=[y1,y0];if(spec.invX)[x0,x1]=[x1,x0];
    const X=v=>L+(v-x0)/(x1-x0)*(R-L),Y=v=>B-(v-y0)/(y1-y0)*(B-T);
    const tk=(a,b)=>{const lo=Math.min(a,b),hi=Math.max(a,b),st=[1,2,2.5,5,10,20,25,50].map(m=>m*Math.pow(10,Math.floor(Math.log10((hi-lo)/5)))).find(v=>(hi-lo)/v<=7)||1;const o=[];for(let v=Math.ceil(lo/st)*st;v<=hi;v+=st)o.push(+v.toFixed(6));return o};
    c.strokeStyle='#1e2733';c.lineWidth=1*S;c.font=F(600,20,1);c.fillStyle='#8b98a8';
    for(const v of tk(x0,x1)){c.beginPath();c.moveTo(X(v),T);c.lineTo(X(v),B);c.stroke();c.textAlign='center';c.fillText(spec.fmtX?spec.fmtX(v):v,X(v),B+30*S)}
    for(const v of tk(y0,y1)){c.beginPath();c.moveTo(L,Y(v));c.lineTo(R,Y(v));c.stroke();c.textAlign='right';c.fillText(spec.fmtY?spec.fmtY(v):v,L-10*S,Y(v)+7*S)}
    if(spec.refX!=null){c.strokeStyle='#3a4656';c.setLineDash([6*S,6*S]);c.beginPath();c.moveTo(X(spec.refX),T);c.lineTo(X(spec.refX),B);c.stroke();c.setLineDash([])}
    if(spec.refY!=null){c.strokeStyle='#3a4656';c.setLineDash([6*S,6*S]);c.beginPath();c.moveTo(L,Y(spec.refY));c.lineTo(R,Y(spec.refY));c.stroke();c.setLineDash([])}
    if(spec.diag){c.strokeStyle='#3a4656';c.setLineDash([6*S,6*S]);c.beginPath();const a=Math.max(Math.min(x0,x1),Math.min(y0,y1)),b=Math.min(Math.max(x0,x1),Math.max(y0,y1));c.moveTo(X(a),Y(a));c.lineTo(X(b),Y(b));c.stroke();c.setLineDash([])}
    c.fillStyle='#e6edf3';c.font=F(700,22);c.textAlign='center';c.fillText(spec.xLabel,(L+R)/2,B+64*S);c.save();c.translate(pad+12*S,(T+B)/2);c.rotate(-Math.PI/2);c.fillText(spec.yLabel,0,0);c.restore();
    (spec.quads||[]).forEach(([t,qx,qy,col])=>{c.fillStyle=col||'#ff7a1a';c.font=F(800,22);c.textAlign=qx<.5?'left':'right';c.fillText(t,qx<.5?L+14*S:R-14*S,qy<.5?T+30*S:B-16*S)});
    /* marker size from local crowding */
    const px=P.map(p=>[X(p.x),Y(p.y)]);const base=(spec.big||34)*S;
    const sz=px.map(([x,y],i)=>{let nn=1e9;px.forEach(([a,b],j)=>{if(j!==i){const d=Math.hypot(x-a,y-b);if(d<nn)nn=d}});return Math.max(22*S,Math.min(base*(P[i].hi?1.35:1),nn*1.2))});
    const order=P.map((p,i)=>i).sort((a,b)=>(P[a].hi?1:0)-(P[b].hi?1:0)||sz[a]-sz[b]);
    for(const i of order){const p=P[i],[x,y]=px[i],r=sz[i]/2;const im=p.team?await logoImg(p.team):null;
      if(p.hi){c.fillStyle='rgba(255,122,26,.25)';c.beginPath();c.arc(x,y,r+8*S,0,7);c.fill()}
      if(im&&!p.dot){const me=(()=>{try{const id=logoId(p.team);return (LOGOS&&LOGOS[id])||{}}catch(e){return {}}})(),dk=!!me.dark,A=me.aspect||1;
        /* wide wordmarks sit in a square file: enlarge so the mark itself reads, on a pill-shaped backing */
        const room=px.reduce((m,[a,b],j)=>j!==i&&Math.abs(b-y)<r*1.6?Math.min(m,Math.abs(a-x)-sz[j]/2):m,1e9),k=A>1.25?Math.max(1,Math.min(2.3,A*.62,(room*2-r*.5)/(r*2))):1,d=r*2*k,cw=A>=1?d*.96:d*.96*A,ch=A>=1?d*.96/A:d*.96;
        c.fillStyle=dk?'rgba(230,237,243,.95)':'rgba(7,9,12,.9)';c.strokeStyle=dk?'rgba(255,255,255,.9)':'rgba(139,152,168,.45)';c.lineWidth=1.5*S;
        if(k>1){const bw=cw+r*.5,bh=Math.max(ch+r*.4,r*1.1),rr=bh/2;c.beginPath();c.roundRect(x-bw/2,y-bh/2,bw,bh,rr);c.fill();c.stroke()}
        else{c.beginPath();c.arc(x,y,r+3*S,0,7);c.fill();c.stroke()}
        const a=im.width/im.height;const w2=a>=1?d:d*a,h2=a>=1?d/a:d;c.drawImage(im,x-w2/2,y-h2/2,w2,h2)}
      else{c.fillStyle=p.color||'#ff7a1a';c.beginPath();c.arc(x,y,Math.max(7*S,r*.45),0,7);c.fill()}}
    const boxes=[];const hit=b=>boxes.some(o=>b.x<o.x+o.w&&b.x+b.w>o.x&&b.y<o.y+o.h&&b.y+b.h>o.y);px.forEach(([x,y],i)=>boxes.push({x:x-sz[i]/2,y:y-sz[i]/2,w:sz[i],h:sz[i]}));
    c.font=F(700,19);for(const i of P.map((p,i)=>i).filter(i=>P[i].label).sort((a,b)=>(P[b].hi?1:0)-(P[a].hi?1:0))){const [x,y]=px[i],r=sz[i]/2,t=P[i].label,tw=c.measureText(t).width,th=22*S;
      for(const [bx,by] of [[x+r+6*S,y-th/2],[x-r-6*S-tw,y-th/2],[x-tw/2,y-r-th-2*S],[x-tw/2,y+r+2*S]]){const b={x:bx,y:by,w:tw,h:th};if(bx>L&&bx+tw<R&&by>T&&by+th<B&&!hit(b)){boxes.push(b);c.textAlign='left';c.lineWidth=5*S;c.strokeStyle='#07090c';c.strokeText(t,bx,by+th-5*S);c.fillStyle=P[i].hi?'#ff7a1a':'#e6edf3';c.fillText(t,bx,by+th-5*S);break}}}
    c.textAlign='left'}
  if(spec.kind==='line'){
    const Ls=spec.series;const L=pad+60*S,R=W-pad-10*S,T=top+10*S,B=bottom-(spec.explain?70:40)*S;const all=Ls.flatMap(s=>s.pts);
    const n=Math.max(...Ls.map(s=>s.pts.length));const ys=all.map(p=>p[1]).filter(v=>v!=null);let y0=Math.min(...ys),y1=Math.max(...ys);const d=(y1-y0)||1;y0-=d*.1;y1+=d*.1;if(spec.invY)[y0,y1]=[y1,y0];
    const X=i=>L+(n<=1?.5:i/(n-1))*(R-L),Y=v=>B-(v-y0)/(y1-y0)*(B-T);
    c.strokeStyle='#1e2733';c.lineWidth=1*S;for(let k=0;k<=4;k++){const v=y0+(y1-y0)*k/4;c.beginPath();c.moveTo(L,Y(v));c.lineTo(R,Y(v));c.stroke();c.fillStyle='#8b98a8';c.font=F(600,19,1);c.textAlign='right';c.fillText((spec.fmtY||(x=>x.toFixed(1)))(v),L-10*S,Y(v)+7*S)}
    const lab=spec.xLabels||[];c.textAlign='center';lab.forEach((t,i)=>{if(i%Math.ceil(lab.length/6)===0||i===lab.length-1){c.fillStyle='#8b98a8';c.font=F(600,18);c.fillText(t,X(i),B+28*S)}});
    for(const sr of Ls){c.strokeStyle=sr.color;c.lineWidth=(sr.w||4)*S;c.setLineDash(sr.dash?[10*S,8*S]:[]);c.beginPath();let st=false;sr.pts.forEach(([i,v])=>{if(v==null)return;st?c.lineTo(X(i),Y(v)):c.moveTo(X(i),Y(v));st=true});c.stroke();c.setLineDash([]);
      if(sr.dots)sr.pts.forEach(([i,v])=>{if(v==null)return;c.fillStyle=sr.color;c.beginPath();c.arc(X(i),Y(v),5*S,0,7);c.fill()})}
    c.textAlign='left';let lx=L;Ls.forEach(sr=>{c.fillStyle=sr.color;c.fillRect(lx,T-28*S,26*S,6*S);c.fillStyle='#e6edf3';c.font=F(700,20);c.fillText(sr.name,lx+34*S,T-20*S);lx+=c.measureText(sr.name).width+80*S});
    if(spec.yLabel){c.save();c.translate(pad+14*S,(T+B)/2);c.rotate(-Math.PI/2);c.textAlign='center';c.fillStyle='#e6edf3';c.font=F(700,22);c.fillText(spec.yLabel,0,0);c.restore()}c.textAlign='left'}
  if(spec.kind==='bars'){
    const rows=spec.bars;const L=pad+300*S,R=W-pad-80*S,T=top+10*S,B=bottom-(spec.explain?60:30)*S;const rh=Math.min(70*S,(B-T)/rows.length);
    rows.forEach(([lab,v,txt],i)=>{const y=T+i*rh;c.fillStyle='#e6edf3';c.font=F(600,24);c.textAlign='left';c.fillText(lab,pad,y+rh*.62);c.fillStyle='#1e2733';c.fillRect(L,y+rh*.3,R-L,rh*.4);
      c.fillStyle=v>=80?'#2fd27a':v>=40?'#ff7a1a':'#5b6675';c.fillRect(L,y+rh*.3,(R-L)*Math.max(.01,v/100),rh*.4);c.fillStyle='#e6edf3';c.font=F(800,24,1);c.textAlign='right';c.fillText(txt??Math.round(v),W-pad,y+rh*.62)});c.textAlign='left'}
  if(spec.explain){c.fillStyle='#8b98a8';let fe=21;c.font=F(500,fe);while(c.measureText(spec.explain).width>W-2*pad&&fe>14){fe--;c.font=F(500,fe)}c.fillText(spec.explain,pad,H-pad-50*S)}
  if(spec.kind==='scorebar'){ /* full-bleed photo with a scoreboard bar: logo | score  FINAL  score | logo, rank tabs */
    const full=await loadImg(spec.full);c.fillStyle='#07090c';c.fillRect(0,0,W,H);if(full){const s0=Math.max(W/full.width,H/full.height);const dw=full.width*s0,dh=full.height*s0;c.drawImage(full,(W-dw)/2,(H-dh)*.2,dw,dh)}
    const bh=H*(W>H?.26:.19),by=H-bh-48*S,bx=24*S,bw=W-48*S,mid=bw*.1,half=(bw-mid)/2;const vg=c.createLinearGradient(0,by-H*.2,0,H);vg.addColorStop(0,'rgba(7,9,12,0)');vg.addColorStop(.5,'rgba(7,9,12,.7)');vg.addColorStop(1,'rgba(7,9,12,.95)');c.fillStyle=vg;c.fillRect(0,by-H*.2,W,H);
    const side=async(t,x,logoLeft)=>{c.fillStyle='#0b0e12';c.strokeStyle='rgba(255,255,255,.85)';c.lineWidth=3*S;c.fillRect(x,by,half,bh);c.strokeRect(x,by,half,bh);const lx=logoLeft?x:x+half-bh;
      c.fillStyle=isDark(t.team)?'#e6edf3':shade(tcol(t.team),.95);c.fillRect(lx,by,bh,bh);const lg=await logoImg(t.team);if(lg){const z=bh*.82,a=lg.width/lg.height;c.drawImage(lg,lx+bh/2-(a>=1?z:z*a)/2,by+bh/2-(a>=1?z/a:z)/2,a>=1?z:z*a,a>=1?z/a:z)}
      c.fillStyle='#fff';c.textAlign='center';c.font=DISP(bh*.78);c.fillText(String(t.score),logoLeft?x+bh+(half-bh)/2:x+(half-bh)/2,by+bh*.84);
      if(t.rank){c.font=DISP(bh*.26);const tw=c.measureText(t.rank).width+18*S;const tx=logoLeft?x:x+half-tw;c.fillStyle='#0b0e12';c.fillRect(tx,by-bh*.32,tw,bh*.32);c.strokeRect(tx,by-bh*.32,tw,bh*.32);c.fillStyle='#fff';c.fillText(t.rank,tx+tw/2,by-bh*.06)}};
    await side(spec.left,bx,true);await side(spec.right,bx+half+mid,false);
    c.save();c.translate(bx+half+mid/2,by+bh/2);c.rotate(-Math.PI/2);c.fillStyle='#fff';c.textAlign='center';c.font=DISP(mid*.62);c.fillText(spec.note||'FINAL',0,mid*.22);c.restore();c.textAlign='left'}
  if(spec.kind==='performers'){ /* stacked stat lines on the left, player on the right, one panel per player */
    const N=spec.rows.length,ph_=H/N;
    for(let i=0;i<N;i++){const r=spec.rows[i],y=i*ph_;c.save();c.beginPath();c.rect(0,y,W,ph_-(i<N-1?6*S:0));c.clip();c.fillStyle='#0d1015';c.fillRect(0,y,W,ph_);
      const full=r.full?await loadImg(r.full):null;const cut=!full&&r.photo?await loadPhoto(r.photo):null;
      if(full){const tw=W*.62,s0=Math.max(tw/full.width,ph_/(full.height*.6));const dw=full.width*s0,dh=full.height*s0;c.drawImage(full,W-dw+dw*.08,y-dh*.04,dw,dh);const g=c.createLinearGradient(W*.25,0,W*.6,0);g.addColorStop(0,'#0d1015');g.addColorStop(1,'rgba(13,16,21,0)');c.fillStyle=g;c.fillRect(0,y,W*.6,ph_)}
      else if(cut){const sh=cut.height*.45,sw=Math.min(cut.width,sh*1.05),ah=ph_*1.05,aw=ah*sw/sh;c.drawImage(cut,(cut.width-sw)/2,0,sw,sh,W-aw-10*S,y+ph_-ah,aw,ah)}
      else{const lg=await logoImg(r.team);if(lg){c.globalAlpha=.35;const z=ph_*1.1,a=lg.width/lg.height;c.drawImage(lg,W-z*1.05,y+ph_/2-(a>=1?z/a:z)/2,a>=1?z:z*a,a>=1?z/a:z);c.globalAlpha=1}}
      c.restore();const lines=r.lines,lw=W*.52,lx=W*.27;let px=ph_/(lines.length+1.1);c.font=F(900,px/S);while(Math.max(...lines.map(l=>c.measureText(l).width))>lw&&px>20*S){px-=2*S;c.font=F(900,px/S)}
      c.fillStyle='#fff';c.textAlign='center';lines.forEach((l,k)=>c.fillText(l,lx,y+ph_*.12+px*(k+1)*.98));c.font=F(900,Math.max(16,px/S*.34));c.fillText(r.name.toUpperCase(),lx,y+ph_*.12+px*lines.length*.98+px*.52)}
    c.textAlign='left'}
  if(spec.kind==='cover'){ /* full-bleed photo with its real background, giant condensed headline or numbers stacked on top */
    try{await document.fonts.load(DISP(80))}catch(e){}
    c.fillStyle='#07090c';c.fillRect(0,0,W,H);const ph=await loadPhoto(spec.photo);const top0=H*(spec.numbers?.34:.4);
    if(ph){/* cover-fit the photo into the lower area, anchored near the face (upper third of the image) */
      const y0=top0*.78,bw=W,bh=H-y0;const s0=Math.max(bw/ph.width,bh/ph.height);const dw=ph.width*s0,dh=ph.height*s0;c.drawImage(ph,(W-dw)/2,y0-(dh-bh)*.08,dw,dh)}
    const g=c.createLinearGradient(0,0,0,top0*1.02);g.addColorStop(0,'#07090c');g.addColorStop(.7,'rgba(7,9,12,.96)');g.addColorStop(1,'rgba(7,9,12,0)');c.fillStyle=g;c.fillRect(0,0,W,top0*1.02);
    const vb=c.createLinearGradient(0,H*.82,0,H);vb.addColorStop(0,'rgba(7,9,12,0)');vb.addColorStop(1,'rgba(7,9,12,.85)');c.fillStyle=vb;c.fillRect(0,H*.82,W,H*.18);
    c.fillStyle='#f4f6f8';c.textAlign='center';
    if(spec.numbers){c.font=F(800,26);c.fillText(spec.over,W/2,58*S);const st=spec.numbers,cw=(W-60*S)/st.length;const px=Math.min(...st.map(([v])=>fitDisp(c,v,cw-26*S,(W>H?210:300)*S,80*S)));
      st.forEach(([v,l],i)=>{const cx=30*S+cw*i+cw/2;c.font=DISP(px);c.fillText(v,cx,72*S+px*.9);c.font=F(800,34);c.fillText(l,cx,72*S+px*.9+52*S)})}
    else{const hl=wrapDisp(c,spec.headline.toUpperCase(),W-90*S,(W>H?230:300)*S,90*S,2);c.font=DISP(hl.px);hl.lines.forEach((l,i)=>c.fillText(l,W/2,40*S+hl.px*.9+i*hl.px*.97))}
    if(spec.facts){c.font=F(800,30);c.fillStyle='#fff';c.fillText(spec.facts[0],W/2,H-pad-96*S);if(spec.facts[1]){c.font=F(600,22);c.fillStyle='rgba(255,255,255,.85)';c.fillText(spec.facts[1],W/2,H-pad-60*S)}}
    c.textAlign='left'}
  if(spec.kind==='finalcard'){ /* photo or team art on top; logo squares, huge score, FINAL, ranks */
    const Wt=spec.win,Lt=spec.lose;const panelH=H*(W>H?.42:.3),py=H-panelH-70*S;
    const ph=spec.photo?await loadPhoto(spec.photo):null;
    if(ph){const tall=ph.height>ph.width*1.25;const sh=tall?ph.height*.62:ph.height,sw=ph.width;const ah=py-20*S+40*S,aw=ah*sw/sh;c.drawImage(ph,0,0,sw,sh,W/2-aw/2,20*S,aw,ah)}
    else{const g=c.createRadialGradient(W/2,py*.5,0,W/2,py*.5,W*.8);g.addColorStop(0,shade(tcol(Wt.team),.9));g.addColorStop(1,'#07090c');c.fillStyle=g;c.fillRect(0,12*S,W,py);const lg=await logoImg(Wt.team);if(lg){const sz=Math.min(W*.55,py*.62),a=lg.width/lg.height;c.drawImage(lg,W/2-(a>=1?sz:sz*a)/2,py*.18,a>=1?sz:sz*a,a>=1?sz/a:sz)}}
    c.fillStyle='#07090c';c.beginPath();c.roundRect?c.roundRect(pad*.5,py,W-pad,panelH,14*S):c.rect(pad*.5,py,W-pad,panelH);c.fill();
    const sq=panelH*.74,sy=py+panelH*.08;for(const [t,x] of [[spec.left,pad*.5+panelH*.08],[spec.right,W-pad*.5-panelH*.08-sq]]){c.fillStyle=isDark(t.team)?'#e6edf3':shade(tcol(t.team),.95);c.fillRect(x,sy,sq,sq);const lg=await logoImg(t.team);if(lg){const z=sq*.8,a=lg.width/lg.height;c.drawImage(lg,x+sq/2-(a>=1?z:z*a)/2,sy+sq/2-(a>=1?z/a:z)/2,a>=1?z:z*a,a>=1?z/a:z)}
      c.fillStyle='#e6edf3';c.font=F(800,24);c.textAlign='center';c.fillText(t.label,x+sq/2,sy+sq+34*S)}
    c.fillStyle='#f4f6f8';c.textAlign='center';const sc=`${spec.left.score}-${spec.right.score}`;const px=fitDisp(c,sc,W-pad-2*sq-80*S,panelH*.62,60*S);c.fillText(sc,W/2,py+panelH*.6);c.font=DISP(panelH*.17);c.fillText(spec.note||'FINAL',W/2,py+panelH*.86);c.textAlign='left'}
  if(spec.kind==='statline'){ /* big numbers with inline labels on the team colour, name below */
    const t=spec.team,col=tcol(t);const ph=spec.photo?await loadPhoto(spec.photo):null;
    const full=spec.full?await loadImg(spec.full):null;if(full){const s0=Math.max(W/full.width,H/full.height);const dw=full.width*s0,dh=full.height*s0;c.drawImage(full,(W-dw)/2,0,dw,dh)}else if(ph){const ah=H*.8,aw=ah*ph.width/ph.height;c.drawImage(ph,W/2-aw/2,40*S,aw,ah)}else{const lg=await logoImg(t);if(lg){c.globalAlpha=.3;const sz=W*.8,a=lg.width/lg.height;c.drawImage(lg,W/2-(a>=1?sz:sz*a)/2,H*.12,a>=1?sz:sz*a,a>=1?sz/a:sz);c.globalAlpha=1}}
    const g=c.createLinearGradient(0,H*.5,0,H);g.addColorStop(0,'rgba(0,0,0,0)');g.addColorStop(.55,shade(col,.85));g.addColorStop(1,shade(col,.75));c.fillStyle=g;c.fillRect(0,H*.5,W,H*.5);
    /* lay out "31 PTS  4 REB  5 AST" at the largest size that fits */
    const items=spec.stats;let px=(W>H?220:260)*S;const meas=()=>{let w=0;for(const [v,l] of items){c.font=DISP(px);w+=c.measureText(v).width;c.font=DISP(px*.42);w+=c.measureText(l).width+px*.12+px*.22}return w-px*.22};
    while(meas()>W-2*pad&&px>60*S)px-=4*S;let x=(W-meas())/2;const base=H-pad-(spec.note?120:90)*S;
    for(const [v,l] of items){c.fillStyle='#fff';c.font=DISP(px);c.fillText(v,x,base);x+=c.measureText(v).width+px*.06;c.font=DISP(px*.42);c.fillText(l,x,base);x+=c.measureText(l).width+px*.28}
    c.textAlign='center';c.font=F(800,30);c.fillStyle='#fff';c.fillText(spec.name.toUpperCase(),W/2,base+50*S);if(spec.note){c.font=F(700,22);c.fillStyle='rgba(255,255,255,.85)';c.fillText(spec.note.toUpperCase(),W/2,base+84*S)}c.textAlign='left'}
  if(spec.kind==='leaders'){ /* daily leaders: team-colour bars, logo, big condensed name, stat line, authorized photo */
    const N=spec.rows.length,y0=top-6*S,rh=(bottom-y0+10*S)/N;
    for(let i=0;i<N;i++){const r=spec.rows[i],x=pad*.5,y=y0+i*rh,w=W-pad,h=rh-10*S;const col=tcol(r.team);
      const g=c.createLinearGradient(x,y,x+w,y);g.addColorStop(0,shade(col,.95));g.addColorStop(1,shade(col,.45));c.fillStyle=g;c.beginPath();c.roundRect?c.roundRect(x,y,w,h,10*S):c.rect(x,y,w,h);c.fill();
      c.save();c.beginPath();c.rect(x,y,w,h);c.clip();const lg=await logoImg(r.team);
      if(lg){c.globalAlpha=.12;const sz=h*1.6;c.drawImage(lg,x+w*.62,y-h*.3,sz,sz);c.globalAlpha=1;const ls=h*.78;const a=lg.width/lg.height;if(isDark(r.team)){c.shadowColor='rgba(255,255,255,.95)';c.shadowBlur=14*S}c.drawImage(lg,x+14*S,y+h/2-(a>=1?ls/a:ls)/2,a>=1?ls:ls*a,a>=1?ls/a:ls);c.shadowBlur=0}
      const ph=r.photo?await loadPhoto(r.photo):null;if(ph){const tall=ph.height>ph.width*1.25;const sh=tall?ph.height*.42:ph.height,sw=tall?Math.min(ph.width,sh*1.1):ph.width,sx=(ph.width-sw)/2;const ah=h*1.02,aw=ah*sw/sh;c.drawImage(ph,sx,0,sw,sh,x+w-aw-14*S,y+h-ah,aw,ah)}c.restore();
      const tx=x+h*.95+24*S,maxw=w-(tx-x)-(ph?h*.9:30*S);const parts=r.name.split(' ');const first=parts.length>1?parts.slice(0,-1).join(' '):'';const last=parts[parts.length-1];
      c.fillStyle='#fff';c.font=DISP(h*.22);c.fillText(first.toUpperCase(),tx,y+h*.3);const lp=fitDisp(c,last.toUpperCase(),maxw,h*.48,h*.2);c.fillText(last.toUpperCase(),tx,y+h*.3+lp*.98);
      c.font=DISP(h*.15);c.fillStyle='rgba(255,255,255,.92)';c.fillText(r.line,tx,y+h*.93)}}
  if(spec.kind==='rankrows'){ /* two-column ranking rows on team colour */
    const N=spec.rows.length,cols=W>H?3:2,per=Math.ceil(N/cols),cw=(W-pad)/cols,rh=(bottom-top+10*S)/per;
    for(let i=0;i<N;i++){const r=spec.rows[i],x=pad*.5+Math.floor(i/per)*cw,y=top-8*S+(i%per)*rh,w=cw-8*S,h=rh-6*S;const col=tcol(r.team);
      const g=c.createLinearGradient(x,y,x+w,y);g.addColorStop(0,shade(col,.55));g.addColorStop(.6,shade(col,.85));g.addColorStop(1,shade(col,.5));c.fillStyle=g;c.fillRect(x,y,w,h);
      const lg=await logoImg(r.team);if(lg){c.save();c.beginPath();c.rect(x,y,w,h);c.clip();if(isDark(r.team)){c.shadowColor='rgba(255,255,255,.95)';c.shadowBlur=12*S}const sz=h*1.15,a=lg.width/lg.height;c.drawImage(lg,x+w*.66-(a>=1?sz:sz*a)/2,y+h/2-(a>=1?sz/a:sz)/2,a>=1?sz:sz*a,a>=1?sz/a:sz);c.restore()}
      c.fillStyle='#fff';c.font=DISP(h*.52);c.textAlign='left';const lab=`${r.rank}. ${r.label}`;fitDisp(c,lab,w*.52,h*.52,h*.3);c.fillText(lab,x+10*S,y+h*.7);c.font=DISP(h*.5);c.textAlign='right';c.fillText(r.value,x+w-10*S,y+h*.7);c.textAlign='left'}}
  if(spec.kind==='statgrid'){ /* logo tiles with the value on a team-colour strip */
    const N=spec.tiles.length,cols=W>H?8:5,rowsN=Math.ceil(N/cols),gx=pad*.4,cw=(W-2*gx)/cols,ch=(bottom-top-(spec.explain?44:-16)*S)/rowsN;
    for(let i=0;i<N;i++){const t=spec.tiles[i],x=gx+(i%cols)*cw+4*S,y=top-8*S+Math.floor(i/cols)*ch+4*S,w=cw-8*S,h=ch-8*S;const col=tcol(t.team);
      const g=c.createLinearGradient(x,y,x+w,y+h);g.addColorStop(0,shade(col,.8));g.addColorStop(1,shade(col,.3));c.fillStyle=g;c.beginPath();c.roundRect?c.roundRect(x,y,w,h,10*S):c.rect(x,y,w,h);c.fill();
      const lg=await logoImg(t.team);if(lg){if(isDark(t.team)){c.shadowColor='rgba(255,255,255,.95)';c.shadowBlur=14*S}const sz=Math.min(w,h*.78)*.78,a=lg.width/lg.height;c.drawImage(lg,x+w/2-(a>=1?sz:sz*a)/2,y+h*.4-(a>=1?sz/a:sz)/2,a>=1?sz:sz*a,a>=1?sz/a:sz)}
      c.shadowBlur=0;c.fillStyle=shade(col,.55);c.fillRect(x,y+h*.8,w,h*.2);c.fillStyle='#fff';c.font=DISP(h*.17);c.textAlign='center';c.fillText(t.value,x+w/2,y+h*.96);if(t.rank){c.font=F(800,18);c.textAlign='left';c.fillText(t.rank,x+8*S,y+22*S)}c.textAlign='left'}}
  if(spec.kind==='matchup'){ /* upset-watch matchup chart: field faded, two teams highlighted with stat callouts */
    const P=spec.points;const L=pad+70*S,R=W-pad-10*S,T=top+20*S,B=bottom-(spec.explain?118:70)*S;
    const xs=P.map(p=>p.x),ys=P.map(p=>p.y);const pd=(a,b)=>{const d=(b-a)||1;return [a-d*.08,b+d*.08]};let [x0,x1]=pd(Math.min(...xs),Math.max(...xs)),[y0,y1]=pd(Math.min(...ys),Math.max(...ys));
    const X=v=>L+(v-x0)/(x1-x0)*(R-L),Y=v=>B-(v-y0)/(y1-y0)*(B-T);c.strokeStyle='#1e2733';c.lineWidth=1*S;c.font=F(600,18,1);c.fillStyle='#8b98a8';
    const step=v=>[1,2,2.5,5,10].map(m=>m*Math.pow(10,Math.floor(Math.log10(v/5)))).find(z=>v/z<=7);const sx=step(x1-x0),sy=step(y1-y0);
    for(let v=Math.ceil(x0/sx)*sx;v<=x1;v+=sx){c.beginPath();c.moveTo(X(v),T);c.lineTo(X(v),B);c.stroke();c.textAlign='center';c.fillText(spec.fmt(v),X(v),B+26*S)}
    for(let v=Math.ceil(y0/sy)*sy;v<=y1;v+=sy){c.beginPath();c.moveTo(L,Y(v));c.lineTo(R,Y(v));c.stroke();c.textAlign='right';c.fillText(spec.fmt(v),L-8*S,Y(v)+6*S)}
    c.strokeStyle='#5b6675';c.setLineDash([6*S,6*S]);c.beginPath();c.moveTo(X(spec.avgX),T);c.lineTo(X(spec.avgX),B);c.moveTo(L,Y(spec.avgY));c.lineTo(R,Y(spec.avgY));c.stroke();c.setLineDash([]);
    c.fillStyle='#8b98a8';c.font=F(600,17);c.textAlign='left';c.fillText('D-I avg',X(spec.avgX)+6*S,B-8*S);c.fillText('D-I avg',L+8*S,Y(spec.avgY)-8*S);
    c.fillStyle='#e6edf3';c.font=F(700,21);c.textAlign='center';c.fillText(spec.xLabel,(L+R)/2,B+58*S);c.save();c.translate(pad+12*S,(T+B)/2);c.rotate(-Math.PI/2);c.fillText(spec.yLabel,0,0);c.restore();
    spec.quads.forEach(([t,qx,qy,hot])=>{c.font=F(700,19);const tw=c.measureText(t).width+24*S;const bx=qx<.5?L+10*S:R-tw-10*S,by=qy<.5?T+8*S:B-44*S;c.strokeStyle=hot?'#ff7a1a':'#e6edf3';c.lineWidth=2*S;c.fillStyle='rgba(7,9,12,.8)';c.beginPath();c.roundRect?c.roundRect(bx,by,tw,36*S,18*S):c.rect(bx,by,tw,36*S);c.fill();c.stroke();c.fillStyle=hot?'#ff7a1a':'#e6edf3';c.textAlign='left';c.fillText(t,bx+12*S,by+25*S)});
    for(const p of P){if(p.hi)continue;const im=await logoImg(p.team);if(im){c.globalAlpha=.28;const sz=30*S,a=im.width/im.height;c.drawImage(im,X(p.x)-(a>=1?sz:sz*a)/2,Y(p.y)-(a>=1?sz/a:sz)/2,a>=1?sz:sz*a,a>=1?sz/a:sz);c.globalAlpha=1}}
    const H2=P.filter(p=>p.hi);if(H2.length===2){c.strokeStyle='rgba(230,237,243,.7)';c.setLineDash([3*S,7*S]);c.lineWidth=3*S;c.beginPath();c.moveTo(X(H2[0].x),Y(H2[0].y));c.lineTo(X(H2[1].x),Y(H2[1].y));c.stroke();c.setLineDash([])}
    for(const p of H2){const x=X(p.x),y=Y(p.y),r=48*S;c.fillStyle=isDark(p.team)?'#e6edf3':'#0d1117';c.strokeStyle=p.dog?'#ff7a1a':'#e6edf3';c.lineWidth=4*S;c.beginPath();c.arc(x,y,r,0,7);c.fill();c.stroke();const im=await logoImg(p.team);if(im){const sz=r*1.35,a=im.width/im.height;c.drawImage(im,x-(a>=1?sz:sz*a)/2,y-(a>=1?sz/a:sz)/2,a>=1?sz:sz*a,a>=1?sz/a:sz)}
      c.font=F(700,19);const ln=p.callout;const tw=Math.max(...ln.map(l=>c.measureText(l).width))+24*S,th=ln.length*26*S+14*S;const other=H2.find(q=>q!==p);const up=p.dog?Y(p.y)<=Y(other.y):Y(p.y)<Y(other.y);let bx=Math.max(L,Math.min(R-tw,x-tw/2));let by=up?y-r-th-12*S:y+r+12*S;if(by<T||by+th>B){by=Math.max(T,Math.min(B-th,y-th/2));bx=x>(L+R)/2?x-r-tw-14*S:x+r+14*S}
      c.fillStyle='rgba(7,9,12,.9)';c.strokeStyle=p.dog?'#ff7a1a':'#e6edf3';c.lineWidth=2*S;c.beginPath();c.roundRect?c.roundRect(bx,by,tw,th,10*S):c.rect(bx,by,tw,th);c.fill();c.stroke();c.fillStyle=p.dog?'#ff7a1a':'#e6edf3';c.textAlign='right';ln.forEach((l,k)=>c.fillText(l,bx+tw-12*S,by+30*S+k*26*S))}
    c.textAlign='left'}
  if(spec.kind==='statposter'){ /* giant season numbers over an authorized photo (or team art) */
    const t=spec.team;const ph=spec.photo?await loadPhoto(spec.photo):null;
    if(ph){const ah=H*.62,aw=ah*ph.width/ph.height;c.drawImage(ph,W/2-aw/2,H-ah-60*S,aw,ah)}else{const lg=await logoImg(t);if(lg){c.globalAlpha=.25;const sz=W*.75;c.drawImage(lg,W/2-sz/2,H*.42,sz,sz);c.globalAlpha=1}}
    const f=c.createLinearGradient(0,H*.7,0,H);f.addColorStop(0,'rgba(7,9,12,0)');f.addColorStop(1,'rgba(7,9,12,.95)');c.fillStyle=f;c.fillRect(0,H*.7,W,H*.3);
    c.fillStyle='#e6edf3';c.textAlign='center';c.font=F(800,26);c.fillText(spec.over,W/2,top+10*S);const st=spec.stats,cw=(W-2*pad)/st.length;
    const px=Math.min(...st.map(([v])=>fitDisp(c,v,cw-48*S,(W>H?200:230)*S,70*S)));st.forEach(([v,l],i)=>{const cx=pad+cw*i+cw/2;c.fillStyle='#f4f6f8';c.font=DISP(px);c.fillText(v,cx,top+40*S+px*.92);c.font=F(800,30);c.fillText(l,cx,top+40*S+px*.92+48*S)});
    c.font=DISP(64*S);c.fillStyle='#fff';c.fillText(spec.name.toUpperCase(),W/2,H-pad-70*S);c.textAlign='left'}
  if(spec.kind==='grid'){ /* power-ranking tiles: bright team tile, fitted logo on a shared centre, rank + movement chips */
    const N=spec.tiles.length,cols=spec.cols||(W>H?6:4),rowsN=Math.ceil(N/cols),gap=5*S;const gx=pad*.4,gy=top-10*S,gw=W-2*gx,gh=bottom-gy+4*S,cw=(gw-(cols-1)*gap)/cols,ch=(gh-(rowsN-1)*gap)/rowsN;
    const M=[];
    for(let i=0;i<N;i++){const t=spec.tiles[i],x=gx+(i%cols)*(cw+gap),y=gy+Math.floor(i/cols)*(ch+gap);M.push(await tileFit(c,t.team,x,y,cw,ch));
      const bh=Math.round(ch*.22),rs=String(t.rank),bw=Math.max(bh*1.05,bh*(.42+.36*rs.length)),rr=6*S;
      c.fillStyle='rgba(8,10,14,.92)';c.beginPath();c.roundRect(x,y,bw,bh,[0,0,rr,0]);c.fill();c.fillStyle='#fff';c.font=DISP(bh*.8);c.textAlign='center';c.fillText(rs,x+bw/2,y+bh*.85);
      if(t.badge){const col=t.badge==='NEW'?'#ff9a3d':/^[+▲]/.test(t.badge)?'#3ee08a':/^[-▼]/.test(t.badge)?'#ff6363':'#aab4c2';const mh=Math.round(bh*.78);c.font=DISP(mh*.74);const tw=c.measureText(t.badge).width+mh*.6;
        c.fillStyle='rgba(8,10,14,.85)';c.beginPath();c.roundRect(x+cw-tw,y,tw,mh,[0,0,0,rr]);c.fill();c.fillStyle=col;c.fillText(t.badge,x+cw-tw/2,y+mh*.8)}
      c.strokeStyle='rgba(255,255,255,.10)';c.lineWidth=1.2*S;c.strokeRect(x+.6*S,y+.6*S,cw-1.2*S,ch-1.2*S);c.textAlign='left'}
    STUDIO_QA=gridQA(spec,M)}
  if(spec.kind==='pairs'){ /* ranked list of matchups: number column + two team tiles + projection */
    const N=spec.pairs.length,nx=pad*.5,nw=70*S,tw=(W-nx-pad*.5-nw-(spec.side?W*.26:0))/2,rh=(bottom-top+10*S)/N;
    for(let i=0;i<N;i++){const p=spec.pairs[i],y=top-10*S+i*rh;c.fillStyle='#e6edf3';c.font=DISP(rh*.8);c.textAlign='center';c.fillText(i+1,nx+nw/2,y+rh*.82);
      await tileLogo(c,p.a,nx+nw,y+2*S,tw-2*S,rh-4*S,1.3);await tileLogo(c,p.b,nx+nw+tw,y+2*S,tw-2*S,rh-4*S,1.3);
      if(spec.side){const sx=nx+nw+2*tw+12*S;c.textAlign='left';c.fillStyle='#e6edf3';c.font=F(800,Math.min(26,rh/S*.3));c.fillText(p.line1||'',sx,y+rh*.45);c.fillStyle='#8b98a8';c.font=F(600,Math.min(20,rh/S*.24));c.fillText(p.line2||'',sx,y+rh*.78)}}
    c.textAlign='left'}
  if(['statcard','poster','leaders','rankrows','statgrid','statposter','finalcard','statline','cover','scorebar'].includes(spec.kind)){try{await document.fonts.load(DISP(80))}catch(e){}}
  if(spec.kind==='statcard'){ /* player stat strip: photo or logo art on top, big numbers on a team-colour band */
    const bandH=H*(W>H?.34:.27),artB=H-bandH-60*S;const t=spec.team;
    const im=spec.photo?await loadPhoto(spec.photo):null;
    if(im){const a=im.width/im.height;const h2=artB-top+40*S,w2=h2*a;c.drawImage(im,W/2-w2/2,top-30*S,w2,h2)}
    else{const lg=await logoImg(t);if(lg){c.save();c.globalAlpha=.18;const sz=Math.min(W,artB-top)*1.1;c.drawImage(lg,W/2-sz/2,top-20*S,sz,sz);c.restore()}}
    c.fillStyle='#f4f6f8';const nm=wrapDisp(c,spec.name.toUpperCase(),W-2*pad-120*S,130*S,56*S,2);c.font=DISP(nm.px);nm.lines.forEach((l,i)=>c.fillText(l,pad+120*S,artB-(nm.lines.length-1-i)*nm.px*1.02-10*S));
    const lg=await logoImg(t);if(lg)c.drawImage(lg,pad,artB-nm.px*.95-10*S,100*S,100*S);
    const g=c.createLinearGradient(0,H-bandH-50*S,W,H);g.addColorStop(0,shade(tcol(t),.9));g.addColorStop(1,shade(tcol(t),.45));c.fillStyle=g;c.fillRect(0,H-bandH-50*S,W,bandH);
    const st=spec.stats,cw=(W-2*pad)/st.length;st.forEach(([v,l],i)=>{const cx=pad+cw*i+cw/2;c.textAlign='center';c.fillStyle='#fff';c.font=DISP(bandH*.5);c.fillText(v,cx,H-bandH-50*S+bandH*.58);c.font=DISP(bandH*.16);c.fillText(l,cx,H-bandH-50*S+bandH*.82)});c.textAlign='left'}
  if(spec.kind==='poster'){ /* breaking-news poster: art fills the frame, giant condensed headline, verified facts strip */
    const t=spec.team;const im=spec.photo?await loadPhoto(spec.photo):null;
    if(im){const col=tcol(t);const lg=await logoImg(t);if(lg){const R2=Math.min(W,H)*.3;c.fillStyle=shade(col,.8);c.beginPath();c.arc(W*.72,H*.3,R2,0,7);c.fill();const z=R2*1.4,a=lg.width/lg.height;c.globalAlpha=.9;c.drawImage(lg,W*.72-(a>=1?z:z*a)/2,H*.3-(a>=1?z/a:z)/2,a>=1?z:z*a,a>=1?z/a:z);c.globalAlpha=1}
      const a=im.width/im.height;const h2=H*.78,w2=h2*a;c.drawImage(im,W/2-w2/2,H*.08,w2,h2)}
    else{const g=c.createRadialGradient(W/2,H*.35,0,W/2,H*.35,W);g.addColorStop(0,shade(tcol(t),.75));g.addColorStop(1,'#07090c');c.fillStyle=g;c.fillRect(0,12*S,W,H);const lg=await logoImg(t);if(lg){c.save();c.globalAlpha=.9;const sz=Math.min(W*.62,H*.42);const a=lg.width/lg.height;c.drawImage(lg,W/2-(a>=1?sz:sz*a)/2,H*.12,a>=1?sz:sz*a,a>=1?sz/a:sz);c.restore()}}
    const fade=c.createLinearGradient(0,H*.45,0,H);fade.addColorStop(0,'rgba(7,9,12,0)');fade.addColorStop(.5,shade(tcol(t),.55));fade.addColorStop(1,shade(tcol(t),.3));c.fillStyle=fade;c.fillRect(0,H*.45,W,H*.55);
    const hl=wrapDisp(c,spec.headline.toUpperCase(),W-2*pad,(W>H?190:250)*S,80*S,3);c.fillStyle='#f4f6f8';c.textAlign='center';c.font=DISP(hl.px);
    const base=H-pad-(spec.facts?150:70)*S;hl.lines.forEach((l,i)=>c.fillText(l,W/2,base-(hl.lines.length-1-i)*hl.px*.98));
    if(spec.facts){c.font=F(800,32);c.fillStyle='#ff7a1a';c.fillText(spec.facts[0],W/2,base+56*S);if(spec.facts[1]){c.font=F(600,24);c.fillStyle='#e6edf3';c.fillText(spec.facts[1],W/2,base+94*S)}}
    c.textAlign='left'}
  if(spec.kind==='landscape'){ /* efficiency landscape: offence vs defence above average, diagonal tiers of equal net rating */
    const P=spec.points;const L=pad+60*S,R=W-pad-(W>H?260:200)*S,T=top+10*S,B=bottom-(spec.explain?118:70)*S;
    const xs=P.map(p=>p.x),ys=P.map(p=>p.y);const x0=Math.min(...xs)-1,x1=Math.max(...xs)+1,y0=Math.min(...ys)-1,y1=Math.max(...ys)+1;
    const X=v=>L+(v-x0)/(x1-x0)*(R-L),Y=v=>B-(v-y0)/(y1-y0)*(B-T);
    c.save();c.beginPath();c.rect(L,T,R-L,B-T);c.clip();
    const tiers=spec.tiers;const fills=['rgba(255,122,26,.16)','rgba(255,122,26,.08)','rgba(255,255,255,.035)','rgba(91,102,117,.06)'];
    /* bands between lines x+y=k */
    const poly=(k)=>[[X(x0),Y(k-x0)],[X(x1),Y(k-x1)]];
    for(let i=0;i<=tiers.length;i++){const hi=i===0?1e3:tiers[i-1].net,lo=i===tiers.length?-1e3:tiers[i].net;c.fillStyle=fills[Math.min(i,fills.length-1)];c.beginPath();
      const a=poly(hi),b=poly(lo);c.moveTo(a[0][0],a[0][1]);c.lineTo(a[1][0],a[1][1]);c.lineTo(b[1][0],b[1][1]);c.lineTo(b[0][0],b[0][1]);c.closePath();c.fill()}
    c.strokeStyle='rgba(230,237,243,.35)';c.lineWidth=2.5*S;c.setLineDash([8*S,8*S]);tiers.forEach(t=>{const a=poly(t.net);c.beginPath();c.moveTo(a[0][0],a[0][1]);c.lineTo(a[1][0],a[1][1]);c.stroke()});c.setLineDash([]);c.restore();
    c.strokeStyle='#1e2733';c.lineWidth=1*S;c.fillStyle='#8b98a8';c.font=F(600,19,1);for(let v=Math.ceil(x0/5)*5;v<=x1;v+=5){c.textAlign='center';c.fillText((v>0?'+':'')+v,X(v),B+28*S)}for(let v=Math.ceil(y0/5)*5;v<=y1;v+=5){c.textAlign='right';c.fillText((v>0?'+':'')+v,L-8*S,Y(v)+7*S)}
    c.fillStyle='#e6edf3';c.font=F(700,22);c.textAlign='center';c.fillText(spec.xLabel,(L+R)/2,B+62*S);c.save();c.translate(pad+12*S,(T+B)/2);c.rotate(-Math.PI/2);c.fillText(spec.yLabel,0,0);c.restore();
    /* label each tier line where it meets the right edge, in a gutter outside the plot (never covers a logo) */
    {const lab=tiers.map(t=>({t,y0:Y(t.net-x1),y:Math.max(T+14*S,Math.min(B-40*S,Y(t.net-x1)))})).sort((a,b)=>a.y-b.y);
     for(let k=1;k<lab.length;k++)if(lab[k].y<lab[k-1].y+54*S)lab[k].y=lab[k-1].y+54*S;
     const over=lab.length?lab[lab.length-1].y-(B-40*S):0;if(over>0)lab.forEach(l=>l.y-=over);
     lab.forEach(({t,y0,y})=>{const lx=R+10*S;c.strokeStyle='rgba(230,237,243,.35)';c.setLineDash([4*S,4*S]);c.beginPath();c.moveTo(R,Math.max(T,Math.min(B,y0)));c.lineTo(lx,y);c.stroke();c.setLineDash([]);
       c.fillStyle='#f4f6f8';c.font=F(800,20);c.textAlign='left';c.fillText(t.name,lx+4*S,y+7*S);if(t.sub){c.fillStyle='#8b98a8';c.font=F(500,16);c.fillText(t.sub,lx+4*S,y+28*S)}})}

    const px=P.map(p=>[X(p.x),Y(p.y)]);const base=(spec.big||62)*S;const sz=px.map(([x,y],i)=>{let nn=1e9;px.forEach(([a,b],j)=>{if(j!==i){const d=Math.hypot(x-a,y-b);if(d<nn)nn=d}});return Math.max(30*S,Math.min(base,nn*1.25))});
    const order=P.map((p,i)=>i).sort((a,b)=>sz[a]-sz[b]);
    for(const i of order){const p=P[i],[x,y]=px[i],r=sz[i]/2;const im=await logoImg(p.team);if(im){const a=im.width/im.height;const w2=a>=1?r*2:r*2*a,h2=a>=1?r*2/a:r*2;c.shadowColor='rgba(0,0,0,.6)';c.shadowBlur=8*S;c.drawImage(im,x-w2/2,y-h2/2,w2,h2);c.shadowBlur=0}else{c.fillStyle=tcol(p.team);c.beginPath();c.arc(x,y,r*.5,0,7);c.fill()}}
    c.textAlign='left'}
  if(spec.kind==='compare'){
    const ph=Math.min(300*S,(bottom-top)*.32);for(const [p,cx] of [[spec.left,W*.27],[spec.right,W*.73]]){let im=p.photo?await loadImg(p.photo):null;if(!im)im=await logoImg(p.team);if(im){const r=im.width/im.height;const h=ph,w=h*r;c.drawImage(im,cx-w/2,top,w,h)}
      c.textAlign='center';c.fillStyle='#e6edf3';let fs=36;c.font=F(800,fs);while(c.measureText(p.name).width>W*.44&&fs>20){fs-=2;c.font=F(800,fs)}c.fillText(p.name,cx,top+ph+48*S);c.fillStyle='#8b98a8';c.font=F(500,22);c.fillText(p.meta,cx,top+ph+82*S)}
    const st=spec.stats;const y0=top+ph+120*S;const rh=Math.min(64*S,(bottom-y0)/st.length);
    st.forEach(([lab,a,b,fmtv,hi],i)=>{const yy=y0+i*rh+rh/2;c.textAlign='center';c.fillStyle='#8b98a8';c.font=F(600,22);c.fillText(lab,W/2,yy+8*S);const better=hi===false?a<b:a>b;
      c.font=F(800,34,1);c.fillStyle=a===b?'#e6edf3':better?'#2fd27a':'#e6edf3';c.textAlign='right';c.fillText(fmtv(a),W*.36,yy+12*S);c.fillStyle=a===b?'#e6edf3':!better?'#2fd27a':'#e6edf3';c.textAlign='left';c.fillText(fmtv(b),W*.64,yy+12*S)});c.textAlign='left'}
  if(spec.kind==='performers'){c.fillStyle='rgba(7,9,12,.75)';c.fillRect(0,H-pad-30*S,W,pad+30*S)}
  if(!['cover','scorebar','performers'].includes(spec.kind)){c.fillStyle='#1e2733';c.fillRect(pad,H-pad-34*S,W-2*pad,2*S)};c.font=F(800,24);const bw=c.measureText('@CBBQUANT · cbbquant.com').width;c.fillStyle='#8b98a8';let ff=22;c.font=F(600,ff);while(spec.foot&&c.measureText(spec.foot).width>W-2*pad-bw-30*S&&ff>14){ff--;c.font=F(600,ff)}c.fillText(spec.foot||'',pad,H-pad+2*S);c.textAlign='right';c.fillStyle='#e6edf3';c.font=F(800,24);c.fillText('@CBBQUANT · cbbquant.com',W-pad,H-pad+2*S);c.textAlign='left';if(seq!==DRAW_SEQ)return false;target.width=W;target.height=H;const tc=target.getContext('2d');tc.imageSmoothingEnabled=true;tc.imageSmoothingQuality='high';tc.drawImage(cv,0,0,W,H);return true}
const STUDIO_T=[['top25','Top 25 rankings'],['tarmovers','Stock Up / Stock Down'],['scores','The Daily Report'],['ptarmovers','Player Stock Watch'],['preview','Game of the Day'],['historical','What If? Historical Matchups'],['confpower','Conference Power Index'],['upsets','Upset Watch'],['ncaa','March Madness Monitor'],['mvm','Model vs. Market'],['weekend','Weekend Preview'],['playercomp','Player comparison'],['recap','Postgame recap'],['eff','Chart: offense vs. defense'],['tempo','Chart: tempo vs. rating'],['sos','Chart: schedule strength vs. rating'],['apvs','Chart: AP Poll vs. CBBQuant'],['usage','Chart: player usage vs. efficiency'],['confbars','Chart: conference strength'],['teamprog','Chart: team TAR rank progression'],['pprog','Chart: player pTAR rank progression'],['rolling','Chart: player rolling 5/10-game scoring'],['pctl','Chart: player percentiles'],['tpctl','Chart: team percentiles'],['freshman','Top freshmen'],['improve','Most improved (7 days)'],['twins','Historical team twins'],['event','Breaking: detected event'],['perfweek','Weekly Model Report'],['power40','The CBBQuant 40 (tile grid)'],['top25list','Top 25 rankings (list)'],['landscape','Chart: efficiency landscape'],['topgames','Top games (tiles)'],['playercard','Player stat card'],['leaders','Daily Leaders'],['rankrows','Top 25 rankings (rows)'],['statgrid','Team stat leaders (tiles)'],['upsetchart','Upset Watch matchup chart'],['statposter','Player season numbers poster'],['finalcard','Final score card'],['statline','Player game stat line'],['performers','Top performers (stacked)'],['prank','Player rankings (Top 25)']];
/* captions: built only from the numbers on the graphic */
const TAGS='#CollegeBasketball #CBB #MarchMadness #CBBQuant';
function captionsFor(tpl,spec){if(!spec||spec.err)return null;const name=(STUDIO_T.find(x=>x[0]===tpl)||[])[1]||spec.title;
  let lines=[];if(spec.kind==='list')lines=spec.rows.slice(0,5).map(r=>`${r.rank!=null&&r.rank!==''?r.rank+'. ':''}${r.label}${r.sub?' ('+r.sub+')':''}: ${r.value}`);
  if(spec.event){const wn=spec.left.name,ln=spec.right.name;const sc=`${wn} ${spec.left.score}, ${ln} ${spec.right.score}`;
    const ttl=spec.title||spec.headline;const ig=`${ttl}\n\n${sc} (final).\n\n${(spec.lines||[]).join('\n')}\n\nRatings, projections and every box score: cbbquant.com (link in bio)\n\n${TAGS}`;let x=`${ttl} ${sc}. ${(spec.lines||[])[0]||''}`;if(x.length>255)x=x.slice(0,252)+'…';return {instagram:ig,x:x+' cbbquant.com'}}
  if(spec.kind==='versus')lines=[`${spec.left.name} ${spec.left.score??''} · ${spec.right.name} ${spec.right.score??''}`,...(spec.lines||[]),...(spec.wp!=null?[`Win probability: ${spec.left.name} ${Math.round(spec.wp*100)}%`]:[])];
  if(spec.kind==='finalcard'||spec.kind==='scorebar')lines=spec.lines;
  if(spec.kind==='performers')lines=spec.rows.map(r=>`${r.name} (${r.team.name}): ${r.lines.join(', ')}`);
  if(spec.kind==='statline')lines=[`${spec.name}: ${spec.stats.map(([v,l])=>v+' '+l).join(' · ')}`,spec.note];
  if(spec.kind==='leaders')lines=spec.rows.map(r=>`${r.name} (${r.team.name}): ${r.line}`);
  if(spec.kind==='rankrows')lines=spec.rows.slice(0,10).map(r=>`${r.rank}. ${r.label} ${r.value}`);
  if(spec.kind==='statgrid')lines=spec.tiles.slice(0,10).map(t=>`${t.rank}. ${t.team.name} ${t.value}`);
  if(spec.kind==='matchup')lines=spec.points.filter(p=>p.hi).map(p=>p.callout.join(' · '));
  if(spec.kind==='cover')lines=spec.numbers?[`${spec.name}: ${spec.numbers.map(([v,l])=>v+' '+l).join(' · ')}`]:(spec.lines||spec.facts||[]);
  if(spec.kind==='statposter')lines=[`${spec.name}: ${spec.stats.map(([v,l])=>v+' '+l).join(' · ')}`];
  if(spec.kind==='grid')lines=spec.tiles.slice(0,10).map(t=>`${t.rank}. ${t.team.name}${t.badge&&t.badge!=='—'?' ('+t.badge+')':''}`);
  if(spec.kind==='pairs')lines=spec.pairs.slice(0,5).map((p,i)=>`${i+1}. ${p.a.name} vs. ${p.b.name}: ${p.line1}`);
  if(spec.kind==='statcard')lines=[`${spec.name}: ${spec.stats.map(([v,l])=>v+' '+l).join(' · ')}`];
  if(spec.kind==='landscape')lines=spec.points.slice(0,5).map((p,i)=>`${i+1}. ${p.team.name}`);
  if(spec.kind==='compare')lines=spec.stats.slice(0,4).map(([l,a,b,f])=>`${l}: ${spec.left.name} ${f(a)} · ${spec.right.name} ${f(b)}`);
  const ig=`${name.toUpperCase()} | ${spec.sub||''}\n\n${lines.join('\n')}\n\n${spec.foot?spec.foot+'\n':''}Full ratings and projections free at cbbquant.com (link in bio).\nFollow @cbbquant: the game, beyond the box score.\n\n${TAGS}`;
  let x=`${name}: ${lines.slice(0,3).join(' · ')}`;if(x.length>250)x=x.slice(0,247)+'…';x+=' cbbquant.com';
  return {instagram:ig,x}}

function Studio({rows,by,data,W}){
  const qp=new URLSearchParams((location.hash.split('?')[1])||'');
  const [ext,setExt]=useState({});const getJ=(k,u)=>{if(ext[k]!==undefined)return;setExt(e=>({...e,[k]:null}));fetch(u,{cache:'no-cache'}).then(r=>r.ok?r.json():false).catch(()=>false).then(v=>setExt(e=>({...e,[k]:v})))};
  const [tpl,setTpl]=useState(qp.get('tpl')||'top25');const [fmt,setFmt]=useState(qp.get('fmt')||'portrait');const [sel,setSel]=useState(()=>{const o={};for(const k of ['pa','pb','team','ev','stat','game','conf','recap'])if(qp.get(k))o[k]=qp.get(k);return o});const [msg,setMsg]=useState('');const cv=useRef(null);
  const [P]=usePlayers();const [h]=useHist();const [ph,setPh]=useState(null);const [perf,setPerf]=useState(null);const [photos,setPhotos]=useState({});
  useEffect(()=>{fetch('data/players/history.json').then(r=>r.ok?r.json():{}).then(setPh).catch(()=>setPh({}));loadPerf().then(setPerf);fetch('social/player-index/photos/approved.json').then(r=>r.ok?r.json():{}).then(setPhotos).catch(()=>{})},[]);
  const ranked=useMemo(()=>[...rows].sort((a,b)=>a.tarRank-b.tarRank),[rows]);
  const selTeam=by[sel.team]||ranked[0];const selP=P&&(P.byId[sel.pa]||P.rows.filter(p=>p.rk).sort((a,b)=>a.rk-b.rk)[0]);
  useEffect(()=>{if(tpl==='event')getJ('evq','data/events/queue.json');if(tpl==='leaders'||tpl==='statline'||tpl==='performers')getJ('ld','data/events/leaders.json');if(tpl==='finalcard'||tpl==='statline'){const t=sel.team;if(t)getJ('tf_'+t,`data/teams/${t}.json`)}if(tpl==='top25'||tpl==='power40'){const d=new Date(Date.now()-7*864e5);getJ('wk',`data/rankings/teams/${isoDay(ctDate(d))}.json`)}if(tpl==='apvs')getJ('ap','social/data/ap_poll.json');if(tpl==='teamprog'||tpl==='twins')getJ('tf_'+selTeam.id,`data/teams/${selTeam.id}.json`);
    if((tpl==='rolling')&&selP)getJ('tf_'+selP.t,`data/teams/${selP.t}.json`);if(tpl==='improve'){const d=new Date(Date.now()-7*864e5);getJ('wk',`data/rankings/teams/${isoDay(ctDate(d))}.json`)}},[tpl,sel,P]);const date=data.asOf||'';const cx={venue:'N',site:-1,tip:19,crowd:100,a:{...S0},b:{...S0}};
  const games=(data.games||[]).filter(g=>by[g.a]&&by[g.b]).map(g=>gameView(g,by,W)).filter(Boolean);
  const [W_,H_]=FMTS[fmt];
  const spec=useMemo(()=>{try{
    if(tpl==='top25list')return {kind:'list',kicker:'TOP 25',title:'Top 25 rankings',sub:`True Adjusted Rating · ${date}`,rows:ranked.slice(0,25).map(t=>{const wk=ext.wk&&ext.wk.rows?ext.wk.rows.find(r=>r[0]===t.id):null;const d1=t.prevRank&&t.prevRank!==t.tarRank?(t.prevRank>t.tarRank?'▲':'▼')+Math.abs(t.prevRank-t.tarRank):'—';const d7=wk&&wk[3]?(wk[3]>t.tarRank?'▲':wk[3]<t.tarRank?'▼':'')+(wk[3]===t.tarRank?'—':Math.abs(wk[3]-t.tarRank)):null;return {rank:t.tarRank,team:t,label:t.name,value:sg(t.tar),vsub:d7!=null?`1d ${d1} · 7d ${d7}`:`1d ${d1}`}}),foot:'Ratings: points per 100 possessions vs. an average D-I team'};
    if(tpl==='tarmovers'){const mv=rows.filter(r=>r.prevRank&&r.tarRank<=100).map(r=>[r.prevRank-r.tarRank,r]);const up=[...mv].sort((a,b)=>b[0]-a[0]).filter(x=>x[0]>0).slice(0,5),dn=[...mv].sort((a,b)=>a[0]-b[0]).filter(x=>x[0]<0).slice(0,5);
      if(!up.length&&!dn.length||Math.max(...[...up,...dn].map(x=>Math.abs(x[0])))<10)return {err:'No meaningful ranking moves today (no top-100 team moved 10+ spots).'};return {kind:'list',kicker:'MOVERS',title:'Biggest TAR movers',sub:`Top-100 teams · change since last update · ${date}`,rows:[...up,...dn].map(([n,t])=>({rank:t.tarRank,team:t,label:t.name,sub:`was No. ${t.prevRank}`,value:(n>0?'▲':'▼')+Math.abs(n),color:n>0?'#2fd27a':'#ff5c5c'}))}}
    if(tpl==='ptarmovers'){if(!P||!ph)return {err:'Loading…'};const ds=[...new Set(Object.values(ph).flatMap(x=>x.map(y=>y[0])))].sort();if(ds.length<2)return {err:'The player rankings archive needs at least two days of snapshots (started Dec 4, 2026).'};
      const [d0,d1]=ds.slice(-2);const mv=Object.entries(ph).map(([pid,x])=>{const a=x.find(y=>y[0]===d0),b=x.find(y=>y[0]===d1);return a&&b&&b[1]<=100?[a[1]-b[1],pid,b]:null}).filter(Boolean).sort((a,b)=>b[0]-a[0]);
      return {kind:'list',kicker:'pTAR',title:'Player ranking movers',sub:`${d0} → ${d1} · top 100`,rows:[...mv.slice(0,5),...mv.slice(-5).reverse()].filter(x=>x[0]!==0).map(([n,pid,b])=>{const p=P.byId[pid];return {rank:b[1],team:p&&by[p.t],label:p?p.n:pid,sub:p&&by[p.t]?by[p.t].name:'',value:(n>0?'▲':'▼')+Math.abs(n),color:n>0?'#2fd27a':'#ff5c5c'}})}}
    if(tpl==='preview'||tpl==='historical'){let v;if(tpl==='preview'){v=games.find(x=>x.key===sel.game)||[...games].sort((a,b)=>b.ex-a.ex)[0];if(!v)return {err:'No games on today\'s slate.'}}else{if(!h)return {err:'Loading history…'};const cs=curStats(rows);const pick=id=>h.rows.find(x=>x.id===id);const a=pick(sel.ha)||h.rows.find(x=>x.y===2008&&x.rd===6),b=pick(sel.hb)||h.rows.filter(x=>x.rd===6).slice(-1)[0];
        const A=histToTeam(a,cs,rows),B=histToTeam(b,cs,rows);const p=project(A,B,cx,W);v={A,B,p,g:{neutral:true},hasV:false,hist:[a,b]}}
      const p=v.p;const L={team:v.A,name:v.A.name,meta:tpl==='historical'?`${v.hist[0].w}-${v.hist[0].l} · ${RDS[v.hist[0].rd]}`:`No. ${v.A.tarRank} · ${v.A.w}-${v.A.l}`,score:p.iA},R={team:v.B,name:v.B.name,meta:tpl==='historical'?`${v.hist[1].w}-${v.hist[1].l} · ${RDS[v.hist[1].rd]}`:`No. ${v.B.tarRank} · ${v.B.w}-${v.B.l}`,score:p.iB};
      const fav=p.m>=0?v.A:v.B;return {kind:'versus',kicker:tpl==='historical'?'WHAT IF?':'GAME OF THE DAY',title:tpl==='historical'?'What If? Historical Matchup':'Game of the Day',sub:tpl==='historical'?'Neutral floor · season-level ratings, retrospective':`${v.g.neutral?'Neutral site':'at '+v.B.name} · ${v.g.time||''} · ${date}`,left:L,right:R,mid:v.g.neutral?'VS':'AT',wp:p.wp,
        lines:[`Projected: ${fav.name} by ${Math.abs(p.m).toFixed(1)} · Total ${(p.pA+p.pB).toFixed(1)}`].concat(v.hasV?[`Market: ${v.B.name} ${sg(v.g.vs)}`]:[]),foot:tpl==='historical'?'Projection, not a result. Teams from 2008+ season data.':'CBBQuant projection · not betting advice'}}
    const EXPL=t=>t;
    if(tpl==='eff'){const P6=['ACC','B10','B12','SEC','BE','P12'],pool=sel.conf==='top68'?ranked.slice(0,68):sel.conf?rows.filter(r=>r.conf===sel.conf):rows.filter(r=>P6.includes(r.conf)&&r.adjO!=null);return {kind:'scatter',kicker:'EFFICIENCY',title:sel.conf&&sel.conf!=='top68'?`${sel.conf}: offense vs. defense`:'Offense vs. defense',sub:`Adjusted efficiency, points per 100 possessions · ${date}`,
      points:pool.map(t=>({x:t.adjO,y:t.adjD,team:t,label:t.tarRank<=12||t.id===sel.team?t.name:null,hi:t.id===sel.team})),invY:true,xLabel:'Adjusted offense (pts scored /100) →',yLabel:'Adjusted defense (pts allowed /100, better ↑)',
      refX:rows.reduce((a,t)=>a+t.adjO,0)/rows.length,refY:rows.reduce((a,t)=>a+t.adjD,0)/rows.length,quads:[['ELITE ON BOTH ENDS',.9,.1,'#2fd27a'],['OFFENSE ONLY',.9,.9],['DEFENSE ONLY',.1,.1],['NEEDS WORK',.1,.9,'#8b98a8']],
      explain:'Dashed lines = D-I average. Ratings adjust for opponent strength and venue.',foot:sel.conf==='top68'?'Top 68 teams by CBBQuant rating':sel.conf?`${sel.conf} teams`:'Power 6: ACC · Big East · Big Ten · Big 12 · Pac-12 · SEC',big:sel.conf&&sel.conf!=='top68'?60:44}}
    if(tpl==='tempo'){const pool=ranked.slice(0,80);return {kind:'scatter',kicker:'PACE',title:'Tempo vs. rating',sub:`Top 80 teams · ${date}`,points:pool.map(t=>({x:t.adjT,y:t.tar,team:t,label:t.tarRank<=10||t.id===sel.team?t.name:null,hi:t.id===sel.team})),
      xLabel:'Adjusted tempo (possessions per 40 min) →',yLabel:'CBBQuant rating (TAR)',refX:rows.reduce((a,t)=>a+t.adjT,0)/rows.length,quads:[['FAST + GOOD',.9,.1],['SLOW + GOOD',.1,.1]],explain:'Pace does not make a team good; this shows how the best teams choose to play.'}}
    if(tpl==='sos'){const pool=ranked.slice(0,100).filter(t=>typeof t.sos==='number');return {kind:'scatter',kicker:'SCHEDULE',title:'Schedule strength vs. rating',sub:`Top 100 teams · ${date}`,points:pool.map(t=>({x:t.sos,y:t.tar,team:t,label:t.tarRank<=8||t.id===sel.team?t.name:null,hi:t.id===sel.team})),
      xLabel:'Strength of schedule so far (harder →)',yLabel:'CBBQuant rating (TAR)',quads:[['PROVEN',.9,.1,'#2fd27a'],['UNTESTED',.1,.1,'#ff7a1a']],explain:'Top-left teams rate well against weaker schedules; their next tests matter most.'}}
    if(tpl==='apvs'){const ap=ext.ap;if(ap===undefined||ap===null)return {err:'Loading AP poll…'};if(!ap)return {err:'AP poll snapshot not available.'};const L=ap.teams.filter(t=>by[t.id]);
      return {kind:'scatter',kicker:'POLL CHECK',title:'AP Poll vs. CBBQuant',sub:`${ap.week} AP Top 25 · CBBQuant ratings ${date}`,points:L.map(t=>({x:t.rank,y:by[t.id].tarRank,team:by[t.id],label:Math.abs(t.rank-by[t.id].tarRank)>=8||t.rank<=3?by[t.id].name:null})),invX:true,invY:true,diag:true,
        xLabel:'AP Poll rank (← better)',yLabel:'CBBQuant rank (better ↑)',quads:[['CBBQUANT HIGHER',.1,.1,'#2fd27a'],['POLL HIGHER',.9,.9,'#ff5c5c']],explain:'Teams on the dashed line are ranked the same by voters and the model.'}}
    if(tpl==='usage'){if(!P)return {err:'Loading players…'};const pool=P.rows.filter(p=>p.rk&&p.rk<=150&&p.usg!=null&&p.ts!=null);return {kind:'scatter',kicker:'PLAYERS',title:'Usage vs. efficiency',sub:`Top 150 players by pTAR · ${date}`,points:pool.map(p=>({x:p.usg,y:p.ts,team:by[p.t],label:p.rk<=10||p.pid===sel.pa?p.n.split(' ').filter(w=>!/^(Jr\.?|Sr\.?|II|III|IV)$/i.test(w)).slice(-1)[0]:null,hi:p.pid===sel.pa,big:24})),big:26,
      xLabel:'Usage rate (% of team plays used) →',yLabel:'True shooting %',refX:pool.reduce((a,p)=>a+p.usg,0)/pool.length,refY:pool.reduce((a,p)=>a+p.ts,0)/pool.length,quads:[['HIGH VOLUME, EFFICIENT',.9,.1,'#2fd27a']],explain:'Holding efficiency while carrying a bigger load is the rarest skill in the game.'}}
    if(tpl==='confbars'){const m={};for(const r of rows)if(r.conf)(m[r.conf]=m[r.conf]||[]).push(r.tar);const L=Object.entries(m).filter(([,v])=>v.length>=6).map(([k,v])=>[k,v.reduce((a,b)=>a+b,0)/v.length]).sort((a,b)=>b[1]-a[1]).slice(0,fmt==='x'?10:14);const hi=L[0][1],lo=Math.min(...L.map(x=>x[1]));
      return {kind:'bars',kicker:'CONFERENCES',title:'Conference strength',sub:`Average CBBQuant rating · ${date}`,bars:L.map(([k,a])=>[k,10+90*(a-lo)/((hi-lo)||1),sg(a)]),explain:'Average team rating in each conference (points per 100 possessions vs. an average D-I team).'}}
    if(tpl==='teamprog'){const tf=ext['tf_'+selTeam.id];if(!tf)return {err:'Loading team history…'};const hs=tf.rating_history||[];if(hs.length<3)return {err:`Only ${hs.length} daily snapshot(s) so far; the team rating archive began Dec 3, 2026. Progression charts appear after 3 days.`};
      return {kind:'line',kicker:'PROGRESSION',title:`${selTeam.name}: rank over time`,sub:`CBBQuant rank, daily · ${date}`,invY:true,series:[{name:'TAR rank',color:'#ff7a1a',pts:hs.map((h,i)=>[i,h[1]]),dots:true}],xLabels:hs.map(h=>h[0].slice(5)),fmtY:v=>'#'+Math.round(v),yLabel:'Rank (better ↑)',explain:'Daily snapshots of the CBBQuant ranking.'}}
    if(tpl==='pprog'){if(!P||!ph)return {err:'Loading…'};const hs=ph[selP.pid]||[];if(hs.length<3)return {err:`Only ${hs.length} daily snapshot(s) for ${selP.n}; the player rankings archive began Dec 4, 2026.`};
      return {kind:'line',kicker:'PROGRESSION',title:`${selP.n}: pTAR rank over time`,sub:`${by[selP.t]?by[selP.t].name:''} · ${date}`,invY:true,series:[{name:'pTAR rank',color:'#ff7a1a',pts:hs.map((h,i)=>[i,h[1]]),dots:true}],xLabels:hs.map(h=>h[0].slice(5)),fmtY:v=>'#'+Math.round(v),yLabel:'Rank (better ↑)',explain:'Daily snapshots of CBBQuant player rankings.'}}
    if(tpl==='rolling'){if(!selP)return {err:'Loading…'};const tf=ext['tf_'+selP.t];if(!tf)return {err:'Loading game log…'};const g=(tf.players[String(selP.pid).replace('espn:','')]||{g:[]}).g;if(g.length<5)return {err:`${selP.n} has ${g.length} games in our box-score archive; rolling averages need at least 5.`};
      const pts=g.map(r=>+r[5]||0);const roll=k=>pts.map((_,i)=>i+1>=k?pts.slice(i+1-k,i+1).reduce((a,b)=>a+b,0)/k:null);
      return {kind:'line',kicker:'FORM',title:`${selP.n}: scoring form`,sub:`${by[selP.t]?by[selP.t].name:''} · game by game · ${date}`,series:[{name:'Points',color:'#5b6675',pts:pts.map((v,i)=>[i,v]),w:2,dots:true},{name:'5-game avg',color:'#ff7a1a',pts:roll(5).map((v,i)=>[i,v])},...(g.length>=10?[{name:'10-game avg',color:'#2fd27a',pts:roll(10).map((v,i)=>[i,v]),dash:true}]:[])],
        xLabels:g.map(r=>r[0].slice(5)),fmtY:v=>v.toFixed(0),yLabel:'Points',explain:'From ESPN box scores in our archive; rolling averages smooth single-game swings.'}}
    if(tpl==='pctl'){if(!P||!selP)return {err:'Loading players…'};const el=P.rows.filter(p=>p.rk);const pc=(k,inv)=>{const v=selP[k];if(v==null)return null;const n=el.filter(p=>p[k]!=null&&(inv?p[k]>v:p[k]<v)).length;return 100*n/el.filter(p=>p[k]!=null).length};
      const M=[['pTAR impact','ptar'],['Offensive rating','ortg'],['Usage','usg'],['True shooting','ts'],['Assist rate','ast'],['Ball security','tov',1],['Off. rebounding','orb'],['Def. rebounding','drb'],['Block rate','blk'],['Steal rate','stl']];
      return {kind:'bars',kicker:'PERCENTILES',title:`${selP.n}`,sub:`${by[selP.t]?by[selP.t].name:''} · percentile among ${el.length} ranked players · ${date}`,bars:M.map(([l,k,inv])=>[l,pc(k,inv)]).filter(x=>x[1]!=null),explain:'100 = best in Division I among ranked players. Ball security = fewest turnovers.'}}
    if(tpl==='tpctl'){const t=selTeam;const pc=(k,inv)=>{const v=t[k];if(v==null)return null;return 100*rows.filter(r=>r[k]!=null&&(inv?r[k]>v:r[k]<v)).length/rows.length};
      const M=[['Adjusted offense','adjO'],['Adjusted defense','adjD',1],['Effective FG%','eFG'],['Ball security','tov',1],['Off. rebounding','orb'],['Free-throw rate','ftr'],['Opponent eFG%','dEFG',1],['Forcing turnovers','dTOV'],['Defensive rebounding','dORB',1],['Tempo','adjT']];
      return {kind:'bars',kicker:'PERCENTILES',title:`${t.name}`,sub:`Percentile among ${rows.length} D-I teams · No. ${t.tarRank} · ${date}`,bars:M.map(([l,k,inv])=>[l,pc(k,inv)]).filter(x=>x[1]!=null),explain:'100 = best in Division I. Tempo shows pace, not quality.'}}
    if(tpl==='freshman'){if(!P)return {err:'Loading players…'};const L=P.rows.filter(p=>p.rk&&p.y==='Fr').sort((a,b)=>a.rk-b.rk).slice(0,10);if(!L.length)return {err:'No ranked freshmen yet.'};
      return {kind:'list',kicker:'FRESHMEN',title:'Top freshmen',sub:`Ranked by pTAR · ${date}`,rows:L.map((p,i)=>({rank:i+1,team:by[p.t],label:p.n,sub:`${by[p.t]?by[p.t].name:''} · ${p.ppg.toFixed(1)} ppg · No. ${p.rk} overall`,value:sg(p.ptar)})),foot:'pTAR: points per 100 possessions vs. a typical starter'}}
    if(tpl==='improve'){const wk=ext.wk;if(wk===undefined||wk===null)return {err:'Loading last week…'};if(!wk)return {err:'The team archive needs a snapshot from 7 days ago (archive began Dec 3, 2026).'};const old=Object.fromEntries(wk.rows.map(r=>[r[0],r]));
      const L=rows.filter(r=>old[r.id]&&r.tarRank<=150).map(r=>[r.tar-old[r.id][4],r,old[r.id]]).sort((a,b)=>b[0]-a[0]).slice(0,10);return {kind:'list',kicker:'7 DAYS',title:'Most improved this week',sub:`Rating change since ${wk.date} · ${date}`,rows:L.map(([d,r,o])=>({rank:r.tarRank,team:r,label:r.name,sub:`was No. ${o[3]}`,value:sg(d),color:'#2fd27a'}))}}
    if(tpl==='twins'){if(!h)return {err:'Loading history…'};const cs=curStats(rows);const tw=twinsOf(selTeam,cs,h,6);return {kind:'list',kicker:'HISTORY',title:`${selTeam.name}'s historical twins`,sub:`Closest statistical profiles since 2008 · retrospective`,rows:tw.top.map(x=>({label:`${x.h.y} ${hName(x.h)}`,sub:`${x.h.w}-${x.h.l} · ${RDS[x.h.rd]}`,value:x.sim+'%'})),foot:'Similarity of season profiles; not a prediction'}}
    if(tpl==='event'){const q=ext.evq;if(!q)return {err:'Loading event queue…'};const evs=Object.values(q.events||{});const e=evs.find(x=>x.id===(sel.ev||qp.get('id')))||evs.sort((a,b)=>b.significance-a.significance)[0];if(!e)return {err:'No detected events.'};
      const Wt=by[e.winner],Lt=by[e.loser];if(!Wt||!Lt)return {err:'Teams not found.'};const rk=id=>{const r=e.ranks[id]||{};return r.ap?`AP No. ${r.ap} · TAR No. ${r.tar}`:`TAR No. ${r.tar}`};
      const TYPE={ranked_loss:'TOP-10 LOSS',upset:'UPSET',called_upset:'MODEL CALLED IT',comeback:'COMEBACK',blowout:'STATEMENT',triple_double:'TRIPLE-DOUBLE',scoring:'SCORING',shooting:'SHOOTING',breakout:'BREAKOUT'};
      const p=e.player;const pl=p?`${p.pts|0} PTS · ${p.reb|0} REB · ${p.ast|0} AST · ${p.fgm}-${p.fga} FG${p.tpa?` · ${p.tpm}-${p.tpa} 3PT`:''}${p.stl>=3?` · ${p.stl|0} STL`:''}${p.blk>=3?` · ${p.blk|0} BLK`:''}`:null;
      const pre=e.pregame||{};const lines=[e.why,...(pl?[pl]:[]),...(pre.wp_winner!=null?[`Pregame: CBBQuant gave ${Wt.name} ${Math.round(pre.wp_winner*100)}%`]:[])];
      const n=p&&String(p.pid).replace('espn:','');const photo=p&&photos&&photos[n]&&p.team===e.winner?`social/player-index/photos/std/${n}.png`:null;
      if(fmt!=='x'&&!sel.classic&&p&&photo)return {kind:'cover',kicker:'',title:'',sub:'',headline:e.headline,photo:`social/player-index/photos/${n}-full.jpg`,facts:[`${p.name.toUpperCase()} · ${pl}`,`${Wt.name} ${e.score[e.winner]}, ${Lt.name} ${e.score[e.loser]} · Final`],lines,foot:'',event:e,left:{name:Wt.name,score:e.score[e.winner]},right:{name:Lt.name,score:e.score[e.loser]}};
      if(fmt!=='x'&&!sel.classic)return {kind:'poster',kicker:TYPE[e.type]||'FINAL',title:'',sub:'',headline:e.headline,team:p?by[p.team]||Wt:Wt,photo,facts:[`${Wt.name} ${e.score[e.winner]}, ${Lt.name} ${e.score[e.loser]} · Final`,p?`${p.name}: ${pl}`:e.why],lines,foot:'Verified final score · ESPN box score · CBBQuant ratings',event:e,left:{name:Wt.name,score:e.score[e.winner]},right:{name:Lt.name,score:e.score[e.loser]}};
      return {kind:'versus',kicker:TYPE[e.type]||'FINAL',title:e.headline,sub:`Final · ${e.date}`,left:{team:Wt,name:Wt.name,meta:rk(e.winner),score:e.score[e.winner]},right:{team:Lt,name:Lt.name,meta:rk(e.loser),score:e.score[e.loser]},mid:'FINAL',lines,photo,foot:'Verified final score · ESPN box score · CBBQuant ratings',event:e}}
    if(tpl==='perfweek'){if(!perf)return {err:'Loading…'};const a=perf.out_of_sample.all;if(!a.n)return {err:'No graded games yet.'};const pc=(x,n)=>n?Math.round(100*x/n):0;
      return {kind:'bars',kicker:'MODEL REPORT',title:'Model report: our track record',sub:`${a.n} graded pregame projections since ${perf.tracking_since} · ${date}`,
        bars:[['Winners picked',a.su_pct,`${a.su}-${a.n-a.su}`],['Against the line',a.ats_pct||0,a.ats?`${a.ats[0]}-${a.ats[1]}`:'—'],['Margin error vs. market',Math.max(5,Math.min(95,50+(a.market_mae_margin-a.mae_margin)*10)),`${a.mae_margin} vs ${a.market_mae_margin}`],['Total error vs. market',Math.max(5,Math.min(95,50+(a.market_mae_total-a.mae_total)*10)),`${a.mae_total} vs ${a.market_mae_total}`]],
        explain:'Only projections logged before tipoff count. Error bars: 50 = equal to the market; longer = more accurate than the market.',foot:'Full log: cbbquant.com Model Performance'}}
    const fullFor=pid=>{const n=String(pid).replace('espn:','');return photos&&photos[n]?`social/player-index/photos/${n}-full.jpg`:null};
    const photoFor=(pid,tid)=>{const n=String(pid).replace('espn:','');return photos&&photos[n]?`social/player-index/photos/std/${n}.png`:null};
    if(tpl==='leaders'){const ld=ext.ld;if(!ld)return {err:'Loading leaders…'};const L=(ld.leaders||[]).filter(x=>by[x.team]).slice(0,5);if(!L.length)return {err:'No verified finals in the last 30 hours.'};
      return {kind:'leaders',kicker:'',title:'DAILY LEADERS',sub:`Best individual games by game score · ${ld.games_final} verified finals`,rows:L.map(x=>({team:by[x.team],name:x.name,photo:photoFor(x.pid),line:[`${x.pts|0} PTS`,`${x.reb|0} REB`,`${x.ast|0} AST`,...(x.blk>=2?[`${x.blk|0} BLK`]:[]),...(x.stl>=2?[`${x.stl|0} STL`]:[]),`${x.fgm}-${x.fga} FG`].join(', ')})),foot:'ESPN box scores · verified finals'}}
    if(tpl==='prank'){if(!P)return {err:'Loading players…'};const L=P.rows.filter(p=>p.rk).sort((a,b)=>a.rk-b.rk).slice(0,25);return {kind:'rankrows',kicker:'',title:'CBBQUANT PLAYER RANKINGS',sub:`pTAR · ${date}`,rows:L.map(p=>({team:by[p.t],rank:p.rk,label:p.n,value:(p.ptar>=0?'+':'')+p.ptar.toFixed(1)})),foot:'pTAR: points per 100 possessions added vs. a typical starter'}}
    if(tpl==='rankrows')return {kind:'rankrows',kicker:'',title:'TOP 25 RANKINGS',sub:`True Adjusted Rating · ${date}`,rows:ranked.slice(0,25).map(t=>({team:t,rank:t.tarRank,label:t.name,value:t.tar.toFixed(1)})),foot:'Points per 100 possessions better than an average D-I team'};
    if(tpl==='statgrid'){const M={adjO:['ADJUSTED OFFENSE','Points scored per 100 possessions, opponent-adjusted',v=>v.toFixed(1),0],adjD:['ADJUSTED DEFENSE','Points allowed per 100 possessions (lower is better)',v=>v.toFixed(1),1],adjT:['FASTEST TEMPO','Possessions per 40 minutes',v=>v.toFixed(1),0],eFG:['EFFECTIVE FG%','Shooting efficiency counting threes as 1.5',v=>v.toFixed(1),0],dTOV:['FORCING TURNOVERS','Opponent turnover rate',v=>v.toFixed(1),0]};
      const k=sel.stat||'adjO';const [ttl,ex,fv,asc]=M[k];const L=[...rows].filter(r=>r[k]!=null).sort((a,b)=>asc?a[k]-b[k]:b[k]-a[k]).slice(0,25);
      return {kind:'statgrid',kicker:'',title:ttl,sub:`Top 25 in Division I · ${date}`,tiles:L.map((t,i)=>({team:t,value:fv(t[k]),rank:i+1})),explain:ex}}
    if(tpl==='upsetchart'){if(!games.length)return {err:'No games on the current slate.'};
      const cand=games.filter(v=>v.fp>=.55&&v.fp<=.82).sort((a,b)=>(a.fav.tarRank+a.dog.tarRank)-(b.fav.tarRank+b.dog.tarRank));const v=games.find(x=>x.key===sel.game)||cand[0];if(!v)return {err:'No favourite/underdog matchups in range today (favourite 55–82%).'};
      const pr=(k,t,low)=>{const a=rows.filter(r=>r[k]!=null).map(r=>r[k]).sort((x,y)=>low?x-y:y-x);return a.indexOf(t[k])+1};const ord=n=>n+(['th','st','nd','rd'][(n%100>10&&n%100<14)?0:(n%10<4?n%10:0)]||'th');
      const F=[['orb','dORB','Offensive rebound %','Offensive rebound % allowed','THE OFFENSIVE GLASS'],['ftr','dFTR','Free-throw rate','Free-throw rate allowed','GETTING TO THE LINE'],['eFG','dEFG','Effective FG%','Effective FG% allowed','SHOT-MAKING'],['dTOV','tov','Turnovers forced %','Own turnover %','THE TURNOVER BATTLE']];
      const D=v.dog,Fv=v.fav;const sc=([o,d])=>(rows.length-pr(o,D))+pr(d,Fv,true);const best=F.slice().sort((a,b)=>sc(b)-sc(a))[0];const [o,d,xl,yl,head]=best;
      const avg=k=>rows.reduce((a,r)=>a+(r[k]||0),0)/rows.length;const pool=ranked.slice(0,90);const pct=x=>x.toFixed(1);
      const call=t=>[`${t.tarRank<=25?'No. '+t.tarRank+' ':''}${t.name}`,`${pct(t[o])} ${xl.toLowerCase()} (${ord(pr(o,t))})`,`${pct(t[d])} ${yl.toLowerCase()} (${ord(pr(d,t,true))})`];
      return {kind:'matchup',kicker:'UPSET WATCH',title:`Upset Watch: ${D.name} vs. ${Fv.name}`,sub:`${head} · CBBQuant gives ${D.name} a ${Math.round((1-v.fp)*100)}% chance · ${date}`,
        points:[...pool.filter(t=>t!==D&&t!==Fv).map(t=>({x:t[o],y:t[d],team:t})),{x:D[o],y:D[d],team:D,hi:1,dog:1,callout:call(D)},{x:Fv[o],y:Fv[d],team:Fv,hi:1,callout:call(Fv)}],
        avgX:avg(o),avgY:avg(d),fmt:x=>x.toFixed(0),xLabel:`Offense: ${xl}`,yLabel:`Defense: ${yl}`,quads:o==='dTOV'?[['Chaos both ways',.9,.1],['Clean games',.1,.9]]:[['Strong both ways',.9,.1],['Own this edge',.9,.9,1],['Weak both ways',.1,.1]],
        explain:`Logos: the top 90 teams. Ranks out of ${rows.length}. Win chance from CBBQuant ratings.`,foot:'CBBQuant · ESPN box-score stats'}}
    if(tpl==='statposter'){if(!selP)return {err:'Loading players…'};if(fullFor(selP.pid))return {kind:'cover',kicker:'',title:'',sub:'',over:'STATS PER GAME THIS SEASON',numbers:[[selP.ppg.toFixed(1),'PPG'],[selP.rpg.toFixed(1),'RPG'],[selP.ts.toFixed(1),'TS%']],photo:fullFor(selP.pid),name:selP.n,facts:[selP.n.toUpperCase(),`${by[selP.t]?by[selP.t].name:''} · No. ${selP.rk} in CBBQuant player rankings`],foot:''};const fg=selP.efg;return {kind:'statposter',kicker:'',title:'',sub:'',over:'STATS PER GAME THIS SEASON',name:selP.n,team:by[selP.t],photo:photoFor(selP.pid),
      stats:[[selP.ppg.toFixed(1),'PPG'],[selP.rpg.toFixed(1),'RPG'],[selP.ts.toFixed(1),'TS%']],foot:`${by[selP.t]?by[selP.t].name:''} · No. ${selP.rk} in CBBQuant player rankings · ${date}`}}
    if(tpl==='performers'){const ld=ext.ld;if(!ld)return {err:'Loading leaders…'};const L=(ld.leaders||[]).filter(x=>by[x.team]).slice(0,3);if(!L.length)return {err:'No verified finals in the last 30 hours.'};
      const ln=x=>{const o=[[x.pts,'PTS'],[x.reb,'REB'],[x.ast,'AST'],[x.blk,'BLK'],[x.stl,'STL']].filter(([v])=>v>=3).sort((a,b)=>b[0]-a[0]);const top=[o[0]||[x.pts,'PTS'],...o.slice(1,3)];if(top.length<3&&x.fga)top.push([`${x.fgm}-${x.fga}`,'FG']);return top.slice(0,3).map(([v,l])=>`${typeof v==='number'?v|0:v} ${l}`)};
      return {kind:'performers',kicker:'',title:'',sub:'',rows:L.map(x=>({name:x.name,team:by[x.team],lines:ln(x),full:fullFor(x.pid),photo:photoFor(x.pid)})),foot:''}}
    if(tpl==='finalcard'){if(!perf)return {err:'Loading…'};const done=perf.games.filter(g=>g.as!=null&&by[g.a]&&by[g.b]);if(!done.length)return {err:'No verified finals yet.'};
      const g=done.find(x=>x.date+x.a+x.b===sel.recap)||[...done].sort((x,y)=>(by[x.a].tarRank+by[x.b].tarRank)-(by[y.a].tarRank+by[y.b].tarRank))[0];const A=by[g.a],B=by[g.b];
      const aw=g.as>g.bs;const Wt=aw?A:B;const lab=t=>(t.tarRank<=25?`#${t.tarRank} `:'')+t.name.toUpperCase();
      const L=aw?{team:A,score:g.as,label:lab(A)}:{team:B,score:g.bs,label:lab(B)},R_=aw?{team:B,score:g.bs,label:lab(B)}:{team:A,score:g.as,label:lab(A)};
      const fullW=P?P.rows.filter(p=>p.t===Wt.id&&fullFor(p.pid)).sort((x,y)=>(x.rk||9999)-(y.rk||9999)).map(p=>fullFor(p.pid))[0]:null;
      if(fullW&&!sel.classic){const away={team:A,score:g.as,rank:A.tarRank<=25?String(A.tarRank):''},home={team:B,score:g.bs,rank:B.tarRank<=25?String(B.tarRank):''};return {kind:'scorebar',kicker:'',title:'',sub:'',full:fullW,left:away,right:home,note:'FINAL',foot:'',lines:[`${A.name} ${g.as}, ${B.name} ${g.bs} (final)`]}}
      return {kind:'finalcard',kicker:'',title:'',sub:'',win:{team:Wt},left:L,right:R_,photo:(P?P.rows.filter(p=>p.t===Wt.id&&photoFor(p.pid)).sort((x,y)=>(x.rk||9999)-(y.rk||9999)).map(p=>photoFor(p.pid))[0]:null)||null,note:'FINAL',foot:`${g.date} · rank = CBBQuant TAR · verified final`,lines:[`${L.team.name} ${L.score}, ${R_.team.name} ${R_.score} (final)`]}}
    if(tpl==='statline'){const ld=ext.ld;if(!ld)return {err:'Loading leaders…'};const L=(ld.leaders||[]).filter(x=>by[x.team]);const x=L.find(q=>q.pid===sel.pa)||L[0];if(!x)return {err:'No verified finals in the last 30 hours.'};
      const tf=ext['tf_'+x.team];if(sel.team!==x.team)setTimeout(()=>setSel(s=>({...s,team:x.team})),0);
      let note='';if(tf&&tf.players){const g=(tf.players[String(x.pid).replace('espn:','')]||{g:[]}).g;const prev=g.filter(r=>r[0]<new Date(ld.updated).toISOString().slice(0,10)).map(r=>+r[5]||0);if(prev.length>=3&&x.pts>Math.max(...prev))note=`Season high · ${x.final}`;else note=x.final}
      const st=[[String(x.pts|0),'PTS'],[String(x.reb|0),'REB'],[String(x.ast|0),'AST']];if(x.blk>=4)st.push([String(x.blk|0),'BLK']);else if(x.stl>=4)st.push([String(x.stl|0),'STL']);
      return {kind:'statline',kicker:'',title:'',sub:'',name:x.name,team:by[x.team],photo:photoFor(x.pid),full:fullFor(x.pid),stats:st,note:note||x.final,foot:'ESPN box score · verified final'}}
    if(tpl==='top25'||tpl==='power40'){const n=tpl==='top25'?25:40;
      /* movement is shown only over a full 7-day stretch; without a snapshot from 7 days ago the tiles carry no badge */
      if(ext.wk===undefined||ext.wk===null)return null;const wk=ext.wk&&ext.wk.rows?Object.fromEntries(ext.wk.rows.map(r=>[r[0],r[3]])):null;
      const mv=t=>{if(!wk)return null;const o=wk[t.id];return !o||o>n?'NEW':o===t.tarRank?'—':(o>t.tarRank?'▲':'▼')+Math.abs(o-t.tarRank)};
      return {kind:'grid',expect:n,cols:tpl==='top25'?5:(W_>H_?8:4),kicker:'',nobrand:tpl==='top25',title:tpl==='top25'?'TOP 25 RANKINGS':'THE CBBQUANT 40',sub:`Ranked by True Adjusted Rating${wk?' · change over the last 7 days':''} · ${date}`,tiles:ranked.slice(0,n).map(t=>({team:t,rank:t.tarRank,badge:mv(t)})),foot:'Daily CBBQuant power rankings'}}
    if(tpl==='landscape'){const aO=rows.reduce((a,t)=>a+t.adjO,0)/rows.length,aD=rows.reduce((a,t)=>a+t.adjD,0)/rows.length;const net=t=>(t.adjO-aO)+(aD-t.adjD);const srt=[...rows].sort((a,b)=>net(b)-net(a));const at=k=>(net(srt[k-1])+net(srt[k]))/2;
      return {kind:'landscape',kicker:'LANDSCAPE',title:'The efficiency landscape',sub:`Offense and defense vs. the D-I average, opponent-adjusted · ${date}`,points:srt.slice(0,72).map(t=>({x:aD-t.adjD,y:t.adjO-aO,team:t})),
        tiers:[{name:'NO. 10 LEVEL',net:at(10),sub:'top-10 strength'},{name:'NO. 30 LEVEL',net:at(30),sub:'top-30 strength'},{name:'NO. 68 LEVEL',net:at(68),sub:'top-68 strength'}],
        xLabel:'Defense: points per 100 better than average →',yLabel:'Offense: points per 100 better than average →',explain:'Each dashed line is equal overall strength (offense + defense); the lines mark today\'s No. 10, No. 30 and No. 68 teams.',foot:'72 highest-rated teams'}}
    if(tpl==='topgames'){if(!games.length)return {err:'No games on the current slate.'};const top=[...games].sort((a,b)=>b.ex-a.ex).slice(0,fmt==='x'?6:10);
      return {kind:'pairs',kicker:'',title:'TOP GAMES TODAY',sub:`Ranked by CBBQuant watchability (quality + closeness) · ${date}`,side:true,pairs:top.map(v=>{const fav=v.p.m>=0?v.A:v.B;return {a:v.A,b:v.B,line1:`${fav.name} ${Math.round(Math.max(v.fp,1-v.fp)*100)}%`,line2:`${v.p.iA}-${v.p.iB} · ${v.g.time||''}`}}),foot:'Away team on the left · CBBQuant projections'}}
    if(tpl==='playercard'){if(!selP)return {err:'Loading players…'};const n=String(selP.pid).replace('espn:','');const photo=photos&&photos[n]?`social/player-index/photos/std/${n}.png`:null;
      return {kind:'statcard',kicker:`NO. ${selP.rk} PTAR`,title:'',sub:'',name:selP.n,team:by[selP.t],photo,stats:[[selP.ppg.toFixed(1),'PPG'],[selP.rpg.toFixed(1),'RPG'],[selP.apg.toFixed(1),'APG'],[selP.ts.toFixed(0)+'%','TS']],foot:`${by[selP.t]?by[selP.t].name:''} · season averages · ${date}`}}
    if(tpl==='mvm'){const L=games.filter(v=>v.hasV&&Math.abs(v.vGap)>=2).sort((a,b)=>Math.abs(b.vGap)-Math.abs(a.vGap)).slice(0,fmt==='x'?8:8);if(!L.length)return {err:'No games today with a 2+ point gap between CBBQuant and the market line.'};
      return {kind:'list',kicker:'MODEL VS. MARKET',title:'Model vs. Market',sub:`Biggest gaps between CBBQuant and the line · ${date}`,rows:L.map(v=>({team:v.vTeam,label:`${v.A.name} ${v.g.neutral?'vs.':'at'} ${v.B.name}`,sub:`CBBQuant ${v.B.name} ${sg(-v.p.m)} · Line ${sg(v.g.vs)}`,value:Math.abs(v.vGap).toFixed(1)+' pts'})),foot:'Projections, not betting advice'}}
    if(tpl==='weekend'){if(!games.length)return {err:'No games on the current slate.'};const top=[...games].sort((a,b)=>b.ex-a.ex).slice(0,8);
      return {kind:'list',kicker:'WEEKEND PREVIEW',title:'Weekend Preview',sub:`Must-watch games · CBBQuant projections · ${date}`,rows:top.map(v=>{const fav=v.p.m>=0?v.A:v.B;return {team:fav,label:`${v.A.name} ${v.g.neutral?'vs.':'at'} ${v.B.name}`,sub:`${fav.name} ${Math.round(Math.max(v.fp,1-v.fp)*100)}% · ${v.g.time||''}`,value:`${v.p.iA}-${v.p.iB}`}}),foot:'Away score first · projections from current ratings'}}
    if(tpl==='scores'){if(!games.length)return {err:'No games on today\'s slate.'};const top=[...games].sort((a,b)=>b.ex-a.ex).slice(0,fmt==='x'?8:10);
      return {kind:'list',kicker:'PROJECTIONS',title:'Predicted scores',sub:`Today's best games · ${date}`,rows:top.map(v=>{const fav=v.p.m>=0?v.A:v.B;return {team:fav,label:`${v.A.name} ${v.g.neutral?'vs.':'at'} ${v.B.name}`,sub:`${fav.name} ${Math.round(Math.max(v.fp,1-v.fp)*100)}% to win`,value:`${v.p.iA}-${v.p.iB}`}}),foot:'Away score first · CBBQuant projections'}}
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
  }catch(e){return {err:'Could not build this graphic: '+e.message}}},[tpl,fmt,sel,rows,P,ph,h,perf,photos,data,ext]);
  useEffect(()=>{window.__studio={ready:false,err:spec&&spec.err||null};if(spec&&!spec.err&&cv.current)drawStudio(cv.current,spec,fmt).then(ok=>{if(!ok)return;window.__studio={ready:true,png:cv.current.toDataURL('image/png'),captions:captionsFor(tpl,spec),tpl,fmt,title:spec.title,qa:STUDIO_QA}})},[spec,fmt]);
  const cap=captionsFor(tpl,spec);
  const exportPng=()=>{cv.current.toBlob(b=>{const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download=`cbbquant-${tpl}-${fmt}-${isoDay(ctDate())}.png`;a.click();setMsg('Downloaded.')},'image/png')};
  const pick=(k,opts)=>html`<select value=${sel[k]||''} onChange=${e=>setSel({...sel,[k]:e.target.value})} className="h-10 px-2 rounded-lg bg-panel border border-line text-sm max-w-[260px]">${opts}</select>`;
  const pl=P?P.rows.filter(p=>p.rk).sort((a,b)=>a.rk-b.rk).slice(0,400):[];
  return html`<div className="grid gap-4"><div><h1 className="text-2xl font-semibold">Content Studio</h1><div className="text-sm text-mute">Internal tool. Pick a template and format; every number comes from today's verified CBBQuant data. Player photos appear only when owner-approved; otherwise team logos are used.</div></div>
   <div className="flex flex-wrap gap-2 items-center"><select value=${tpl} onChange=${e=>setTpl(e.target.value)} className="h-10 px-2 rounded-lg bg-panel border border-line text-sm">${STUDIO_T.map(([k,l])=>html`<option key=${k} value=${k}>${l}</option>`)}</select>
    <div className="flex rounded-lg border border-line overflow-hidden text-sm">${Object.entries(FMTS).map(([k,[,, l]])=>html`<button key=${k} onClick=${()=>setFmt(k)} className=${'px-3 h-10 '+(fmt===k?'bg-panel2 text-hoop':'text-mute')}>${l}</button>`)}</div>
    ${['eff','tempo','sos','teamprog','tpctl','twins'].includes(tpl)&&pick('team',ranked.map(t=>html`<option key=${t.id} value=${t.id}>${t.tarRank}. ${t.name}</option>`))}
    ${tpl==='eff'&&pick('conf',[html`<option key="" value="">Power 6</option>`,html`<option key="top68" value="top68">Top 68</option>`,...[...new Set(rows.map(r=>r.conf).filter(Boolean))].sort().map(c=>html`<option key=${c} value=${c}>${c}</option>`)])}
    ${tpl==='statgrid'&&pick('stat',[['adjO','Adjusted offense'],['adjD','Adjusted defense'],['adjT','Tempo'],['eFG','Effective FG%'],['dTOV','Forcing turnovers']].map(([k,l])=>html`<option key=${k} value=${k}>${l}</option>`))}
    ${tpl==='upsetchart'&&pick('game',games.map(v=>html`<option key=${v.key} value=${v.key}>${v.A.name} at ${v.B.name}</option>`))}
    ${tpl==='finalcard'&&perf&&pick('recap',perf.games.filter(g=>g.as!=null&&by[g.a]&&by[g.b]).map(g=>html`<option key=${g.date+g.a+g.b} value=${g.date+g.a+g.b}>${g.date} ${by[g.a].name} at ${by[g.b].name}</option>`))}
    ${tpl==='statline'&&ext.ld&&pick('pa',(ext.ld.leaders||[]).map(x=>html`<option key=${x.pid} value=${x.pid}>${x.name} · ${x.pts|0} pts</option>`))}
    ${['usage','pprog','rolling','pctl','playercard','statposter'].includes(tpl)&&pick('pa',pl.map(p=>html`<option key=${p.pid} value=${p.pid}>${p.rk}. ${p.n}</option>`))}
    ${tpl==='event'&&ext.evq&&pick('ev',Object.values(ext.evq.events||{}).sort((a,b)=>b.significance-a.significance).map(e=>html`<option key=${e.id} value=${e.id}>${e.significance} · ${e.headline} ${e.why.slice(0,50)}</option>`))}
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
