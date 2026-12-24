-- ペイン操作: nvim へのフォーカスと、前面に重ねるオーバーレイ
local util = require("util")

rex.action({
	name = "focus_nvim",
	title = "Focus Neovim Pane",
	category = "Panes",
	run = function()
		local view = util.check(rex.session.view({}))
		for _, window in ipairs(view.windows or {}) do
			if window.window_id == view.active_window_id then
				for _, layer in ipairs(window.layers or {}) do
					for _, block in ipairs(layer.blocks or {}) do
						if util.foreground(block.block_id) == "nvim" then
							util.check(rex.session.focus_block({ block_id = block.block_id }))
							return { block_id = block.block_id }
						end
					end
				end
			end
		end
	end,
})

local function overlay(name, title, command)
	rex.action({
		name = name,
		title = title,
		category = "Overlay",
		run = function(ctx)
			return util.check(rex.session.new_layer({
				bounds = { 0.04, 0.04, 0.92, 0.92 },
				focus = true,
				layout = util.terminal({ command = command, cwd = util.cwd(ctx.block_id) }),
			}))
		end,
	})
end

overlay("overlay_terminal", "Overlay: Terminal")
overlay("overlay_nvim", "Overlay: Neovim", { util.BIN.nvim })
overlay("overlay_lazygit", "Overlay: Lazygit", { util.BIN.lazygit })
