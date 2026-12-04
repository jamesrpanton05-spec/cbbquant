#!/usr/bin/env node
/* CBBQuant player builder.
   Usage: node players.js <players.csv> <data.json> <out players.json> [injuries.csv] [prev-season players.csv]
   players.csv   BartTorvik player season stats (barttorvik.com/getadvstats.php?year=YYYY&csv=1). Header row optional.
   data.json     today's team file from update.js (team ids, SOS, pace).
   injuries.csv  team,player,status,note,updated   status = OUT | DOUBTFUL | QUESTIONABLE | GTD   (optional)
   prev csv      last season's BartTorvik file, used only to spot transfers (optional)
   Writes a compact players.json that the site lazy-loads. Never touches data.json or CNAME.
   If the input fails sanity checks the script exits non-zero and writes nothing, so the site keeps yesterday's file. */
const fs = require('fs');
const [csvPath, dataPath, outPath, injPath, prevPath] = process.argv.slice(2);
if (!csvPath || !dataPath || !outPath) { console.error('usage: node players.js <players.csv> <data.json> <out.json> [injuries.csv] [prev.csv]'); process.exit(2); }

const norm = s => String(s).toLowerCase().replace(/&/g, 'and').replace(/\./g, '').replace(/\bstate\b/g, 'st').replace(/\bsaint\b/g, 'st').replace(/[^a-z0-9]/g, '');
/* BartTorvik spelling -> the TeamRankings spelling used in data.json (keys and values normalized) */
const ALIAS = {"abilenechristian": "ablchristian", "appalachianst": "appst", "arkansaspinebluff": "arpinebluff", "bethunecookman": "bethune", "bostonuniversity": "bostonu", "calstbakersfield": "csbakersfield", "calstfullerton": "csfullerton", "calstnorthridge": "csnorthridge", "centralarkansas": "carkansas", "centralconnecticut": "cconnecticut", "centralmichigan": "cmichigan", "charlestonsouthern": "charlestonso", "coastalcarolina": "coastalcar", "eastcarolina": "ecarolina", "easttennesseest": "etennesseest", "easttexasaandm": "etexasaandm", "easternillinois": "eillinois", "easternkentucky": "ekentucky", "easternmichigan": "emichigan", "easternwashington": "ewashington", "fairleighdickinson": "fdickinson", "floridagulfcoast": "fgcu", "georgewashington": "gwashington", "georgiasouthern": "georgiaso", "gramblingst": "grambling", "houstonchristian": "houchristian", "jamesmadison": "jmadison", "louisianamonroe": "ulmonroe", "loyolachicago": "loyolachi", "loyolamarymount": "loyolamymt", "marylandeasternshore": "marylandes", "mcneesest": "mcneese", "miamifl": "miami", "middletennessee": "middletenn", "mississippivalleyst": "missvalleyst", "mountstmarys": "mtstmarys", "nebraskaomaha": "omaha", "neworleans": "lsuneworleans", "nichollsst": "nicholls", "northalabama": "nalabama", "northcarolinaaandt": "ncaandt", "northcarolinacentral": "nccentral", "northdakotast": "ndakotast", "northflorida": "nflorida", "northtexas": "ntexas", "northernarizona": "narizona", "northerncolorado": "ncolorado", "northernillinois": "nillinois", "northerniowa": "niowa", "northernkentucky": "nkentucky", "northwesternst": "nwst", "prairieviewaandm": "prairieview", "purduefortwayne": "purduefw", "siuedwardsville": "siuedward", "samhoustonst": "samhouston", "southalabama": "salabama", "southcarolinast": "scarolinast", "southdakotast": "sdakotast", "southflorida": "sflorida", "southeastmissourist": "semissourist", "southeasternlouisiana": "selouisiana", "southernillinois": "sillinois", "southernindiana": "sindiana", "southernutah": "sutah", "stephenfaustin": "sfaustin", "tennesseemartin": "utmartin", "tennesseetech": "tenntech", "texasaandmcorpuschris": "texasaandmcc", "texassouthern": "texasso", "ucsandiego": "ucsd", "ucsantabarbara": "ucsb", "uncasheville": "ncasheville", "uncgreensboro": "ncgreensboro", "uncwilmington": "ncwilmington", "uscupstate": "scupstate", "utriograndevalley": "utriogrande", "westflorida": "wflorida", "westgeorgia": "wgeorgia", "westerncarolina": "wcarolina", "westernillinois": "willinois", "westernkentucky": "wkentucky", "westernmichigan": "wmichigan", "connecticut": "uconn", "fiu": "floridaintl", "massachusetts": "umass", "mississippi": "olemiss", "umkc": "kansascity"};

/* ---- CSV ---- */
function parseCsv(txt) {
  const rows = []; let row = [], f = '', q = false;
  for (let i = 0; i < txt.length; i++) { const c = txt[i];
    if (q) { if (c === '"') { if (txt[i + 1] === '"') { f += '"'; i++ } else q = false } else f += c }
    else if (c === '"') q = true; else if (c === ',') { row.push(f); f = '' } else if (c === '\n' || c === '\r') { if (c === '\r' && txt[i + 1] === '\n') i++; row.push(f); f = ''; if (row.length > 1) rows.push(row); row = [] } else f += c }
  if (f || row.length) { row.push(f); if (row.length > 1) rows.push(row) }
  return rows;
}
/* BartTorvik getadvstats column order (no header). Verified against a live file before first deploy;
   validate() below refuses to run if the columns ever shift. */
const COL = { name: 0, team: 1, conf: 2, gp: 3, min: 4, ortg: 5, usg: 6, efg: 7, ts: 8, orb: 9, drb: 10, ast: 11, tov: 12, ftm: 13, fta: 14, ftp: 15,
  p2m: 16, p2a: 17, p2p: 18, p3m: 19, p3a: 20, p3p: 21, blk: 22, stl: 23, ftr: 24, yr: 25, ht: 26, num: 27, year: 31, pid: 32,
  rimm: 36, rima: 37, midm: 38, mida: 39, drtg: 46, bpm: 50, obpm: 51, dbpm: 52, mpg: 54, rpg: 59, apg: 60, ppg: 63 };
const HEADER = { player_name: 'name', team: 'team', conf: 'conf', GP: 'gp', Min_per: 'min', ORtg: 'ortg', usg: 'usg', eFG: 'efg', TS_per: 'ts', ORB_per: 'orb', DRB_per: 'drb', AST_per: 'ast', TO_per: 'tov',
  FTM: 'ftm', FTA: 'fta', FT_per: 'ftp', twoPM: 'p2m', twoPA: 'p2a', twoP_per: 'p2p', TPM: 'p3m', TPA: 'p3a', TP_per: 'p3p', blk_per: 'blk', stl_per: 'stl', ftr: 'ftr', yr: 'yr', ht: 'ht', num: 'num', year: 'year', pid: 'pid',
  rimmade: 'rimm', 'rimmade+rimmiss': 'rima', midmade: 'midm', 'midmade+midmiss': 'mida', drtg: 'drtg', bpm: 'bpm', obpm: 'obpm', dbpm: 'dbpm', mp: 'mpg', treb: 'rpg', ast: 'apg', pts: 'ppg' };
const ROLES = /^(Pure PG|Scoring PG|Combo G|Wing G|Wing F|Stretch 4|PF\/C|C)$/;
const n = v => { const x = parseFloat(v); return Number.isFinite(x) ? x : null };
function readPlayers(file) {
  const rows = parseCsv(fs.readFileSync(file, 'utf8'));
  let map = COL, body = rows;
  if (rows[0] && rows[0].includes('player_name')) { map = {}; rows[0].forEach((h, i) => { if (HEADER[h]) map[HEADER[h]] = i }); body = rows.slice(1) }
  return body.map(r => { const o = {}; for (const [k, i] of Object.entries(map)) o[k] = ['name', 'team', 'conf', 'yr', 'ht', 'pid'].includes(k) ? (r[i] || '').trim() : n(r[i]);
    o.role = r.find(c => ROLES.test(String(c).trim())) || ''; return o });
}
function validate(P) {
  const bad = []; const s = P.slice(0, 400);
  const frac = f => s.filter(f).length / s.length;
  if (P.length < 1500) bad.push(`only ${P.length} rows`);
  if (frac(p => p.min != null && p.min >= 0 && p.min <= 100) < .95) bad.push('Min% column out of range');
  if (frac(p => p.efg == null || (p.efg >= 0 && p.efg <= 150)) < .95) bad.push('eFG column out of range');
  if (frac(p => p.usg == null || (p.usg >= 0 && p.usg <= 60)) < .95) bad.push('usage column out of range');
  if (frac(p => /^(Fr|So|Jr|Sr|Gr)$/.test(p.yr)) < .8) bad.push('class column not found');
  if (frac(p => p.bpm == null || Math.abs(p.bpm) < 40) < .95) bad.push('BPM column out of range');
  if (frac(p => p.role) < .5) bad.push('position role not found');
  return bad;
}

/* ---- load ---- */
const data = JSON.parse(fs.readFileSync(dataPath, 'utf8'));
const teams = data.teams; const byNorm = {};
for (const t of teams) { byNorm[norm(t.name)] = t; byNorm[norm(t.id)] = t }
const findTeam = name => { const k = norm(name); return byNorm[k] || byNorm[ALIAS[k]] || null };
const P = readPlayers(csvPath);
const problems = validate(P);
if (problems.length) { console.error('players.csv failed sanity checks: ' + problems.join('; ')); process.exit(1) }

/* ---- league baselines ---- */
const sum = (a, f) => a.reduce((s, x) => s + (f(x) || 0), 0);
const lg3 = sum(P, p => p.p3m) / Math.max(1, sum(P, p => p.p3a));
const lgFT = sum(P, p => p.ftm) / Math.max(1, sum(P, p => p.fta));
const lgRim = sum(P, p => p.rimm) / Math.max(1, sum(P, p => p.rima));
const lgMid = sum(P, p => p.midm) / Math.max(1, sum(P, p => p.mida));
const sosM = teams.reduce((s, t) => s + t.sos, 0) / teams.length;
const sosSD = Math.sqrt(teams.reduce((s, t) => s + (t.sos - sosM) ** 2, 0) / teams.length) || 1;
const starters = P.filter(p => p.min >= 60 && p.bpm != null).map(p => p.bpm).sort((a, b) => a - b);
const starterBase = starters.length ? starters[Math.floor(starters.length / 2)] : 0;

/* ---- transfers (optional) ---- */
const prevTeam = {};
if (prevPath && fs.existsSync(prevPath)) for (const p of readPlayers(prevPath)) if (p.pid) prevTeam[p.pid] = norm(p.team);

/* ---- injuries (optional, maintained by hand or by the daily task) ---- */
const inj = {};
if (injPath && fs.existsSync(injPath)) {
  const rows = parseCsv(fs.readFileSync(injPath, 'utf8')); const body = rows[0] && /team/i.test(rows[0][0]) ? rows.slice(1) : rows;
  for (const [team, player, status, note, upd] of body) { if (String(team || '').trim().startsWith('#')) continue; const s = String(status || '').trim().toUpperCase(); if (!/^(OUT|DOUBTFUL|QUESTIONABLE|GTD)$/.test(s)) continue;
    const t = findTeam(team); inj[(t ? t.id : norm(team)) + '|' + norm(player)] = { s, note: (note || '').trim(), upd: (upd || '').trim() } }
}

/* ---- per-player metrics ---- */
const pos = r => /PG|Combo G|Wing G/.test(r) ? 'G' : /Wing F|Stretch 4/.test(r) ? 'W' : /PF\/C|^C$/.test(r) ? 'B' : '';
const r1 = x => x == null ? null : Math.round(x * 10) / 10;
const out = [];
for (const p of P) {
  const t = findTeam(p.team); if (!t || p.min == null || p.gp == null) continue;
  const games = (t.w || 0) + (t.l || 0);
  const pace = t.adjT || 70, mpg = p.mpg || p.min / 100 * 40;
  const onPoss = Math.max(1, mpg / 40 * pace);                                  // team possessions he is on the floor per game
  const p3a = (p.p3a || 0) / Math.max(1, p.gp), fta = (p.fta || 0) / Math.max(1, p.gp);
  // shot-making regression: shrink 3P% and FT% toward D-I average (prior of 150 and 60 attempts)
  const x3 = ((p.p3m || 0) + lg3 * 150) / ((p.p3a || 0) + 150), xft = ((p.ftm || 0) + lgFT * 60) / ((p.fta || 0) + 60);
  const luck3 = p.p3a ? ((p.p3m / p.p3a) - x3) * 3 * p3a : 0, luckFT = p.fta ? ((p.ftm / p.fta) - xft) * fta : 0;
  const luck100 = (luck3 + luckFT) / onPoss * 100;
  const sosAdj = Math.max(-2.5, Math.min(2.5, .9 * (t.sos - sosM) / sosSD));
  const shr = (mpg * p.gp) / (mpg * p.gp + 100);
  const ptar = shr * ((p.bpm ?? 0) - starterBase + sosAdj - .5 * luck100);
  // expected eFG from shot locations (rim / mid / three) at D-I average make rates
  // expected eFG: keep his rim finishing, regress his jump shooting (mid-range prior 100 attempts, threes prior 150)
  // Shot locations (rim / mid) when the source has them (BartTorvik); otherwise twos vs threes from the box score (ESPN).
  const hasLoc = p.rima != null && p.mida != null && (p.rima + p.mida) > 0;
  const fga = hasLoc ? (p.rima || 0) + (p.mida || 0) + (p.p3a || 0) : (p.p2a || 0) + (p.p3a || 0);
  const jumpers = hasLoc ? (p.mida || 0) + (p.p3a || 0) : (p.p3a || 0);
  const xmid = hasLoc ? ((p.midm || 0) + lgMid * 100) / ((p.mida || 0) + 100) : null;
  const xefg = !hasLoc ? (fga >= 40 && jumpers >= 30 ? ((p.p2m || 0) + x3 * (p.p3a || 0) * 1.5) / fga * 100 : null)
    : (fga >= 40 && jumpers >= 40 ? ((p.rimm || 0) + xmid * (p.mida || 0) + x3 * (p.p3a || 0) * 1.5) / fga * 100 : null);
  const heat = xefg != null && p.efg != null ? p.efg - xefg : null, heatRel = heat != null && xefg > 0 ? heat / xefg * 100 : null;
  const inside = hasLoc ? (p.rima || 0) : Math.max(0, (p.p2a || 0) * .62);  // without locations: ~62% of D-I twos come at the rim
  const rimFT = fga + .44 * (p.fta || 0) > 0 ? (inside + .44 * (p.fta || 0)) / (fga + .44 * (p.fta || 0)) : 0;
  const i = inj[t.id + '|' + norm(p.name)] || null;
  const tr = p.pid && prevTeam[p.pid] ? prevTeam[p.pid] !== norm(p.team) : null;
  out.push({ pid: p.pid || norm(p.name + p.team), n: p.name, t: t.id, c: t.conf || p.conf, ps: pos(p.role), rl: p.role, y: p.yr, ht: p.ht, gp: p.gp, eg: games >= 4 && p.gp >= Math.max(3, .4 * games) && p.min >= 40,
    min: r1(p.min), mpg: r1(mpg), ortg: r1(p.ortg), usg: r1(p.usg), efg: r1(p.efg), ts: r1(p.ts), ast: r1(p.ast), tov: r1(p.tov), orb: r1(p.orb), drb: r1(p.drb), blk: r1(p.blk), stl: r1(p.stl),
    p3: p.p3a ? r1(p.p3m / p.p3a * 100) : null, p3a: r1(p3a), ft: p.fta ? r1(p.ftm / p.fta * 100) : null, ppg: r1(p.ppg), rpg: r1(p.rpg), apg: r1(p.apg), bpm: r1(p.bpm),
    ptar: r1(ptar), luck: r1(luck100), sos: r1(sosAdj), xefg: r1(xefg), heat: r1(heat), rim: Math.round(rimFT * 100), hr: heatRel, tr, inj: i,
    imp: r1(.6 * (ptar + 4) * (p.min / 100) * pace / 100) });
}
/* ranks among eligible players */
const el = out.filter(p => p.eg).sort((a, b) => b.ptar - a.ptar); el.forEach((p, i) => p.rk = i + 1);
/* storyline badges */
for (const p of out) { const b = [];
  if (p.inj && p.min >= 50 && p.imp >= 2) b.push('ir');
  if (p.rk && p.rk <= 50 && p.rim >= 68 && (p.hr == null || p.hr < 4)) b.push('sqk');
  if (p.hr != null && p.hr >= 10 && p.min >= 40) b.push('heat');
  if (p.tr && p.rk && p.rk <= 50) b.push('gem');
  p.b = b }
/* keep the file small: every eligible player in the top 250, plus each team's top-8 rotation, plus anyone on the injury report */
const keep = new Set(el.slice(0, 250).map(p => p.pid));
const byTeam = {}; for (const p of out) (byTeam[p.t] = byTeam[p.t] || []).push(p);
for (const list of Object.values(byTeam)) list.sort((a, b) => b.min - a.min).slice(0, 8).forEach(p => keep.add(p.pid));
for (const p of out) if (p.inj) keep.add(p.pid);
const kept = out.filter(p => keep.has(p.pid));
const K = ['pid', 'n', 't', 'c', 'ps', 'rl', 'y', 'ht', 'gp', 'eg', 'min', 'mpg', 'ortg', 'usg', 'efg', 'ts', 'ast', 'tov', 'orb', 'drb', 'blk', 'stl', 'p3', 'p3a', 'ft', 'ppg', 'rpg', 'apg', 'bpm', 'ptar', 'luck', 'sos', 'xefg', 'heat', 'rim', 'tr', 'inj', 'imp', 'rk', 'b'];
fs.writeFileSync(outPath, JSON.stringify({ asOf: data.asOf, source: 'BartTorvik player stats; CBBQuant pTAR', eligible: el.length, keys: K, rows: kept.map(p => K.map(k => p[k] ?? null)) }));
console.log(`players: ${P.length} read, ${out.length} matched to teams, ${el.length} eligible, ${kept.length} written; injuries ${Object.keys(inj).length}; starter baseline BPM ${starterBase.toFixed(2)}`);
