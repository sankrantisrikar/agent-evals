"use strict";

const $ = (id) => document.getElementById(id);
const STORE = "agent-evals-labels";
let runs = [];
let index = 0;
let saved = { labeler: "", labels: {} };

const keyOf = (run) => `${run.config}/${run.task}/${run.repeat}`;

function restore() {
  try { saved = JSON.parse(localStorage.getItem(STORE)) || saved; } catch { /* storage is blocked: labels last until the page closes */ }
}

function keep() {
  try { localStorage.setItem(STORE, JSON.stringify(saved)); } catch { /* same */ }
}

function show() {
  const run = runs[index];
  const done = runs.filter((r) => saved.labels[keyOf(r)]).length;
  $("count").textContent = `Run ${index + 1} of ${runs.length}, ${done} labelled`;
  $("question").textContent = `“${run.question}”`;
  $("steps").replaceChildren(...run.trace.map((step) => {
    const item = document.createElement("li");
    const title = document.createElement("strong");
    const code = document.createElement("code");
    title.textContent = step.type === "tool" ? `Calls ${step.name}` : step.type === "answer" ? "Answers" : "Stops with an error";
    code.textContent = step.type === "tool" ? `${step.arguments}\n→ ${step.result}` : step.text || "(empty)";
    item.append(title, code);
    return item;
  }));
  for (const button of document.querySelectorAll("[data-label]")) {
    button.setAttribute("aria-pressed", String(saved.labels[keyOf(run)] === button.dataset.label));
  }
  $("back").disabled = index === 0;
  $("forward").disabled = index === runs.length - 1;
}

function download() {
  if (!$("name").value.trim()) {
    $("saved").textContent = "Enter your name first, so that the file says who made the labels.";
    $("name").focus();
    return;
  }
  const labels = runs.filter((r) => saved.labels[keyOf(r)])
    .map((r) => ({ config: r.config, task: r.task, repeat: r.repeat, label: saved.labels[keyOf(r)] }));
  if (!labels.length) {
    $("saved").textContent = "Label at least one run first.";
    return;
  }
  const file = new Blob([JSON.stringify({ labeler: saved.labeler, labels }, null, 1)], { type: "application/json" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(file);
  link.download = "labels.json";
  link.click();
  URL.revokeObjectURL(link.href);
  $("saved").textContent = `Saved ${labels.length} labels.`;
}

async function start() {
  try {
    const response = await fetch("data/label-sample.json");
    if (!response.ok) throw new Error(`the server answered ${response.status}`);
    runs = await response.json();
  } catch (error) {
    $("problem").hidden = false;
    $("problem").textContent = `The runs did not load (${error.message}). Reload the page, or run make demo.`;
    return;
  }
  restore();
  $("name").value = saved.labeler;
  $("name").addEventListener("input", (e) => { saved.labeler = e.target.value.trim(); keep(); });
  for (const button of document.querySelectorAll("[data-label]")) {
    button.addEventListener("click", () => { saved.labels[keyOf(runs[index])] = button.dataset.label; keep(); show(); });
  }
  $("back").addEventListener("click", () => { index -= 1; show(); });
  $("forward").addEventListener("click", () => { index += 1; show(); });
  $("save").addEventListener("click", download);
  $("app").hidden = false;
  show();
  $("main").setAttribute("aria-busy", "false");
}

start();
