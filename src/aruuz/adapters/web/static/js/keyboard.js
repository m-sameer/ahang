// The Urdu keyboard: types into the field last used, and while it is open lets
// a Latin keyboard type Urdu as well.  The layout is in keys.py.

const FIELDS = "textarea, input[type=text], input[type=search]";
const STORED = "keyboard";

const keyboard = document.getElementById("keyboard");
const shift = keyboard.querySelector("[data-do=shift]");
const keys = [...keyboard.querySelectorAll("[data-key]")];
const typed = new Map(
  keys.flatMap(({ dataset: d }) => [[d.shiftedKey, d.shifted], [d.key, d.char]]),
);
for (let digit = 0; digit <= 9; digit++) typed.set(`${digit}`, String.fromCodePoint(0x06f0 + digit));

let last = null;
const field = () => (last?.isConnected ? last : document.querySelector(FIELDS));
const isOpen = () => !keyboard.hidden;
const isShifted = () => shift.getAttribute("aria-pressed") === "true";

const setShift = (on) => {
  if (on === isShifted()) return;
  shift.setAttribute("aria-pressed", on);
  for (const key of keys) {
    const { label } = key.dataset;
    if (!label) continue;
    key.dataset.label = key.getAttribute("aria-label");
    key.setAttribute("aria-label", label);
  }
};

// A phone need not show its own keyboard under this one.
const quiet = (each) => {
  each.inputMode = isOpen() ? "none" : "";
};

const setOpen = (open) => {
  keyboard.hidden = !open;
  setShift(false);
  for (const each of document.querySelectorAll("[data-keyboard]")) each.setAttribute("aria-expanded", open);
  document.querySelectorAll(FIELDS).forEach(quiet);
  localStorage.setItem(STORED, open ? "open" : "");
};

// execCommand, though old, is the one way to edit that undo still understands;
// it also raises the input event that the page listens for.
const edit = (command, text) => {
  const target = field();
  if (!target) return;
  target.focus();
  document.execCommand(command, false, text);
  target.scrollIntoView({ block: "nearest" });
};

const actions = {
  shift: () => setShift(!isShifted()),
  delete: () => edit("delete"),
  line: () => field()?.matches("textarea") && edit("insertText", "\n"),
  close: () => setOpen(false),
};

// Keep the cursor where it is while a key is pressed.
keyboard.addEventListener("mousedown", (event) => event.preventDefault());

keyboard.addEventListener("click", (event) => {
  const { dataset } = event.target.closest("button") ?? {};
  if (!dataset) return;
  if (dataset.do) return actions[dataset.do]();
  edit("insertText", isShifted() ? dataset.shifted : dataset.char);
  setShift(false);
});

document.addEventListener("click", (event) => {
  if (!event.target.closest("[data-keyboard]")) return;
  setOpen(!isOpen());
  if (isOpen()) field()?.focus();
});

document.addEventListener("pointerdown", (event) => {
  if (event.target.matches?.(FIELDS)) quiet(event.target);
});

document.addEventListener("focusin", (event) => {
  if (event.target.matches(FIELDS)) last = event.target;
});

document.addEventListener("keydown", (event) => {
  if (!isOpen() || !event.target.matches(FIELDS) || event.isComposing) return;
  if (event.key === "Shift") setShift(true);
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  // With caps lock on, the letter still follows the shift key.
  const latin = /^[a-z]$/i.test(event.key)
    ? event.shiftKey ? event.key.toUpperCase() : event.key.toLowerCase()
    : event.key;
  const char = typed.get(latin);
  if (char === undefined) return;
  event.preventDefault();
  edit("insertText", char);
});

document.addEventListener("keyup", (event) => {
  if (event.key === "Shift") setShift(false);
});

for (const each of document.querySelectorAll("[data-keyboard]")) each.hidden = false;
if (document.querySelector(FIELDS) && localStorage.getItem(STORED)) setOpen(true);
