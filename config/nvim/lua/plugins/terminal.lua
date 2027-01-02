return {
  {
    "akinsho/toggleterm.nvim",
    tag = "v2.13.1",
    config = function()
      require("toggleterm").setup({
        start_in_insert = true,
        persist_mode = true,
        direction = "float",
        float_opts = {
          border = "curved",
        },
      })
      require("core.file_actions").setup()

      local Terminal = require("toggleterm.terminal").Terminal
      local float_term = require("utils.float_term")
      local keymap = vim.keymap.set
      local terminal_history_path = vim.fn.stdpath("state") .. "/terminal_command_history"
      local max_history = 30
      local preset_commands = {
        "chezmoi apply --interactive",
      }

      local function command_exists(cmd)
        return vim.fn.executable(cmd) == 1
      end

      local function in_git_repo()
        vim.fn.system("git rev-parse --is-inside-work-tree")
        return vim.v.shell_error == 0
      end

      local function toggle_terminal()
        vim.cmd("ToggleTerm")
      end

      local function load_command_history()
        if vim.fn.filereadable(terminal_history_path) == 0 then
          return {}
        end
        return vim.fn.readfile(terminal_history_path)
      end

      local function save_command_history(cmd)
        local history = load_command_history()
        local next_history = { cmd }
        for _, item in ipairs(history) do
          if item ~= cmd and #next_history < max_history then
            table.insert(next_history, item)
          end
        end
        vim.fn.writefile(next_history, terminal_history_path)
      end

      local function run_popup_command(cmd)
        if not cmd or cmd == "" then
          return
        end

        save_command_history(cmd)
        float_term.open("popup_command", cmd, { close_on_exit = false })
      end

      local function open_popup_command_picker()
        -- 実行中/実行済みのポップアップがあれば表示/非表示を切り替える
        if float_term.toggle("popup_command") then return end
        local history = load_command_history()
        local choices = {}
        local values = {}

        for _, cmd in ipairs(preset_commands) do
          table.insert(choices, "[Preset] " .. cmd)
          table.insert(values, cmd)
        end
        for _, cmd in ipairs(history) do
          table.insert(choices, "[History] " .. cmd)
          table.insert(values, cmd)
        end
        table.insert(choices, "[Custom] コマンド入力")
        table.insert(values, "__custom__")

        vim.ui.select(choices, { prompt = "実行するコマンドを選択" }, function(_, idx)
          local selected = idx and values[idx] or nil
          if not selected then
            return
          end
          if selected == "__custom__" then
            vim.ui.input({ prompt = "Command> " }, function(input)
              run_popup_command(input)
            end)
            return
          end
          run_popup_command(selected)
        end)
      end

      local keifu = Terminal:new({
        cmd = "keifu",
        direction = "horizontal",
        size = 15,
        hidden = true,
        close_on_exit = false,
      })

      local filetree = Terminal:new({
        cmd = "ft",
        direction = "float",
        hidden = true,
        close_on_exit = false,
        float_opts = {
          border = "curved",
        },
      })

      local function toggle_keifu()
        if not command_exists("keifu") then
          vim.notify("keifu が見つかりません。`mise install` を実行してください。", vim.log.levels.WARN)
          return
        end
        if not in_git_repo() then
          vim.notify("keifu は Git リポジトリ配下で実行してください。", vim.log.levels.WARN)
          return
        end
        keifu:toggle()
      end

      local function toggle_filetree()
        if not command_exists("ft") then
          vim.notify("ft(filetree) が見つかりません。`mise install` を実行してください。", vim.log.levels.WARN)
          return
        end
        filetree:toggle()
      end

      local leaf_terminal = nil
      local leaf_terminal_file = nil

      local function toggle_leaf()
        local filepath = vim.fn.expand("%:p")
        if filepath == "" or vim.bo.filetype ~= "markdown" then
          vim.notify("Markdownファイルを開いている必要があります。", vim.log.levels.WARN)
          return
        end
        if not command_exists("leaf") then
          vim.notify("leaf が見つかりません。`mise install` を実行してください。", vim.log.levels.WARN)
          return
        end
        if leaf_terminal and leaf_terminal_file ~= filepath then
          leaf_terminal:shutdown()
          leaf_terminal = nil
          leaf_terminal_file = nil
        end
        if not leaf_terminal then
          leaf_terminal = Terminal:new({
            cmd = "leaf -w " .. vim.fn.shellescape(filepath),
            direction = "vertical",
            hidden = true,
            close_on_exit = false,
            on_exit = function(t)
              if leaf_terminal == t then
                leaf_terminal = nil
                leaf_terminal_file = nil
              end
            end,
          })
          leaf_terminal_file = filepath
        end
        local prev_win = vim.api.nvim_get_current_win()
        leaf_terminal:toggle()
        vim.schedule(function()
          if vim.api.nvim_win_is_valid(prev_win) then
            vim.api.nvim_set_current_win(prev_win)
          end
        end)
      end

      -- 表示中のポップアップ（float_term と toggleterm の float）を引っ込める。
      -- 何も表示されていなければ、裏にあるポップアップのうち最後に引っ込めたものを出す
      -- （,q で引っ込めたもの、,gg などで引っ込めたもののどちらも対象）
      local last_batch = nil -- 最後に ,q で引っ込めたもの: { seq, terms, groups }
      local function toggle_popups()
        local tt = require("toggleterm.terminal")
        local hidden_terms = {}
        for _, term in ipairs(tt.get_all(true)) do
          if term:is_open() and term:is_float() then
            term:close()
            table.insert(hidden_terms, term)
          end
        end
        local hidden_groups, batch = float_term.hide_visible()
        if #hidden_terms > 0 or #hidden_groups > 0 then
          last_batch = { seq = batch, terms = hidden_terms, groups = hidden_groups }
          return
        end

        local latest_groups, latest_seq = float_term.latest_hidden()
        -- ,q で引っ込めたあとに ,gg などで別のものを引っ込めていたら、そちらを優先する
        if last_batch and (latest_seq == nil or last_batch.seq >= latest_seq) then
          local shown = float_term.show_groups(last_batch.groups)
          for _, term in ipairs(last_batch.terms) do
            if tt.get(term.id, true) and not term:is_open() then
              term:open()
              shown = true
            end
          end
          last_batch = nil
          if shown then
            return
          end
          latest_groups = float_term.latest_hidden()
        end
        if not float_term.show_groups(latest_groups) then
          vim.notify("裏にあるポップアップはありません", vim.log.levels.INFO)
        end
      end

      keymap({ "n", "t" }, "<leader>q", toggle_popups, { noremap = true, silent = true, desc = "ポップアップを引っ込める/出し直す" })
      keymap({ "n", "t" }, "<leader>t", toggle_terminal, { noremap = true, silent = true, desc = "ターミナル開閉" })
      keymap({ "n", "t" }, "<leader>H", open_popup_command_picker, { noremap = true, silent = true, desc = "コマンド履歴・実行ポップアップを開閉" })
keymap({ "n", "t" }, "<leader>gk", toggle_keifu, { noremap = true, silent = true, desc = "keifu を開閉" })
      keymap({ "n", "t" }, "<leader>E", toggle_filetree, { noremap = true, silent = true, desc = "filetree(ft) を開閉" })
      keymap({ "n" }, "<leader>md", toggle_leaf, { noremap = true, silent = true, desc = "Markdownプレビュー(leaf)" })
    end,
  },
}
