#!/usr/bin/env node
/* HoopsQuant updater.
   Usage: node update.js <rawDir> <profiles.json> <out data.json> [asOf label]
   rawDir holds CSV files with a header row; team names must not contain commas.
     off.csv, def.csv      team,season,last3,home,away   (points per possession, e.g. 1.142)
     poss.csv              team,season                   (possessions per game)
     efg.csv opp3.csv oppft.csv tov.csv orb.csv ftr.csv defg.csv dtov.csv dorb.csv dftr.csv   team,season (percent)
     sos.csv               team,wins,losses,rating
     games.csv             away,home,neutral,time,arena  (today's D-I schedule; neutral 1/0; time free text; arena optional) optional
     results.csv           away,home,away_score,home_score (yesterday's finals) optional
     vegas.csv             away,home,home_spread,total   (market lines for today's games, home_spread negative = home favored) optional
   Optional 5th arg: previous data.json (carries rank history, grades yesterday's picks).
   Required: off, def, poss, sos. Everything else is optional and falls back to profile or league-average estimates. */
const fs = require('fs'), path = require('path');
const [rawDir, profPath, outPath, asOfArg, prevPath] = process.argv.slice(2);
if (!rawDir || !profPath || !outPath) { console.error('usage: node update.js <rawDir> <profiles.json> <out.json> [asOf]'); process.exit(2); }
const norm = s => String(s).toLowerCase().replace(/&/g, 'and').replace(/\bstate\b/g, 'st').replace(/\bsaint\b/g, 'st').replace(/[^a-z0-9]/g, '');
const num = x => { const v = parseFloat(String(x).replace('%', '').trim()); return Number.isFinite(v) ? v : null; };
function readCsv(name) {
  const f = path.join(rawDir, name + '.csv');
  if (!fs.existsSync(f)) return null;
  const lines = fs.readFileSync(f, 'utf8').split(/\r?\n/).map(l => l.trim()).filter(Boolean);
  const m = {};
  for (const l of lines.slice(1)) { const p = l.split(','); if (p.length < 2) continue; m[norm(p[0])] = { name: p[0].trim(), v: p.slice(1).map(num) }; }
  return Object.keys(m).length ? m : null;
}
const T = {}; for (const k of ['off','def','poss','sos','efg','opp3','oppft','tov','orb','ftr','defg','dtov','dorb','dftr']) T[k] = readCsv(k);
for (const k of ['off','def','poss','sos']) if (!T[k]) { console.error('missing required table ' + k); process.exit(1); }
const profiles = JSON.parse(fs.readFileSync(profPath, 'utf8'));
const P = {}; for (const [k, v] of Object.entries(profiles)) { P[norm(k)] = v; for (const a of v.aliases || []) P[norm(a)] = v; }
const eff = x => x == null ? null : (x < 3 ? x * 100 : x);           // 1.142 -> 114.2
const pc = x => x == null ? null : (x <= 1 ? x * 100 : x);            // .552 -> 55.2
const get = (k, key, i = 0) => T[k] && T[k][key] ? T[k][key].v[i] : null;
const DEF = { tov: 16.5, orb: 30, ftr: 33, dEFG: 50, dTOV: 16.5, dORB: 30, dFTR: 33, cont: 50, bench: 11, zone: .05, vsZone: 0, press: .05, pressTOV: 18, late: .80, arena: 'Home arena', tz: null, elev: 500, hca: 3.2, conf: '' };
const slug = s => String(s).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
const palette = ['#4a86e8','#e0485f','#2fd27a','#ff9a3c','#b07cf0','#3fc1c9','#e6c34a','#e06fb0','#8fb0d9','#c97b4a'];
/* early-season shrinkage: games/(games+5) of the observed gap from league average is kept */
const shrink = (w, l) => { const g = (w || 0) + (l || 0); return g / (g + 5); };
/* official primary campus colors (the page lightens dark ones for legibility) */
const COLORS = {"Boston College":"#8A100B","California":"#003262","Clemson":"#F56600","Duke":"#003087","Florida St":"#782F40","Georgia Tech":"#B3A369","Louisville":"#AD0000","Miami":"#F47321","NC State":"#CC0000","North Carolina":"#7BAFD4","Notre Dame":"#0C2340","Pittsburgh":"#003594","SMU":"#CC0035","Stanford":"#8C1515","Syracuse":"#F76900","Virginia":"#E57200","Virginia Tech":"#861F41","Wake Forest":"#9E7E38","Illinois":"#E84A27","Indiana":"#990000","Iowa":"#FFCD00","Maryland":"#E03A3E","Michigan":"#FFCB05","Michigan St":"#18453B","Minnesota":"#7A0019","Nebraska":"#E41C38","Northwestern":"#4E2A84","Ohio St":"#BB0000","Oregon":"#154733","Penn St":"#041E42","Purdue":"#CFB991","Rutgers":"#CC0033","UCLA":"#2D68C4","USC":"#990000","Washington":"#4B2E83","Wisconsin":"#C5050C","Arizona":"#CC0033","Arizona St":"#8C1D40","Baylor":"#154734","BYU":"#002E5D","Cincinnati":"#E00122","Colorado":"#CFB87C","Houston":"#C8102E","Iowa St":"#C8102E","Kansas":"#0051BA","Kansas St":"#512888","Oklahoma St":"#FF7300","TCU":"#4D1979","Texas Tech":"#CC0000","UCF":"#BA9B37","Utah":"#CC0000","West Virginia":"#EAAA00","Butler":"#13294B","UConn":"#000E2F","Creighton":"#005CA9","DePaul":"#005EB8","Georgetown":"#041E42","Marquette":"#003366","Providence":"#000000","St John's":"#BA0C2F","Seton Hall":"#004488","Villanova":"#00205B","Xavier":"#0C2340","Alabama":"#9E1B32","Arkansas":"#9D2235","Auburn":"#E87722","Florida":"#0021A5","Georgia":"#BA0C2F","Kentucky":"#0033A0","LSU":"#461D7C","Mississippi":"#CE1126","Mississippi St":"#660000","Missouri":"#F1B82D","Oklahoma":"#841617","South Carolina":"#73000A","Tennessee":"#FF8200","Texas":"#BF5700","Texas A&M":"#500000","Vanderbilt":"#CFAE70","Boise St":"#0033A0","Colorado St":"#1E4D2B","Fresno St":"#DB0032","Gonzaga":"#041E42","Oregon St":"#DC4405","San Diego St":"#A6192E","Texas St":"#501214","Utah St":"#0F2439","Washington St":"#981E32","Saint Mary's":"#06315B","Saint Louis":"#003DA5"};
const COLOR_BY = {}; for (const [n, c] of Object.entries(COLORS)) COLOR_BY[norm(n)] = c;
/* 2026-27 power-conference membership (P6 = ACC, Big Ten, Big 12, Big East, SEC, Pac-12) */
const CONF = {"ACC":["Boston College","California","Clemson","Duke","Florida St","Georgia Tech","Louisville","Miami","NC State","North Carolina","Notre Dame","Pittsburgh","SMU","Stanford","Syracuse","Virginia","Virginia Tech","Wake Forest"],"B10":["Illinois","Indiana","Iowa","Maryland","Michigan","Michigan St","Minnesota","Nebraska","Northwestern","Ohio St","Oregon","Penn St","Purdue","Rutgers","UCLA","USC","Washington","Wisconsin"],"B12":["Arizona","Arizona St","Baylor","BYU","Cincinnati","Colorado","Houston","Iowa St","Kansas","Kansas St","Oklahoma St","TCU","Texas Tech","UCF","Utah","West Virginia"],"BE":["Butler","UConn","Creighton","DePaul","Georgetown","Marquette","Providence","St John's","Seton Hall","Villanova","Xavier"],"SEC":["Alabama","Arkansas","Auburn","Florida","Georgia","Kentucky","LSU","Mississippi","Mississippi St","Missouri","Oklahoma","South Carolina","Tennessee","Texas","Texas A&M","Vanderbilt"],"P12":["Boise St","Colorado St","Fresno St","Gonzaga","Oregon St","San Diego St","Texas St","Utah St","Washington St"]};
const CONF_BY = {}; for (const [c, list] of Object.entries(CONF)) for (const n of list) CONF_BY[norm(n)] = c;
const teams = [];
for (const [key, o] of Object.entries(T.off)) {
  const O = eff(o.v[0]), D = eff(get('def', key)), Pz = get('poss', key), sosRow = T.sos[key];
  if (O == null || D == null || Pz == null || !sosRow) continue;
  const [W, L, s] = sosRow.v; const pf = P[key] || {}; const est = [];
  const pick = (k, tab, conv = pc) => { const v = conv(get(tab, key)); if (v != null) return v; est.push(k); return pf[k] != null ? pf[k] : DEF[k]; };
  const adj = 0.5 * (s || 0) * 100 / Pz;
  const eFG = pc(get('efg', key)) ?? pf.eFG ?? 51;
  const l3O = eff(get('off', key, 1)), l3D = eff(get('def', key, 1));
  const g = (W || 0) + (L || 0), py = O ** 11.5 / (O ** 11.5 + D ** 11.5);
  const t = {
    id: pf.id || slug(o.name), name: pf.name || o.name, conf: CONF_BY[key] || pf.conf || DEF.conf,
    color: COLOR_BY[key] || pf.color || palette[[...key].reduce((a, c) => a + c.charCodeAt(0), 0) % palette.length],
    adjO: +(104.5 + (O + adj / 2 - 104.5) * shrink(W, L)).toFixed(1), adjD: +(104.5 + (D - adj / 2 - 104.5) * shrink(W, L)).toFixed(1), adjT: Pz,
    eFG, xEFG: +(52 + (eFG - 52) * 0.55).toFixed(1),
    tov: pick('tov', 'tov'), orb: pick('orb', 'orb'), ftr: pick('ftr', 'ftr'),
    dEFG: pick('dEFG', 'defg'), dTOV: pick('dTOV', 'dtov'), dORB: pick('dORB', 'dorb'), dFTR: pick('dFTR', 'dftr'),
    opp3P: pc(get('opp3', key)) ?? 33, oppFT: pc(get('oppft', key)) ?? 71.5,
    luck: g ? +((W / g) - py).toFixed(3) : 0, sos: s ?? 0,
    form: l3O != null && l3D != null ? +((l3O - l3D) - (O - D)).toFixed(1) : 0,
    w: W ?? 0, l: L ?? 0
  };
  for (const k of ['cont','bench','zone','vsZone','press','pressTOV','late','arena','tz','elev','hca']) { t[k] = pf[k] != null ? pf[k] : DEF[k]; if (!['arena','tz','elev','hca'].includes(k)) est.push(k); }
  est.push('xEFG'); t.est = [...new Set(est)]; t.profiled = !!(P[key] && P[key].arena);
  teams.push(t);
}
const mean = a => a.reduce((s, x) => s + x, 0) / a.length;
if (teams.length < 20) { console.error('only ' + teams.length + ' teams parsed; refusing to write'); process.exit(1); }
const league = { eff: +mean(teams.map(t => (t.adjO + t.adjD) / 2)).toFixed(1), t: +mean(teams.map(t => t.adjT)).toFixed(1),
  p3: +mean(teams.map(t => t.opp3P)).toFixed(1), ft: +mean(teams.map(t => t.oppFT)).toFixed(1) };

/* ---- TAR with default weights (same formulas as the page) ---- */
const LGv = { ...league, late: .8, bench: 11, G: 8, sigma: 11.2 };
for (const t of teams) {
  const al = -.5 * (t.eFG - t.xEFG) * .95 - .6 * (LGv.p3 - t.opp3P) * 1.1 - .8 * (LGv.ft - t.oppFT) * .2
    + ((1 - t.cont / 100) - .55) * 4 * Math.exp(-LGv.G / 14) - .12 * (t.bench - LGv.bench) + .1 * (t.late - LGv.late) * 100;
  t.tar0 = +(t.adjO - t.adjD + al).toFixed(2);
}
[...teams].sort((a, b) => b.tar0 - a.tar0).forEach((t, i) => t.rank0 = i + 1);
const byKey = {}; for (const t of teams) { byKey[norm(t.name)] = t; byKey[t.id.replace(/-/g, '')] = t; }
const ALIAS = { olemiss: 'mississippi', uconn: 'uconn', connecticut: 'uconn', ncstate: 'ncst', northcarolinast: 'ncst', unc: 'northcarolina', lsu: 'lsu', vcu: 'vcu', smu: 'smu', ucf: 'ucf', usc: 'usc', byu: 'byu', tcu: 'tcu', utep: 'utep', unlv: 'unlv', miamifl: 'miami', miamioh: 'miamioh', pitt: 'pittsburgh', umass: 'umass', massachusetts: 'umass', stmarysca: 'stmarys', loyolachicago: 'loyolachi', southerncalifornia: 'usc' };
const find = n => { const k = norm(n); return byKey[k] || byKey[ALIAS[k]] || byKey[k.replace(/university|univ/g, '')] || null; };
const Phi = z => { const t = 1 / (1 + .3275911 * Math.abs(z / Math.SQRT2)); const y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - .284496736) * t + .254829592) * t * Math.exp(-(z * z) / 2); return .5 * (1 + (z >= 0 ? y : -y)); };
const AL = t => ({ shot: -.5 * (t.eFG - t.xEFG) * .95, d3: -.6 * (LGv.p3 - t.opp3P) * 1.1, dft: -.8 * (LGv.ft - t.oppFT) * .2,
  chem: ((1 - t.cont / 100) - .55) * 4 * Math.exp(-LGv.G / 14), depth: -.12 * (t.bench - LGv.bench), late: .1 * (t.late - LGv.late) * 100 });
const tipHour = s => { const m = /(\d{1,2})(?::\d\d)?\s*(a|p)/i.exec(s || ''); if (!m) return null; let h = +m[1] % 12; if (/p/i.test(m[2])) h += 12; return h; };
const travel = (X, site, tipET) => { if (X.tz == null || site.tz == null) return 0; let c = 0; const dz = Math.abs(site.tz - X.tz); c -= .5 * dz;
  if (tipET != null) { const local = tipET + (site.tz + 5), body = local + (X.tz - site.tz); c += body < 12 ? Math.max(-3, -(12 - body) * .7) : body > 22 ? -(body - 22) * .5 : 0; }
  if ((site.elev || 0) > 4000 && (X.elev || 0) < 3000) c -= .8 + .9 * (site.elev - 4000) / 1000; return c; };
const snap = (a, h, neutral, time) => {
  const k = a.adjT * h.adjT / LGv.t / 100, fa = AL(a), fh = AL(h), f = {};
  for (const x of ['shot', 'd3', 'dft', 'chem', 'depth', 'late']) f[x] = +((fh[x] - fa[x]) * k).toFixed(2);
  f.home = neutral ? 0 : +(h.hca - 3.2).toFixed(2);
  const tip = tipHour(time); const site = neutral ? { tz: null } : { tz: h.tz, elev: h.elev };
  f.travel = +(-(travel(a, site, tip)) * k).toFixed(2);
  const tm = ((h.adjO - h.adjD) - (a.adjO - a.adjD)) * k + (neutral ? 0 : 3.2);
  const m = tm + Object.values(f).reduce((x, y) => x + y, 0);
  const tt = ((h.adjO + a.adjD - LGv.eff) + (a.adjO + h.adjD - LGv.eff)) * k;
  return { m: +m.toFixed(1), tm: +tm.toFixed(1), tt: +tt.toFixed(1), wp: +Phi(m / LGv.sigma).toFixed(3), f };
};
const pick = (a, h, neutral, time) => snap(a, h, neutral, time);
const readRows = name => { const f = path.join(rawDir, name + '.csv'); if (!fs.existsSync(f)) return []; return fs.readFileSync(f, 'utf8').split(/\r?\n/).map(l => l.trim()).filter(Boolean).slice(1).map(l => l.split(',').map(x => x.trim())); };
const games = []; let unmatched = 0;
for (const [aw, hm, neu, time, arena] of readRows('games')) { const a = find(aw), h = find(hm); if (!a || !h) { unmatched++; continue; } const nz = neu === '1' || /^(true|y|yes)$/i.test(neu || ''); games.push({ a: a.id, b: h.id, neutral: nz, time: time || '', arena: arena || '', ...pick(a, h, nz, time) }); }
for (const [aw, hm, sp, tot] of readRows('vegas')) { const a = find(aw), h = find(hm); if (!a || !h) continue; const g = games.find(x => x.a === a.id && x.b === h.id) || games.find(x => x.a === h.id && x.b === a.id); if (!g) continue;
  const swap = g.a !== a.id; const v = parseFloat(sp), t = parseFloat(tot); if (Number.isFinite(v)) g.vs = swap ? -v : v; if (Number.isFinite(t)) g.vt = t; }
let prev = null; try { if (prevPath && fs.existsSync(prevPath)) prev = JSON.parse(fs.readFileSync(prevPath, 'utf8')); } catch (e) { prev = null; }
const asOf = asOfArg || new Date().toISOString().slice(0, 10);
const prevById = {}; for (const t of (prev && prev.teams) || []) prevById[t.id] = t;
for (const t of teams) {
  const p = prevById[t.id]; let h = (p && Array.isArray(p.hist)) ? p.hist.slice() : [];
  if (h.length && h[h.length - 1][0] === asOf) h.pop();
  h.push([asOf, t.rank0, t.tar0]); t.hist = h.slice(-45);
  t.prevRank = p && h.length > 1 ? h[h.length - 2][1] : null;
}
/* grade yesterday's picks */
let record = (prev && prev.record) || { w: 0, l: 0, days: [] }; let last = null;
const res = readRows('results');
if (prev && Array.isArray(prev.games) && prev.games.length && res.length && !(record.days.length && record.days[record.days.length - 1].d === prev.asOf)) {
  const out = [];
  for (const [aw, hm, as, hs] of res) {
    const a = find(aw), h = find(hm); if (!a || !h) continue;
    const g = prev.games.find(x => (x.a === a.id && x.b === h.id) || (x.a === h.id && x.b === a.id)); if (!g) continue;
    const homeWon = (g.b === h.id ? +hs > +as : +as > +hs); const ok = (g.m >= 0) === homeWon;
    out.push({ a: g.a, b: g.b, as: g.b === h.id ? +as : +hs, bs: g.b === h.id ? +hs : +as, m: g.m, wp: g.wp, ok });
  }
  if (out.length) { const w = out.filter(x => x.ok).length; record = { w: record.w + w, l: record.l + out.length - w, days: [...record.days, { d: prev.asOf, w, l: out.length - w }].slice(-60) }; last = { d: prev.asOf, games: out }; }
} else if (prev && prev.last) last = prev.last;
/* finals for client-side grading, and the public pre-tip ledger */
const finals = []; for (const [aw, hm, as, hs] of res) { const a = find(aw), h = find(hm); if (a && h && Number.isFinite(+as) && Number.isFinite(+hs)) finals.push({ a: a.id, b: h.id, as: +as, bs: +hs }); }
let ledger = (prev && Array.isArray(prev.ledger)) ? prev.ledger.slice() : [];
if (prev && Array.isArray(prev.games) && !(ledger.length && ledger.some(x => x.d === prev.asOf))) {
  for (const g of prev.games) { const r = finals.find(x => (x.a === g.a && x.b === g.b) || (x.a === g.b && x.b === g.a)); if (!r) continue;
    const sw = r.a !== g.a; ledger.push({ d: prev.asOf, a: g.a, b: g.b, n: g.neutral ? 1 : 0, vs: g.vs ?? null, vt: g.vt ?? null, m: g.m, tm: g.tm, tt: g.tt, f: g.f || {}, as: sw ? r.bs : r.as, bs: sw ? r.as : r.bs }); }
}
ledger = ledger.slice(-5000);
const missing = Object.keys(profiles).filter(k => !teams.some(t => t.profiled && (norm(k) === norm(t.name) || t.id === profiles[k].id)));
const out = { asOf, games, record, last, finals, ledger, source: 'TeamRankings.com (scraped daily); estimates flagged per team in "est"', league, count: teams.length, teams };
fs.writeFileSync(outPath, JSON.stringify(out));
console.log(`wrote ${teams.length} teams to ${outPath}; league ${JSON.stringify(league)}; profiled teams not matched: ${missing.join(', ') || 'none'}; games ${games.length} (unmatched ${unmatched}, with lines ${games.filter(g => g.vs != null).length}); ledger ${ledger.length}; graded ${last && last.d === (prev && prev.asOf) ? last.games.length : 0}`);
