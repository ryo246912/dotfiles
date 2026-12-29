return {
  {
    -- Neovim 0.11 サポートが打ち切られる直前の最後のコミット (2026-03-31)
    -- feat!: drop support for Nvim 0.11 (c82bf96f, 2026-04-01) の直前
    "nvim-treesitter/nvim-treesitter",
    commit = "90cd6580e720caedacb91fdd587b747a6e77d61f",
    build = ":TSUpdate",
  },
  {
    "rcarriga/nvim-notify",
    commit = "8701bece920b38ea289b457f902e2ad184131a5d", -- renovate: branch=master
    config = function()
      if #vim.api.nvim_list_uis() == 0 then
        return
      end
      require("notify").setup({
        background_colour = "#000000",
      })
      vim.notify = require("notify")
    end,
  },
  -- {
  --   "m4xshen/hardtime.nvim",
  --   lazy = false,
  --   dependencies = { "MunifTanjim/nui.nvim", "rcarriga/nvim-notify" },
  --   opts = {
  --     max_count = 10,
  --       disabled_keys = {
  --         ["<Up>"] = {},    -- 矢印キー(上)を許可
  --         ["<Down>"] = {},  -- 矢印キー(下)を許可
  --         ["<Left>"] = {},  -- 矢印キー(左)を許可
  --         ["<Right>"] = {}, -- 矢印キー(右)を許可
  --     }
  --   },
  -- },
  {
    "vim-jp/vimdoc-ja",
    commit = "ce6b8e31b06ece5d372e54829a70fd53500af6a0", -- renovate: branch=master
    lazy = true,
    -- lazy.nvim の helptags が追跡対象の doc/tags-ja を書き換え、次の更新で local changes として止まるため戻す。
    -- lazy.nvim が自動で戻すのは doc/tags だけ
    build = "git checkout -- doc/tags-ja",
  },
  {
    "chrishrb/gx.nvim",
    commit = "ba9c408fc0130fc4548760c3933a81b58fc50de8", -- renovate: branch=main
    keys = { { "gx", "<cmd>Browse<cr>", mode = { "n", "x" } } },
    opts = {
      open_browser_app = vim.fn.has("mac") == 1 and "open" or vim.fn.has("wsl") == 1 and "wslview" or "xdg-open",
    },
  },
}
