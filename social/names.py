#!/usr/bin/env python3
"""Recognizable school names for graphics and captions: "North Texas", not "N Texas"; "Loyola Marymount", not
"Loyola Mymt". Data files keep their short ids and names; only what fans read changes.

  python3 social/names.py            list every name that changes
"""
import json, os, re

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OVERRIDE = {
    "loyola-mymt": "Loyola Marymount", "florida-intl": "FIU", "e-tennessee-st": "ETSU", "miss-valley-st": "Mississippi Valley State",
    "mt-st-mary-s": "Mount St. Mary's", "nw-state": "Northwestern State", "cs-bakersfield": "Cal State Bakersfield",
    "cs-fullerton": "Cal State Fullerton", "cs-northridge": "Cal State Northridge", "nc-asheville": "UNC Asheville",
    "nc-greensboro": "UNC Greensboro", "nc-wilmington": "UNC Wilmington", "nc-state": "NC State", "nc-a-t": "North Carolina A&T",
    "nc-central": "North Carolina Central", "sc-upstate": "USC Upstate", "s-carolina-st": "South Carolina State",
    "se-missouri-st": "Southeast Missouri State", "se-louisiana": "Southeast Louisiana", "st-john-s": "St. John's",
    "saint-mary-s": "Saint Mary's", "st-bonaventure": "St. Bonaventure", "st-thomas": "St. Thomas", "saint-peter-s": "Saint Peter's",
    "saint-joseph-s": "Saint Joseph's", "texas-a-m-cc": "Texas A&M-Corpus Christi", "abl-christian": "Abilene Christian",
    "ar-pine-bluff": "Arkansas-Pine Bluff", "lsu-new-orleans": "New Orleans", "siu-edward": "SIU Edwardsville",
    "f-dickinson": "Fairleigh Dickinson", "g-washington": "George Washington", "j-madison": "James Madison",
    "middle-tenn": "Middle Tennessee", "tenn-tech": "Tennessee Tech", "fgcu": "FGCU", "sf-austin": "Stephen F. Austin",
    "hou-christian": "Houston Christian", "purdue-fw": "Purdue Fort Wayne", "iu-indy": "IU Indy", "ut-rio-grande": "UT Rio Grande Valley",
    "coastal-car": "Coastal Carolina", "charleston-so": "Charleston Southern", "maryland-es": "Maryland Eastern Shore",
    "illinois-chicago": "UIC", "kansas-city": "Kansas City", "ul-monroe": "UL Monroe", "e-texas-a-m": "East Texas A&M",
    "detroit-mercy": "Detroit Mercy", "georgia-so": "Georgia Southern", "texas-so": "Texas Southern", "southern-miss": "Southern Miss", "c-connecticut": "Central Connecticut", "liu": "LIU",
}
DIR = {"N": "North", "S": "South", "E": "East", "W": "West", "C": "Central", "NW": "Northwestern", "SE": "Southeast"}
STATEISH = {"N": "Northern", "S": "Southern", "E": "Eastern", "W": "Western", "C": "Central"}

_data = None


def _teams():
    global _data
    if _data is None:
        try:
            _data = {t["id"]: t["name"] for t in json.load(open(os.path.join(ROOT, "data.json")))["teams"]}
        except Exception:
            _data = {}
    return _data


def display(tid, short=None):
    """The name fans know. Directional prefixes follow each school's usage (North Texas, Northern Iowa)."""
    if tid in OVERRIDE:
        return OVERRIDE[tid]
    n = short or _teams().get(tid) or tid
    w = n.split()
    if w and w[0] in DIR and len(w) > 1:
        # schools named "Northern/Southern/Eastern/Western X" vs "North/South/East/West X"
        full = {"N Iowa": "Northern Iowa", "N Illinois": "Northern Illinois", "N Kentucky": "Northern Kentucky",
                "N Arizona": "Northern Arizona", "N Colorado": "Northern Colorado", "S Illinois": "Southern Illinois",
                "S Indiana": "Southern Indiana", "S Utah": "Southern Utah", "E Illinois": "Eastern Illinois",
                "E Kentucky": "Eastern Kentucky", "E Michigan": "Eastern Michigan", "E Washington": "Eastern Washington",
                "W Illinois": "Western Illinois", "W Kentucky": "Western Kentucky", "W Michigan": "Western Michigan",
                "W Carolina": "Western Carolina", "C Michigan": "Central Michigan", "C Arkansas": "Central Arkansas"}.get(" ".join(w[:2]))
        if full:
            n = full + (" " + " ".join(w[2:]) if len(w) > 2 else "")
        else:
            n = " ".join([DIR[w[0]]] + w[1:])
    n = re.sub(r"\bSt$", "State", n)
    n = re.sub(r"\bSt\b(?= [A-Z])", "St.", n) if not n.endswith("State") else n.replace(" St ", " State ")
    return n


if __name__ == "__main__":
    for tid, n in sorted(_teams().items()):
        d = display(tid)
        if d != n:
            print(f"{n:22s} -> {d}")
