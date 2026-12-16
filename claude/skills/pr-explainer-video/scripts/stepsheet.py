#!/usr/bin/env python3
"""各ステップの終わりのコマを抜いて頁に並べる（make_review.sh のコンタクトシートは各シーンの最初の 32 秒しか写らない）。

ステップの開始時刻は作業ディレクトリで `python3 build.py [番号 ...] --times` を 1 回呼んで取る。
既定：ステップ k の終わり = 次のステップの開始の 0.15 秒前（最後はシーンの長さの 0.1 秒前）のコマを seg/vNN.mp4 から抜き、
  1920x1080 の頁に 960x540 のタイルを 2x2（左上、右上、左下、右下の順）で並べる。各タイルの右上に札「N-KK」
  （左上はシーンの見出しに重なるので右上）。出力は DIR/sNN_pK.png と DIR/INDEX.txt。
--within N:K：シーン N のステップ K の開始から次のステップの開始（最後ならシーンの末尾）まで、--every 秒ごとにコマを抜き、
  480x270 のタイルを 4x4 で頁に並べる（16 枚を超えたら頁を分ける）。札は「N-KK +1.2s」（ステップの開始からの秒）。
  文の途中で見比べる物が早く消えていないかを見る。出力は DIR/sNN_KK_within_pM.png と DIR/INDEX_within_sNN_KK.txt（既定の INDEX.txt を上書きしない）。

usage: stepsheet.py <作業ディレクトリ> [シーン番号 ...] [--out DIR] [--within N:K] [--every 0.3]
  番号を省くと全シーンから video.json の exclude を除く。--out の既定は <作業ディレクトリ>/stepsheets
seg/vNN.mp4 は、つなぎの重なりのぶんシーンより約 0.5 秒長く撮ってある。最後のコマは mp4 の末尾でなく、
--times の見出しのシーンの長さ（書き出しで使われる範囲）から決める。
"""
import argparse
import json
import pathlib
import re
import subprocess
import sys
import tempfile

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    sys.exit("Pillow が無い。pip install pillow を実行する")

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("work", help="作業ディレクトリ")
ap.add_argument("ids", nargs="*", type=int, help="シーン番号。省略で全シーン（video.json の exclude を除く）")
ap.add_argument("--out", help="出力ディレクトリ（既定 <作業ディレクトリ>/stepsheets）")
ap.add_argument("--within", metavar="N:K", help="シーン N のステップ K の中を --every 秒ごとに抜く")
ap.add_argument("--every", type=float, default=0.3, help="--within のコマの間隔（秒。既定 0.3）")
a = ap.parse_args()

work = pathlib.Path(a.work).expanduser().resolve()
out_dir = pathlib.Path(a.out).expanduser() if a.out else work / "stepsheets"
FF = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
GRAY = (136, 136, 136)

within = None
if a.within:
    m = re.fullmatch(r"(\d+):(\d+)", a.within)
    if not m:
        ap.error("--within は N:K（シーン番号:ステップ番号）で渡す")
    within = (int(m.group(1)), int(m.group(2)))
    a.ids = [within[0]]
    if a.every <= 0:
        ap.error("--every は正の数にする")

exclude = []
if (work / "video.json").exists():
    try:
        exclude = [int(x) for x in json.loads((work / "video.json").read_text()).get("exclude", [])]
    except (ValueError, TypeError):
        pass


def load_font(size):
    for fp in ("/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf",
               "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(fp, size)
        except OSError:
            pass
    return ImageFont.load_default()


def get_starts():
    """({シーン番号: [(ステップ番号, 開始秒), ...]}, {シーン番号: シーンの長さ}) を返す。build.py --times を 1 回だけ呼ぶ"""
    r = subprocess.run(["python3", "build.py", *map(str, a.ids), "--times"], cwd=work, capture_output=True, text=True)
    if r.returncode != 0:
        tail = (r.stderr.strip() or r.stdout.strip()).splitlines()[-3:]
        sys.exit("build.py --times に失敗した（exit {}）: {}".format(r.returncode, " / ".join(tail)))
    scenes, durs, cur = {}, {}, None
    for line in r.stdout.splitlines():
        h = re.match(r"s(\d+)（([0-9.]+) 秒）", line)
        if h:
            cur = int(h.group(1))
            scenes[cur] = []
            durs[cur] = float(h.group(2))
            continue
        s = re.match(r"\s+step +(\d+): +([0-9.]+) 〜", line)
        if s and cur is not None:
            scenes[cur].append((int(s.group(1)), float(s.group(2))))
    return scenes, durs


def duration(mp4):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp4)],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


def grab(mp4, t, w, h, dst):
    """mp4 の t 秒のコマを w x h に縮めて dst に書く"""
    subprocess.run(FF + ["-ss", f"{max(t, 0):.3f}", "-i", str(mp4), "-frames:v", "1", "-vf", f"scale={w}:{h}", str(dst)],
                   check=True, capture_output=True, text=True)
    if not dst.exists():
        raise RuntimeError(f"{t:.2f}s にコマが無い")


def badge(im, text, font):
    """右上に黒地白字の札を描く"""
    d = ImageDraw.Draw(im)
    w = int(d.textlength(text, font=font)) + 20
    hh = int(font.size * 1.6) if hasattr(font, "size") else 30
    d.rectangle([im.width - w, 0, im.width, hh], fill=(0, 0, 0))
    d.text((im.width - w + 10, hh * 0.18), text, font=font, fill=(255, 255, 255))
    return im


def paste_pages(tiles, tw, th, cols, per_page):
    """[(Image, 札)] を頁（1920x1080）に並べて返す"""
    pages = []
    for p0 in range(0, len(tiles), per_page):
        sheet = Image.new("RGB", (1920, 1080), GRAY)
        for i, im in enumerate(tiles[p0:p0 + per_page]):
            sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
        pages.append(sheet)
    return pages


starts, scene_durs = get_starts()
targets = a.ids or sorted(n for n in starts if n not in exclude)
out_dir.mkdir(parents=True, exist_ok=True)
skipped, index = [], []
_tmpdir = tempfile.TemporaryDirectory()  # 一時のコマ（同じ --out で同時に走っても消し合わない）
tmp = pathlib.Path(_tmpdir.name)

for n in targets:
    steps = starts.get(n)
    mp4 = work / f"seg/v{n:02d}.mp4"
    if not steps:
        skipped.append(f"s{n:02d}: --times にステップが出なかった")
        continue
    if not mp4.exists():
        skipped.append(f"s{n:02d}: {mp4.relative_to(work)} が無い")
        continue
    try:
        dur = min(scene_durs.get(n) or duration(mp4), duration(mp4))
        if within:
            k = within[1]
            idx = next((i for i, (sk, _) in enumerate(steps) if sk == k), None)
            if idx is None:
                skipped.append(f"s{n:02d}: ステップ {k} が無い（1〜{steps[-1][0]}）")
                continue
            t0 = steps[idx][1]
            t1 = steps[idx + 1][1] if idx + 1 < len(steps) else dur
            font = load_font(20)
            tiles, offs, off = [], [], 0.0
            while t0 + off < min(t1, dur) - 1e-6:
                f = tmp / f"w_{n:02d}_{len(tiles):03d}.png"
                grab(mp4, t0 + off, 480, 270, f)
                tiles.append(badge(Image.open(f).convert("RGB"), f"{n}-{k:02d} +{off:.2f}s", font))
                offs.append(off)
                off += a.every
            pages = paste_pages(tiles, 480, 270, 4, 16)
            for pi, sheet in enumerate(pages, start=1):
                name = f"s{n:02d}_{k:02d}_within_p{pi}.png"
                sheet.save(out_dir / name)
                grp = offs[(pi - 1) * 16:pi * 16]
                index.append(f"{name}: {n}-{k:02d} の " + ", ".join(f"+{o:.2f}s" for o in grp)
                             + f"（開始 {t0:.2f}s から。左上から右へ、上の段から順）")
        else:
            font = load_font(28)
            tiles, labels = [], []
            for i, (k, s0) in enumerate(steps):
                t = steps[i + 1][1] - 0.15 if i + 1 < len(steps) else dur - 0.1
                f = tmp / f"e_{n:02d}_{k:02d}.png"
                grab(mp4, t, 960, 540, f)
                tiles.append(badge(Image.open(f).convert("RGB"), f"{n}-{k:02d}", font))
                labels.append(f"{n}-{k:02d}（{t:.2f}s）")
            pages = paste_pages(tiles, 960, 540, 2, 4)
            for pi, sheet in enumerate(pages, start=1):
                name = f"s{n:02d}_p{pi}.png"
                sheet.save(out_dir / name)
                index.append(f"{name}: {', '.join(labels[(pi - 1) * 4:pi * 4])}（左上、右上、左下、右下の順）")
    except (subprocess.CalledProcessError, RuntimeError, ValueError, OSError) as e:
        detail = e.stderr.strip()[:120] if isinstance(e, subprocess.CalledProcessError) and e.stderr else e
        skipped.append(f"s{n:02d}: コマを抜けなかった（{detail}）")

_tmpdir.cleanup()

if index:
    idx_name = f"INDEX_within_s{within[0]:02d}_{within[1]:02d}.txt" if within else "INDEX.txt"
    lines = index + (["飛ばした:"] + [f"  {s}" for s in skipped] if skipped else [])
    (out_dir / idx_name).write_text("\n".join(lines) + "\n")
    print("\n".join(index))
    print(f"出力: {out_dir}（{idx_name} に頁の一覧）")
if skipped:  # 一部でも飛ばしたら stderr に出し、終了コード 1 にする（make_review.sh が気づけるように）
    print("飛ばした:", file=sys.stderr)
    print("\n".join(f"  {s}" for s in skipped), file=sys.stderr)
if skipped or not index:
    sys.exit(1)
