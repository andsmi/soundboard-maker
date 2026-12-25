#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10"]
# ///
"""sb.py - make a tap-to-play soundboard from a movie. Run: uv run --script sb.py <command> -h

setup    config | check | add-folder | add-plex | set-images | set-subs | set-publish | set-boards
movie    find | init | getsubs | subs
clips    frames | reframe | cut | looks | comics
page     serve | pack | publish
"""
import argparse, base64, html, io, json, math, os, re, shlex, shutil, subprocess, sys, tempfile, threading, time, secrets
import urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
CONF = Path(os.environ.get("SOUNDBOARD_CONFIG", "~/.config/soundboard-maker/config.json")).expanduser()
VIDEO = (".mkv", ".mp4", ".m4v", ".avi", ".mov", ".ts", ".m2ts", ".mpg", ".webm")
TEXT_SUBS = ("subrip", "ass", "ssa", "mov_text", "webvtt", "text")
N = 9  # candidate pictures per clip


def die(m): sys.exit("ERROR " + m)
def words(s): return re.sub(r"[^a-z0-9]+", " ", s.lower().replace("'", "")).split()


def machine():
    """-> (processors, GB of memory) really ours to use: a cloud box may be held to less than the host has."""
    def read(f):
        try: return Path("/sys/fs/cgroup", f).read_text().split()
        except OSError: return []
    cpus = [os.cpu_count() or 1] + ([len(os.sched_getaffinity(0))] if hasattr(os, "sched_getaffinity") else [])
    q = read("cpu.max") or read("cpu/cpu.cfs_quota_us") + read("cpu/cpu.cfs_period_us")  # cgroup v2, else v1
    if len(q) == 2 and q[0].isdigit() and q[1].isdigit() and int(q[0]) and int(q[1]): cpus.append(int(q[0]) / int(q[1]))  # "max" or -1: no limit
    mem = [int(x[0]) for x in (read("memory.max"), read("memory/memory.limit_in_bytes")) if x and x[0].isdigit()]
    try: mem.append(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"))
    except (AttributeError, ValueError, OSError): pass
    return float(min(cpus)), min(mem, default=8 * 2**30) / 2**30


# ---------- saved setup ----------
def conf():
    c = json.loads(CONF.read_text()) if CONF.exists() else {}
    c.setdefault("sources", []); c.setdefault("publish", None); c.setdefault("boards_dir", "~/soundboards"); return c


def write(p, text):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    t = p.with_name(p.name + ".tmp"); t.write_text(text); os.replace(t, p)


def save_conf(c): write(CONF, json.dumps(c, indent=1)); print("saved", CONF)


def secret(ref):
    """Tokens are stored as a pointer, never as the value: env:NAME, keychain:service[/account], file:/path#KEY"""
    kind, _, v = ref.partition(":")
    if kind == "env": s = os.environ.get(v)
    elif kind == "keychain":
        if not shutil.which("security"): die("keychain: works only on a Mac. Use env:NAME or file:/path#KEY")
        svc, _, acct = v.partition("/")
        s = subprocess.run(["security", "find-generic-password", "-s", svc, *(["-a", acct] if acct else []), "-w"], capture_output=True, text=True).stdout.strip()
    elif kind == "file":
        f, _, key = v.partition("#"); t = Path(f).expanduser().read_text()
        m = re.search(rf"^\s*(?:export\s+)?{re.escape(key)}\s*=\s*(.*)$", t, re.M) if key else None
        s = (m.group(1) if m else "" if key else t).strip().strip("'\"")
    else: die("token must be env:NAME, keychain:service/account or file:/path#KEY, so the secret itself is not saved here")
    return s or die(f"no token found at {ref}")


def add_source(s):
    c = conf(); c["sources"] = [x for x in c["sources"] if x["name"] != s["name"]] + [s]; save_conf(c)


# ---------- reaching the movie ----------
def on(host, cmd, **k):
    """Run a command here, or on the machine that holds the movies."""
    return subprocess.run(["ssh", host, shlex.join(cmd)] if host else cmd, stdin=subprocess.DEVNULL, capture_output=True, **k)


def plex(src, path, method="GET"):
    q = urllib.request.Request(src["url"].rstrip("/") + path, method=method, headers={"Accept": "application/json", "X-Plex-Token": secret(src["token"]), "User-Agent": "soundboard-maker"})
    with urllib.request.urlopen(q, timeout=30) as r: return r.read()


def list_source(s):
    """-> [{source, title, path | plex, dvd}]"""
    if s["type"] == "plex":
        out = []
        for d in json.loads(plex(s, "/library/sections"))["MediaContainer"].get("Directory", []):
            if d["type"] != "movie": continue
            for m in json.loads(plex(s, f"/library/sections/{d['key']}/all"))["MediaContainer"].get("Metadata", []):
                for me in m.get("Media", []):
                    for p in me.get("Part", []):
                        out.append(dict(source=s["name"], title=f"{m['title']} ({m.get('year', '?')})", plex=p["key"], rating_key=m["ratingKey"], path=p.get("file", ""), size=p.get("size", 0)))
        return out
    root = s["path"] if s.get("host") else str(Path(s["path"]).expanduser())
    pat = [x for e in VIDEO + (".vob",) for x in ("-o", "-iname", "*" + e)][1:]
    r = on(s.get("host"), ["find", "-H", root, "-type", "f", "(", *pat, ")", "-exec", "ls", "-ln", "{}", "+"], text=True, errors="replace")
    if r.returncode and not r.stdout: die(f"{s['name']}: {r.stderr.strip()[:300]}")
    out, dvd = [], {}
    for l in r.stdout.splitlines():
        m = re.match(r"\S+\s+\d+\s+\d+\s+\d+\s+(\d+)\s.*?(/.*)$", l)
        if not m: continue
        size, p = int(m[1]), m[2]
        if p.lower().endswith(".vob"):
            v = re.match(r"(.*)/VTS_(\d+)_([1-9])\.VOB$", p, re.I)
            if v: dvd.setdefault(v[1], {}).setdefault(v[2], []).append((p, size))
        elif not re.search(r"\bsample\b", p, re.I):
            out.append(dict(source=s["name"], title=os.path.relpath(p, root), path=p, size=size))
    for d, sets in dvd.items():  # the feature is the biggest title set on the disc
        best = max(sets.values(), key=lambda f: sum(x[1] for x in f))
        out.append(dict(source=s["name"], title=os.path.relpath(d, root) + "  [DVD folder]", path=d, dvd=sorted(x[0] for x in best), size=sum(x[1] for x in best)))
    return out


def source(m):
    if m["source"] == "file": return {"name": "file", "type": "folder", "path": os.path.dirname(m["path"])}  # sb init --file
    return next((x for x in conf()["sources"] if x["name"] == m["source"]), None) or die(f"source {m['source']!r} is no longer set up")


def ff_in(b):
    """-> (host, ffmpeg input arguments) for a board's movie"""
    m = b["movie"]
    if m.get("local"): return None, ["-i", str(b["_dir"] / m["local"])]
    s = source(m)
    if m.get("plex"): return None, ["-headers", f"X-Plex-Token: {secret(s['token'])}\r\n", "-i", s["url"].rstrip("/") + m["plex"]]
    return s.get("host"), ["-i", m["path"]]


def ff(b, pre, post):
    host, i = ff_in(b); r = on(host, ["ffmpeg", "-v", "error", "-nostdin", *pre, *i, *post, "-"])
    if r.returncode: die("ffmpeg: " + re.sub(r"X-Plex-Token: \S+", "X-Plex-Token: ***", r.stderr.decode(errors="replace"))[-500:])
    return r.stdout


# ---------- boards ----------
def bdir(slug): return Path(conf()["boards_dir"]).expanduser() / slug


def load(slug):
    d = bdir(slug); f = d / "board.json"
    if not f.exists(): die(f"no board at {f}. Run find, then init.")
    b = json.loads(f.read_text()); b["_dir"] = d; seen = set()
    for i in items(b):
        for k in ("id", "phrase", "character", "description", "start", "end"):
            if k not in i: die(f"{i.get('id', i)}: missing {k!r}")
        if not re.fullmatch(r"[a-z0-9-]+", i["id"]): die(f"bad id {i['id']!r}: use a-z, 0-9 and -")
        if i["id"] in seen: die(f"duplicate id {i['id']}")
        if not 0 < i["end"] - i["start"] < 40: die(f"{i['id']}: bad start/end")
        seen.add(i["id"])
    return b


def save(b): write(b["_dir"] / "board.json", json.dumps({k: v for k, v in b.items() if k != "_dir"}, indent=1, ensure_ascii=False))
def items(b): return [i for x in b["buttons"] for i in x["items"]]
def chosen(b, ids):
    bad = set(ids) - {i["id"] for i in items(b)}
    if bad: die("no such clip: " + ", ".join(sorted(bad)))
    return [i for i in items(b) if not ids or i["id"] in ids]


def drawn(b, i):
    """Path of the comic panel, if it was drawn from the picture now picked."""
    p = b["_dir"] / "comics" / f"{i['id']}.png"; m = p.with_suffix(".json"); was = json.loads(m.read_text()) if p.exists() and m.exists() else {}
    return p if was.get("pick") == i.get("pick", N // 2) and was.get("crop") == (reframed(b, i) and i["reframe"]["crop"]) and was.get("who") == i.get("who") else None


def reframed(b, i):
    """The approved closer crop, if it was made from the picture now picked."""
    r = i.get("reframe") or {}; p = b["_dir"] / f"reframes/{i['id']}.jpg"
    return p if r.get("use") and r["pick"] == i.get("pick", N // 2) and p.exists() else None


def still(b, i): return reframed(b, i) or b["_dir"] / f"frames/{i['id']}_{i.get('pick', N // 2)}.jpg"


def cmd_find(a):
    q = words(" ".join(a.title)); hits = []
    for s in conf()["sources"] or die("no movie sources saved yet: add-folder or add-plex first"):
        if a.source and s["name"] != a.source: continue
        try: found = list_source(s)
        except Exception as e: print(f"! {s['name']}: {e}"); continue
        n = [m for m in found if all(w in words(m["title"] + " " + m["path"]) for w in q)]; print(f"{s['name']}: {len(found)} movies, {len(n)} match"); hits += n
    write(CONF.parent / "last-find.json", json.dumps(hits))
    for k, m in enumerate(hits[:40], 1): print(f"{k:3}  {m['size'] / 1e9:5.1f} GB  [{m['source']}]  {m['title']}")


def srt_for(b, info):
    """Best English (or --lang) text subtitles: a file beside the movie, Plex, then inside the movie."""
    m, lang = b["movie"], b.get("lang", "en"); s = source(m)
    codes = {lang, {"en": "eng", "fr": "fre", "es": "spa", "de": "ger", "it": "ita"}.get(lang, lang)}
    if m.get("plex"):
        for me in json.loads(plex(s, f"/library/metadata/{m['rating_key']}"))["MediaContainer"]["Metadata"][0]["Media"]:
            for p in me["Part"]:
                for t in p.get("Stream", []) if p["key"] == m["plex"] else []:
                    if t["streamType"] == 3 and t.get("key") and t.get("codec") == "srt" and {t.get("languageCode"), t.get("languageTag")} & codes: return plex(s, t["key"]), "Plex subtitle file"
    elif not m.get("dvd"):
        d, stem = os.path.split(m["path"]); stem = os.path.splitext(stem)[0]
        root = s["path"] if s.get("host") else str(Path(s["path"]).expanduser())
        r = on(s.get("host"), ["find", "-H", d, "-maxdepth", "1" if d.rstrip("/") == root.rstrip("/") else "3", "-iname", "*.srt"], text=True, errors="replace")
        flat = d.rstrip("/") == root.rstrip("/")  # many films in one folder: only a file named like this one is its own
        def score(p):
            n = os.path.basename(p).lower(); mine = n.startswith(stem.lower()) and not n[len(stem):][:1].isalnum(); w = set(words(n[len(stem):] if mine else n))
            if flat and not mine: return -99
            return mine * 6 + bool(w & (codes | {"english"} if lang == "en" else codes)) * 3 - ("forced" in w) * 9
        c = sorted(((score(p), p) for p in r.stdout.splitlines()), reverse=True)
        if c and c[0][0] >= 2:
            p = c[0][1]; return on(s.get("host"), ["cat", p]).stdout, p
    subs = [x for x in info["streams"] if x["codec_type"] == "subtitle" and x["codec_name"] in TEXT_SUBS and x.get("tags", {}).get("language", "und") in codes | {"und"} and not x.get("disposition", {}).get("forced")]
    if subs: return ff(b, [], ["-map", f"0:{subs[0]['index']}", "-f", "srt"]), "inside the movie file"
    return None, None


def imdb(b):
    """The film's IMDb quotes page, when Plex knows the id."""
    m = b["movie"]; s = source(m)
    if m.get("plex"):
        g = [x["id"] for x in json.loads(plex(s, f"/library/metadata/{m['rating_key']}?includeGuids=1"))["MediaContainer"]["Metadata"][0].get("Guid", []) if x["id"].startswith("imdb://")]
        if g: return f"https://www.imdb.com/title/{g[0][7:]}/quotes/"
    return "https://www.imdb.com/find/?s=tt&q=" + urllib.parse.quote(b["title"]) + "  (open the film, then Quotes)"


def cmd_init(a):
    d = bdir(a.slug)
    if not re.fullmatch(r"[a-z0-9-]+", a.slug): die("slug: use a-z, 0-9 and -")
    if (d / "board.json").exists(): die(f"{d} already exists")
    if bool(a.file) == bool(a.pick): die("give either --pick N, from the last find, or --file /path/to/video")
    if a.file:
        f = Path(a.file).expanduser().resolve()
        if not f.is_file(): die(f"no such file: {f}")
        m = dict(source="file", title=f.stem, path=str(f), size=f.stat().st_size)
    else:
        last = CONF.parent / "last-find.json"; hits = json.loads(last.read_text()) if last.exists() else []
        m = hits[a.pick - 1] if 0 < a.pick <= len(hits) else die("no such number in the last find")
    (d / "work").mkdir(parents=True, exist_ok=True)
    b = dict(title=a.title or m["title"], lang=a.lang, movie=m, header=None, buttons=[], _dir=d)
    if m.get("dvd"):
        s = next(x for x in conf()["sources"] if x["name"] == m["source"])
        if shutil.disk_usage(d).free < m["size"] * 1.3: die(f"needs {m['size'] / 1e9:.1f} GB free to join the DVD files")
        print("joining the DVD files...", flush=True); cat = ["cat", *m["dvd"]]
        p = subprocess.Popen(["ssh", s["host"], shlex.join(cat)] if s.get("host") else cat, stdout=subprocess.PIPE)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-fflags", "+genpts", "-f", "mpeg", "-i", "-", "-map", "0:v:0", "-map", "0:a", "-c", "copy", str(d / "work/movie.mkv")], stdin=p.stdout, check=True)
        m["local"] = "work/movie.mkv"
    host, i = ff_in(b); r = on(host, ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", *i])
    if r.returncode: die("cannot read the movie (copy-protected discs are not supported): " + re.sub(r"X-Plex-Token: \S+", "***", r.stderr.decode())[-300:])
    info = json.loads(r.stdout); au = [x for x in info["streams"] if x["codec_type"] == "audio"] or die("no audio track")
    codes = {a.lang, {"en": "eng", "fr": "fre", "es": "spa", "de": "ger", "it": "ita"}.get(a.lang, a.lang)}
    k = next((n for n, x in enumerate(au) if x.get("tags", {}).get("language") in codes and "comment" not in x.get("tags", {}).get("title", "").lower()), 0)
    if a.audio is not None: k = a.audio
    ch = au[k]["channels"]; pan = "pan=mono|c0=FC," if ch >= 5 or "3.0" in au[k].get("channel_layout", "") else ""
    print(f"audio track {k + 1} of {len(au)}: {ch} channels, " + ("using the centre (dialogue) channel" if pan else "mixed down, so expect more background"), flush=True)
    post = ["-map", f"0:a:{k}", "-vn", "-sn", "-af", pan + "aresample=44100:async=1:first_pts=0", "-ac", "1", "-c:a", "flac", "-f", "flac"]
    cmd = ["ffmpeg", "-v", "error", "-nostdin", *i, *post, "-"]
    p = subprocess.Popen(["ssh", host, shlex.join(cmd)] if host else cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "-", "-c:a", "pcm_s16le", str(d / "work/dialogue.wav")], stdin=p.stdout, check=True)
    if p.wait(): die("could not read the whole audio track")
    t, where = srt_for(b, info)
    if t: (d / "work/movie.srt").write_bytes(t)
    save(b); print(f"{d}\nmovie {float(info['format']['duration']) / 60:.0f} min, subtitles: {where or 'NONE with this copy. Next: transcribe.py srt ' + a.slug + ', or usesubs with your own file'}\nfan quotes: {imdb(b)}")


def public_subs(b):
    """Look the film up on OpenSubtitles, directly with the user's free key and through Plex's own search.  -> [{via, name, sdh, get}]"""
    m, lang, out = b["movie"], b.get("lang", "en"), []; c = conf(); year = re.search(r"\b(19|20)\d\d\b", m["title"]); year = year and year[0]
    for s in [x for x in c["sources"] if x["type"] == "plex"]:  # works for a folder movie too, if Plex has the same film
        try:
            key = m.get("rating_key") if m["source"] == s["name"] else None
            if not key:
                L = [x for d in json.loads(plex(s, "/library/sections"))["MediaContainer"].get("Directory", []) if d["type"] == "movie" for x in json.loads(plex(s, f"/library/sections/{d['key']}/all"))["MediaContainer"].get("Metadata", [])]
                same = [x for x in L if words(x["title"]) == words(re.sub(r"\(\d{4}\)", "", b["title"])) and (not year or abs(int(x.get("year") or year) - int(year)) < 2)]
                if not same: continue
                key = same[0]["ratingKey"]
            for t in json.loads(plex(s, f"/library/metadata/{key}/subtitles?language={lang}"))["MediaContainer"].get("Stream", []):
                if t.get("codec") == "srt" and not t.get("forced"): out.append(dict(via="plex", name=t.get("title") or "", sdh=bool(t.get("hearingImpaired")), source=s["name"], rating_key=key, key=t["key"]))
        except Exception as e: print(f"! {s['name']}: {type(e).__name__} {e}")
    if c.get("opensubtitles"):
        q = {"languages": lang, "query": re.sub(r"\(\d{4}\)", "", b["title"]).strip().lower(), "type": "movie"} | ({"year": year} if year else {})
        try:
            for x in opensubs("/subtitles?" + urllib.parse.urlencode(sorted(q.items())))["data"]:
                x = x["attributes"]
                if x.get("files") and not x.get("foreign_parts_only") and not x.get("machine_translated") and not x.get("ai_translated"): out.append(dict(via="opensubtitles", name=x.get("release") or "", sdh=bool(x.get("hearing_impaired")), file_id=x["files"][0]["file_id"]))
        except Exception as e: print(f"! opensubtitles: {type(e).__name__} {e}")
    mine = set(words(m["path"] or m["title"]))  # the release named most like the user's file is the likeliest to be in step
    return sorted(out, key=lambda t: (-len(mine & set(words(t["name"]))) + t["sdh"], t["via"] == "plex"))


def opensubs(path, body=None):
    q = urllib.request.Request("https://api.opensubtitles.com/api/v1" + path, json.dumps(body).encode() if body else None, {"Api-Key": secret(conf()["opensubtitles"]), "User-Agent": "soundboard-maker v1.0", "Accept": "application/json", "Content-Type": "application/json"})
    with urllib.request.urlopen(q, timeout=40) as r: return json.loads(r.read())


def cmd_getsubs(a):
    b = load(a.slug); L = public_subs(b)
    for k, t in enumerate(L[:15], 1): print(f"{k:3}  [{t['via']}]  {t['name']}{'  (with sound descriptions)' if t['sdh'] else ''}")
    if not L: die("nothing found. Next: transcribe.py srt " + a.slug)
    if not a.pick: return
    if not 0 < a.pick <= len(L): die("no such number")
    t = L[a.pick - 1]
    if t["via"] == "plex":
        if not (a.plex_ok or conf().get("plex_subtitles")): die("Plex can only fetch this by adding the subtitle to the film in the user's library. Ask first, then add --plex-ok.")
        s = next(x for x in conf()["sources"] if x["name"] == t["source"]); meta = f"/library/metadata/{t['rating_key']}"
        ours = lambda: {x["key"]: x for v in json.loads(plex(s, meta))["MediaContainer"]["Metadata"][0]["Media"] for p in v["Part"] for x in p.get("Stream", []) if x["streamType"] == 3 and x.get("key")}
        old = set(ours()); plex(s, meta + "/subtitles?" + urllib.parse.urlencode({"key": t["key"], "codec": "srt", "language": b.get("lang", "en"), "providerTitle": "OpenSubtitles"}), "PUT")
        for _ in range(20):
            time.sleep(1); new = [k for k in ours() if k not in old]
            if new: break
        else: die("Plex did not add the subtitle")
        raw = plex(s, new[0])
    else:
        with urllib.request.urlopen(urllib.request.Request(opensubs("/download", {"file_id": t["file_id"]})["link"], headers={"User-Agent": "soundboard-maker v1.0"}), timeout=40) as r: raw = r.read(5_000_000)
    save_subs(b, raw, t["name"])


def save_subs(b, raw, name):
    if raw.count(b"-->") < 20: die("that is not a usable .srt subtitle file")
    f = b["_dir"] / "work/movie.srt"
    if f.exists(): shutil.copy(f, f.with_name("previous.srt"))
    f.write_bytes(raw); print(f"saved {name}\nNow check it is in step with the film: transcribe.py sync {b['_dir'].name}")


def cmd_usesubs(a):
    p = Path(a.file).expanduser()
    if not p.is_file(): die(f"no such file: {p}")
    save_subs(load(a.slug), p.read_bytes(), p.name)


def cues(d):
    f = d / "work/movie.srt"
    if not f.exists(): die(f"no subtitles yet: transcribe.py srt {d.name}, or usesubs {d.name} FILE")
    raw = f.read_bytes()
    try: t = raw.decode("utf-8-sig")
    except UnicodeDecodeError: t = raw.decode("cp1252", "replace")
    sec = lambda x: sum(float(v.replace(",", ".")) * k for v, k in zip(x.split(":"), (3600, 60, 1)))
    for m in re.finditer(r"(\d+:\d\d:\d\d[,.]\d+)\s*-->\s*(\d+:\d\d:\d\d[,.]\d+)[^\n]*\n(.*?)(?=\n\s*\n|\Z)", t.replace("\r", ""), re.S):
        yield sec(m[1]), sec(m[2]), re.sub(r"<[^>]+>|\{[^}]+\}", "", " / ".join(m[3].split("\n"))).strip()


def cmd_subs(a):
    C = list(cues(bdir(a.slug)))
    if a.at: hit = {k for k, c in enumerate(C) if a.at[0] <= c[1] and c[0] <= a.at[1]}
    else:
        hit = set()
        for q in a.text:
            w = words(q); n = 0
            for k in range(len(C)):  # a quote often runs over several cues
                if set(w) <= set(words(" ".join(c[2] for c in C[k:k + 3]))) and set(w) & set(words(C[k][2])): hit |= set(range(k, min(k + 3, len(C)))); n += 1
            if not n: print(f"-- not in the subtitles: {q}")
    last = None
    for k in sorted(hit):
        if last is not None and k > last + 1: print()
        print("%.2f-%.2f  %s" % C[k]); last = k


def sheet(rows, out, w=240):
    """rows: [(label, [(caption, image path)])]"""
    from PIL import Image, ImageDraw
    h = w * 2 // 3; cols = max(len(r[1]) for r in rows); S = Image.new("RGB", (w * cols, (h + 16) * len(rows))); d = ImageDraw.Draw(S)
    for y, (label, pics) in enumerate(rows):
        for x, (cap, p) in enumerate(pics):
            im = Image.open(p).convert("RGB"); im.thumbnail((w, h)); S.paste(im, (x * w, y * (h + 16) + 16)); d.text((x * w + 3, y * (h + 16) + 2), f"{label} {cap}" if x == 0 else cap, fill="yellow")
    out.parent.mkdir(exist_ok=True); S.save(out, quality=85); print("sheet", out)


def cmd_frames(a):
    b = load(a.slug); d = b["_dir"]; (d / "frames").mkdir(exist_ok=True)
    todo = [i for i in chosen(b, a.ids) if a.ids or i.get("frames_for") != [i["start"], i["end"]]]
    def one(i):
        t0 = max(0, i["start"] - .3); fps = N / (i["end"] - t0 + .3)
        raw = ff(b, ["-ss", f"{t0:.3f}", "-t", f"{N / fps + .5:.3f}"], ["-an", "-sn", "-vf", f"fps={fps:.4f},scale=640:-2", "-frames:v", str(N), "-q:v", "3", "-c:v", "mjpeg", "-f", "image2pipe"])
        J = [b"\xff\xd8" + x for x in raw.split(b"\xff\xd8\xff")[1:]]; J = [b"\xff\xd8\xff" + x[2:] for x in J]
        if len(J) != N: return f"{i['id']}: got {len(J)} pictures, expected {N}"
        for k, x in enumerate(J): (d / f"frames/{i['id']}_{k}.jpg").write_bytes(x)
        i["frames"] = [round(t0 + k / fps, 2) for k in range(N)]; i["frames_for"] = [i["start"], i["end"]]; i["pick"] = N // 2
    with ThreadPoolExecutor(4) as p: bad = [x for x in p.map(one, todo) if x]
    save(b); print(*bad, f"{len(todo) - len(bad)} clips done", sep="\n")
    have = [i for i in todo if i.get("frames")]
    for k in range(0, len(have), 8): sheet([(i["id"], [(str(n), d / f"frames/{i['id']}_{n}.jpg") for n in range(N)]) for i in have[k:k + 8]], d / f"sheets/frames-{k // 8 + 1}.jpg")


def cmd_reframe(a):
    """Closer crops around the subject: preview first, --use only what the user approved."""
    b = load(a.slug); d = b["_dir"]; new = {}
    for x in a.clips:
        k, _, v = x.partition("="); new[k] = [float(n) for n in v.split(",")] if v else None
        if v and (len(new[k]) != 4 or not (0 <= new[k][0] < new[k][2] <= 1 and 0 <= new[k][1] < new[k][3] <= 1)): die(f"{k}: give left,top,right,bottom from 0 to 1")
    todo = chosen(b, list(new)) if new else [i for i in items(b) if i.get("reframe")]
    if a.use or a.undo:
        if not new and not a.all: die("name the clips, or --all")
        for i in todo:
            if a.undo: i.pop("reframe", None)
            elif not i.get("reframe"): die(f"{i['id']}: preview it first")
            else: i["reframe"]["use"] = True
        save(b); print(len(todo), "undone" if a.undo else "reframed"); return
    from PIL import Image
    (d / "reframes").mkdir(exist_ok=True)
    def one(i):
        k = i.get("pick", N // 2); c = new.get(i["id"]) or (i.get("reframe") or {}).get("crop") or die(f"{i['id']}: no crop given")
        im = Image.open(io.BytesIO(ff(b, ["-ss", f"{i['frames'][k]:.3f}"], ["-an", "-sn", "-frames:v", "1", "-vf", "scale=trunc(iw*sar/2)*2:ih,setsar=1", "-c:v", "png", "-f", "image2pipe"]))).convert("RGB")
        W, H = im.size; l, t, r, z = c[0] * W, c[1] * H, c[2] * W, c[3] * H; w = min(W, max(r - l, (z - t) * 1.5)); h = min(H, w / 1.5); w = min(w, h * 1.5)  # grow to 3:2, the shape of a button
        l = min(max(0, (l + r - w) / 2), W - w); t = min(max(0, (t + z - h) / 2), H - h)
        im.crop((int(l), int(t), int(l + w), int(t + h))).save(d / f"reframes/{i['id']}.jpg", quality=93); i["reframe"] = {"pick": k, "crop": c, "use": False}
        return f"{i['id']}: {w:.0f}x{h:.0f} pixels" + (" (will look soft)" if w < 400 else "")
    with ThreadPoolExecutor(4) as p: print(*p.map(one, todo), sep="\n")
    save(b)
    for k in range(0, len(todo), 6): sheet([(i["id"], [("before", d / f"frames/{i['id']}_{i.get('pick', N // 2)}.jpg"), ("after", d / f"reframes/{i['id']}.jpg")]) for i in todo[k:k + 6]], d / f"sheets/reframe-{k // 6 + 1}.jpg", 420)


def cmd_cut(a):
    b = load(a.slug); d = b["_dir"]; how = lambda i: i.get("denoise") or b.get("denoise", "soft"); begin = lambda i: t if i["start"] < (t := i.get("sound_from", 0)) < i["end"] else i["start"]  # after any noise before the first word
    key = lambda i: [begin(i), i["end"], how(i)]; raw = lambda i: [begin(i), i["end"], "none"]
    mode_of = (lambda i: "none") if a.quick else how
    done = lambda i: i.get("cut_for") == key(i) or a.quick and i.get("cut_for") == raw(i)  # --quick never replaces a cleaned clip
    wanted = lambda i: a.quick or a.ids or not i.get("drop")  # no point cleaning what the user turned down
    todo = [i for i in chosen(b, a.ids) if wanted(i) and (not done(i) or not (d / f"clips/{i['id']}.mp3").exists())]
    if bad := {mode_of(i) for i in todo} - {"soft", "demucs", "deep", "none"}: die("denoise must be soft, demucs, deep or none, not " + ", ".join(map(str, bad)))
    cpus, gb = machine(); n = max(1, min(3, int(cpus // 4), int(gb // 2.5)))  # jobs at once
    threads = max(1, min(4 if n > 1 else 8, math.ceil(cpus / n))); jobs = []
    for mode in ("soft", "demucs", "deep", "none"):
        g = [i for i in todo if mode_of(i) == mode]; k = min(n if mode != "none" else 1, len(g))
        jobs += [(mode, g[x::k]) for x in range(k)]
    script = str(HERE / "clean_voice.py"); nosrc = []; failed = []
    # "none" needs no speech models, so it skips their big download
    tool = lambda m: ["uv", "run", *PLAIN, "python", script] if m == "none" else ["uv", "run", *nosrc, *(DEEP if m != "demucs" else []), "--script", script]
    if todo:
        clean = any(m != "none" for m, _ in jobs)
        print(f"{len(todo)} clip{'s' * (len(todo) > 1)} to cut, {min(n, len(jobs))} at a time" + (" (the first run also downloads the sound cleaner)" if clean else ""), flush=True)
    for m in dict(jobs):  # install once, not three times at once
        r = subprocess.run([*tool(m), "-h"], capture_output=True, text=True)
        if r.returncode and m != "none" and not nosrc:  # some sandboxes block PyTorch's own site but allow PyPI
            nosrc = ["--no-sources"]; r = subprocess.run([*tool(m), "-h"], capture_output=True, text=True)
        if r.returncode: die("cannot install the sound cleaner: " + r.stderr[-600:])
    lock = threading.Lock(); procs = []; stop = threading.Event(); count = 0; t0 = time.time()

    def finished(i, line):
        """Say so, and save it at once, so a stopped run carries on where it left off."""
        nonlocal count
        with lock:
            count += 1; left = (time.time() - t0) / count * (len(todo) - count)
            eta = f", about {max(1, round(left / 60))} min left" if count >= 3 and count < len(todo) else ""
            print(f"[{count} of {len(todo)}{eta}] {line}", flush=True)
            now = load(a.slug)  # fresh: the "who" page may have saved answers during the cut
            for j in items(now):
                if j["id"] == i["id"]: j["cut_for"] = raw(i) if a.quick else key(i); save(now)

    def run(j):
        mode, g = j; left = {i["id"]: i for i in g}
        w = [x for i in g for x in ("--window", f"{i['id']},{begin(i)},{i['end']}")]
        with tempfile.TemporaryFile("w+", errors="replace") as err:  # a file, so a chatty child can never block on a full pipe
            with lock:
                if stop.is_set(): return
                p = subprocess.Popen([*tool(mode), "-o", str(d / "clips"), "--denoise", mode, "--threads", str(threads), "--movie", str(d / "work/dialogue.wav"), *w], stdout=subprocess.PIPE, stderr=err, text=True, errors="replace")
                procs.append(p)
            for line in p.stdout:
                if i := left.pop(line.split(" ", 1)[0], None): finished(i, line.rstrip())
            if p.wait() and not stop.is_set():
                err.seek(0); failed.append(mode)
                with lock: print("FAILED " + err.read()[-600:], flush=True)

    with ThreadPoolExecutor(n) as pool:
        try: list(pool.map(run, jobs))
        except KeyboardInterrupt:
            with lock:
                stop.set()
                for p in procs: p.terminate()
            die("stopped. The finished clips are saved: run the same command to carry on")
    L = [i for i in items(load(a.slug)) if not i.get("drop") or i["id"] in a.ids or a.quick]
    has = lambda i: (d / f"clips/{i['id']}.mp3").exists()
    print(f"{sum(done(i) and has(i) for i in L)} of {len(L)} clips cut")
    if a.quick: print(f"these are quick cuts, not all cleaned. For the clean versions run: cut {a.slug}")
    if failed: sys.exit(1)


DEEP = ["--with", "deepfilternet==0.5.6"]  # the noise cleaner, for soft and deep
PLAIN = ["--no-project", "--python", "3.11", "--with", "numpy==1.26.4", "--with", "scipy==1.17.1", "--with", "pyloudnorm==0.2.0"]


LOOK = "a 1990s American superhero comic book panel: bold black ink outlines, cross-hatching, saturated flat colours with halftone dots, slightly aged newsprint"
LETTERING = "one white comic speech balloon with black hand-lettered capitals and a tail"


def lettered(b): return (b.get("art") or {}).get("lettering", LETTERING) != "none"


def people(b, i):
    """Who the artist should know about in this clip: [(description, [frames, or crops of frames])]"""
    return [p for p in b.get("people", []) if not p.get("clips") or i["id"] in p["clips"]]


def extra_frames(b, i, w):
    """More looks at the same people, since one frame may show only the back of a head."""
    from PIL import Image, ImageDraw
    d = b["_dir"]; k = i.get("pick", N // 2); out = []; notes = ""
    for p in people(b, i):
        mine = []
        for r in p.get("frames", []):  # "clip-id_7" or "clip-id_7@left,top,right,bottom"
            n, _, c = r.partition("@"); f = d / f"frames/{n}.jpg"
            if not f.exists(): die(f"people: no frame {n}")
            im = Image.open(f).convert("RGB")
            if c: q = [float(x) for x in c.split(",")]; im = im.crop((int(q[0] * im.width), int(q[1] * im.height), int(q[2] * im.width), int(q[3] * im.height))); im = im.resize((im.width * 2, im.height * 2), Image.LANCZOS)
            out.append(w / f"person{len(out) + 1}.jpg"); im.save(out[-1], quality=92); mine.append(out[-1].name)
        notes += f"If this person is in scene.jpg, get them right: {p['look']}." + (f" See {', '.join(mine)}." if mine else "") + "\n"
    said = i.get("who") or {}
    if said.get("at"):  # tapped on the "Who said it?" page
        im = Image.open(d / f"frames/{i['id']}_{said['frame']}.jpg").convert("RGB"); x, y = said["at"][0] * im.width, said["at"][1] * im.height; r = im.height * .13
        ImageDraw.Draw(im).ellipse((x - r, y - r, x + r, y + r), outline="#ff2d3a", width=max(4, im.height // 90)); ImageDraw.Draw(im).ellipse((x - 5, y - 5, x + 5, y + 5), fill="#ff2d3a", outline="white"); out.append(w / "speaker.jpg"); im.save(out[-1], quality=92)
        notes += "speaker.jpg is the same scene with a red circle around the person who is speaking. If the circle touches several people, it is the one under the red dot in its middle. Find that same person in scene.jpg. Never draw the circle or the dot.\n"
    for j in [x for x in (0, N - 1) if abs(x - k) > 1]:
        f = d / f"frames/{i['id']}_{j}.jpg"
        if f.exists(): out.append(w / f"moment{j}.jpg"); shutil.copy(f, out[-1])
    if any(x.name.startswith("moment") for x in out): notes = "The moment*.jpg pictures are the same scene just before and after. Use them only to see what people look like when scene.jpg hides or blurs them. Follow scene.jpg for the poses and layout.\n" + notes
    return out, notes


def belongs(i):
    w = i.get("who") or {}
    if w.get("off"): return "The speaker is out of the picture, so put it in an empty top corner with no tail or pointer. It points at nobody, and nobody in the picture is shown speaking."
    return "It clearly belongs to " + ("the person circled in speaker.jpg." if w.get("at") else f"{i.get('speaker') or 'the person speaking, ' + i['character']}.")


def prompt(b, i, style, note="", who=""):
    art = b.get("art") or {}
    s = f"""scene.jpg is a movie still. Redraw it as {art.get('look') or LOOK}. Keep its composition, the same people with recognisable faces, hair, expressions, skin tone, poses and clothing, and the same setting. Copy each person's skin tone, hair colour and texture, glasses, age and build from the pictures, one person at a time. Never guess them, and never make one person match the people nearby. Keep what makes each face different: nose, jaw, wrinkles, hairline, weight. Do not make anyone younger, slimmer or cuter. Anyone seen from behind or turned away stays that way: do not turn them round or invent a face, jewellery or hairstyle. Draw small blurred people in the background simply. Do not add people, objects or weapons. If the still has subtitles printed on it, leave them out.
"""
    s += who
    if style: s += f"style{style.suffix} is only a style reference: do not copy its characters, logos or text.\n"
    s += "Keep every face easy to see at phone size. Landscape 3:2, artwork filling the whole frame edge to edge, no border.\n"
    if lettered(b): s += f"""Add exactly {art.get('lettering') or LETTERING}. It is large and easy to read on a phone, covers no face, and sits fully inside the frame with a clear margin. {belongs(i)} It says exactly: "{i.get('balloon') or i['phrase']}"
No other text"""
    else: s += "No text"
    return s + f", captions, logos or sound effects. {note}".rstrip()


# Each engine takes a folder with scene.jpg (and maybe style.*) and leaves result.png there
def by_cli(tool, w, text, pics):
    text = "Generate one image with your built-in image generation tool, using the images in the current directory: " + ", ".join(p.name for p in pics) + ". Save it as result.png in the current directory. Do nothing else.\n" + text
    if tool == "codex": cmd = ["codex", "exec", "--skip-git-repo-check", "-s", "workspace-write", "-C", str(w), *(x for p in pics for x in ("-i", str(p))), "--", text]
    else: cmd = ["agy", "-p", text, "--add-dir", str(w), "--mode", "accept-edits", "--print-timeout", "540s"]
    t0 = time.time(); r = subprocess.run(cmd, cwd=w, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=560)
    if tool == "agy" and not (w / "result.png").exists():  # it can exit before copying; safe only because agy draws one at a time
        new = [p for p in Path("~/.gemini/antigravity-cli/brain").expanduser().rglob("*") if p.suffix in (".png", ".jpg", ".webp") and p.stat().st_mtime > t0]
        if new: shutil.copy(max(new, key=lambda p: p.stat().st_mtime), w / "result.png")
    return (r.stdout + r.stderr)[-300:]


def openrouter_key(): c = conf().get("openrouter") or {}; return secret(c.get("key", "env:OPENROUTER_API_KEY"))


def by_openrouter(w, text, pics):
    c = conf().get("openrouter") or {}
    body = {"model": c.get("model", "openai/gpt-5.4-image-2"), "modalities": ["image", "text"], "messages": [{"role": "user", "content": [{"type": "text", "text": text}, *({"type": "image_url", "image_url": {"url": uri(p.read_bytes(), "image/png" if p.suffix == ".png" else "image/jpeg")}} for p in pics)]}]}
    q = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", json.dumps(body).encode(), {"Authorization": "Bearer " + openrouter_key(), "Content-Type": "application/json"})
    try: d = json.loads(urllib.request.urlopen(q, timeout=550).read())
    except urllib.error.HTTPError as e: return e.read().decode(errors="replace")[:300]
    im = (d.get("choices") or [{}])[0].get("message", {}).get("images")
    if im: (w / "result.png").write_bytes(base64.b64decode(im[0]["image_url"]["url"].split(",", 1)[1]))
    u = d.get("usage", {}); return f"cost ${(u.get('cost') or 0) + ((u.get('cost_details') or {}).get('upstream_inference_cost') or 0):.3f}"


def engines():
    """What can draw on this computer, best first. The CLIs use a plan you already pay for; OpenRouter bills each picture."""
    out = [t for t in ("codex", "agy") if shutil.which(t)]
    if "codex" in out:
        r = subprocess.run(["codex", "login", "status"], stdin=subprocess.DEVNULL, capture_output=True, text=True)
        if "logged in" not in (r.stdout + r.stderr).lower() or "not logged in" in (r.stdout + r.stderr).lower(): out.remove("codex")
    try: openrouter_key(); out.append("openrouter")
    except (SystemExit, OSError): pass
    return out


def engine(a, n):
    eng = a.engine or conf().get("engine") or next((e for e in engines() if e != "openrouter"), None)
    if not eng: die("no free image tool found (codex or agy). Use --engine openrouter, which bills per picture, or leave the movie stills.")
    if eng == "openrouter" and not a.paid: die(f"OpenRouter charges for each picture: {n} to draw. Ask first, then add --paid.")
    return eng


def kit(b, i, style, w, note=""):
    """Everything the artist gets: the pictures, copied into w, and the words."""
    shutil.copy(still(b, i), w / "scene.jpg"); pics = [w / "scene.jpg"]
    if style: pics.append(w / f"style{style.suffix}"); shutil.copy(style, pics[1])
    more, who = extra_frames(b, i, w); return pics + more, prompt(b, i, style, note, who)


ORDINALS = "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split()


def by_position(text, names):
    """Some image tools refuse file names in a prompt: call each picture by its place in the list instead."""
    at = {n: (ORDINALS[k] if k < len(ORDINALS) else f"number {k + 1}") for k, n in enumerate(names)}
    start = r"(^|[.!?]\s+|\n)"  # a capital there
    if m := [at[n] for n in names if n.startswith("moment")]:  # "the moment*.jpg pictures"
        text = text.replace("The moment*.jpg pictures are", f"The {' and '.join(m)} image{'s are' if len(m) > 1 else ' is'}")
    for n in names:  # whole names only, so one name is never found inside another
        text = re.sub(rf"(?<![\w-]){re.escape(n)}(?!\w)", f"the {at[n]} image", text)
    return re.sub(start + "the (?=(?:" + "|".join(at.values()) + ") image)", lambda x: x[1] + "The ", text) if at else text


def make_kits(b, jobs, note=""):
    """For an agent that draws with its own image tool: one folder per picture, with prompt.txt and the pictures to attach."""
    for name, bb, i, style in jobs:
        w = b["_dir"] / "kits" / name; shutil.rmtree(w, ignore_errors=True); w.mkdir(parents=True)
        pics, text = kit(bb, i, style, w, note); write(w / "prompt.txt", by_position(text, [p.name for p in pics])); print(f"{w}: prompt.txt + " + ", ".join(f"{k} {p.name}" for k, p in enumerate(pics, 1)))


def keep(b, i):
    """Note which still a drawing came from. Without this the board ignores the drawing."""
    write(b["_dir"] / f"comics/{i['id']}.json", json.dumps({"pick": i.get("pick", N // 2)} | ({"crop": i["reframe"]["crop"]} if reframed(b, i) else {}) | ({"who": i["who"]} if i.get("who") else {})))


def take(pairs, where):
    """Save pictures drawn elsewhere: NAME=/path/picture"""
    from PIL import Image
    done = []
    for x in pairs:
        n, _, f = x.partition("="); f = Path(f).expanduser()
        if not f.is_file(): die(f"use NAME=/path/picture.png, and the picture must exist: {x}")
        out = where(n); out.parent.mkdir(exist_ok=True); Image.open(f).convert("RGB").save(out); done.append(n); print("saved", out)
    return done


def draw(b, i, style, eng, out, note=""):
    t = time.time()
    with tempfile.TemporaryDirectory() as w:
        w = Path(w); pics, text = kit(b, i, style, w, note)
        try: log = by_openrouter(w, text, pics) if eng == "openrouter" else by_cli(eng, w, text, pics)
        except Exception as e: return f"FAILED {type(e).__name__}"
        if not (w / "result.png").exists(): return "FAILED " + log
        shutil.copy(w / "result.png", out)
    return f"ok {time.time() - t:.0f}s" + (" " + log if eng == "openrouter" else "")


def cmd_looks(a):
    """Draw one scene in each suggested look, side by side, so the user can choose by eye."""
    b = load(a.slug); d = b["_dir"]; L = b.get("looks") or die('add "looks": [{"name", "look", "lettering"}, ...] to board.json first'); i = chosen(b, [a.clip])[0]
    if a.use:
        k = next((x for x in L if x["name"].lower() == a.use.lower()), None) or die("looks: " + ", ".join(x["name"] for x in L))
        b["art"] = {x: k[x] for x in ("name", "look", "lettering") if k.get(x)}; save(b); print("using", k["name"]); return
    if a.dry_run: return print(*(f"--- {x['name']}\n{prompt(b | {'art': x}, i, None)}" for x in L), sep="\n")
    if a.kit: return make_kits(b, [(f"look-{n}", b | {"art": x}, i, None) for n, x in enumerate(L)])
    (d / "looks").mkdir(exist_ok=True); f = lambda n: d / f"looks/{n}.png"
    if a.take:
        if bad := [x for x in a.take if x.partition("=")[0] not in map(str, range(len(L)))]: die("looks are numbered from 0: " + ", ".join(bad))
        take(a.take, f)
    else: eng = engine(a, len(L))
    with ThreadPoolExecutor(1 if a.take or eng == "agy" else 3) as p:
        for x, r in [] if a.take else zip(L, p.map(lambda n: draw(b | {"art": L[n]}, i, None, eng, f(n)), range(len(L)))): print(x["name"], r, flush=True)
    sheet([("", [(x["name"], f(n)) for n, x in enumerate(L) if f(n).exists()])], d / "sheets/looks.jpg", 560)


def cmd_comics(a):
    b = load(a.slug); d = b["_dir"]; (d / "comics").mkdir(exist_ok=True); style = next(iter(d.glob("style.*")), None)
    if a.take:
        by = {i["id"]: i for i in items(b)}
        if bad := [x for x in a.take if x.partition("=")[0] not in by]: die("no such clip: " + ", ".join(bad))
        todo = [by[n] for n in take(a.take, lambda n: d / f"comics/{n}.png")]
        for i in todo: keep(b, i)
        return comic_sheets(b, todo)
    todo = [i for i in chosen(b, a.ids) if a.redo or not drawn(b, i)]
    if a.redo and not a.ids: die("--redo needs the ids to redo")
    if a.dry_run:
        for i in todo: print(f"--- {i['id']}\n{prompt(b, i, style, a.note)}")
        print(len(todo), "to draw"); return
    if a.kit: return make_kits(b, [(i["id"], b, i, style) for i in todo], a.note)
    eng = engine(a, len(todo))
    print(f"{len(todo)} to draw with {eng}", flush=True)
    def go(i):
        r = draw(b, i, style, eng, d / f"comics/{i['id']}.png", a.note)
        if r.startswith("ok"): keep(b, i)
        return i, r
    with ThreadPoolExecutor(1 if eng == "agy" else a.jobs) as p:
        for i, r in p.map(go, todo): print(i["id"], r, flush=True)
    comic_sheets(b, todo)


def comic_sheets(b, todo):
    d = b["_dir"]
    have = [i for i in todo if drawn(b, i)]
    for k in range(0, len(have), 12):
        g = have[k:k + 12]; sheet([("", [(i["id"], d / f"comics/{i['id']}.png") for i in g[y:y + 3]]) for y in range(0, len(g), 3)], d / f"sheets/comics-{k // 12 + 1}.jpg", 560)


# ---------- the page ----------
def picture(p, width, crop=None, quality=78):
    from PIL import Image
    im = Image.open(p).convert("RGB")
    if crop: im = im.crop(tuple(int(v * s) for v, s in zip(crop, im.size * 2)))
    im.thumbnail((width, width)); o = io.BytesIO(); im.save(o, "WEBP", quality=quality, method=4); return o.getvalue()


def uri(b, t): return f"data:{t};base64," + base64.b64encode(b).decode()


def header_picture(b):
    """The picture behind the title, or None."""
    h = b.get("header")
    if not h: return None
    i = next((x for x in items(b) if x["id"] == h.get("clip")), None)
    p = b["_dir"] / h["file"] if h.get("file") else i and (drawn(b, i) or b["_dir"] / f"frames/{i['id']}_{i['pick']}.jpg")
    if not p or not p.exists(): die("header: no such clip or file")
    return p


def about(b):
    """One sentence for link previews."""
    if b.get("description"): return b["description"]
    q = [x["items"][0]["phrase"].strip() for x in b["buttons"]]; short = [x for x in q if len(x) <= 45][:2] or q[:1]; more = len(items(b)) - len(short)
    return f"Tap a picture to hear it: {' '.join(f'“{x}”' for x in short)}" + (f" Plus {more} more from {b['title']}." if more > 0 else "")


def share_picture(b):
    """1200x630 picture for link previews: the header picture with the title on it, or the board's own share_image."""
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    d = b["_dir"]; own = b.get("share_image"); first = items(b)[0]
    p = d / own if own else header_picture(b) or drawn(b, first) or still(b, first)
    if not p.exists(): die(f"share picture: no such file {p.name}")
    im = Image.open(p).convert("RGB"); h = b.get("header") or {}
    if not own and h.get("crop"): im = im.crop(tuple(int(v * s) for v, s in zip(h["crop"], im.size * 2)))
    im = ImageOps.fit(im, (1200, 630), Image.LANCZOS, centering=(.5, .5 if own else .3))
    if not own:
        css = (d / "theme.css").read_text() if (d / "theme.css").exists() else ""
        color = lambda n, other: (re.search(rf"--{n}:\s*(#[0-9a-fA-F]{{6}})\b", css) or [0, other])[1]
        shade = Image.new("L", (1, 630)); shade.putdata([int(225 * max(0, (y - 230) / 400) ** .8) for y in range(630)])
        im.paste(Image.new("RGB", im.size, color("ink", "#14121a")), (0, 0), shade.resize(im.size))
        def font(size):
            for n in ("Rockwell.ttc", "Arial Black.ttf", "/System/Library/Fonts/Supplemental/Arial Black.ttf", "ariblk.ttf", "DejaVuSans-Bold.ttf"):
                try: return ImageFont.truetype(n, size)
                except OSError: pass
            return ImageFont.load_default(size)
        g = ImageDraw.Draw(im); L = [x.upper() for x in b.get("title_lines") or [b["title"]]]; size = 120
        while size > 36 and (max(g.textlength(x, font(size)) for x in L) > 900 or len(L) * size * 1.05 > 330): size -= 6
        y = 590 - len(L) * size * 1.05
        for x in L: g.text((48, y), x, font=font(size), fill=color("accent", "#ffd02e"), stroke_width=max(3, size // 14), stroke_fill=color("ink", "#14121a")); y += size * 1.05
        # A speaker, not a play triangle: this is something to hear, not a video. Drawn four times too big, then shrunk, for smooth edges
        k = Image.new("RGBA", (560, 560)); q = ImageDraw.Draw(k)
        q.ellipse((0, 0, 559, 559), fill=color("main", "#c8202c"), outline="white", width=28)
        q.polygon([(130, 232), (196, 232), (290, 150), (290, 410), (196, 328), (130, 328)], fill="white")
        for r in (76, 146): q.arc((300 - r, 280 - r, 300 + r, 280 + r), -48, 48, fill="white", width=30)
        k = k.resize((140, 140), Image.LANCZOS); im.paste(k, (1020, 450), k)
    out = d / "share.jpg"; im.save(out, "JPEG", quality=86); return out


def meta(b, url):
    """Title, description and picture for Facebook, iMessage, Slack, X and so on. The picture needs a web address: previews cannot read one stored inside the page."""
    t, a = f"{b['title']} soundboard", about(b); m = [("name", "description", a), ("property", "og:type", "website"), ("property", "og:title", t), ("property", "og:description", a), ("name", "twitter:title", t), ("name", "twitter:description", a)]
    if url and url.startswith("http"): m.append(("property", "og:url", url))
    if url and url.startswith("http") and url.endswith(".html"):
        import hashlib
        v = hashlib.sha1((b["_dir"] / "share.jpg").read_bytes()).hexdigest()[:8]; pic = f"{url[:-5]}.jpg?v={v}"
        m += [("property", "og:image", pic), ("property", "og:image:type", "image/jpeg"), ("property", "og:image:width", "1200"), ("property", "og:image:height", "630"), ("property", "og:image:alt", t), ("name", "twitter:card", "summary_large_image"), ("name", "twitter:image", pic)]
    return "\n".join(f'<meta {k}="{n}" content="{html.escape(v)}">' for k, n, v in m)


TIP = '<a id="tip" href="https://ko-fi.com/andsmi" target="_blank" rel="noopener" title="Buy the maker of this soundboard tool a coffee" aria-label="Buy the maker of this soundboard tool a coffee (opens Ko-fi)"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 9h13v6a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5zM17 10h1.500a2.500 2.500 0 0 1 0 5H17M8 3v2.500M12.500 3v2.500"/></svg></a>'


def tip(b):
    """Coffee cup for the tool's maker: only on public domain or home video boards, and never once the user has said no."""
    return TIP if b.get("rights") in ("public-domain", "own") and b.get("tip_jar", True) else ""


REPO = "https://github.com/andsmi/soundboard-maker"
KINDS = {"own": "one of my own family or home videos", "public-domain": "a public domain film or recording", "licensed": "a video I have permission to use"}


def make_prompt(b):
    """What a visitor pastes into their own AI tool. No title, names or link from this board: it may be a family's."""
    art = b.get("art") or {}; kind = KINDS.get(b.get("rights"), "a video I have the right to use")
    look = f'drawn pictures in the "{art["name"]}" style ({art.get("look", LOOK)})' if art.get("name") else f"drawn pictures in this style: {art['look']}" if art.get("look") else "real stills from the video, not drawings"
    return f"""Help me make my own tap-to-play soundboard, a web page where you tap a picture to hear a line from a video.

Use the free soundboard-maker skill: {REPO}
Read its README, install the skill for the tool you are running in, then follow its SKILL.md. It needs to run commands and read my video file. If you work on my computer, ask me where the video is. If you run in the cloud, ask me to upload the video here. If you cannot run commands or cannot take a video, say so, tell me which tool to use instead and give me the steps.

The soundboard I just saw used:
- Video: {kind}
- Pictures: {look}

Before you start, ask me:
1. Which video to use, and whether I have the right to use it. Family videos, public domain films and historic speeches all work well.
2. Which picture style I want. Suggest the one above, plus others that suit my video, such as a watercolor sketchbook, a vintage magazine cover, a comic book, a newspaper cartoon, or the real pictures cleaned up.
3. Whether to reframe the pictures closer on the person speaking.

Then suggest the best lines, let me choose, and ask me who said what if you are not sure."""


def make_own(b):
    """The "Make my own" button and its panel. Off with "make_own": false."""
    if not b.get("make_own", True): return ""
    t = make_prompt(b); q = urllib.parse.quote(t, safe="")
    return f'''<button id="own" type="button">Make my own</button>
<dialog id="how" aria-labelledby="howt"><button id="shut" type="button" aria-label="Close">×</button>
<h2 id="howt" tabindex="-1" autofocus>Make your own</h2>
<p>Got a home movie or an old film? Paste these instructions into your AI tool and it will walk you through making one of these. It's free.</p>
<button id="copy" type="button">Copy instructions</button>
<p class="go"><a href="https://claude.ai/new?q={q}" target="_blank" rel="noopener" data-copy>Open in Claude</a><a href="https://chatgpt.com/?q={q}" target="_blank" rel="noopener" data-copy>Open in ChatGPT</a></p>
<p id="did" role="status">Works best on a computer, in Claude Code, Codex or Cursor.</p>
<details><summary>Read the instructions</summary><div id="ask">{html.escape(t)}</div></details>
<p class="more"><a href="{REPO}" target="_blank" rel="noopener">How it works, on GitHub</a></p></dialog>'''


def made_with(b):
    """The line at the bottom of every board. Off with "made_with": false."""
    return f'<p id="made"><a href="{REPO}" target="_blank" rel="noopener">Made with Soundboard Skill<br><b>{REPO.removeprefix("https://")}</b></a></p>' if b.get("made_with", True) else ""


STATS = "https://andsmi.goatcounter.com"
STYLES = {"watercolour": "Watercolor", "comic": "Comic book", "animat": "Animated movie", "magazine": "Magazine cover", "newspaper": "Newspaper cartoon", "editorial": "Newspaper cartoon", "caricature": "Caricature", "woodcut": "Woodcut", "poster": "Movie poster", "watercolor": "Watercolor", "pencil": "Pencil drawing", "noir": "Film noir"}
FILMS = {"own": "home video", "public-domain": "public domain", "licensed": "licensed video"}


def counted(b):
    """Published boards count views in the open, unless the maker said no: for all boards (sb set-count no) or this one ("count": false)."""
    return b.get("rights") in FILMS and bool(b.get("count", conf().get("count_views", True)))  # other boards are private


def count_summary(b):
    """Built from fixed words, so it can never carry a title, a name or a quote."""
    art = b.get("art") or {}; name = art.get("name", "").lower()
    style = next((v for k, v in STYLES.items() if k in name), "Other drawing") if art else "Real pictures"
    return f"{style}, {FILMS.get(b.get('rights'), 'other video')}, {len(b['buttons'])} buttons"


def open_count(b):
    """Whether the public stats may show this board's title and full address. Home videos and licensed ones: only if the user says so."""
    return bool(b.get("count_details", b.get("rights") == "public-domain"))


def counter(b):
    if not counted(b): return ""
    if not b.get("count_id"): b["count_id"] = secrets.token_hex(3); save(b)  # random, so two boards on one site stay apart
    v = json.dumps({"to": STATS + "/count", "id": b["count_id"], "t": f"{b['title']} ({count_summary(b)})" if open_count(b) else count_summary(b), "full": open_count(b)}).replace("</", "<\\/")
    return f'''<p id="counted"><a href="{STATS}" target="_blank" rel="noopener">Views are counted publicly</a></p>
<script>(c=>{{const h=location.hostname,n=navigator;
// Not from files, home networks, robots, or people who ask not to be tracked
if(location.protocol!=='https:'||!h.includes('.')||/^[\\d.]+$|:|\\.(local|lan|internal|home|test|localhost|ts\\.net)$/.test(h)||n.webdriver||n.globalPrivacyControl||n.doNotTrack==='1')return;
const i=new Image();i.referrerPolicy='no-referrer';i.src=c.to+'?'+new URLSearchParams({{p:'/'+h+(c.full?location.pathname:'/'+c.id),t:c.t,rnd:Math.random().toString(36).slice(2)}})}})({v})</script>'''


def originals(b):
    """Whether the one-file page also carries the video's own stills, with a button to see them. Home videos: only if the user says so."""
    return bool(b.get("originals", b.get("rights") == "public-domain")) and any(drawn(b, i) for i in items(b))


def sound(p):
    """A clip at half the size, for the one-file page. One voice needs no more than 64 kbit/s."""
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(p), "-map", "0:a", "-map_metadata", "-1", "-ac", "1", "-b:a", "64k", "-f", "mp3", "-"], check=True, stdout=subprocess.PIPE).stdout


def page(b, packed, url=None):
    d = b["_dir"]; s = (ASSETS / "template.html").read_text(); h = b.get("header"); head = ""
    if h:
        p = header_picture(b)
        head = f'<img src="{uri(picture(p, 1000, h.get("crop")), "image/webp")}" alt="">'
    own = lambda n: (d / n).read_text() if (d / n).exists() else ""
    data = []
    for x in b["buttons"] if packed else []:
        y = {"title": x.get("title"), "items": []}; data.append(y)
        for i in x["items"]:
            art = drawn(b, i); c = d / f"clips/{i['id']}.mp3"
            if not c.exists(): die(f"{i['id']} has no sound yet: run cut")
            y["items"].append({k: i.get(k) for k in ("id", "phrase", "character", "description", "focus")} | dict(drawn=bool(art) and lettered(b), art=uri(picture(art or still(b, i), 640), "image/webp"), file=uri(sound(c), "audio/mpeg")) | (dict(photo=uri(picture(still(b, i), 640, quality=60), "image/webp")) if art and originals(b) else {}))
    lines = b.get("title_lines") or [b["title"]]
    for k, v in {"{{TITLE}}": html.escape(b["title"]), "<!--{{META}}-->": meta(b, url) if packed else "", "<!--{{TIP}}-->": tip(b), "<!--{{OWN}}-->": make_own(b), "<!--{{MADE}}-->": made_with(b), "<!--{{COUNT}}-->": counter(b) if packed else "", "{{H1}}": " ".join(f"<span>{html.escape(x)}</span>" for x in lines), "/*{{THEME}}*/": own("theme.css"), "<!--{{HEADER}}-->": head,
                 "<!--{{BACKDROP}}-->": own("backdrop.html"), "{{EDIT}}": "hidden" if packed and not originals(b) else "", "{{DATA}}": json.dumps(data, ensure_ascii=False).replace("</", "<\\/") if packed else ""}.items(): s = s.replace(k, v)
    if packed: s = re.sub(r"<script>if\(location\.protocol!==.*?</script>\n?", "", s, count=1)  # one file needs no folder address, and hosts that hide ".html" would redirect forever
    return s


def pack(b, url=None):
    if not b["buttons"]: die("this board has no buttons yet")
    if any(i.get("drop") for i in items(b)): die("the user turned these down, so take them out of board.json first: " + ", ".join(i["id"] for i in items(b) if i.get("drop")))
    out = b["_dir"] / f"{b['_dir'].name}.html"; share_picture(b); write(out, page(b, True, url)); print(f"{out}  {out.stat().st_size / 1e6:.1f} MB, {len(b['buttons'])} buttons, {len(items(b))} sounds")
    sends = f'its full web address and "{b["title"]} ({count_summary(b)})"' if open_count(b) else f"the website's name, a random board number and \"{count_summary(b)}\""
    print(f"view counting: on, wherever this file is put on the web. It sends {sends} to the public page {STATS}. To turn it off: set-count no" if counted(b) else "view counting: off"); return out


def cmd_pack(a): pack(load(a.slug))


def answer(i, q):
    """One answer from the "Who said it?" page: who (a tapped spot, or off camera), character, phrase, drop."""
    if "who" in q:
        w = q["who"]
        if w is None: i.pop("who", None)
        elif w.get("off") is True: i["who"] = {"off": True}
        else:
            k, (x, y) = w["frame"], w["at"]
            if type(k) is not int or not 0 <= k < len(i["frames"]) or not (0 <= float(x) <= 1 and 0 <= float(y) <= 1): raise ValueError
            i["who"] = {"frame": k, "at": [float(x), float(y)]}
    for f in ("character", "phrase"):
        if f in q:
            v = " ".join(str(q[f]).split())[:300]
            if not v: raise ValueError
            if f == "phrase" and v != i["phrase"]: i.pop("balloon", None)
            i[f] = v
    if "drop" in q:
        i.pop("drop", None)
        if q["drop"] is True: i["drop"] = True


def who_page(b, data=None):
    text = json.dumps(data, ensure_ascii=False).replace("</", "<\\/") if data else ""
    return (ASSETS / "who.html").read_text().replace("{{TITLE}}", html.escape(b["title"])).replace("{{DATA}}", text)


def cmd_who(a):
    """The "Who said it?" page as one file, for when nobody can open `serve`. The answers come back as pasted text."""
    b = load(a.slug); d = b["_dir"]
    if a.answers:
        t = sys.stdin.read() if a.answers == "-" else Path(a.answers).expanduser().read_text()
        try: q = json.loads(t[t.index("{"):t.rindex("}") + 1]); board, L = q["board"], q["answers"]
        except (ValueError, KeyError, TypeError): die("that is not a whole answer. Ask the user to press Copy again and paste all of it")
        if board != a.slug: die(f"those answers are for the board {board!r}, not {a.slug!r}")
        for x in L:
            try: i = next(i for i in items(b) if i["id"] == x["id"]); answer(i, {"who": None, "drop": False} | x)
            except (KeyError, ValueError, TypeError, AttributeError, StopIteration): die(f"cannot read the answer for {x.get('id') if isinstance(x, dict) else x!r}. Nothing was saved")
        save(b); L = items(b)
        print(f"saved. {sum(bool(i.get('who') or i.get('drop')) for i in L)} of {len(L)} answered. Not wanted: {', '.join(i['id'] for i in L if i.get('drop')) or 'none'}. No name: {', '.join(i['id'] for i in L if i.get('character') in (None, '', '?')) or 'none'}"); return
    L = []
    for i in items(b):
        c = d / f"clips/{i['id']}.mp3"; pics = [d / f"frames/{i['id']}_{k}.jpg" for k in range(len(i.get("frames") or []))]
        if not c.exists() or not pics or not all(p.exists() for p in pics): die(f"{i['id']} needs its sound and pictures first: run cut and frames")
        L.append({k: i.get(k) for k in ("id", "phrase", "character", "frames", "pick", "who", "drop")} | dict(file=uri(c.read_bytes(), "audio/mpeg"), pics=[uri(picture(p, 640), "image/webp") for p in pics]))
    out = d / f"{a.slug}-who.html"; write(out, who_page(b, dict(slug=a.slug, items=L)))
    print(f"{out}  {out.stat().st_size / 1e6:.1f} MB\nSend the user this file. They open it in a browser, press Copy and paste the text back. Then: who {a.slug} --answers FILE (or - to read it from standard input)")


def cmd_serve(a):
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
    d = load(a.slug)["_dir"]; lock = threading.Lock(); small = {}; shrink = threading.Semaphore(3)
    class H(SimpleHTTPRequestHandler):
        def __init__(self, *x, **k): super().__init__(*x, directory=str(d), **k)
        def log_message(self, *x): pass
        def parse_request(self):  # a hostile site can point its own name at 127.0.0.1 and read the board, so only answer to known names
            if not super().parse_request(): return False
            h = re.sub(r":\d+$", "", self.headers.get("Host") or "").lower()
            if h in ("127.0.0.1", "localhost", *(x.lower() for x in a.host)) or h.endswith(".ts.net"): return True
            self.send_error(403, "Unknown host name. If this is your own tunnel, restart serve with --host NAME"); return False
        def end_headers(self): self.send_header("Cache-Control", "no-cache"); super().end_headers()
        def out(self, body, t): self.send_response(200); self.send_header("Content-Type", t); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        def drawing(self, f):  # drawings are about 3 MB each, so send a small copy. Originals stay on disk
            try: t = f.stat().st_mtime_ns
            except OSError: return self.send_error(404)
            tag = f'"{t}"'
            if self.headers.get("If-None-Match") == tag: self.send_response(304); self.send_header("ETag", tag); return self.end_headers()
            with shrink:
                if small.get(f, (0,))[0] != t: small[f] = (t, picture(f, 1000))
            body = small[f][1]; self.send_response(200); self.send_header("Content-Type", "image/webp"); self.send_header("Content-Length", str(len(body))); self.send_header("ETag", tag); self.end_headers(); self.wfile.write(body)
        def do_GET(self):
            p = urllib.parse.urlparse(self.path).path
            if p == "/": return self.out(page(load(a.slug), False).encode(), "text/html; charset=utf-8")
            if p == "/who": return self.out(who_page(load(a.slug)).encode(), "text/html; charset=utf-8")
            if p == "/data.json":
                b = load(a.slug); L = []
                for x in b["buttons"]:
                    L.append({"title": x.get("title"), "items": [{k: i.get(k) for k in ("id", "phrase", "character", "description", "frames", "pick", "focus", "who", "drop")} | dict(file=f"clips/{i['id']}.mp3", comic=f"comics/{i['id']}.png" if drawn(b, i) else None, comicFrame=i.get("pick"), reframe=bool(reframed(b, i)), plain=not lettered(b)) for i in x["items"]]})
                return self.out(json.dumps(L).encode(), "application/json")
            if re.fullmatch(r"/comics/[a-z0-9_-]+\.png", p): return self.drawing(d / p[1:])
            if re.fullmatch(r"/(clips|comics|frames|reframes)/[a-z0-9_-]+\.(mp3|png|jpg)", p): return super().do_GET()
            self.send_error(404)
        def do_HEAD(self): self.send_error(405)
        def do_POST(self):  # insisting on JSON makes other sites' browsers ask first, which fails here
            if self.path not in ("/pick", "/who") or self.headers.get("Content-Type") != "application/json": return self.send_error(400)
            try:
                q = json.loads(self.rfile.read(min(int(self.headers["Content-Length"]), 4000)))
                with lock:
                    b = load(a.slug); i = next(i for i in items(b) if i["id"] == q["id"])
                    if self.path == "/who": answer(i, q)
                    elif type(q["pick"]) is not int or not 0 <= q["pick"] < len(i["frames"]): raise ValueError
                    else: i["pick"] = q["pick"]
                    save(b)
            except (KeyError, ValueError, TypeError, AttributeError, StopIteration): return self.send_error(400)
            self.send_response(204); self.end_headers()
    ThreadingHTTPServer.request_queue_size = 128  # the default of 5 drops pictures when a phone asks for many at once
    print(f"http://127.0.0.1:{a.port}/", flush=True); ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()


def cmd_publish(a):
    b = load(a.slug); t = conf()["publish"]
    fill = lambda s, f="{file}": s.replace("{file}", str(f)).replace("{slug}", a.slug); url = fill(t["url"]) if t and t.get("url") else None
    f = pack(b, url); pic = f.parent / "share.jpg"
    if not t: print(f"kept private: {f}\nNo publish place is saved (set-publish adds one). Only publish films you have the rights to."); return
    if t["type"] == "folder": what = f"copy to {t['path']}"
    elif t["type"] == "s3": what = f"upload to s3://{t['bucket']}/{fill(t['key'])}"
    else: what = "run " + fill(shlex.join(t["command"]), f)
    share = bool(url and url.startswith("http") and url.endswith(".html"))
    print(f"publish: {what}\nlink: {url or '(none saved)'}\npreview picture: {url[:-5] + '.jpg, sent the same way' if share else 'none, it needs a web link ending in .html'}")
    if (t["type"] != "folder" or url) and b.get("rights") not in FILMS:
        die('this would go on the web, so say what gives you the right to publish it: set "rights" in board.json to "public-domain", "own" or "licensed". A board from any other film stays private')
    if not a.yes: print("Nothing sent. Only publish films you have the rights to. Add --yes to publish."); return
    if t["type"] == "folder":
        p = Path(t["path"]).expanduser(); p.mkdir(parents=True, exist_ok=True); shutil.copy(f, p / f.name)
        if share: shutil.copy(pic, p / f"{a.slug}.jpg")
    else:
        for x, kind in [(pic, "image/jpeg")] * share + [(f, "text/html; charset=utf-8")]:  # picture first, so the page never points at nothing
            name = lambda v: fill(v, "\0").replace(".html", ".jpg" if x is pic else ".html").replace("\0", str(x))
            cmd = [os.path.expanduser(name(v)) for v in t["command"]] if t["type"] == "command" else ["aws", "s3", "cp", str(x), f"s3://{t['bucket']}/{name(t['key'])}", "--content-type", kind, *(["--endpoint-url", t["endpoint"]] if t.get("endpoint") else []), *(["--profile", t["profile"]] if t.get("profile") else [])]
            r = subprocess.run(cmd, capture_output=True, text=True); print((r.stdout + r.stderr).strip()[-800:])
            if r.returncode: die("the upload failed")
    if url and url.startswith("http"):
        for n in range(5):
            try: ok = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "soundboard-maker"}), timeout=60).read() == f.read_bytes()
            except Exception as e: ok = False; print(e)
            if ok: print("checked: the public copy matches"); return
            time.sleep(4)
        die("uploaded, but the link does not show this version yet (a cache, or the link pattern is wrong)")


THANKS = """That's your second soundboard. The first was curiosity. The second is a hobby.

Hobbies are supposed to cost money. Golfers pay thousands to be miserable outdoors. This one has cost you nothing, which makes it look suspiciously like it's worth nothing.

A tip fixes that. The software stays exactly the same, but you go from someone who downloaded a free thing to a patron of the arts. Pound for pound, it's the cheapest upgrade in show business:

https://ko-fi.com/andsmi

(Entirely optional. You will not be asked again.)"""


def cmd_done(a):
    """Note a finished board. On the second one, and only then, print a thank-you note with a tip link."""
    load(a.slug); k = conf(); L = k.setdefault("finished", [])
    if a.slug in L: return
    L.append(a.slug); save_conf(k)
    if len(L) == 2: print(THANKS)


def cmd_check(a):
    for t, why in (("ffmpeg", "needed"), ("ffprobe", "needed"), ("uv", "needed")): print(f"{'ok ' if shutil.which(t) else 'MISSING'} {t} ({why})")
    for s in conf()["sources"]:
        try: print(f"ok  {s['name']}: {len(list_source(s))} movies")
        except (Exception, SystemExit) as e: print(f"FAILED {s['name']}: {e}")
        if s.get("host") and on(s["host"], ["ffmpeg", "-version"]).returncode: print(f"MISSING ffmpeg on {s['host']} (needed there)")
    cpus, gb = machine()
    print(f"this machine: {round(cpus, 1):g} processors, {round(gb, 1):g} GB memory. " + ("Small: cleaning the sound will be slow, so use cut --quick first" if cpus < 4 else ""))
    print("can draw pictures:", ", ".join(engines()) or "nothing found, boards will use movie stills"); print("publish:", json.dumps(conf()["publish"]))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); S = p.add_subparsers(dest="c", required=True)
    def c(n, f, *args, **k):
        q = S.add_parser(n, **k)
        for x in args: q.add_argument(*x[0], **x[1])
        q.set_defaults(f=f)
    A = lambda *n, **k: (n, k); slug = A("slug"); ids = A("ids", nargs="*", help="only these clips")
    c("config", lambda a: print(CONF, json.dumps(conf(), indent=1), sep="\n")); c("check", cmd_check)
    c("add-folder", lambda a: add_source(dict(name=a.name, type="folder", path=a.path, host=a.host)), A("name"), A("path"), A("--host", help="ssh host that holds the folder"))
    c("add-plex", lambda a: (secret(a.token), add_source(dict(name=a.name, type="plex", url=a.url, token=a.token))), A("name"), A("url"), A("token", help="where the token is: env:NAME, keychain:service/account or file:/path#KEY"))
    c("set-boards", lambda a: save_conf(conf() | {"boards_dir": a.path}), A("path"))
    def setpub(a):
        t = dict(type=a.type, url=a.url)
        if a.type == "folder": t["path"] = a.to[0]
        elif a.type == "s3": t |= dict(bucket=a.to[0], key=a.key, endpoint=a.endpoint, profile=a.profile)
        else: t["command"] = a.to
        save_conf(conf() | {"publish": t})
    c("set-publish", setpub, A("type", choices=["command", "s3", "folder"]), A("to", nargs="+", help="command: the words of the command, with {file} and {slug}; s3: bucket; folder: path"),
      A("--url", help="public link, with {slug}"), A("--key", default="{slug}.html"), A("--endpoint"), A("--profile"))
    def setimg(a):
        k = conf(); k["engine"] = a.engine
        if a.key or a.model: k["openrouter"] = {x: y for x, y in (("key", a.key), ("model", a.model)) if y}
        if a.key: secret(a.key)
        save_conf(k)
    c("set-images", setimg, A("engine", choices=["codex", "agy", "openrouter"]), A("--key", help="where the OpenRouter key is: env:, keychain: or file:"), A("--model"))
    c("set-count", lambda a: save_conf(conf() | {"count_views": a.answer == "yes"}), A("answer", choices=["yes", "no"], help="count views of published boards on the public stats page"))
    c("find", cmd_find, A("title", nargs="+"), A("--source"))
    c("init", cmd_init, slug, A("--pick", type=int, help="number from the last find"), A("--file", help="one video on this computer, with no setup"), A("--title"), A("--lang", default="en"), A("--audio", type=int, help="audio track, counting from 0"))
    c("getsubs", cmd_getsubs, slug, A("--pick", type=int, help="number from the list; without it, only list"), A("--plex-ok", action="store_true", help="the user agreed that Plex adds the subtitle to the film"))
    c("usesubs", cmd_usesubs, slug, A("file", help="your own .srt file"))
    def setsubs(a):
        k = conf()
        if a.key: secret(a.key); k["opensubtitles"] = a.key
        if a.plex: k["plex_subtitles"] = a.plex == "yes"
        save_conf(k)
    c("set-subs", setsubs, A("--key", help="where the free OpenSubtitles API key is: env:, keychain: or file:"), A("--plex", choices=["yes", "no"], help="may Plex add subtitles to films that lack them"))
    c("subs", cmd_subs, slug, A("text", nargs="*"), A("--at", nargs=2, type=float, metavar=("FROM", "TO")))
    c("frames", cmd_frames, slug, ids); c("cut", cmd_cut, slug, ids, A("--quick", action="store_true", help='no cleaning: ready in seconds, for the "Who said it?" page. Run cut again later for the cleaned sound'))
    c("reframe", cmd_reframe, slug, A("clips", nargs="*", help="id=left,top,right,bottom, each 0 to 1; just the id with --use or --undo"), A("--use", action="store_true", help="the user approved these"), A("--undo", action="store_true"), A("--all", action="store_true"))
    c("comics", cmd_comics, slug, ids, A("--dry-run", action="store_true"), A("--kit", action="store_true", help="draw nothing: write a folder per picture (prompt.txt and the pictures to attach) for an agent with its own image tool"), A("--take", nargs="+", metavar="NAME=FILE", help="save pictures that were drawn elsewhere"), A("--redo", action="store_true"), A("--note", default="", help="extra direction for this drawing"), A("--jobs", type=int, default=6), A("--engine", choices=["codex", "agy", "openrouter"]), A("--paid", action="store_true", help="the user agreed to per-picture charges"))
    c("looks", cmd_looks, slug, A("clip", help="the clip to draw in every look"), A("--kit", action="store_true", help="draw nothing: write a folder per picture (prompt.txt and the pictures to attach) for an agent with its own image tool"), A("--take", nargs="+", metavar="NAME=FILE", help="save pictures that were drawn elsewhere"), A("--use", help="choose this look for the whole board"), A("--dry-run", action="store_true"), A("--engine", choices=["codex", "agy", "openrouter"]), A("--paid", action="store_true"))
    c("serve", cmd_serve, slug, A("--port", type=int, default=6540), A("--host", action="append", default=[], help="a tunnel's host name to answer to (localhost and Tailscale names already work)")); c("pack", cmd_pack, slug); c("who", cmd_who, slug, A("--answers", help="a file with the text the user pasted back, or -")); c("done", cmd_done, slug); c("publish", cmd_publish, slug, A("--yes", action="store_true"))
    a = p.parse_args(); a.f(a)


if __name__ == "__main__": main()
