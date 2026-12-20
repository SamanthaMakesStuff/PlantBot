// PlantBot homepage: the tools list, the demo switches and the two sets of tabs. Nothing is saved.
"use strict";
(function () {
  // Tools: one selected at a time; its name and description show in the panel.
  const tools = Array.from(document.querySelectorAll(".tool"));
  const toolName = document.getElementById("tool-name");
  const toolText = document.getElementById("tool-text");
  tools.forEach((button) => {
    button.addEventListener("click", () => {
      tools.forEach((b) => b.setAttribute("aria-pressed", b === button ? "true" : "false"));
      toolName.textContent = button.textContent;
      toolText.textContent = button.dataset.desc;
    });
  });

  // Switches: a demo only. Each flips, and the counter follows.
  const switches = Array.from(document.querySelectorAll(".switch"));
  const onCount = document.getElementById("on-count");
  document.getElementById("total-count").textContent = String(switches.length);
  function count() {
    onCount.textContent = String(switches.filter((s) => s.getAttribute("aria-checked") === "true").length);
  }
  switches.forEach((s) => {
    s.addEventListener("click", () => {
      const on = s.getAttribute("aria-checked") !== "true";
      s.setAttribute("aria-checked", on ? "true" : "false");
      s.querySelector(".switch-state").textContent = on ? "ON" : "OFF";
      count();
    });
  });
  count();

  // Tabs: each button shows its own panel and hides the others in its group.
  document.querySelectorAll("[data-tabs]").forEach((group) => {
    const tabs = Array.from(group.querySelectorAll(".tab"));
    tabs.forEach((tab) => {
      tab.addEventListener("click", () => {
        tabs.forEach((t) => {
          const chosen = t === tab;
          t.setAttribute("aria-pressed", chosen ? "true" : "false");
          document.getElementById(t.dataset.panel).hidden = !chosen;
        });
      });
    });
  });
})();
