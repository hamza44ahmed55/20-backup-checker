import { original, changed, arriving, renames, labels } from "./data.js";
import { classify, isClean, holds } from "./compare.js";

const PHOTO = "photos/trip-01.jpg";
const NOTES = "documents/notes.txt";
const LEASE = "documents/lease.pdf";

const state = {
  lang: location.hash === "#en" ? "en" : "ar",
  copy: clone(original),
};

function clone(files) {
  return files.map((file) => ({ ...file }));
}

const actions = {
  edit() {
    const notes = state.copy.find((file) => file.path === NOTES);
    if (!notes || notes.digest === changed[NOTES].digest) return;
    notes.digest = changed[NOTES].digest;
    notes.size = changed[NOTES].size;
  },
  remove() {
    state.copy = state.copy.filter((file) => file.path !== PHOTO);
  },
  rename() {
    const lease = state.copy.find((file) => file.path === LEASE);
    if (!lease) return;
    lease.path = renames[LEASE];
  },
  add() {
    if (state.copy.some((file) => file.path === arriving.path)) return;
    state.copy.push({ ...arriving });
  },
  reset() {
    state.copy = clone(original);
  },
};

function humanSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB"];
  let value = bytes;
  for (const unit of units) {
    value /= 1024;
    if (value < 1024 || unit === units[units.length - 1]) return `${value.toFixed(1)} ${unit}`;
  }
  return `${bytes} B`;
}

function text(id, value) {
  const node = document.getElementById(id);
  if (node) node.textContent = value;
}

function list(id, items, empty) {
  const node = document.getElementById(id);
  if (!node) return;
  node.textContent = "";
  if (!items.length) {
    const li = document.createElement("li");
    li.className = "none";
    li.textContent = empty;
    node.append(li);
    return;
  }
  for (const item of items) {
    const li = document.createElement("li");
    const code = document.createElement("span");
    code.className = "path";
    code.dir = "ltr";
    code.textContent = item;
    li.append(code);
    node.append(li);
  }
}

function renderFiles(status) {
  const node = document.getElementById("files");
  if (!node) return;
  const t = labels[state.lang];
  node.textContent = "";
  const movedTo = new Map(status.moved.map(([from, to]) => [to, from]));
  const rows = [...state.copy].sort((a, b) => (a.path < b.path ? -1 : a.path > b.path ? 1 : 0));
  for (const file of rows) {
    const row = document.createElement("div");
    row.className = "file";
    const name = document.createElement("span");
    name.className = "path";
    name.dir = "ltr";
    name.textContent = file.path;
    const size = document.createElement("span");
    size.className = "size";
    size.dir = "ltr";
    size.textContent = humanSize(file.size);
    const print = document.createElement("span");
    print.className = "digest";
    print.dir = "ltr";
    print.textContent = file.digest.slice(0, 8);
    row.append(name, size, print);
    let chip = "";
    if (status.changed.includes(file.path)) chip = t.changedChip;
    else if (status.added.includes(file.path)) chip = t.addedChip;
    else if (movedTo.has(file.path)) chip = t.movedChip;
    if (chip) {
      const mark = document.createElement("span");
      mark.className = "chip";
      mark.textContent = chip;
      row.append(mark);
    }
    node.append(row);
  }
  for (const path of status.removed) {
    const row = document.createElement("div");
    row.className = "file gone";
    const name = document.createElement("span");
    name.className = "path";
    name.dir = "ltr";
    name.textContent = path;
    const mark = document.createElement("span");
    mark.className = "chip";
    mark.textContent = t.missingChip;
    row.append(name, mark);
    node.append(row);
  }
}

function render() {
  const t = labels[state.lang];
  document.documentElement.lang = state.lang;
  document.documentElement.dir = state.lang === "ar" ? "rtl" : "ltr";
  document.title = `${t.title} · ${state.lang === "ar" ? "Backup checker" : "مدقق النسخ الاحتياطي"}`;
  text("title", t.title);
  text("subtitle", t.subtitle);
  text("lang", t.langButton);
  document.getElementById("lang").setAttribute("aria-label", t.langLabel);
  text("copy-heading", t.copyHeading);
  text("copy-caption", t.copyCaption);
  text("verdict-heading", t.verdictHeading);
  text("h-added", t.addedTitle);
  text("h-removed", t.removedTitle);
  text("h-changed", t.changedTitle);
  text("h-moved", t.movedTitle);
  text("files-heading", t.filesHeading);
  text("size-header", t.sizeHeader);
  text("fingerprint-header", t.fingerprintHeader);
  text("notes-heading", t.notesHeading);
  text("run-heading", t.runHeading);
  text("run-note", t.runNote);
  text("stand-in", t.standIn);
  text("badge", t.footer);
  for (const [key, label] of Object.entries(t.actions)) text(`act-${key}`, label);

  const status = classify(original, state.copy);
  const counts = holds(original, state.copy);
  text("counts", t.counts(status.same, status.added.length, status.removed.length, status.changed.length, status.moved.length));
  text("holds", t.holdsLine(counts.matched, counts.total));
  list("added", status.added, t.empty);
  list("removed", status.removed, t.empty);
  list("changed", status.changed, t.empty);
  list("moved", status.moved.map(([from, to]) => `${from} → ${to}`), t.empty);
  text("clean", isClean(status) ? t.cleanLine : "");
  renderFiles(status);

  const notes = document.getElementById("notes");
  notes.textContent = "";
  for (const [head, body] of t.notes) {
    const li = document.createElement("li");
    const strong = document.createElement("b");
    strong.textContent = head;
    li.append(strong, document.createTextNode(` ${body}`));
    notes.append(li);
  }
}

// A link can carry a state: ?act=edit,remove opens the page with those changes
// already made, which is how a broken copy gets shown to somebody else.
const requested = new URLSearchParams(location.search).get("act");
if (requested) {
  for (const name of requested.split(",")) {
    const action = actions[name.trim()];
    if (action) action();
  }
}

for (const key of Object.keys(actions)) {
  const button = document.getElementById(`act-${key}`);
  if (button) button.addEventListener("click", () => {
    actions[key]();
    render();
  });
}

document.getElementById("lang").addEventListener("click", () => {
  state.lang = state.lang === "ar" ? "en" : "ar";
  history.replaceState(null, "", state.lang === "en" ? "#en" : "#");
  render();
  document.getElementById("lang").focus();
});

render();
