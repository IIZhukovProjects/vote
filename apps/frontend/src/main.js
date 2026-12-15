import QRCode from "qrcode";
import "./style.css";
const app = document.querySelector("#app");
const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  return n;
};
async function api(path, body) {
  const r = await fetch("/api/" + path, {
    method: body ? "POST" : "GET",
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store",
  });
  let d;
  try {
    d = await r.json();
  } catch {
    throw Error("Сервис временно недоступен. Попробуйте ещё раз.");
  }
  if (!r.ok)
    throw Error(
      typeof d.detail === "string"
        ? d.detail
        : "Проверьте вопрос и варианты ответа.",
    );
  return d;
}
const link = (text, href, cls = "text-link") => {
  const a = el("a", cls, text);
  a.href = href;
  return a;
};
const error = el("p", "error");
error.setAttribute("role", "alert");
let alive = true;
window.addEventListener("pagehide", () => {
  alive = false;
});
async function create() {
  document.querySelector("#new-link").setAttribute("aria-current", "page");
  app.className = "create";
  app.replaceChildren(
    el("p", "eyebrow", "НОВЫЙ ОПРОС"),
    el("h1", "", "Что спросим?"),
    el(
      "p",
      "intro",
      "Создайте опрос и покажите QR-код аудитории. Вход не нужен.",
    ),
  );
  const form = el("form");
  const qlabel = el("label", "", "Вопрос");
  const question = el("textarea");
  question.name = "question";
  question.required = true;
  question.maxLength = 180;
  question.rows = 2;
  question.placeholder = "Например, какую идею обсудим первой?";
  qlabel.append(question);
  form.append(qlabel);
  const top = el("div", "options-heading");
  top.append(el("span", "", "Варианты ответа"));
  const count = el("span", "muted");
  top.append(count);
  form.append(top);
  const list = el("div", "answers");
  form.append(list);
  const add = el("button", "subtle", "＋ Добавить вариант");
  add.type = "button";
  function update() {
    [...list.children].forEach((row, i) => {
      row.querySelector("input").placeholder = "Вариант " + (i + 1);
      row.querySelector("button").disabled = list.children.length <= 2;
    });
    count.textContent = list.children.length + " / 8";
    add.disabled = list.children.length >= 8;
  }
  function option() {
    const row = el("div", "answer-row");
    const input = el("input");
    input.name = "option";
    input.required = true;
    input.maxLength = 100;
    input.setAttribute("aria-label", "Вариант ответа");
    const remove = el("button", "remove", "×");
    remove.type = "button";
    remove.setAttribute("aria-label", "Удалить вариант");
    remove.onclick = () => {
      row.remove();
      update();
    };
    row.append(input, remove);
    list.append(row);
    update();
    return input;
  }
  option();
  option();
  add.onclick = () => option().focus();
  form.append(add, error);
  const submit = el("button", "primary", "Создать опрос →");
  submit.type = "submit";
  form.append(submit);
  form.onsubmit = async (e) => {
    e.preventDefault();
    error.textContent = "";
    submit.disabled = true;
    try {
      await api("session");
      const data = await api("polls", {
        question: question.value,
        options: [...list.querySelectorAll("input")].map((i) => i.value),
      });
      location.assign("/tv/" + data.id);
    } catch (e) {
      error.textContent = e.message;
      submit.disabled = false;
    }
  };
  app.append(
    form,
    el("p", "fine", "2–8 вариантов · Один голос с браузера в каждом опросе"),
  );
}
async function poll(id, tv) {
  app.className = tv ? "screen" : "voting";
  if (tv) document.body.classList.add("tv");
  await api("session");
  let data = await api("polls/" + id),
    selected = null,
    busy = false;
  document.title = data.question + " — Vote";
  const heading = el("div", "poll-heading");
  heading.append(
    el("p", "eyebrow", tv ? "ЖИВОЙ ОПРОС" : "ВАШ ГОЛОС"),
    el("h1", "", data.question),
  );
  const live = el("p", "live", "Результаты обновляются");
  heading.append(live);
  const layout = el("div", "poll-layout");
  const content = el("section", "poll-content");
  const results = el("div", "results");
  const total = el("p", "total");
  total.setAttribute("aria-live", "polite");
  const status = el("p", "vote-status");
  status.setAttribute("role", "status");
  const form = el("form", "ballot");
  const field = el("fieldset");
  const legend = el("legend", "sr-only", "Выберите вариант ответа");
  field.append(legend);
  const submit = el("button", "primary", "Проголосовать");
  submit.type = "submit";
  submit.disabled = true;
  const inputs = [];
  for (const o of data.options) {
    const label = el("label", "choice");
    const input = el("input");
    input.type = "radio";
    input.name = "answer";
    input.value = o.id;
    input.onchange = () => {
      selected = o.id;
      submit.disabled = false;
    };
    label.append(input, el("span", "", o.text));
    field.append(label);
    inputs.push(input);
  }
  form.append(
    field,
    error,
    submit,
    el("p", "fine", "Один голос с этого браузера. Выбор нельзя изменить."),
  );
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (busy || selected === null) return;
    busy = true;
    submit.disabled = true;
    error.textContent = "";
    try {
      data = await api("polls/" + id + "/votes", { option_id: selected });
      render();
    } catch (e) {
      error.textContent = e.message;
      submit.disabled = false;
    } finally {
      busy = false;
    }
  };
  const rows = data.options.map((o) => {
    const row = el("div", "result");
    const label = el("div", "result-label");
    const text = el("span", "", o.text);
    const score = el("span", "score");
    label.append(text, score);
    const track = el("div", "track");
    const bar = el("div", "bar");
    track.append(bar);
    row.append(label, track);
    results.append(row);
    return { row, score, bar };
  });
  content.append(status, form, results, total);
  layout.append(content);
  if (tv) {
    const aside = el("aside", "join");
    const canvas = el("canvas");
    canvas.setAttribute("aria-label", "QR-код для голосования");
    const url = "https://vote.iizhukov.ru/" + id;
    await QRCode.toCanvas(canvas, url, {
      width: 360,
      margin: 4,
      errorCorrectionLevel: "M",
      color: { dark: "#1c1d22", light: "#ffffff" },
    });
    aside.append(
      canvas,
      el("h2", "", "Наведите камеру"),
      el("p", "muted", "и выберите свой ответ"),
      link("vote.iizhukov.ru/" + id, url, "join-url"),
    );
    const copy = el("button", "subtle", "Скопировать ссылку");
    copy.type = "button";
    copy.onclick = async () => {
      try {
        await navigator.clipboard.writeText(url);
        copy.textContent = "Ссылка скопирована";
      } catch {
        copy.textContent = url;
      }
    };
    aside.append(copy);
    layout.append(aside);
  } else {
    const actions = el("div", "page-actions");
    actions.append(link("Общий экран ↗", "/tv/" + id));
    content.append(actions);
  }
  app.replaceChildren(heading, layout);
  function render() {
    const done = data.selected !== null;
    form.hidden = tv || done;
    results.hidden = !tv && !done;
    total.hidden = !tv && !done;
    status.textContent =
      done && !tv
        ? "Голос принят. Спасибо!"
        : !tv
          ? "Выберите один вариант"
          : "";
    total.textContent = data.total
      ? "Всего голосов: " + data.total
      : "Пока нет голосов — отсканируйте QR-код и начните";
    data.options.forEach((o, i) => {
      const pct = data.total ? Math.round((o.count * 100) / data.total) : 0;
      rows[i].score.textContent = o.count + " · " + pct + "%";
      rows[i].bar.style.width = pct + "%";
      rows[i].row.classList.toggle("chosen", done && data.selected === o.id);
    });
  }
  render();
  // Schedule after completion; no overlapping timers or requests. Adopt the next server interval.
  async function refresh() {
    if (!alive) return;
    try {
      if (!document.hidden) {
        data = await api("polls/" + id);
        render();
        live.textContent = "Результаты обновляются";
        live.classList.remove("offline");
      }
    } catch {
      live.textContent = "Нет связи. Восстанавливаем…";
      live.classList.add("offline");
    }
    if (alive)
      setTimeout(refresh, Math.max(100, data.results_refresh_ms || 100));
  }
  setTimeout(refresh, data.results_refresh_ms);
}
const match = location.pathname.match(/^\/(tv\/)?([A-Za-z0-9_-]{10})\/?$/);
async function start() {
  try {
    if (location.pathname === "/") await create();
    else if (match) await poll(match[2], !!match[1]);
    else throw Error("Страница не найдена.");
  } catch (e) {
    app.replaceChildren(
      el("h1", "", "Не удалось открыть опрос"),
      el("p", "intro", e.message),
      link("Создать новый опрос", "/"),
    );
  }
}
start();
