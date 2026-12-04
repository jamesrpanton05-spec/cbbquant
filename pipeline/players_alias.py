"""TeamRankings spelling (data.json) -> BartTorvik spelling key, inverted from the alias table in tools/players.js."""
import json, os, re

from lib import norm

_rev = None


def torvik_key(tr_name):
    global _rev
    if _rev is None:
        src = open(os.path.join(os.path.dirname(__file__), "..", "tools", "players.js")).read()
        m = re.search(r"const ALIAS = (\{.*?\});", src)
        fwd = json.loads(m.group(1)) if m else {}
        _rev = {v: k for k, v in fwd.items()}
    k = norm(tr_name)
    return _rev.get(k, k)
