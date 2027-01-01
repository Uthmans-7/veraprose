"use strict";
const LIMITS = { source: 2000, original: 5000, edited: 5000 };
const EXAMPLE = {
  original: "The trial enrolled 125 patients between 3 March and 27 April 2024. Symptoms improved in most patients, and side effects were rare. Each session lasted roughly 25 minutes [7]. The team started the follow-up in May.",
  edited: "The trial enrolled 152 patients between 3 March and 27 April 2024. Symptoms improved in all patients, and side effects were rare. Each session lasted roughly 25 minutes [8]. The team began the follow-up in May.",
};
const $ = (id) => document.getElementById(id);
const fields = [$("original"), $("edited")];
const source = $("source");
const RANK = { fact_changed: 0, meaning_changed: 1, reworded: 2 };
const number = (n) => n.toLocaleString("en");
let run = 0;

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

const tooLong = (field) => [...field.value].length > LIMITS[field.id];

function updateCounts() {
  for (const field of [source, ...fields]) {
    const count = $(`${field.id}-count`);
    count.textContent = `${number([...field.value].length)} / ${number(LIMITS[field.id])}`;
    count.classList.toggle("over", tooLong(field));
  }
}

function showError(message) {
  const node = element("p", "error", message);
  node.setAttribute("role", "alert");
  $("results").replaceChildren(node);
}

function passage(finding) {
  const node = element("p", "passage");
  for (const part of finding.segments) {
    if (part.kind === "same") {
      node.append(part.text);
      continue;
    }
    const mark = element(part.kind === "removed" ? "del" : "ins", "", part.text);
    if (part.kind === "added" && finding.level === "fact_changed" && finding.change === "edited" && /\d/.test(part.text) && part.text.length < 40) {
      mark.className = "fact";
    }
    node.append(mark);
  }
  return node;
}

function reason(finding) {
  const fact = finding.level === "fact_changed";
  if (finding.change === "removed") return fact ? "Fact removed" : "Sentence removed";
  if (finding.change === "added") return fact ? "Fact added" : "Sentence added";
  if (fact) return "Fact changed";
  return finding.level === "meaning_changed" ? "Meaning may have changed" : "Reworded";
}

function findingItem(finding) {
  const item = element("li", `finding ${finding.level}`);
  item.append(element("p", "reason", reason(finding)), passage(finding));
  const notes = finding.notes.length ? finding.notes : ["No known problem found. Compare it yourself."];
  item.append(element("p", "notes", notes.join(" ")));
  return item;
}

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

function summary(findings) {
  const facts = findings.filter((f) => f.level === "fact_changed").length;
  const meanings = findings.filter((f) => f.level === "meaning_changed").length;
  if (facts) return `${plural(facts, "sentence")} with a changed fact`;
  if (meanings) return `${plural(meanings, "sentence")} that may mean something else`;
  if (findings.length) return `${plural(findings.length, "reworded sentence")}`;
  return "No changes that need checking";
}

function showResults(data) {
  const proof = element("div", "proof");
  const heading = element("h2", "", summary(data.findings));
  let text = "The sentences match, apart from equivalent forms such as “25” and “twenty-five”. Read the rewrite yourself before you use it.";
  if (data.findings.length) {
    text = "The most serious changes come first. Read each one against your original.";
  } else if (data.decision !== "clear") {
    heading.textContent = "Compare these yourself";
    text = "The text changed in a way VeraProse can’t place in one sentence.";
  }
  const list = element("ul", "findings");
  list.append(...data.findings.map(findingItem));
  proof.append(heading, element("p", "summary", text), list);
  $("results").replaceChildren(proof);
}

// Join the chosen version of every unit. A gap is only missing at the end.
function pieces(units) {
  const chosen = units
    .map((unit, index) => ({ unit, index, text: unit.keep ? unit.edited : unit.original }))
    .filter((piece) => piece.text);
  return chosen.map((piece, i) => ({ ...piece, gap: i === chosen.length - 1 ? "" : piece.unit.gap || " " }));
}

function showRewrite(data, saved) {
  const units = data.units.map((unit) => ({
    ...unit,
    keep: !unit.finding || unit.finding.level === "reworded",
  }));
  const changed = units.map((unit, index) => ({ unit, index })).filter(({ unit }) => unit.finding);
  const risky = changed.filter(({ unit }) => unit.finding.level !== "reworded").length;
  const proof = element("div", "proof");
  const final = element("p", "final");
  const copy = element("button", "primary", "Copy text");
  copy.type = "button";
  const copied = element("span", "", "");
  copied.setAttribute("role", "status");

  function draw() {
    final.replaceChildren();
    for (const { unit, index, text, gap } of pieces(units)) {
      if (unit.finding) {
        const link = element("a", "", text);
        link.href = `#change-${index}`;
        link.classList.toggle("risky", unit.finding.level !== "reworded");
        link.classList.toggle("undone", !unit.keep);
        final.append(link, gap);
      } else {
        final.append(text + gap);
      }
    }
    copied.textContent = "";
  }

  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(pieces(units).map((p) => p.text + p.gap).join(""));
      copied.textContent = "Copied.";
    } catch {
      getSelection().selectAllChildren(final);
      copied.textContent = "Your browser blocked copying. The text is selected, so copy it from there.";
    }
  });

  let text = "Nothing needed rewriting, so this is your original text.";
  if (changed.length) {
    text = risky
      ? `${plural(risky, "risky change")} ${risky === 1 ? "was" : "were"} left as your original. Underlined sentences link to the change.`
      : "No known problems found, but compare each change yourself. Underlined sentences link to the change.";
  }
  proof.append(element("h2", "", saved ? "Your version (saved example)" : "Your version"), element("p", "summary", text), final);
  const row = element("div", "copy");
  row.append(copy, copied);
  proof.append(row);
  if (changed.length) {
    proof.append(element("h2", "changes-head", plural(changed.length, "change")));
    const list = element("ul", "findings");
    changed.sort((a, b) => RANK[a.unit.finding.level] - RANK[b.unit.finding.level] || a.index - b.index);
    for (const { unit, index } of changed) {
      const item = findingItem(unit.finding);
      item.id = `change-${index}`;
      const choice = element("fieldset", "choice");
      choice.append(element("legend", "", "Which version do you want?"));
      for (const [keep, label] of [[true, "Keep the change"], [false, "Undo it"]]) {
        const input = element("input");
        input.type = "radio";
        input.name = `choice-${index}`;
        input.checked = unit.keep === keep;
        input.addEventListener("change", () => { unit.keep = keep; draw(); });
        const wrap = element("label");
        wrap.append(input, label);
        choice.append(wrap);
      }
      item.append(choice);
      list.append(item);
    }
    proof.append(list);
  }
  draw();
  $("results").replaceChildren(proof);
}

// Send one request at a time and ignore answers to older ones.
async function request(url, body, button, busyText, show) {
  const current = ++run;
  button.dataset.label ||= button.textContent;
  button.disabled = true;
  button.textContent = busyText;
  $("status").textContent = busyText;
  $("results").setAttribute("aria-busy", "true");
  try {
    const response = await fetch(url, body && {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await response.json().catch(() => null);
    if (current !== run) return;
    if (!response.ok || !data) {
      showError(typeof data?.detail === "string" ? data.detail : "That didn’t finish. Try again, or use a shorter text.");
      return;
    }
    show(data);
  } catch {
    if (current === run) showError("Couldn’t reach the server. Check your connection and try again.");
  } finally {
    button.disabled = false;
    button.textContent = button.dataset.label;
    if (current === run) {
      $("status").textContent = "";
      $("results").setAttribute("aria-busy", "false");
    }
  }
}

function scrollToResults() {
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  $("results").scrollIntoView({ block: "start", behavior: calm ? "auto" : "smooth" });
}

function rewriteText() {
  if (!source.value.trim()) {
    showError("Paste some text first.");
    source.focus();
    return;
  }
  if (tooLong(source)) {
    showError(`Use at most ${number(LIMITS.source)} characters. Try one section at a time.`);
    return;
  }
  request("/api/rewrite", { text: source.value }, $("rewrite"), "Rewriting…", (data) => {
    showRewrite(data, false);
    scrollToResults();
  });
}

function showSaved(scroll) {
  request("/api/example", null, $("rewrite-example"), "Loading…", (data) => {
    source.value = data.units.map((u) => (u.original ? u.original + (u.gap || " ") : "")).join("").trim();
    updateCounts();
    showRewrite(data, true);
    if (scroll) scrollToResults();
  });
}

function check(scroll) {
  const [original, edited] = fields.map((f) => f.value);
  const empty = fields.find((f) => !f.value.trim());
  if (empty) {
    showError(empty.id === "original" ? "Paste your original text first." : "Paste the rewrite too, so there is something to compare.");
    empty.focus();
    return;
  }
  if (fields.some(tooLong)) {
    showError(`Use at most ${number(LIMITS.original)} characters in each box. Try one section at a time.`);
    return;
  }
  request("/api/compare", { original, edited }, $("check"), "Checking…", (data) => {
    showResults(data);
    if (scroll) scrollToResults();
  });
}

function loadExample() {
  for (const field of fields) field.value = EXAMPLE[field.id];
  updateCounts();
  check(false);
}

function setMode(mode) {
  run += 1;
  $("rewrite-form").hidden = mode !== "rewrite";
  $("compare-form").hidden = mode !== "compare";
  $("status").textContent = "";
  $("results").setAttribute("aria-busy", "false");
  $("results").replaceChildren();
}

for (const input of document.querySelectorAll('input[name="mode"]')) {
  input.addEventListener("change", () => setMode(input.value));
}
$("rewrite-form").addEventListener("submit", (event) => { event.preventDefault(); rewriteText(); });
$("rewrite-example").addEventListener("click", () => showSaved(true));
$("compare-form").addEventListener("submit", (event) => { event.preventDefault(); check(true); });
$("example").addEventListener("click", loadExample);
$("clear").addEventListener("click", () => {
  setMode("compare");
  for (const field of fields) field.value = "";
  updateCounts();
  fields[0].focus();
});
for (const field of [source, ...fields]) field.addEventListener("input", updateCounts);
document.querySelector('input[name="mode"][value="rewrite"]').checked = true;
updateCounts();
showSaved(false);
