"use strict";

const byId = id => document.getElementById(id);
const api = document.querySelector('meta[name="api"]').content;
const editor = byId("description");
const titleInput = byId("title");
const drop = byId("drop");
const input = byId("patch");
const submit = byId("submit");
const panel = byId("panel");
const tabs = [...document.querySelectorAll(".tabs button")];
const motion = matchMedia("(prefers-reduced-motion: reduce)");
let file, report, pending, toastTimer;

function add(parent, tag, text, style = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = style;
  parent.append(node);
  return node;
}

function icon(parent, name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const use = document.createElementNS(ns, "use");
  svg.setAttribute("aria-hidden", "true");
  use.setAttribute("href", "assets/icons.svg#" + name);
  svg.append(use);
  parent.append(svg);
}

function notify(message) {
  clearTimeout(toastTimer);
  byId("toast").textContent = message;
  toastTimer = setTimeout(() => { byId("toast").textContent = ""; }, 2800);
}

function online(ready) {
  byId("status").textContent = ready ? "API online" : "API unavailable";
  byId("status").classList.toggle("ready", ready);
}

byId("docs").href = api + "/docs";
fetch(api + "/health", {signal: AbortSignal.timeout(10000)})
  .then(async response => online(response.ok && (await response.json()).status === "ok"))
  .catch(() => { if (!report) online(false); });

// A blank line keeps the optional title separate from Markdown section labels.
// The server accepts one issue body and decides which content to extract.
function issueBody() {
  const title = titleInput.value.trim();
  return title ? title + (editor.value ? "\n\n" + editor.value : "") : editor.value;
}

function busy(value) {
  submit.disabled = value;
  submit.querySelector("span").textContent = value ? "Analyzing…" : "Analyze diff";
  byId("progress").hidden = !value;
  byId("form").setAttribute("aria-busy", String(value));
}

function invalidate() {
  pending?.abort();
  pending = report = null;
  busy(false);
  byId("results").hidden = true;
  panel.replaceChildren();
  byId("warnings").replaceChildren();
  const count = Array.from(issueBody()).length;
  byId("count").textContent = count.toLocaleString("en-US") + " / 10,000";
  byId("error").textContent = count > 10000 ? "Keep the combined issue within 10,000 characters." : "";
}

function select(candidate, sample = false) {
  invalidate();
  file = null;
  input.value = "";
  const preview = byId("preview");
  preview.open = false;
  preview.querySelector("pre").textContent = "";
  if (candidate) {
    if (!/\.(diff|patch)$/i.test(candidate.name)) byId("error").textContent = "Choose a .diff or .patch file.";
    else if (!candidate.size || candidate.size > 524288) byId("error").textContent = "Choose a nonempty diff up to 512 KiB.";
    else file = candidate;
  }
  drop.hidden = Boolean(file);
  byId("selected").hidden = !file;
  byId("fileName").textContent = file ? (sample ? "Sample · " : "") + file.name : "";
  byId("size").textContent = file ? file.size.toLocaleString("en-US") + " bytes" : "";
}

byId("preview").ontoggle = async event => {
  const preview = event.currentTarget;
  const selected = file;
  const pre = preview.querySelector("pre");
  pre.textContent = "";
  if (preview.open && selected) {
    const text = await selected.slice(0,4096).text().catch(() => "Preview unavailable.");
    if (selected === file && preview.open) pre.textContent = text;
  }
};
byId("remove").onclick = () => { select(null); input.focus(); };
byId("replace").onclick = () => input.click();
editor.oninput = titleInput.oninput = invalidate;
input.onchange = () => { select(input.files[0]); if (file) byId("remove").focus(); };
drop.ondragover = event => { event.preventDefault(); drop.classList.add("over"); };
drop.ondragleave = () => drop.classList.remove("over");
drop.ondrop = event => {
  event.preventDefault();
  drop.classList.remove("over");
  const files = event.dataTransfer.files;
  select(files.length === 1 ? files[0] : null);
  if (files.length !== 1) byId("error").textContent = "Drop one patch at a time.";
};
byId("form").onreset = () => {
  titleInput.value = editor.value = "";
  select(null);
  notify("Workspace reset");
};
const example = "## Problem statement\nExpired sessions remain active.\n\n## Acceptance criteria\n- Check expiration in src/session.py\n- Add coverage in tests/test_session.py";
byId("example").onclick = () => { editor.value = example; invalidate(); editor.focus(); };
byId("demo").onclick = () => {
  titleInput.value = "Fix session expiry";
  editor.value = example;
  const patch = "diff --git a/src/session.py b/src/session.py\n--- a/src/session.py\n+++ b/src/session.py\n@@ -1,2 +1,2 @@\n def active(session, now):\n-    return True\n+    return session.expires > now  \n";
  select(new File([patch], "session-expiry.diff"), true);
};

function overview() {
  const metrics = add(panel, "div", "", "metrics");
  const draft = report.draft.pr_draft;
  for (const [label, value] of [
    ["Changed files", report.draft.summary.changed_files],
    ["Review findings", report.review.length],
    ["Alignment findings", report.alignment?.findings.length ?? "No issue"],
    ["Draft format", "JSON v" + report.draft.schema_version]
  ]) {
    const card = add(metrics, "article", "");
    add(card, "small", label);
    add(card, "b", value);
  }
  add(panel, "h3", "Changed files");
  for (const item of draft.files) {
    const line = add(panel, "section", "");
    const path = item.old_path && item.new_path && item.old_path !== item.new_path
      ? item.old_path + " → " + item.new_path : item.new_path || item.old_path;
    add(line, "code", path || "Path unavailable");
    add(line, "p", item.change_type + " · +" + item.additions + " / −" + item.deletions);
  }
}

function findings(items) {
  if (!items.length) add(panel, "p", "No findings from these checks.");
  for (const item of items) {
    const row = add(panel, "details", "");
    const summary = add(row, "summary", "");
    add(summary, "span", item.severity, "level " + item.severity);
    add(summary, "strong", item.message);
    icon(summary, "chevron-down");
    add(row, "code", item.rule_id || item.category);
    const paths = new Set([item.file_path, item.issue_path, item.changed_path].filter(Boolean));
    if (paths.size) add(row, "p", [...paths].join(" → ") + (item.line_number ? ":" + item.line_number : ""));
    for (const field of ["requirement", "evidence", "explanation", "recommendation"]) {
      if (item[field]) add(row, "p", item[field]);
    }
  }
}

function draftView(json) {
  const text = json ? JSON.stringify(report.draft, null, 2) : report.markdown;
  const line = add(panel, "div", "", "command");
  add(line, "h3", json ? "Draft JSON" : "Markdown source");
  const button = add(line, "button", "Copy");
  icon(button, "copy");
  button.onclick = () => copy(button, text);
  const pre = add(panel, "pre", "");
  if (!json) {
    pre.textContent = text;
    return;
  }
  // Color JSON keys using text nodes only. Keep very large reports lightweight.
  if (text.length > 80000) pre.textContent = text;
  else for (const part of text.split(/("[a-z_]+": )/g)) {
    if (part.endsWith('": ')) add(pre, "span", part, "json-key");
    else pre.append(part);
  }
}

function indicator(tab) {
  const bar = tab.parentElement;
  bar.style.setProperty("--left", tab.offsetLeft + "px");
  bar.style.setProperty("--width", tab.offsetWidth + "px");
}
function view(index) {
  tabs.forEach((tab, i) => {
    tab.setAttribute("aria-selected", String(i === index));
    tab.tabIndex = i === index ? 0 : -1;
  });
  indicator(tabs[index]);
  panel.setAttribute("aria-labelledby", tabs[index].id);
  panel.replaceChildren();
  if (!index) return overview();
  if (index === 1) return findings(report.review);
  if (index >= 4) return draftView(index === 5);
  if (!report.issue) return add(panel, "p", "Add issue context and analyze again.");
  if (index === 2) {
    for (const [key, value] of Object.entries(report.issue)) {
      const section = add(panel, "section", "");
      add(section, "h3", key.replaceAll("_", " "));
      add(section, "p", (Array.isArray(value) ? value.join("\n") : value) || "None extracted");
    }
  } else {
    for (const warning of report.alignment.warnings) add(panel, "p", warning);
    findings(report.alignment.findings);
  }
}

tabs.forEach((tab, index) => {
  tab.onclick = () => view(index);
  tab.onkeydown = event => {
    const target = {ArrowRight:index + 1, ArrowLeft:index - 1, Home:0, End:tabs.length - 1}[event.key];
    if (target === undefined) return;
    event.preventDefault();
    const next = (target + tabs.length) % tabs.length;
    tabs[next].focus();
    view(next);
  };
});
new ResizeObserver(() => {
  if (report) indicator(tabs.find(tab => tab.tabIndex === 0));
}).observe(document.querySelector(".tabs"));

byId("form").onsubmit = async event => {
  event.preventDefault();
  if (!file) {
    byId("error").textContent = "Select a Git diff or load the sample first.";
    input.focus();
    return;
  }
  invalidate();
  if (byId("error").textContent) return;
  const controller = new AbortController();
  pending = controller;
  const timeout = setTimeout(() => controller.abort(), 60000);
  busy(true);
  const body = new FormData();
  body.append("diff", file);
  body.append("issue", issueBody());
  try {
    const response = await fetch(api + "/api/analyze", {method:"POST", body, signal:controller.signal});
    const data = await response.json();
    if (pending !== controller) return;
    if (!response.ok) {
      byId("error").textContent = typeof data.detail === "string" ? data.detail : "Check your file and issue.";
      return;
    }
    online(true);
    report = data;
    const stats = data.draft.summary;
    byId("stats").textContent = "+" + stats.additions + " / −" + stats.deletions;
    for (const warning of data.warnings) add(byId("warnings"), "li", warning);
    byId("results").hidden = false;
    document.querySelector(".tabs").scrollLeft = 0;
    view(0);
    byId("resultTitle").focus({preventScroll:true});
    byId("results").scrollIntoView({block:"start"});
  } catch {
    if (pending === controller) {
      byId("error").textContent = controller.signal.aborted ?
        "The request timed out. The server may be waking up. Try again." :
        "Could not complete analysis. Check the API connection and retry.";
    }
  } finally {
    clearTimeout(timeout);
    if (pending === controller) {
      pending = null;
      busy(false);
    }
  }
};

async function copy(button, text) {
  try {
    await navigator.clipboard.writeText(text);
    notify("Copied to clipboard");
    const use = button.querySelector("use");
    button.classList.add("success");
    use.setAttribute("href", "assets/icons.svg#check");
    setTimeout(() => {
      use.setAttribute("href", "assets/icons.svg#copy");
      button.classList.remove("success");
    }, 1600);
  } catch {
    notify("Clipboard unavailable. Select and copy the text manually.");
  }
}
document.querySelectorAll(".terminal button").forEach(button => {
  button.onclick = () => copy(button, button.previousElementSibling.textContent);
});

function download(ext) {
  const markdown = ext === "md";
  const blob = new Blob([markdown ? report.markdown : JSON.stringify(report.draft, null, 2)],
    {type:markdown ? "text/markdown" : "application/json"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "pr-draft." + ext;
  a.click();
  notify("Download requested · " + a.download);
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
byId("md").onclick = () => download("md");
byId("json").onclick = () => download("json");

const menu = byId("menu");
const links = byId("links");
function drawer(open) {
  links.classList.toggle("open", open);
  menu.setAttribute("aria-expanded", String(open));
  menu.querySelector("use").setAttribute("href", "assets/icons.svg#" + (open ? "x" : "menu"));
  if (open) links.querySelector("a").focus();
}
menu.onclick = () => drawer(!links.classList.contains("open"));
document.addEventListener("click", event => {
  if (links.classList.contains("open") && !menu.contains(event.target)) drawer(false);
});
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && links.classList.contains("open")) {
    drawer(false);
    menu.focus();
  }
});
const header = document.querySelector("header");
header.addEventListener("focusout", event => {
  if (event.relatedTarget && !header.contains(event.relatedTarget)) drawer(false);
});
window.addEventListener("scroll", () => header.classList.toggle("scrolled", scrollY > 12), {passive:true});
const navObserver = new IntersectionObserver(entries => {
  for (const entry of entries) {
    const link = links.querySelector('a[href="#' + entry.target.id + '"]');
    if (entry.isIntersecting) link.setAttribute("aria-current","location");
    else link.removeAttribute("aria-current");
  }
}, {rootMargin:"-15% 0px -55%"});
for (const id of ["features","how"]) navObserver.observe(byId(id));

const reveal = new IntersectionObserver(entries => {
  for (const entry of entries) if (entry.isIntersecting) {
    entry.target.classList.add("shown");
    reveal.unobserve(entry.target);
  }
});
document.querySelectorAll(".reveal").forEach((item,index) => {
  if (index < 6) item.style.setProperty("--delay", (index % 3) * 65 + "ms");
  reveal.observe(item);
});
const stages = document.querySelectorAll(".flow button");
stages.forEach(stage => {
  stage.setAttribute("aria-label", stage.nextElementSibling.textContent);
  stage.onclick = () => stages.forEach(other => other.setAttribute("aria-pressed", String(other === stage)));
});
if (matchMedia("(hover:hover) and (pointer:fine)").matches) {
  document.querySelectorAll(".features article,#start").forEach(item => {
    item.onpointermove = event => {
      if (motion.matches) return;
      const rect = item.getBoundingClientRect();
      const x = event.clientX - rect.left, y = event.clientY - rect.top;
      if (item.id === "start") {
        item.style.setProperty("--dx", (x / rect.width - .5) * 6 + "px");
        item.style.setProperty("--dy", (y / rect.height - .5) * 6 + "px");
      } else {
        item.style.setProperty("--x", x + "px");
        item.style.setProperty("--y", y + "px");
      }
    };
    item.onpointerleave = () => {
      for (const prop of ["--x","--y","--dx","--dy"]) item.style.removeProperty(prop);
    };
  });
}
