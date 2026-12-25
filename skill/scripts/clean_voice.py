#!/usr/bin/env -S uv run
# /// script
# requires-python = "==3.11.*"
# dependencies = [
#   "numpy==1.26.4",
#   "scipy==1.17.1",
#   "pyloudnorm==0.2.0",
#   "torch==2.6.0; sys_platform == 'linux'",
#   "torch==2.2.2; sys_platform != 'linux'",
#   "torchaudio==2.6.0; sys_platform == 'linux'",
#   "torchaudio==2.2.2; sys_platform != 'linux'",
#   "demucs==4.0.1",
#   "setuptools<81",
# ]
#
# # Linux: PyPI's torch wheels drag in about 2.7 GB of unused graphics-card files, so use the CPU-only ones.
# # 2.6 was 4x faster than 2.2 on a small ARM box. Macs stay on 2.2: it is the last one for Intel Macs
# [[tool.uv.index]]
# name = "pytorch-cpu"
# url = "https://download.pytorch.org/whl/cpu"
# explicit = true
#
# [tool.uv.sources]
# torch = [{ index = "pytorch-cpu", marker = "sys_platform == 'linux'" }]
# torchaudio = [{ index = "pytorch-cpu", marker = "sys_platform == 'linux'" }]
# ///
"""clean_voice.py - one repeatable recipe for short dialogue clips (soundboard).

Chain (defaults):
  1. decode to 48 kHz mono (5.1 source: front-centre channel only), with --ctx seconds of
     context either side when cutting from a movie
  2. demucs voice isolation (removes music / effects), then DeepFilterNet held to 12 dB, which takes
     room noise down without eating the words (--denoise soft, the default)
     (--denoise deep lets it remove all it can, for hiss and crackle; demucs is isolation only;
     none if isolation damages a shouted line. soft and deep: uv run --with deepfilternet==0.5.6)
  3. high-pass 80 Hz, pre-level to -23 LUFS, then turn down the background between words
     (--ratio 3 adds compression, but that raised the background about 5 dB in tests)
  4. BS.1770 gated loudness -> one static gain to --lufs (default -16)
  5. look-ahead limiter at --ceiling dBFS, short fades, mono mp3
  6. re-measure the encoded mp3 and print one report line per clip

Usage:
  clean_voice.py -o OUT a.wav b.wav                       # whole files
  clean_voice.py -o OUT --movie film.mkv --window id,start,end [--window ...]
  clean_voice.py -o OUT --movie dialogue.wav --wins wins.json [--only id1,id2]
Run:  uv run clean_voice.py ...   (uv installs what it needs the first time)
"""
import argparse, json, os, subprocess, sys, warnings
import numpy as np

warnings.filterwarnings("ignore")
SR = 48000


def sh(cmd, data=None):
    r = subprocess.run(cmd, input=data, capture_output=True)
    if r.returncode:
        sys.exit("ffmpeg failed: " + " ".join(cmd) + "\n" + r.stderr.decode()[-800:])
    return r.stdout


def channels(path):
    o = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                        "stream=channels", "-of", "csv=p=0", path], capture_output=True, text=True).stdout
    return int(o.strip().split(",")[0] or 1)


def decode(path, start=None, dur=None, channel="auto"):
    """-> float32 mono at 48 kHz. 5.1 input: centre channel (dialogue) unless told otherwise."""
    cmd = ["ffmpeg", "-v", "error"]
    if start is not None:
        cmd += ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}"]
    cmd += ["-i", path, "-vn"]
    if channel == "auto":
        channel = "FC" if channels(path) >= 3 else "mix"
    if channel != "mix":
        cmd += ["-af", f"pan=mono|c0={channel}"]
    cmd += ["-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(sh(cmd), np.float32).copy()


def db(x):
    return 20 * np.log10(np.sqrt(np.mean(np.square(x, dtype=np.float64))) + 1e-9) if len(x) else -180.0


_meter = None


def lufs(x):
    """BS.1770 gated integrated loudness; gating ignores the pauses. Falls back to RMS under 0.5 s."""
    global _meter
    import pyloudnorm
    if len(x) < SR // 2:
        return db(x) - 0.7
    _meter = _meter or pyloudnorm.Meter(SR)
    v = _meter.integrated_loudness(x.astype(np.float64))
    return v if np.isfinite(v) else db(x) - 0.7


def true_peak(x):
    from scipy.signal import resample_poly
    return 20 * np.log10(np.max(np.abs(resample_poly(x.astype(np.float64), 4, 1))) + 1e-9) if len(x) else -180.0


_dm = None


def demucs(x, model, threads):
    """Demucs vocals stem (official htdemucs_ft weights): strips music and effects, keeps voices."""
    global _dm
    import torch
    from scipy.signal import resample_poly
    from demucs.pretrained import get_model
    from demucs.apply import apply_model
    if _dm is None:
        # htdemucs_ft is 4 models, one per stem with identity weights: load only the vocals one (same output, 4x faster)
        _dm = get_model("04573f0d" if model == "htdemucs_ft" else model).eval()
    w = torch.from_numpy(resample_poly(x.astype(np.float64), 147, 160).astype(np.float32))
    w = torch.stack([w, w]); mu, sd = w.mean(), w.std() + 1e-8
    with torch.no_grad():
        v = apply_model(_dm, ((w - mu) / sd)[None], device="cpu", shifts=1, overlap=.25,
                        num_workers=0)[0][_dm.sources.index("vocals")]
    v = resample_poly((v * sd).mean(0).numpy().astype(np.float64), 160, 147).astype(np.float32)
    return np.pad(v, (0, max(0, len(x) - len(v))))[:len(x)]


_df = None


def deep(x, limit=None):
    """DeepFilterNet speech cleaner. No limit: click removal too, for hiss and crackle on old soundtracks and tapes.
    With a limit in dB it only turns the noise down that far: in tests on a 1999 home video, no limit garbled most lines."""
    global _df
    import torch
    from df.enhance import enhance, init_df
    if _df is None: _df = init_df(log_level="ERROR")
    y = x.astype(np.float32) if limit else np.frombuffer(sh(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", "adeclick=w=55:o=75:t=2",
                          "-f", "f32le", "-"], x.astype(np.float32).tobytes()), np.float32).copy()
    with torch.backends.mkldnn.flags(enabled=False):  # same sound; with it, a small ARM Linux box took 20 s a clip here instead of 0.2
        y = enhance(_df[0], _df[1], torch.from_numpy(y)[None], atten_lim_db=limit)[0].numpy()
    return np.pad(y, (0, max(0, len(x) - len(y))))[:len(x)]


def process(x, a, lead=0, n=None):
    """x: mono 48k float32 incl. context. lead/n: sample range of the wanted clip. -> (clip, stats)"""
    n = len(x) - lead if n is None else n
    raw = x[lead:lead + n]
    y = x
    if a.denoise != "none":
        y = demucs(y, a.model, a.threads)
    if a.denoise in ("soft", "deep"):
        g = a.pre - lufs(y[lead:lead + n]); y = deep(y * 10 ** (g / 20), a.soft_limit if a.denoise == "soft" else None) * 10 ** (-g / 20)
    y = y[lead:lead + n]
    st = dict(in_lufs=lufs(raw), removed=db(raw - y) - db(raw) if a.denoise != "none" else None)
    # level-independent dynamics: pre-level, then compress, so the threshold means the same for every clip
    g0 = min(a.max_gain, a.pre - lufs(y))
    af = f"highpass=f={a.highpass},volume={g0:.2f}dB" + (",lowpass=f=7500" if a.denoise == "deep" else "")
    if a.ratio > 1:
        af += f",acompressor=threshold={a.threshold}dB:ratio={a.ratio}:attack=5:release=120:knee=6:makeup=1"
    if a.gate:
        af += f",agate=threshold={a.gate_threshold}dB:ratio=2:range={10 ** (-a.gate_range / 20):.4f}:attack=3:release=150:knee=6"
    y = np.frombuffer(sh(["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                          "-af", af, "-f", "f32le", "-"], y.tobytes()), np.float32)
    g1 = a.lufs - lufs(y)
    if g0 + g1 > a.max_gain:
        g1 = a.max_gain - g0
    st.update(gain=g0 + g1, over=float(np.mean(np.abs(y) * 10 ** (g1 / 20) > 10 ** (a.ceiling / 20))) * 100)
    return y, g1, st


def encode(y, g1, a, out, meta=()):
    d = len(y) / SR
    fo = min(a.fade_out, d / 4)
    af = (f"volume={g1:.2f}dB,alimiter=limit={10 ** (a.ceiling / 20):.4f}:attack=3:release=60:level=false,"
          f"afade=t=in:d=0.015,afade=t=out:st={d - fo:.3f}:d={fo:.3f}")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", af,
           "-ar", "44100", "-ac", "1"]
    if out.endswith(".mp3"):
        cmd += ["-c:a", "libmp3lame", "-b:a", a.bitrate]
    for m in meta:
        cmd += ["-metadata", m]
    sh(cmd + [out], y.tobytes())


def one(name, x, a, lead=0, n=None):
    y, g1, st = process(x, a, lead, n)
    out = os.path.join(a.out, f"{name}.{a.ext}")
    for _ in range(3):                      # limiter and fades pull the level down a little: correct and redo
        encode(y, g1, a, out)
        z = decode(out, channel="mix")      # measure what was really written, after the encoder
        L, tp = lufs(z), true_peak(z)
        err = a.lufs - L
        if abs(err) < 0.3 or st["gain"] + err > a.max_gain or err > 3:
            break
        g1 += err; st["gain"] += err
    flags = []
    if st["gain"] >= a.max_gain - 0.01: flags.append("MAX-GAIN(very quiet source)")
    if st["removed"] is not None and st["removed"] > -6: flags.append("HEAVY-DENOISE(check for artefacts)")
    if st["over"] > 2: flags.append("LIMITER-BUSY")
    if abs(L - a.lufs) > 1.5: flags.append("OFF-TARGET")
    if tp > -0.5: flags.append("TRUE-PEAK")
    rem = "   n/a" if st["removed"] is None else f"{st['removed']:6.1f}"
    print(f"{name:30} {len(z) / SR:5.2f}s  in {st['in_lufs']:6.1f} LUFS  removed {rem} dB  gain {st['gain']:+5.1f} dB  "
          f"out {L:6.1f} LUFS  TP {tp:5.1f} dBTP  limited {st['over']:4.1f}%  {' '.join(flags) or 'ok'}", flush=True)
    return dict(id=name, file=out, duration=len(z) / SR, out_lufs=L, true_peak=tp, flags=flags, **st)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("inputs", nargs="*", help="audio files to clean whole")
    p.add_argument("-o", "--out", default="cleaned")
    p.add_argument("--movie", help="long source (5.1 film, or a mono dialogue channel) to cut windows from")
    p.add_argument("--window", action="append", default=[], help="id,start,end in seconds (repeatable)")
    p.add_argument("--wins", help='json list of [id,start,end]')
    p.add_argument("--only", help="comma list of ids from --wins")
    p.add_argument("--channel", default="auto", help="auto | mix | FC | FL ... (auto = FC for 5.1, else mix)")
    p.add_argument("--ctx", type=float, default=3.0, help="seconds of context either side for the denoiser")
    p.add_argument("--denoise", choices=["soft", "demucs", "deep", "none"], default="soft")
    p.add_argument("--soft-limit", type=float, default=12.0, help="most noise that --denoise soft may take away, dB")
    p.add_argument("--model", default="htdemucs_ft", help="demucs model (htdemucs is ~4x faster)")
    p.add_argument("--highpass", type=int, default=80)
    p.add_argument("--pre", type=float, default=-23.0, help="LUFS level fed to the compressor")
    p.add_argument("--threshold", type=float, default=-24.0)
    p.add_argument("--ratio", type=float, default=1.0, help="1 = no compression")
    p.add_argument("--gate", action=argparse.BooleanOptionalAction, default=True, help="gentle 2:1 downward expander between words")
    p.add_argument("--gate-threshold", type=float, default=-36.0, help="dBFS, measured after pre-levelling")
    p.add_argument("--gate-range", type=float, default=18.0, help="max extra attenuation between words, dB")
    p.add_argument("--lufs", type=float, default=-16.0)
    p.add_argument("--ceiling", type=float, default=-2.0, help="limiter ceiling, dBFS sample peak")
    p.add_argument("--max-gain", type=float, default=40.0)
    p.add_argument("--fade-out", type=float, default=0.1)
    p.add_argument("--ext", default="mp3")
    p.add_argument("--bitrate", default="128k")
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--json", help="also write the per-clip report here")
    a = p.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if a.denoise != "none":
        import torch
        torch.set_num_threads(a.threads)
    wins = [(w.split(",")[0], float(w.split(",")[1]), float(w.split(",")[2])) for w in a.window]
    if a.wins:
        only = set(a.only.split(",")) if a.only else None
        wins += [(i, s, e) for i, s, e in json.load(open(a.wins)) if not only or i in only]
    if wins and not a.movie:
        sys.exit("--window/--wins need --movie")
    rep = []
    for i, s, e in wins:
        # demucs works in 7.8 s pieces and its random shift adds up to 0.5 s: trim the context so clips up to 4.2 s need one piece, not two
        ctx = min(a.ctx, max(1.5, (7.2 - (e - s)) / 2)) if a.denoise != "none" else a.ctx
        s0 = max(0, s - ctx)
        x = decode(a.movie, s0, e - s + (s - s0) + ctx, a.channel)
        rep.append(one(i, x, a, int(round((s - s0) * SR)), int(round((e - s) * SR))))
    for f in a.inputs:
        rep.append(one(os.path.splitext(os.path.basename(f))[0], decode(f, channel=a.channel), a))
    if a.json:
        json.dump(rep, open(a.json, "w"), indent=1)


if __name__ == "__main__":
    main()
