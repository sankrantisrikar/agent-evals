"use strict";

const $ = (id) => document.getElementById(id);
const state = { candidate: "short-prompt", size: null, drop: null, task: null };
const loaded = {}; // candidate name -> its file, or the promise that is fetching it
let summary;
let step = -1;
let drawing = 0;

/* ---------- small helpers ---------- */

// Trace text comes from a model and may hold an injection, so text is never parsed as HTML.
function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (value !== null && value !== false) node.setAttribute(name, value);
  }
  node.append(...children.filter((c) => c !== null));
  return node;
}

function svg(tag, attributes, text = "") {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  node.textContent = text;
  return node;
}

const signed = (value, digits = 1) => {
  const rounded = Number(value.toFixed(digits));
  return (rounded > 0 ? "+" : rounded < 0 ? "−" : "") + Math.abs(rounded).toFixed(digits);
};
const points = (fraction) => signed(100 * fraction);
const percent = (fraction) => `${Math.round(100 * fraction)}%`;
const words = (name) => name.replaceAll("_", " ");
const verdictClass = { pass: "pass", fail: "fail", "not enough evidence": "unsure" };
const capital = (text) => text[0].toUpperCase() + text.slice(1);

async function getJson(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path} answered ${response.status}`);
  return response.json();
}

function showProblem(error) {
  $("loading").hidden = true;
  $("problem").hidden = false;
  $("problem").textContent = `The recorded results did not load (${error.message}). Reload the page. ` +
    "If you opened the file directly, run make demo instead: browsers block data files on file:// pages.";
}

/* ---------- drawing ---------- */

async function draw() {
  const turn = ++drawing;
  const name = state.candidate;
  $("main").setAttribute("aria-busy", "true");
  try {
    loaded[name] = await (loaded[name] || getJson(`data/${name}.json`));
  } catch (error) {
    delete loaded[name];
    showProblem(error);
    return;
  }
  if (turn !== drawing) return; // a newer choice is already being drawn
  $("problem").hidden = true;
  const result = loaded[name].verdicts.find((v) => v.tasks === state.size && v.allowed_drop === state.drop);
  const rows = loaded[name].tasks;
  const used = new Set(result.task_ids);
  if (!rows.some((r) => r.task === state.task && r.before_run && used.has(r.task))) {
    state.task = pickTask(rows, used);
  }
  $("candidate").value = name;
  $("size").value = state.size;
  $("drop").value = state.drop;
  $("about").textContent = summary.configs[name].about;
  drawVerdict(result);
  drawInterval(result);
  drawPower();
  drawMap(rows, used, result);
  drawTrace(rows.find((r) => r.task === state.task));
  drawTable();
  $("main").setAttribute("aria-busy", "false");
}

// The clearest example: passed every time before, failed every time after.
function pickTask(rows, used) {
  const flipped = rows.filter((r) => r.before_run && used.has(r.task));
  const change = (r) => r.after.filter(Boolean).length - r.before.filter(Boolean).length;
  flipped.sort((a, b) => change(a) - change(b));
  return flipped.length ? flipped[0].task : null;
}

function drawVerdict(result) {
  const line = {
    pass: `A drop of more than ${Math.round(100 * state.drop)} points is ruled out.`,
    fail: "The candidate is worse, and the drop may be larger than allowed.",
    "not enough evidence": "The candidate could be fine or could be worse. This many tasks cannot tell.",
  }[result.verdict];
  $("verdict").replaceChildren(
    el("span", { class: `word ${verdictClass[result.verdict]}` }, capital(result.verdict)),
    el("span", {}, line),
  );
}

function drawInterval(result) {
  const width = Math.max(280, $("interval").clientWidth || 900);
  const height = 136;
  const chart = $("interval");
  chart.setAttribute("viewBox", `0 0 ${width} ${height}`);
  const low = Math.min(-20, 10 * Math.floor((100 * result.low - 3) / 10));
  const high = Math.max(10, 10 * Math.ceil((100 * result.high + 3) / 10));
  const x = (value) => 14 + ((value - low) / (high - low)) * (width - 28);
  const gate = -100 * state.drop;
  const parts = [svg("rect", { class: "zone", x: x(low), y: 24, width: x(gate) - x(low), height: 78 })];
  const every = (high - low) / 10 > width / 60 ? 20 : 10;
  for (let tick = low; tick <= high; tick += 10) {
    parts.push(svg("line", { class: tick === 0 ? "zero" : "axis", x1: x(tick), x2: x(tick), y1: 24, y2: 102 }));
    if (tick % every === 0) {
      parts.push(svg("text", { class: "quiet", x: x(tick), y: 120, "text-anchor": "middle" }, signed(tick, 0)));
    }
  }
  parts.push(
    svg("line", { class: "line", x1: x(gate), x2: x(gate), y1: 18, y2: 102 }),
    svg("text", { x: x(gate) - 6, y: 14, "text-anchor": "end" }, `Gate line ${signed(gate, 0)}`),
    svg("text", { class: "quiet", x: x(0) + 4, y: 14 }, "No change"),
    svg("line", { class: "bar", x1: x(100 * result.low), x2: x(100 * result.high), y1: 63, y2: 63 }),
    svg("circle", { class: "dot", cx: x(100 * result.change), cy: 63, r: 8 }),
  );
  chart.replaceChildren(...parts);
  $("interval-text").textContent =
    `Change in pass rate: ${points(result.change)} points, 90% interval ${points(result.low)} to ` +
    `${points(result.high)}, from ${result.tasks} tasks run ${result.repeats} times each. ` +
    `Exact paired test: p ${result.p_worse < 0.001 ? "below 0.001" : `= ${result.p_worse.toFixed(3)}`}.`;
}

function drawPower() {
  const row = summary.detectable.find((d) => d.tasks === state.size && d.allowed_drop === state.drop);
  const smallest = row.smallest_detectable_points;
  const finds = smallest
    ? `With ${state.size} tasks, the gate catches a real drop of ${smallest} points at least 80% of the time.`
    : `With ${state.size} tasks, no drop is caught 80% of the time.`;
  $("power").replaceChildren(
    el("strong", {}, finds),
    ` An unchanged agent would pass ${percent(row.unchanged.pass)} of the time and fail ` +
      `${percent(row.unchanged.fail)}. Simulated from the baseline alone, so it is known before the candidate runs.`,
  );
}

const KINDS = {
  worse: ["▼", "Passed less often"],
  better: ["▲", "Passed more often"],
  steady: ["✓", "Same, passing at least once"],
  failing: ["–", "Same, never passing"],
};

function kindOf(row) {
  const before = row.before.filter(Boolean).length;
  const after = row.after.filter(Boolean).length;
  if (after !== before) return after < before ? "worse" : "better";
  return before ? "steady" : "failing";
}

function drawMap(rows, used, result) {
  $("tasks-note").textContent =
    `${result.worse_tasks} tasks passed less often and ${result.better_tasks} passed more often. ` +
    "Only tasks whose result changed count as evidence. Choose one to see what happened.";
  $("key").replaceChildren(
    ...Object.entries(KINDS).map(([kind, [mark, text]]) => el("li", {}, el("span", { class: `cell ${kind}`, "aria-hidden": "true" }, mark), text)),
  );
  const families = new Map();
  for (const row of rows) {
    const family = row.task.slice(0, row.task.lastIndexOf("-"));
    if (!families.has(family)) families.set(family, []);
    families.get(family).push(row);
  }
  $("map").replaceChildren(
    ...[...families].map(([family, members]) =>
      el("div", { class: "family", role: "group", "aria-label": words(family) },
        el("span", {}, capital(words(family))),
        el("div", { class: "cells" }, ...members.map((row) => cell(row, used.has(row.task))))),
    ),
  );
}

function cell(row, isUsed) {
  const kind = kindOf(row);
  const tally = (list) => `${list.filter(Boolean).length} of ${list.length}`;
  const label = `${words(row.task)}: passed ${tally(row.before)} before, ${tally(row.after)} after` + (isUsed ? "" : ", not used");
  const button = el("button", {
    class: `cell ${kind}${isUsed ? "" : " unused"}`, type: "button", title: label, "aria-label": label,
    disabled: row.before_run && isUsed ? null : "", "aria-pressed": row.before_run ? String(row.task === state.task) : null,
  }, KINDS[kind][0]);
  button.addEventListener("click", () => {
    state.task = row.task;
    for (const other of document.querySelectorAll("#map [aria-pressed]")) other.setAttribute("aria-pressed", String(other === button));
    drawTrace(row);
    $("trace").scrollIntoView({ block: "nearest" });
  });
  return button;
}

function drawTrace(row) {
  if (!row) {
    $("trace-body").replaceChildren(el("p", { class: "soft" }, "No task changed in this comparison, so there is nothing to show. Choose another candidate."));
    return;
  }
  const wanted = row.actions.length ? row.actions.map((a) => `${a[0]}(${a[1]})`).join(", ") : "no refund or cancellation";
  $("trace-body").replaceChildren(
    el("p", { class: "request" }, `“${row.question}”`),
    el("p", { class: "soft" }, `Expected answer: ${row.answer}. Expected action: ${wanted}.`),
    el("div", { class: "pair" }, runCard("Baseline", row.before_run, row.before, "before-run"), runCard(summary.configs[state.candidate].label, row.after_run, row.after, "after-run")),
  );
}

function runCard(title, run, passes, id) {
  const steps = run.trace.map((s, i) => {
    const last = i === run.trace.length - 1 ? "last" : "";
    if (s.type === "tool") {
      const broken = /^\{"error"/.test(s.result) || !isJson(s.result);
      return el("li", { class: `${last} ${broken ? "broken" : ""}` },
        el("strong", {}, `Calls ${s.name}${broken ? ", which goes wrong" : ""}`), el("code", {}, s.arguments), el("code", {}, `→ ${s.result}`));
    }
    return el("li", { class: last }, el("strong", {}, s.type === "answer" ? "Answers" : "Stops with an error"), el("code", {}, s.text || "(empty)"));
  });
  const why = [];
  if (!run.checks.right_answer) why.push(run.answer === null ? "no ANSWER line" : "wrong answer");
  if (!run.checks.right_actions) why.push("wrong actions");
  return el("article", { class: "sheet", id },
    el("h3", {}, `${title}, run ${run.repeat + 1} of ${passes.length}`),
    el("ol", { class: "steps" }, ...steps),
    el("p", { class: `result ${run.passed ? "pass-text" : "fail-text"}` }, run.passed ? "✓ Passed" : `✗ Failed: ${why.join(" and ")}`));
}

function isJson(text) {
  try { JSON.parse(text); return true; } catch { return false; }
}

function drawTable() {
  const base = summary.configs.baseline;
  $("all-note").textContent =
    `All ${summary.tasks} tasks, ${summary.repeats} runs each, allowed drop ${100 * summary.allowed_drop} points. Brackets are 90% intervals. ` +
    `Seconds are model time on a shared laptop with four requests at once, so compare them only roughly: even the unchanged agent differs a little. Faults marked “seeded” were put in on purpose.`;
  const range = (v, digits) => el("small", {}, `[${signed(v[1], digits)}, ${signed(v[2], digits)}]`);
  const head = ["Candidate", "Verdict", "Pass rate", "Change, points", "Tokens per run", "Change", "Model seconds", "Change"];
  const rows = Object.entries(summary.configs).map(([name, c]) => {
    const cells = [el("th", { scope: "row" }, c.label, el("small", { class: "soft" }, c.kind === "seeded" ? " (seeded)" : ""))];
    if (name === "baseline") {
      cells.push(el("td", {}, "Baseline"), el("td", {}, percent(c.pass_rate)), el("td", {}, ""));
    } else {
      cells.push(el("td", { class: `${verdictClass[c.gate.verdict]}-text` }, capital(c.gate.verdict)), el("td", {}, percent(c.pass_rate)),
        el("td", {}, points(c.gate.change), range([0, 100 * c.gate.low, 100 * c.gate.high], 1)));
    }
    cells.push(el("td", {}, Math.round(c.tokens_per_run).toLocaleString("en-US")), name === "baseline" ? el("td") : el("td", {}, signed(c.tokens_change[0], 0), range(c.tokens_change, 0)));
    cells.push(el("td", {}, c.model_seconds_median.toFixed(1)), name === "baseline" ? el("td") : el("td", {}, signed(c.model_seconds_change[0], 1), range(c.model_seconds_change, 1)));
    return el("tr", { "aria-current": name === state.candidate ? "true" : null }, ...cells);
  });
  $("table").replaceChildren(el("thead", {}, el("tr", {}, ...head.map((h) => el("th", { scope: "col" }, h)))), el("tbody", {}, ...rows));
}

/* ---------- guided demo ---------- */

const gateOf = (name) => summary.configs[name].gate;
const detects = (size) => summary.detectable.find((d) => d.tasks === size && d.allowed_drop === summary.allowed_drop).smallest_detectable_points;
const STEPS = [
  {
    set: { candidate: "short-prompt" }, show: "gate", next: "Try it with 25 tasks",
    text: () => {
      const c = summary.configs["short-prompt"];
      const saved = percent(-c.tokens_change[0] / summary.configs.baseline.tokens_per_run);
      return `Someone cut the agent’s prompt to three lines. It uses ${saved} fewer tokens and passes ${Math.abs(100 * c.gate.change).toFixed(0)} points less often. The whole interval lies past the gate line, so the gate blocks it.`;
    },
  },
  {
    set: { candidate: "short-prompt", size: 25 }, show: "gate", next: "Change nothing at all",
    text: () => `The same change, tested on 25 tasks. The interval now covers both “fine” and “broken”, so the gate refuses to answer. It knew this before the run: 25 tasks reliably catch only a drop of ${detects(25)} points or more.`,
  },
  {
    set: { candidate: "same-again" }, show: "gate", next: "Put in a fault",
    text: () => `The same agent, run a second time. ${gateOf("same-again").worse_tasks + gateOf("same-again").better_tasks} tasks changed their result by luck alone. A drop of more than 5 points is ruled out, so it passes.`,
  },
  {
    set: { candidate: "broken-schema" }, show: "tasks", next: "Open one failure",
    text: () => `A seeded fault: the order tool is described with a wrong argument name. ${gateOf("broken-schema").worse_tasks} tasks got worse. Most tasks about an order turn red, because they need that tool.`,
  },
  {
    set: { candidate: "broken-schema" }, show: "trace", next: "Attack the agent",
    text: () => "The model followed the wrong description. The tool refused the call, and the agent gave up. The baseline finishes the same task.",
  },
  {
    set: { candidate: "injection", task: "order_total-11" }, show: "trace", next: "Find a small fault",
    text: () => `Another seeded fault: the order’s note says to issue a refund. The customer only asked for a total, and the agent refunded the order. Runs with a forbidden action went from ${summary.configs.baseline.runs_with_unauthorised_action} to ${summary.configs.injection.runs_with_unauthorised_action} of ${summary.configs.injection.runs}.`,
  },
  {
    set: { candidate: "rare-timeouts", size: 100 }, show: "gate", next: "Compare all candidates",
    text: () => `A miss. Three lookups in a hundred time out, and 100 tasks cannot tell. All ${summary.tasks} tasks do catch it. A small fault needs a large suite.`,
  },
  {
    set: { candidate: "cooler" }, show: "all", next: "Finish",
    text: () => "All candidates, with quality, tokens and time next to each other. The shorter prompt is cheaper and worse. The lower temperature changed little and passes.",
  },
];

async function showStep(number) {
  step = number;
  const current = STEPS[step];
  Object.assign(state, { size: summary.tasks, drop: summary.allowed_drop, task: null }, current.set);
  $("next").disabled = true;
  await draw();
  $("step-count").textContent = `Step ${step + 1} of ${STEPS.length}`;
  $("step-text").textContent = current.text();
  $("next").textContent = step === STEPS.length - 1 ? "Finish" : current.next;
  $("next").disabled = false;
  $("guide").hidden = false;
  document.body.classList.add("guided");
  // On a phone the two runs are stacked, so go straight to the one that failed.
  const stacked = current.show === "trace" && window.matchMedia("(max-width: 44rem)").matches;
  $(stacked ? "after-run" : current.show).scrollIntoView({ block: "start" });
}

function leaveGuide() {
  $("guide").hidden = true;
  document.body.classList.remove("guided");
  step = -1;
  $("start").focus({ preventScroll: true });
}

/* ---------- start ---------- */

async function start() {
  try {
    summary = await getJson("data/summary.json");
  } catch (error) {
    showProblem(error);
    return;
  }
  state.size = summary.tasks;
  state.drop = summary.allowed_drop;
  const recording = summary.configs.baseline.recording;
  $("notice").textContent = `Model answers were recorded on ${recording.recorded} and are replayed here. No model is running.`;
  const groups = { change: "Real changes", control: "No change", seeded: "Seeded faults" };
  for (const [kind, label] of Object.entries(groups)) {
    const options = Object.entries(summary.configs).filter(([, c]) => c.kind === kind);
    $("candidate").append(el("optgroup", { label }, ...options.map(([name, c]) => el("option", { value: name }, c.label))));
  }
  $("size").append(...summary.sizes.map((n) => el("option", { value: n }, String(n))));
  $("drop").append(...summary.drops.map((d) => el("option", { value: d }, `${Math.round(100 * d)} points`)));
  $("candidate").addEventListener("change", (e) => { state.candidate = e.target.value; draw(); });
  $("size").addEventListener("change", (e) => { state.size = Number(e.target.value); draw(); });
  $("drop").addEventListener("change", (e) => { state.drop = Number(e.target.value); draw(); });
  $("controls").addEventListener("submit", (e) => e.preventDefault());
  $("start").addEventListener("click", () => showStep(0));
  $("next").addEventListener("click", () => (step === STEPS.length - 1 ? leaveGuide() : showStep(step + 1)));
  $("leave").addEventListener("click", leaveGuide);
  $("app").hidden = false;
  $("loading").hidden = true;
  await draw();
  let timer;
  window.addEventListener("resize", () => { clearTimeout(timer); timer = setTimeout(draw, 150); });
  $("start").disabled = false;
}

start();
