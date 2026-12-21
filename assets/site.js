// Install tabs and copy buttons. Without JavaScript both commands stay visible.
for (const box of document.querySelectorAll(".install")) {
  const tabs = [...box.querySelectorAll("[role=tab]")];
  const pick = (tab) => {
    for (const other of tabs) other.setAttribute("aria-selected", String(other === tab));
    for (const other of tabs) document.getElementById(other.getAttribute("aria-controls")).hidden = other !== tab;
  };
  for (const tab of tabs) {
    tab.addEventListener("click", () => pick(tab));
    tab.addEventListener("keydown", (event) => {
      if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
      const next = tabs[(tabs.indexOf(tab) + (event.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length];
      pick(next);
      next.focus();
    });
  }
  for (const button of box.querySelectorAll(".copy")) {
    button.addEventListener("click", async () => {
      const text = [...button.parentElement.querySelectorAll("code > span")].map((line) => line.textContent).join("\n");
      try {
        await navigator.clipboard.writeText(text);
        button.textContent = "已复制";
      } catch {
        getSelection().selectAllChildren(button.parentElement.querySelector("code"));
        button.textContent = "已选中";
      }
      setTimeout(() => { button.textContent = "复制"; }, 1600);
    });
  }
}
