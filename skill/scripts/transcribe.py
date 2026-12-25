#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10,<3.14"
# dependencies = ["faster-whisper==1.2.1", "ctranslate2==4.9.5", "numpy"]
# ///
"""transcribe.py - speech recognition for a board.

  srt SLUG            make subtitles when the movie has none (slow: minutes)
  sync SLUG           check downloaded subtitles against the film's sound, and shift them if they are off
  align SLUG [ids]    tighten each clip's start/end to the spoken words, and save them
  starts SLUG [ids]   find sounds before the first word (a breath, the end of someone else's line) and leave them out
  words SLUG A B      print every word between A and B seconds, with times
  check SLUG [ids]    read the finished clips back and list the ones that do not match
"""
import difflib, json, os, re, subprocess, sys
from pathlib import Path
import numpy as np

C = Path(os.environ.get("SOUNDBOARD_CONFIG", "~/.config/soundboard-maker/config.json")).expanduser()
c = json.loads(C.read_text()) if C.exists() else {}
if len(sys.argv) < 3: sys.exit(__doc__)
mode, slug, rest = sys.argv[1], sys.argv[2], sys.argv[3:]
D = Path(c.get("boards_dir", "~/soundboards")).expanduser() / slug

if not (D / "board.json").exists(): sys.exit(f"no board called {slug} in {D.parent}")
B = json.loads((D / "board.json").read_text()); WAV = str(D / "work/dialogue.wav"); lang = B.get("lang", "en")


def audio(f, a=None, b=None):
    # decoded with ffmpeg and handed over as samples: the library's own decoder can fail on version mismatches
    r = subprocess.run(["ffmpeg", "-v", "error", *(["-ss", str(a), "-t", str(b - a)] if a is not None else []), "-i", f, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True)
    if r.returncode: sys.exit(r.stderr.decode()[-300:])
    return np.frombuffer(r.stdout, np.float32)


from faster_whisper import WhisperModel
M = WhisperModel("small", compute_type="int8", cpu_threads=max(4, (os.cpu_count() or 8) - 4))
norm = lambda s: re.sub(r"[^\w ]", "", s.lower().replace("'", "").replace("-", " ")).split()
def ratio(a, b): return difflib.SequenceMatcher(None, norm(a), norm(b), autojunk=False).ratio()


def heard(a, b):
    a = max(0, a); S = M.transcribe(audio(WAV, a, b), language=lang, word_timestamps=True, condition_on_previous_text=False)[0]
    return [(w.word.strip(), a + w.start, a + w.end) for s in S for w in s.words]


def first_word(i, step=.08, most=1.2):
    """Where the sound may start: as late as possible with the whole phrase still there.
    Word times cannot tell, because the first word is stretched back over any noise in front of it. So cut the
    front off bit by bit and ask how likely the phrase still is. That falls sharply once the first word is hurt."""
    from faster_whisper.audio import pad_or_trim
    from faster_whisper.tokenizer import Tokenizer
    a, b = i["start"], i["end"]; x = audio(WAV, a, b); R = 16000
    cuts = np.arange(0, min(most, (b - a) / 2) + .001, step); tk = Tokenizer(M.hf_tokenizer, M.model.is_multilingual, task="transcribe", language=lang)
    words = tk.encode(" " + i["phrase"]); score = []
    for s in cuts:
        y = np.concatenate([np.zeros(R // 4, np.float32), x[int(s * R):]])
        w = M.find_alignment(tk, [words], M.encode(pad_or_trim(M.feature_extractor(y))), len(y) // 160)[0]
        p = np.log(np.maximum([k["probability"] for k in w if k["word"].strip()], 1e-4)); score.append(p[0] + p[:4].mean() + p.mean())
    score = np.array(score); top = int(score.argmax()); before = said(x)
    for drop in (.8, .3, 0):  # bold first, then more careful
        k = top
        while k + 1 < len(cuts) and score[k + 1] > score[top] - drop: k += 1
        # step back from the last safe cut to the quietest moment just before it
        n = R // 50; lo = max(0, cuts[k] - .2); hi = cuts[k]; f = np.arange(int(lo * R), max(int(lo * R) + 1, int(hi * R)), n // 2)
        q = f[int(np.argmin([np.mean(x[j:j + n] ** 2) for j in f]))]
        if q / R < .06 or intact(i["phrase"], before, said(x[q:])): return round(a + float(q) / R, 2)
    return a


def said(x): return " ".join(s.text for s in M.transcribe(x, language=lang)[0])


def intact(phrase, before, after):
    """Listen again after a cut: the first word must not have gone missing, nor the rest become harder to make out."""
    w = norm(phrase)[0]
    return (w in norm(after)[:4] or w not in norm(before)) and ratio(phrase, after) >= ratio(phrase, before) - .05


its = [i for x in B["buttons"] for i in x["items"]]; pick = [i for i in its if not rest or i["id"] in rest]
if mode == "srt":
    t = lambda s: "%02d:%02d:%02d,%03d" % (s // 3600, s % 3600 // 60, s % 60, s * 1000 % 1000); n = 0
    with open(D / "work/movie.srt.part", "w") as f:
        for s in M.transcribe(audio(WAV), language=lang, vad_filter=True, condition_on_previous_text=False)[0]:
            n += 1; f.write(f"{n}\n{t(s.start)} --> {t(s.end)}\n{s.text.strip()}\n\n")
    os.replace(D / "work/movie.srt.part", D / "work/movie.srt"); print(n, "lines")
elif mode == "sync":
    f = D / "work/movie.srt"; raw = f.read_bytes()
    try: txt = raw.decode("utf-8-sig")
    except UnicodeDecodeError: txt = raw.decode("cp1252", "replace")
    T = r"(\d+):(\d\d):(\d\d)[,.](\d+)"; sec = lambda g: int(g[0]) * 3600 + int(g[1]) * 60 + int(g[2]) + int(g[3]) / 1000
    sub = []
    for m in re.finditer(T + r"\s*-->\s*" + T + r"[^\n]*\n(.*?)(?=\n\s*\n|\Z)", txt.replace("\r", ""), re.S):
        g = m.groups(); a, b, w = sec(g[:4]), sec(g[4:8]), norm(re.sub(r"<[^>]+>|\[[^]]*\]|\([^)]*\)", " ", g[8].replace("\n", " ")))
        sub += [(x, a + (b - a) * k / max(1, len(w))) for k, x in enumerate(w)]
    total = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", WAV], capture_output=True, text=True).stdout)
    G = 4; seen = {}
    for k in range(len(sub) - G + 1): seen.setdefault(tuple(x[0] for x in sub[k:k + G]), []).append(sub[k][1])
    def sample(at):
        W = [(g, a) for w, a, _ in heard(at, min(total, at + 45)) for g in norm(w)]
        # only word runs that occur once in the subtitles can say where we are
        return [(seen[t][0], W[k][1], at) for k in range(len(W) - G + 1) if len(seen.get(t := tuple(x[0] for x in W[k:k + G]), [])) == 1]
    P = [p for at in [total * x for x in (.08, .22, .36, .5, .64, .78, .9)] for p in sample(at)]
    A = np.array([p[:2] for p in P]).reshape(-1, 2); best = (0, 1.0, 0.0, [])
    for i in range(len(A)):
        for q in [None, *range(i + 1, len(A), max(1, len(A) // 100))]:  # a plain shift, or a shift plus a different playing speed
            dx = 0 if q is None else A[q, 0] - A[i, 0]
            if q is not None and abs(dx) < 600: continue
            r = 1.0 if q is None else (A[q, 1] - A[i, 1]) / dx
            if not .94 < r < 1.06: continue
            o = A[i, 1] - r * A[i, 0]; ok = np.abs(r * A[:, 0] + o - A[:, 1]) < 1.2; n = int(ok.sum())
            if n > best[0] + (0 if q is None else 2): best = (n, r, o, [P[k] for k in np.flatnonzero(ok)])
    n, r, o, I = best; places = len({x[2] for x in I}); share = n / max(1, len(P))
    print(f"{n} of {len(P)} matched word runs agree, from {places} places in the film")
    if n < 12 or places < 4 or share < .7: sys.exit("MISMATCH: these subtitles are for another cut or film. Try the next one from getsubs, or transcribe.py srt.")
    x = np.array([p[0] for p in I]); y = np.array([p[1] for p in I])
    if abs(r - 1) > .0005: r, o = np.polyfit(x, y, 1)
    else: r, o = 1.0, float(np.median(y - x))
    worst = max(abs(r * t + o - t) for t in (0, total))
    if worst < .5: print(f"in step (off by {o:+.2f}s at most, left alone)")
    else:
        def shift(m):
            t = max(0, r * sec(m.groups()) + o); ms = round(t * 1000); return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)
        (D / "work/movie-as-downloaded.srt").write_bytes(raw)
        new = "\n".join(re.sub(T, shift, l) if "-->" in l else l for l in txt.replace("\r", "").split("\n")); t = f.with_suffix(".tmp"); t.write_text(new); os.replace(t, f)
        print(f"corrected: speed x{r:.5f}, shift {o:+.2f}s")
elif mode == "words":
    print(" ".join(f"{w}[{a:.2f}-{b:.2f}]" for w, a, b in heard(float(rest[0]), float(rest[1]))))
elif mode == "align":
    for i in pick:
        W = heard(i["start"] - 1.5, i["end"] + 1.5); want = norm(i["phrase"]); got = [(g, k) for k, w in enumerate(W) for g in norm(w[0])]
        m = [x for x in difflib.SequenceMatcher(None, want, [g[0] for g in got], autojunk=False).get_matching_blocks() if x.size]
        hit = sum(x.size for x in m) / max(1, len(want))
        # both ends of the phrase must be recognised, or the clip would lose its first or last word
        if not m or m[0].a > 0 or m[-1].a + m[-1].size < len(want) or hit < .6:
            print(f"BY HAND {i['id']}: kept {i['start']}-{i['end']}. Heard: " + " ".join(f"{w}[{a:.2f}-{b:.2f}]" for w, a, b in W)); continue
        k0, k1 = got[m[0].b][1], got[m[-1].b + m[-1].size - 1][1]
        s, e = W[k0][1] - .12, W[k1][2] + .35
        if k0: s = max(s, min(W[k0 - 1][2], W[k0][1]))
        if k1 + 1 < len(W): e = max(W[k1][2], min(e, W[k1 + 1][1] - .03))
        i["start"], i["end"] = round(max(0, s), 2), round(e, 2); print(f"ok {i['id']}: {i['start']}-{i['end']}")
    p = D / "board.json.tmp"; p.write_text(json.dumps(B, indent=1, ensure_ascii=False)); os.replace(p, D / "board.json")
elif mode == "starts":
    for i in pick:
        i.pop("sound_from", None); w = norm(i["phrase"])
        if any(w[k:k + 2] == w[:2] for k in range(2, len(w))):  # "faster, play it faster": the first one could go missing unnoticed
            print(f"{i['id']}: repeats its first words, left alone. Listen to the start"); continue
        t = first_word(i)
        if t - i["start"] >= .06: i["sound_from"] = t
        print(f"{i['id']}: " + (f"leaves out the first {t - i['start']:.2f}s" if "sound_from" in i else "starts on the first word"), flush=True)
    p = D / "board.json.tmp"; p.write_text(json.dumps(B, indent=1, ensure_ascii=False)); os.replace(p, D / "board.json")
elif mode == "check":
    low = 0
    for i in pick:
        f = D / f"clips/{i['id']}.mp3"
        if not f.exists(): print("NO SOUND", i["id"]); low += 1; continue
        t = " ".join(s.text.strip() for s in M.transcribe(audio(str(f)), language=lang)[0]); r = ratio(i["phrase"], t)
        if r < .75: low += 1
        print(f"{'ok ' if r >= .75 else 'LOW'} {r:.2f} {i['id']}: {t}")
    print(f"{low} of {len(pick)} need a look")
else: sys.exit(__doc__)
