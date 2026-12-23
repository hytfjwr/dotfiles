# 💤 LazyVim

A starter template for [LazyVim](https://github.com/LazyVim/LazyVim).
Refer to the [documentation](https://lazyvim.github.io/installation) to get started.

## プラグインの更新

プラグインはユーザー権限で動くコードなので、公開直後の版はすぐに入れない。
`lua/config/plugin_cooldown.lua` の `:PluginCooldown` で、このマシンで見つけてから 7 日たった版だけを入れる。

1. `:PluginCooldown check` で新しい版を取得して記録する。導入済みの版は変わらない
2. 7 日以上たってから、もう一度 `:PluginCooldown check` を実行する。「可」と出た版が候補になる
3. `:PluginCooldown diff <name>` で、コミットの一覧と差分を見る。作者の交代、通信やコマンドの実行、ビルド処理の変更に注意する
4. `:PluginCooldown apply <name>` で入れる。名前を省くと、候補をまとめて入れる
5. 動作を確かめて `lazy-lock.json` をコミットする。戻すときは、lock を元に戻して `:Lazy restore` を実行する

- 起動画面では `u` で check、`U` で apply（候補をまとめて）を実行できる
- 日数は、コミットの日付ではなく、このマシンの `check` で最初に見た日時から数える（コミットの日付は作者が自由に書ける）
- `:Lazy update` と `:Lazy sync` は最新の版をそのまま入れるので使わない。`:Lazy restore` は lock の版を入れるので使ってよい
- 急ぎの修正は、差分を見たうえで `:Lazy update <name>` で個別に入れる
- Mason のパッケージと tree-sitter のパーサーは、この仕組みの対象外

更新のときに追加の処理が動くプラグイン:

| プラグイン | 動く処理 |
| --- | --- |
| markdown-preview.nvim | GitHub の Releases から実行ファイルを取得する |
| nvim-treesitter | 導入済みのパーサーを更新する（取得とコンパイル） |
| mason.nvim | `:MasonUpdate` でパッケージの一覧を更新する |
| blink.cmp | build の指定は無いが、起動時に Releases からビルド済みのライブラリを取得する |
