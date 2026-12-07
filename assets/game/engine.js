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
  const VAR = { form: 0.03, revert: 0.006, pace: 0.98 };   // per-game shooting form SD, in-game mean reversion per point of deviation, clock scale
  const RULES = {
    modern: { label: 'Modern NCAA rules (30-second shot clock, 3-point line, two 20-minute halves)', shotClock: 30, three: true, half: 1200, ot: 300,
      media: [960, 720, 480, 240], timeouts: 4 },
  };

  /* ---------- team profile from real data ---------- */
  // row: data.json team row (four factors are percentages); file: data/teams/<id>.json (results with box, player logs)
  function teamProfile(row, file, L) {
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
      if (s.g && s.min / s.g >= 4) players.push(s);
    }
    players.sort((a, b) => b.min / Math.max(b.g, 1) - a.min / Math.max(a.g, 1));
    const rot = players.filter(p => p.min / p.g >= 6).slice(0, 10);   // a 9-10 man rotation
    // minutes targets: scale per-game minutes so the rotation fills 200 player-minutes
    const mpg = rot.map(p => p.min / p.g), tot = mpg.reduce((a, b) => a + b, 0) || 1;
    rot.forEach((p, i) => {
      p.mt = Math.min(38, mpg[i] * 200 / tot); const m = Math.max(p.min, 1);
      p.w3 = p.tpa / m; p.w2 = (p.fga - p.tpa) / m; p.wf = p.fta / m; p.wr = p.reb / m; p.wa = p.ast / m; p.wt = p.tov / m; p.ws = p.stl / m; p.wb = p.blk / m;
      p.r3 = sh(p.tpm, p.tpa, p3, 60) / p3; p.r2 = sh(p.fgm - p.tpm, p.fga - p.tpa, p2, 60) / p2; p.rf = sh(p.ftm, p.fta, ft, 40) / ft;
    });
    return { id: row.id, name: row.name, color: row.color, row, p3, p2, ft, s3, astr, stlpg, blkpg, games: B.g, players: rot.length >= 7 ? rot : [] };
  }

  function league(rows) {
    const m = k => rows.reduce((a, r) => a + (+r[k] || 0), 0) / rows.length;
    return { tov: m('tov'), orb: m('orb'), ftr: m('ftr'), eFG: m('eFG'), p3: 33, ft: 71.1, p2: 0.515, s3: 0.40, astr: 0.53, stlpg: 6.6, blkpg: 3.4 };
  }

  /* ---------- tactics (Coach Mode). Entertainment-oriented assumptions, not validated predictive adjustments. ---------- */
  const TACTICS = {
    tempo: { slow: { dur: 1.14 }, normal: { dur: 1 }, fast: { dur: 0.88 } },
    offense: { balanced: {}, inside: { s3: 0.72, trip: 1.1, orb: 2, p2: -0.02, fit: 'inside' }, perimeter: { s3: 1.3, orb: -1.5, trip: 0.94, fit: 'perimeter' } },
    defense: { standard: {}, pressure: { tov: 1, p2: 0.035, trip: 1.12, dur: 0.95 }, packline: { s3: 1.2, p2: -0.015, orb: -2, tov: -1.5, dur: 1.05 } },
  };
  const DEF_TAC = { tempo: 'normal', offense: 'balanced', defense: 'standard', foul: 'auto' };

  /* chance-level rates for offense O against defense D under tactics */
  function rates(O, D, L, tO, tD) {
    const r = O.row, d = D.row, off = TACTICS.offense[tO.offense] || {}, def = TACTICS.defense[tD.defense] || {};
    let tov = (r.tov + d.dTOV - L.tov) / 100;
    if (def.tov > 0) tov += 0.035 * clamp(r.tov / L.tov, 0.6, 1.6) - 0.012; // pressing pays off against loose ball-handlers
    else if (def.tov) tov += def.tov / 100;
    let orb = (r.orb + d.dORB - L.orb + (off.orb || 0) + (def.orb || 0)) / 100;
    const ftr = (r.ftr + d.dFTR - L.ftr) / 100;
    let trip = (ftr / 2) * 0.9 * (off.trip || 1) * (def.trip || 1);
    const s3 = clamp(O.s3 * (off.s3 || 1) * (def.s3 || 1), 0.12, 0.65);
    // style fit: leaning on threes pays off for good shooting teams against defenses that concede threes; pounding
    // the paint pays off against defenses that foul and give up offensive rebounds
    let p3 = O.p3, p2 = O.p2 + (off.p2 || 0) + (def.p2 || 0);
    if (off.fit === 'perimeter') p3 += 0.6 * (O.p3 - L.p3 / 100) + 0.5 * ((d.opp3P - L.p3) / 100);
    if (off.fit === 'inside') { trip *= 1 + 0.8 * (d.dFTR / L.ftr - 1); orb += 0.3 * (d.dORB - L.orb) / 100; }
    return { tov: clamp(tov, 0.07, 0.32), orb: clamp(orb, 0.12, 0.5), q: trip / (1 + trip), s3, p3, p2, ft: O.ft };
  }
  const AND1 = 0.07, FT_ORB = 0.45, PUT_TOV = 0.5;
  /* expected points per possession for given rates and make-scale m (analytic, matches the simulation's rules) */
  function epp(R, m) {
    const P3 = clamp(R.p3 * m, 0.05, 0.7), P2 = clamp(R.p2 * m, 0.1, 0.85);
    const one = (tov, E) => (1 - tov) * (R.q * (2 * R.ft + (1 - R.ft) * R.orb * FT_ORB * E) +
      (1 - R.q) * (R.s3 * (3 * P3 + (1 - P3) * R.orb * E) + (1 - R.s3) * (P2 * (2 + AND1 * R.ft) + (1 - P2) * R.orb * E)));
    let E2 = 1; for (let i = 0; i < 40; i++) E2 = one(R.tov * PUT_TOV, E2);
    return one(R.tov, E2);
  }
  function solveScale(R, target) { let lo = 0.3, hi = 2.2; for (let i = 0; i < 50; i++) { const mid = (lo + hi) / 2; if (epp(R, mid) < target) lo = mid; else hi = mid; } return (lo + hi) / 2; }

  /* ---------- the game ---------- */
  // proj: {pA, pB, poss} from the Analysis model (pA/pB already include home court).
  // opts: {seed, venue:'A'|'B'|'N', tactics:{A:[{t,tac}], B:[{t,tac}]}, ai:{A:bool,B:bool}}
  function play(A, B, proj, L, opts) {
    opts = opts || {}; const rule = RULES.modern, r = makeRng(opts.seed || 'cbbq');
    const ppp = { A: proj.pA / proj.poss, B: proj.pB / proj.poss };
    const T = { A, B }, other = s => (s === 'A' ? 'B' : 'A');
    const base = { A: rates(A, B, L, DEF_TAC, DEF_TAC), B: rates(B, A, L, DEF_TAC, DEF_TAC) };
    const scale = { A: solveScale(base.A, ppp.A), B: solveScale(base.B, ppp.B) };
    const form = { A: 1 + VAR.form * normal(r), B: 1 + VAR.form * normal(r) };  // game-to-game shooting variability
    const tl = opts.tactics || { A: [], B: [] };
    const tacAt = (s, t) => { let c = DEF_TAC; for (const x of (tl[s] || [])) if (x.t <= t) c = { ...c, ...x.tac }; return c; };
    const ev = [], sc = { A: 0, B: 0 }, box = {}, pbox = { A: {}, B: {} }, fouls = { A: 0, B: 0 }, tos = { A: rule.timeouts, B: rule.timeouts };
    for (const s of ['A', 'B']) box[s] = { fgm: 0, fga: 0, tpm: 0, tpa: 0, ftm: 0, fta: 0, orb: 0, drb: 0, ast: 0, tov: 0, stl: 0, blk: 0, pf: 0, poss: 0, pts: 0, exp: 0 };
    const hasP = { A: A.players.length > 0, B: B.players.length > 0 };
    const on = { A: [], B: [] }, played = { A: {}, B: {} };
    for (const s of ['A', 'B']) for (const p of T[s].players) { played[s][p.pid] = 0; pbox[s][p.pid] = { name: p.name, min: 0, pts: 0, fgm: 0, fga: 0, tpm: 0, tpa: 0, ftm: 0, fta: 0, reb: 0, ast: 0, stl: 0, blk: 0, tov: 0 }; }
    function lineup(s, elapsed, total, closing) {
      if (!hasP[s]) return; const ps = T[s].players; const prev = on[s].map(p => p.pid).join();
      let pick;
      if (elapsed === 0 || closing) pick = [...ps].sort((a, b) => b.mt - a.mt).slice(0, 5);
      else { const frac = Math.min(1, (elapsed + 240) / total); pick = [...ps].sort((a, b) => (b.mt * frac * 60 - played[s][b.pid]) - (a.mt * frac * 60 - played[s][a.pid])).slice(0, 5); }
      on[s] = pick; const now = pick.map(p => p.pid).join();
      if (prev && prev !== now) { const ins = pick.filter(p => !prev.includes(p.pid)).map(p => p.name); if (ins.length) push(s, 'SUB', { text: `${T[s].name} substitution: ${ins.join(', ')} in` }); }
    }
    const who = (s, k) => hasP[s] ? pickW(r, on[s], on[s].map(p => Math.max(p[k], 0.002))) : null;
    const P = (s, p, k, n = 1) => { if (p) pbox[s][p.pid][k] += n; };
    let per = 1, clock = rule.half, elapsed = 0, lastRun = { s: null, n: 0 }, off = null;
    const userTO = { A: [...((opts.timeouts || {}).A || [])], B: [...((opts.timeouts || {}).B || [])] };
    let lead = 0, leadChanges = 0, ties = 0, biggest = { A: 0, B: 0 }, mediaIdx = 0;
    function push(s, type, o) {
      const e = { i: ev.length, per, clock: Math.max(0, Math.round(clock)), t: Math.round(elapsed), tr: elapsed, o: off, team: s, type, sA: sc.A, sB: sc.B, ...o }; ev.push(e); return e;
    }
    function score(s, n, e) {
      sc[s] += n; box[s].pts += n; e.sA = sc.A; e.sB = sc.B; e.pts = n;
      const m = sc.A - sc.B, nl = m > 0 ? 1 : m < 0 ? -1 : 0;
      if (nl && lead && nl !== lead) { leadChanges++; e.leadChange = true; } if (!nl && n) { ties++; e.tie = true; } if (nl) lead = nl;
      biggest.A = Math.max(biggest.A, m); biggest.B = Math.max(biggest.B, -m);
      if (lastRun.s === s) lastRun.n += n; else lastRun = { s, n }; e.run = { ...lastRun };
    }
    const fmtc = c => `${Math.floor(c / 60)}:${String(Math.floor(c % 60)).padStart(2, '0')}`;
    const nm = (s, p) => (p ? p.name : T[s].name);
    function addTime(d) { const x = Math.min(d, clock); clock -= x; elapsed += x; for (const s of ['A', 'B']) for (const p of on[s]) played[s][p.pid] += x; return x; }
    function shotXY(three, s) { const ang = (r() - 0.5) * Math.PI * 0.95, d = three ? 22.5 + r() * 4.5 : (r() < 0.55 ? 1 + r() * 5 : 6 + r() * 14);
      return { x: Math.round((Math.sin(ang) * d) * 10) / 10, y: Math.round((Math.cos(ang) * d + 5.25) * 10) / 10 }; }

    // one possession for side s; returns nothing (time, events, score recorded)
    function possession(s) {
      const d = other(s), tO = tacAt(s, elapsed), tD = tacAt(d, elapsed); off = s;
      const R = rates(T[s], T[d], L, tO, tD), m0 = scale[s] * form[s];
      // scoring regresses toward this game's expectation as the game goes on (calibrated so the spread of margins matches
      // the Analysis model's validated sigma; see docs/game/play-mode.md)
      const m = m0 * clamp(1 - VAR.revert * (sc[s] - box[s].exp), 0.7, 1.3);
      const dur0 = VAR.pace * (2 * rule.half) / (2 * proj.poss) * (TACTICS.tempo[tO.tempo] || {}).dur * ((TACTICS.defense[tD.defense] || {}).dur || 1);
      box[s].poss++; box[s].exp += epp(R, m0);
      const margin = (s === 'A' ? 1 : -1) * (sc.A - sc.B), late = per >= 2 && clock <= 60;
      // late-game intentional foul by the trailing defense (auto unless the trailing coach switched it off)
      if (late && margin >= 1 && margin <= 8 && clock > 2 && tD.foul !== 'never') {
        addTime(Math.min(clock, 2 + r() * 4)); fouls[d]++; box[d].pf++;
        const p = who(s, 'wf'); push(d, 'FOUL', { text: `${T[d].name} foul to stop the clock (${fouls[d]} team fouls)`, foul: true });
        return freeThrows(s, d, p, 2, R, true);
      }
      let dur = clamp(dur0 * (0.55 + r() * 0.9), 4, rule.shotClock - 1);
      if (late && margin > 0) dur = Math.min(rule.shotClock - 1, Math.max(dur, 24)); // leader drains the shot clock
      if (late && margin < 0 && clock < 12) dur = Math.max(1, clock - 1 - r() * 3);   // trailing team plays for a quick look
      if (addTime(dur) < dur && clock <= 0 && r() < 0.5) { push(s, 'END_HOLD', { text: margin > 0 ? `${T[s].name} run out the clock` : `${T[s].name} can't get a shot off before the buzzer` }); return; }
      chance(s, d, R, m, R.tov, margin);
    }
    function chance(s, d, R, m, tovP, margin) {
      if (r() < tovP) {
        box[s].tov++; const p = who(s, 'wt'); P(s, p, 'tov');
        const sr = clamp(T[d].stlpg / (proj.poss * L.tov / 100), 0.25, 0.75);
        if (r() < sr) { box[d].stl++; const st = who(d, 'ws'); P(d, st, 'stl'); push(s, 'TOV', { text: `Turnover ${nm(s, p)}, stolen by ${nm(d, st)}`, steal: true, player: p && p.pid }); }
        else push(s, 'TOV', { text: `Turnover by ${nm(s, p)}`, player: p && p.pid });
        return;
      }
      const late3 = per >= 2 && clock < 25 && margin <= -3 && margin >= -8;
      if (!late3 && r() < R.q) { // shooting foul, two shots
        fouls[d]++; box[d].pf++; const p = who(s, 'wf'); push(d, 'FOUL', { text: `Shooting foul on ${T[d].name} (${fouls[d]} team fouls)`, foul: true });
        return freeThrows(s, d, p, 2, R, false);
      }
      const three = late3 || r() < R.s3, p = who(s, three ? 'w3' : 'w2');
      const pr = clamp((three ? R.p3 * (p ? p.r3 : 1) : R.p2 * (p ? p.r2 : 1)) * m, 0.05, 0.85);
      box[s].fga++; P(s, p, 'fga'); if (three) { box[s].tpa++; P(s, p, 'tpa'); }
      const xy = shotXY(three, s);
      if (r() < pr) {
        box[s].fgm++; P(s, p, 'fgm'); if (three) { box[s].tpm++; P(s, p, 'tpm'); }
        let a = null; if (r() < T[s].astr && hasP[s]) { const mates = on[s].filter(x => x !== p); a = pickW(r, mates, mates.map(x => Math.max(x.wa, 0.002))); box[s].ast++; P(s, a, 'ast'); }
        const e = push(s, three ? '3PM' : '2PM', { text: `${nm(s, p)} ${three ? 'hits a three' : r() < 0.4 ? 'scores at the rim' : 'makes a jumper'}${a ? ` (assist ${a.name})` : ''}`, xy, player: p && p.pid, made: true });
        P(s, p, 'pts', three ? 3 : 2); score(s, three ? 3 : 2, e);
        if (!three && r() < AND1) { fouls[d]++; box[d].pf++; push(d, 'FOUL', { text: `And one! Foul on ${T[d].name}`, foul: true }); freeThrows(s, d, p, 1, R, false, true); }
        return;
      }
      let blk = null; if (!three && r() < clamp(T[d].blkpg / 20, 0.03, 0.22)) { box[d].blk++; blk = who(d, 'wb'); P(d, blk, 'blk'); }
      push(s, three ? '3PA' : '2PA', { text: blk ? `${nm(s, p)} is blocked by ${nm(d, blk)}` : `${nm(s, p)} misses ${three ? 'a three' : r() < 0.5 ? 'in the paint' : 'a jumper'}`, xy, player: p && p.pid, made: false });
      rebound(s, d, R, m, R.orb, margin);
    }
    function rebound(s, d, R, m, orbP, margin) {
      if (r() < orbP) { box[s].orb++; const p = who(s, 'wr'); P(s, p, 'reb'); push(s, 'ORB', { text: `Offensive rebound ${nm(s, p)}` }); addTime(Math.min(clock, 2 + r() * 6)); if (clock > 0) chance(s, d, R, m, R.tov * PUT_TOV, margin); }
      else { box[d].drb++; const p = who(d, 'wr'); P(d, p, 'reb'); push(d, 'DRB', { text: `Rebound ${nm(d, p)}`, quiet: true }); }
    }
    function freeThrows(s, d, p, n, R, intentional, and1) {
      for (let i = 0; i < n; i++) {
        const pr = clamp(R.ft * (p ? p.rf : 1), 0.4, 0.95); box[s].fta++; P(s, p, 'fta');
        if (r() < pr) { box[s].ftm++; P(s, p, 'ftm'); P(s, p, 'pts'); const e = push(s, 'FTM', { text: `${nm(s, p)} makes free throw ${n > 1 ? `${i + 1} of ${n}` : ''}`.trim(), player: p && p.pid, made: true }); score(s, 1, e); }
        else { push(s, 'FTA', { text: `${nm(s, p)} misses free throw ${n > 1 ? `${i + 1} of ${n}` : ''}`.trim(), player: p && p.pid, made: false }); if (i === n - 1) return rebound(s, d, R, scale[s] * form[s], R.orb * FT_ORB, 0); }
      }
    }
    function mediaCheck() {
      const mt = rule.media[mediaIdx]; if (per > 2 || mt == null || clock > mt) return;
      mediaIdx++; push(null, 'MEDIA', { text: `Media timeout. ${T.A.name} ${sc.A}, ${T.B.name} ${sc.B}`, stop: true });
      for (const s of ['A', 'B']) lineup(s, elapsed, 2 * rule.half, per === 2 && clock <= 240 && Math.abs(sc.A - sc.B) <= 10);
    }
    function aiTimeout(s) {
      if (!(opts.ai && opts.ai[s] === false) && tos[s] > 0 && lastRun.s === other(s) && lastRun.n >= 8 && !lastRun.called) {
        tos[s]--; lastRun.called = true; push(s, 'TIMEOUT', { text: `Timeout ${T[s].name} after a ${lastRun.n}-0 run`, stop: true, left: tos[s] });
      }
    }

    // tip-off
    for (const s of ['A', 'B']) lineup(s, 0, 2 * rule.half, false);
    let poss = r() < 0.5 ? 'A' : 'B', first = poss;
    push(poss, 'TIP', { text: `${T[poss].name} win the opening tip`, stop: false });
    let periods = [{ per: 1, len: rule.half }];
    while (true) {
      while (clock > 0) {
        for (const s of ['A', 'B']) while (userTO[s].length && userTO[s][0] <= elapsed) {   // coach timeouts called from the UI
          userTO[s].shift(); if (tos[s] > 0) { tos[s]--; push(s, 'TIMEOUT', { text: `Timeout ${T[s].name}`, stop: true, left: tos[s], user: true }); }
        }
        possession(poss);
        if (opts.until && opts.until(ev)) return finish(true);
        poss = other(poss); mediaCheck(); aiTimeout(poss === 'A' ? 'B' : 'A'); aiTimeout(poss);
      }
      if (per === 1) {
        push(null, 'HALF', { text: `Halftime: ${T.A.name} ${sc.A}, ${T.B.name} ${sc.B}`, stop: true, box: JSON.parse(JSON.stringify(box)) });
        per = 2; clock = rule.half; mediaIdx = 0; fouls.A = fouls.B = 0; tos.A = Math.min(tos.A, 3); tos.B = Math.min(tos.B, 3); poss = other(first);
        for (const s of ['A', 'B']) lineup(s, elapsed, 2 * rule.half, false);
        periods.push({ per: 2, len: rule.half });
      } else if (sc.A === sc.B) {
        push(null, 'END_REG', { text: per === 2 ? `End of regulation, tied ${sc.A}-${sc.B}. Overtime!` : `Still tied ${sc.A}-${sc.B}. Another overtime!`, stop: true });
        per++; clock = rule.ot; tos.A++; tos.B++; poss = r() < 0.5 ? 'A' : 'B';
        for (const s of ['A', 'B']) lineup(s, elapsed, 2 * rule.half, true);
        periods.push({ per, len: rule.ot });
      } else break;
    }
    return finish(false);

    function finish(partial) {
      const w = sc.A > sc.B ? 'A' : 'B';
      if (!partial) push(null, 'FINAL', { text: `Final${per > 2 ? (per === 3 ? ' (OT)' : ` (${per - 2}OT)`) : ''}: ${T[w].name} win ${Math.max(sc.A, sc.B)}-${Math.min(sc.A, sc.B)}`, stop: true });
      for (const s of ['A', 'B']) for (const p of T[s].players) pbox[s][p.pid].min = Math.round(played[s][p.pid] / 60);
      return { seed: opts.seed, events: ev, score: { ...sc }, winner: w, ot: Math.max(0, per - 2), box, pbox, hasPlayers: hasP,
        leadChanges, ties, biggest, periods, scale, form, ppp, rules: rule.label };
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
        for (const k of ['pts', 'fgm', 'fga', 'tpm', 'tpa', 'ftm', 'fta', 'ast', 'stl', 'blk', 'tov']) {
          const tk = k === 'pts' ? g.score[s] : b[k]; if (sum(k) !== tk) errs.push(`${s} player ${k} ${sum(k)} != team ${tk}`);
        }
        if (sum('reb') !== b.orb + b.drb) errs.push(`${s} player reb != team reb`);
      }
    }
    const ev = g.events.filter(e => e.pts); let a = 0, b = 0; for (const e of ev) { if (e.team === 'A') a += e.pts; else b += e.pts; }
    if (a !== g.score.A || b !== g.score.B) errs.push('play-by-play points do not sum to the final score');
    if (g.score.A === g.score.B) errs.push('tie');
    return errs;
  }

  const api = { play, teamProfile, league, reconcile, makeRng, epp, rates, solveScale, TACTICS, DEF_TAC, VAR, RULES };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.CBBQPlay = api;
})(typeof window !== 'undefined' ? window : globalThis);
