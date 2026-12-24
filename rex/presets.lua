-- レイアウトのプリセット
-- 組み込み: いまのセッションに新しいタブとして開く
-- 保存したもの: セッション全体（全タブ）を JSON にして、同じ名前のセッションとして開く
local util = require("util")

local PRESET_DIR = util.HOME .. "/.local/share/rex/presets"

-- 保存時に動いていたら、読み込み時にも起動するプログラム
local RESTART = { claude = true, lazygit = true, nvim = true, yazi = true }

local function builtin(name, title, layout)
	rex.action({
		name = name,
		title = title,
		category = "Presets",
		run = function(ctx)
			return util.check(rex.session.new_window({ layout = layout(util.cwd(ctx.block_id)) }))
		end,
	})
end

builtin("preset_dev", "Preset: Dev (Nvim + Terminal + Lazygit)", function(cwd)
	return rex.layout.horizontal(
		0.7,
		util.terminal({ command = { util.BIN.nvim }, cwd = cwd }),
		rex.layout.vertical(
			0.5,
			util.terminal({ cwd = cwd }),
			util.terminal({ command = { util.BIN.lazygit }, cwd = cwd })
		)
	)
end)

builtin("preset_claude", "Preset: Claude Code (Claude + Nvim)", function(cwd)
	return rex.layout.horizontal(
		0.5,
		util.terminal({ command = { util.BIN.claude }, cwd = cwd }),
		util.terminal({ command = { util.BIN.nvim }, cwd = cwd })
	)
end)

-- session.view のレイアウトを、保存する形（分割比・cwd・プログラム）に変える
local function capture(node)
	if node.split then
		return {
			split = node.split.direction,
			ratio = node.split.ratio,
			before = capture(node.split.before),
			after = capture(node.split.after),
		}
	end
	local program, cwd = util.foreground(node.block_id)
	return { cwd = cwd, run = RESTART[program] and program or nil }
end

local function restore(node)
	if node.split then
		return rex.layout[node.split](node.ratio, restore(node.before), restore(node.after))
	end
	-- シェルの中で起動し、終了してもペインが残るようにする
	return util.terminal({ cwd = node.cwd, initial_input = node.run and (node.run .. "\n") or nil })
end

local function preset_path(name)
	return PRESET_DIR .. "/" .. name .. ".json"
end

local function list_presets()
	local r = util.check(rex.exec({ util.BIN.fd, "--extension", "json", "--format", "{/.}", ".", PRESET_DIR }))
	local names = {}
	for name in r.stdout:gmatch("[^\n]+") do
		table.insert(names, name)
	end
	table.sort(names)
	return names
end

local function pick_preset(title)
	local names = list_presets()
	if #names == 0 then
		error("No saved presets in " .. PRESET_DIR, 0)
	end
	return rex.ui.pick({ title = title, placeholder = "Filter presets", items = names })
end

rex.action({
	name = "preset_save",
	title = "Preset: Save Session…",
	category = "Presets",
	args = { name = "string?" },
	run = function(_, args)
		local view = util.check(rex.session.view({}))
		local name = args.name or rex.ui.input({ title = "Preset name", value = view.label })
		if not name or name == "" then
			return
		end
		name = name:gsub("[^%w_%-]", "_")

		local windows = {}
		for _, window in ipairs(view.windows or {}) do
			for _, layer in ipairs(window.layers or {}) do
				if layer.kind == "tiled" then
					table.insert(windows, capture(layer.layout))
				end
			end
		end

		util.check(rex.exec({ "/bin/mkdir", "-p", PRESET_DIR }))
		local f = assert(io.open(preset_path(name), "w"))
		f:write(rex.json.encode({ windows = windows }))
		f:close()
		return { name = name, windows = #windows }
	end,
})

rex.action({
	name = "preset_load",
	title = "Preset: Load Session…",
	category = "Presets",
	args = { name = "string?" },
	run = function(_, args)
		local name = args.name or pick_preset("Load Preset")
		if not name then
			return
		end

		local session_id = util.find_session(name)
		if not session_id then
			local f = assert(io.open(preset_path(name), "r"))
			local preset = rex.json.decode(f:read("*a"))
			f:close()

			local windows = {}
			for _, layout in ipairs(preset.windows) do
				table.insert(windows, { layout = restore(layout) })
			end
			local created = util.check(rex.call("session.create", { label = name, initial_windows = windows }))
			session_id = created.session_id
		end
		util.show_session(session_id)
		return { session_id = session_id }
	end,
})

rex.action({
	name = "preset_delete",
	title = "Preset: Delete…",
	category = "Presets",
	args = { name = "string?" },
	run = function(_, args)
		local name = args.name or pick_preset("Delete Preset")
		if name then
			assert(os.remove(preset_path(name)))
		end
	end,
})
