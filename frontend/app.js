"use strict";
const byId = id => document.getElementById(id);
const api = document.querySelector('meta[name="api"]').content;
const tabs = [...document.querySelectorAll(".tabs button")];
const editor = byId("description");
const drop = byId("drop");
const input = byId("patch");
const submit = byId("submit");
const buttonLabel = submit.firstChild;
let file, report, pending;

fetch(api + "/health", {signal: AbortSignal.timeout(10000)})
  .then(response => {
    if (!response.ok) throw Error();
    byId("status").textContent = "API online";
    byId("status").className = "ready";
  })
  .catch(() => { byId("status").textContent = "API unavailable"; });

function invalidate() {
  pending?.abort();
  pending = report = null;
  byId("results").hidden = true;
  byId("panel").replaceChildren();
  byId("warnings").replaceChildren();
  byId("error").textContent = "";
  submit.disabled = false;
  buttonLabel.textContent = "Analyze diff ";
  byId("count").textContent = editor.value.length.toLocaleString("en-US") + " / 10,000";
}

function select(candidate, sample = false) {
  invalidate();
  file = null;
  input.value = "";
  if (candidate) {
    if (!/\.(diff|patch)$/i.test(candidate.name)) byId("error").textContent = "Choose a .diff or .patch file.";
    else if (!candidate.size || candidate.size > 524288) byId("error").textContent = "Choose a nonempty diff up to 512 KiB.";
    else file = candidate;
  }
  byId("filename").textContent = file ? (sample ? "Sample · " : "") + file.name : "Drop your diff here";
  byId("browse").firstChild.textContent = file ? "Replace · " : "or ";
}

editor.oninput = invalidate;
input.onchange = () => select(input.files[0]);
drop.ondragover = event => { event.preventDefault(); drop.classList.add("over"); };
drop.ondragleave = () => drop.classList.remove("over");
drop.ondrop = event => {
  event.preventDefault();
  drop.classList.remove("over");
  const files = event.dataTransfer.files;
  select(files.length === 1 ? files[0] : null);
  if (files.length !== 1) byId("error").textContent = "Drop one patch at a time.";
};
byId("form").onreset = () => { editor.value = ""; select(null); };
byId("demo").onclick = () => {
  editor.value = "## Problem statement\nExpired sessions remain active.\n\n## Acceptance criteria\n- Check expiration in src/session.py\n- Add coverage in tests/test_session.py";
  const patch = "diff --git a/src/session.py b/src/session.py\n--- a/src/session.py\n+++ b/src/session.py\n@@ -1,2 +1,2 @@\n def active(session, now):\n-    return True\n+    return session.expires > now  \n";
  select(new File([patch], "session-expiry.diff"), true);
};

function add(parent, tag, text, style = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = style;
  parent.append(node);
  return node;
}

function view(index) {
  tabs.forEach((button, i) => button.setAttribute("aria-pressed", String(i === index)));
  const panel = byId("panel");
  panel.replaceChildren();
  if (index === 3) return add(panel, "pre", report.markdown);
  if (index && !report.issue) return add(panel, "p", "Add an issue description and analyze again.");
  if (index === 1) {
    for (const [key, value] of Object.entries(report.issue)) {
      add(panel, "h3", key.replaceAll("_", " "));
      add(panel, "p", (Array.isArray(value) ? value.join(" · ") : value) || "None extracted");
    }
    return;
  }
  const findings = index ? report.alignment.findings : report.review;
  if (!findings.length) add(panel, "p", "No findings from these checks.");
  for (const finding of findings) {
    const row = add(panel, "article", "");
    add(row, "b", finding.severity.toUpperCase() + " · " + (finding.rule_id || finding.category), finding.severity);
    add(row, "h3", finding.message);
    const path = finding.file_path || finding.issue_path || finding.changed_path;
    if (path) add(row, "code", path + (finding.line_number ? ":" + finding.line_number : ""));
    if (finding.requirement) add(row, "p", finding.requirement);
    add(row, "p", finding.evidence);
    add(row, "p", finding.explanation);
  }
}
tabs.forEach((tab, i) => { tab.onclick = () => view(i); });

byId("form").onsubmit = async event => {
  event.preventDefault();
  if (!file) {
    byId("error").textContent = "Select a Git diff or load the sample first.";
    input.focus();
    return;
  }
  invalidate();
  const controller = new AbortController();
  pending = controller;
  const timeout = setTimeout(() => controller.abort(), 60000);
  submit.disabled = true;
  buttonLabel.textContent = "Analyzing… ";
  const body = new FormData();
  body.append("diff", file);
  body.append("issue", editor.value);
  try {
    const response = await fetch(api + "/api/analyze", {method:"POST", body, signal:controller.signal});
    const data = await response.json();
    if (pending !== controller) return;
    if (!response.ok) {
      byId("error").textContent = typeof data.detail === "string" ? data.detail : "Check your file and issue.";
      return;
    }
    report = data;
    const stats = data.draft.summary;
    byId("stats").textContent = stats.changed_files + " files · +" + stats.additions + " / −" + stats.deletions;
    view(0);
    for (const warning of data.warnings) add(byId("warnings"), "li", warning);
    byId("results").hidden = false;
    byId("resultTitle").focus();
    byId("results").scrollIntoView({block:"start"});
  } catch {
    if (pending === controller) byId("error").textContent = "Could not complete analysis. Check the API connection and retry.";
  } finally {
    clearTimeout(timeout);
    if (pending === controller) {
      pending = null;
      submit.disabled = false;
      buttonLabel.textContent = "Analyze diff ";
    }
  }
};

function download(ext) {
  const markdown = ext === "md";
  const blob = new Blob([markdown ? report.markdown : JSON.stringify(report.draft, null, 2)],
    {type:markdown ? "text/markdown" : "application/json"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "pr-draft." + ext;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
byId("md").onclick = () => download("md");
byId("json").onclick = () => download("json");
