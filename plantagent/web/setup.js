"use strict";
// The first-time setup page. Nothing here is shown with innerHTML.
const $ = (id) => document.getElementById(id);
const KEYS = {
  anthropic: ["Claude key", "Get one at platform.claude.com, under API Keys. It starts sk-ant-. It's saved on this computer only and never shown again."],
  gemini: ["Gemini key", "Get one at aistudio.google.com, under Get API key. It's saved on this computer only and never shown again."],
};
let saved = {};

function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), 4000);
}

function chosen() { return document.querySelector("input[name=brain]:checked").value; }

function showKey() {
  const brain = chosen();
  $("key-group").hidden = brain === "ollama";
  if (KEYS[brain]) {
    $("key-label").textContent = KEYS[brain][0];
    $("key-help").textContent = KEYS[brain][1] + (saved[brain] ? " A key is already saved; leave this empty to keep it." : "");
  }
}
document.querySelectorAll("input[name=brain]").forEach((r) => r.addEventListener("change", showKey));

async function start() {
  try {
    const res = await fetch("/api/setup");
    const data = await res.json();
    if (!res.ok) { $("problem").textContent = data.message; $("setup-form").hidden = true; return; }
    saved = data.keys || {};
    if (data.problem) $("problem").textContent = data.problem;
    const pick = document.querySelector('input[name=brain][value="' + data.brain + '"]');
    if (pick) pick.checked = true;
  } catch (e) { $("problem").textContent = "Can't reach PlantBot. Is its window still open?"; }
  showKey();
}

$("setup-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if ($("password").value !== $("again").value) { toast("The two passwords don't match. Type them again."); $("again").focus(); return; }
  $("save").disabled = true;
  try {
    const res = await fetch("/api/setup", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ brain: chosen(), key: $("key").value, password: $("password").value, wikipedia: $("wikipedia").checked }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) { toast(data.message || "That didn't work. Check the form and try again."); $("save").disabled = false; return; }
  } catch (err) { toast("Can't reach PlantBot. Is its window still open?"); $("save").disabled = false; return; }
  $("restarting").hidden = false;
  await new Promise((r) => setTimeout(r, 4000));
  for (let i = 0; i < 90; i++) {  // the plant's birth can take a little while
    try {
      const res = await fetch("/api/state");
      if (res.ok || res.status === 401) { location.href = "/"; return; }
      if (res.status === 503) {  // still the setup page: the brain didn't work, so show why
        location.reload();
        return;
      }
    } catch (err) { /* still restarting */ }
    await new Promise((r) => setTimeout(r, 2000));
  }
  $("restarting-text").textContent = "Your plant is taking a while to wake up. Look at the PlantBot window for a message, or close it and start PlantBot again.";
});

start();
