-- lazy.nvim 自身と、他のプラグインの dependencies にだけ書くプラグインの版をここで固定する。
-- dependencies 側に書くと同じプラグインを複数のファイルで固定することになるため
return {
  {
    "folke/lazy.nvim",
    tag = "v11.17.6",
  },
  {
    "nvim-lua/plenary.nvim",
    commit = "74b06c6c75e4eeb3108ec01852001636d85a932b", -- renovate: branch=master
    lazy = true,
  },
  {
    "nvim-tree/nvim-web-devicons",
    commit = "1058ecdb7f3b6395dd464b02581ee0e4b1ff44d9", -- renovate: branch=master
    lazy = true,
  },
  {
    "MunifTanjim/nui.nvim",
    commit = "a2ef3bb6d871dc920af900fd653b8338f3339920", -- renovate: branch=main
    lazy = true,
  },
  {
    "hrsh7th/cmp-buffer",
    commit = "b74fab3656eea9de20a9b8116afa3cfc4ec09657", -- renovate: branch=main
    lazy = true,
  },
  {
    "hrsh7th/cmp-path",
    commit = "c642487086dbd9a93160e1679a1327be111cbc25", -- renovate: branch=main
    lazy = true,
  },
  {
    "hrsh7th/cmp-nvim-lsp",
    commit = "cd4ee08a988deb47ac3726f418fb27fe1a95729d", -- renovate: branch=main
    lazy = true,
  },
  {
    "L3MON4D3/LuaSnip",
    commit = "8f449f085441b134cc7c14f7b4cb55b881f6871a", -- renovate: branch=master
    lazy = true,
  },
  {
    "saadparwaiz1/cmp_luasnip",
    commit = "98d9cb5c2c38532bd9bdb481067b20fea8f32e90", -- renovate: branch=master
    lazy = true,
  },
  {
    "neovim/nvim-lspconfig",
    commit = "57a0b8f0d20062ba0f8bf821f02eec96c99461d9", -- renovate: branch=master
    lazy = true,
  },
  {
    "nvim-mini/mini.nvim",
    commit = "f04658187acbcb5f43adda6660ae0cb34b3a02fa", -- renovate: branch=main
    lazy = true,
  },
}
