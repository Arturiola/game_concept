"use strict";
const $ = (x) => document.getElementById(x),
  main = $("main"),
  modal = $("modal"),
  host = location.pathname === "/host";
const params = new URLSearchParams(location.hash.slice(1));
if (location.hash) history.replaceState(null, "", location.pathname);
let s = {},
  busy = false,
  fetching = false,
  tab = 0,
  last = "",
  msgTimer,
  filter = "",
  place = -1,
  zoom = 1,
  ctx,
  received = 0,
  joinedAt = 0;
const timed = ["Вибір", "Запити", "Додаткова хвилина"],
  e = (t) =>
    String(t ?? "").replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );
const btn = (t, a, k = "", c = "") =>
  '<button type="button" class="' +
  c +
  '" data-a="' +
  a +
  '" data-k="' +
  e(k) +
  '">' +
  e(t) +
  "</button>";
const list = (id, ar) =>
  '<select id="' +
  id +
  '">' +
  ar.map((a) => "<option>" + e(a) + "</option>").join("") +
  "</select>";
const val = (id) => $(id)?.value || "",
  input = (id, name, type = "text") =>
    "<label>" +
    e(name) +
    '<input id="' +
    id +
    '" type="' +
    type +
    '" autocomplete="' +
    (type === "password" ? "current-password" : "off") +
    '"></label>';
const section = (h, t) => "<section><h3>" + e(h) + "</h3>" + t + "</section>",
  details = (h, t) =>
    "<details><summary>" + e(h) + "</summary>" + t + "</details>";
const notes = (a) => a.map((i) => "<p>" + e(i) + "</p>").join("<hr>");
const hero =
  '<div class="hero"><div class="label">Франція  ·  1910-ті</div><svg viewBox="0 0 320 154" fill="none" stroke="#ddbf86" stroke-width="1.4"><path d="M28 136H292M50 134V95Q128 71 160 32Q192 71 270 95V134M50 95H270M160 32V6L194 13L160 20M53 93V62L70 69L53 75M266 93V62L249 69L266 75"/><path fill="#ad5241" d="M160 33Q145 68 117 94H85Q132 66 160 33M160 33Q175 68 203 94H235Q188 66 160 33M143 94L160 33L177 94Z"/><path d="M58 134V95M72 134V95M93 134V95M112 134V95M208 134V95M227 134V95M248 134V95M262 134V95M129 134Q155 116 160 95Q165 116 191 134M15 117L51 96M305 117L269 96"/><g fill="#f3d08a" stroke="none" font-size="18"><text x="89" y="47">✦</text><text x="212" y="47">✦</text><text x="22" y="84">✧</text><text x="284" y="84">✧</text></g></svg><h1>Останній вихід</h1><div class="label">Три неділі  ·  Шість доль</div></div>';
function alertBox(t) {
  $("toast").textContent = t;
  $("toast").style.display = "block";
  clearTimeout(msgTimer);
  msgTimer = setTimeout(() => ($("toast").style.display = "none"), 4300);
}
function popup(t) {
  modal.innerHTML = t + btn("Закрити", "close", "", "alt");
  if (!modal.open) modal.showModal();
}
function notify(t) {
  alertBox(t);
  navigator.vibrate?.([140, 70, 100]);
  try {
    if (ctx) {
      let a = ctx.createOscillator(),
        g = ctx.createGain();
      g.gain.value = 0.11;
      a.connect(g);
      g.connect(ctx.destination);
      a.start();
      a.stop(ctx.currentTime + 0.35);
    }
  } catch {}
}
async function command(op, fields = {}, message = "") {
  if (busy) return;
  busy = true;
  try {
    const r = await fetch("/api", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Game": "1" },
      body: JSON.stringify({ op, step: s.step, ...fields }),
    });
    const data = await r.json();
    if (!r.ok) throw Error(data.error || "Перевірте введені дані");
    if (modal.open) modal.close();
    if (data.pin) sessionStorage.movePin = data.pin;
    if (message) alertBox(message);
    if (data.recovery)
      popup(
        "<h2>Резервний ключ</h2><p>Збережіть його приватно. Більше не показується.</p><pre>" +
          e(data.recovery) +
          "</pre>",
      );
    last = "";
    return true;
  } catch (err) {
    alertBox(err.message);
  } finally {
    busy = false;
    poll();
  }
}
function seconds() {
  return Math.max(
    0,
    Math.ceil(s.seconds - (s.paused ? 0 : (Date.now() - received) / 1000)),
  );
}
function clock() {
  let timer = timed.includes(s.phase),
    n = seconds();
  $("bar").innerHTML =
    s.phase && s.r
      ? "<div><span>Р" +
        s.r +
        " · " +
        e(s.phase) +
        (s.paused ? " · Пауза" : "") +
        "</span><strong>" +
        (timer
          ? String(Math.floor(n / 60)).padStart(2, "0") +
            ":" +
            String(n % 60).padStart(2, "0")
          : "✦") +
        "</strong></div>"
      : "";
}
async function poll() {
  if (busy || fetching) return;
  fetching = true;
  let start = Date.now();
  try {
    let r = await fetch("/api", {
      cache: "no-store",
      signal: AbortSignal.timeout(6000),
    });
    if (!r.ok) throw Error();
    let d = await r.json();
    if (busy || start < joinedAt) return;
    if (
      (s.view === "player" && d.view !== "player") ||
      (s.view === "host" && d.view !== "host")
    ) {
      modal.close();
      modal.innerHTML = "";
      tab = 0;
      main.innerHTML = "";
      last = "";
    }
    if (s.phase && s.phase !== d.phase) {
      if (modal.open && s.view === "host" && s.phase === "Лобі") modal.close();
      if (
        d.view === "player" &&
        d.role &&
        (!s.role ||
          d.phase === "Вибір" ||
          ["Конверти", "Ультиматум", "Бюлетені"].includes(d.phase))
      ) {
        tab = s.role ? 1 : 0;
        window.scrollTo(0, 0);
      }
      if (s.phase === "Вибір" && d.phase === "Запити")
        notify("Час вибору вичерпано · Запити");
      else if (
        timed.includes(s.phase) &&
        (!timed.includes(d.phase) || d.phase === "Додаткова хвилина")
      )
        notify("Час вичерпано · " + d.phase);
      else if (
        s.view === "player" &&
        d.view === "player" &&
        !["Між сценами", "Останній вечір"].includes(d.phase)
      )
        alertBox(d.phase);
    }
    const newCards = s.log && d.log ? d.log.slice(s.log.length) : [];
    if (
      newCards.some((card) =>
        ["Результат ночі", "Приватна знахідка"].includes(card.src),
      )
    ) {
      tab = 1;
      window.scrollTo(0, 0);
    } else if (newCards.length && s.phase === d.phase) {
      alertBox("Нова картка в архіві");
    }
    s = d;
    received = Date.now();
    $("status").textContent =
      s.view === "host" ? "Сайрус" : s.role || "На зв’язку";
    clock();
    let key = JSON.stringify({ ...s, seconds: 0, rev: 0 });
    if (key !== last) {
      last = key;
      render();
    }
  } catch {
    $("status").textContent = "Немає зв’язку";
  } finally {
    fetching = false;
  }
}
function joinForm() {
  return (
    input("name", "Ім’я за столом") +
    list("sex", ["Оберіть стать", "Жіноча", "Чоловіча"]) +
    btn(s.name ? "Зберегти" : "Приєднатися", "join")
  );
}
function guest() {
  if (host) {
    if (!s.ready)
      return (
        hero +
        section(
          "Перший запуск",
          params.has("setup")
            ? passwordForm("setup")
            : "<p>Відкрийте приватне посилання налаштування власника.</p>",
        )
      );
    return (
      hero +
      section(
        "Вхід Сайруса",
        input("pass", "Пароль", "password") + btn("Увійти", "login"),
      ) +
      details(
        "Відновити доступ",
        input("recovery", "Резервний ключ") + passwordForm("recover"),
      )
    );
  }
  if (params.has("move"))
    return hero + btn("Запросити перенесення ролі", "move");
  return (
    hero +
    section(
      "Вхід до трупи",
      params.has("join")
        ? joinForm()
        : "<p>Скануйте QR-код на телефоні Сайруса звичайною камерою. Відкрийте гру в основному браузері та залишайтеся в ньому до кінця.</p>",
    )
  );
}
function passwordForm(op) {
  return (
    input("new", "Ваш пароль · від 10 символів", "password") +
    input("repeat", "Повторіть пароль", "password") +
    btn("Зберегти пароль", op)
  );
}
function navigation(labels) {
  $("nav").innerHTML =
    "<div>" +
    labels
      .map(
        (l, i) =>
          '<button data-a="tab" data-k="' +
          i +
          '" class="' +
          (tab === i ? "on" : "") +
          '"><span>' +
          ["✦", "◷", "✉", "▤", "⌖"][i] +
          "</span>" +
          e(l) +
          "</button>",
      )
      .join("") +
    "</div>";
}
function card(x) {
  let can = x.share && s.r <= 12;
  return (
    '<article class="' +
    (x.id > s.read ? "fresh" : "") +
    '"><small>Р' +
    x.r +
    " · " +
    e(x.cat) +
    "</small><h3>" +
    e(x.src) +
    "</h3><p>" +
    e(x.text) +
    "</p>" +
    (can ? btn("Передати картку", "share", x.id, "alt mini") : "") +
    "</article>"
  );
}
function archive() {
  let cats = [
    "Усе",
    "Першознання",
    "Запити від інших",
    "Спогади",
    "З’ясовано власноруч",
    "Передано мені",
    "Публічні події",
    "Мої рішення",
    "Непрочитані",
  ];
  return (
    '<h2>Мій архів</h2><div class="grid">' +
    list("category", cats) +
    list("roundFilter", [
      "Усі раунди",
      ...Array.from({ length: s.r + 1 }, (_, i) => "Р" + i),
    ]) +
    "</div>" +
    btn("Позначити всі прочитаними", "read", "", "alt") +
    '<div id="archive"></div>'
  );
}
function showCards() {
  if (!$("archive")) return;
  let c = val("category"),
    r = val("roundFilter");
  $("archive").innerHTML =
    s.log
      .slice()
      .reverse()
      .filter(
        (x) =>
          (c === "Усе" ||
            c === x.cat ||
            (c === "Непрочитані" && x.id > s.read)) &&
          (r === "Усі раунди" || r === "Р" + x.r),
      )
      .map(card)
      .join("") || "<p>Тут ще немає карток.</p>";
}
const locations = [
  ["Парк", 24, 14, "Стара ярмаркова площа й огорожа."],
  ["Театр", 70, 13, "Міська сцена та каса."],
  ["Цирк", 48, 27, "Шатро й манеж."],
  ["Закулісся", 23, 34, "Гардероб та реквізит."],
  ["Кабінет", 76, 32, "Робоча кімната директора."],
  ["Церква", 18, 49, "Храм і паперть."],
  ["Площа", 49, 49, "Торгівля й міські зустрічі."],
  ["Мерія", 81, 48, "Каса й зала засідань."],
  ["Хор", 17, 60, "Зала для співу."],
  ["Архів", 79, 60, "Канцелярія та судові записи."],
  ["Лікарня", 23, 79, "Лікарняний двір."],
  ["Стайня", 53, 70, "Двір візників."],
  ["Порт", 77, 87, "Пристань і портова каса."],
  [
    "Дорога до церкви",
    40,
    57,
    "Дорога до площі біля церкви.",
    "Площа біля церкви",
  ],
  ["Дорога до лікарні", 35, 72, "Шлях нічного воза.", "Лікарня"],
];
function map() {
  const selectedLocation = locations[place];
  const road = selectedLocation?.[4];
  const localCards =
    place < 0
      ? []
      : s.log.filter((x) =>
          road
            ? x.cat === "Публічні події" &&
              x.text.startsWith("Оплачено ремонт дороги · " + road + ".")
            : (x.src + " " + x.text)
                .toLowerCase()
                .includes(selectedLocation[0].toLowerCase()),
        );
  return (
    '<h2>Містечко</h2><div class="grid">' +
    btn("− Зменшити", "zoom", -1, "alt") +
    btn("+ Збільшити", "zoom", 1, "alt") +
    '</div><div class="scroll"><div class="map" style="width:' +
    zoom * 100 +
    '%"><svg viewBox="0 0 400 500"><path fill="#a1b998" d="M0 0H230L192 85 123 132 0 101"/><path d="M-5 467Q120 400 217 444T410 384" stroke="#73a29f" stroke-width="49" fill="none"/><g fill="none" stroke="#fff6da" stroke-width="14"><path d="M0 110L303 361 401 300M75 0L130 102 278 52 342 331 305 428M0 310L184 322 336 253M182 0L198 241 192 430"/></g><path stroke="#ad774e" fill="none" stroke-width="9" d="M60 240L195 240 91 393"/><g stroke="#826649" fill="#c69672">' +
    Array.from(
      { length: 22 },
      (_, i) =>
        '<rect x="' +
        (28 + ((i * 97) % 327)) +
        '" y="' +
        (90 + i * 14) +
        '" width="21" height="13" transform="rotate(-10 200 250)"/>',
    ).join("") +
    '</g><g fill="#467355">' +
    Array.from(
      { length: 16 },
      (_, i) =>
        '<circle cx="' +
        (12 + i * 11) +
        '" cy="' +
        (18 + ((i * 17) % 62)) +
        '" r="9"/>',
    ).join("") +
    '</g><circle cx="196" cy="238" r="30" fill="#f4d899" stroke="#a56446"/><text x="374" y="27">Пн</text><text x="15" y="465">≈</text></svg>' +
    locations
      .map(
        ([name, x, y], i) =>
          '<button data-a="place" data-k="' +
          i +
          '" style="left:' +
          x +
          "%;top:" +
          y +
          '%" class="' +
          (place === i ? "active" : "") +
          '">' +
          name +
          "</button>",
      )
      .join("") +
    "</div></div><small>Охра · дороги до церкви та лікарні. Схема без геолокації.</small>" +
    (place < 0
      ? ""
      : section(locations[place][0], locations[place][3]) +
        (localCards.map(card).join("") ||
          (road ? "<p>Оплату ще не оголошено.</p>" : "")))
  );
}
function inbox() {
  return (
    "<h2>Запити</h2>" +
    (s.asks || [])
      .map((q) =>
        section(
          q.who,
          "<p>" +
            e(q.text) +
            "</p><small>Приватний спогад</small><p>" +
            e(q.memory || "Дивіться власні спогади в архіві.") +
            "</p>" +
            (q.a == null && !s.paused
              ? (q.docs ? list("doc" + q.who, q.docs) : "") +
                (q.detail
                  ? input(
                      "note" + q.who,
                      "Уточнення до А · тільки те, що знаєш",
                    )
                  : "") +
                q.opts
                  .map((v, i) =>
                    btn(
                      (i ? "Б. " : "А. ") + v,
                      "answer",
                      q.who + "|" + i,
                      "pick",
                    ),
                  )
                  .join("")
              : "Відповідь зафіксовано або гра на паузі."),
        ),
      )
      .join("") +
    (!s.asks?.length ? "<p>Активних вхідних звернень немає.</p>" : "") +
    ((s.outgoing || []).length
      ? "<h3>Вихідні цього раунду</h3>" +
        s.outgoing
          .map((q) =>
            section(
              q.code + " · " + q.to,
              "<p>" + e(q.text) + "</p><p>" + e(q.status) + "</p>",
            ),
          )
          .join("")
      : "") +
    s.log
      .filter(
        (x) => x.cat === "Запити від інших" || /З\d\d/.test(x.src + x.text),
      )
      .reverse()
      .map(card)
      .join("")
  );
}
function actions() {
  let h = s.phase,
    out = "";
  if (s.paused) return "<p>Сайрус зупинив відлік. Архів доступний.</p>";
  if (timed.includes(h)) {
    let open = h === "Вибір" || !s.done;
    if (s.r === 13) {
      out = s.guess
        ? "<p>Збережено · " + e(s.guess.who) + " · " + e(s.guess.why) + "</p>"
        : "";
      if (open)
        out +=
          list("suspect", s.suspects) +
          '<label>Час події та зайва зачіпка<textarea id="why" maxlength="600"></textarea></label>' +
          btn("Подати версію", "guess");
    } else {
      out = s.chosen
        ? '<p class="badge">Збережено · ' +
          e(s.menu[s.chosen[0]][s.chosen[1]]) +
          "</p>"
        : "<p>Якщо час спливе · " + e(s.menu[0][0]) + "</p>";
      if (open)
        out += s.menu
          .map((ar, i) =>
            ar
              .map((name, j) =>
                h !== "Вибір" && /^З\d/.test(name)
                  ? ""
                  : btn(
                      i +
                        1 +
                        (ar.length > 1 ? "абвгдеєжзиіклмнопр"[j] : "") +
                        ". " +
                        name,
                      "choice",
                      i + "|" + j,
                      s.chosen?.[0] === i && s.chosen[1] === j
                        ? "active"
                        : "pick",
                    ),
              )
              .join(""),
          )
          .join("");
      if (h === "Запити")
        out += btn(
          "Вхідні · " + s.asks.filter((q) => q.a == null).length,
          "tab",
          2,
        );
    }
  }
  if (h === "Конверти")
    out = s.done
      ? "Рішення закрито."
      : (s.box ? btn("Залишаю · " + s.box, "keep", "1") : "") +
        btn("Пас", "keep", "0", "alt");
  if (h === "Ультиматум")
    out =
      s.reserve && !s.done
        ? btn("Прийняти виконання", "reserve", "1") +
          btn("Відступити й прийняти наслідок", "reserve", "0", "alt")
        : "<p>Очікуємо завершення приватної сцени.</p>";
  if (h === "Бюлетені")
    out = s.done
      ? "Бюлетень запечатано."
      : s.candidates.map((x) => btn(x, "vote", x)).join("");
  return (
    out +
    (s.sceneReply
      ? section(
          s.sceneReply === "promise"
            ? "Твої слова Луїзі"
            : "Твоя відповідь Сайрусові",
          '<textarea id="sceneReply" maxlength="400" aria-label="Відповідь"></textarea>' +
            btn("Зберегти в особистому архіві", "sceneReply", s.sceneReply),
        )
      : "") +
    Object.entries(s.special || {})
      .map(([key, v]) => btn(v, "special", key, "alt"))
      .join("")
  );
}
function participant() {
  if (!s.role)
    return (
      hero +
      section(
        "Очікуємо на трупу",
        "<p>" + e(s.name) + " · " + s.size + " / 6</p>",
      ) +
      details("Змінити дані", joinForm())
    );
  let unread = s.log.length - s.read;
  navigation([
    "Роль",
    "Раунд",
    "Запити" + (s.asks?.filter((x) => x.a == null).length ? " •" : ""),
    "Архів" + (unread ? " " + unread : ""),
    "Карта",
  ]);
  if (tab === 0)
    return (
      hero +
      "<h2>" +
      e(s.role) +
      "</h2>" +
      card(s.log[0]) +
      (s.goal ? section("Поточна мета", e(s.goal)) : "") +
      btn("До раунду", "tab", 1)
    );
  if (tab === 1)
    return (
      '<div class="label">' +
      e(s.role) +
      "</div><h2>" +
      e(s.phase) +
      "</h2>" +
      actions() +
      "<h3>Події раунду</h3>" +
      s.log
        .filter((x) => x.r === s.r)
        .reverse()
        .map(card)
        .join("")
    );
  return [null, null, inbox, archive, map][tab]();
}
function admin() {
  navigation(["Сцена", "Учасники", "Видача", "Журнал", "Доступ"]);
  let h = s.phase,
    t = timed.includes(h),
    roster = s.roster || [],
    lobby = h === "Лобі";
  if (tab === 4)
    return (
      section(
        "Безпека",
        '<a href="/book">Завантажити приватну книгу</a>' +
          input("pass", "Чинний пароль", "password") +
          passwordForm("change") +
          btn("Вийти", "logout", "", "alt"),
      ) +
      (s.roster
        ? details(
            "Видалення партії",
            "<p>Буде видалено всі ролі та архіви. Введіть чинний пароль вище й слово СКИНУТИ нижче.</p>" +
              input("reset", "Підтвердження") +
              btn("Видалити партію", "reset", "", "danger"),
          )
        : "")
    );
  if (!s.roster) return hero + btn("Створити партію", "create");
  const rows = roster
    .map(
      (x) =>
        '<div class="roster"><div>' +
        (x.online ? "●" : "○") +
        " " +
        e(x.name) +
        " · " +
        e(x.role || x.sex) +
        (x.done ? " ✓" : "") +
        "</div>" +
        btn(
          lobby ? "Вилучити" : "Замінити",
          lobby ? "remove" : "rebind",
          x.id,
          "mini alt",
        ) +
        "</div>",
    )
    .join("");
  if (tab === 1 || lobby)
    return (
      "<h2>Склад · " +
      roster.length +
      " / 6</h2>" +
      (lobby
        ? btn("Показати QR", "qr", "join") +
          btn("Змінити QR", "rotate", "", "alt")
        : "<p>Для заміни під час відліку спершу поставте паузу.</p>") +
      rows +
      (lobby && roster.length === 6
        ? roster.every((x) => x.online)
          ? btn("Роздати ролі", "start")
          : "<p>Дочекайтеся підключення всіх шістьох.</p>"
        : "") +
      (s.transfer
        ? section(
            "Заміна пристрою",
            s.transfer.pending
              ? "<p>Порівняйте з телефоном · " +
                  e(s.transfer.pin) +
                  "</p>" +
                  btn("Підтвердити перенесення", "approve")
              : btn("Відкрити QR перенесення", "qr", "move"),
          ) + btn("Скасувати заміну", "cancel", "", "alt")
        : "")
    );
  if (tab === 2)
    return (
      section(
        "Подія наживо",
        "<p>Перевірте аудиторію. Слова учасника не стають автоматично фактом.</p>" +
          list("to", ["Журнал", ...s.roles, "Усі"]) +
          '<textarea id="note" placeholder="Репліка, свідок або підтверджена обставина"></textarea>' +
          btn("Зафіксувати", "note"),
      ) +
      section(
        "Умови · позначайте лише те, що сталося",
        Object.entries(s.live)
          .map(([k, l]) => btn(l, "live", k, "alt"))
          .join(""),
      )
    );
  if (tab === 3)
    return (
      section("Місто", e(s.city)) +
      section("Роботи та прогони", notes(s.work.concat(s.stage))) +
      section(
        "Заклики",
        notes(Object.entries(s.calls).map((x) => x.join(" · "))),
      ) +
      section(
        "Журнал наживо",
        notes(s.notes) +
          (s.notes.at(-1)?.includes(" · Журнал · ")
            ? btn("Прибрати останню службову нотатку", "undoNote", "", "alt")
            : ""),
      ) +
      details(
        "Видача за цей раунд",
        notes(s.privateJournal.map((x) => x.role + " · " + x.src)),
      ) +
      section(
        "Ходи до фіналу",
        notes(
          s.journal
            .slice()
            .reverse()
            .map(
              ([r, p, v, a]) =>
                "Р" + r + " · " + p + " · " + v + (a ? " (авто)" : ""),
            ),
        ),
      )
    );
  let next =
    {
      "Перед вибором": "Почати відлік",
      Антракт: "До третього раунду",
      Знайомство: "Вступ Р1",
      Вступ: [1, 2, 10, 12].includes(s.r)
        ? "Продовжити вступ"
        : "Почати відлік",
      Зіставлення: "Почати збір версій",
      "Біля дверей": "До шатра",
      "Перед манежем": "Прогін IV",
      "Прогін IV": "До театру",
      Театр: "Зібрати конверти",
      Конверти: "Закрити конверти",
      Ультиматум: "Закрити ультиматум і відкрити бюлетені",
      "Результати ночі": "Видати приватну знахідку",
      Бюлетені: "Видати приватні результати ночі",
      Виявлення: "Відкрити сліди",
      Сліди: "Зіставити",
      Версії: "Назвати виконавця",
      Розкриття: "Розкрити голоси",
      Підсумки: "Відкрити епілог",
    }[h] || "Завершити сцену";
  let text = '<div class="label">Лише ведучому</div><h2>' + e(h) + "</h2>";
  if (t)
    text +=
      btn(s.paused ? "Продовжити" : "Зупинити таймер", "pause") +
      (h !== "Вибір" && !s.paused
        ? btn("Завершити раунд зараз", "finish", "", "danger")
        : "") +
      section(
        "Готовність",
        roster
          .map(
            (x) =>
              "<p>" +
              e(x.role) +
              " · " +
              (x.done ? "✓" : "…") +
              (x.online ? "" : " · офлайн") +
              "</p>",
          )
          .join("") +
          "<p>Чекаємо відповідей · " +
          s.requests.length +
          "</p>",
      );
  if (h === "Ультиматум")
    text += s.reserveReceived
      ? "<p>Відповідь отримано. Можна закрити ультиматум.</p>"
      : "<p>Очікуємо на приватну відповідь. Закриття без відповіді означає відмову.</p>";
  if (h === "Результати ночі")
    text +=
      "<p>Результат бачить лише виконавець. Наступна дія видасть знахідку одному персонажу.</p>";
  if (s.finder && h === "Виявлення")
    text +=
      "<p>Знахідку отримав персонаж " +
      e(s.finder) +
      ". Дайте час на приватну сцену.</p>";
  if (s.actor) text += section("Виконавець", e(s.actor));
  if (s.versions)
    text += section(
      "Версії",
      notes(
        Object.entries(s.versions).map(
          ([p, x]) => p + " · " + x.who + " · " + x.why,
        ),
      ),
    );
  if (h === "Конверти" || h === "Бюлетені")
    text += "<p>Отримано " + roster.filter((x) => x.done).length + " / 6</p>";
  if (s.actionPrompts.length)
    text += details("Вибори цього раунду · службове", notes(s.actionPrompts));
  if (h === "Вступ" && [1, 2, 10, 12].includes(s.r))
    text +=
      "<p>Спочатку проведіть вступ. На наступному екрані дайте учасникам час прочитати приватні картки до відліку.</p>";
  text +=
    details("Місто та роботи", notes([s.city, ...s.work, ...s.stage])) +
    details("Публічні картки", notes(s.cityEvents.map((x) => x.text))) +
    s.guide
      .map(
        (x) =>
          "<article><small>Сценарій · службова вказівка</small><p>" +
          e(x) +
          "</p></article>",
      )
      .join("");
  if (s.flags.independent)
    text +=
      '<label>Рішення Філомени<select id="choirDecision">' +
      [
        ["", "Залишитися з Домініком"],
        ["independent", "Вести хор незалежно за підтримки"],
        ["left", "Залишити службу"],
      ]
        .map(
          ([value, label]) =>
            '<option value="' +
            value +
            '"' +
            (s.checked.includes(value) ? " selected" : "") +
            ">" +
            label +
            "</option>",
        )
        .join("") +
      "</select></label>";
  if (!t && h !== "Епілог")
    text +=
      Object.entries(s.flags)
        .filter(([key]) => !["independent", "left"].includes(key))
        .map(
          ([k, v]) =>
            '<label><input type="checkbox" value="' +
            k +
            '" ' +
            (s.checked.includes(k) ? "checked" : "") +
            "> " +
            e(v) +
            "</label>",
        )
        .join("") + btn(next, "next");
  return text;
}
function render() {
  let inputs = [...main.querySelectorAll("input,select,textarea")]
    .filter((x) => x.id || x.type === "checkbox")
    .map((x) => [x.id, x.value, x.checked, x === document.activeElement]);
  let expanded = [...main.querySelectorAll("details[open] summary")].map(
    (x) => x.textContent,
  );
  $("nav").innerHTML = "";
  main.innerHTML =
    s.view === "pending"
      ? section(
          "Очікуємо на Сайруса",
          "Покажіть ведучому цей ідентифікатор · " + e(sessionStorage.movePin),
        )
      : s.view === "host"
        ? admin()
        : s.view === "player"
          ? participant()
          : guest();
  for (let d of main.querySelectorAll("details"))
    d.open = expanded.includes(d.querySelector("summary").textContent);
  for (let [id, v, c, f] of inputs) {
    let node = id
      ? $(id)
      : [...main.querySelectorAll("input[type=checkbox]")].find(
          (x) => x.value === v,
        );
    if (!node) continue;
    if (node.type === "checkbox") node.checked = c;
    else if (
      node.tagName !== "SELECT" ||
      [...node.options].some((x) => x.value === v)
    )
      node.value = v;
    if (f) node.focus({ preventScroll: true });
  }
  showCards();
}
document.onchange = showCards;
document.addEventListener("click", async (ev) => {
  let b = ev.target.closest("[data-a]");
  if (!b) return;
  try {
    ctx ??= new AudioContext();
    ctx.resume();
  } catch {}
  let { a, k } = b.dataset;
  const send = (fields = {}, msg = "") => {
    joinedAt = Date.now();
    return command(a, fields, msg);
  };
  if (a === "tab") {
    tab = +k;
    main.innerHTML = "";
    render();
    window.scrollTo(0, 0);
    return;
  }
  if (a === "close") return modal.close();
  if (a === "qr")
    return popup(
      '<div class="center"><h2>' +
        (k === "move" ? "Перенесення" : "Останній вихід") +
        '</h2><img alt="QR" src="/qr?mode=' +
        k +
        '"><p>Відскануйте камерою телефона</p></div>',
    );
  if (a === "place" || a === "zoom") {
    if (a === "place") place = +k;
    else zoom = Math.min(3, Math.max(1, zoom + 0.5 * +k));
    render();
    return;
  }
  if (["setup", "recover", "change"].includes(a)) {
    if (val("new") !== val("repeat")) return alertBox("Паролі не збігаються");
    return send({
      pass: val("pass"),
      new: val("new"),
      key: val("recovery") || params.get("setup"),
    });
  }
  if (a === "login") return send({ pass: val("pass") });
  if (a === "join")
    return send({
      name: val("name"),
      sex: val("sex")[0],
      key: params.get("join"),
    });
  if (a === "move") return send({ key: params.get("move") });
  if (a === "choice") {
    let [i, j] = k.split("|").map(Number);
    if (confirm(s.menu[i][j] + "?")) send({ i, j }, "Збережено");
    return;
  }
  if (a === "guess")
    return command(
      "choice",
      { who: val("suspect"), why: val("why") },
      "Версію збережено",
    );
  if (a === "answer") {
    let [who, id] = k.split("|");
    if (confirm("Надіслати відповідь?"))
      send({ who, a: +id, doc: val("doc" + who), note: val("note" + who) });
    return;
  }
  if (a === "share")
    return popup(
      '<h2>Передати уривок</h2><p>Видаліть зайві слова, зберігши точний текст уривка.</p><textarea id="excerpt" aria-label="Уривок">' +
        e(s.log[k - 1].text) +
        "</textarea>" +
        list(
          "recipient",
          s.others.filter((x) => x !== s.role),
        ) +
        btn("Передати", "shareNow", k),
    );
  if (a === "shareNow") {
    if (confirm("Адресат · " + val("recipient") + "?"))
      command("share", {
        id: +k,
        to: val("recipient"),
        excerpt: val("excerpt").trim(),
      });
    return;
  }
  if (a === "sceneReply")
    return send({ scene: k, text: val("sceneReply") }, "Збережено");
  if (a === "read") return send({ id: s.log.length });
  if (a === "note") {
    if (
      confirm("Отримувач · " + val("to") + "?") &&
      (await send({ to: val("to"), text: val("note") }, "Зафіксовано"))
    )
      $("note").value = "";
    return;
  }
  if (a === "next") {
    let pending = 6 - s.roster.filter((x) => x.done).length;
    if (
      ["Бюлетені", "Конверти"].includes(s.phase) &&
      pending &&
      !confirm("Немає " + pending + " рішень. Закрити з пропусками?")
    )
      return;
    if (
      s.phase === "Ультиматум" &&
      !s.reserveReceived &&
      !confirm("Відповідь ще не надійшла. Зарахувати відмову?")
    )
      return;
    if (confirm(b.textContent + "?")) {
      let flags = [...document.querySelectorAll("input:checked")].map(
        (x) => x.value,
      );
      if (val("choirDecision")) flags.push(val("choirDecision"));
      await send({ flags });
      window.scrollTo(0, 0);
    }
    return;
  }
  if (a === "pause") return send();
  if (a === "finish") {
    if (
      confirm(
        "Без ходу · " +
          s.roster.filter((x) => !x.done).length +
          ". Без відповіді · " +
          s.requests.length +
          ". Закрити зараз? " +
          (s.r === 13
            ? "Пропуски залишаться порожніми."
            : "Пропущені ходи отримають №1."),
      )
    )
      send({ confirm: true });
    return;
  }
  if (!confirm(b.textContent + "?")) return;
  send({
    key: k,
    id: k,
    yes: k === "1",
    who: k,
    pin: s.transfer?.pin,
    pass: val("pass"),
    confirm: val("reset"),
  });
});
setInterval(clock, 400);
setInterval(poll, 1200);
document.addEventListener("visibilitychange", poll);
poll();
