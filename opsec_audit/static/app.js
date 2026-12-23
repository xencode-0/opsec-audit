"use strict";

const CHOICES = [["yes", "Yes"], ["partial", "Partly"], ["no", "No"], ["na", "N/A"]];
const SEVERITY = { critical: "Critical", serious: "Serious", warning: "Warning" };
const FORMATS = [["html", "HTML report"], ["markdown", "Markdown"], ["json", "JSON"]];

const state = { checklist: null, answers: {}, profile: "everyday", category: 0 };
const $ = (id) => document.getElementById(id);

/** Build an element. Text is always set as text, so nothing can be injected as markup. */
function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attributes)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (typeof value === "boolean") node.toggleAttribute(key, value);
    else node.setAttribute(key, value);
  }
  node.append(...children.filter((child) => child !== null));
  return node;
}

function meter(value, status) {
  const fill = el("i", { class: status });
  fill.style.width = `${value ?? 0}%`;
  return el("div", { class: "meter" }, fill);
}

function showError(message) {
  $("message").textContent = message;
  $("message").hidden = !message;
}

async function post(path) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ answers: state.answers, profile: state.profile }),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.error || "The request failed");
  }
  return response;
}

function download(blob, filename) {
  const url = URL.createObjectURL(blob);
  el("a", { href: url, download: filename }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/* Checklist */

const questionsIn = (category) => state.checklist.questions.filter((q) => q.category === category.id);
const answeredIn = (category) => questionsIn(category).filter((q) => state.answers[q.id]).length;

function renderRail() {
  const { categories, questions, profiles } = state.checklist;
  $("catnav").replaceChildren(...categories.map((category, index) =>
    el("li", {}, el("button", {
      type: "button",
      "aria-current": String(index === state.category),
      onclick: () => openCategory(index),
    }, category.name, el("span", { class: "count" }, `${answeredIn(category)}/${questionsIn(category).length}`)))));
  const answered = Object.keys(state.answers).length;
  $("progress").style.width = `${(100 * answered) / questions.length}%`;
  $("progress-text").textContent = `${answered} of ${questions.length} answered`;
  $("profile-summary").textContent = profiles.find((p) => p.id === state.profile).summary;
}

function renderQuestion(question) {
  const choices = CHOICES.map(([value, label]) =>
    el("label", {},
      el("input", {
        type: "radio",
        name: question.id,
        value,
        checked: state.answers[question.id] === value,
        onchange: () => { state.answers[question.id] = value; renderRail(); },
      }),
      el("span", {}, label)));
  return el("fieldset", { class: "question" },
    el("legend", { class: "visually-hidden" }, question.text),
    el("div", { class: "prompt" }, question.text),
    el("div", { class: "choices" }, ...choices),
    el("div", { class: "why" }, question.why,
      question.critical ? el("div", { class: "critical" }, "Critical control: a 'No' here limits the overall score.") : null));
}

function openCategory(index) {
  state.category = index;
  const category = state.checklist.categories[index];
  $("category-name").textContent = category.name;
  $("category-summary").textContent = category.summary;
  $("questions").replaceChildren(...questionsIn(category).map(renderQuestion));
  $("previous").disabled = index === 0;
  $("next").textContent = index === state.checklist.categories.length - 1 ? "See results" : "Next section";
  renderRail();
  window.scrollTo(0, 0);
}

/* Results */

function renderScore(result) {
  const facts = [
    ["Answered", `${result.answered} of ${result.total}`],
    ["Controls in place", String(result.strengths)],
    ["Weaknesses found", String(result.recommendations.length)],
    ["Profile", result.profile_name],
  ];
  return el("section", { class: "panel score", "aria-label": "Overall score" },
    el("div", { class: "value" }, String(result.score ?? "–"), el("small", {}, " / 100")),
    el("div", { class: `status ${result.status}` }, `${result.level} risk`),
    result.provisional ? el("p", { class: "notice warn" }, "Provisional: answer more questions for a dependable score.") : null,
    result.capped ? el("p", { class: "notice warn" }, "Capped at 69 because a critical control is missing.") : null,
    el("dl", { class: "facts" }, ...facts.flatMap(([name, value]) => [el("dt", {}, name), el("dd", {}, value)])));
}

function renderCategories(result) {
  return el("section", { class: "panel" },
    el("header", {}, el("h2", {}, "Score by area"), el("span", { class: "muted" }, "Higher is safer")),
    el("div", { class: "body" }, ...result.categories.map((category) =>
      el("div", { class: "catrow" },
        el("span", {}, category.name),
        meter(category.score, category.status),
        el("span", { class: "num" }, String(category.score ?? "–")),
        el("span", { class: `status ${category.status}` }, category.level)))));
}

function renderPaths(result) {
  return el("section", { class: "panel" },
    el("header", {}, el("h2", {}, "Combined risks"), el("span", { class: "muted" }, "Weaknesses that are worse together")),
    el("div", { class: "paths" }, ...result.attack_paths.map((path) =>
      el("div", { class: "path" },
        el("span", { class: `status ${path.severity}` }, SEVERITY[path.severity]),
        el("h3", {}, path.name),
        el("p", {}, path.description)))));
}

function renderRecommendations(result) {
  const items = result.recommendations.map((item, index) =>
    el("details", { open: index === 0 },
      el("summary", {},
        el("span", { class: "priority" }, item.priority),
        el("span", {}, item.fix),
        el("span", { class: "effort" }, `about ${item.effort} min`)),
      el("div", { class: "detail" }, item.why, el("ol", {}, ...item.steps.map((step) => el("li", {}, step))))));
  return el("section", { class: "panel recs" },
    el("header", {}, el("h2", {}, "Recommendations"), el("span", { class: "muted" }, "Most risk removed first")),
    items.length ? el("div", {}, ...items) : el("div", { class: "body muted" }, "No weaknesses were identified from your answers."));
}

async function exportReport(format) {
  try {
    const response = await post(`/api/report/${format}`);
    const filename = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition"))[1];
    download(await response.blob(), filename);
    showError("");
  } catch (error) {
    showError(error.message);
  }
}

async function renderResults() {
  const view = $("view-results");
  if (!Object.keys(state.answers).length) {
    view.replaceChildren(el("div", { class: "empty" },
      el("h1", {}, "No results yet"),
      el("p", { class: "muted" }, "Answer a few questions and your score will appear here."),
      el("button", { class: "button primary", onclick: () => showView("checklist") }, "Go to the checklist")));
    return;
  }
  const result = await (await post("/api/assess")).json();
  view.replaceChildren(
    el("div", { class: "results-head" }, el("h1", {}, "Your assessment"),
      ...FORMATS.map(([format, label]) => el("button", { class: "button", onclick: () => exportReport(format) }, label))),
    el("div", { class: "overview" }, renderScore(result), renderCategories(result)),
    ...(result.attack_paths.length ? [renderPaths(result)] : []),
    renderRecommendations(result));
}

async function showView(name) {
  for (const view of ["checklist", "results"]) {
    $(`view-${view}`).hidden = view !== name;
    $(`tab-${view}`).setAttribute("aria-selected", String(view === name));
  }
  try {
    if (name === "results") await renderResults();
    showError("");
  } catch (error) {
    showError(error.message);
  }
  window.scrollTo(0, 0);
}

/* Saving and loading */

function saveAnswers() {
  const content = JSON.stringify({ profile: state.profile, answers: state.answers }, null, 2);
  download(new Blob([content], { type: "application/json" }), "opsec-answers.json");
}

async function loadAnswers(file) {
  try {
    const saved = JSON.parse(await file.text());
    const previous = { answers: state.answers, profile: state.profile };
    state.answers = saved.answers ?? {};
    state.profile = saved.profile ?? "everyday";
    try {
      await post("/api/assess"); // the server validates the file
    } catch (error) {
      Object.assign(state, previous);
      throw error;
    }
    $("profile").value = state.profile;
    openCategory(state.category);
    await showView("results");
  } catch (error) {
    showError(`Could not load that file: ${error.message}`);
  }
}

async function start() {
  state.checklist = await (await fetch("/api/checklist")).json();
  $("profile").append(...state.checklist.profiles.map((p) => el("option", { value: p.id }, p.name)));
  $("profile").addEventListener("change", (event) => { state.profile = event.target.value; renderRail(); });
  $("previous").addEventListener("click", () => openCategory(state.category - 1));
  $("next").addEventListener("click", () => {
    if (state.category === state.checklist.categories.length - 1) showView("results");
    else openCategory(state.category + 1);
  });
  $("tab-checklist").addEventListener("click", () => showView("checklist"));
  $("tab-results").addEventListener("click", () => showView("results"));
  $("save").addEventListener("click", saveAnswers);
  $("load").addEventListener("click", () => $("file").click());
  $("file").addEventListener("change", (event) => {
    if (event.target.files[0]) loadAnswers(event.target.files[0]);
    event.target.value = "";
  });
  openCategory(0);
}

start().catch(() => showError("The checklist could not be loaded. Is the server still running?"));
