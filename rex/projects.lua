-- プロジェクトのセッションに切り替える（zoxide の使用頻度順）。無ければ作る
local util = require("util")

local DEV_PREFIX = util.HOME .. "/Dev/"

local function list_projects()
	local r = util.check(rex.exec({ util.BIN.zoxide, "query", "--list", "--score" }, { timeout = 5 }))
	if not r.ok then
		error("zoxide: " .. r.stderr, 0)
	end

	local items = {}
	local prefix = DEV_PREFIX:lower()
	for line in r.stdout:gmatch("[^\n]+") do
		local score, path = line:match("^%s*([%d.]+)%s+(.+)$")
		if path and path:lower():sub(1, #prefix) == prefix then
			table.insert(items, {
				id = path,
				title = path:match("([^/]+)$"),
				subtitle = "~" .. path:sub(#util.HOME + 1),
				detail = score,
				icon = "folder",
			})
		end
	end
	return items
end

rex.action({
	name = "project_switch",
	title = "Switch Project…",
	category = "Projects",
	args = { path = "string?" },
	run = function(_, args)
		local path = args.path
			or rex.ui.pick({ title = "Switch Project", placeholder = "Filter projects", items = list_projects() })
		if not path then
			return
		end

		local name = path:match("([^/]+)$")
		local session_id = util.find_session(name)
		if not session_id then
			local created = util.check(rex.call("session.create", {
				label = name,
				initial_windows = { { layout = util.terminal({ cwd = path }) } },
			}))
			session_id = created.session_id
		end
		util.show_session(session_id)
		return { session_id = session_id }
	end,
})
