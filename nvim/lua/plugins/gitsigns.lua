return {
  "lewis6991/gitsigns.nvim",
  opts = {
    -- カーソル行の blame を行末に表示する
    current_line_blame = true,
    current_line_blame_opts = { delay = 100 },
    current_line_blame_formatter = " > <author>, <author_time:%y/%m/%d %H:%M> • <summary>",
  },
}
