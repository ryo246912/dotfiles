return {
  {
    "stevearc/aerial.nvim",
    commit = "ca2041d96baf18b5e7374a7ec4c1c292834aaade", -- renovate: branch=master
    dependencies = {
      "nvim-treesitter/nvim-treesitter",
      "nvim-tree/nvim-web-devicons",
    },
    keys = {
      { "<leader>o", "<cmd>AerialToggle<CR>", desc = "Toggle Aerial" },
    },
    config = function()
      require("aerial").setup({
        layout = {
          default_direction = "right",
        },
      })
    end,
  },
}
