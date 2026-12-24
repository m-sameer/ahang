// Keeps the draft in step with the lines edited beside it.

const inputs = () => [...document.querySelectorAll(".draft input")];

// What each line was when it was last in step with the draft.
const known = new WeakMap();
const remember = () => inputs().forEach((input) => known.set(input, input.value));

const update = (input) => {
  const draft = document.getElementById("text");
  const lines = draft.value.split("\n");
  // The same line may stand twice, or be gone if the draft was edited as well.
  const twins = inputs().filter((other) => known.get(other) === known.get(input));
  const places = lines.flatMap((line, i) => (line.trim() === known.get(input) ? [i] : []));
  const at = places[twins.indexOf(input)];
  if (at === undefined || !input.value.trim()) return;
  lines[at] = input.value;
  draft.value = lines.join("\n");
  known.set(input, input.value.trim());
};

document.addEventListener("input", (event) => {
  if (!event.target.matches(".draft input")) return;
  event.target.closest("li").classList.add("edited");
  update(event.target);
});

document.addEventListener("htmx:afterSwap", (event) => {
  if (event.target.id === "result") remember();
});
remember();
