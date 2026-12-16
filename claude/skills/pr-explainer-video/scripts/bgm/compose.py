#!/usr/bin/env python3
"""BGM 用の MIDI を書く（ローファイ・ジャズ調。エレピ・ベース・ドラムの 3 トラック）。

usage: compose.py <秒数> <出力ディレクトリ> [--seed N]
  <出力ディレクトリ>/bgm.mid と bgm_tracks.json（render.swift に渡す音色・音量の指定）を書く。
  入り 4 小節のあと、8 小節ごとに進行（A / B）と編成を変え、エレピの伸ばしで終わる。
  終わりの和音は 秒数 の 5 秒以上前に鳴り始める。同じ <秒数> と seed なら出力は毎回同じ。
"""
import argparse
import json
import os
import random
import struct
import sys

PPQ = 480
SWING = 0.62
DRUM_GAIN_DB = 12
DEFAULT_SEED = 20261216
MIN_BODY_BARS = 9  # 入り 4 小節と終わり 4 小節の間に、ドラムの入る小節が 1 つ以上要る（空のトラックは render.swift が扱えない）


def vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def track_chunk(events):
    """events: (tick, order, bytes)。order が小さいほど同 tick で先。"""
    events = sorted(events, key=lambda e: (e[0], e[1]))
    data = b""
    last = 0
    for tick, _, msg in events:
        data += vlq(tick - last) + msg
        last = tick
    data += vlq(0) + b"\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(data)) + data


def write_midi(path, bpm, tracks):
    tempo = struct.pack(">I", int(60_000_000 / bpm))[1:]
    conductor = [
        (0, 0, b"\xff\x51\x03" + tempo),
        (0, 0, b"\xff\x58\x04\x04\x02\x18\x08"),
    ]
    chunks = [track_chunk(conductor)] + [track_chunk(t) for t in tracks]
    head = b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), PPQ)
    with open(path, "wb") as f:
        f.write(head + b"".join(chunks))


class Track:
    def __init__(self, rng, jitter_ticks):
        self.ev = []
        self.rng = rng
        self.jit = jitter_ticks

    def note(self, beat, dur, pitch, vel, jitter=True, vel_jitter=5, lo=1, hi=127):
        """beat: 曲頭からの拍位置（スウィング込みで呼び出し側が渡す）。"""
        on = round(beat * PPQ)
        if jitter:
            on = max(0, on + self.rng.randint(-self.jit, self.jit))
        off = on + max(1, round(dur * PPQ) - 2)
        v = vel + self.rng.randint(-vel_jitter, vel_jitter)
        v = max(lo, min(hi, v))
        self.ev.append((on, 1, bytes([0x90, pitch, v])))
        self.ev.append((off, 0, bytes([0x80, pitch, 0])))

    def cc(self, beat, num, val):
        self.ev.append((round(beat * PPQ), 0, bytes([0xB0, num, val])))


def sw(b):
    """拍内の位置 b（例 1.5 = 2 拍目の裏）にスウィングを掛ける。"""
    whole = int(b)
    frac = b - whole
    return whole + (SWING if abs(frac - 0.5) < 1e-9 else frac)


def jt(bpm, ms=8):
    return max(1, round(ms * bpm * PPQ / 60000))


def body_bars(seconds, bpm=78):
    """終わりの和音より前の小節数。和音は n_body 小節目の頭から鳴る（seconds の 5 秒以上前）。"""
    return int((seconds - 5) // (4 * 60 / bpm))


def make_bgm(seconds, out_dir, seed):
    """入り 4 小節、8 小節ごとの区分で進行（A / B）と編成を変え、エレピの伸ばしで終わる。"""
    bpm = 78
    bar_sec = 4 * 60 / bpm
    n_body = body_bars(seconds, bpm)
    rng = random.Random(seed)
    ep, bass, drum = Track(rng, jt(bpm)), Track(rng, jt(bpm)), Track(rng, jt(bpm))
    voic = {
        "Bbmaj9": [57, 60, 62, 65], "A7b13": [55, 61, 65], "Dm9": [53, 57, 60, 64],
        "Cm9": [51, 55, 58, 62], "F13": [51, 57, 62],
        "Gm9": [58, 62, 65, 69], "C13": [52, 58, 62, 69], "Fmaj9": [57, 60, 64, 67],
    }
    root = {"Bbmaj9": 34, "A7b13": 33, "Dm9": 38, "Cm9": 36, "F13": 29, "Gm9": 31, "C13": 36, "Fmaj9": 29}
    fifth = {"Bbmaj9": 41, "A7b13": 40, "Dm9": 45, "Gm9": 38, "C13": 43, "Fmaj9": 36}
    pool = {  # 合いの手に使う高い音（和音の構成音）
        "Bbmaj9": [77, 74, 72, 69], "A7b13": [76, 73, 69, 67], "Dm9": [76, 74, 72, 69],
        "Gm9": [77, 74, 70, 69], "C13": [76, 72, 70, 69], "Fmaj9": [76, 72, 69, 67],
    }
    prog_a = [["Bbmaj9"], ["A7b13"], ["Dm9"], ["Cm9", "F13"]]
    prog_b = [["Gm9"], ["C13"], ["Fmaj9"], ["Dm9"]]
    plan = ["full", "full", "nodrums", "full", "bassonly4", "full"]  # 8 小節区分の編成（周期）

    def bar_info(bar):
        """(進行の和音リスト, 編成, 区分内の小節位置)"""
        if bar < 4:
            return prog_a[bar], "intro", bar
        k = (bar - 4) // 8
        pos = (bar - 4) % 8
        prog = prog_a if k % 2 == 0 else prog_b
        mode = plan[k % len(plan)]
        if bar >= n_body - 4:
            mode = "outro"
        return prog[pos % 4], mode, pos

    # 区分ごとの合いの手の位置（小節位置, 拍）。毎回変わる。
    fills = {}
    for k in range(n_body // 8 + 2):
        fills[k] = set(rng.sample([(b, 2) for b in (1, 2, 5, 6, 7)], rng.choice([1, 2])))

    for bar in range(n_body):
        base = bar * 4
        names, mode, pos = bar_info(bar)
        k = (bar - 4) // 8
        ep_on = mode != "bassonly4" or pos >= 4
        bass_on = mode != "intro"
        drum_on = mode in ("full",) or (mode == "bassonly4" and pos >= 4)
        if mode == "bassonly4" and pos >= 4:
            drum_on = True
        # エレピの刻み
        if ep_on:
            segs = [(0, names[0])] if len(names) == 1 else [(0, names[0]), (2, names[1])]
            for start, name in segs:
                for n in voic[name]:
                    ep.note(base + start, 1.5, n, 60, lo=48)
                if len(segs) == 1:
                    for n in voic[name]:
                        ep.note(base + sw(1.5), 1.0, n, 48, lo=38)
                for n in voic[name]:
                    ep.note(base + 3, 0.5, n, 42, lo=34) if (len(segs) == 1 or start == 2) else None
            if mode not in ("intro", "outro") and len(names) == 1 and (pos, 2) in fills.get(k, ()):
                hi = sorted(rng.sample(pool[names[0]], 2), reverse=True)
                ep.note(base + 2, 0.5, hi[0], 40)
                ep.note(base + sw(2.5), 0.5, hi[1], 40)
        # ベース
        if bass_on:
            if len(names) == 1:
                bass.note(base, 1.75, root[names[0]], 70)
                bass.note(base + 2, 0.75, fifth[names[0]], 70)
            else:
                bass.note(base, 1.75, root[names[0]], 70)
                bass.note(base + 2, 0.75, root[names[1]], 70)
            nxt_names = bar_info(bar + 1)[0] if bar + 1 < n_body else ["Bbmaj9"]
            bass.note(base + sw(3.5), 0.5, root[nxt_names[0]] + 1, 70)
        # ドラム
        if drum_on:
            drum.note(base, 0.5, 36, 50, vel_jitter=4)
            drum.note(base + sw(2.5), 0.5, 36, 38, vel_jitter=4)
            for b in (1, 3):
                drum.note(base + b, 0.5, 38, 45, vel_jitter=4)
                drum.note(base + b, 0.5, 44, 35, vel_jitter=4)
            for b in (0, 2):
                drum.note(base + b, 0.5, 40, 30, vel_jitter=4)
            for b, v in ((0, 36), (1, 32), (1.5, 30), (2, 36), (3, 32), (3.5, 30)):
                drum.note(base + sw(b), 0.5, 51, v, vel_jitter=3)
    # 終わり: エレピの和音を伸ばす
    for n in voic["Bbmaj9"]:
        ep.note(n_body * 4, 6, n, 50, lo=44)
    write_midi(os.path.join(out_dir, "bgm.mid"), bpm, [ep.ev, bass.ev, drum.ev])
    meta = {
        "reverb": {"preset": "mediumRoom", "wetDryMix": 18},
        "tracks": [
            {"name": "epiano", "program": 4, "drum": False, "volume": 0.85},
            {"name": "bass", "program": 32, "drum": False, "volume": 0.8},
            {"name": "drums", "program": 40, "drum": True, "volume": 0.55, "gain_db": DRUM_GAIN_DB},
        ],
    }
    with open(os.path.join(out_dir, "bgm_tracks.json"), "w") as f:
        json.dump(meta, f, indent=1)
    print("long: bars=%d, final chord at %.2f s of %d s" % (n_body, n_body * bar_sec, seconds))


def main():
    ap = argparse.ArgumentParser(description="BGM 用の MIDI（bgm.mid と bgm_tracks.json）を書く")
    ap.add_argument("seconds", type=int, help="BGM の長さ（秒）")
    ap.add_argument("out_dir", help="出力ディレクトリ")
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED, help="揺らぎの乱数の種（既定 %d）" % DEFAULT_SEED)
    args = ap.parse_args()
    if body_bars(args.seconds) < MIN_BODY_BARS:
        ap.error("秒数が短すぎる（%d 秒）。曲の構成が成り立たないので 33 秒以上にする" % args.seconds)
    os.makedirs(args.out_dir, exist_ok=True)
    make_bgm(args.seconds, args.out_dir, args.seed)


if __name__ == "__main__":
    sys.exit(main())
