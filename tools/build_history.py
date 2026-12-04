"""Build CBBQuant history.json from tdub29/cbb's cbb_training_clean.csv (BartTorvik team stats, 2008-2026)."""
import csv, json, statistics as st, sys
src, out = sys.argv[1], sys.argv[2]
rows = list(csv.DictReader(open(src, encoding='utf-8')))
F = [('O', 'AdjOE'), ('D', 'AdjDE'), ('T', 'Adj T.'), ('e', 'EFG%'), ('p3', '3P%D'), ('ft', 'OPFT%')]
def num(v):
    try: return float(v)
    except (TypeError, ValueError): return None
seasons = {}
data = []
for x in rows:
    y = int(float(x['year']))
    v = {k: num(x[c]) for k, c in F}
    if any(v[k] is None for k in ('O', 'D', 'T')): continue
    seed = int(float(x['seed'])) if num(x['seed']) else 0
    rd = int(float(x['round'])) if num(x['round']) is not None else (-2 if seed else -1)  # -2 First Four loss, -1 no tournament
    w, l = num(x.get('W')), num(x.get('L'))
    data.append([y, x['Team'].strip(), (x.get('Conf') or '').strip(), int(w or 0), int(l or 0), seed, rd] + [round(v[k], 2) if v[k] is not None else None for k, _ in F])
    seasons.setdefault(y, []).append(v)
stats = {}
for y, vs in seasons.items():
    stats[y] = {}
    for k, _ in F:
        a = [v[k] for v in vs if v[k] is not None]
        stats[y][k] = [round(st.mean(a), 3), round(st.pstdev(a), 3)]
# season ranks for O (desc) and D (asc), for the champion's checklist
for y in seasons:
    ys = [r for r in data if r[0] == y]
    for i, r in enumerate(sorted(ys, key=lambda r: -r[7])): r.append(i + 1)
    for i, r in enumerate(sorted(ys, key=lambda r: r[8])): r.append(i + 1)
out_obj = {'source': 'BartTorvik team stats via github.com/tdub29/cbb (cbb_training_clean.csv)', 'cols': ['y', 'team', 'conf', 'w', 'l', 'seed', 'rd', 'O', 'D', 'T', 'e', 'p3', 'ft', 'rkO', 'rkD'],
           'rd': {'-1': 'Missed tournament', '-2': 'First Four', '0': 'Round of 64', '1': 'Round of 32', '2': 'Sweet 16', '3': 'Elite 8', '4': 'Final Four', '5': 'Runner-up', '6': 'Champion'},
           'seasons': stats, 'rows': data}
json.dump(out_obj, open(out, 'w'), separators=(',', ':'))
champs = [r for r in data if r[6] == 6]
both = [r for r in champs if r[13] <= 25 and r[14] <= 25]
print(len(data), 'team-seasons;', len(seasons), 'seasons; champions', len(champs), '; champs top-25 O and D:', len(both), [(r[0], r[1], r[13], r[14]) for r in champs if not (r[13] <= 25 and r[14] <= 25)])
