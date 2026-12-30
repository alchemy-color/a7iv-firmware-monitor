#!/usr/bin/env python3
"""Build the dashboard page from the JSON files beside this script. No network use.

With personal.json it writes the private dashboard.html, using the written reports.
Without it, it writes the public index.html, using the automatic history.json.
"""
import collections, datetime as dt, html, json, re
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
SCALE = {1: "Very risky", 2: "Risky", 3: "Moderate", 4: "Safer", 5: "Low risk"}
e = lambda s: html.escape(str(s), quote=True)

def load(name, default):
    p = HERE / name
    return json.loads(p.read_text("utf-8")) if p.exists() else default

def link(url, text):
    return f'<a href="{e(url)}">{e(text)}</a>' if str(url).startswith("https://") else e(text)

def inline(s):
    s = e(s)
    s = re.sub(r"\[([^\]]+)\]\((https://[^\s)]+)\)", r'<a href="\2">\1</a>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", s)

def markdown(text):
    out, item = [], False
    for line in text.splitlines():
        m = re.match(r"\s*(?:[-*]|\d+\.)\s+(.*)", line)
        if m:
            out.append(("" if item else "<ul>") + f"<li>{inline(m[1])}</li>"); item = True; continue
        if item: out.append("</ul>"); item = False
        h = re.match(r"(#+)\s+(.*)", line)
        if h: out.append(f"<h3>{inline(h[2])}</h3>")
        elif line.strip(): out.append(f"<p>{inline(line)}</p>")
    return "\n".join(out + (["</ul>"] if item else []))

def newest_first(text):
    """Later checks the same day are added under '## HH:MM ...'; show the latest one first."""
    return "\n".join(reversed(re.split(r"(?m)^(?=## \d\d:\d\d)", text)))

def nice(day):
    try: d = dt.date.fromisoformat(day)
    except ValueError: return day
    return f"{d.day} {d:%b %Y}"

def by_day(found):
    out = []
    for day in sorted(found, reverse=True):
        items = sorted(found[day], key=lambda x: not x[0])
        out.append(f'<h3>{e(nice(day))}</h3><ul>' + "".join(f'<li class="{"major " if k else ""}{" ".join(c)}">{x}</li>' for k, x, *c in items) + "</ul>")
    return "".join(out)

def who(x):
    return f'<b class="who">{e(x["project"].split("/")[0])}</b>'

ICON = quote('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><linearGradient id="g" gradientUnits="userSpaceOnUse" x1="8" x2="56" y1="0" y2="0"><stop offset=".25" stop-color="#5cc7bb"/><stop offset=".8" stop-color="#f1b84b"/></linearGradient><rect width="64" height="64" rx="14" fill="#0f1415"/><path d="M33 57V20C33 5 53 6 53 18 53 26 46 30 41 30 51 30 57 35 57 42 57 54 40 55 33 45 29 38 27 22 18 22 10 22 7 28 7 35 7 43 11 48 18 48 26 48 31 38 33 28" transform="translate(4.48 4.48) scale(.86)" fill="none" stroke="url(#g)" stroke-width="7.5" stroke-linecap="round" stroke-linejoin="round"/></svg>')  # alpha turning into beta
NEAR = ("EU", "PAL")  # regions that count as European

def cases(past, days, titles):
    """User reports box: reviewed cases first, then the ones found by wording."""
    known, found, count = {x["url"] for x in past}, {}, {"worked": 0, "problem": 0, "bricked": 0, "near": 0}
    auto = [{"date": d["date"], "project": x["project"], "result": x["case"], "url": x["url"], "auto": True,
             "text": titles.get(x["url"].removeprefix("https://github.com/"), x["title"])} for d in days for x in d["items"] if x.get("case") and x["url"] not in known]
    for x in auto + past:
        count[x["result"]] += 1
        near = x.get("region") in NEAR and not x.get("own"); count["near"] += near
        note = " <small>not reviewed</small>" if x.get("auto") else ""
        label = "Possibly bricked" if x.get("auto") and x["result"] == "bricked" else x["result"].capitalize()
        found.setdefault(x["date"], []).append((x["result"] == "bricked", f'{who(x)}<span><span class="tag {x["result"]}">{label}</span> {f'<span class="tag near">{e(x.get("own") or x["region"])}</span> ' if near or x.get("own") else ""}{link(x["url"], x["text"])}{note}</span>', x["result"], "near" if near else ""))
    return by_day(found), count

def feed(days, reports, titles, past):
    """News box: automatic news by day, or on the private page the major ones plus the points of the written reports."""
    found = {}
    say = lambda x: e(x["what"][:1].upper() + x["what"][1:])
    tag = lambda major, x: ('<span class="tag bricked">Bricking</span> ' if "bricking" in x["what"] else "<span class=tag>Major</span> ") if major else ""
    for x in past:
        found.setdefault(x["date"], []).append((x["major"], f'{who(x)}<span>{tag(x["major"], x)}{say(x)} {link(x["url"], x["title"])}</span>'))
    for d in days:
        for x in d["items"]:
            if x.get("case") in ("worked", "problem"): continue  # shown under User reports
            if reports is None or x.get("major"):
                found.setdefault(d["date"], []).append((bool(x.get("major")), f'{who(x)}<span>{tag(x.get("major"), x)}{say(x)} {link(x["url"], titles.get(x["url"].removeprefix("https://github.com/"), x["title"]))}</span>'))
    for day, text in reports or []:
        for m in re.finditer(r"(?m)^- (.+)$", newest_first(re.split(r"(?m)^#+ HANDOVER.*$", text)[0])):
            if re.match(r"\*\*No |No ", m[1]): continue  # nothing happened, so not news
            line = re.split(r"(?<=[a-z)\]”])\. (?=[A-Z])", m[1])[0].rstrip(".") + "."
            big = line.startswith("**Major")
            if big and any(k for k, _ in found.get(day, [])): continue  # already listed from the check itself
            found.setdefault(day, []).append((big, '<span class="full">' + ("<span class=tag>Major</span> " if big else "") + inline(line) + "</span>"))
    return by_day(found)

def intelligence(briefs, evidence, intel):
    """The newest brief, evidence per build and who works where. Shown only where briefs.json exists."""
    if not briefs: return ""
    b, short = briefs[0], lambda n: e(n.split("/")[0])
    def show(b):
        return "".join(f'<li><details><summary><span><span class="tag c{e(x["certainty"].split()[0])}">{e(x["certainty"])}</span></span><span>{e(x["what"])}</span></summary><p>{e(x["means"])}</p><p class="src">Affects {e(x["affects"])} · {" · ".join(link(u, s) for s, u in x["sources"])}</p></details></li>' for x in b["items"])
    builds = {}
    for r in evidence.get("reports", []):
        if not r.get("other_camera"): builds.setdefault((r["project"], r["build"] or "Build not named"), []).append(r)
    rows = []
    for (p, build), rs in sorted(builds.items(), key=lambda k: (k[0][0].lower(), k[0][1] == "Build not named", [-int(n) for n in re.findall(r"\d+", k[0][1])])):
        cells = []
        for kind in ("worked", "problem", "bricked"):
            who = {}
            for r in rs:
                if r["result"] == kind: who.setdefault(r["owner"], r)
            marks = [link(r["url"], "this camera" if r.get("own") else "developer" if r.get("developer") else r["region"] or "owner") for r in who.values()]
            cells.append(f'<td class="{kind if who else ""}">{f"<b>{len(who)}</b>" if who else "–"}{"<br><small>" + ", ".join(marks) + "</small>" if who else ""}</td>')
        rows.append(f'<tr><th>{short(p)}<br><small>{e(build)}</small></th>{"".join(cells)}</tr>')
    table = f'<p>People, not posts: each owner counts once per column. A build is listed only when the post names it.</p><table class="ev"><tr><th>Build</th><th>Worked</th><th>Problem</th><th>Bricked</th></tr>{"".join(rows)}</table>'
    links = "".join(f'<li><b>{e(w)}</b><ul>' + "".join(f'<li>{link("https://github.com/" + n, n)}: {r["commits"]} commit{"" if r["commits"] == 1 else "s"}, {r["prs"]} proposal{"" if r["prs"] == 1 else "s"}, {e(r["first"])} to {e(r["last"])}</li>' for n, r in v.items()) + "</ul></li>" for w, v in intel.get("links", {}).items())
    quiet = "".join(f"<li>{link('https://github.com/' + n, n)}: last active {e(d)}</li>" for n, d in intel.get("quiet", {}).items())
    forks = "".join(f'<li>{link("https://github.com/" + f["repo"], f["repo"])}: {e(f["pushed"])}</li>' for p in intel.get("projects", {}).values() for f in p["forks"][:5])
    people = f'<h3>People active in more than one project</h3><p>From the newest 100 commits per project. Copied code isn\'t counted.</p><ul>{links}</ul><h3>No maintainer activity for 14 days</h3><ul>{quiet or "<li>None</li>"}</ul><h3>Most recently changed copies of these projects</h3><ul>{forks or "<li>None</li>"}</ul>'
    past = "".join(f'<h3>{e(nice(x["date"]))}</h3><div class="brief"><b>{e(x["headline"])}</b><ol>{show(x)}</ol></div>' for x in briefs[1:15])
    return f"""<section class="brief"><div class="bar2"><h2>Brief <small>{e(nice(b["date"]))}</small></h2><button type="button" class="btn" id="ev-open">Evidence per build</button><button type="button" class="btn" id="who-open">Who works where</button>{'<button type="button" class="btn" id="past-open">Earlier briefs</button>' if past else ""}</div>{f"<ol>{show(b)}</ol>" if b["items"] else f"<p>{e(b["headline"])}</p>"}</section><template id="t-ev">{table}</template><template id="t-who">{people}</template><template id="t-past">{past}</template>"""

def checklist(gate, state):
    """Install checklist from personal.json. Everything except the region item updates by itself."""
    d, out, met = state.get(gate["project"], {}).get("data", {}), [], 0
    base = "https://github.com/" + gate["project"]
    for x in gate["items"]:
        ok, url, note, text = False, "", "", x["text"]
        if x["kind"] == "issue":
            ok = bool(d.get("issues")) and d["issues"].get(str(x["number"]), {}).get("state", "closed") == "closed"
            url, note = f'{base}/issues/{x["number"]}', "Issue closed, check the fix" if ok else "Still open"
        elif x["kind"] == "stable":
            hits = [r for t, r in d.get("releases", {}).items() if re.search(x["match"], t) and not r["prerelease"]]
            ok, url = bool(hits), hits[0]["url"] if hits else base + "/releases"
            text, note = x["met"] if ok else text, "" if ok else "Test builds only"
        elif x["kind"] == "bricking":
            bad = [a for a in d.get("alerts", []) if a["date"] > gate.get("reviewed", "")]
            found = x.get("found", "")
            ok, url = bool(d) and not bad and not found, found or (bad[0]["url"] if bad else "")
            note = "Confirmed report" if found else "Unchecked report" if bad else ""
            text = text if ok else "A bricking report needs attention"
        else:
            hits = [a for a in d.get("europe", []) if gate["build"] in a["builds"]]
            ok, url = bool(x["confirmed"]), x["confirmed"] or (hits[-1]["url"] if hits else "")
            note = "" if ok else "Possible report, not checked" if hits else "None found"
        met += ok
        small = f" <small>{e(note)}</small>" if note else ""
        out.append(f'<li class="{"ok" if ok else "open"}"><span>{link(url, text) if url else e(text)}{small}</span></li>')
    done = met == len(out)
    verdict = "All checks met. It can still brick the camera." if done else f"Not yet: {met} of {len(out)} met"
    return f'<section class="gate {"go" if done else "wait"}"><h2>{e(gate["title"])}</h2><p><b>{e(verdict)}</b></p><ul class="ticks">{"".join(out)}</ul><p class="foot"><a href="{e(gate["guide"])}">Install steps</a></p></section>'

def home_cell(regs, eu, tag, own):
    """Regions cell on the private page: does it work on a European camera?"""
    rest = [x[0] for x in regs if x[0] not in NEAR and x[0] != own]
    small = [tag] * bool(tag) + [own.lower()] * any(x[0] == own for x in regs) + ([f"+ {len(rest)} other region{'s' if len(rest) != 1 else ''}"] if eu and rest else [])
    return ("EU" if eu else "No EU report") + f"<small>{e(', '.join(small if eu else rest))}</small>"

def build():
    me = load("personal.json", None)
    mine, roles = me or {}, (me or {}).get("roles", {})
    state, run = load("state.json", {}), load("last_run.json", {})
    checked, errors = run.get("checked", ""), run.get("errors", {})
    info, rows = load("projects.json", {}), []
    cols, groups = info.get("_columns", {}), info.get("_groups", {})
    first = {next(iter(g)) for i, g in enumerate(groups.values()) if i}  # opening column of each group after Overview
    known, warnings = info.get("_issues", {}), []
    for name, v in state.items():
        if "/" not in name: continue
        d, p = v["data"], info.get(name, {}); n = p.get("safety")
        rel = sorted(d["releases"].items(), key=lambda x: x[1].get("published") or "", reverse=True)
        new = f'{link(rel[0][1]["url"], rel[0][0])}{" (pre-release)" if rel[0][1]["prerelease"] else ""}, {e((rel[0][1].get("published") or "")[:10])}' if rel else "none"
        if n in SCALE:
            bar = "".join(f'<i class="{"on" if k <= n else ""}"></i>' for k in SCALE)
            rate = f'<div class="rate s{n}"><span class="bar" aria-hidden="true">{bar}</span><b>{n}/5 {SCALE[n]}</b> <small>{e(p["for"])}</small></div><p>{e(p["why"])}</p>'
        else:
            rate = '<div class="rate"><b>Not rated yet</b></div>'
        feats = "".join(f"<li>{e(x)}</li>" for x in p.get("features", [])) or "<li>Not listed yet</li>"
        twin = sum(k.split("/")[0] == name.split("/")[0] for k in state) > 1
        version = (f'{e(name.split("/")[1])}</span><span class="sub">' if twin else "") + e(p.get("version") or (rel[0][0] if rel else "No release"))
        if p.get("tag") and rel and rel[0][0] != p["tag"]:
            version += f'</span><span class="sub newer">Newer: {e(rel[0][0])}'
        cells_type = f'<button type="button" tabindex="-1" class="type">{e(p.get("type", "Not reviewed"))}</button>'
        role = f' <span class="role">{e(roles[name])}</span>' if name in roles else ""
        ended = p.get("ended")
        if ended: role += f' <span class="role ended">{e(ended[0])}</span>'
        over = f'<div class="over"><b>{e(ended[0])}.</b> {e(ended[1])} {link(ended[2], "Source")}</div>' if ended else ""
        chart = p.get("chart", {})
        cells = "".join(f'<button type="button" tabindex="-1" class="c {e(t)}{" g" if c in first else ""}" data-k="{e(c)}" data-d="{e(more[0] if more else "")}" data-s="{e(more[1] if len(more) > 1 else "")}" data-t="{e(more[2] if len(more) > 2 else "")}">{e(x)}</button>' for c in cols for x, t, *more in [chart.get(c, ["?", "u"])])
        found, mybugs = d.get("issues", {}), []
        for num, w in sorted(found.items(), key=lambda x: (x[1]["state"] == "closed", -int(x[0]))):
            title = known.get(f"{name}#{num}", w["title"] if w["bug"] else False)
            if title:
                shut = w["state"] == "closed"
                mybugs.append((not shut, f'<li><span class="tag {"ok" if shut else "open"}">{"Closed" if shut else "Open"}</span> {link(w["url"], title)} <small>{e(nice(w["updated"][:10]))}</small></li>'))
        n_open, n_all = sum(b[0] for b in mybugs), sum(w["state"] == "open" for w in found.values())
        seen = p.get("reviewed", "")
        alerts = [a for a in d.get("alerts", []) if a["date"] > seen]
        warnings += [(a["date"], name, a) for a in alerts]
        alertlist = "".join(f'<li>{link(a["url"], a["title"])} <small>{e(a["date"][:10])}</small><br>“{e(a["quote"])}”</li>' for a in alerts)
        alertlist = f'<div class="danger w"><b>⚠ Not checked yet, found by its wording</b><ul>{alertlist}</ul></div>' if alerts else ""
        said = [x for x in d.get("notices", []) if x["date"] > seen]
        fresh = [t for t, x in rel if (x.get("published") or "") > seen]
        stale = "Major announcement since review" if seen and said else f"New release since review: {fresh[0]}" if seen and fresh else "Updated since review" if seen and (d.get("pushed") or "") > seen else ""
        if fresh or said:  # smaller updates are shown when the project is opened
            version += f'</span><span class="sub newer">{e("Major announcement" if said else "New since review")}'
        regs = p.get("regions", []) + mine.get("regions", {}).get(name, [])
        tag = p.get("region_tag")
        eu, home = any(x[0] in NEAR for x in regs), mine.get("home")
        if home: regs = sorted(regs, key=lambda x: x[0] not in NEAR)
        shown = ", ".join(x[0] for x in regs) + (f" ({tag})" if tag else "") if regs else "None named"
        cells = f'<button type="button" tabindex="-1" class="c {"b" if n_open else "n"}" data-n="{n_open}">{f"{n_open} likely" if n_open else "None spotted" if n_all else "No reports"}<small>{f"{n_all} open issue{'s' if n_all != 1 else ''}" if n_all else ""}</small></button>' + cells
        cells = f'<button type="button" tabindex="-1" class="c {("t" if tag or home and not eu else "y") if regs else "u"}" data-n="{len(regs) + (100 if home and eu else 0)}">{home_cell(regs, eu, tag, mine.get("own", "")) if home and regs else e(shown)}</button>' + cells
        reglist = "".join(f"<li><b>{e(a)}</b>: {link(u, w)}</li>" for a, w, u in regs) + (f'<li class="note">{e(p["region_note"])}</li>' if p.get("region_note") else "")
        reglist = f"<h3>Regions reported working</h3><ul>{reglist}</ul>" if reglist else ""
        shut = "".join(b[1] for b in mybugs if not b[0])
        shut = f'<details class="closed"><summary>{len(mybugs) - n_open} closed in the last two weeks</summary><ul class="watch">{shut}</ul></details>' if shut else ""
        buglist = f'<h3>Known bugs</h3><ul class="watch">{"".join(b[1] for b in mybugs if b[0])}</ul>{shut}' if mybugs else ""
        details = "".join(f"<li>{e(cols[c])}: {e(v[2].rstrip("."))}. <b>{e(v[3])}.</b></li>" for c, v in chart.items() if len(v) > 4)
        details = (f"<div><h3>Recording modes</h3><ul>{details}</ul></div>" if details else "") + "<div><h3>Features</h3>"
        lvl, label, sub, facts = p.get("bricking") or ("", "None found", "", [])
        if alerts:
            sub = f"{len(alerts)} new, unchecked"
            if not lvl: lvl, label = "w", "POSSIBLE REPORT"
        brick = f'<button type="button" tabindex="-1" class="c brick {lvl or "u"}" data-n="{({"b": 2, "w": 1}).get(lvl, 0)}">{"⚠ " if lvl else ""}{e(label)}{f"<small>{e(sub)}</small>" if sub else ""}</button>'
        bricklist = f'<div class="danger {lvl}"><h3>⚠ {"Reported bricking" if lvl == "b" else "Bricking warning"}</h3><ul>{"".join(f"<li>{link(u, w)}</li>" for w, u in facts)}</ul></div>' if facts else ""
        meter = f'<button type="button" tabindex="-1" class="s{n}"><span class="bar" aria-hidden="true">{"".join(f'<i class="{"on" if k <= n else ""}"></i>' for k in SCALE)}</span><b>{n}/5</b></button>' if n in SCALE else '<button type="button" tabindex="-1" class="">?</button>'
        kind = p.get("chart", {}).get("raw", [""])[0] in ("Tool", "App")
        n_y, n_t = (sum(v[1] == k for v in chart.values()) for k in "yt")
        most = f"{n_y} working" if n_y else f"{n_t} partial" if n_t else chart["raw"][0] if kind else "None"
        most = f'<button type="button" tabindex="-1" class="c {"y" if n_y else "t" if n_t else "n"}" data-n="{n_y * 100 + n_t}">{e(most)}{f"<small>+ {n_t} partial</small>" if n_y and n_t else ""}</button>'
        rows.append((-(n or 0), kind, name.lower(), f'<details class="p"><summary class="row"><span><b>{e(name.split("/")[0])}</b>{role}<span class="sub">{version}</span></span>{cells_type}{meter}{most}{brick}{cells}</summary>'
                     f'<div class="more" data-stage="{e(p.get("stage", ""))}" data-stale="{e(stale)}" data-seen="{e(seen[:10])}" data-issues="{n_all}" data-url="{e("https://github.com/" + name + "/issues")}" data-brick="{e(p.get("brick_state", ""))}" data-for-build="{e(p["version"] if p.get("version") not in (None, "No release") else "")}"><h3>{link("https://github.com/" + name, name)}</h3>{over}<div class="cols"><div data-for="2">{rate}</div><div data-for="4">{bricklist}{alertlist}</div><div data-for="5">{reglist}</div><div data-for="6">{buglist}</div>{details}<ul>{feats}</ul></div></div>'
                     f'<p class="mute">Newest release: {new} · Last change: {e((d.get("pushed") or "?")[:10])} · Open issues: {e(d.get("open_issues", "?"))}{f" · {e(stale)} ({e(nice(seen[:10]))})" if stale else ""}</p></div></details>'))
    rows = "".join(r[3] for r in sorted(rows))  # safest first, firmware before tools
    heads = [("Project", "Project", ""), ("Type", "Type", ""), ("Safety", "Safety", ""), ("Most features", "Most features", ""), ("Reported bricking", "Reported bricking", ""), ("Regions reported working", "Regions reported working", ""), ("Known bugs", "Known bugs", "")] + [(cols[c], short, " g" if c in first else "") for g in groups.values() for c, short in g.items()]
    head = "".join(f'<span class="h{g}"><button type="button" data-full="{e(full)}">{e(short)}</button></span>' for full, short, g in heads)
    top = "<span></span>" + "".join(f'<span class="{"g" if i else ""}" style="grid-column:span {len(g) + (0 if i else 6)}">{e(n)}</span>' for i, (n, g) in enumerate(groups.items()))
    warnings = "".join(f'<li><b>{e(n)}</b>: {link(a["url"], a["title"])} <small>{e(a["date"][:10])}</small><br>“{e(a["quote"])}”</li>' for _, n, a in sorted(warnings, key=lambda x: x[0], reverse=True))
    warnings = f'<div class="alarm" role="alert"><b>⚠ POSSIBLE NEW BRICKING REPORT</b><p>Found automatically by its wording and not checked yet. Don\'t install anything from this project until you have read it.</p><ul>{warnings}</ul></div>' if warnings else ""
    sony = (state.get("sony", {}).get("data") or ["?"])[-1]
    reports = sorted((HERE / "reports").glob("*.md"), reverse=True)[:7]
    written = None if me is None else [(p.stem, p.read_text("utf-8")) for p in reports]
    past, auto = load("timeline.json", {"news": [], "cases": []}), load("history.json", [])
    items = feed(auto, written, info.get("_titles", {}), past["news"])
    if me is not None:  # reports the daily check has read since
        seen_urls = {x["url"] for x in past["cases"]}
        own = {r["url"] for r in load("evidence.json", {}).get("reports", []) if r.get("own")}
        past["cases"] = [c | {"own": mine.get("own", "")} if c["url"] in own else c for c in past["cases"]]
        past["cases"] += [r for r in load("evidence.json", {}).get("reports", []) if r["url"] not in seen_urls]
    users, count = cases(past["cases"], auto, info.get("_titles", {}))
    news = "".join(f'<details{" open" if i == 0 else ""}><summary>{e(p.stem)}</summary>{markdown(newest_first(p.read_text("utf-8")))}</details>' for i, p in enumerate(reports))
    fail = f'<div class="stop"><b>{len(errors)} source{"s" if len(errors) != 1 else ""} failed in the last check:</b><ul>' + "".join(f"<li>{e(k)}: {e(v)}</li>" for k, v in errors.items()) + "</ul></div>" if errors else ""
    cam = mine.get("camera")
    camera = f'<section class="cam"><h2>{e(cam["title"])}</h2><p><b>{e(cam["verdict"])}</b></p><ul>{"".join(f"<li>{inline(x)}</li>" for x in cam["points"])}</ul></section>' if cam else ""
    gate = mine.get("gate")
    gate = checklist(gate | {"reviewed": info.get(gate["project"], {}).get("reviewed", "")}, state) if gate else ""
    full = '<button type="button" class="btn" id="more">Full reports</button>' if news else ""
    short = f'<section class="news"><div class="bar2"><h2>News</h2><button type="button" id="major" role="switch" aria-checked="false" aria-label="Show major news only"><span>All</span><i></i><span>Major</span></button>{full}</div><div class="feed" tabindex="0" role="region" aria-label="News">{items or "<p>Nothing new yet.</p>"}</div></section><section class="users"><div class="bar2"><h2>User reports</h2><div class="chips" role="group" aria-label="Filter user reports"><button type="button" data-f="" aria-pressed="true">All</button><button type="button" data-f="worked" aria-pressed="false"><b class="n-ok">{count["worked"]}</b> worked</button><button type="button" data-f="problem" aria-pressed="false"><b class="n-bug">{count["problem"]}</b> problems</button><button type="button" data-f="bricked" aria-pressed="false"><b class="n-dead">{count["bricked"]}</b> bricked</button><button type="button" data-f="near" aria-pressed="false"><b class="n-near">{count["near"]}</b> EU or PAL</button></div></div><div class="feed" tabindex="0" role="region" aria-label="User reports">{users or "<p>None yet.</p>"}</div><small class="foot">Public posts that were found. Not a success rate.</small></section><template id="allnews">{news}</template>'
    late = "The daily check may have stopped." if me is None else "Open the Claude app and look at the monitor under Scheduled."
    brief = intelligence(load("briefs.json", []), load("evidence.json", {}), load("intel.json", {}))
    intro = "" if me else """<div class="notice"><b>Custom firmware can brick your camera and void its warranty.</b> Information only, use at your own risk. <button type="button" class="aslink" id="disclaimer-open">Disclaimer</button></div>"""
    legal = "" if me else """<template id="disclaimer"><p>Information only, not advice or a recommendation. Provided as is, without warranty, and may be wrong or out of date. Ratings are AI-assisted opinions, not test results. Anything you install is at your own risk. As far as the law allows, the maintainer accepts no liability for any loss or damage, including bricked cameras. Not affiliated with Sony or any listed project. Trademarks belong to their owners.</p></template>"""
    css = (HERE / "page.css").read_text("utf-8")
    page = f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><base target="_blank"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="1800">
<title>α7 IV firmware monitor</title><link rel="icon" type="image/svg+xml" href="data:image/svg+xml,{ICON}"><style>
{css}</style></head><body><main>
<header><h1>α7 IV firmware monitor</h1><p class="mute">Checked <time id="t" datetime="{e(checked)}">{e(checked or "never")}</time> · Sony's latest: {e(sony)}</p></header>
<div class="stop" id="late" hidden><b>No check in over 36 hours.</b> {late}</div>{warnings}{fail}
{intro}<div class="fresh" id="fresh" role="status" hidden></div>{brief}<div class="top">{gate}{camera}{short}</div>
<section class="projects"><div class="bar2"><h2>Projects <small>{sum("/" in k for k in state)}</small></h2><button type="button" class="btn" id="guide-show">Show helper</button><button type="button" class="btn" id="notes-open" aria-expanded="false" aria-controls="notes">Notes</button></div><p class="mute key"><span style="--k:var(--good)">Working</span><span style="--k:var(--warn)">Partial, untested or buggy</span><span style="--k:var(--bad)">Open bugs</span><span class="k-u">Unknown</span><span class="k-n">Not offered</span></p><div id="notes" class="how" hidden><ul><li><b>Using the table:</b> click a cell for details, a name to open the project, a heading to sort. Scroll sideways for more.</li><li><b>Safety:</b> 1 is very risky, 5 is low risk. AI-assisted judgement from public reports, last reviewed {e(nice(info.get("_checked", "?")))}. Not a guarantee.</li><li><b>None found</b> or no region listed means no report was found. It doesn't mean safe, or that it fails.</li><li><b>Automatic:</b> news, bugs and possible bricking alerts, picked by wording, so some may be missed. “Not reviewed” means nobody has read that report yet.</li><li><b>Brief:</b> written by AI from public sources, usually once a day, and not checked by a person first.</li><li><b>By hand:</b> ratings, features and new projects in the table.</li></ul></div><div class="scroll"><div class="chart" style="--n:{len(cols)}"><div class="row groups">{top}</div><div class="row head">{head}</div>{rows}</div></div></section>
{legal}</main><aside id="guide" role="region" aria-label="Helper" aria-live="polite" hidden><b id="guide-h"></b><p id="guide-p"></p><div><small id="guide-n"></small><button type="button" id="guide-hide">Hide</button></div></aside><dialog id="cell" aria-labelledby="cell-h"><button type="button" class="x" aria-label="Close">×</button><small id="cell-p"></small><h2 id="cell-h"></h2><div id="cell-b"></div></dialog><script>
const t=document.getElementById("t"),d=new Date(t.dateTime);
if(!isNaN(d)){{const f=()=>{{const h=(Date.now()-d)/36e5;t.title=d.toLocaleString();t.textContent=h<1?"less than an hour ago":h<48?`${{Math.floor(h)}} hour${{h<2?"":"s"}} ago`:`${{Math.floor(h/24)}} days ago`;document.getElementById("late").hidden=h<36}};f();setInterval(f,6e4)}}
const chart=document.querySelector(".chart"),rows=[...chart.querySelectorAll(".p")],btns=[...chart.querySelectorAll(".head button")];
let col=2,dir=-1; // safest first
// Features rank yes, partial, unknown, no; ties go to the bigger number in the cell, such as 7K over 5.7K.
const val=(r,c)=>{{const x=r.querySelector("summary").children[c],n=parseFloat((x.textContent.match(/[0-9.]+(?=K)/)||[0])[0]);return x.dataset.n?+x.dataset.n:c==0?x.querySelector("b").textContent.toLowerCase():c==1?x.textContent.toLowerCase():c==2?parseFloat(x.textContent)||0:["n","u","t","y"].findIndex(k=>x.classList.contains(k))*100+n}};
const sort=()=>{{const o=[...rows];if(dir)o.sort((a,b)=>{{const x=val(a,col),y=val(b,col);return dir*(x<y?-1:x>y?1:0)}});chart.append(...o);
btns.forEach((b,i)=>{{const on=dir&&i==col;b.className=on?(dir>0?"up":"down"):"";b.setAttribute("aria-label",b.dataset.full+(on?(dir>0?", sorted ascending":", sorted descending"):", sort"))}});try{{sessionStorage.order3=col+","+dir}}catch{{}}}};
btns.forEach((b,i)=>b.onclick=()=>{{const first=i>1?-1:1;if(i!=col){{col=i;dir=first}}else if(dir==first||i==2)dir=-dir;else{{col=2;dir=-1}}sort()}});
try{{const [c,k]=(sessionStorage.order3||"").split(",").map(Number);if(btns[c]&&k){{col=c;dir=k}}}}catch{{}}sort();
const about={json.dumps(info.get("_about", {}), ensure_ascii=False).replace("<", chr(92) + "u003c")},types={json.dumps(info.get("_types", {}), ensure_ascii=False).replace("<", chr(92) + "u003c")};
const none={{2:"Not rated yet.",4:"No bricking report or developer warning was found in public GitHub issues, comments and docs. That doesn't mean it is safe.",6:"No open issue reads like a bug report about the α7 IV.",5:"No developer or owner report names the region of a camera it worked on. That doesn't mean it fails."}};
const box=document.getElementById("cell"),body=document.getElementById("cell-b"),para=(x,c)=>{{const p=document.createElement("p");p.textContent=x;if(c)p.className=c;body.append(p)}};
chart.addEventListener("click",ev=>{{const b=ev.target.closest("summary button");if(!b){{const m=ev.target.closest("summary.row");if(m&&ev.detail&&!m.firstElementChild.contains(ev.target))ev.preventDefault();return}}ev.preventDefault();
const keys=chart.querySelector("summary").querySelectorAll("[data-k]"),row=b.closest(".p"),i=[...b.parentNode.children].indexOf(b),k=b.dataset.k,name=row.querySelector(".more h3").textContent;
document.getElementById("cell-p").textContent=name;document.getElementById("cell-h").textContent=btns[i].dataset.full;body.replaceChildren();
const more=row.querySelector(".more").dataset,head=x=>{{const h=document.createElement("h3");h.textContent=x;body.append(h)}},end=x=>/[.!?]$/.test(x)?x:x+".";
const state=(x,note)=>{{head("Current state");if(x){{const p=document.createElement("p"),q=document.createElement("b");q.textContent=end(x);p.append(q," "+(note||""));body.append(p)}}else para(note)}};
if(k){{const tool=b.textContent=="Tool"||b.textContent=="App",v=document.createElement("span");v.className=b.className.replace(" g","");v.textContent=b.textContent=="–"?"Not offered":b.textContent;body.append(v);
head("What it is");para(about[k]||"");if(b.dataset.d)para("In this project: "+end(b.dataset.d));
if(b.dataset.s)state(b.dataset.s,b.dataset.t);
else if(tool)state("Doesn't apply","This is a "+row.querySelector(".type").textContent.toLowerCase().replace("mac","Mac")+", not firmware, so it adds no recording modes.");
else if(b.textContent=="–")state("Not offered","The project's public docs don't mention any work on it.");
else state("Unknown","The project's public docs don't say.")}}
else{{head("What it is");para({{1:b.textContent+": "+(types[b.textContent]||"not reviewed yet."),2:"How risky this project is to use, from 1 (very risky) to 5 (low risk).",3:"How many of the "+keys.length+" recording modes and looks in this table the project offers. Working ones count first; partial, untested and planned ones only break ties.",4:"Reports of cameras left stuck or dead by any build of this project, and the developer's own warnings.",6:"Open issues that read like bug reports, plus any closed in the last two weeks. They are picked by title and label, so a few may be wrong or missing. Reports about other cameras are left out.",5:"Regions where a developer or owner says it worked on their camera."}}[i]);
const src=row.querySelector(`[data-for="${{i}}"]`);let note="";if(src&&src.childElementCount){{const c=src.cloneNode(true);const h=c.querySelector("h3");if(h)h.remove();const z=c.querySelector(".note");if(z){{note=z.textContent;z.remove()}}body.append(...c.childNodes)}}else if(none[i])para(none[i]);
const open=body.querySelectorAll(".tag.open").length,shut=body.querySelectorAll(".tag.ok").length;
if(i==3){{const cells=[...row.querySelectorAll("summary [data-k]")],pick=t=>cells.filter(c=>c.classList.contains(t)),list=(x,cs)=>{{if(!cs.length)return;head(x);const u=document.createElement("ul");u.append(...cs.map(c=>{{const l=document.createElement("li");l.textContent=btns[[...c.parentNode.children].indexOf(c)].dataset.full+(c.dataset.s?" ("+c.dataset.s[0].toLowerCase()+c.dataset.s.slice(1)+")":"");return l}}));body.append(u)}};
const y=pick("y"),t=pick("t");list("Working",y);list("Partial, untested or planned",t);state(`${{y.length}} working, ${{t.length}} partial`,"More features doesn't mean safer: check the Safety score too.")}}
else if(i==1)state("",more.stage||"Not reviewed yet.");
else if(i==2)state("Rated for "+(more.forBuild||"the version available at the last review"),more.stage);
else if(i==4)state("",more.brick||(body.querySelector(".danger")?"This is a warning. No report was found of it happening with this project.":more.stage));
else if(i==6){{state(open?`${{open}} likely bug${{open==1?"":"s"}} among ${{more.issues}} open issue${{more.issues==1?"":"s"}}`:`${{more.issues}} open issue${{more.issues==1?"":"s"}}`,"Checked every day.");const a=document.createElement("a");a.href=more.url;a.textContent="All issues on GitHub";body.append(a)}}
else state("",note||(src&&src.childElementCount?"No reports from other regions were found.":more.stage))}}
if(more.stale&&i!=6)para(`${{more.stale}}. This was last checked by hand on ${{more.seen}} and may be out of date.`,"newer");
box.showModal()}});
document.querySelectorAll(".chips button").forEach(b=>b.onclick=()=>{{const f=document.querySelector(".users .feed");f.dataset.f=b.dataset.f;f.scrollTop=0;document.querySelectorAll(".chips button").forEach(x=>x.setAttribute("aria-pressed",x==b))}});
document.getElementById("major").onclick=ev=>{{const on=document.querySelector(".news .feed").classList.toggle("big");ev.currentTarget.setAttribute("aria-checked",on);document.querySelector(".news .feed").scrollTop=0}};
document.getElementById("notes-open").onclick=ev=>{{const n=document.getElementById("notes");n.hidden=!n.hidden;ev.currentTarget.setAttribute("aria-expanded",!n.hidden)}};
for(const [b,h,x] of [["more","News","allnews"],["ev-open","Evidence per build","t-ev"],["who-open","Who works where","t-who"],["past-open","Earlier briefs","t-past"],["disclaimer-open","Disclaimer","disclaimer"]]){{const el=document.getElementById(b);if(el)el.onclick=()=>{{document.getElementById("cell-p").textContent="";document.getElementById("cell-h").textContent=h;body.replaceChildren(document.getElementById(x).content.cloneNode(true));box.showModal()}}}}
box.onclick=ev=>{{if(ev.target==box||ev.target.className=="x")box.close()}};
// Keep the open project's outline around the visible part of the table.
const pan=document.querySelector(".scroll"),frame=()=>{{chart.style.setProperty("--x",pan.scrollLeft+"px");chart.style.setProperty("--w",pan.clientWidth+"px")}};pan.addEventListener("scroll",frame,{{passive:true}});new ResizeObserver(frame).observe(pan);
// Guide: shown on the first visit beside the thing to try, and moves on when the visitor does it.
const G=x=>document.getElementById(x),guide=G("guide"),calm=matchMedia("(prefers-reduced-motion: reduce)").matches,firstRow=()=>chart.querySelector(".p summary"),seenCol=()=>firstRow().children[3].offsetLeft+firstRow().children[3].offsetWidth<=pan.clientWidth?3:1; // narrow screens only fit the first column
const tips=[null,
["Click this cell","Any cell opens an explanation and the project's current state.",()=>firstRow().children[seenCol()],"below"],
["Click the project name","It opens everything known about the project. Click again to close it.",()=>firstRow().children[0],"below"],
["Click this heading","It sorts the table. Click again to reverse the order.",()=>btns[seenCol()].parentNode,"above"],
["Scroll the table right","Raw video, open gate, frame rates and looks are further along.",()=>pan,"right"],
["That's it","You can bring this helper back here.",()=>G("guide-show"),"below"]];
let tip=0,run=0,gliding=false,opened=false;
const place=()=>{{if(guide.hidden)return;const [,,at,side]=tips[tip],b=at().getBoundingClientRect(),w=guide.offsetWidth,h=guide.offsetHeight,W=document.documentElement.clientWidth;
let x=side=="right"?b.right-w-14:b.left+b.width/2-w/2,y=side=="right"?chart.querySelector(".head").getBoundingClientRect().bottom+14:side=="above"?b.top-h-12:b.bottom+12;
x=Math.max(12,Math.min(x,W-w-12));guide.className=side;guide.style.left=x+scrollX+"px";guide.style.top=y+scrollY+"px";guide.style.setProperty("--a",Math.max(16,Math.min(b.left+b.width/2-x,w-16))+"px")}};
const glide=()=>{{const id=++run,far=Math.min(pan.scrollWidth-pan.clientWidth,pan.clientWidth*.4,320);if(calm)return;pan.scrollLeft=0;gliding=true;let start;const ev=["wheel","pointerdown","touchstart","keydown"];
const off=()=>{{if(id==run)run++;gliding=false;ev.forEach(s=>removeEventListener(s,off))}};ev.forEach(s=>addEventListener(s,off,{{passive:true}}));
const step=now=>{{if(id!=run)return off();start??=now;const k=Math.min((now-start)/2000,1);pan.scrollLeft=far*(1-Math.cos(2*Math.PI*k))/2;k<1?requestAnimationFrame(step):setTimeout(off,100)}};setTimeout(()=>requestAnimationFrame(step),500)}};
const unspot=()=>document.querySelectorAll(".spot").forEach(x=>x.classList.remove("spot"));
const hide=()=>{{guide.hidden=true;tip=0;run++;unspot();try{{localStorage.guide="seen"}}catch{{}}}};
const show=(n,move=true)=>{{if(n==4&&pan.scrollWidth-pan.clientWidth<60)n=5;tip=n;run++;unspot();const [h,x,at]=tips[n],el=at();G("guide-h").textContent=h;G("guide-p").textContent=x;G("guide-n").textContent=n<5?n+" of 4":"";G("guide-hide").textContent=n<5?"Hide":"Close";guide.hidden=false;
if(n<4&&move)pan.scrollLeft=0;if(n!=4)el.classList.add("spot");place();
if(move){{const y=Math.min(guide.getBoundingClientRect().top,n==4?1e9:el.getBoundingClientRect().top),z=Math.max(guide.getBoundingClientRect().bottom,n==4?0:el.getBoundingClientRect().bottom);if(y<12||z>innerHeight-12)scrollBy({{top:y<12?y-24:Math.min(z-innerHeight+24,y-24),behavior:calm?"auto":"smooth"}})}}
if(n==4)glide();if(n==5){{try{{localStorage.guide="seen"}}catch{{}}setTimeout(()=>{{if(tip==5)hide()}},5000)}}}};
const done=(n,wait)=>{{if(tip==n)setTimeout(()=>{{if(tip==n)show(n+1)}},wait)}};
chart.addEventListener("click",ev=>{{if(ev.target.closest("summary button"))opened=true;else if(ev.target.closest(".head button"))done(3,700)}});
box.addEventListener("close",()=>{{if(opened)done(1,150);opened=false}});
chart.addEventListener("toggle",ev=>{{if(!ev.target.classList.contains("p"))return;done(2,900);place()}},true);
pan.addEventListener("scroll",()=>{{place();if(!gliding&&pan.scrollLeft>60)done(4,500)}},{{passive:true}});
G("guide-hide").onclick=hide;G("guide-show").onclick=()=>show(1);
addEventListener("keydown",ev=>{{if(ev.key=="Escape"&&!guide.hidden&&!box.open)hide()}});
new ResizeObserver(place).observe(document.body);addEventListener("resize",place);
// Between checks, the page itself asks GitHub for newer releases. Asked at most every 20 minutes; silent if GitHub doesn't answer.
const known={json.dumps({n: list(v["data"]["releases"]) for n, v in state.items() if "/" in n}).replace("<", chr(92) + "u003c")};
(async()=>{{let c={{}};try{{c=JSON.parse(localStorage.live||"{{}}")}}catch{{}}
if(!(Date.now()-c.at<12e5)){{const got=await Promise.all(Object.keys(known).map(async n=>{{try{{const r=await fetch("https://api.github.com/repos/"+n+"/releases?per_page=5");return r.ok?(await r.json()).filter(x=>!x.draft).map(x=>({{n,tag:x.tag_name,url:x.html_url,at:x.published_at}})):null}}catch{{return null}}}}));
if(got.every(x=>!x))return;c={{at:Date.now(),list:got.flat().filter(Boolean)}};try{{localStorage.live=JSON.stringify(c)}}catch{{}}}}
const fresh=c.list.filter(x=>known[x.n]&&!known[x.n].includes(x.tag)&&new Date(x.at)>d&&x.url.startsWith("https://github.com/")).sort((a,b)=>a.at<b.at?1:-1);if(!fresh.length)return;
const box=document.getElementById("fresh"),b=document.createElement("b");b.textContent="Released since the last check: ";box.append(b);
fresh.forEach((x,i)=>{{const a=document.createElement("a"),h=Math.floor((Date.now()-new Date(x.at))/36e5);a.href=x.url;a.textContent=x.n.split("/")[0]+" "+x.tag;box.append(i?", ":"",a," ("+(h<1?"less than an hour":h<48?h+" hour"+(h==1?"":"s"):Math.floor(h/24)+" days")+" ago)")}});box.append(". Not reviewed yet.");box.hidden=false}})();
// Sections fold from their title and stay as the visitor left them. Alarms are not sections, so they never fold.
let shut=[];try{{shut=JSON.parse(localStorage.shut||"[]")}}catch{{}}
document.querySelectorAll("main section").forEach(s=>{{const h=s.querySelector("h2"),b=document.createElement("button"),k=s.classList[0];b.type="button";b.className="fold";b.append(...h.childNodes);h.append(b);
const set=on=>{{s.classList.toggle("shut",on);b.setAttribute("aria-expanded",!on)}};set(shut.includes(k));
b.onclick=()=>{{const on=!s.classList.contains("shut");set(on);shut=shut.filter(x=>x!=k);if(on)shut.push(k);if(on&&k=="projects"&&!guide.hidden)hide();try{{localStorage.shut=JSON.stringify(shut)}}catch{{}}}}}});
let seen=false;try{{seen=localStorage.guide=="seen"}}catch{{}}if(!seen&&!shut.includes("projects"))show(1,false);
</script></body></html>'''
    (HERE / ("index.html" if me is None else "dashboard.html")).write_text(page, "utf-8")
    print("dashboard refreshed")

if __name__ == "__main__":
    build()
