-- サーバーの再起動（Mac の再起動や更新）後に起動し直すプログラム。
-- Claude Code は Rex の組み込みルールで会話ごと戻る
rex.set("resume.trust.lazygit", { command = { "lazygit" }, detect = true })
rex.set("resume.trust.nvim", { command = { "nvim" }, detect = true })
rex.set("resume.trust.yazi", { command = { "yazi" }, detect = true })
