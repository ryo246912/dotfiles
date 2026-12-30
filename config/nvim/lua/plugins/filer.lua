return {
  {
    "nvim-neo-tree/neo-tree.nvim",
    commit = "f3f3bf73414e400cf9fc13fda50f00404a8f8ab1", -- renovate: branch=3.42.0
    branch = "v3.x",
    dependencies = {
      "nvim-lua/plenary.nvim",
      "nvim-tree/nvim-web-devicons",
      "MunifTanjim/nui.nvim",
    },
    lazy = false,
    config = function()
      local function open_with_picker(state)
        local ok, node = pcall(function()
          return state.tree:get_node()
        end)
        if not ok or not node then
          return
        end

        local path = node:get_id()

        -- ディレクトリは Finder（OS のファイルマネージャ）で開く
        if node.type == "directory" then
          local obj, err = vim.ui.open(path)
          if not obj then
            vim.notify("開けませんでした: " .. (err or "不明なエラー"), vim.log.levels.ERROR)
          end
          return
        end

        local commands = require("neo-tree.sources.common.commands")
        local options = {
          { label = "現在のウィンドウで開く", fn = commands.open },
          { label = "水平分割で開く", fn = commands.open_split },
          { label = "垂直分割で開く", fn = commands.open_vsplit },
          { label = "新規タブで開く", fn = commands.open_tabnew },
          {
            label = "システムのデフォルトアプリで開く",
            fn = function()
              local obj, err = vim.ui.open(path)
              if not obj then
                vim.notify("開けませんでした: " .. (err or "不明なエラー"), vim.log.levels.ERROR)
              end
            end,
          },
          {
            label = "コマンドを指定して開く...",
            fn = function()
              vim.ui.input({ prompt = "Open with command: " }, function(cmd)
                if not cmd or cmd:match("^%s*$") then
                  return
                end
                -- シェル経由で実行することで、cmd 内の引用符付き引数を維持しつつ path を安全にエスケープする
                local job_id = vim.fn.jobstart(cmd .. " " .. vim.fn.shellescape(path), { detach = true })
                if job_id <= 0 then
                  vim.notify("コマンドの起動に失敗しました: " .. cmd, vim.log.levels.ERROR)
                end
              end)
            end,
          },
        }

        vim.ui.select(options, {
          prompt = "Open with...",
          format_item = function(item)
            return item.label
          end,
        }, function(choice)
          if choice then
            choice.fn(state)
          end
        end)
      end

      -- neo-tree の debounce は 1 秒間隔で、前回の git status の終了を待たない。止める設定項目も無いため、
      -- job の起動を包み、同じ worktree の git status は実行中の 1 本と最後に頼まれた 1 本だけにする
      local neotree_utils = require("neo-tree.utils")
      local start_job = neotree_utils.job
      local running_status = {}
      local pending_status = {}

      local function git_status_root(cmd)
        local root
        for i, arg in ipairs(cmd) do
          if arg == "-C" then
            root = cmd[i + 1]
          elseif arg == "status" then
            return root
          end
        end
      end

      local function start_git_status(root, cmd, opts, on_exit)
        running_status[root] = true
        local handle, err = start_job(cmd, opts, function(...)
          running_status[root] = nil
          local pending = pending_status[root]
          pending_status[root] = nil
          if pending then
            start_git_status(root, unpack(pending))
          end
          if on_exit then
            on_exit(...)
          end
        end)
        if not handle then
          running_status[root] = nil
        end
        return handle, err
      end

      neotree_utils.job = function(cmd, opts, on_exit)
        local root = git_status_root(cmd)
        if not root then
          return start_job(cmd, opts, on_exit)
        end
        if running_status[root] then
          pending_status[root] = { cmd, opts, on_exit }
          return nil, "git status is already running"
        end
        return start_git_status(root, cmd, opts, on_exit)
      end

      -- neo-tree の never_show は watcher の通知を止められるが、ツリーからも消えるため使わない
      local fs_watch = require("neo-tree.sources.filesystem.lib.fs_watch")
      local watch_folder = fs_watch.watch_folder
      -- .git を含めると neo-tree の git watcher の通知まで捨て、nvim の外での git add やコミットが反映されなくなる
      local unwatched_dirs = { "/node_modules/", "/.claude/worktrees/", "/.cache/" }

      -- watcher の callback は libuv から呼ばれ vim.fn.getcwd() を使えないため、ツリーのルートになるタブの cwd を先に集める
      local tab_cwds = {}
      local function update_tab_cwds()
        tab_cwds = {}
        for _, tab in ipairs(vim.api.nvim_list_tabpages()) do
          table.insert(tab_cwds, vim.fn.getcwd(-1, vim.api.nvim_tabpage_get_number(tab)))
        end
      end
      update_tab_cwds()
      vim.api.nvim_create_autocmd({ "DirChanged", "TabNew", "TabClosed" }, { callback = update_tab_cwds })

      -- 絶対パスのまま判定すると、除外ディレクトリの中の worktree で開いたときに全通知を捨ててしまう。
      -- cwd の外はツリーのルートを移したときなどで、どこを除外名と見なすか決められないため捨てない
      local function is_unwatched(path)
        -- git watcher の通知を callback で見分ける手段は無く、git dir は除外名の下にもあり得るため、パスで通す
        if path:find("/.git/", 1, true) then
          return false
        end
        local root
        for _, cwd in ipairs(tab_cwds) do
          if vim.startswith(path, cwd .. "/") and (not root or #cwd > #root) then
            root = cwd
          end
        end
        if not root then
          return false
        end
        path = path:sub(#root + 1)
        for _, dir in ipairs(unwatched_dirs) do
          if path:find(dir, 1, true) then
            return true
          end
        end
        return false
      end

      fs_watch.watch_folder = function(path, callback)
        return watch_folder(path, function(err, fname)
          -- fname の後ろに / を足さないのは、除外ディレクトリ自体の作成・削除はツリーに反映させたいため
          if not err and is_unwatched(fname and (path .. "/" .. fname) or (path .. "/")) then
            return
          end
          callback(err, fname)
        end)
      end

      require("neo-tree").setup({
        close_if_last_window = false,
        popup_border_style = "rounded",
        enable_git_status = true,
        enable_diagnostics = false,

        event_handlers = {
          {
            -- ignored の取得方法は設定項目に無く、git status の引数を書き換える以外に変えられない。
            -- --ignored=traditional は gitignore された node_modules や worktree の中まで走査し、1 回に数分かかる。
            -- --ignored=no は 2 回目以降の取得で ignored の灰色表示が消えるため、中に入らない matching にする。
            -- matching は --untracked-files=no と併用できないが、その組み合わせでは traditional も走査しない
            event = "before_git_status",
            handler = function(args)
              if vim.tbl_contains(args.status_args, "--untracked-files=no") then
                return
              end
              for i, arg in ipairs(args.status_args) do
                if arg == "--ignored=traditional" then
                  args.status_args[i] = "--ignored=matching"
                end
              end
            end,
          },
        },

        default_component_configs = {
          indent = {
            indent_size = 2,
            with_markers = true,
          },
          icon = {
            folder_closed = "",
            folder_open = "",
            folder_empty = "",
            default = "",
          },
          git_status = {
            symbols = {
              -- working directory の変更（細い記号）
              added     = "",
              modified  = "",
              deleted   = "✖",
              renamed   = "󰁕",
              -- staging の状態（大文字で区別）
              untracked = "",
              ignored   = "",
              unstaged  = "󰄱",
              staged    = "",
              conflict  = "",
            },
          },
        },

        filesystem = {
          cwd_target = {
            -- サイドバーのルートをタブのtcdに追従させる
            sidebar = "tab",
            current = "window",
          },
          filtered_items = {
            -- 隠しファイルを表示
            visible = true,
            hide_dotfiles = false,
            hide_gitignored = false,
          },
          follow_current_file = {
            -- 開いているファイルをツリーでハイライト
            enabled = true,
          },
          use_libuv_file_watcher = true,
        },

        window = {
          position = "left",
          width = 35,
          mappings = {
            ["<space>"] = "toggle_node",
            ["<cr>"] = "open",
            ["<C-h>"] = "open_split",
            ["<C-v>"] = "open_vsplit",
            ["<C-t>"] = "open_tabnew",
            ["s"] = "open_vsplit",
            ["S"] = "open_split",
            ["t"] = "open_tabnew",
            ["P"] = { "toggle_preview", config = { use_float = true } },
            ["l"] = "open",
            ["O"] = open_with_picker,
            ["h"] = "close_node",
            ["z"] = "close_all_nodes",
            ["a"] = "add",
            ["A"] = "add_directory",
            ["d"] = "delete",
            ["r"] = "rename",
            ["y"] = "copy_to_clipboard",
            ["x"] = "cut_to_clipboard",
            ["p"] = "paste_from_clipboard",
            ["c"] = "copy",
            ["m"] = "move",
            ["q"] = "close_window",
            ["R"] = "refresh",
            ["?"] = "show_help",
          },
        },

        buffers = {
          follow_current_file = {
            enabled = true,
          },
        },

        git_status = {
          window = {
            position = "left",
            width = 35,
            mappings = {
              ["<cr>"] = "open",
              ["l"] = "open",
              ["<C-h>"] = "open_split",
              ["<C-v>"] = "open_vsplit",
              ["<C-t>"] = "open_tabnew",
              ["s"] = "open_vsplit",
              ["S"] = "open_split",
              ["A"] = "git_add_all",
              ["ga"] = "git_add_file",
              ["gu"] = "git_unstage_file",
              ["gr"] = "git_revert_file",
              ["gc"] = "git_commit",
              ["q"] = "close_window",
              ["?"] = "show_help",
            },
          },
        },
      })

      local keymap = vim.keymap.set

      local neotree = require("utils.neotree")

      -- <leader>e でドロワーを開く/フォーカス（カレントファイルを表示）
      -- 長時間起動していて neo-tree の状態が壊れていても開けるよう、ヘルパー経由で開く
      keymap("n", "<leader>e", function()
        neotree.open({ reveal = true })
      end, { noremap = true, silent = true, desc = "ファイルツリーを開く" })
      -- <leader>s でファイルツリーをトグル
      keymap("n", "<leader>s", neotree.toggle, { noremap = true, silent = true, desc = "ファイルツリーをトグル" })
      -- それでもおかしいときに手動で neo-tree の状態をリセットして開き直す
      vim.api.nvim_create_user_command("NeotreeReset", function()
        local ok, err = neotree.reset()
        if not ok then
          vim.notify("neo-tree の状態をリセットできませんでした: " .. tostring(err), vim.log.levels.ERROR)
          return
        end
        neotree.open({ reveal = true })
      end, { desc = "neo-tree の状態をリセットして開き直す" })
      -- <leader>gt でGitステータスパネルを開く
      keymap("n", "<leader>gt", ":Neotree git_status<CR>", { noremap = true, silent = true, desc = "Git ステータスパネル" })
    end,
  },
}
