// Typesets the formulas, and opens what an address points into.
const macros = {};
function typeset(root) {
  for (const e of root.querySelectorAll(".m, .M")) {
    if (e.dataset.done) continue;
    e.dataset.done = 1;
    katex.render(e.textContent, e, { displayMode: e.className === "M", throwOnError: false, strict: false, macros });
  }
}
// A long page typesets a formula when it comes near the window.
const near = new IntersectionObserver(seen => {
  for (const s of seen) if (s.isIntersecting) { near.unobserve(s.target); typeset(s.target); }
}, { rootMargin: "1200px" });
const blocks = document.querySelectorAll("article");
if (blocks.length > 30) blocks.forEach(b => near.observe(b));
else typeset(document.body);
if (blocks.length > 30) document.querySelectorAll("h1, main > :not(article)").forEach(typeset);

function open() {
  const target = document.getElementById(decodeURIComponent(location.hash.slice(1)));
  if (!target) return;
  for (let e = target; e; e = e.parentElement) if (e.tagName === "DETAILS") e.open = true;
  target.scrollIntoView();
}
addEventListener("hashchange", open);
open();

const all = document.getElementById("all");
if (all) {
  all.hidden = false;
  all.onclick = () => {
    const lists = [...document.querySelectorAll(".chapters details")], show = lists.some(d => !d.open);
    lists.forEach(d => { d.open = show; });
    all.textContent = show ? "Hide all sections" : "Show all sections";
  };
}
