-- Rex の Lua から共通で使う小物
local M = {}

M.HOME = os.getenv("HOME")
M.SHELL = "com.superlogical.terminal.shell"

-- サーバーの PATH には Homebrew などが入らないので絶対パスで呼ぶ
M.BIN = {
	claude = M.HOME .. "/.local/bin/claude",
	fd = "/opt/homebrew/bin/fd",
	lazygit = "/opt/homebrew/bin/lazygit",
	nvim = "/opt/homebrew/bin/nvim",
	yazi = "/opt/homebrew/bin/yazi",
	zoxide = "/opt/homebrew/bin/zoxide",
}

-- Rex の API は失敗すると nil とメッセージを返すので、アクションの失敗に変える
function M.check(result, err)
	if err ~= nil then
		error(err, 0)
	end
	return result
end

-- ペインで動いているプログラムの名前と cwd。
-- claude は実体のファイル名がバージョン番号なので、起動に使ったパスの名前を優先する
function M.foreground(block_id)
	local info = block_id and rex.block.call("com.superlogical.terminal", "process", { block_id = block_id })
	local fg = info and info.foreground
	if not fg then
		return nil, nil
	end
	local path = fg.script or fg.invoked_path or fg.argv0 or fg.name
	return path:match("([^/]+)$"), fg.cwd
end

-- 新しいペインを開く場所。作った直後のペインはシェルの起動前で cwd が取れず、
-- そのまま使うと HOME で開いてしまうので、取れるまで最大 2 秒待つ
function M.cwd(block_id)
	for _ = 1, 40 do
		local _, cwd = M.foreground(block_id)
		if cwd or not block_id then
			return cwd
		end
		rex.exec({ "/bin/sleep", "0.05" })
	end
	return nil
end

-- 端末 1 つ分のレイアウト
function M.terminal(options)
	return rex.layout.block({ flavor = M.SHELL, options = options })
end

function M.find_session(label)
	local list = M.check(rex.call("session.list"))
	for _, s in ipairs(list.sessions or {}) do
		if s.label == label then
			return s.session_id
		end
	end
	return nil
end

function M.show_session(session_id)
	rex.client.queue("session.select", { session_id = session_id })
end

return M
