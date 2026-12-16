#!/usr/bin/env python3
"""カットでつなぐ境目で、前のシーンの最後のコマと次のシーンの最初のコマが一致しているかを調べる。

字幕より上の領域（上 crop-h 行。字幕は y≈956 から下）を PSNR で比べる。両方を 1920x1080 に縮めてから比べる。
比べる組：番号を渡したら隣り合う組（1 2 3 なら 1-2, 2-3）、渡さなければ video.json の hard_cuts。
入力は <作業ディレクトリ>/seg/vNN.mp4。この mp4 は、つなぎの重なりのぶんシーンより約 0.5 秒長く撮ってあるので、
前のシーンの最後のコマは mp4 の末尾でなく、書き出しで使われる最後のコマ（build.py --times の見出しのシーンの長さ × fps − 1 番目）を使う。
--times が使えないときは mp4 の末尾のコマで比べ、その旨を出す。--out DIR を渡すと、組ごとに DIR/cut_A-B.png
（前の最後のコマ、次の最初のコマ、両者の差を強調したもの、を 640x360 で横に 3 つ）と DIR/INDEX.txt を書く。

usage: cuts.py <作業ディレクトリ> [シーン番号 ...] [--crop-h 900] [--warn 38] [--fps 30] [--out DIR]
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys
import tempfile

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("work", help="作業ディレクトリ")
ap.add_argument("ids", nargs="*", type=int, help="シーン番号。隣り合う組を比べる。省略で video.json の hard_cuts")
ap.add_argument("--crop-h", type=int, default=900, help="比べる範囲（上から何行か。既定 900）")
ap.add_argument("--warn", type=float, default=38.0, help="この PSNR（dB）未満を要確認にする（既定 38）")
ap.add_argument("--fps", type=int, default=30, help="build.py の FPS（雛形は 30）")
ap.add_argument("--out", help="比較画像と INDEX.txt を書くディレクトリ")
a = ap.parse_args()

work = pathlib.Path(a.work).expanduser()
FF = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]

if len(a.ids) >= 2:
    pairs = list(zip(a.ids, a.ids[1:]))
else:
    if len(a.ids) == 1:
        print("番号は 2 つ以上渡す（隣り合う組を比べる）。1 つだけなので video.json の hard_cuts を使う")
    pairs = []
    vj = work / "video.json"
    if vj.exists():
        try:
            pairs = [(int(p[0]), int(p[1])) for p in json.loads(vj.read_text()).get("hard_cuts", [])]
        except (ValueError, TypeError, IndexError) as e:
            sys.exit(f"video.json の hard_cuts を読めない: {e}")
if not pairs:
    print("カットの境目が無い（番号を渡すか、video.json の hard_cuts に [[前, 次], ...] を書く）")
    sys.exit(0)

out_dir = pathlib.Path(a.out).expanduser() if a.out else None
if out_dir:
    out_dir.mkdir(parents=True, exist_ok=True)


def scene_durs(ids):
    """{シーン番号: シーンの長さ（秒）}。build.py --times の見出し「sNN（X 秒）」から読む。読めなければ空"""
    if not (work / "build.py").exists():
        return {}
    r = subprocess.run(["python3", "build.py", *map(str, sorted(set(ids))), "--times"], cwd=work, capture_output=True, text=True)
    if r.returncode != 0:
        return {}
    return {int(m.group(1)): float(m.group(2)) for m in re.finditer(r"^s(\d+)（([0-9.]+) 秒）", r.stdout, re.M)}


def ff(*args):
    subprocess.run(FF + list(args), check=True, capture_output=True, text=True)


def psnr(f1, f2):
    r = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(f1), "-i", str(f2), "-filter_complex",
         f"[0]crop=1920:{a.crop_h}:0:0[x];[1]crop=1920:{a.crop_h}:0:0[y];[x][y]psnr", "-f", "null", "-"],
        capture_output=True, text=True)
    m = re.search(r"average:(inf|[0-9.]+)", r.stderr)
    return float(m.group(1)) if m else None


durs = scene_durs([x for x, _ in pairs])
warn = 0
index = []
with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    for x, y in pairs:
        va, vb = work / f"seg/v{x:02d}.mp4", work / f"seg/v{y:02d}.mp4"
        missing = [str(v.relative_to(work)) for v in (va, vb) if not v.exists()]
        if missing:
            print(f"cut {x}->{y}: 動画が無い（{', '.join(missing)}）。飛ばす")
            continue
        la, fb = td / f"last{x}.png", td / f"first{y}.png"
        try:
            if x in durs:
                k = round(durs[x] * a.fps) - 1  # 書き出しで使われる最後のコマ
                # 入力の前の -ss は正確なシーク（k-1 番目までを捨てる）。先頭から全部をデコードするより速い
                ff("-ss", f"{(k - 0.5) / a.fps:.4f}", "-i", str(va), "-vf", "scale=1920:1080", "-frames:v", "1", "-update", "1", str(la))
            else:
                print(f"cut {x}->{y}: シーン {x} の長さを build.py --times から読めない。mp4 の末尾のコマで比べる")
                ff("-sseof", "-0.05", "-i", str(va), "-update", "1", "-frames:v", "1", "-vf", "scale=1920:1080", str(la))
            if not la.exists():
                raise subprocess.CalledProcessError(1, "ffmpeg", stderr=f"シーン {x} の最後のコマを抜けなかった")
            ff("-i", str(vb), "-frames:v", "1", "-vf", "scale=1920:1080", str(fb))
        except subprocess.CalledProcessError as e:
            print(f"cut {x}->{y}: コマを抜けなかった（{e.stderr.strip()[:120]}）。飛ばす")
            continue
        v = psnr(la, fb)
        if v is None:
            warn += 1
            print(f"cut {x}->{y}: PSNR ?  要確認（ffmpeg の出力から読めなかった）")
        elif v == float("inf"):
            print(f"cut {x}->{y}: PSNR inf dB  ok（完全一致）")
        elif v < a.warn:
            warn += 1
            print(f"cut {x}->{y}: PSNR {v:.1f} dB  要確認")
        else:
            print(f"cut {x}->{y}: PSNR {v:.1f} dB  ok")
        if out_dir:
            png = out_dir / f"cut_{x}-{y}.png"
            # 左：前の最後のコマ、中：次の最初のコマ、右：差（8 倍に強調）
            fc = ("[0]scale=640:360,split[a1][a2];[1]scale=640:360,split[b1][b2];"
                  "[a2][b2]blend=all_mode=difference,lutrgb=r='clip(val*8,0,255)':g='clip(val*8,0,255)':b='clip(val*8,0,255)'[d];"
                  "[a1][b1][d]hstack=inputs=3")
            try:
                ff("-i", str(la), "-i", str(fb), "-filter_complex", fc, "-frames:v", "1", "-update", "1", str(png))
                index.append(f"{png.name}: シーン {x} の最後のコマ（左）、シーン {y} の最初のコマ（中）、両者の差を 8 倍に強調（右）")
            except subprocess.CalledProcessError as e:
                print(f"  比較画像を作れなかった: {e.stderr.strip()[:120]}")

print(f"要確認 {warn} 件")
if out_dir and index:
    (out_dir / "INDEX.txt").write_text("\n".join(index) + "\n")
    print("\n".join(index))
