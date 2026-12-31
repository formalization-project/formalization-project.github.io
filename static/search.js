// Searches the main results, chapters, sections and sources, then the names of all other declarations.
const field = document.getElementById("q"), list = document.getElementById("found"), state = document.getElementById("state");
const LIMIT = 100;
let results, names;
const load = name => fetch(`/static/${name}.json`).then(r => { if (!r.ok) throw Error(r.status); return r.json(); });
const fold = s => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[–—]/g, "-");

function score(words, title, more) {
  let sum = 0;
  for (const w of words) {
    const i = title.indexOf(w);
    if (i >= 0) sum += i === 0 || /[^a-z0-9]/.test(title[i - 1]) ? 6 : 4;
    else if (more.includes(w)) sum += 1;
    else return 0;
  }
  return sum;
}
function item(url, title, note, snippet) {
  const li = document.createElement("li"), a = document.createElement("a"), span = document.createElement("span");
  a.href = url; a.textContent = title;
  span.className = "note"; span.textContent = " " + note;
  li.append(a, span);
  if (snippet) { const p = document.createElement("p"); p.innerHTML = snippet; typeset(p); li.append(p); }
  return li;
}
async function search() {
  const query = field.value.trim(), words = fold(query).split(/\s+/).filter(Boolean);
  list.replaceChildren(); state.textContent = "";
  if (query.length < 2) return;
  state.textContent = "Searching …";
  try {
    results ??= (await load("results")).map(r => ({ r, title: fold(r[1]), more: fold(r[0] + " " + r[3] + " " + r[4]) }));
    if (query !== field.value.trim()) return;
    const bonus = { Chapter: 3, Section: 2, Bibliography: 1 };
    const found = [];
    for (const { r, title, more } of results) {
      const s = score(words, title, more);
      if (s) found.push([s + (bonus[r[0]] ?? 0), r]);
    }
    found.sort((a, b) => b[0] - a[0]);
    for (const [, [kind, title, url, note, , snippet]] of found.slice(0, LIMIT)) {
      const plain = kind in bonus;
      list.append(plain ? item(url, title, kind, "") : item(url, kind, "", snippet));
    }
    names ??= await load("names");
    if (query !== field.value.trim()) return;
    const others = [];
    for (const [path, title, decls] of names) {
      const head = fold(title);
      if (score(words, head, "")) others.push([20, `/${path}/`, title, "File"]);
      for (const n of decls) {
        const s = score(words, fold(n), "");
        if (s) others.push([s - n.length / 200, `/${path}/#${encodeURIComponent(n)}`, n, title]);
      }
    }
    others.sort((a, b) => b[0] - a[0]);
    for (const [, url, n, title] of others.slice(0, LIMIT)) list.append(item(url, n, title, ""));
    const total = found.length + others.length;
    state.textContent = total === 0 ? "Nothing found."
      : `${found.length.toLocaleString("en")} main results, chapters, sections and sources; ${others.length.toLocaleString("en")} files and other declarations.`
        + (found.length > LIMIT || others.length > LIMIT ? ` The best ${LIMIT} of each are shown.` : "");
  } catch { state.textContent = "The index could not be loaded."; }
}
let timer;
field.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(search, 250); });
field.form.addEventListener("submit", e => {
  e.preventDefault(); history.replaceState(null, "", "?q=" + encodeURIComponent(field.value)); search();
});
field.value = new URLSearchParams(location.search).get("q") ?? "";
search();
