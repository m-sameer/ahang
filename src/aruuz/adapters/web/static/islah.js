// Folding all lines at once, and keeping the draft above in step with the
// lines edited below.  The page works without this file, only less conveniently.
"use strict";

const show = (root) => {
  for (const bar of root.querySelectorAll(".folds")) bar.hidden = false;
  for (const input of root.querySelectorAll(".draft input")) input.dataset.was = input.value;
};

document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-fold]");
  if (!button) return;
  for (const line of document.querySelectorAll(".draft details")) {
    line.open = button.dataset.fold === "open";
  }
});

document.addEventListener("input", (event) => {
  const input = event.target;
  if (!input.matches(".draft input")) return;
  input.closest("li").classList.add("edited");
  // The line may no longer be there, if the draft was edited as well.
  const draft = document.getElementById("text");
  const lines = draft.value.split("\n");
  const same = [...document.querySelectorAll(".draft input")]
    .filter((other) => other.dataset.was === input.dataset.was);
  const places = lines.flatMap((line, i) => (line.trim() === input.dataset.was ? [i] : []));
  const at = places[same.indexOf(input)];
  if (at !== undefined && input.value.trim()) {
    lines[at] = input.value;
    draft.value = lines.join("\n");
    input.dataset.was = input.value.trim();
  }
});

document.addEventListener("htmx:afterSwap", (event) => {
  if (event.target.id === "result") show(event.target);
});
show(document);
