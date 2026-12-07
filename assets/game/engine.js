/* CBBQuant Play Mode engine (Game Center).
 *
 * One played game = one possible outcome. The engine never changes TAR/pTAR ratings. It is anchored to the Analysis
 * model: for a matchup the caller passes the Analysis projection (expected points for each side, expected possessions)
 * and the engine scales shot-making so that the *average* simulated game reproduces those expected points. Everything
 * else (who shoots, threes vs twos, free throws, turnovers, offensive rebounds, assists, blocks, steals, minutes) comes
 * from each team's real 2026-27 box scores and player game logs.
 *
 * Coherence: the game is generated possession by possession. Scores, play-by-play, team and player box scores are all
 * derived from the same event list, so they always reconcile. Regulation ties go to 5-minute overtimes until a winner.
 * Reproducibility: a seed string plus the list of tactic changes fully determine a game. Playback speed only changes
 * how fast the UI reveals events, never the events.
 *
 * Calibration parameters (VAR) are fit by tools/play_engine_test.js so that the spread of simulated margins matches the
 * Analysis model's validated game-level spread (sigma 11.2 points at average pace). See docs/game/play-mode.md.
 */
(function (root) {
  'use strict';

  /* ---------- seeded random numbers ---------- */
  function hashSeed(s) {
    s = String(s); let h = 1779033703 ^ s.length;
    for (let i = 0; i < s.length; i++) { h = Math.imul(h ^ s.charCodeAt(i), 3432918353); h = (h << 13) | (h >>> 19); }
    h = Math.imul(h ^ (h >>> 16), 2246822507); h = Math.imul(h ^ (h >>> 13), 3266489909); return (h ^= h >>> 16) >>> 0;
  }
  function makeRng(seed) {
    let a = hashSeed(seed);
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
  function normal(r) { let u = 0; for (let i = 0; i < 6; i++) u += r(); return (u - 3) / Math.SQRT1_2 / 1.0; } // approx N(0,1) (sd = 1)
  function pickW(r, items, w) { let s = 0; for (const x of w) s += x; if (s <= 0) return items[Math.floor(r() * items.length)];
    let u = r() * s; for (let i = 0; i < items.length; i++) { u -= w[i]; if (u <= 0) return items[i]; } return items[items.length - 1]; }

  /* ---------- calibration (fit by tools/play_engine_test.js; documented in docs/game/play-mode.md) ---------- */
  // form: per-game shooting form SD; revert: in-game regression per point of deviation; pace: clock scale;
  // nsf: non-shooting fouls per chance; bonus: share of those that reach the line (used only in the expected-value anchor)
  const VAR = { form: 0.03, revert: 0.0075, pace: 0.968, nsf: 0.075, bonus: 0.48, fatN: 0.985 };
  const RULES = {
    modern: { label: 'Modern NCAA rules (30-second shot clock, 20-second reset on offensive rebounds, 3-point line, two 20-minute halves, bonus at 7 team fouls, double bonus at 10)',
      shotClock: 30, reset: 20, three: true, half: 1200, ot: 300, media: [960, 720, 480, 240], timeouts: 4, bonus: 7, dbl: 10, foulOut: 5 },
  };

  /* ---------- team profile from real data ---------- */
  // row: data.json team row (four factors are percentages); file: data/teams/<id>.json (results with box, player logs);
  // roster (optional): data/rosters.json athletes (jersey number, position, height, class)
  function teamProfile(row, file, L, roster) {
    const B = { fgm: 0, fga: 0, tpm: 0, tpa: 0, ftm: 0, fta: 0, ast: 0, stl: 0, blk: 0, g: 0 };
    for (const g of (file && file.results) || []) { const b = g.box; if (!b || !b.fga) continue; B.g++; for (const k in B) if (k !== 'g') B[k] += +b[k] || 0; }
    const sh = (m, a, p, k) => (m + p * k) / (a + k);              // shrink small samples to league norms
    const p3 = sh(B.tpm, B.tpa, L.p3 / 100, 250), p2 = sh(B.fgm - B.tpm, B.fga - B.tpa, L.p2, 300), ft = sh(B.ftm, B.fta, L.ft / 100, 120);
    const s3 = sh(B.tpa, B.fga, L.s3, 200), astr = sh(B.ast, B.fgm, L.astr, 150);
    const stlpg = B.g ? B.stl / B.g : L.stlpg, blkpg = B.g ? B.blk / B.g : L.blkpg;
    const players = [];
    for (const [pid, p] of Object.entries((file && file.players) || {})) {
      const s = { pid, name: p.name, g: 0, gs: 0, min: 0, pts: 0, reb: 0, ast: 0, fgm: 0, fga: 0, tpm: 0, tpa: 0, ftm: 0, fta: 0, stl: 0, blk: 0, tov: 0 };
      for (const r of p.g || []) { // date opp ha start min pts reb ast fgm fga tpm tpa ftm fta stl blk tov
        if (!(r[4] > 0)) continue; s.g++; s.gs += r[3] ? 1 : 0; s.min += r[4]; s.pts += r[5]; s.reb += r[6]; s.ast += r[7]; s.fgm += r[8]; s.fga += r[9];
        s.tpm += r[10]; s.tpa += r[11]; s.ftm += r[12]; s.fta += r[13]; s.stl += r[14]; s.blk += r[15]; s.tov += r[16];
      }
      const ro = roster && roster[pid]; if (ro) { s.num = ro.num || null; s.pos = ro.pos || null; s.ht = ro.ht || null; s.cl = ro.cl || null; }
      if (s.g && s.min / s.g >= 4) players.push(s);
    }
    players.sort((a, b) => b.min / Math.max(b.g, 1) - a.min / Math.max(a.g, 1));
    const rot = players.filter(p => p.min / p.g >= 6).slice(0, 10);   // a 9-10 man rotation
    rot.forEach(p => {
      p.mpg = p.min / p.g; const m = Math.max(p.min, 1);
      p.w3 = p.tpa / m; p.w2 = (p.fga - p.tpa) / m; p.wf = p.fta / m; p.wr = p.reb / m; p.wa = p.ast / m; p.wt = p.tov / m; p.ws = p.stl / m; p.wb = p.blk / m;
      p.r3 = sh(p.tpm, p.tpa, p3, 60) / p3; p.r2 = sh(p.fgm - p.tpm, p.fga - p.tpa, p2, 60) / p2; p.rf = sh(p.ftm, p.fta, ft, 40) / ft;
      p.ppg = p.pts / p.g; p.rpg = p.reb / p.g; p.apg = p.ast / p.g;
    });
    const starters = [...rot].sort((a, b) => (b.gs / b.g) - (a.gs / a.g) || b.mpg - a.mpg).slice(0, 5).map(p => p.pid);
    return { id: row.id, name: row.name, color: row.color, row, p3, p2, ft, s3, astr, stlpg, blkpg, games: B.g, players: rot.length >= 7 ? rot : [], starters };
  }
  // minutes targets (player-minutes sum to 200) for a rotation depth setting
  function minuteTargets(players, depth) {
    const k = depth === 'tight' ? 1.6 : depth === 'deep' ? 0.6 : 1;
    const w = players.map(p => Math.pow(Math.max(p.mpg, 1), k)), tot = w.reduce((a, b) => a + b, 0) || 1;
    let mt = w.map(x => x * 200 / tot);
    for (let it = 0; it < 6; it++) {   // cap at 37 minutes and hand the excess to the rest
      const over = mt.reduce((a, x) => a + Math.max(0, x - 37), 0); if (over < 0.01) break;
      const room = mt.map(x => (x < 37 ? x : 0)), rs = room.reduce((a, b) => a + b, 0) || 1;
      mt = mt.map((x, i) => (x >= 37 ? 37 : x + over * room[i] / rs));
    }
    const o = {}; players.forEach((p, i) => (o[p.pid] = mt[i])); return o;
  }

  function league(rows) {
    const m = k => rows.reduce((a, r) => a + (+r[k] || 0), 0) / rows.length;
    return { tov: m('tov'), orb: m('orb'), ftr: m('ftr'), eFG: m('eFG'), ptov: m('pressTOV') || 18, p3: 33, ft: 71.1, p2: 0.515, s3: 0.40, astr: 0.53, stlpg: 6.6, blkpg: 3.4 };
  }

  /* ---------- tactics (Coach Mode). Entertainment-oriented assumptions, not validated predictive adjustments. ---------- */
  const TACTICS = {
    tempo: { slow: { dur: 1.14 }, normal: { dur: 1 }, fast: { dur: 0.88 } },
    offense: { balanced: {}, inside: { s3: 0.72, trip: 1.1, orb: 2, p2: -0.02, fit: 'inside' }, perimeter: { s3: 1.3, orb: -1.5, trip: 0.94, fit: 'perimeter' } },
    // man: baseline. zone: protects the paint, concedes threes and offensive boards, fewer fouls; teams that attack zones
    // well (vsZone, from our data) do better. press: forces turnovers from loose ball-handlers, gives up layups and
    // fouls, speeds the game up and tires the pressing team.
    defense: { man: {}, zone: { s3: 1.16, p2: -0.012, orb: 1.5, trip: 0.86, nsf: 0.85, dur: 1.04, fit: 'zone' }, press: { tov: 1, p2: 0.035, trip: 1.12, nsf: 1.3, dur: 0.93, drain: 1.35, fit: 'press' } },
    boards: { normal: {}, crash: { orb: 4, drain: 1.1, give: 0.075 }, getback: { orb: -3, take: 0.045 } },
    foul: { auto: {}, never: {} }, depth: { normal: {}, tight: {}, deep: {} }, trouble: { auto: {}, keep: {} }, subs: { auto: {}, manual: {} },
  };
  const ALIAS = { standard: 'man', pressure: 'press', packline: 'zone' };
  const DEF_TAC = { tempo: 'normal', offense: 'balanced', defense: 'man', boards: 'normal', foul: 'auto', depth: 'normal', trouble: 'auto', subs: 'auto' };
  const fixTac = t => { const o = { ...t }; if (o.defense && ALIAS[o.defense]) o.defense = ALIAS[o.defense]; return o; };

  /* chance-level rates for offense O against defense D under tactics */
  function rates(O, D, L, tO, tD) {
    const r = O.row, d = D.row, off = TACTICS.offense[tO.offense] || {}, def = TACTICS.defense[tD.defense] || {}, bo = TACTICS.boards[tO.boards] || {};
    let tov = (r.tov + d.dTOV - L.tov) / 100;
    if (def.fit === 'press') tov += 0.03 * clamp(r.tov / L.tov, 0.6, 1.6) + 0.4 * ((r.pressTOV || L.ptov) - L.ptov) / 100 - 0.01;
    let orb = (r.orb + d.dORB - L.orb + (off.orb || 0) + (def.orb || 0) + (bo.orb || 0)) / 100;
    const ftr = (r.ftr + d.dFTR - L.ftr) / 100;
    let trip = (ftr / 2) * 0.75 * (off.trip || 1) * (def.trip || 1);
    const s3 = clamp(O.s3 * (off.s3 || 1) * (def.s3 || 1), 0.12, 0.65);
    // style fit: leaning on threes pays off for good shooting teams against defenses that concede threes; pounding
    // the paint pays off against defenses that foul and give up offensive rebounds
    let p3 = O.p3, p2 = O.p2 + (off.p2 || 0) + (def.p2 || 0);
    if (off.fit === 'perimeter') p3 += 0.6 * (O.p3 - L.p3 / 100) + 0.5 * ((d.opp3P - L.p3) / 100);
    if (off.fit === 'inside') { trip *= 1 + 0.8 * (d.dFTR / L.ftr - 1); orb += 0.3 * (d.dORB - L.orb) / 100; }
    if (def.fit === 'zone') { const z = clamp(+r.vsZone || 0, -0.15, 0.15); p3 *= 1 + z; p2 *= 1 + z; }   // offense's points per possession vs zone, from our data
    return { tov: clamp(tov, 0.07, 0.32), orb: clamp(orb, 0.12, 0.5), q: trip / (1 + trip), s3, p3, p2, ft: O.ft, nsf: VAR.nsf * (def.nsf || 1) };
  }
  const AND1 = 0.07, FT_ORB = 0.45, PUT_TOV = 0.5;
  /* expected points per possession for given rates and make-scale m (analytic version of the simulation's rules) */
  function epp(R, m) {
    const P3 = clamp(R.p3 * m, 0.05, 0.7), P2 = clamp(R.p2 * m, 0.1, 0.85), b = VAR.bonus, FTv = 0.5 * 2 * R.ft + 0.5 * R.ft * (1 + R.ft);
    const one = (tov, E) => {
      const rest = (1 - tov) * (R.q * (2 * R.ft + (1 - R.ft) * R.orb * FT_ORB * E) +
        (1 - R.q) * (R.s3 * (3 * P3 + (1 - P3) * R.orb * E) + (1 - R.s3) * (P2 * (2 + AND1 * R.ft) + (1 - P2) * R.orb * E)));
      return (R.nsf * b * FTv + (1 - R.nsf) * rest) / (1 - R.nsf * (1 - b));
    };
    let E2 = 1; for (let i = 0; i < 40; i++) E2 = one(R.tov * PUT_TOV, E2);
    return one(R.tov, E2);
  }
  function solveScale(R, target) { let lo = 0.3, hi = 2.2; for (let i = 0; i < 50; i++) { const mid = (lo + hi) / 2; if (epp(R, mid) < target) lo = mid; else hi = mid; } return (lo + hi) / 2; }

  /* ---------- the game ---------- */
  // proj: {pA, pB, poss} from the Analysis model (pA/pB already include home court).
  // opts: {seed, tactics:{A:[{t,tac}],B:[...]}, timeouts:{A:[t],B:[t]}, starters:{A:[pid x5],B:[...]}, ai:{A:false}}
  function play(A, B, proj, L, opts) {
    opts = opts || {}; const rule = RULES.modern, r = makeRng(opts.seed || 'cbbq');
    const ppp = { A: proj.pA / proj.poss, B: proj.pB / proj.poss };
    const T = { A, B }, other = s => (s === 'A' ? 'B' : 'A');
    const base = { A: rates(A, B, L, DEF_TAC, DEF_TAC), B: rates(B, A, L, DEF_TAC, DEF_TAC) };
    const scale = { A: solveScale(base.A, ppp.A), B: solveScale(base.B, ppp.B) };
    const form = { A: 1 + VAR.form * normal(r), B: 1 + VAR.form * normal(r) };  // game-to-game shooting variability
    const tl = opts.tactics || { A: [], B: [] };
    const tacAt = (s, t) => { let c = DEF_TAC; for (const x of (tl[s] || [])) if (x.t <= t) c = { ...c, ...fixTac(x.tac) }; return c; };
    const ev = [], sc = { A: 0, B: 0 }, box = {}, pbox = { A: {}, B: {} }, fouls = { A: 0, B: 0 }, tos = { A: rule.timeouts, B: rule.timeouts };
    for (const s of ['A', 'B']) box[s] = { fgm: 0, fga: 0, tpm: 0, tpa: 0, ftm: 0, fta: 0, orb: 0, drb: 0, ast: 0, tov: 0, stl: 0, blk: 0, pf: 0, poss: 0, pts: 0, exp: 0 };
    const hasP = { A: A.players.length > 0, B: B.players.length > 0 };
    const on = { A: [], B: [] }, played = { A: {}, B: {} }, energy = { A: {}, B: {} }, pf = { A: {}, B: {} }, out = { A: {}, B: {} };
    for (const s of ['A', 'B']) for (const p of T[s].players) {
      played[s][p.pid] = 0; energy[s][p.pid] = 1; pf[s][p.pid] = 0;
      pbox[s][p.pid] = { name: p.name, num: p.num || null, min: 0, pts: 0, fgm: 0, fga: 0, tpm: 0, tpa: 0, ftm: 0, fta: 0, reb: 0, ast: 0, stl: 0, blk: 0, tov: 0, pf: 0, start: false };
    }
    let per = 1, clock = rule.half, elapsed = 0, lastRun = { s: null, n: 0 }, off = null, shot = null;
    const userTO = { A: [...((opts.timeouts || {}).A || [])], B: [...((opts.timeouts || {}).B || [])] };
    const userLU = { A: [...((opts.lineups || {}).A || [])], B: [...((opts.lineups || {}).B || [])] };
    let lead = 0, leadChanges = 0, ties = 0, biggest = { A: 0, B: 0 }, mediaIdx = 0;
    const trans = { A: 0, B: 0 };   // transition effect on a side's next possession (from the other side's boards tactic)
    const mt = { A: null, B: null }; let mtDepth = { A: null, B: null };
    function targets(s) { const dp = tacAt(s, elapsed).depth; if (mtDepth[s] !== dp) { mt[s] = minuteTargets(T[s].players, dp); mtDepth[s] = dp; } return mt[s]; }

    function push(s, type, o) {
      if (o && o.stop) o.energy = JSON.parse(JSON.stringify(energy));
      const e = { i: ev.length, per, clock: Math.max(0, Math.round(clock)), t: Math.round(elapsed), tr: elapsed, o: off, team: s, type, sA: sc.A, sB: sc.B,
        sc: shot == null ? null : Math.max(0, Math.ceil(Math.min(shot, clock))), fA: fouls.A, fB: fouls.B, ...o };
      if (hasP.A || hasP.B) e.on = { A: on.A.map(p => p.pid), B: on.B.map(p => p.pid) };
      ev.push(e); return e;
    }
    // ---- lineups: starters, substitutions at dead balls, fatigue, foul trouble (gameplay assumptions) ----
    const closingTime = () => per >= 2 && clock <= 240 && Math.abs(sc.A - sc.B) <= 10;
    function priority(s, p) {
      if (out[s][p.pid]) return -1e9;
      const tg = targets(s)[p.pid] || 0, e = energy[s][p.pid], f = pf[s][p.pid], tac = tacAt(s, elapsed);
      if (closingTime()) return tg * 100 + 600 * e - (f >= 4 && tac.trouble !== 'keep' ? 300 : 0);
      const frac = Math.min(1, (elapsed + 180) / (2 * rule.half));
      const need = tg * 60 * frac - played[s][p.pid];
      const trouble = tac.trouble === 'keep' ? 0 : ((per === 1 && f >= 2) || (per >= 2 && f >= 4 && clock > 300) ? 900 : 0);
      return need + 900 * (e - 0.7) - trouble;
    }
    function subs(s, force) {
      if (!hasP[s]) return; const ps = T[s].players;
      const cur = on[s].filter(p => !out[s][p.pid]); const bench = ps.filter(p => !cur.includes(p) && !out[s][p.pid]);
      const ins = [], outs = [];
      while (cur.length < 5 && bench.length) { bench.sort((a, b) => priority(s, b) - priority(s, a)); const x = bench.shift(); cur.push(x); ins.push(x); }
      for (let k = 0; k < 5; k++) {
        if (!bench.length || (!force && tacAt(s, elapsed).subs === 'manual')) break;   // manual: the coach picks lineups
        bench.sort((a, b) => priority(s, b) - priority(s, a)); cur.sort((a, b) => priority(s, a) - priority(s, b));
        if (priority(s, bench[0]) > priority(s, cur[0]) + (force ? 0 : 150)) { const o = cur.shift(), x = bench.shift(); outs.push(o); cur.push(x); bench.push(o); ins.push(x); } else break;
      }
      on[s] = cur;
      const realIns = ins.filter(x => !outs.includes(x));
      if (realIns.length && ev.length) push(s, 'SUB', { text: `${T[s].name} substitution: ${realIns.map(p => p.name).join(', ')} in${outs.length ? ` for ${outs.map(p => p.name).join(', ')}` : ''}`, quiet: true, ins: realIns.map(p => p.pid), outs: outs.map(p => p.pid) });
    }
    function startLineup(s) {
      if (!hasP[s]) return; const want = (opts.starters && opts.starters[s] && opts.starters[s].length === 5 ? opts.starters[s] : T[s].starters);
      on[s] = want.map(id => T[s].players.find(p => p.pid === id)).filter(Boolean);
      for (const p of T[s].players) if (on[s].length < 5 && !on[s].includes(p) && !out[s][p.pid]) on[s].push(p);
      for (const p of on[s]) pbox[s][p.pid].start = true;
    }
    const who = (s, k) => hasP[s] ? pickW(r, on[s], on[s].map(p => Math.max(p[k], 0.002))) : null;
    const P = (s, p, k, n = 1) => { if (p) pbox[s][p.pid][k] += n; };
    // fatigue multiplier on a shooter's make probability: tired players shoot worse (assumption, normalised to average 1)
    const fat = (s, p) => (p ? (0.94 + 0.06 * energy[s][p.pid]) / VAR.fatN : 1);
    function addTime(d) {
      const x = Math.min(d, clock); clock -= x; elapsed += x; if (shot != null) shot -= x;
      for (const s of ['A', 'B']) {
        const tc = tacAt(s, elapsed), drain = (1 / 1500) * ((TACTICS.defense[tc.defense] || {}).drain || 1) * ((TACTICS.boards[tc.boards] || {}).drain || 1);
        for (const p of T[s].players) {
          if (on[s].includes(p)) { played[s][p.pid] += x; energy[s][p.pid] = Math.max(0, energy[s][p.pid] - x * drain); }
          else energy[s][p.pid] = Math.min(1, energy[s][p.pid] + x / 420);
        }
      }
      return x;
    }
    function score(s, n, e) {
      sc[s] += n; box[s].pts += n; e.sA = sc.A; e.sB = sc.B; e.pts = n;
      const m = sc.A - sc.B, nl = m > 0 ? 1 : m < 0 ? -1 : 0;
      if (nl && lead && nl !== lead) { leadChanges++; e.leadChange = true; } if (!nl && n) { ties++; e.tie = true; } if (nl) lead = nl;
      biggest.A = Math.max(biggest.A, m); biggest.B = Math.max(biggest.B, -m);
      if (lastRun.s === s) lastRun.n += n; else lastRun = { s, n }; e.run = { ...lastRun };
    }
    const nm = (s, p) => (p ? p.name : T[s].name);
    function shotXY(three) { const ang = (r() - 0.5) * Math.PI * 0.95, d = three ? 22.5 + r() * 4.5 : (r() < 0.55 ? 1 + r() * 5 : 6 + r() * 14);
      return { x: Math.round((Math.sin(ang) * d) * 10) / 10, y: Math.round((Math.cos(ang) * d + 5.25) * 10) / 10 }; }
    // a defensive foul: team foul, an individual foul (who commits it is a gameplay assumption: weighted to bigs),
    // foul-outs, and the bonus state after it
    function foul(d, kind, text) {
      fouls[d]++; box[d].pf++; let f = null;
      if (hasP[d]) { f = pickW(r, on[d], on[d].map(p => 1 + 12 * p.wb)); pf[d][f.pid]++; pbox[d][f.pid].pf++; }
      const tf = fouls[d], bonus = per >= 3 ? tf >= rule.dbl - 3 : tf >= rule.dbl ? 'double bonus' : tf >= rule.bonus ? 'bonus' : null;
      push(d, 'FOUL', { text: `${text}${f ? ` (${f.name}, ${pf[d][f.pid]} fouls)` : ''}. ${T[d].name} team fouls: ${tf}`, foul: true, kind, fouler: f && f.pid });
      if (f && pf[d][f.pid] >= rule.foulOut) { out[d][f.pid] = true; push(d, 'FOULOUT', { text: `${f.name} has fouled out`, stop: false, fouler: f.pid }); subs(d, true); }
      return tf;
    }
    function inBonus(d) { const tf = fouls[d]; return tf >= rule.dbl ? 2 : tf >= rule.bonus ? 1 : 0; }

    // one possession for side s
    function possession(s) {
      const d = other(s), tO = tacAt(s, elapsed), tD = tacAt(d, elapsed); off = s; shot = rule.shotClock;
      const R = rates(T[s], T[d], L, tO, tD), m0 = scale[s] * form[s];
      if (trans[s]) { R.p2 += trans[s]; trans[s] = 0; }
      // scoring regresses toward this game's expectation (calibrated so favourites win as often as the Analysis model says)
      const m = m0 * clamp(1 - VAR.revert * (sc[s] - box[s].exp), 0.7, 1.3);
      const dur0 = VAR.pace * (2 * rule.half) / (2 * proj.poss) * (TACTICS.tempo[tO.tempo] || {}).dur * ((TACTICS.defense[tD.defense] || {}).dur || 1);
      box[s].poss++; box[s].exp += epp(rates(T[s], T[d], L, tO, tD), m0);
      const margin = (s === 'A' ? 1 : -1) * (sc.A - sc.B), late = per >= 2 && clock <= 60;
      // late-game intentional foul by the trailing defence (unless its coach turned that off)
      if (late && margin >= 1 && margin <= 8 && clock > 2 && tD.foul !== 'never') {
        addTime(Math.min(clock, 2 + r() * 4)); const p = hasP[s] ? pickW(r, on[s], on[s].map(x => 1.6 - x.rf)) : null;
        foul(d, 'intentional', `${T[d].name} foul to stop the clock`);
        if (inBonus(d)) return freeThrows(s, d, p, 2, R, m, inBonus(d) === 1);
        shot = Math.max(shot, rule.reset); return chance(s, d, R, m, R.tov, margin, 1);   // not in the bonus yet: side-out
      }
      let dur = clamp(dur0 * (0.55 + r() * 0.9), 4, rule.shotClock - 1);
      if (late && margin > 0) dur = Math.min(rule.shotClock - 1, Math.max(dur, 24)); // leader drains the shot clock
      if (late && margin < 0 && clock < 12) dur = Math.max(1, clock - 1 - r() * 3);   // trailing team plays for a quick look
      if (addTime(dur) < dur && clock <= 0 && r() < 0.5) { push(s, 'END_HOLD', { text: margin > 0 ? `${T[s].name} run out the clock` : `${T[s].name} can't get a shot off before the buzzer` }); return; }
      chance(s, d, R, m, R.tov, margin, 0);
    }
    function chance(s, d, R, m, tovP, margin, depth) {
      // non-shooting foul: in the bonus it goes to the line, otherwise a side-out (shot clock back to 20 if lower)
      if (depth < 3 && r() < R.nsf) {
        foul(d, 'common', `Foul on ${T[d].name}`); const b = inBonus(d);
        if (b) return freeThrows(s, d, who(s, 'wf'), 2, R, m, b === 1);
        shot = Math.max(shot, rule.reset); addTime(Math.min(clock, 1 + r() * 3)); if (clock <= 0) return;
        return chance(s, d, R, m, tovP, margin, depth + 1);
      }
      if (r() < tovP) {
        box[s].tov++; const p = who(s, 'wt'); P(s, p, 'tov');
        const sr = clamp(T[d].stlpg / (proj.poss * L.tov / 100), 0.25, 0.75);
        if (r() < sr) { box[d].stl++; const st = who(d, 'ws'); P(d, st, 'stl'); push(s, 'TOV', { text: `Turnover ${nm(s, p)}, stolen by ${nm(d, st)}`, steal: true, player: p && p.pid, by: st && st.pid }); }
        else push(s, 'TOV', { text: `Turnover by ${nm(s, p)}`, player: p && p.pid, dead: true });
        return;
      }
      const late3 = per >= 2 && clock < 25 && margin <= -3 && margin >= -8;
      if (!late3 && r() < R.q) { // shooting foul, two shots
        const p = who(s, 'wf'); foul(d, 'shooting', `Shooting foul on ${T[d].name}`);
        return freeThrows(s, d, p, 2, R, m, false);
      }
      const three = late3 || r() < R.s3, p = who(s, three ? 'w3' : 'w2');
      const pr = clamp((three ? R.p3 * (p ? p.r3 : 1) : R.p2 * (p ? p.r2 : 1)) * m * fat(s, p), 0.05, 0.85);
      box[s].fga++; P(s, p, 'fga'); if (three) { box[s].tpa++; P(s, p, 'tpa'); }
      const xy = shotXY(three), buzzer = clock <= 3 && per >= 2;
      if (r() < pr) {
        box[s].fgm++; P(s, p, 'fgm'); if (three) { box[s].tpm++; P(s, p, 'tpm'); }
        let a = null; if (r() < T[s].astr && hasP[s]) { const mates = on[s].filter(x => x !== p); a = pickW(r, mates, mates.map(x => Math.max(x.wa, 0.002))); box[s].ast++; P(s, a, 'ast'); }
        const e = push(s, three ? '3PM' : '2PM', { text: `${nm(s, p)} ${three ? 'hits a three' : xy.y < 8 ? 'scores at the rim' : 'makes a jumper'}${a ? ` (assist ${a.name})` : ''}`, xy, player: p && p.pid, ast: a && a.pid, made: true });
        P(s, p, 'pts', three ? 3 : 2); score(s, three ? 3 : 2, e);
        if (buzzer && Math.abs(sc.A - sc.B) <= 3) e.clutch = true;
        if (!three && r() < AND1) { foul(d, 'and-one', `And one! Foul on ${T[d].name}`); freeThrows(s, d, p, 1, R, m, false); }
        return;
      }
      let blk = null; if (!three && r() < clamp(T[d].blkpg / 20, 0.03, 0.22)) { box[d].blk++; blk = who(d, 'wb'); P(d, blk, 'blk'); }
      push(s, three ? '3PA' : '2PA', { text: blk ? `${nm(s, p)} is blocked by ${nm(d, blk)}` : `${nm(s, p)} misses ${three ? 'a three' : xy.y < 8 ? 'at the rim' : 'a jumper'}`, xy, player: p && p.pid, by: blk && blk.pid, made: false });
      rebound(s, d, R, m, R.orb, margin);
    }
    function rebound(s, d, R, m, orbP, margin) {
      if (r() < orbP) {
        box[s].orb++; const p = who(s, 'wr'); P(s, p, 'reb'); push(s, 'ORB', { text: `Offensive rebound ${nm(s, p)}`, player: p && p.pid });
        shot = Math.max(shot, rule.reset); addTime(Math.min(clock, 2 + r() * 6)); if (clock > 0) chance(s, d, R, m, R.tov * PUT_TOV, margin, 0);
      } else {
        box[d].drb++; const p = who(d, 'wr'); P(d, p, 'reb'); push(d, 'DRB', { text: `Rebound ${nm(d, p)}`, quiet: true, player: p && p.pid });
        const bo = TACTICS.boards[tacAt(s, elapsed).boards] || {};
        trans[d] = (bo.give || 0) - (bo.take || 0);   // crashing gives up run-outs; getting back takes them away
      }
    }
    function freeThrows(s, d, p, n, R, m, oneAndOne) {
      for (let i = 0; i < n; i++) {
        const pr = clamp(R.ft * (p ? p.rf : 1), 0.4, 0.95); box[s].fta++; P(s, p, 'fta');
        const lbl = oneAndOne ? (i === 0 ? ' (one-and-one)' : '') : n > 1 ? ` ${i + 1} of ${n}` : '';
        if (r() < pr) { box[s].ftm++; P(s, p, 'ftm'); P(s, p, 'pts'); const e = push(s, 'FTM', { text: `${nm(s, p)} makes free throw${lbl}`, player: p && p.pid, made: true }); score(s, 1, e); }
        else { push(s, 'FTA', { text: `${nm(s, p)} misses free throw${lbl}`, player: p && p.pid, made: false }); if (i === n - 1 || oneAndOne) return rebound(s, d, R, m, R.orb * FT_ORB, 0); }
      }
    }
    function mediaCheck() {
      const t = rule.media[mediaIdx]; if (per > 2 || t == null || clock > t) return;
      mediaIdx++; push(null, 'MEDIA', { text: `Media timeout. ${T.A.name} ${sc.A}, ${T.B.name} ${sc.B}`, stop: true });
      subs('A'); subs('B');
    }
    function aiTimeout(s) {
      const aiOff = opts.ai && (opts.ai[s] === false || (typeof opts.ai[s] === 'number' && elapsed >= opts.ai[s]));
      if (!aiOff && tos[s] > 0 && lastRun.s === other(s) && lastRun.n >= 8 && !lastRun.called) {
        tos[s]--; lastRun.called = true; push(s, 'TIMEOUT', { text: `Timeout ${T[s].name} after a ${lastRun.n}-0 run`, stop: true, left: tos[s] }); subs(s);
      }
    }

    // tip-off
    startLineup('A'); startLineup('B');
    let poss = r() < 0.5 ? 'A' : 'B', first = poss;
    push(poss, 'TIP', { text: `${T[poss].name} win the opening tip`, stop: false });
    const periods = [{ per: 1, len: rule.half }];
    while (true) {
      while (clock > 0) {
        for (const s of ['A', 'B']) while (userTO[s].length && userTO[s][0] <= elapsed) {   // coach timeouts called from the UI
          userTO[s].shift(); if (tos[s] > 0) { tos[s]--; push(s, 'TIMEOUT', { text: `Timeout ${T[s].name}`, stop: true, left: tos[s], user: true }); subs(s); }
        }
        for (const s of ['A', 'B']) while (userLU[s].length && userLU[s][0].t <= elapsed) {   // lineups set by the coach
          const want = userLU[s].shift().pids.map(id => T[s].players.find(p => p.pid === id)).filter(p => p && !out[s][p.pid]).slice(0, 5);
          if (!hasP[s] || !want.length) continue; const prev = on[s]; on[s] = want; subs(s, false);
          const ins = on[s].filter(p => !prev.includes(p)), outs = prev.filter(p => !on[s].includes(p));
          if (ins.length) push(s, 'SUB', { text: `${T[s].name} substitution: ${ins.map(p => p.name).join(', ')} in${outs.length ? ` for ${outs.map(p => p.name).join(', ')}` : ''}`, quiet: true, user: true });
        }
        const lastE = ev[ev.length - 1];
        if (lastE && (lastE.foul || lastE.dead || lastE.type === 'FTM' || lastE.type === 'FTA')) { subs('A'); subs('B'); } // dead ball: subs allowed
        possession(poss); shot = null;
        if (opts.until && opts.until(ev)) return finish(true);
        poss = other(poss); mediaCheck(); aiTimeout(poss === 'A' ? 'B' : 'A'); aiTimeout(poss);
      }
      if (per === 1) {
        push(null, 'HALF', { text: `Halftime: ${T.A.name} ${sc.A}, ${T.B.name} ${sc.B}`, stop: true, box: JSON.parse(JSON.stringify(box)), pbox: JSON.parse(JSON.stringify(pbox)) });
        per = 2; clock = rule.half; mediaIdx = 0; fouls.A = fouls.B = 0; tos.A = Math.min(tos.A, 3); tos.B = Math.min(tos.B, 3); poss = other(first);
        for (const s of ['A', 'B']) for (const p of T[s].players) energy[s][p.pid] = Math.min(1, energy[s][p.pid] + 0.5);
        startLineup('A'); startLineup('B'); for (const s of ['A', 'B']) on[s] = on[s].filter(p => !out[s][p.pid]); subs('A', false); subs('B', false);
        periods.push({ per: 2, len: rule.half });
      } else if (sc.A === sc.B) {
        push(null, 'END_REG', { text: per === 2 ? `End of regulation, tied ${sc.A}-${sc.B}. Overtime!` : `Still tied ${sc.A}-${sc.B}. Another overtime!`, stop: true });
        per++; clock = rule.ot; tos.A++; tos.B++; poss = r() < 0.5 ? 'A' : 'B';
        subs('A', true); subs('B', true);
        periods.push({ per, len: rule.ot });
      } else break;
    }
    return finish(false);

    function finish(partial) {
      const w = sc.A > sc.B ? 'A' : 'B';
      if (!partial) push(null, 'FINAL', { text: `Final${per > 2 ? (per === 3 ? ' (OT)' : ` (${per - 2}OT)`) : ''}: ${T[w].name} win ${Math.max(sc.A, sc.B)}-${Math.min(sc.A, sc.B)}`, stop: true });
      for (const s of ['A', 'B']) for (const p of T[s].players) pbox[s][p.pid].min = Math.round(played[s][p.pid] / 60);
      return { seed: opts.seed, events: ev, score: { ...sc }, winner: w, ot: Math.max(0, per - 2), box, pbox, hasPlayers: hasP,
        leadChanges, ties, biggest, periods, scale, form, ppp, rules: rule.label, energy };
    }
  }

  /* checks used by tests and by the UI before showing a result */
  function reconcile(g) {
    const errs = [];
    for (const s of ['A', 'B']) {
      const b = g.box[s], pts = 2 * (b.fgm - b.tpm) + 3 * b.tpm + b.ftm;
      if (pts !== g.score[s]) errs.push(`${s} team points ${pts} != score ${g.score[s]}`);
      if (g.hasPlayers[s]) {
        const ps = Object.values(g.pbox[s]); const sum = k => ps.reduce((a, p) => a + p[k], 0);
        for (const k of ['pts', 'fgm', 'fga', 'tpm', 'tpa', 'ftm', 'fta', 'ast', 'stl', 'blk', 'tov', 'pf']) {
          const tk = k === 'pts' ? g.score[s] : b[k]; if (sum(k) !== tk) errs.push(`${s} player ${k} ${sum(k)} != team ${tk}`);
        }
        if (sum('reb') !== b.orb + b.drb) errs.push(`${s} player reb != team reb`);
        if (ps.some(p => p.pf > 5)) errs.push(`${s} player with more than 5 fouls`);
      }
    }
    const ev = g.events.filter(e => e.pts); let a = 0, b = 0; for (const e of ev) { if (e.team === 'A') a += e.pts; else b += e.pts; }
    if (a !== g.score.A || b !== g.score.B) errs.push('play-by-play points do not sum to the final score');
    const gone = { A: new Set(), B: new Set() }; let bad = null;   // nobody plays after fouling out; never more than five on the floor
    for (const e of g.events) {
      if (e.on) for (const s of ['A', 'B']) if (e.on[s].length > 5 || (e.type !== 'FOULOUT' && e.on[s].some(id => gone[s].has(id)))) bad = bad || `${s} lineup error at event ${e.i}`;
      if (e.type === 'FOULOUT' && e.fouler) gone[e.team].add(e.fouler);
    }
    if (bad) errs.push(bad);
    if (g.score.A === g.score.B) errs.push('tie');
    return errs;
  }

  /* running box score after the first n events (the live box during playback); built from the same events */
  function boxAt(g, n) {
    const b = { A: {}, B: {} }; const z = name => ({ name, min: 0, pts: 0, fgm: 0, fga: 0, tpm: 0, tpa: 0, ftm: 0, fta: 0, reb: 0, ast: 0, stl: 0, blk: 0, tov: 0, pf: 0, sec: 0 });
    for (const s of ['A', 'B']) for (const [pid, p] of Object.entries(g.pbox[s])) b[s][pid] = { ...z(p.name), num: p.num, start: p.start };
    const ev = g.events, n2 = Math.min(n, ev.length); const o = s => (s === 'A' ? 'B' : 'A');
    for (let i = 0; i < n2; i++) {
      const e = ev[i], s = e.team, x = s && e.player && b[s][e.player];
      if (i > 0 && ev[i - 1].on) { const dt = e.tr - ev[i - 1].tr; for (const t of ['A', 'B']) for (const id of ev[i - 1].on[t]) if (b[t][id]) b[t][id].sec += dt; }
      if (!x && !(e.by || e.fouler || e.ast)) continue;
      switch (e.type) {
        case '2PM': case '3PM': x && (x.fga++, x.fgm++, x.pts += e.pts); if (x && e.type === '3PM') { x.tpa++; x.tpm++; } if (e.ast && b[s][e.ast]) b[s][e.ast].ast++; break;
        case '2PA': case '3PA': x && x.fga++; if (x && e.type === '3PA') x.tpa++; if (e.by && b[o(s)][e.by]) b[o(s)][e.by].blk++; break;
        case 'FTM': x && (x.fta++, x.ftm++, x.pts++); break;
        case 'FTA': x && x.fta++; break;
        case 'ORB': case 'DRB': x && x.reb++; break;
        case 'TOV': x && x.tov++; if (e.by && b[o(s)][e.by]) b[o(s)][e.by].stl++; break;
        case 'FOUL': if (e.fouler && b[s][e.fouler]) b[s][e.fouler].pf++; break;
      }
    }
    for (const s of ['A', 'B']) for (const p of Object.values(b[s])) p.min = Math.round(p.sec / 60);
    return b;
  }

  const api = { play, boxAt, teamProfile, league, reconcile, makeRng, epp, rates, solveScale, minuteTargets, TACTICS, DEF_TAC, VAR, RULES };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.CBBQPlay = api;
})(typeof window !== 'undefined' ? window : globalThis);
