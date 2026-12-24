-- キーバインド。Rex の既定と同じもの（分割 cmd+d、ペイン移動 alt+cmd+矢印、
-- タブ追加 cmd+t、文字サイズ cmd+=/-/0 など）は書かない

-- タブ移動（既定は分割）
rex.bind("shift+cmd+left", "client.tab.previous")
rex.bind("shift+cmd+right", "client.tab.next")

-- タブ順序入れ替え
rex.bind("ctrl+cmd+left", "client.tab.move.backward")
rex.bind("ctrl+cmd+right", "client.tab.move.forward")

-- フルスクリーン切り替え（既定は自動分割）
rex.bind("cmd+enter", "client.window.fullscreen.toggle")

-- 前後のセッションに切り替え（既定はタブ移動）
rex.bind("shift+cmd+[", "session.previous")
rex.bind("shift+cmd+]", "session.next")

-- エージェントの一覧（作業中・入力待ち・完了）
rex.bind("shift+cmd+o", "pane.view_activity")

-- 自作アクション
rex.bind("alt+cmd+p", "project_switch")
rex.bind("cmd+;", "focus_nvim")
