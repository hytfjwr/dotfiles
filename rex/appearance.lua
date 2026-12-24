-- 外観。Rex の外観設定は init.lua に直接書けない（rex.set は再開ルール専用）ので、
-- アプリの設定アクションをまとめて呼ぶアクションにしておく。新しい Mac では 1 回だけ実行する
local util = require("util")

local THEME = util.HOME .. "/.config/rex/themes/ayu-deep"

local SETTINGS = {
	["terminal.typography.font"] = "0xProto",
	["terminal.typography.size"] = 16,
	["terminal.advanced_fonts.fallback_fonts"] = "Hiragino Sans",
	["terminal.advanced_fonts.ligatures"] = false,
	["interface.pane_padding.horizontal"] = 10,
	["interface.pane_padding.vertical"] = 10,
}

rex.action({
	name = "apply_appearance",
	title = "Apply Appearance from Dotfiles",
	category = "Config",
	run = function()
		for name, value in pairs(SETTINGS) do
			rex.client.queue("client.setting." .. name, { value = value })
		end
		rex.client.queue("client.theme.import", { path = THEME })
	end,
})
