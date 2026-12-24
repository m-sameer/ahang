// Small conveniences on any page: folding all lines at once, and narrowing a
// list as one types.  Every page can be read and used without them.

const reveal = () => {
  for (const each of document.querySelectorAll(".folds, .filter")) each.hidden = false;
};

const setFolds = (button) => {
  for (const each of document.querySelectorAll(".lines details")) {
    each.open = button.dataset.fold === "open";
  }
};

// Without vowel signs and the like, so that نقش also finds نقشِ.
const plain = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").replace(/\s+/g, " ").trim();

const narrow = (input) => {
  const wanted = plain(input.value);
  const filter = input.closest(".filter");
  let found = 0;
  for (const item of document.querySelectorAll(filter.dataset.filter)) {
    item.hidden = !plain(item.textContent).includes(wanted);
    found += !item.hidden;
  }
  for (const section of document.querySelectorAll("main section")) {
    section.hidden = !section.querySelector("li:not([hidden])");
  }
  const count = new Intl.NumberFormat("ur-u-nu-arabext", { useGrouping: false }).format(found);
  filter.querySelector("[role=status]").textContent = wanted ? `${count} ملے` : "";
};

document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-fold]");
  if (button) setFolds(button);
});

document.addEventListener("input", (event) => {
  if (event.target.matches(".filter input")) narrow(event.target);
});

// A link to a line opens it.  (:target may not be set yet when this first runs.)
const openTarget = () => {
  const line = document.getElementById(location.hash.slice(1))?.querySelector("details");
  if (line) line.open = true;
};

window.addEventListener("hashchange", openTarget);
document.addEventListener("htmx:afterSwap", reveal);
reveal();
openTarget();
