#!/usr/bin/env python3
"""Validate data/ and render index.html + BRIEF.md.

Stdlib only, Python 3.8+. Deterministic: the same data always produces the
same output, so git diffs show real changes only.

    python3 scripts/build.py           # validate, then write index.html and BRIEF.md
    python3 scripts/build.py --check   # validate only

Exit code 1 if any error is found. Warnings never fail the build; they are the
discipline checks an update cycle is expected to clear or consciously accept.
"""
import datetime
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

KINDS = {"blog", "paper", "repo", "product", "benchmark", "talk", "critique", "essay"}
DIRECTIONS = {"supports", "challenges", "complicates"}
VERIFICATION = {"self-reported", "public-run", "third-party", "unverified"}
SIGNAL_STATUS = {"active", "superseded", "retired"}
READ = {"opened", "relayed"}
CLAIM_STATUS = {"active", "retired", "merged"}
TENSION_STATUS = {"open", "leaning", "settled"}
WATCH_STATUS = {"open", "hit", "miss", "dropped"}
VERDICTS = {"holding", "sharpen", "unsupported", "wrong"}
CHANGE_TYPES = {"added", "revised", "retired", "confidence", "tension", "watch", "course", "model"}
LOOP_STATUS = {"working", "bottleneck", "unproven"}
FIGURE_TYPES = {"pairs", "bars"}
LEVER_STATUS = {"working", "early", "planned"}
ROSTER_STAGES = {"production", "upstream", "research", "claimed", "retracted"}
HOW_IDS = {"choose", "train", "rewrite"}

# Word caps. The page is figure-first; prose that outgrows these belongs behind a link.
CAPS = {"intro": 120, "roster.gist": 28, "map.umbrella": 60, "lever.question": 24, "lever.adapts": 34, "lever.listens": 34,
        "lever.bought": 44, "lever.connects": 50, "step.do": 44, "step.bought": 48, "step.watch": 36, "picture.head": 9, "picture.text": 34, "verdict.short": 18, "figure.takeaway": 22,
        "signal.gist": 85, "signal.changes": 55, "signal.caveats": 70,
        "matrix.intro": 50, "axis.desc": 36, "cell.head": 9, "cell.stat": 8, "cell.text": 42, "cell.number": 36, "lever.story": 42, "walk.request": 50,
        "picture.intro": 50, "picture.note": 24, "lever.then": 14, "lever.now": 14, "cache.text": 60, "move.what": 36, "move.bought": 44}

errors, warnings = [], []


def err(msg):
    errors.append(msg)


def warn(msg):
    warnings.append(msg)


def load(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        err(f"{path.relative_to(ROOT)}: file is missing")
    except json.JSONDecodeError as exc:
        err(f"{path.relative_to(ROOT)}: invalid JSON ({exc})")
    return None


def is_date(value):
    try:
        datetime.date.fromisoformat(value)
        return True
    except (TypeError, ValueError):
        return False


def is_published(value):
    """A full date, a month (YYYY-MM) when the page gives no day, or 'undated'."""
    if value == "undated" or is_date(value):
        return True
    return isinstance(value, str) and len(value) == 7 and is_date(value + "-01")


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def need(obj, fields, where):
    """Every field must be present and non-empty."""
    ok = True
    for field in fields:
        if obj.get(field) in (None, "", []):
            err(f"{where}: '{field}' is missing or empty")
            ok = False
    return ok


def cap(text, key, where):
    n = len(str(text or "").split())
    if n > CAPS[key]:
        warn(f"{where}: {n} words, cap is {CAPS[key]}. Cut it; the detail belongs behind the link.")


def main():
    check_only = "--check" in sys.argv

    meta = load(DATA / "meta.json") or {}
    model = load(DATA / "model.json") or {}
    thesis = load(DATA / "thesis.json") or {}
    tensions = load(DATA / "tensions.json") or []
    watch = load(DATA / "watchlist.json") or {}
    course = load(DATA / "course.json") or {}
    glossary = load(DATA / "glossary.json") or []
    figures = load(DATA / "figures.json") or []
    roster = load(DATA / "roster.json") or {}
    bigmap = load(DATA / "map.json") or {}

    signals = []
    for path in sorted((DATA / "signals").glob("*.json")):
        sig = load(path)
        if sig is not None:
            sig["_file"] = path.stem
            signals.append(sig)

    cycles = []
    for path in sorted((DATA / "cycles").glob("*.json")):
        cyc = load(path)
        if cyc is not None:
            cyc["_file"] = path.stem
            cycles.append(cyc)

    layer_ids = {x["id"] for x in model.get("layers", [])}
    mech_ids = {x["id"] for x in model.get("mechanisms", [])}
    venue_ids = {x["id"] for x in model.get("venues", [])}
    claim_ids = {c.get("id") for c in thesis.get("claims", [])}

    # ---- meta
    need(meta, ["title", "tagline", "started", "cadence_days", "repo"], "meta.json")

    # ---- signals (first, so everything else can point at them)
    signal_ids = set()
    evidence = {cid: {d: 0 for d in DIRECTIONS} for cid in claim_ids}
    for sig in signals:
        sid = sig.get("id", "?")
        where = f"signals/{sig['_file']}.json"
        if sid != sig["_file"]:
            err(f"{where}: id '{sid}' must equal the file name")
        if sid in signal_ids:
            err(f"{where}: duplicate id")
        signal_ids.add(sid)
        need(sig, ["id", "title", "url", "org", "published", "added", "kind", "layers", "mechanism", "venue", "gist", "changes", "caveats", "read", "status"], where)
        if not str(sig.get("url", "")).startswith("http"):
            err(f"{where}: url must be absolute")
        if not is_published(sig.get("published")):
            err(f"{where}: published must be YYYY-MM-DD, YYYY-MM or 'undated'. Never guess a date.")
        for link in sig.get("also") or []:
            if not link.get("label") or not str(link.get("url", "")).startswith("http"):
                err(f"{where}: each 'also' entry needs a label and an absolute url")
        if not is_date(sig.get("added")):
            err(f"{where}: added must be YYYY-MM-DD")
        if sig.get("kind") not in KINDS:
            err(f"{where}: kind must be one of {sorted(KINDS)}")
        for layer in sig.get("layers") or []:
            if layer not in layer_ids:
                err(f"{where}: unknown layer '{layer}' (see data/model.json)")
        if sig.get("mechanism") not in mech_ids:
            err(f"{where}: unknown mechanism '{sig.get('mechanism')}'")
        if sig.get("venue") not in venue_ids:
            err(f"{where}: unknown venue '{sig.get('venue')}'")
        if sig.get("status") not in SIGNAL_STATUS:
            err(f"{where}: status must be one of {sorted(SIGNAL_STATUS)}")
        if sig.get("read") not in READ:
            err(f"{where}: read must be 'opened' (the cycle agent read the page itself) or 'relayed'")
        for bear in sig.get("bears_on") or []:
            if bear.get("claim") not in claim_ids:
                err(f"{where}: bears_on names unknown claim '{bear.get('claim')}'")
            elif bear.get("direction") not in DIRECTIONS:
                err(f"{where}: direction must be one of {sorted(DIRECTIONS)}")
            elif sig.get("status") == "active":
                evidence[bear["claim"]][bear["direction"]] += 1
            if not bear.get("note"):
                err(f"{where}: bears_on entry for {bear.get('claim')} needs a 'note' saying how")
        for num in sig.get("numbers") or []:
            need(num, ["metric", "value", "baseline", "verification"], f"{where} numbers")
            if num.get("verification") not in VERIFICATION:
                err(f"{where}: number verification must be one of {sorted(VERIFICATION)}")
        if sig.get("status") == "active" and not sig.get("bears_on"):
            warn(f"{where}: bears on no claim. Say what it changes, or retire it.")
        if sig.get("status") == "superseded" and not sig.get("superseded_by"):
            err(f"{where}: superseded signals need 'superseded_by'")
        for field in ("gist", "changes", "caveats"):
            cap(sig.get(field), f"signal.{field}", f"{where} {field}")

    inactive = {sig.get("id") for sig in signals if sig.get("status") != "active"}

    def known_signals(ids, where):
        for sid in ids or []:
            if sid not in signal_ids:
                err(f"{where}: names unknown signal '{sid}'")
            elif sid in inactive:
                warn(f"{where}: cites '{sid}', which is retired or superseded. Cite its replacement or drop it.")

    active_signals = [s for s in signals if s.get("status") == "active"]
    # About ten signals for each part of the picture: every lever, the loop, and the cache when it is drawn.
    parts = len(bigmap.get("levers") or []) + 1 + (1 if bigmap.get("cache") else 0)
    if len(active_signals) > 10 * parts:
        warn(f"{len(active_signals)} active signals. Each of the {parts} parts of the picture needs about ten; past {10 * parts}, "
             "retire or merge (playbooks/prune.md).")

    # ---- model
    for stage in model.get("loop", []):
        where = f"model.json loop '{stage.get('id')}'"
        need(stage, ["id", "name", "does", "hard", "status"], where)
        if stage.get("status") not in LOOP_STATUS:
            err(f"{where}: status must be one of {sorted(LOOP_STATUS)}")
        known_signals(stage.get("signals"), where)

    # ---- thesis
    need(thesis, ["headline", "subhead", "intro", "picture", "claims"], "thesis.json")
    cap(thesis.get("intro"), "intro", "thesis.json intro")
    picture = thesis.get("picture") or []
    if len(picture) > 5:
        err("thesis.json: 'picture' holds at most 5 points. Replace one; do not add a sixth.")
    for i, point in enumerate(picture):
        where = f"thesis.json picture[{i}]"
        if not isinstance(point, dict):
            err(f"{where}: must be an object with head, text and signals")
            continue
        need(point, ["head", "text", "signals"], where)
        cap(point.get("head"), "picture.head", f"{where} head")
        cap(point.get("text"), "picture.text", f"{where} text")
        known_signals(point.get("signals"), where)
    seen_claims = set()
    for claim in thesis.get("claims", []):
        cid = claim.get("id", "?")
        where = f"thesis.json claim {cid}"
        if cid in seen_claims:
            err(f"{where}: duplicate id")
        seen_claims.add(cid)
        need(claim, ["id", "short", "statement", "plain", "confidence", "history", "raise_if", "lower_if", "status"], where)
        conf = claim.get("confidence")
        if not is_number(conf) or not 0 <= conf <= 1:
            err(f"{where}: confidence must be a number between 0 and 1")
        if claim.get("status") not in CLAIM_STATUS:
            err(f"{where}: status must be one of {sorted(CLAIM_STATUS)}")
        hist = claim.get("history") or []
        for point in hist:
            if not is_date(point.get("cycle")):
                err(f"{where}: history entry has a bad 'cycle' date")
            if not point.get("why"):
                err(f"{where}: history entry {point.get('cycle')} needs a 'why'")
        if hist and hist[-1].get("confidence") != conf:
            err(f"{where}: confidence {conf} does not match the last history entry {hist[-1].get('confidence')}")
        if claim.get("status") == "active":
            ev = evidence.get(cid, {})
            if ev.get("supports", 0) and not (ev.get("challenges", 0) or ev.get("complicates", 0)):
                warn(f"claim {cid}: only supporting evidence is logged. Go and look for the counter-case.")
            if not sum(ev.values()):
                warn(f"claim {cid}: no evidence attached at all.")

    # ---- map: the levers, how they connect, and the build order
    need(bigmap, ["umbrella", "levers", "loop", "build"], "map.json")
    cap(bigmap.get("umbrella"), "map.umbrella", "map.json umbrella")
    clock_ids = {x["id"] for x in model.get("timescales", [])}
    lever_ids = set()
    for lever in bigmap.get("levers") or []:
        lid = lever.get("id", "?")
        where = f"map.json lever '{lid}'"
        if lid in lever_ids:
            err(f"{where}: duplicate id")
        lever_ids.add(lid)
        need(lever, ["id", "n", "name", "question", "adapts", "listens", "clock", "status", "bought", "connects", "signals"], where)
        if lever.get("clock") not in clock_ids:
            err(f"{where}: clock must be one of {sorted(clock_ids)} (see timescales in model.json)")
        if lever.get("status") not in LEVER_STATUS:
            err(f"{where}: status must be one of {sorted(LEVER_STATUS)}")
        for field in ("question", "adapts", "listens", "bought", "connects"):
            cap(lever.get(field), f"lever.{field}", f"{where} {field}")
        known_signals(lever.get("signals"), where)
        for cid in lever.get("claims") or []:
            if cid not in claim_ids:
                err(f"{where}: names unknown claim '{cid}'")
        cap(lever.get("story"), "lever.story", f"{where} story")
    need(bigmap.get("loop") or {}, ["name", "hint", "text", "connects"], "map.json loop")
    cap((bigmap.get("loop") or {}).get("story"), "lever.story", "map.json loop story")

    # The front-page picture: each box shown as it was set before and as it adapts now, coloured by how it adapts.
    pic = bigmap.get("picture")
    if pic:
        need(pic, ["intro", "then_label", "now_label", "then_note", "now_note"], "map.json picture")
        cap(pic.get("intro"), "picture.intro", "map.json picture intro")
        for field in ("then_note", "now_note"):
            cap(pic.get(field), "picture.note", f"map.json picture {field}")
        boxes = [(f"map.json lever '{lv.get('id')}'", lv) for lv in bigmap.get("levers") or []]
        boxes.append(("map.json loop", bigmap.get("loop") or {}))
        if bigmap.get("cache"):
            boxes.append(("map.json cache", bigmap["cache"]))
        for where, box in boxes:
            need(box, ["then", "now"], where)
            cap(box.get("then"), "lever.then", f"{where} then")
            cap(box.get("now"), "lever.now", f"{where} now")
        for lever in bigmap.get("levers") or []:
            how = lever.get("how")
            if not how or any(h not in HOW_IDS for h in how):
                err(f"map.json lever '{lever.get('id')}': 'how' must list one or more of {sorted(HOW_IDS)}, primary first")

    # The cache: what ties the levers together, and the three ways it moves.
    cache = bigmap.get("cache")
    if cache:
        need(cache, ["name", "hint", "text", "connects", "moves"], "map.json cache")
        cap(cache.get("text"), "cache.text", "map.json cache text")
        cap(cache.get("connects"), "lever.connects", "map.json cache connects")
        cap(cache.get("story"), "lever.story", "map.json cache story")
        known_signals(cache.get("signals"), "map.json cache")
        for cid in cache.get("claims") or []:
            if cid not in claim_ids:
                err(f"map.json cache: names unknown claim '{cid}'")
        move_ids = set()
        for mv in cache.get("moves") or []:
            where = f"map.json cache move '{mv.get('id')}'"
            need(mv, ["id", "name", "path", "what", "status", "bought", "signals"], where)
            if mv.get("id") in move_ids:
                err(f"{where}: duplicate id")
            move_ids.add(mv.get("id"))
            if mv.get("status") not in LEVER_STATUS:
                err(f"{where}: status must be one of {sorted(LEVER_STATUS)}")
            cap(mv.get("what"), "move.what", f"{where} what")
            cap(mv.get("bought"), "move.bought", f"{where} bought")
            known_signals(mv.get("signals"), where)

    # The front-page picture: what serving adapts to (columns) by how it adapts (rows).
    matrix = bigmap.get("matrix")
    to_ids, by_ids = set(), set()
    if matrix:
        need(matrix, ["intro", "to", "by", "cells"], "map.json matrix")
        cap(matrix.get("intro"), "matrix.intro", "map.json matrix intro")
        for axis, ids in (("to", to_ids), ("by", by_ids)):
            for item in matrix.get(axis) or []:
                where = f"map.json matrix {axis} '{item.get('id')}'"
                need(item, ["id", "name", "desc"] + (["ask"] if axis == "to" else ["clock"]), where)
                cap(item.get("desc"), "axis.desc", f"{where} desc")
                ids.add(item.get("id"))
        seen_cells = set()
        for cell in matrix.get("cells") or []:
            where = f"map.json matrix cell {cell.get('by')}:{cell.get('to')}"
            need(cell, ["to", "by", "head", "stat", "text", "number", "status", "signals"], where)
            if cell.get("to") not in to_ids or cell.get("by") not in by_ids:
                err(f"{where}: 'to' and 'by' must be ids from the matrix axes")
            if (cell.get("to"), cell.get("by")) in seen_cells:
                err(f"{where}: listed twice")
            seen_cells.add((cell.get("to"), cell.get("by")))
            if cell.get("status") not in LEVER_STATUS:
                err(f"{where}: status must be one of {sorted(LEVER_STATUS)}")
            for field in ("head", "stat", "text", "number"):
                cap(cell.get(field), f"cell.{field}", f"{where} {field}")
            known_signals(cell.get("signals"), where)
            for lid in cell.get("levers") or []:
                if lid not in lever_ids:
                    err(f"{where}: names unknown lever '{lid}'")
            for cid in cell.get("claims") or []:
                if cid not in claim_ids:
                    err(f"{where}: names unknown claim '{cid}'")
        if matrix.get("start") and matrix["start"] not in {f"{c.get('by')}:{c.get('to')}" for c in matrix.get("cells") or []}:
            err("map.json matrix: 'start' must be 'by:to' of one of its cells")
    for lever in bigmap.get("levers") or []:
        for tag in lever.get("tags") or []:
            if matrix and tag not in to_ids:
                err(f"map.json lever '{lever.get('id')}': tag '{tag}' is not a column of the matrix")
    walk = bigmap.get("walk")
    if walk:
        need(walk, ["intro", "request"], "map.json walk")
        cap(walk.get("request"), "walk.request", "map.json walk request")
        known_signals(walk.get("signals"), "map.json walk")
        for part in walk.get("parts") or []:
            if not part.get("label") or not is_number(part.get("tokens")):
                err("map.json walk: each part needs a label and a number of tokens")
    known_signals((bigmap.get("loop") or {}).get("signals"), "map.json loop")
    for i, step in enumerate(bigmap.get("build") or []):
        where = f"map.json build[{i}]"
        need(step, ["name", "do", "bought", "signals", "levers"], where)
        for field in ("do", "bought", "watch"):
            cap(step.get(field), f"step.{field}", f"{where} {field}")
        known_signals(step.get("signals"), where)
        for lid in step.get("levers") or []:
            if lid not in lever_ids:
                err(f"{where}: names unknown lever '{lid}'")
        for part in step.get("parts") or []:
            if not part.get("label") or not str(part.get("url", "")).startswith("http"):
                err(f"{where}: each part needs a label and an absolute url")

    watch_known = {c.get("id") for c in watch.get("checks", [])}
    for wid in (cache or {}).get("checks") or []:
        if wid not in watch_known:
            err(f"map.json cache: names unknown check '{wid}'")
    ground = bigmap.get("open_ground") or []
    if len(ground) > 6:
        err("map.json: open_ground holds at most 6. Drop the least important.")
    for i, item in enumerate(ground):
        where = f"map.json open_ground[{i}]"
        need(item, ["head", "text", "signals"], where)
        cap(item.get("head"), "picture.head", f"{where} head")
        cap(item.get("text"), "picture.text", f"{where} text")
        known_signals(item.get("signals"), where)
        for cid in item.get("claims") or []:
            if cid not in claim_ids:
                err(f"{where}: names unknown claim '{cid}'")
        for wid in item.get("checks") or []:
            if wid not in watch_known:
                err(f"{where}: names unknown watchlist check '{wid}'")

    # ---- roster
    need(roster, ["recent_from", "entries"], "roster.json")
    if not is_date(roster.get("recent_from")):
        err("roster.json: recent_from must be YYYY-MM-DD")
    seen_systems = set()
    for entry in roster.get("entries") or []:
        where = f"roster.json '{entry.get('who')}'"
        need(entry, ["who", "system", "kind", "when", "means", "stage", "gist", "read"], where)
        key = (entry.get("who"), entry.get("system"))
        if key in seen_systems:
            err(f"{where}: listed twice")
        seen_systems.add(key)
        for field in ("when", "updated"):
            if entry.get(field) is not None and (entry[field] == "undated" or not is_published(entry[field])):
                err(f"{where}: {field} must be YYYY-MM-DD or YYYY-MM")
        if entry.get("means") not in mech_ids:
            err(f"{where}: unknown means '{entry.get('means')}'")
        if entry.get("stage") not in ROSTER_STAGES:
            err(f"{where}: stage must be one of {sorted(ROSTER_STAGES)}")
        if entry.get("read") not in READ:
            err(f"{where}: read must be 'opened' or 'relayed'")
        if entry.get("signal"):
            known_signals([entry["signal"]], where)
        elif not str(entry.get("url", "")).startswith("http"):
            err(f"{where}: needs a 'signal' id or an absolute 'url'")
        cap(entry.get("gist"), "roster.gist", f"{where} gist")

    # ---- figures
    figure_ids = set()
    for fig in figures:
        fid = fig.get("id", "?")
        where = f"figures.json {fid}"
        if fid in figure_ids:
            err(f"{where}: duplicate id")
        figure_ids.add(fid)
        need(fig, ["id", "type", "title", "takeaway", "rows", "caption"], where)
        cap(fig.get("takeaway"), "figure.takeaway", f"{where} takeaway")
        if fig.get("type") not in FIGURE_TYPES:
            err(f"{where}: type must be one of {sorted(FIGURE_TYPES)}")
        group_ids = {g.get("id") for g in fig.get("groups") or []}
        if len(group_ids) > 3:
            err(f"{where}: at most 3 groups. Past that, split the figure.")
        for row in fig.get("rows") or []:
            need(row, ["label"], f"{where} row")
            keys = ("from", "to") if fig.get("type") == "pairs" else ("value",)
            for key in keys:
                if not is_number(row.get(key)):
                    err(f"{where} row '{row.get('label')}': '{key}' must be a number")
            if row.get("group") and row["group"] not in group_ids:
                err(f"{where} row '{row.get('label')}': unknown group '{row['group']}'")
            if not row.get("signal"):
                err(f"{where} row '{row.get('label')}': every row cites the signal its number comes from")
            known_signals([row.get("signal")] if row.get("signal") else [], where)
        for cid in fig.get("claims") or []:
            if cid not in claim_ids:
                err(f"{where}: names unknown claim '{cid}'")
    if sum(1 for f in figures if f.get("featured")) > 4:
        warn("figures.json: more than 4 featured figures. The front page is for the few that carry the argument.")

    # ---- tensions
    tension_ids = set()
    for ten in tensions:
        tid = ten.get("id", "?")
        where = f"tensions.json {tid}"
        if tid in tension_ids:
            err(f"{where}: duplicate id")
        tension_ids.add(tid)
        need(ten, ["id", "question", "sides", "settles_when", "status"], where)
        if ten.get("status") not in TENSION_STATUS:
            err(f"{where}: status must be one of {sorted(TENSION_STATUS)}")
        if len(ten.get("sides") or []) < 2:
            err(f"{where}: a tension needs at least two sides")
        for side in ten.get("sides") or []:
            known_signals(side.get("signals"), where)

    # ---- watchlist
    today = datetime.date.today()
    watch_ids = set()
    for chk in watch.get("checks", []):
        wid = chk.get("id", "?")
        where = f"watchlist.json {wid}"
        if wid in watch_ids:
            err(f"{where}: duplicate id")
        watch_ids.add(wid)
        need(chk, ["id", "what", "why", "opened", "due", "status"], where)
        if not is_date(chk.get("due")) or not is_date(chk.get("opened")):
            err(f"{where}: opened and due must be YYYY-MM-DD")
        elif chk.get("status") == "open" and datetime.date.fromisoformat(chk["due"]) < today:
            warn(f"{where}: due {chk['due']} and still open. Resolve it (hit / miss / dropped) or move the date with a reason.")
        if chk.get("status") not in WATCH_STATUS:
            err(f"{where}: status must be one of {sorted(WATCH_STATUS)}")
        if chk.get("status") in {"hit", "miss", "dropped"} and not chk.get("resolution"):
            err(f"{where}: closed checks need a 'resolution'")
        for cid in chk.get("claims") or []:
            if cid not in claim_ids:
                err(f"{where}: names unknown claim '{cid}'")
    for feed in watch.get("feeds", []):
        need(feed, ["name", "url", "why"], "watchlist.json feed")

    # ---- course
    need(course, ["as_of", "reader_framing", "verdicts", "reframe"], "course.json")
    for ver in course.get("verdicts", []):
        need(ver, ["part", "verdict", "short", "note"], "course.json verdict")
        cap(ver.get("short"), "verdict.short", f"course.json verdict '{ver.get('part')}' short")
        if ver.get("verdict") not in VERDICTS:
            err(f"course.json: verdict must be one of {sorted(VERDICTS)}")
    for cid in course.get("focus_claims") or []:
        if cid not in claim_ids:
            err(f"course.json: focus_claims names unknown claim '{cid}'")
    implications = course.get("implications") or []
    if len(implications) > 4:
        err("course.json: at most 4 implications. Keep the ones that would change what the reader does.")
    if implications and not (course.get("position") or {}).get("label"):
        err("course.json: implications need a 'position' saying whose position they are for")
    for i, imp in enumerate(implications):
        where = f"course.json implications[{i}]"
        need(imp, ["head", "text", "claims", "signals"], where)
        cap(imp.get("head"), "picture.head", f"{where} head")
        cap(imp.get("text"), "picture.text", f"{where} text")
        known_signals(imp.get("signals"), where)
        for cid in imp.get("claims") or []:
            if cid not in claim_ids:
                err(f"{where}: names unknown claim '{cid}'")
    read_next = course.get("read_next") or []
    if len(read_next) > 3:
        err("course.json: read_next is capped at 3. Choosing is the point.")
    known_signals([item.get("signal") for item in read_next], "course.json read_next")

    # ---- cycles
    for cyc in cycles:
        where = f"cycles/{cyc['_file']}.json"
        need(cyc, ["id", "agent", "summary", "next_due"], where)
        if not isinstance(cyc.get("n"), int) or not isinstance(cyc.get("changes"), list):
            err(f"{where}: needs an integer 'n' and a 'changes' list (empty on a quiet day)")
        if cyc.get("id") != cyc["_file"] or not is_date(cyc.get("id")):
            err(f"{where}: id must be the YYYY-MM-DD file name")
        for change in cyc.get("changes") or []:
            if change.get("type") not in CHANGE_TYPES:
                err(f"{where}: change type must be one of {sorted(CHANGE_TYPES)}")
            if not change.get("text"):
                err(f"{where}: every change needs 'text'")
    cycles.sort(key=lambda c: c.get("id", ""), reverse=True)
    if cycles and course.get("as_of") and course["as_of"] < cycles[0].get("id", ""):
        warn("course.json: as_of is older than the latest cycle. The course check must be re-judged every cycle.")

    # ---- glossary
    for entry in glossary:
        need(entry, ["term", "def"], "glossary.json entry")

    for line in warnings:
        print(f"warning: {line}")
    for line in errors:
        print(f"ERROR:   {line}")
    if errors:
        print(f"\n{len(errors)} error(s). Nothing written.")
        return 1
    if check_only:
        print(f"ok: {len(signals)} signals, {len(claim_ids)} claims, {len(figures)} figures, {len(cycles)} cycle(s), {len(warnings)} warning(s)")
        return 0

    # Newest first; undated sources go last.
    signals.sort(key=lambda s: ("" if s.get("published") == "undated" else s.get("published", ""), s.get("id", "")), reverse=True)
    for item in signals + cycles:
        item.pop("_file", None)

    bundle = {
        "meta": meta,
        "model": model,
        "thesis": thesis,
        "signals": signals,
        "figures": figures,
        "roster": roster,
        "map": bigmap,
        "tensions": tensions,
        "watch": watch,
        "course": course,
        "cycles": cycles,
        "glossary": sorted(glossary, key=lambda g: g["term"].lower()),
    }
    payload = json.dumps(bundle, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    template = (ROOT / "site" / "template.html").read_text(encoding="utf-8")
    if "/*__DATA__*/null" not in template:
        print("ERROR:   site/template.html has no /*__DATA__*/null placeholder")
        return 1
    page = template.replace("/*__DATA__*/null", payload, 1)
    page = page.replace("<!--__GENERATED__-->", "<!-- GENERATED by scripts/build.py from data/. Edit site/template.html or data/, never this file. -->", 1)
    (ROOT / "index.html").write_text(page, encoding="utf-8")
    (ROOT / "BRIEF.md").write_text(brief(bundle, evidence), encoding="utf-8")
    print(f"built index.html and BRIEF.md: {len(signals)} signals, {len(claim_ids)} claims, {len(figures)} figures, {len(cycles)} cycle(s), {len(warnings)} warning(s)")
    return 0


def brief(b, evidence):
    """A plain-markdown digest: what GitHub shows, and what an agent reads first."""
    meta, thesis, course = b["meta"], b["thesis"], b["course"]
    latest = b["cycles"][0] if b["cycles"] else {}
    by_id = {s["id"]: s for s in b["signals"]}
    link = lambda sid: f"[{by_id[sid]['org'].split(',')[0].split('(')[0].strip()}]({by_id[sid]['url']})"
    out = []
    add = out.append
    add("<!-- GENERATED by scripts/build.py. Do not edit; change data/ and rebuild. -->")
    add(f"# {meta['title']}: current brief")
    add("")
    if meta.get("site"):
        add(f"Live dashboard: <{meta['site']}>")
        add("")
    add(f"Cycle {latest.get('n', '?')} · as of {latest.get('id', '?')} · next sweep due {latest.get('next_due', '?')} · "
        f"{sum(1 for s in b['signals'] if s['status'] == 'active')} active signals")
    add("")
    add(f"> **{thesis['headline'].replace('*', '')}** {thesis['subhead']}")
    add("")
    add(thesis["intro"])
    add("")
    add("## Five things to know")
    add("")
    for point in thesis["picture"]:
        add(f"- **{point['head']}.** {point['text']} ({', '.join(link(s) for s in point['signals'])})")
    add("")
    levers = b["map"].get("levers") or []
    if levers:
        words = "no one two three four five six seven eight nine ten eleven twelve".split()
        add(f"## The big picture: {words[len(levers)] if len(levers) < len(words) else len(levers)} levers, the cache and a loop")
        add("")
        add(b["map"]["umbrella"])
        add("")
        mx = b["map"].get("matrix")
        if mx:
            add("**What it adapts to, and how.** " + mx["intro"].replace(" Select any square.", ""))
            add("")
            add("| | " + " | ".join(t["name"] for t in mx["to"]) + " |")
            add("|---|" + "---|" * len(mx["to"]))
            for by in mx["by"]:
                row = []
                for t in mx["to"]:
                    cell = next((c for c in mx["cells"] if c["by"] == by["id"] and c["to"] == t["id"]), None)
                    row.append(f"**{cell['head']}** ({cell['status']}). {cell['number']}" if cell else "")
                add(f"| **{by['name']}** ({by['clock']}) | " + " | ".join(row) + " |")
            add("")
        add("| Lever | The question it answers | Before → now | Stage | Has bought |")
        add("|---|---|---|---|---|")
        for lv in levers:
            then_now = f"{lv['then']} → {lv['now']}" if lv.get("then") else lv["listens"]
            add(f"| {lv['n']}. {lv['name']} | {lv['question']} | {then_now} | {lv['status']} | {lv['bought']} |")
        add("")
        cache = b["map"].get("cache")
        if cache:
            add(f"**{cache['name']}.** {cache['text']} {cache['connects']}")
            add("")
            add("| How it moves | Stage | What it is | Has bought |")
            add("|---|---|---|---|")
            for mv in cache.get("moves") or []:
                add(f"| {mv['name']} ({' → '.join(mv['path'])}) | {mv['status']} | {mv['what']} | {mv['bought']} |")
            add("")
        add(f"**{b['map']['loop']['name']}.** {b['map']['loop']['text']}")
        add("")
        if b["map"].get("open_ground"):
            add("## Open ground: what nobody has shown")
            add("")
            for item in b["map"]["open_ground"]:
                add(f"- **{item['head']}.** {item['text']}")
            add("")
        add("## A build order")
        add("")
        for i, step in enumerate(b["map"].get("build") or [], 1):
            add(f"{i}. **{step['name']}.** {step['do']} _What it has bought others:_ {step['bought']}")
        add("")
    entries = sorted(b["roster"].get("entries", []), key=lambda e: e.get("updated") or e["when"], reverse=True)
    if entries:
        add("## Who is building the loop")
        add("")
        add("| First described | Who | What they did | Stage |")
        add("|---|---|---|---|")
        for e in entries:
            url = by_id[e["signal"]]["url"] if e.get("signal") else e["url"]
            add(f"| {e['when']} | [{e['who']}: {e['system']}]({url}) | {e['gist']} | {e['stage']} |")
        add("")
    add("## Course check")
    add("")
    add(f"**Your working framing:** {course['reader_framing']}")
    add("")
    add("| Part of the framing | Verdict | In one line |")
    add("|---|---|---|")
    for ver in course["verdicts"]:
        add(f"| {ver['part']} | {ver['verdict']} | {ver['short']} |")
    add("")
    add(f"**Sharper version:** {course['reframe']}")
    add("")
    if course.get("implications"):
        conf = {c["id"]: c["confidence"] for c in thesis["claims"]}
        add(f"**What the evidence implies for a {course['position']['label'].lower()}:**")
        add("")
        for imp in course["implications"]:
            rests = ", ".join(f"{cid} at {round(conf[cid] * 100)}%" for cid in imp["claims"])
            add(f"- **{imp['head']}.** {imp['text']} _(rests on {rests})_")
        add("")
    if course.get("read_next"):
        add("**Read next:**")
        add("")
        for item in course["read_next"]:
            sig = by_id[item["signal"]]
            add(f"- [{sig['title']}]({sig['url']}): {item['why']}")
        add("")
    add("## Claims")
    add("")
    add("| | Claim | Confidence | For / mixed / against |")
    add("|---|---|---|---|")
    for claim in thesis["claims"]:
        if claim["status"] != "active":
            continue
        ev = evidence.get(claim["id"], {})
        add(f"| {claim['id']} | {claim['statement']} | {round(claim['confidence'] * 100)}% | "
            f"{ev.get('supports', 0)} / {ev.get('complicates', 0)} / {ev.get('challenges', 0)} |")
    add("")
    if b["figures"]:
        add("## The numbers that carry the argument")
        add("")
        for fig in b["figures"]:
            add(f"**{fig['title']}.** {fig['takeaway']}")
            add("")
            for row in fig["rows"]:
                unit = fig.get("unit", "")
                value = f"{row['from']}{unit} → {row['to']}{unit}" if fig["type"] == "pairs" else f"{row['value']}{unit}"
                add(f"- {row['label']}: {value} ({link(row['signal'])})")
            add("")
    if latest:
        add(f"## What changed in cycle {latest.get('n')}")
        add("")
        add(latest.get("summary", ""))
        add("")
        for change in latest.get("changes", []):
            ref = f" `{change['ref']}`" if change.get("ref") else ""
            add(f"- **{change['type']}**{ref}: {change['text']}")
        add("")
    open_tensions = [t for t in b["tensions"] if t["status"] != "settled"]
    if open_tensions:
        add("## Open tensions")
        add("")
        for ten in open_tensions:
            add(f"- **{ten['id']}** {ten['question']} _Settles when:_ {ten['settles_when']}")
        add("")
    open_checks = sorted((c for c in b["watch"].get("checks", []) if c["status"] == "open"), key=lambda c: c["due"])
    if open_checks:
        add("## Watchlist")
        add("")
        add("| Due | Check |")
        add("|---|---|")
        for chk in open_checks:
            add(f"| {chk['due']} | {chk['what']} |")
        add("")
    add("Open `index.html` for the interactive version: the path of one request before and now, the cache, the evidence ledger, every signal.")
    add("")
    return "\n".join(out)


if __name__ == "__main__":
    sys.exit(main())
