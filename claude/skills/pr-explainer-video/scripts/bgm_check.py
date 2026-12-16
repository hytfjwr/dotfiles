#!/usr/bin/env python3
"""BGM が読み上げを聞き取りにくくしていないかを、字幕 1 枚ずつ確かめる。

字幕の 1 枚ごとに、BGM なしの mp4 と BGM ありの mp4 から音声を切り出して whisper-cli で文字起こしし、
句読点と空白を除いて比べる。字幕の文との一致率（difflib の ratio）も、BGM なしとありで並べる。
whisper-cli には全ファイルを 1 回で渡す（モデルの読み込みを 1 回で済ませる）。数分かかる。

usage: bgm_check.py <srt> <BGM なしの mp4> <BGM ありの mp4> [-o out.txt] [--model PATH]
  見出し（枚数と一致率の平均）は stdout に出す。違った枚の詳細は -o のファイル、無ければ stdout。
  モデルの既定は環境変数 WHISPER_MODEL、無ければ ${PR_EXPLAINER_VIDEO_HOME:-${XDG_CACHE_HOME:-$HOME/.cache}/pr-explainer-video}/models/ggml-small.bin
"""
import argparse
import difflib
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

_home = os.environ.get("PR_EXPLAINER_VIDEO_HOME") or (
    pathlib.Path(os.environ.get("XDG_CACHE_HOME") or pathlib.Path.home() / ".cache") / "pr-explainer-video")
default_model = os.environ.get("WHISPER_MODEL") or str(pathlib.Path(_home) / "models" / "ggml-small.bin")

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("srt", help="字幕（srt）")
ap.add_argument("voice", help="BGM なしの mp4")
ap.add_argument("bgm", help="BGM ありの mp4")
ap.add_argument("-o", "--out", help="違った枚の詳細を書くファイル（無ければ stdout）")
ap.add_argument("--model", default=default_model, help="whisper のモデル（既定は上記）")
a = ap.parse_args()

if not shutil.which("whisper-cli"):
    sys.exit("whisper-cli が無い（brew install whisper-cpp）")
if not pathlib.Path(a.model).is_file():
    sys.exit(f"whisper のモデルが無い: {a.model}（setup.sh で入れるか、--model / 環境変数 WHISPER_MODEL で指定する）")
for p in (a.srt, a.voice, a.bgm):
    if not pathlib.Path(p).is_file():
        sys.exit(f"見つからない: {p}")


def sec(t):
    h, m, s = t.replace(",", ".").split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


subs = []
for b in re.split(r"\n\s*\n", pathlib.Path(a.srt).read_text().strip()):
    lines = b.strip().splitlines()
    if len(lines) < 3 or "-->" not in lines[1]:
        continue
    t0, t1 = [sec(x.strip()) for x in lines[1].split("-->")]
    subs.append((t0, t1, "".join(lines[2:])))
if not subs:
    sys.exit(f"字幕を読めなかった: {a.srt}")

norm = lambda s: re.sub(r"[\s、。，．,.!?！？「」『』（）()・…:：]", "", s)
ratio = lambda x, y: difflib.SequenceMatcher(None, norm(x), norm(y), autojunk=False).ratio()
rows = []
with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    files = []
    for i, (t0, t1, _) in enumerate(subs):
        for tag, src in (("v", a.voice), ("b", a.bgm)):
            f = td / f"{tag}{i:03d}.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0, t0 - 0.15):.3f}", "-to", f"{t1 + 0.25:.3f}", "-i", src,
                            "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(f)], check=True)
            files.append(str(f))
    subprocess.run(["whisper-cli", "-m", a.model, "-l", "ja", "-nt", "-np", "-otxt"] + files, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    txt = lambda tag, i: (td / f"{tag}{i:03d}.wav.txt").read_text().strip()
    same = 0
    sv = sb = 0.0
    for i, (t0, t1, ref) in enumerate(subs):
        v, b = txt("v", i), txt("b", i)
        rv, rb = ratio(ref, v), ratio(ref, b)
        sv, sb = sv + rv, sb + rb
        if norm(v) == norm(b):
            same += 1
        else:
            rows.append(f"#{i + 1:02d} {t0:7.2f}s 字幕との一致 なし {rv:.2f} / あり {rb:.2f}\n  字幕: {ref}\n  なし: {v}\n  あり: {b}")
head = (f"字幕 {len(subs)} 枚のうち、BGM なしとありで文字起こしが同じ：{same} 枚\n"
        f"字幕との一致率の平均：BGM なし {sv / len(subs):.3f} / BGM あり {sb / len(subs):.3f}\n")
body = "\n".join(rows) + "\n" if rows else ""
print(head)
if a.out:
    pathlib.Path(a.out).write_text(head + body)
    print(f"違った枚の詳細（{len(rows)} 枚）: {a.out}")
else:
    print(body)
