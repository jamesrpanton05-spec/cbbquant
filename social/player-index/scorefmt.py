"""Display-only projected final scores. Mirrors finalScores() in index.html and era/index.html.

The model's projected points stay unrounded everywhere they are stored or used. This only chooses the integer pair a
fan sees: never a tie, always the model's projected winner, and the smallest total rounding distortion
(sum of |shown - projected|). Exact-even projections are awarded to `pref` (the home / designated-home team).
"""
import math


def final_scores(a, b, pref="a"):
    d = a - b
    w = "a" if d > 0 else "b" if d < 0 else pref
    best = None
    for A in range(math.floor(a) - 1, math.ceil(a) + 2):
        for B in range(math.floor(b) - 1, math.ceil(b) + 2):
            if (A <= B) if w == "a" else (B <= A):
                continue
            c = abs(A - a) + abs(B - b) + 1e-6 * abs((A + B) - (a + b))
            if best is None or c < best[2]:
                best = (A, B, c)
    return best[0], best[1]


def game_proj(g):
    """{away_id: pts, home_id: pts} from a data.json game row (m = home-side margin, tt = total). Ties go to home."""
    if g.get("tt") is None or g.get("m") is None:
        return {}
    a_pts, b_pts = (g["tt"] - g["m"]) / 2, (g["tt"] + g["m"]) / 2
    A, B = final_scores(a_pts, b_pts, pref="b")
    return {g["a"]: A, g["b"]: B}


if __name__ == "__main__":
    cases = [(64.4, 64.3), (64.3, 64.4), (64.5, 64.5), (70.49, 69.51), (81.6, 60.2), (64.0, 64.0), (72.5, 72.49)]
    for a, b in cases:
        A, B = final_scores(a, b)
        assert A != B and ((A > B) == (a > b) or a == b), (a, b, A, B)
        print(a, b, "->", A, B)
