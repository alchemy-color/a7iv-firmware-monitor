#!/usr/bin/env python3
"""Build the dashboard page from the JSON files beside this script. No network use.

With personal.json it writes the private dashboard.html, using the written reports.
Without it, it writes the public index.html, using the automatic history.json.
"""
import html, json, re
from pathlib import Path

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

def by_day(found):
    out = []
    for day in sorted(found, reverse=True):
        items = sorted(found[day], key=lambda x: not x[0])
        out.append(f'<h3>{e(day)}</h3><ul>' + "".join(f'<li{" class=major" if k else ""}>{x}</li>' for k, x in items) + "</ul>")
    return "".join(out)

def cases(past, days, titles):
    """User reports box: reviewed cases first, then the ones found by wording."""
    known, found, count = {x["url"] for x in past}, {}, {"worked": 0, "problem": 0, "bricked": 0}
    auto = [{"date": d["date"], "project": x["project"], "result": x["case"], "url": x["url"], "auto": True,
             "text": titles.get(x["url"].removeprefix("https://github.com/"), x["title"])} for d in days for x in d["items"] if x.get("case") and x["url"] not in known]
    for x in auto + past:
        count[x["result"]] += 1
        note = " <small>not reviewed</small>" if x.get("auto") else ""
        label = "Possibly bricked" if x.get("auto") and x["result"] == "bricked" else x["result"].capitalize()
        found.setdefault(x["date"], []).append((x["result"] == "bricked", f'<span class="tag {x["result"]}">{label}</span> <b>{e(x["project"].split("/")[0])}</b> {link(x["url"], x["text"])}{note}'))
    return by_day(found), count

def feed(days, reports, titles, past):
    """News box: automatic news by day, or on the private page the major ones plus the points of the written reports."""
    found = {}
    tag = lambda major, x: ('<span class="tag bricked">Bricking</span> ' if "bricking" in x["what"] else "<span class=tag>Major</span> ") if major else ""
    for x in past:
        found.setdefault(x["date"], []).append((x["major"], f'{tag(x["major"], x)}<b>{e(x["project"].split("/")[0])}</b> {e(x["what"])} {link(x["url"], x["title"])}'))
    for d in days:
        for x in d["items"]:
            if x.get("case") in ("worked", "problem"): continue  # shown under User reports
            if reports is None or x.get("major"):
                found.setdefault(d["date"], []).append((bool(x.get("major")), f'{tag(x.get("major"), x)}<b>{e(x["project"].split("/")[0])}</b> {e(x["what"])} {link(x["url"], titles.get(x["url"].removeprefix("https://github.com/"), x["title"]))}'))
    for day, text in reports or []:
        for m in re.finditer(r"(?m)^- (.+)$", newest_first(re.split(r"(?m)^#+ HANDOVER.*$", text)[0])):
            if re.match(r"\*\*No |No ", m[1]): continue  # nothing happened, so not news
            line = re.split(r"(?<=[a-z)\]”])\. (?=[A-Z])", m[1])[0].rstrip(".") + "."
            big = line.startswith("**Major")
            if big and any(k for k, _ in found.get(day, [])): continue  # already listed from the check itself
            found.setdefault(day, []).append((big, ("<span class=tag>Major</span> " if big else "") + inline(line)))
    return by_day(found)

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
        version = e(p.get("version") or (rel[0][0] if rel else "No release"))
        if p.get("tag") and rel and rel[0][0] != p["tag"]:
            version += f'<br><span class="newer">Newer: {e(rel[0][0])}</span>'
        cells_type = f'<button type="button" tabindex="-1" class="type">{e(p.get("type", "Not reviewed"))}</button>'
        role = f' <span class="role">{e(roles[name])}</span>' if name in roles else ""
        ended = p.get("ended")
        if ended: role += f' <span class="role ended">{e(ended[0])}</span>'
        over = f'<div class="danger w"><b>{e(ended[0])}.</b> {e(ended[1])} {link(ended[2], "Source")}</div>' if ended else ""
        chart = p.get("chart", {})
        cells = "".join(f'<button type="button" tabindex="-1" class="c {e(t)}{" g" if c in first else ""}" data-k="{e(c)}" data-d="{e(more[0] if more else "")}" data-s="{e(more[1] if len(more) > 1 else "")}" data-t="{e(more[2] if len(more) > 2 else "")}">{e(x)}</button>' for c in cols for x, t, *more in [chart.get(c, ["?", "u"])])
        found, mybugs = d.get("issues", {}), []
        for num, w in sorted(found.items(), key=lambda x: (x[1]["state"] == "closed", -int(x[0]))):
            title = known.get(f"{name}#{num}", w["title"] if w["bug"] else False)
            if title:
                shut = w["state"] == "closed"
                mybugs.append((not shut, f'<li><span class="tag {"ok" if shut else "open"}">{"Closed" if shut else "Open"}</span> {link(w["url"], title)} <small>updated {e(w["updated"][:10])}</small></li>'))
        n_open, n_all = sum(b[0] for b in mybugs), sum(w["state"] == "open" for w in found.values())
        seen = p.get("reviewed", "")
        alerts = [a for a in d.get("alerts", []) if a["date"] > seen]
        warnings += [(a["date"], name, a) for a in alerts]
        alertlist = "".join(f'<li>{link(a["url"], a["title"])} <small>{e(a["date"][:10])}</small><br>“{e(a["quote"])}”</li>' for a in alerts)
        alertlist = f'<div class="danger w"><b>⚠ Not checked yet, found by its wording</b><ul>{alertlist}</ul></div>' if alerts else ""
        said = [x for x in d.get("notices", []) if x["date"] > seen]
        fresh = [t for t, x in rel if (x.get("published") or "") > seen]
        stale = "Major announcement since review" if seen and said else f"New release since review: {fresh[0]}" if seen and fresh else "Updated since review" if seen and (d.get("pushed") or "") > seen else ""
        if stale:
            version += f'<br><span class="{"newer" if fresh or said else ""}">{e(stale)}</span>'
        regs = p.get("regions", []) + mine.get("regions", {}).get(name, [])
        tag = p.get("region_tag")
        shown = ", ".join(x[0] for x in regs) + (f" ({tag})" if tag else "") if regs else "None named"
        cells = f'<button type="button" tabindex="-1" class="c {"b" if n_open else "n"}" data-n="{n_open}">{f"{n_open} likely" if n_open else "None spotted" if n_all else "No reports"}<small>{f"{n_all} open issue{'s' if n_all != 1 else ''}" if n_all else ""}</small></button>' + cells
        cells = f'<button type="button" tabindex="-1" class="c {("t" if tag else "y") if regs else "u"}" data-n="{len(regs)}">{e(shown)}</button>' + cells
        reglist = "".join(f"<li><b>{e(a)}</b>: {link(u, w)}</li>" for a, w, u in regs) + (f'<li class="note">{e(p["region_note"])}</li>' if p.get("region_note") else "")
        reglist = f"<h3>Regions reported working</h3><ul>{reglist}</ul>" if reglist else ""
        buglist = f'<h3>Known bugs</h3><ul class="watch">{"".join(b[1] for b in mybugs)}</ul>' if mybugs else ""
        details = "".join(f"<li>{e(cols[c])}: {e(v[2].rstrip("."))}. <b>{e(v[3])}.</b></li>" for c, v in chart.items() if len(v) > 4)
        details = f"<h3>Recording modes</h3><ul>{details}</ul><h3>Features</h3>" if details else "<h3>Features</h3>" if mybugs or reglist else ""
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
        rows.append((-(n or 0), kind, name.lower(), f'<details class="p"><summary class="row"><span><b>{e(name.split("/")[0])}</b>{role}<br><small>{version}</small></span>{cells_type}{meter}{most}{brick}{cells}</summary>'
                     f'<div class="more" data-stage="{e(p.get("stage", ""))}" data-stale="{e(stale)}" data-seen="{e(seen[:10])}" data-issues="{n_all}" data-url="{e("https://github.com/" + name + "/issues")}" data-brick="{e(p.get("brick_state", ""))}" data-for-build="{e(p["version"] if p.get("version") not in (None, "No release") else "")}"><h3>{link("https://github.com/" + name, name)}</h3>{over}<div data-for="2">{rate}</div><div data-for="4">{bricklist}{alertlist}</div><div data-for="5">{reglist}</div><div data-for="6">{buglist}</div>{details}<ul>{feats}</ul>'
                     f'<p class="mute">Newest release: {new} · Last change: {e((d.get("pushed") or "?")[:10])} · Open issues: {e(d.get("open_issues", "?"))}</p></div></details>'))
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
    users, count = cases(past["cases"], auto, info.get("_titles", {}))
    news = "".join(f'<details{" open" if i == 0 else ""}><summary>{e(p.stem)}</summary>{markdown(newest_first(p.read_text("utf-8")))}</details>' for i, p in enumerate(reports))
    fail = f'<div class="stop"><b>{len(errors)} source{"s" if len(errors) != 1 else ""} failed in the last check:</b><ul>' + "".join(f"<li>{e(k)}: {e(v)}</li>" for k, v in errors.items()) + "</ul></div>" if errors else ""
    cam = mine.get("camera")
    camera = f'<section class="cam"><h2>{e(cam["title"])}</h2><p><b>{e(cam["verdict"])}</b></p><ul>{"".join(f"<li>{inline(x)}</li>" for x in cam["points"])}</ul></section>' if cam else ""
    gate = mine.get("gate")
    gate = checklist(gate | {"reviewed": info.get(gate["project"], {}).get("reviewed", "")}, state) if gate else ""
    full = '<button type="button" id="more">Full reports</button>' if news else ""
    short = f'<section class="news"><div class="newsbar"><h2>News</h2><button type="button" id="major" role="switch" aria-checked="false" aria-label="Show major news only"><span>All</span><i></i><span>Major</span></button>{full}</div><div class="feed" tabindex="0" role="region" aria-label="News">{items or "<p>Nothing new yet.</p>"}</div></section><section class="users"><div class="newsbar"><h2>User reports</h2><span class="mute"><b class="n-ok">{count["worked"]}</b> worked · <b class="n-bug">{count["problem"]}</b> problems · <b class="n-dead">{count["bricked"]}</b> bricked</span></div><div class="feed" tabindex="0" role="region" aria-label="User reports">{users or "<p>None yet.</p>"}</div><p class="mute foot">Public posts we found, not a success rate.</p></section><template id="allnews">{news}</template>'
    late = "The daily check may have stopped." if me is None else "Open the Claude app and look at the monitor under Scheduled."
    intro = "" if me else """<div class="notice"><b>Custom firmware can brick your camera and void its warranty.</b> Information only, use at your own risk. <button type="button" class="aslink" id="disclaimer-open">Disclaimer</button></div>"""
    auto = "" if me else "Updates automatically every day · "
    legal = "" if me else """<section class="wide legal"><p><b>Updates.</b> GitHub checks for news, bugs and possible bricking reports several times a day. Major announcements are recognized by their wording, so some may be missed. User reports up to 30 December 2026 were read and summarised; newer ones are sorted by wording and marked “not reviewed”. New α7 IV projects appear in News first and join the table after a manual review. Ratings and features are also updated by hand.</p></section><template id="disclaimer"><p>Information only, not advice or a recommendation. Provided as is, without warranty, and may be wrong or out of date. Ratings are AI-assisted opinions, not test results. Anything you install is at your own risk. As far as the law allows, the maintainer accepts no liability for any loss or damage, including bricked cameras. Not affiliated with Sony or any listed project. Trademarks belong to their owners.</p></template>"""
    page = f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><base target="_blank"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="1800">
<title>α7 IV firmware monitor</title><style>
:root{{color-scheme:dark;--bg:#121718;--card:#1a2122;--ink:#e6ecec;--mute:#9aa8ab;--line:#2f3a3c;--accent:#5cc7bb;--stop:#ff9c8f;--stop-bg:#33201d}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}
main{{max-width:2200px;margin:0 auto;padding:14px 16px 40px}}h1{{font-size:1.5rem;margin:0}}h2{{font-size:1.05rem;margin:0 0 8px}}h3{{font-size:.95rem;margin:12px 0 4px}}p{{margin:6px 0}}
a{{color:var(--accent)}}small,.mute{{color:var(--mute)}}section{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;margin-top:14px}}
header{{display:flex;flex-wrap:wrap;gap:2px 24px;align-items:baseline;justify-content:space-between}}header p{{margin:0;font-size:.9rem}}
.top{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,400px),1fr));gap:12px;margin-top:10px}}.top:empty{{display:none}}.top section{{margin:0;padding:12px 16px;font-size:.92rem;line-height:1.4;display:flex;flex-direction:column}}.top h2{{margin:0 0 4px}}.top p{{margin:0 0 4px}}.top ul{{margin:2px 0;padding-left:18px}}.top li{{padding:2px 0}}.top .foot{{margin:auto 0 0;padding-top:6px}}.foot button,.aslink{{font:inherit;color:var(--accent);background:none;border:0;padding:0;text-decoration:underline;cursor:pointer}}
.role.ended{{color:#f3d48c;border-color:#f3d48c}}.newsbar{{display:flex;gap:14px;align-items:baseline}}.newsbar h2{{margin:0 auto 0 0!important}}.newsbar button{{font:inherit;font-size:.85rem;color:var(--accent);background:none;border:0;padding:0;cursor:pointer}}.newsbar #major{{display:inline-flex;align-items:center;gap:7px;color:var(--mute)}}#major i{{width:30px;height:16px;border-radius:9px;background:var(--line);border:1px solid var(--mute);position:relative;box-sizing:border-box}}#major i::before{{content:"";position:absolute;width:10px;height:10px;border-radius:50%;background:var(--ink);top:2px;left:2px;transition:left .15s}}#major[aria-checked=true] i{{background:#43371a;border-color:#f3d48c}}#major[aria-checked=true] i::before{{left:16px;background:#f3d48c}}#major[aria-checked=false] span:first-child{{color:var(--ink);font-weight:600}}#major[aria-checked=true] span:last-child{{color:#f3d48c;font-weight:600}}#major:focus-visible{{outline:2px solid var(--accent);outline-offset:3px;border-radius:4px}}
.feed{{overflow-y:auto;max-height:240px;margin-top:4px;padding-right:8px}}.top .feed h3{{margin:8px 0 2px;font-size:.8rem;color:var(--mute)}}.top .feed h3:first-child{{margin-top:0}}.feed .major>.tag{{color:#f3d48c;border-color:#f3d48c}}.feed .tag.worked{{color:#7fdc9a;border-color:#3f8a58;background:#15291c}}.feed .tag.problem{{color:#f3d48c;border-color:#7a6430}}.feed li>.tag.bricked{{color:#fff;background:#c62828;border-color:#ff5a4d}}.users .n-ok{{color:#7fdc9a}}.users .n-bug{{color:#f3d48c}}.users .n-dead{{color:#ff9c8f}}.users .mute{{font-size:.85rem}}.feed.big li:not(.major),.feed.big ul:not(:has(.major)),.feed.big h3:not(:has(+ul .major)){{display:none}}
.gate.wait{{border-color:#f0c674}}.gate.go{{border-color:var(--accent)}}.wait>p>b{{color:#f3d48c}}.top .ticks{{list-style:none;padding:0}}.ticks li{{display:flex;gap:8px;color:var(--ink)}}.ticks li::before{{content:"○";color:#f3d48c}}.ticks .ok::before{{content:"✓";color:var(--accent)}}.ticks small{{white-space:nowrap}}.notice{{background:var(--card);border:1px solid #f0c674;border-radius:10px;padding:10px 16px;margin-top:10px;font-size:.92rem}}
#guide{{position:absolute;z-index:5;width:min(270px,calc(100vw - 24px));box-sizing:border-box;background:#243031;border:1px solid var(--accent);border-radius:12px;padding:12px 14px;box-shadow:0 8px 30px #0009}}#guide[hidden]{{display:none}}#guide p{{margin:4px 0 10px;font-size:.92rem}}#guide div{{display:flex;gap:8px;align-items:center}}#guide small{{margin-right:auto}}#guide button{{font:inherit;font-size:.9rem;color:var(--ink);background:none;border:1px solid var(--line);border-radius:6px;padding:4px 12px;cursor:pointer}}#guide::before{{content:"";position:absolute;width:12px;height:12px;background:#243031;border:solid var(--accent);border-width:1px 0 0 1px;left:calc(var(--a) - 7px);top:-7px;transform:rotate(45deg)}}#guide.above::before{{top:auto;bottom:-7px;transform:rotate(225deg)}}#guide.right::before{{left:auto;right:-7px;top:22px;transform:rotate(135deg)}}
.spot{{outline:3px solid var(--accent)!important;outline-offset:-3px;border-radius:5px}}
.p{{position:relative}}.p[open]::after{{content:"";position:absolute;top:0;bottom:0;left:var(--x,0);width:var(--w,100%);box-sizing:border-box;border:2px solid var(--accent);border-radius:8px;pointer-events:none;z-index:2}}
.legal{{font-size:.88rem;color:var(--mute)}}.legal h2{{margin:0 0 6px;font-size:1rem}}.legal p{{margin:6px 0;max-width:1000px}}.legal b{{color:var(--ink)}}
.wide{{margin-top:12px;padding:12px 16px}}.bar2{{display:flex;flex-wrap:wrap;gap:4px 20px;align-items:center}}.bar2 h2,.bar2 p{{margin:0}}#guide-show{{font:inherit;font-size:.85rem;font-weight:600;color:var(--accent);background:none;border:1px solid var(--accent);border-radius:6px;padding:3px 10px;margin-left:auto;cursor:pointer}}#guide-show:hover{{background:var(--accent);color:#10201e}}.how{{font-size:.9rem;color:var(--mute);flex-basis:100%}}#notes-open{{font:inherit;font-size:.9rem;font-weight:600;color:var(--mute);background:none;border:0;padding:0;cursor:pointer}}#notes-open:hover{{color:var(--accent)}}#notes-open::before{{content:"▸";display:inline-block;width:1em}}#notes-open[aria-expanded=true]::before{{content:"▾"}}.bar2 .how p{{max-width:1000px;margin:6px 0 10px}}
ul{{margin:6px 0;padding-left:20px}}.watch{{list-style:none;padding:0}}.watch li{{padding:5px 0}}.tag{{display:inline-block;min-width:54px;text-align:center;border:1px solid;border-radius:5px;font-size:.8rem;padding:0 6px}}.open{{color:var(--stop)}}.ok{{color:var(--accent)}}
.scroll{{overflow-x:auto}}.chart{{min-width:{1025 + 108 * len(cols)}px}}.row>:first-child{{position:sticky;left:0;z-index:1;background:var(--card);align-self:stretch;padding-right:8px}}.head>:first-child{{display:flex;align-items:flex-end}}summary.row>:first-child{{padding-left:22px}}summary.row>:first-child::before{{content:"▸";position:absolute;left:7px;color:var(--accent)}}.p[open]>summary>:first-child::before{{content:"▾"}}.p[open]>summary>:first-child,summary.row:hover>:first-child{{background:#202a2b}}.groups{{border:0;padding:6px 0 0;font-size:.8rem;font-weight:600;color:var(--accent)}}.groups span:not(:first-child){{text-align:center;border-bottom:2px solid var(--line);padding-bottom:3px}}.row .g{{margin-left:10px}}.alarm{{background:#c81e1e;color:#fff;border:2px solid #ff5a4f;border-radius:10px;padding:12px 18px;margin-top:12px}}.alarm>b{{font-size:1.15rem}}.alarm a,.alarm small{{color:#fff}}.c small{{display:block;font-size:.72rem;color:inherit;opacity:.85}}.brick small{{display:block;font-size:.75rem;font-weight:600;color:inherit}}summary button.c.brick.b{{background:#c81e1e;color:#fff;font-weight:800;box-shadow:inset 0 0 0 2px #ff5a4f}}summary button.c.brick.w{{background:#4a1512;color:#ffb3a9;font-weight:700;border:1px solid #c81e1e}}.danger{{border:2px solid #c81e1e;background:#2d1311;border-radius:6px;padding:2px 14px 8px;margin:12px 0}}.danger.b{{border-color:#ff5a4f;background:#3d1210}}.danger h3{{color:#ff9c8f}}.type{{font-size:.88rem;line-height:1.3}}summary button{{font:inherit;color:inherit;background:none;border:0;padding:4px 0;text-align:left;cursor:pointer;border-radius:5px;min-width:0}}summary button:hover{{outline:2px solid var(--accent);outline-offset:1px}}dialog{{width:min(560px,calc(100vw - 32px));max-height:80vh;overflow:auto;background:var(--card);color:var(--ink);border:1px solid #4a5a5d;border-radius:12px;padding:18px 20px}}dialog::backdrop{{background:rgba(0,0,0,.65)}}dialog h3{{color:var(--mute);font-size:.8rem;margin:14px 0 2px}}dialog p{{margin:3px 0}}dialog h2{{margin:2px 0 10px;font-size:1.2rem}}dialog .c{{display:inline-block;padding:4px 12px}}.x{{float:right;font-size:1.5rem;line-height:1;background:none;border:0;color:var(--mute);cursor:pointer;padding:4px 8px;margin:-6px -8px 0 8px}}.newer{{color:#f3d48c}}.key .c{{display:inline-block;padding:1px 8px;margin-right:4px}}.row{{display:grid;grid-template-columns:195px 120px 115px 108px 165px 190px 95px repeat({len(cols)},minmax(100px,1fr));gap:6px;align-items:center;padding:8px 0;border-top:1px solid var(--line)}}.head{{border:0;padding:4px 0 6px;line-height:1.2;color:var(--mute);font-size:.85rem;font-weight:600;align-items:end}}summary.row{{list-style:none;font-weight:400;cursor:default}}summary.row>:first-child{{cursor:pointer}}summary.row>:first-child:hover b{{color:var(--accent);text-decoration:underline}}summary.row::-webkit-details-marker{{display:none}}summary.row:hover,.p[open]>summary{{background:#202a2b}}
.head button{{font:inherit;color:inherit;background:none;border:0;padding:0;cursor:pointer;line-height:1.2}}.head button:hover,.head .up,.head .down{{color:var(--accent)}}.up::after{{content:" ▲"}}.down::after{{content:" ▼"}}.head button:focus-visible{{outline:2px solid var(--accent)}}
.c,summary button.c{{text-align:center;border-radius:5px;padding:6px 4px;font-size:.85rem;background:#1e2627;color:var(--mute)}}.head span:nth-child(n+4){{text-align:center}}.c.y,summary button.c.y{{background:#17403b;color:#9be8de}}.c.t,summary button.c.t{{background:#43371a;color:#f3d48c}}.c.b,summary button.c.b{{background:var(--stop-bg);color:var(--stop)}}.c.u,summary button.c.u{{background:none;border:1px dashed var(--line)}}.more{{padding:4px 12px 12px;width:min(760px,calc(100vw - 80px));position:sticky;left:0;box-sizing:border-box}}
.role{{font-size:.78rem;font-weight:600;color:var(--accent);border:1px solid;border-radius:5px;padding:0 6px;white-space:nowrap}}.bar{{display:inline-flex;gap:3px;margin-right:8px;vertical-align:middle}}.bar i{{width:13px;height:8px;border-radius:2px;background:var(--line)}}.s1,.s2{{--c:var(--stop)}}.s3{{--c:#f0c674}}.s4,.s5{{--c:var(--accent)}}.rate b,.row [class^=s] b{{color:var(--c,var(--mute))}}.bar .on{{background:var(--c)}}
.stop{{background:var(--stop-bg);border-left:4px solid var(--stop);border-radius:4px;padding:10px 14px;margin-top:14px}}summary{{cursor:pointer;font-weight:600;padding:5px 0}}code{{font:.88em ui-monospace,Menlo,monospace}}a:focus-visible,summary:focus-visible{{outline:2px solid var(--accent);outline-offset:2px}}
</style></head><body><main>
<header><h1>α7 IV firmware monitor</h1><p class="mute">{auto}Checked <time id="t" datetime="{e(checked)}">{e(checked or "never")}</time> · Sony's latest: {e(sony)}</p></header>
<div class="stop" id="late" hidden><b>No check in over 36 hours.</b> {late}</div>{warnings}{fail}
{intro}<div class="top">{gate}{camera}{short}</div>
<section class="wide"><div class="bar2"><h2>Projects <small>{sum("/" in k for k in state)}</small></h2><p class="mute key"><span class="c y">Working</span> <span class="c t">Partial, untested or buggy</span> <span class="c b">Open bugs</span> <span class="c u">Unknown</span> <span class="c">Not offered</span></p><button type="button" id="guide-show">Show helper</button><button type="button" id="notes-open" aria-expanded="false" aria-controls="notes">Notes</button><div id="notes" class="how" hidden><p>Safety runs from 1 (very risky) to 5 (low risk). It weighs whether a mod is permanent, how much it was tested on real cameras, reported failures and how easy it is to undo. These are Claude's judgements from public docs and reports, last reviewed {e(info.get("_checked", "?"))}, not a guarantee. The daily check does not change them.</p><p>A project marked as updated or with a new release has changed since its details were last checked by hand. Click any cell to see what it is and its current state, a project name to expand it, or a heading to sort. The safest projects come first; a third click on another heading goes back to that order. Most features counts the recording modes and looks that work; partial, untested and planned ones only break ties. Reported bricking covers any build of that project, from public GitHub reports up to the review date. None found does not mean safe. The version under each name is the one rated. Regions lists only places where a developer or owner reported success; a missing region means no report was found, not that it fails. Scroll sideways for all columns.</p></div></div><div class="scroll"><div class="chart"><div class="row groups">{top}</div><div class="row head">{head}</div>{rows}</div></div></section>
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
document.getElementById("major").onclick=ev=>{{const on=document.querySelector(".feed").classList.toggle("big");ev.currentTarget.setAttribute("aria-checked",on);document.querySelector(".feed").scrollTop=0}};
document.getElementById("notes-open").onclick=ev=>{{const n=document.getElementById("notes");n.hidden=!n.hidden;ev.currentTarget.setAttribute("aria-expanded",!n.hidden)}};
for(const [b,h,x] of [["more","News","allnews"],["disclaimer-open","Disclaimer","disclaimer"]]){{const el=document.getElementById(b);if(el)el.onclick=()=>{{document.getElementById("cell-p").textContent="";document.getElementById("cell-h").textContent=h;body.replaceChildren(document.getElementById(x).content.cloneNode(true));box.showModal()}}}}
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
chart.addEventListener("toggle",()=>{{done(2,900);place()}},true);
pan.addEventListener("scroll",()=>{{place();if(!gliding&&pan.scrollLeft>60)done(4,500)}},{{passive:true}});
G("guide-hide").onclick=hide;G("guide-show").onclick=()=>show(1);
addEventListener("keydown",ev=>{{if(ev.key=="Escape"&&!guide.hidden&&!box.open)hide()}});
new ResizeObserver(place).observe(document.body);addEventListener("resize",place);
let seen=false;try{{seen=localStorage.guide=="seen"}}catch{{}}if(!seen)show(1,false);
</script></body></html>'''
    (HERE / ("index.html" if me is None else "dashboard.html")).write_text(page, "utf-8")
    print("dashboard refreshed")

if __name__ == "__main__":
    build()
