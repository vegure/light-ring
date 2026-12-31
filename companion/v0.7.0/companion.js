(() => {
  const section = document.getElementById("companion");
  const views = section.querySelector(".companion-views");
  const buttons = views.querySelectorAll("button");
  const status = section.querySelector('[role="status"]');
  const task = status.textContent;
  for (const button of buttons) {
    button.addEventListener("click", () => {
      for (const view of buttons) {
        const selected = view === button;
        view.setAttribute("aria-pressed", String(selected));
        document.getElementById(view.getAttribute("aria-controls")).hidden = !selected;
      }
      status.textContent = button === buttons[0] ? task : "离线示例 · 5 小时剩余 75%，7 天剩余 50%";
    });
  }
  views.hidden = false;
})();
