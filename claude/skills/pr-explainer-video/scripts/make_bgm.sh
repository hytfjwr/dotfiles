#!/usr/bin/env bash
# BGM（MIDI を自作して SoundFont の音色で鳴らし、-24 LUFS にそろえた wav）を作る。
# usage: make_bgm.sh <秒数 | 動画.mp4> <出力.wav> [--seed N]
#   mp4 を渡すと、その長さの切り上げ（整数秒）が BGM の長さになる。曲は終わりの 5〜8 秒前から和音を伸ばして終わる。
#   SoundFont は BGM_SOUNDFONT、無ければ setup.sh --bgm が入れた $PR_EXPLAINER_VIDEO_HOME/soundfont/GeneralUser-GS.sf2。
#   macOS の swiftc が要る（render.swift を $PR_EXPLAINER_VIDEO_HOME/bin/render-midi にコンパイルして使う）。
set -euo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOME_DIR="${PR_EXPLAINER_VIDEO_HOME:-${XDG_CACHE_HOME:-$HOME/.cache}/pr-explainer-video}"
SF2="${BGM_SOUNDFONT:-$HOME_DIR/soundfont/GeneralUser-GS.sf2}"

usage() { sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'; }
[ $# -ge 2 ] || { usage >&2; exit 2; }
SRC="$1"; OUT="$2"; shift 2
SEED_ARGS=()
while [ $# -gt 0 ]; do
  case "$1" in
    --seed) [ $# -ge 2 ] || { echo "--seed に値が要る" >&2; exit 2; }; SEED_ARGS=(--seed "$2"); shift 2 ;;
    *) echo "不明な引数: $1" >&2; usage >&2; exit 2 ;;
  esac
done

if [ -f "$SRC" ]; then
  RAW_DUR="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$SRC")" || { echo "動画の長さを読めない: $SRC" >&2; exit 2; }
  SEC="$(python3 -c 'import math,sys;print(math.ceil(float(sys.argv[1])))' "$RAW_DUR")"
else
  SEC="$SRC"
fi
case "$SEC" in ''|*[!0-9]*) echo "秒数か動画（mp4）を指定する: $SRC" >&2; exit 2 ;; esac

[ -f "$SF2" ] || { echo "SoundFont が無い: $SF2" >&2; echo "  setup.sh --bgm で取得する（別の場所のものは BGM_SOUNDFONT で指定する）" >&2; exit 1; }
if [ "$(uname -s)" != Darwin ] || ! xcrun --find swiftc >/dev/null 2>&1; then
  echo "swiftc が使えない。BGM の生成は macOS（Xcode Command Line Tools の swiftc と AVFoundation）でだけ動く" >&2; exit 1
fi

T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
mkdir -p "$(dirname "$OUT")"

# render.swift は初回だけコンパイルし、ソースが更新されるまで使い回す（警告は出さず、失敗したときだけログを見せる）
RENDER_SRC="$SKILL_DIR/scripts/bgm/render.swift"
RENDER="$HOME_DIR/bin/render-midi"
if [ ! -x "$RENDER" ] || [ "$RENDER_SRC" -nt "$RENDER" ]; then
  mkdir -p "$HOME_DIR/bin"
  echo "render-midi をコンパイルする"
  if xcrun swiftc -O "$RENDER_SRC" -o "$RENDER.tmp" 2>"$T/swiftc.log"; then
    mv "$RENDER.tmp" "$RENDER"
  else
    rm -f "$RENDER.tmp"; cat "$T/swiftc.log" >&2; echo "render.swift のコンパイルに失敗" >&2; exit 1
  fi
fi

python3 -I "$SKILL_DIR/scripts/bgm/compose.py" "$SEC" "$T" ${SEED_ARGS[@]+"${SEED_ARGS[@]}"} || exit $?
"$RENDER" "$T/bgm.mid" "$T/bgm_tracks.json" "$SF2" "$T/raw.wav" >/dev/null 2>"$T/render.log" || { cat "$T/render.log" >&2; echo "MIDI の描画に失敗" >&2; exit 1; }

# 後処理: 低域と高域を削って軽く圧縮し、loudnorm を 2 パス（linear）で -24 LUFS に。
# 指定の秒数に切り（足りなければ無音で延ばす）、終わり 2 秒はフェードアウト
PRE="highpass=f=35,equalizer=f=250:t=q:w=1:g=-3,lowpass=f=9000,acompressor=threshold=-24dB:ratio=2:attack=30:release=300"
LN="loudnorm=I=-24:TP=-2:LRA=11"
m="$(ffmpeg -hide_banner -i "$T/raw.wav" -af "${PRE},${LN}:print_format=json" -f null - 2>&1 | sed -n '/^{/,/^}/p')"
g() { printf '%s' "$m" | python3 -c 'import json,sys;print(json.load(sys.stdin)[sys.argv[1]])' "$1"; }
ffmpeg -y -hide_banner -loglevel error -i "$T/raw.wav" -af "${PRE},${LN}:measured_I=$(g input_i):measured_TP=$(g input_tp):measured_LRA=$(g input_lra):measured_thresh=$(g input_thresh):offset=$(g target_offset):linear=true,aresample=48000,apad=whole_dur=${SEC},atrim=0:${SEC},afade=t=out:st=$((SEC - 2)):d=2" -c:a pcm_s24le "$OUT"

DUR="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT")"
LUFS="$(ffmpeg -hide_banner -i "$OUT" -af ebur128 -f null - 2>&1 | awk '/^ +I:/{v=$2} END{print v}')"
printf '%s: %.1f 秒, 統合ラウドネス %s LUFS\n' "$OUT" "$DUR" "$LUFS"
