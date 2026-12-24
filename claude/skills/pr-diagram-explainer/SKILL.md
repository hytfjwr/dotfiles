---
name: pr-diagram-explainer
description: |
  Draw explanatory figures for a pull request body (processing flow, layer and reference rules,
  before/after of permissions or behavior, step-by-step checks and their outcomes, rollout order,
  data shape) so reviewers grasp the change at a glance before reading the diff. A dedicated
  designer subagent draws each figure in HTML/CSS/SVG around one claim, a cold reader who sees only
  a shrunken image tests whether it lands, and the result is attached to the PR as 2x PNG with
  `gh --attach`.
  Use whenever a figure, diagram, illustration or image is wanted in a PR
  description or for reviewers, in any wording: "PRに図を載せて", "PR本文に図解を入れて",
  "レビュワー向けに図を描いて", "変更前後を図で見せて", "ダイアグラムを追加して",
  "PR作って、図もつけて", "説明が文字ばかりなので図を足して", "PRに貼った図を直して",
  "/pr-diagram-explainer". Also use when fixing or replacing figures already attached to a PR.
  Do not use for diagrams committed to the repo (d2, mermaid in docs), data charts (use dataviz),
  explainer videos (use pr-explainer-video), pasting an existing screenshot, or Artifacts.
user_invocable: true
---

# PR 解説図

レビュワーが diff を読む前に変更の要点をつかめるよう、PR 本文に解説の図を載せる。

**図の値打ちは、パッと見て分かることだけにある。**
読み込めば分かる図は、本文を読むのと手間が変わらない。見た目が良くても、認知負荷が上がれば本末転倒である。
図は 2 つの層で作る。大きな語と形の**骨格**が 3 秒で主張を伝え、その脇の小さな**補足**が「具体的には何が」に答える。
骨格に物を増やすと分かりにくくなり、補足が無いと物足りなくなる。迷ったら、骨格は減らし、具体は補足に置く。

仕事を 3 つの役に分ける。

|役|すること|しないこと|
|---|---|---|
|親（あなた）|正本を読み、伝えることを 1 つに絞る。できた図を正本と突き合わせ、ユーザーに見せ、添付する|構図や色の指定、事実の詰め込み|
|デザイナー|構図、色、書体を決めて描き、消して、見て直す|事実の追加や言い換え|
|初見の読み手|見出しを隠して縮めた画像だけを見て、ひと目で何に見えるかを答える|作り直しの提案|

## 1. 何を図にするかを決める

先に変更の正本を読む。設計書があればその全文、なければ PR の diff（`gh pr diff <n>` か `git diff main...HEAD`）とコミットメッセージ、関連する issue である。

次に、「レビュワーが 3 秒だけ見て、1 つだけ覚えて帰るなら何か」を 1 文で書く。これが図の主張になる。
たいていは「何がどう変わるか」であり、「どういう仕組みか」ではない。
図は 1 枚を基本にする。2 枚目は、別の問いに答え、それも図のほうが速いときだけ作る。

図にしないもの:

- Markdown の表や 3 行の文で伝わること（設定値の一覧など）。表のほうが検索でき、差分も追える。
- 変更していない既存の仕組みの説明だけの図。
- typo 修正、依存の更新など、構造の無い変更。図を作らず、その旨をユーザーに伝える。
- 件数や時間の分布。これはグラフにする（dataviz スキル）。

## 2. 依頼書を書く

[references/brief-template.md](references/brief-template.md) の形で書く。

- **事実を「骨格」3 個までと「補足」3〜5 個に分ける。** 渡した事実は図に入るので、図の詰め込みは、たいてい依頼書の詰め込みから始まる。どちらにも入らない物は「本文に任せること」に書く。
- 補足には、レビュワーが骨格を見て次に知りたくなる具体を選ぶ。「3 本だけになる」と言われたら、どの 3 本かを知りたくなる。
- 変更前の姿を必ず渡す。抜けると「この PR で何が変わるのか」が読み取れない図になる。
- 用語、識別子、数値は正本からそのまま取る。図のために造語しない。repo に用語の規約があれば従う。
- 見せ方は書かない。

## 3. デザイナーに任せる

Agent ツールで `general-purpose` を `model: "opus"` で起動し、依頼書を渡す。手順は [references/designer.md](references/designer.md) にあり、デザイナーが自分で読む。
数分かかるので、バックグラウンドで動かし、その間に PR 本文を書く。

- 1 つの PR の図は、枚数によらず 1 人に任せる。分けると色や線の意味がそろわない。
- 作業用ディレクトリ（スクラッチパッドの `pr-assets/` など）に置き、repo にはコミットしない。
- サブエージェントを起動できないときは、依頼書を書き上げてから、自分で designer.md の手順どおりに描く。
- 既存の図のラベルや数値を直すだけなら、デザイナーを立てず HTML を直接直して 4 へ進む。

## 4. 確かめる

戻ってきた図を、報告を鵜呑みにせず自分で確かめる。

```bash
python3 <skill-dir>/scripts/figtool.py render fig-a.html fig-b.html
```

1. **パッと見で分かるか**: 何より先に `fig-a.glance.png`（見出しを隠して縮めた姿）を Read で見る。何がどう変わるかが見えなければ、ほかの確認をせずに描き直しを頼む。
2. **伝わるか**: [references/reader.md](references/reader.md) の手順で、変更を知らないサブエージェントに `.glance.png` だけを見せる。
3. **正しいか**: `.gh.png` で、ラベル、数値、線の向き、囲みの内外を 1 つずつ正本と突き合わせる。図は主張であり、誤りがあればレビュワーを誤った理解に導く。
4. **読めるか**: 検査の ERROR が 0 件か。`data-allow` で外したものがあれば、その箇所を見る。

直しは、同じデザイナーに SendMessage で送る。「どこが、どう見えた」を伝え、直し方は任せる。
デザイナーが足したくなって直しが増えたときは、量の目安（骨格 3〜6 個、補足 3〜5 か所、文字 150〜220 字）に戻す。

最後に、`.gh.png` をユーザーに見せる。AI の読み手は細かい字まで読めてしまうので、人が見て分かりやすいかは人にしか判定できない。
PR の作成まで任されていて、途中で止まらないよう言われているときは、添付してから図を見せて報告する。

## 5. PR 本文に載せる

本文の Markdown（例: `body.md`）では、図が説明する節の見出しの直後に PNG を置き、そのあとに本文の説明を続ける。

```markdown
## 何が届かなくなるか

![バケットに届くのは取り込みのユーザーだけになる](./access.png)

loader の … （図を見た前提で、図に無い理由や制約を書く）
```

既存の PR の本文に図がすでにあるときは、それを残して足す。
同じ問いに答える図を差し替えたいときは、差し替える理由を添えてユーザーに確かめる。

alt には図の見出しを書く。
添付は `gh` v2.99 以降の `--attach` を使う（`gh --version` で確かめる）。
画像のあるディレクトリで実行し、`--attach` に渡すパスを本文の参照と揃える。`#` の後ろは alt になる。

```bash
# 新規の PR
gh -R <owner>/<repo> pr create --draft --base main --head <branch> --title "<title>" \
  --body-file body.md --attach './fig-a.png#<alt>' --attach './fig-b.png#<alt>'

# 既存の PR の本文を差し替える、または図を描き直したとき
gh -R <owner>/<repo> pr edit <n> --body-file body.md --attach './fig-a.png#<alt>'
```

- git repo の外で実行すると `failed to run git` で失敗するので `-R` を付ける。
- 添付後は必ず本文を確かめる。`./fig-a.png` がその場で `https://github.com/user-attachments/assets/...` に置き換わることもあれば、URL が本文の末尾に追記されて `./fig-a.png` が壊れたリンクのまま残ることもある。

```bash
gh -R <owner>/<repo> pr view <n> --json body -q .body | rg -n 'user-attachments|\]\(\./'
```

末尾に追記されていたら、URL を本文中の参照の位置へ移して末尾の行を消し、`--attach` なしの `gh pr edit --body-file` で直す。
`Could not resolve to a Repository` が出たら、`gh auth status` で使っているアカウントを確かめて切り替える。

PR の作成、本文の書き換えはユーザーが頼んだときだけ行う。頼まれていなければ、HTML、PNG、`body.md` のパスと、実行するコマンドを示して止める。
