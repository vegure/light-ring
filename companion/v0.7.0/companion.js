(() => {
  const ring = document.getElementById("lights");
  const status = document.querySelector(".demo [role=status]");
  const captions = {
    ambient: status.textContent,
    sound: "声音越响，亮起的圈数越多。这里用模拟节拍演示，不读取麦克风。",
    level: "蓝色光点指向较低的一侧。接近水平时，内圈亮起绿光。",
    spin: "光点会沿外圈减速，停下的位置就是你的选择。再点「转盘」重转。",
    compass: "外圈红点指北。实物需校准后用电池供电，远离磁扰并静置。",
  };

  // Illustrative LED layout, clockwise from noon with the outer half-step offset.
  for (const [index, count] of [36, 24, 16].entries()) {
    const row = ring.children[index];
    for (let i = 0; i < count; i++) {
      const angle = 2 * Math.PI * (i + (count === 36 ? .5 : 0)) / count;
      const light = document.createElement("i");
      light.style.left = (50 + 50 * Math.sin(angle)) + "%";
      light.style.top = (50 - 50 * Math.cos(angle)) + "%";
      const hue = 90 - angle * 180 / Math.PI + index * 40;
      light.style.setProperty("--rainbow", "hsl(" + hue + " 95% 56%)");
      row.append(light);
    }
  }
  ring.hidden = false;

  for (const group of document.querySelectorAll(".switch")) {
    const buttons = group.querySelectorAll("button");
    for (const button of buttons) {
      button.addEventListener("click", () => {
        for (const view of buttons) {
          const selected = view === button;
          view.setAttribute("aria-pressed", String(selected));
          const panel = view.getAttribute("aria-controls");
          if (panel) document.getElementById(panel).hidden = !selected;
        }
        const mode = button.dataset.mode;
        if (mode) {
          if (mode === "spin") {
            // Stop at one of the 36 outer LEDs, including with reduced motion.
            ring.style.setProperty("--stop", (1080 + Math.floor(Math.random() * 36) * 10) + "deg");
          }
          if (ring.dataset.mode === mode) {
            for (const animation of ring.getAnimations({ subtree: true })) animation.currentTime = 0;
          }
          ring.dataset.mode = mode;
          status.textContent = captions[mode];
        }
      });
    }
    group.hidden = false;
  }

  const modes = [...document.querySelectorAll(".demo button[data-mode]")];
  ring.querySelector("button").addEventListener("click", () => {
    const current = modes.findIndex(button => button.dataset.mode === ring.dataset.mode);
    modes[(current + 1) % modes.length].click();
  });

  // Keep links from the original site usable in browsers that don't open details.
  function revealTopic() {
    const target = document.getElementById(location.hash.slice(1));
    const topic = target?.closest("details.topic");
    if (topic && !topic.open) {
      topic.open = true;
      target.scrollIntoView();
    }
  }
  revealTopic();
  addEventListener("hashchange", revealTopic);
  const concept = document.getElementById("agent-film");
  const topic = concept.closest("details");
  topic.addEventListener("toggle", () => {
    if (!topic.open) concept.pause();
  });
})();
