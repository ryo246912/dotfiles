return {
  {
    "folke/which-key.nvim",
    commit = "3aab2147e74890957785941f0c1ad87d0a44c15a", -- renovate: branch=main
    event = "VeryLazy",
    config = function()
      require("which-key").setup({
        delay = 500,
      })
    end,
  },
  {
    "windwp/nvim-autopairs",
    commit = "f44225babc62e66ab77e4a9ab3af5223cbe518e4", -- renovate: branch=master
    config = function()
      require("nvim-autopairs").setup({})
    end,
  },
  {
    "tpope/vim-surround",
    commit = "3d188ed2113431cf8dac77be61b842acb64433d9", -- renovate: branch=master
  },
  {
    "easymotion/vim-easymotion",
    commit = "b3cfab2a6302b3b39f53d9fd2cd997e1127d7878", -- renovate: branch=master
  },
  {
    "simeji/winresizer",
    commit = "299076f7f79e2e2f7706b2dfacbb3c074ce53257", -- renovate: branch=master
  },
  {
    "bronson/vim-trailing-whitespace",
    commit = "dc22ff46010e55d2c33edd21cdcd14f99e729b6f", -- renovate: branch=master
  },
  {
    "sheerun/vim-polyglot",
    commit = "f061eddb7cdcc614c8406847b2bfb53099832a4e", -- renovate: branch=master
  },
  {
    "tpope/vim-commentary",
    commit = "64a654ef4a20db1727938338310209b6a63f60c9", -- renovate: branch=master
  },
}
