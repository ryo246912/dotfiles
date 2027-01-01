return {
  {
    "AckslD/nvim-neoclip.lua",
    commit = "831a97c7697736411a05ff8b91e8798ea4c2d6fb", -- renovate: branch=main
    event = "VimEnter",
    dependencies = { "nvim-lua/plenary.nvim", "ibhagwan/fzf-lua" },
    keys = {
      { "<leader>y", function() require("neoclip.fzf")() end, desc = "ヤンク履歴選択" },
    },
    config = function()
      require("neoclip").setup()
    end,
  },
}
