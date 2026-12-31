"use strict";
const MAX = 5000;
const EXAMPLE = {
  original: "The trial enrolled 125 patients between 3 March and 27 April 2024. Symptoms improved in most patients, and side effects were rare. Each session lasted roughly 25 minutes [7]. The team started the follow-up in May.",
  edited: "The trial enrolled 152 patients between 3 March and 27 April 2024. Symptoms improved in all patients, and side effects were rare. Each session lasted roughly 25 minutes [8]. The team began the follow-up in May.",
};
const $ = (id) => document.getElementById(id);
const fields = [$("original"), $("edited")];
let run = 0;

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function updateCounts() {
  for (const field of fields) {
    const length = [...field.value].length;
    const count = $(`${field.id}-count`);
    count.textContent = `${length.toLocaleString("en")} / ${MAX.toLocaleString("en")}`;
    count.classList.toggle("over", length > MAX);
  }
}

function showError(message) {
  $("results").replaceChildren(element("p", "error", message));
}

function passage(finding) {
  const node = element("p", "passage");
  for (const part of finding.segments) {
    if (part.kind === "same") {
      node.append(part.text);
      continue;
    }
    const mark = element(part.kind === "removed" ? "del" : "ins", "", part.text);
    if (part.kind === "added" && finding.level === "flag" && finding.change === "edited" && /\d/.test(part.text) && part.text.length < 40) {
      mark.className = "fact";
    }
    node.append(mark);
  }
  return node;
}

function reason(finding) {
  if (finding.change === "removed") return finding.level === "flag" ? "Fact removed" : "Sentence removed";
  if (finding.change === "added") return finding.level === "flag" ? "Fact added" : "Sentence added";
  return finding.level === "flag" ? "Fact changed" : "Wording changed";
}

function summary(flags, reviews) {
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  if (flags) return `${plural(flags, "sentence")} with a changed fact`;
  if (reviews) return `${plural(reviews, "sentence")} with changed wording`;
  return "No changes that need checking";
}

function showResults(data) {
  const flags = data.findings.filter((f) => f.level === "flag").length;
  const reviews = data.findings.length - flags;
  const proof = element("div", "proof");
  proof.append(element("h2", "", summary(flags, reviews)));
  let text = "The sentences match, apart from equivalent forms such as “25” and “twenty-five”. Read the rewrite yourself before you use it.";
  if (data.findings.length) {
    text = flags && reviews
      ? `Another ${reviews === 1 ? "sentence has" : `${reviews} sentences have`} changed wording. Those may be fine, so read them and decide.`
      : flags ? "Check each one against your original." : "The recognised numbers, dates and citations still match. Read each change and decide whether the meaning is the same.";
  } else if (data.decision !== "clear") {
    text = "The text changed in a way VeraProse can’t place in one sentence. Compare the two versions yourself.";
    proof.firstChild.textContent = "Compare these yourself";
  }
  proof.append(element("p", "summary", text));
  const list = element("ul", "findings");
  for (const finding of data.findings) {
    const item = element("li", `finding ${finding.level}`);
    item.append(element("p", "reason", reason(finding)), passage(finding));
    if (finding.notes.length) item.append(element("p", "notes", finding.notes.join(" ")));
    list.append(item);
  }
  proof.append(list);
  $("results").replaceChildren(proof);
}

async function check(scroll) {
  const [original, edited] = fields.map((f) => f.value);
  const empty = fields.find((f) => !f.value.trim());
  if (empty) {
    showError(empty.id === "original" ? "Paste your original text first." : "Paste the rewrite too, so there is something to compare.");
    empty.focus();
    return;
  }
  if (fields.some((f) => [...f.value].length > MAX)) {
    showError(`Use at most ${MAX.toLocaleString("en")} characters in each box. Try one section at a time.`);
    return;
  }
  const current = ++run;
  const button = $("check");
  button.disabled = true;
  button.textContent = "Checking…";
  $("results").setAttribute("aria-busy", "true");
  try {
    const response = await fetch("/api/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ original, edited }),
    });
    const data = await response.json().catch(() => null);
    if (current !== run) return;
    if (!response.ok || !data) {
      showError(typeof data?.detail === "string" ? data.detail : "The check didn’t finish. Try again, or use a shorter text.");
      return;
    }
    showResults(data);
    if (scroll) $("results").scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  } catch {
    if (current === run) showError("Couldn’t reach the server. Check your connection and try again.");
  } finally {
    if (current === run) {
      button.disabled = false;
      button.textContent = "Check the rewrite";
      $("results").setAttribute("aria-busy", "false");
    }
  }
}

function loadExample() {
  for (const field of fields) field.value = EXAMPLE[field.id];
  updateCounts();
  check(false);
}

$("form").addEventListener("submit", (event) => { event.preventDefault(); check(true); });
$("example").addEventListener("click", loadExample);
$("clear").addEventListener("click", () => {
  run += 1;
  for (const field of fields) field.value = "";
  $("results").replaceChildren();
  $("check").disabled = false;
  $("check").textContent = "Check the rewrite";
  updateCounts();
  fields[0].focus();
});
for (const field of fields) field.addEventListener("input", updateCounts);
loadExample();
