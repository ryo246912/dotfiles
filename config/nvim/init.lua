-- Disable netrw early to avoid neo-tree startup race
vim.g.loaded_netrw = 1
vim.g.loaded_netrwPlugin = 1

-- Load core settings
require("core.options")
require("core.keymaps")
require("core.autocmds")
require("core.abbreviations")
require("core.terraform_docs").setup()

-- bootstrap lazy.nvim
-- 初回の clone も spec と同じタグにするため、版はここだけに書く
local lazy_tag = "v11.17.6" -- renovate: depName=folke/lazy.nvim
local lazypath = vim.fn.stdpath("data") .. "/lazy/lazy.nvim"
if not vim.loop.fs_stat(lazypath) then
  vim.fn.system({
    "git",
    "clone",
    "--filter=blob:none",
    "https://github.com/folke/lazy.nvim.git",
    "--branch=" .. lazy_tag,
    lazypath,
  })
end
vim.opt.rtp:prepend(lazypath)

-- setup lazy.nvim
-- プラグインの版は spec の commit / tag で固定し、Renovate で更新する（docs/vim.md）。
-- lockfile はリポジトリで管理しないが lazy.nvim が必ず書き出すため、read-only でマウントされることがある
-- 設定ディレクトリ（devcontainer / Docker Sandboxes）を避けて state dir に置く
require("lazy").setup({
  lockfile = vim.fn.stdpath("state") .. "/lazy-lock.json",
  spec = {
    { "folke/lazy.nvim", tag = lazy_tag },
    { import = "plugins" },
  },
  -- configure lazy.nvim options
  install = {
    colorscheme = { "tokyonight", "habamax" },
  },
  -- spec の commit / tag と実際のコミットのずれ（apply 後の :Lazy update 忘れ）を :Lazy の画面に出す
  checker = { enabled = true, notify = false },
  change_detection = {
    notify = false,
  },
})
