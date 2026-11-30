(() => {
  const draw = async (card) => {
    const pending = [...card.querySelectorAll("pre.cw-mermaid:not([data-processed])")];
    if (!pending.length || !window.mermaid) return;
    await window.mermaid.run({ nodes: pending });
  };
  const show = (button) => {
    const card = button.closest("details.cw-card");
    for (const panel of card.querySelectorAll(".cw-panel")) panel.hidden = panel.id !== button.dataset.reason;
    for (const line of card.querySelectorAll(".cw-line")) {
      line.classList.toggle("cw-active", line.querySelector(".cw-ln")?.dataset.reason === button.dataset.reason);
    }
    const hint = card.querySelector(".cw-hint");
    if (hint) hint.hidden = true;
  };
  const init = () => {
    for (const card of document.querySelectorAll("details.cw-card")) {
      card.addEventListener("toggle", () => card.open && draw(card));
      for (const button of card.querySelectorAll(".cw-ln[data-reason]")) {
        button.addEventListener("click", () => show(button));
      }
    }
    const open = () => {
      const target = location.hash && document.getElementById(decodeURIComponent(location.hash.slice(1)));
      const card = target?.closest?.("details.cw-card");
      if (card) {
        card.open = true;
        card.scrollIntoView();
      }
    };
    addEventListener("hashchange", open);
    open();
    // mermaid は module で後から読まれるため、読み終わった時点で開いているカードの図を描く
    document.addEventListener("mermaid:ready", () => {
      for (const card of document.querySelectorAll("details.cw-card[open]")) draw(card);
    });
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
