#!/usr/bin/env python3
"""Read-only news check for the a7 IV firmware projects.

check.py          compare live data with state.json; write pending.json and print it
check.py --done   accept pending.json as seen and refresh the dashboard (run after the report is saved)

Only reads from GitHub (through the gh CLI) and Sony's support page.
A source that fails keeps its old state, so nothing is silently skipped.
"""
import concurrent.futures as cf, datetime as dt, hashlib, json, os, re, subprocess, sys, urllib.parse, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE, PENDING = HERE / "state.json", HERE / "pending.json"
REPOS = ["Erlla/sony-a7m4-custom-firmware", "leogenot/sony-a7m4-custom-firmware-open-gate",
         "xcsilent/a7iv-video-extensions", "chengong-art/a7m4-lut-log-shooting",
         "Max-Sum/a7iv-experiments", "ArcaneLantern/arcane-lantern-patch-kit",
         "ArcaneLantern/a7iv-open-gate-test", "zyh00127/a7m4-og2",
         "Sumu559/sony-a7m4-tool-mac", "happyfrog2026/alpha-recovery-tools",
         "Hearts-Ace/lutgo-mobile"]
OWN = "alchemy-color/a7iv-firmware-monitor"  # this monitor, not news
SEARCHES = ["a7iv firmware", "a7m4 firmware", "ilce-7m4", "a7iv open gate", "a7m4 raw video", "a7iv raw",
            # Broader: names, README text and Chinese terms (firmware, custom firmware, flashing, raw video)
            "a7m4", "a7iv", "a7m4 firmware in:readme", "a7iv firmware in:readme", "ilce-7m4 firmware in:readme",
            "a7m4 固件 in:readme", "a7m4 魔改 in:readme", "a7m4 刷机 in:readme", "索尼 a7m4 in:readme"]
SONY = "https://support.sony.jp/electronics/support/software/00400195"

def gh(path, paged=False):
    cmd = ["gh", "api", "-X", "GET", path] + (["--paginate", "--slurp"] if paged else [])
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:300] or "gh failed")
    d = json.loads(r.stdout)
    return [x for page in d for x in page] if paged else d

A7IV = re.compile(r"a7 ?iv|α7 ?iv|a7m4|7m4", re.I)

# --- What people write when a camera is stuck or dead, and likely bug reports. Tuned on every issue up to 2026-12-29.
BRICK=re.compile(r"\bbrick(?:ed|s|ing)?\b|boot[- ]?loop|(?:reboot|restart)(?:s|ing|ed)? (?:in a loop|endlessly|over and over|again and again|constantly)|(?:keeps?|stuck) (?:on )?(?:reboot|restart)ing|(?:won['’]?t|will not|(?:does|did|do)(?: not|n['’]?t)|can ?not|can['’]?t|no longer|never) (?:turn|power|switch|boot|start)(?:s|ed)?(?: back)?(?: on| up)\b|(?:won['’]?t|will not|(?:does|did)(?: not|n['’]?t)|can ?not|can['’]?t|no longer) boot|(?:camera|body|it)(?:['’]s| is| was| went)(?: now)?(?: completely| totally)? dead|变砖|變磚|成砖|砖了|刷挂|刷死|反复重启|无限重启|循环重启|重启循环|不断重启|(?:无法|不能|没法)(?:再)?开机|开不了机|開不了機|不开机",re.I)
# Only wording right beside the match can turn it into a warning, a "no", or a repair guide.
BEFORE=re.compile(r"(?:\b(?:no|not|never|without|avoid(?:s|ing)?|prevent(?:s|ing)?|rather than|instead of|risk(?:s|ing)?|chance)\b(?: \w+){0,4}|\b(?:may|might|could|can|would|if)\b(?: \w+){0,2}|(?:un|de)-?|(?:风险|避免|防止|可能|减少|如果|万一|以防|没有|不会|会不会|是否|担心|怕|导致)[^，。]{0,12})\W*$",re.I)
AFTER=re.compile(r"^\W*(?:risk|warning|protection|recovery|的?风险|的?可能|怎么办)",re.I)
def bricking(text):
    text=re.sub(r"(?m)^\s*>.*$","",re.sub(r"(?s)```.*?```","",text or ""))
    for s in re.split(r"(?<=[!?。！？])|(?<=\.)\s+|\n+",text):
        for m in BRICK.finditer(s):
            w=m.group().lower(); b=s[max(0,m.start()-60):m.start()]
            maybe=w=="bricked" and re.search(r"\b(?:may|might|could)\b(?: \w+){0,2}\W*$",b,re.I)  # "it might be bricked" is a report
            if AFTER.search(s[m.end():]) or (BEFORE.search(b) and not maybe): continue
            return " ".join(s[max(0,m.start()-90):m.end()+90].split())

BUG=re.compile(r"\bbugs?\b|\[problem\]|crash|freez|frozen|\bstuck\b|\bfail(?:s|ed|ure)?\b|\berrors?\b|broken|\bwrong\b|\bissue with\b|\bissue\b|hot pixel|corrupt|violation|(?:does|did|do)(?: not|n['’]?t) |not work|cannot|can['’]?t|卡死|死机|崩溃|黑屏|报错|无法|不能使用|失败|异常|丢失|没有生效|无响应|退化|错误|闪退",re.I)
ASK=re.compile(r"feature request|功能请求|^\W*(?:建议|希望|许愿|求|请问|关于)|能否|能不能|是否可以|research|proposal|\[idea\]|\[test\]|success|成功|question",re.I)
# Reports about another camera only.
OTHER=re.compile(r"ilce-(?!7m4)|ilme-|zv-e|a7 ?s|a7 ?r|a7 ?c|a6\d00|\bfx\d|\ba1\b|\ba9\b",re.I)
def bug(title,labels=()):
    l={x.lower() for x in labels}
    names=title+" "+" ".join(labels)
    if OTHER.search(names) and not A7IV.search(names): return False
    return bool(l&{"bug","problem"} or "result: partly" in l or "result: fails" in l or (BUG.search(title) and not ASK.search(title)))

EUROPE=re.compile(r"\b(?:EU|CEC|UK|Europe(?:an)?|Spain|Spanish|German\w*|France|French|Ital(?:y|ian)|Swiss|Switzerland|Austria\w*|Poland|Polish|Netherlands|Dutch|Belgi\w+|Swed\w+|Denmark|Danish|Norw\w+|Finland|Finnish|Ireland|Irish|Greece|Greek|Czech\w*|Hungar\w+|Romania\w*)\b|欧版|欧洲|歐版|歐洲|欧水|德版|德国|法国|英版|英国|葡萄牙|西班牙|意大利|瑞士",re.I)
BUILD=re.compile(r"alpha[ -]?\d|0\.?1\.?7[ -]?a(?:lpha)?[ -]?\d",re.I)
def europe(text):
    """Text that names a European camera and a test build, e.g. a first European result for alpha2."""
    text=re.sub(r"(?m)^\s*>.*$","",text or "")
    m=EUROPE.search(text); b=BUILD.findall(text)
    if m and b: return " ".join(text[max(0,m.start()-90):m.end()+110].split()), sorted({"alpha"+x[-1] for x in b})

def cut(s, n=1500):
    s = s or ""
    return s if len(s) <= n else s[:n] + " [cut]"

def repo(name, old, since):
    info = gh(f"repos/{name}")
    rel = {}
    for r in gh(f"repos/{name}/releases?per_page=100", True):
        rel[r["tag_name"]] = {"name": r["name"], "url": r["html_url"], "prerelease": r["prerelease"], "published": r["published_at"],
            "body_sha": hashlib.sha256((r["body"] or "").encode()).hexdigest(),
            "assets": {a["name"]: [a["size"], a.get("digest"), a["updated_at"]] for a in r["assets"]}, "_body": r["body"]}
    ev, before = [], (old or {}).get("releases", {})
    everything = gh(f"repos/{name}/issues?state=all&per_page=100", True)
    recent = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
    issues = {}
    for i in everything:
        b = bug(i["title"], [x["name"] for x in i["labels"]])
        if "pull_request" not in i and (i["state"] == "open" or (b and i["closed_at"] >= recent)):
            issues[str(i["number"])] = {"title": i["title"], "url": i["html_url"], "state": i["state"], "updated": i["updated_at"], "bug": b}
    # Bricking reports: opening posts are compared with the last run, comments are read when new.
    alerts, known = list((old or {}).get("alerts", [])), (old or {}).get("brick_seen")
    said = {i["number"]: q for i in everything if (q := bricking(i["title"] + "\n" + (i["body"] or "")))}
    def alert(url, title, date, quote):
        if url not in {a["url"] for a in alerts}:
            alerts.append({"url": url, "title": title, "date": date, "quote": cut(quote, 220)})
            ev.append({"kind": "possible_bricking", "url": url, "title": title, "quote": quote, "note": "Found automatically by wording. Open it and confirm before reporting it as a bricked camera."})
    regional = list((old or {}).get("europe", []))
    def region(url, title, date, text):
        if (hit := europe(text)) and url not in {a["url"] for a in regional}:
            regional.append({"url": url, "title": title, "date": date, "quote": cut(hit[0], 220), "builds": hit[1]})
            if old: ev.append({"kind": "possible_european_result", "url": url, "title": title, "quote": hit[0], "builds": hit[1], "note": "Found automatically by wording. Open it and confirm the camera, the build and whether it worked."})
    for i in everything:
        region(i["html_url"], i["title"], i["updated_at"], i["title"] + "\n" + (i["body"] or ""))
        if known is not None and i["number"] in said and i["number"] not in known:
            alert(i["html_url"], i["title"], i["updated_at"], said[i["number"]])
    if old:
        for t, r in rel.items():
            kind = "new_release" if t not in before else "release_files_changed" if r["assets"] != before[t]["assets"] \
                else "release_notes_changed" if r["body_sha"] != before[t]["body_sha"] else None
            if kind:
                ev.append({"kind": kind, "tag": t, "url": r["url"], "prerelease": r["prerelease"],
                           "assets": r["assets"], "old_assets": before.get(t, {}).get("assets"), "notes": cut(r["_body"], 4000)})
        ev += [{"kind": "release_removed", "tag": t, "url": before[t]["url"]} for t in before if t not in rel]
        if info["archived"] and not old.get("archived"):
            ev.append({"kind": "repo_archived", "url": info["html_url"]})
        for i in everything:
            if i["updated_at"] < since:
                continue
            e = {"kind": "new_issue" if i["created_at"] >= since else "issue_updated", "number": i["number"],
                 "type": "pull request" if "pull_request" in i else "issue", "title": i["title"], "state": i["state"],
                 "url": i["html_url"], "body": cut(i["body"])}
            if i["comments"]:
                c = gh(f"repos/{name}/issues/{i['number']}/comments?since={since}&per_page=100", True)
                for x in c:
                    region(x["html_url"], i["title"], x["updated_at"], x["body"])
                    if q := bricking(x["body"]):
                        alert(x["html_url"], i["title"], x["updated_at"], q)
                e["new_comments"] = [{"by": x["user"]["login"] if x["user"] else "?", "text": cut(x["body"], 800)} for x in c][-15:]
            ev.append(e)
        # Every branch, by push time: commit dates can be older than the push.
        for a in gh(f"repos/{name}/activity?per_page=100"):
            if a["timestamp"] < since:
                break
            branch = a["ref"].removeprefix("refs/heads/")
            p = {"kind": a["activity_type"], "branch": branch, "main_branch": branch == info["default_branch"], "time": a["timestamp"]}
            zero = "0" * 40
            if a["after"] != zero:
                base = a["before"] if a["before"] != zero else info["default_branch"]
                p["url"] = f"{info['html_url']}/compare/{base}...{a['after']}"
                try:
                    c = gh(f"repos/{name}/compare/{base}...{a['after']}")["commits"]
                    p["commit_count"], p["commits"] = len(c), [cut(x["commit"]["message"], 300) for x in c[-20:]]
                except RuntimeError as x:
                    p["commits_error"] = str(x)
            ev.append(p)
    for r in rel.values():
        r.pop("_body")
    return {"releases": rel, "archived": info["archived"], "pushed": info["pushed_at"], "open_issues": info["open_issues_count"], "url": info["html_url"],
            "issues": issues, "brick_seen": sorted(set(known or []) | set(said)), "alerts": alerts[-50:], "europe": regional[-50:]}, ev

def search(_, old, __):
    found = {}
    for q in SEARCHES:
        for r in gh(f"search/repositories?q={urllib.parse.quote_plus(q)}&sort=updated&per_page=100")["items"]:
            found[r["full_name"]] = {"url": r["html_url"], "stars": r["stargazers_count"],
                                     "created": r["created_at"][:10], "about": cut(r["description"], 300)}
    ev = [{"kind": "new_project", "repo": n, **v} for n, v in found.items() if n not in old and n not in REPOS and n != OWN] if old is not None else []
    return sorted(set(old or []) | set(found)), ev

def sony(_, old, __):
    with urllib.request.urlopen(urllib.request.Request(SONY, headers={"User-Agent": "Mozilla/5.0"}), timeout=40) as r:
        page = r.read().decode("utf-8", "replace")
    v = sorted(set(re.findall(r"Ver\. ?(\d+\.\d+)（公開日", page)), key=lambda x: tuple(map(int, x.split("."))))
    if not v or "6.02" not in v:
        raise RuntimeError("Sony page layout changed: version list not found")
    return v, [{"kind": "sony_firmware", "version": x, "url": SONY} for x in v if old and x not in old]

SAY = {"possible_bricking": "possible bricking report, not confirmed:", "new_release": "new release", "release_files_changed": "release files changed for", "release_notes_changed": "release notes changed for",
       "release_removed": "release removed:", "repo_archived": "project archived", "new_issue": "opened", "new_project": "new project", "sony_firmware": "new official firmware"}

def record(result):
    """Add this run's main changes to history.json, for the public page."""
    items = []
    for src, evs in result["events"].items():
        for x in evs:
            if x["kind"] not in SAY or (x["kind"] == "new_project" and not A7IV.search(x["repo"] + " " + (x["about"] or ""))):
                continue
            items.append({"project": "Sony" if src == "sony" else "GitHub search" if src == "github-search" else src, "what": SAY[x["kind"]],
                          "title": x.get("title") or x.get("tag") or x.get("repo") or x.get("version") or "details", "url": x["url"]})
    items.sort(key=lambda x: x["what"] != SAY["possible_bricking"])
    p = HERE / "history.json"
    days = json.loads(p.read_text("utf-8")) if p.exists() else []
    if items:
        date = result["checked"][:10]
        if days and days[0]["date"] == date: days[0]["items"] = items + days[0]["items"]
        else: days.insert(0, {"date": date, "items": items})
    p.write_text(json.dumps(days[:60], indent=1, ensure_ascii=False), "utf-8")

def main():
    if "--done" in sys.argv:
        os.replace(PENDING, STATE_TMP := HERE / "state.tmp")
        d = json.loads(STATE_TMP.read_text("utf-8"))
        STATE_TMP.write_text(json.dumps(d["state"], indent=1, ensure_ascii=False), "utf-8")
        os.replace(STATE_TMP, STATE)
        (HERE / "last_run.json").write_text(json.dumps({"checked": d["result"]["checked"], "errors": d["result"]["errors"]}, indent=1, ensure_ascii=False), "utf-8")
        if not (HERE / "personal.json").exists():
            record(d["result"])
        print("state saved")
        import dashboard
        return dashboard.build()
    old = json.loads(STATE.read_text("utf-8")) if STATE.exists() else {}
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    jobs = {n: repo for n in REPOS} | {"github-search": search, "sony": sony}
    new, events, errors = {}, {}, {}
    with cf.ThreadPoolExecutor(4) as ex:
        fut = {}
        for k, f in jobs.items():
            o = old.get(k, {})
            fut[ex.submit(f, k, o.get("data"), o.get("checked"))] = k
        for f in cf.as_completed(fut):
            k = fut[f]
            try:
                data, ev = f.result()
                new[k] = {"checked": now, "data": data}
                if ev: events[k] = ev
            except Exception as e:
                errors[k] = f"{type(e).__name__}: {e}"
                if k in old: new[k] = old[k]
    out = {"checked": now, "first_run_sources": [k for k in new if k not in old], "last_checked": {k: v["checked"] for k, v in old.items()},
           "errors": errors, "events": events}
    PENDING.write_text(json.dumps({"result": out, "state": new}, indent=1, ensure_ascii=False), "utf-8")
    print(json.dumps(out, indent=1, ensure_ascii=False))
    sys.exit(2 if errors else 0)

if __name__ == "__main__":
    main()
