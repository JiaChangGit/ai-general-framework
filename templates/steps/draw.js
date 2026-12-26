// 這一頁自己的畫法，換題目就重寫這一個檔。before 是上一步，用來標出這一步改了什麼。
const words = { "hours.txt": "店門口的螢幕讀這個", "hours.new": "草稿" };

export function draw(picture, step, before) {
  picture.replaceChildren(...Object.entries(step.files).map(([name, text]) => {
    const box = document.createElement("section"), title = document.createElement("h2"), letters = document.createElement("p");
    title.textContent = `${name}　${words[name]}`;
    letters.className = "letters";
    if (step.end && name === "hours.txt") box.className = step.end;
    [...(text ?? "")].forEach((letter, index) => {
      const cell = document.createElement("b");
      cell.textContent = letter;
      if (before && before.files[name]?.[index] !== letter) cell.className = "changed";
      letters.append(cell);
    });
    if (text === null) letters.textContent = "還沒有這個檔";
    box.append(title, letters);
    return box;
  }));
}
// 每一步一句短話。還想知道原因的人才需要的，放第二個字串，網頁收在「為什麼」裡。
export const say = ({ did, why }) => (why ? [`${did}。`, why] : [`${did}。`]);

// 最後一步，兩邊放在一起。字和數字從錄到的結果拿，不要另外打。
export function compare(runs) {
  const ends = runs.map(({ steps }) => steps.at(-1)), wrote = runs.map(({ steps }) => Object.keys(steps[0].files).find((name) => steps[1].files[name] !== steps[0].files[name]));
  return {
    say: ["差在第 2 步，字寫進哪個檔。", "以後要存檔，先寫另一個檔，整個寫完再換名字。換名字只有「還沒換」和「換好了」兩種結果，不會停在一半。"],
    rows: [{ what: "寫進哪個檔", cells: wrote, key: true }, { what: "停在一半時", cells: ends.map(({ files }, index) => files[wrote[index]]) },
      { what: "客人看到", cells: ends.map(({ files }) => files["hours.txt"]) }],
  };
}
