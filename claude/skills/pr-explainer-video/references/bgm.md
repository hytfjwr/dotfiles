# BGM の付け方

BGM は、ユーザーが頼んだときだけ付ける。
付けるなら、読み上げの聞き取りを落とさないことを確かめてから載せる。

ここでの BGM は、スキルが書いた MIDI を GeneralUser GS の音色で鳴らした自作の曲である。
第三者の曲を使わないので、出どころと利用条件の記録が短く済み、長さも動画に合わせて作れる。

## 1. 準備

```bash
<skill-dir>/scripts/setup.sh --bgm
```

- GeneralUser GS 2.0.3（SoundFont、約 32 MB）を、作者の GitHub リポジトリのコミットを固定した URL から取得し、SHA-256 を確かめて `$PR_EXPLAINER_VIDEO_HOME/soundfont/` に置く。ライセンスの文書も同じ場所に置く。repo には入れない。
- 別の場所の SoundFont を使うときは、環境変数 `BGM_SOUNDFONT` にパスを渡す。
- MIDI を鳴らすのは macOS の AVFoundation である（`scripts/bgm/render.swift` を初回に `swiftc` でコンパイルする）。macOS 以外では生成できない。

## 2. 曲を作る

```bash
<skill-dir>/scripts/make_bgm.sh <workdir>/explainer.mp4 <workdir>/bgm.wav   # 長さは動画から決める
<skill-dir>/scripts/make_bgm.sh 600 bgm.wav --seed 7                         # 秒数で指定、合いの手を変える
```

- 曲はローファイ・ジャズで、78 BPM、エレピ、ウッドベース、ブラシのドラムである。エレピだけの 4 小節で入り、8 小節ごとに進行（2 種類）と編成（全員、ドラム抜き、ベースから入り直す）を変える。終わりの 4 小節はドラムを抜き、エレピの和音を伸ばして終わる。
- 動画を渡すと、長さは動画の秒数を切り上げた整数になり、曲の終わりと動画の終わりがそろう。曲は終わりの 5〜8 秒前から和音を伸ばして終わる。最後のシーンの終わりの間（`tail` と `hold`）が短いと、伸ばした和音は最後の読み上げと重なる。
- `--seed` を変えると、合いの手の位置と、音の揺れが変わる。進行と編成は変わらない。
- 長さは 33 秒以上にする。それより短いと、入りと終わりの間に本体の小節が入らない。
- 出力は 48 kHz の WAV で、統合ラウドネスを -24 LUFS にそろえ、終わりの 2 秒でフェードアウトする。`mix_bgm.sh` はこの音量を前提にゲインを決める。

## 3. 重ねる

```bash
<skill-dir>/scripts/mix_bgm.sh <workdir>/explainer.mp4 <workdir>/bgm.wav <workdir>/explainer-bgm.mp4
```

- 映像はコピーし、音だけを作り直す。
- 読み上げの統合ラウドネスを測り、読み上げの無い間の BGM が、それより 12 dB 小さくなるようにゲインを決める（環境変数 `BGM_BELOW_DB` で変えられる）。
- 読み上げの間は、読み上げを鍵にしたサイドチェーン圧縮（threshold 0.02、ratio 2.5）で、BGM がさらに下がる。ある 10 分の動画での実測は、読み上げの間が読み上げより約 20 dB 下、文の間で約 8.6 dB 戻った。
- 頭の 1.5 秒でフェードインし、終わりの 3 秒でフェードアウトする。
- `build.py` の出力（BGM なし）は上書きしない。BGM ありは別の名前で書き出す。BGM なしの mp4 は、作り直しで重ね直すときと、聞き取りの比較に使う。

## 4. 聞き取りが落ちていないかを確かめる

```bash
BGM_MP4=<workdir>/explainer-bgm.mp4 <skill-dir>/scripts/make_review.sh <workdir> <N>   # reviewN/bgm_check.txt
python3 <skill-dir>/scripts/bgm_check.py <srt> <BGM なしの mp4> <BGM ありの mp4> -o bgm_check.txt
```

- 字幕 1 枚ごとに、BGM なしとありの両方から同じ区間の音声を切り出して文字起こしし、句読点と空白を除いて比べる。字幕の文との一致率（difflib の ratio）も、両方で出す。
- 通しの文字起こしを BGM の有無で比べると、文字起こし自体の揺れで違いが多く出る（ある 10 分の動画では 85 か所。文の丸ごとの抜け、同音の漢字の取り違え）。通しの差では判断しない。
- 判断は、字幕との一致率の平均が BGM なしとありでほぼ同じであること、で行う（上の動画では 91 枚中 58 枚が完全に同じで、平均はどちらも 0.912 だった）。
- BGM ありだけで語や文が抜けた枚があれば、その区間を実際に聞く。BGM が原因なら `BGM_BELOW_DB` を上げて重ね直す。
- 最後に、頭、中ほど、終わりを通しで聞き、BGM の入りと終わりが読み上げとぶつからないことを確かめる。

## 5. 記録と PR 本文

- 作業ディレクトリに、BGM の出どころと利用条件のメモ（例 `BGM.md`）を残す。自作の曲なら、作り方（`make_bgm.sh` の引数と seed）と音色（GeneralUser GS 2.0.3）を書く。
- GeneralUser GS は、商用を含む音楽制作に制限なく使える。クレジットは要らない（ライセンスの文書は `$PR_EXPLAINER_VIDEO_HOME/soundfont/LICENSE-GeneralUser-GS.txt`）。
- 第三者の曲を使うときは、曲のページ、利用条件（2 次配布や Content ID への登録の禁止など）、確かめた日を書く。音源は repo や PR に置かない。
- PR に添付するのは BGM ありの mp4 である。本文のプレースホルダ（`![解説動画](./explainer-bgm.mp4)`）と `--attach` のパスを、そのファイル名にそろえる。BGM なしの mp4 を添付しないように気をつける。
- PR 本文の動画の前の 1 行に、BGM があることを書く（「音声と BGM あり」）。
