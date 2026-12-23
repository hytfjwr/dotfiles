-- プラグインの新しい版を、このマシンで見つけてから一定期間が過ぎるまで取り込まないようにする。
--
--   :PluginCooldown check         取得だけを行い、見つけた版と日時を記録して一覧を出す
--   :PluginCooldown diff <name>   導入済みの版と、取り込める版との差分を見る
--   :PluginCooldown apply [name]  取り込める版だけを、確認のうえで入れる（lazy-lock.json も更新）
--
-- コミットの日付は作者が自由に書けるので使わない。代わりに「自分が最初に見た日時」で数える。
-- 記録した後に upstream から消えた版（force push での取り下げなど）は候補から外れる。
local M = {}

M.days = 7

local function state_file()
  return vim.fn.stdpath("state") .. "/plugin-cooldown.json"
end

---@return table<string, {commit:string, seen:integer}[]>
local function read_state()
  local f = io.open(state_file(), "r")
  if not f then
    return {}
  end
  local text = f:read("*a")
  f:close()
  local ok, data = pcall(vim.json.decode, text)
  if not ok or type(data) ~= "table" then
    error("plugin-cooldown: 記録を読めません: " .. state_file())
  end
  return data
end

local function write_state(state)
  vim.fn.mkdir(vim.fn.stdpath("state"), "p")
  local f = assert(io.open(state_file(), "w"))
  f:write(vim.json.encode(state))
  f:close()
end

local function git(plugin, ...)
  local res = vim.system({ "git", "-C", plugin.dir, ... }, { text = true }):wait()
  return res.code == 0, res.stdout or "", res.stderr or ""
end

local function is_ancestor(plugin, old, new)
  return (git(plugin, "merge-base", "--is-ancestor", old, new))
end

-- lazy.nvim 自身の判定（branch / version / commit 指定）で、更新先のコミットを得る
local function upstream(plugin)
  local ok, target = pcall(require("lazy.manage.git").get_target, plugin)
  return ok and target and target.commit or nil
end

local function installed(plugin)
  local info = require("lazy.manage.git").info(plugin.dir)
  return info and info.commit
end

local function each_plugin()
  local plugins = {}
  for name, plugin in pairs(require("lazy.core.config").plugins) do
    if plugin.url and plugin._.installed and not plugin._.is_local and not plugin.pin then
      plugins[name] = plugin
    end
  end
  return plugins
end

---@return {name:string, plugin:table, from:string, to:string?, waiting:integer?}[]
local function status(state)
  local out = {}
  local now = os.time()
  for name, plugin in pairs(each_plugin()) do
    local from, head = installed(plugin), upstream(plugin)
    if from and head and from ~= head then
      local item = { name = name, plugin = plugin, from = from }
      for _, entry in ipairs(state[name] or {}) do
        local alive = entry.commit == head or is_ancestor(plugin, entry.commit, head)
        local newer = entry.commit ~= from and not is_ancestor(plugin, entry.commit, from)
        if alive and newer then
          local left = entry.seen + M.days * 86400 - now
          if left <= 0 then
            item.to = entry.commit -- 記録は古い順なので、最後に残るのが最新の候補
          elseif not item.waiting then
            item.waiting = math.ceil(left / 86400)
          end
        end
      end
      if item.to or item.waiting then
        out[#out + 1] = item
      end
    end
  end
  table.sort(out, function(a, b)
    return a.name < b.name
  end)
  return out
end

local function show(lines, ft)
  vim.cmd("botright new")
  local buf = vim.api.nvim_get_current_buf()
  vim.bo[buf].buftype = "nofile"
  vim.bo[buf].bufhidden = "wipe"
  vim.bo[buf].swapfile = false
  vim.api.nvim_buf_set_lines(buf, 0, -1, false, lines)
  vim.bo[buf].modifiable = false
  vim.bo[buf].filetype = ft or ""
  vim.keymap.set("n", "q", "<cmd>close<cr>", { buffer = buf, nowait = true, silent = true })
end

function M.check()
  -- 取得のみ。導入済みの版と lazy-lock.json は変わらない
  require("lazy").check({ wait = true, show = false })
  local state, now = read_state(), os.time()
  for name, plugin in pairs(each_plugin()) do
    local head = upstream(plugin)
    if head and head ~= installed(plugin) then
      local list = state[name] or {}
      local known = vim.iter(list):any(function(e)
        return e.commit == head
      end)
      if not known then
        list[#list + 1] = { commit = head, seen = now }
      end
      state[name] = list
    end
  end
  write_state(state)

  local lines = { ("取り込める版（見つけてから %d 日以上）と、待機中の版"):format(M.days), "" }
  for _, item in ipairs(status(state)) do
    if item.to then
      lines[#lines + 1] = ("可    %-32s %s..%s"):format(item.name, item.from:sub(1, 8), item.to:sub(1, 8))
    else
      lines[#lines + 1] = ("待機  %-32s あと %d 日"):format(item.name, item.waiting)
    end
  end
  if #lines == 2 then
    lines[#lines + 1] = "新しい版はありません"
  end
  show(lines)
end

local function find(name)
  for _, item in ipairs(status(read_state())) do
    if item.name == name then
      return item
    end
  end
end

function M.diff(name)
  local item = name and find(name)
  if not item or not item.to then
    vim.notify(
      "取り込める版がありません: " .. (name or "(名前を指定してください)"),
      vim.log.levels.WARN
    )
    return
  end
  local range = item.from .. ".." .. item.to
  local ok_log, log, log_err = git(item.plugin, "log", "--format=%h %cs %an  %s", range)
  local ok_diff, diff, diff_err = git(item.plugin, "diff", "--stat", "--patch", range)
  if not (ok_log and ok_diff) then
    vim.notify("差分を取得できません: " .. log_err .. diff_err, vim.log.levels.ERROR)
    return
  end
  show(vim.split(item.name .. " " .. range .. "\n\n" .. log .. "\n" .. diff, "\n"), "diff")
end

function M.apply(name)
  local state = read_state()
  local items = vim.tbl_filter(function(item)
    return item.to and (not name or item.name == name)
  end, status(state))
  if #items == 0 then
    vim.notify("取り込める版がありません", vim.log.levels.INFO)
    return
  end

  local summary = vim.tbl_map(function(item)
    return ("  %s  %s..%s"):format(item.name, item.from:sub(1, 8), item.to:sub(1, 8))
  end, items)
  local prompt = "差分を確認した次の版を入れますか?\n" .. table.concat(summary, "\n")
  if vim.fn.confirm(prompt, "&Yes\n&No", 2) ~= 1 then
    return
  end

  local Lock = require("lazy.manage.lock")
  Lock.load()
  local names = {}
  for _, item in ipairs(items) do
    local entry = Lock.lock[item.name]
    if entry then
      entry.commit = item.to
      names[#names + 1] = item.name
    end
  end
  -- 選んだプラグインだけを、書き換えた lock の版に合わせる。lazy-lock.json は restore が書き出す
  require("lazy").restore({ plugins = names, wait = true })

  local failed = {}
  for _, item in ipairs(items) do
    if installed(item.plugin) == item.to then
      state[item.name] = vim.tbl_filter(function(e)
        return e.commit ~= item.to and not is_ancestor(item.plugin, e.commit, item.to)
      end, state[item.name])
    else
      failed[#failed + 1] = item.name
    end
  end
  write_state(state)
  if #failed > 0 then
    vim.notify("入れられなかったもの: " .. table.concat(failed, ", "), vim.log.levels.ERROR)
  end
end

function M.setup()
  vim.api.nvim_create_user_command("PluginCooldown", function(cmd)
    local sub, name = cmd.fargs[1], cmd.fargs[2]
    if sub == "check" then
      M.check()
    elseif sub == "diff" then
      M.diff(name)
    elseif sub == "apply" then
      M.apply(name)
    else
      vim.notify("使い方: :PluginCooldown check | diff <name> | apply [name]", vim.log.levels.WARN)
    end
  end, {
    nargs = "+",
    desc = "寝かせた版だけを取り込むプラグイン更新",
    complete = function(lead, line)
      local words = vim.split(line, "%s+")
      local pool = #words <= 2 and { "check", "diff", "apply" } or vim.tbl_keys(each_plugin())
      table.sort(pool)
      return vim.tbl_filter(function(w)
        return vim.startswith(w, lead)
      end, pool)
    end,
  })
end

return M
