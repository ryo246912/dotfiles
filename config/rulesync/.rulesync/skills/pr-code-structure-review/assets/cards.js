(() => {
  const reveal = (element) => {
    for (let node = element.parentElement; node; node = node.parentElement) {
      if (node.tagName === "DETAILS") node.open = true;
    }
  };
  const show = (button) => {
    const row = document.getElementById(button.dataset.reason);
    if (!row) return;
    for (const active of document.querySelectorAll(".cw-table tr.cw-active")) active.classList.remove("cw-active");
    reveal(row);
    row.classList.add("cw-active");
    row.scrollIntoView({ block: "center", behavior: "smooth" });
  };
  const init = () => {
    for (const button of document.querySelectorAll(".cw-ln[data-reason]")) {
      button.addEventListener("click", () => show(button));
    }
    for (const button of document.querySelectorAll(".cw-open-all")) {
      button.addEventListener("click", () => {
        const all = [...document.querySelectorAll("details.cw-explain")];
        const open = all.some((details) => !details.open);
        for (const details of all) details.open = open;
        button.textContent = open ? "すべての解説を閉じる" : "すべての解説を開く";
      });
    }
    const open = () => {
      const target = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1)));
      if (!target) return;
      reveal(target);
      target.scrollIntoView();
    };
    addEventListener("hashchange", open);
    open();
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
