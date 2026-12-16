#!/usr/bin/env bash
# 動画の音声に BGM を重ねる。映像はコピーし、音だけ作り直す。
# usage: mix_bgm.sh <入力.mp4> <BGM.wav> <出力.mp4>
#   BGM は make_bgm.sh の出力（-24 LUFS にそろえてある）を前提にする。
#   読み上げの無い間は、BGM が読み上げの統合ラウドネスより BGM_BELOW_DB dB（既定 12）下になる。
#   読み上げの間は、読み上げを鍵にしたサイドチェーン圧縮でさらに約 6 dB 下がる。
set -euo pipefail

if [ $# -ne 3 ]; then sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; fi
IN="$1"; BGM="$2"; OUT="$3"
BELOW="${BGM_BELOW_DB:-12}"

[ -f "$IN" ] || { echo "入力の動画が無い: $IN" >&2; exit 2; }
[ -f "$BGM" ] || { echo "BGM が無い: ${BGM}（make_bgm.sh で作る）" >&2; exit 2; }
python3 -c 'import sys;float(sys.argv[1])' "$BELOW" 2>/dev/null || { echo "BGM_BELOW_DB は数値で指定する: $BELOW" >&2; exit 2; }
[ -n "$(ffprobe -v error -select_streams a -show_entries stream=index -of csv=p=0 "$IN")" ] || { echo "入力に音声が無い: $IN" >&2; exit 2; }

T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
DUR="$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$IN")"
ffmpeg -y -hide_banner -loglevel error -i "$IN" -vn -ar 48000 -c:a pcm_s24le "$T/voice.wav"
LV="$(ffmpeg -hide_banner -i "$T/voice.wav" -af ebur128 -f null - 2>&1 | awk '/^ +I:/{v=$2} END{print v}')"
# ebur128 は無音をゲートで落として -70 LUFS と出す。-60 以下は読み上げが無いとみなす
if [ -z "$LV" ] || ! awk -v lv="$LV" 'BEGIN{exit !(lv + 0 > -60)}'; then echo "読み上げのラウドネスを測れない（無音？ ${LV:-?} LUFS）: $IN" >&2; exit 2; fi
# BGM は -24 LUFS にそろえてある前提。読み上げの BELOW dB 下（読み上げの無い間）へ合わせるゲイン
GAIN="$(awk -v lv="$LV" -v b="$BELOW" 'BEGIN{printf "%.2f", (lv-b)+24}')"
echo "voice ${LV} LUFS, bgm gain ${GAIN} dB, duration ${DUR} s"
ffmpeg -y -hide_banner -loglevel error -i "$T/voice.wav" -i "$T/voice.wav" -i "$BGM" \
  -filter_complex "
[2:a]aresample=48000,apad=whole_dur=${DUR},atrim=0:${DUR},asetpts=N/SR/TB,volume=${GAIN}dB,afade=t=in:st=0:d=1.5[bg];
[1:a]apad=whole_dur=${DUR}[key];
[bg][key]sidechaincompress=threshold=0.02:ratio=2.5:attack=20:release=400:makeup=1[bgd];
[bgd]afade=t=out:st=$(awk -v d="$DUR" 'BEGIN{printf "%.3f", d-3}'):d=3[bgf];
[0:a]apad=whole_dur=${DUR}[voice];
[voice][bgf]amix=inputs=2:duration=longest:normalize=0,atrim=0:${DUR}[aout]" \
  -map "[aout]" -c:a aac -b:a 192k -ar 48000 "$T/audio.m4a"
mkdir -p "$(dirname "$OUT")"
ffmpeg -y -hide_banner -loglevel error -i "$IN" -i "$T/audio.m4a" -map 0:v -map 1:a -c:v copy -c:a copy -movflags +faststart "$OUT"
echo "wrote $OUT"
