# Prune the evidence

This repository tests a thesis; it is not a reading list. A source that has stopped
moving anything is retired, so that what the page shows stays sharp and every
number on it still has a reason to be there. The build warns when the active
signals pass about ten for each part of the picture (each lever, the loop and the
cache). Run this on the weekly deep pass, and on any day that warning fires.

## 1. List the candidates

```
python3 - <<'PY'
import collections, glob, json
refs = collections.defaultdict(set)
def walk(o, where):
    if isinstance(o, dict):
        for k, v in o.items():
            if k == "signals" and isinstance(v, list):
                for s in v: refs[s].add(where)
            elif k == "signal" and isinstance(v, str): refs[v].add(where)
            else: walk(v, where)
    elif isinstance(o, list):
        for x in o: walk(x, where)
for f in ["map", "figures", "thesis", "course", "tensions", "watchlist", "roster", "model"]:
    walk(json.load(open(f"data/{f}.json")), f)
for p in sorted(glob.glob("data/signals/*.json")):
    s = json.load(open(p))
    if s["status"] == "active":
        bears = ",".join(b["claim"] + b["direction"][0] for b in s["bears_on"])
        print(len(refs[s["id"]]), s["published"], s["read"], s["id"], bears, sorted(refs[s["id"]]))
PY
```

Read the list from the top: fewest places citing it first. Candidates, strongest
first:

- **Superseded.** A newer source from the same team, or on the same measurement,
  says the same thing better. Set `status: superseded` and `superseded_by`.
- **Relayed and thin.** Never opened first-hand, older than sixty days, and cited
  in one place only. Open it now; if it still earns its place, mark it `opened`
  and keep it. If not, retire it.
- **Orphaned.** It bears only on claims that were retired or merged.
- **No numbers.** A positioning piece or announcement whose point a measured
  source now carries.

## 2. Never retire

- The only source behind a number on the page: a figure row, the `bought` of a
  lever or of a cache move, a matrix cell's `number`, a build step's `bought`, or
  a front-page point.
- The only evidence against a claim, or the only mixed evidence. The build warns
  about a claim with no counter-evidence; do not create one by pruning.
- The signal behind a roster entry, while the entry stands.
- Anything added in the last fourteen days, unless adding it was a mistake.

## 3. Retire cleanly

For each one:

- Set `status` to `retired`, or to `superseded` with `superseded_by`.
- Remove its id from every list that cites it: levers, cache moves, matrix cells,
  build steps, open ground and the loop in `data/map.json`; points in
  `data/thesis.json`; implications in `data/course.json`; tension sides in
  `data/tensions.json`; loop stages in `data/model.json`. If it was a figure row,
  replace the row with a better source or drop it and fix the caption.
- `grep -rn "<id>" data/` should then find only the signal's own file and cycle
  records. The build also warns about any part of the page still citing it.

## 4. Record it

One `retired` change per signal in today's cycle record, each with its reason in a
line. The summary says how many were retired and how many remain active.

## 5. Validate

```
python3 scripts/build.py --check
```

Zero errors, and the signal-count warning gone or explained in the summary.
