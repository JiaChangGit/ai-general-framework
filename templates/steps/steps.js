// 走一步、退一步、跳到哪一步。先走錯的，再走對的，最後把兩邊放在一起。和題目無關，換題目時不用改。
import { compare, draw, say } from "./draw.js";

const $ = (id) => document.getElementById(id);
const make = (tag, more = {}, ...children) => {
  const element = Object.assign(document.createElement(tag), more);
  element.append(...children);
  return element;
};
const answer = await fetch("steps.json");
if (!answer.ok) throw new Error(`steps.json: ${answer.status}`);
const runs = await answer.json(), names = [...runs.map(({ name }) => name), "比一比"];
let part = 0, at = 0;

const stepsOf = (index) => runs[index]?.steps ?? [null]; // 最後一段「比一比」只有一步

function show(index, follow = true) {
  if (index < 0 && part > 0) return choose(part - 1, stepsOf(part - 1).length - 1);
  if (index >= stepsOf(part).length && part < runs.length) return choose(part + 1);
  const steps = stepsOf(part), both = part === runs.length;
  at = Math.max(0, Math.min(index, steps.length - 1));
  const compared = both && compare(runs), [sentence, ...why] = both ? compared.say : say(steps[at]);
  both ? $("picture").replaceChildren(sideBySide(compared.rows)) : draw($("picture"), steps[at], steps[at - 1]);
  $("where").textContent = both ? "兩邊放在一起看" : `${names[part]}　第 ${at + 1} 步，共 ${steps.length} 步`;
  $("say").textContent = sentence;
  $("why").hidden = why.length === 0;
  $("why").open = false;
  $("reason").replaceChildren(...why.map((textContent) => make("p", { textContent })));
  $("back").disabled = part === 0 && at === 0;
  $("next").disabled = both;
  $("seek").max = steps.length - 1;
  $("seek").value = at;
  $("seek").disabled = both;
  if (follow) keepInSight();
}
// 每一列是一件事，錯的在左，對的在右。key 是差最多的那一列。
function sideBySide(rows) {
  const heads = runs.map(({ name }, index) => make("th", { textContent: name, className: index ? "right" : "wrong" }));
  return make("table", {}, make("thead", {}, make("tr", {}, make("td"), ...heads)), make("tbody", {}, ...rows.map(({ what, cells, key }) =>
    make("tr", { className: key ? "key" : "" }, make("th", { textContent: what }, ...(key ? [make("small", { textContent: "差在這裡" })] : [])),
      ...cells.map((textContent, index) => make("td", { textContent, className: index ? "right" : "wrong" }))))));
}
// 手機上說明固定在下面。畫面裡標了 data-now 的東西被它擋住時，捲到看得到。剛打開時不捲，先看到標題。
function keepInSight() {
  const now = document.querySelector("[data-now]");
  if (!now) return;
  const under = now.getBoundingClientRect().bottom + 12 - $("panel").getBoundingClientRect().top;
  if (getComputedStyle($("panel")).position === "sticky" && under > 0) scrollBy(0, under);
}
function choose(index, step = 0, follow = true) {
  part = index;
  [...$("runs").children].forEach((button, place) => button.setAttribute("aria-pressed", place === part));
  show(step, follow);
}
$("runs").append(...names.map((name, index) => make("button", { type: "button", textContent: `${index + 1} ${name}`, onclick: () => choose(index) })));
$("back").onclick = () => show(at - 1);
$("next").onclick = () => show(at + 1);
$("seek").oninput = () => show(Number($("seek").value));
addEventListener("keydown", (event) => {
  if (event.target === $("seek") || event.ctrlKey || event.metaKey || event.altKey) return;
  if (event.key === "ArrowRight") show(at + 1);
  if (event.key === "ArrowLeft") show(at - 1);
});
choose(0, 0, false);
