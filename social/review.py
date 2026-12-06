#!/usr/bin/env python3
"""Open (or refresh) one GitHub review issue per post that is held for approval.

  python3 social/review.py --date D [--repo owner/name]

A post is held when post.json has validate: true and status 'scheduled': flagged projections, new templates that the
owner hasn't approved yet, or anything else the pipeline isn't sure about (review_reason says which). Adding the
'approved' label to the issue publishes the post (publish-post.yml). Needs the gh CLI and GH_TOKEN.
"""
import argparse, glob, json, os, subprocess

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
REASON = {None: "This projection is **flagged**: the model and the market disagree by an unusually large margin. Check injuries and lineups."}


def gh(*a, inp=None):
    return subprocess.run(["gh", *a], capture_output=True, text=True, input=inp).stdout.strip()


def body(m, repo):
    d = os.path.join("social", "posts", m["id"])
    reason = m.get("review_reason") or REASON[None]
    imgs = "\n".join(f"![{n}](https://raw.githubusercontent.com/{repo}/main/{d}/{n})" for n in m["slides"])
    cap = open(os.path.join(ROOT, d, "caption.txt")).read()
    ev = m.get("evidence")
    evs = ("\n**Evidence (frozen pregame records):** `" + json.dumps(ev) + "`\n") if ev else ""
    return (f"**Held for review:** {reason}\n\nSeries: **{m['series']}** · scheduled {m.get('publish_at')}\n\n{imgs}\n{evs}\n"
            f"```\n{cap}```\nAdd the **approved** label to publish now. Close the issue to skip it.\n"
            f"To let this series publish automatically from now on, set its entry under `templates` in social/config.json to `auto`.\n"
            f"<!-- post-id:{m['id']} -->\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", "jamesrpanton05-spec/cbbquant"))
    a = ap.parse_args()
    for lab, col in (("post-approval", "FF6A13"), ("needs-attention", "D93F0B"), ("approved", "2FD27A")):
        gh("label", "create", lab, "--color", col)
    for f in sorted(glob.glob(os.path.join(ROOT, "social", "posts", a.date, "*", "post.json"))):
        m = json.load(open(f))
        if not (m.get("validate") and m.get("status") == "scheduled"):
            continue
        title = f"Approve post: {m['id']}"
        ex = gh("issue", "list", "--state", "open", "--label", "post-approval", "--search", f'"{m["id"]}" in:title', "--json", "number", "--jq", ".[0].number")
        b = body(m, a.repo)
        if ex:
            gh("issue", "edit", ex, "--body-file", "-", inp=b)
        else:
            gh("issue", "create", "--title", title, "--label", "post-approval", "--label", "needs-attention", "--body-file", "-", inp=b)
        print("review issue:", m["id"])


if __name__ == "__main__":
    main()
