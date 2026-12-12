"""Server-authoritative story, indexed by round, role and original slot."""

from story import *
import secrets, time
from collections import Counter

A = "Усі"
N = "Ні за кого"
FIRST, IN, MEM, OWN, GIFT, PUB, LOG = (
    "Першознання",
    "Запити від інших",
    "Спогади",
    "З’ясовано власноруч",
    "Передано мені",
    "Публічні події",
    "Мої рішення",
)
TAX = ["Збір 60", "Пільга"]
ROADS = ["Лікарня", "Площа біля церкви"]
WORK = [
    "Готувати церкву",
    "Репетирувати хор",
    "Написати проповідь",
    "Слухати сповіді",
    "Приватно репетирувати",
    "Підготувати обладнання",
]
STOP, DEAL, BREAK = "Заборонено", "Угода", "Розірвано"
WR = [
    "Список виїзду трупи",
    "Дозвіл міста",
    "Розпитати писаря про свою родину",
    "Висновок про гімнастку",
    "Справжня причина вироку",
]


def check(ok, msg="Дія недоступна. Оновіть екран."):
    if not ok:
        raise ValueError(msg)


def clean(s, limit=600):
    check(isinstance(s, str) and 0 < len(s.strip()) <= limit, "Перевірте довжину поля")
    return s.strip()


def newgame():
    return dict(
        ver=VERSION,
        id=secrets.token_hex(12),
        phase="Лобі",
        invite=secrets.token_urlsafe(24),
        players={},
        r=0,
        step=0,
        rev=0,
        logs={p: [] for p in R},
        flags={},
        choices={},
        asks=[],
        later=[],
        used=[],
        cash=60,
        roads={},
        park="Без рішення",
        tax="",
        cart="",
        work=[],
        stage=[],
        calls={},
        prep={},
        keep={},
        vote={},
        guess={},
        history=[],
        answers={},
        result={},
        sent=[],
        targets={},
        facts={},
        read={},
        hostlog=[],
        paused=False,
    )


def flag(s, k):
    return s["flags"].get(k, False)


def mark(s, k, v=True):
    s["flags"][k] = v


def give(s, p, text, kind=OWN, source="Подія", once="", share=False):
    if not text:
        return
    for person in R if p == A else [p]:
        if once and person + once in s["used"]:
            continue
        if once:
            s["used"].append(person + once)
        arr = s["logs"][person]
        arr.append(
            dict(
                id=len(arr) + 1, r=s["r"], cat=kind, src=source, text=text, share=share
            )
        )


def public(s, text):
    give(s, A, text, PUB, "Місто")


def memory(s, p, text):
    give(s, p, text, MEM, "Особистий спогад", text)


def card(s, p, i):
    give(
        s,
        p,
        cards[i],
        PUB if p == A else MEM,
        "Місто" if p == A else "Особиста картка",
        str(i),
        i in [228, 356, 436, 452, 580],
    )


def later(s, p, t, src="Результат дії", cat=OWN, share=True):
    if s["r"] == 12:
        give(s, p, t, cat, src, share=share)
    else:
        s["later"].append([p, t, cat, src, "", share])


def goal(s, p, text):
    s["targets"][p] = text
    give(s, p, text, MEM, "Мета", text)


def family(s):
    memory(s, J, quote(85))


def sister(s):
    memory(s, F, quote(79) + "»")


def guilt(s):
    memory(s, Z, quote(84, -1))
    mark(s, "guilt")


def love(s):
    memory(s, J, quote(86))
    mark(s, "love")


def court(s):
    memory(s, G, quote(83, 1))
    mark(s, "court")


def cost(s, amount):
    s["cash"] += amount
    for p in (K, G):
        give(
            s,
            p,
            "Залишок "
            + str(max(0, s["cash"]))
            + " фр. Борг "
            + str(max(0, -s["cash"]))
            + " фр.",
            OWN,
            "Скарбник",
        )


def civic(s):
    return (
        f"Каса {max(0,s['cash'])} фр. Борг {max(0,-s['cash'])}. Дороги: "
        + (
            ", ".join(
                k + (" відкрита" if v <= s["r"] else " оплачена")
                for k, v in s["roads"].items()
            )
            or "немає оплачених"
        )
        + f". Податок: {s['tax'] or 'не вирішено'}. Вечір: {20 if flag(s,'party') and s['r']>=5 else 0}. Внесок: {40 if flag(s,'money') else 0}. Парк: {s['park']}. Віз: {s['cart'] or 'немає'}. Прохід: "
        + ("узгоджено" if flag(s, "pass") else "не узгоджено")
    )


def carts(s):
    opts = []
    if s["cash"] >= 20:
        opts += ["Платний віз · 20"]
    if s["tax"] != TAX[0] and (s["tax"] == TAX[1] or flag(s, "pass")):
        opts += ["Віз купців"]
    if s["r"] == 11 and flag(s, "report"):
        opts += ["Черговий віз за відкритим звітом"]
    return [
        x for x in (opts or (["Віз Сайруса"] if s["r"] < 11 else [])) if x != s["cart"]
    ]


def parkchoices(s):
    return {
        DEAL: ["Захистити угоду", "Розірвати за 20"],
        BREAK: ["Захистити заборону"],
        STOP: ["Захистити заборону"],
    }.get(s["park"], ["Зупинити роботи"])


def options(s, p):
    n = s["r"]
    out = []
    for i, (label, res) in enumerate(menus[n, p]):
        key = f"{n}{R.index(p)}{i}"
        variants = [label]
        code = label.split()[0]
        if code in questions:
            variants = [label + " · " + questions[code][0]]
        if code in writer:
            variants = [code + " · " + WR[int(code[1]) - 1]]
        if (
            i == 0
            and p in (F, D, Z, J)
            and not (p == D and n == 9 or p == Z and n == 9)
        ):
            seq = {F: WORK[:2], D: WORK[2:4], Z: WORK[4:5], J: WORK[5:]}[p]
            if n < 3 and p in [F, D]:
                seq = (
                    [seq[n - 1]]
                    if not (n == 1 and p == F and flag(s, "wood"))
                    else [WORK[1]]
                )
            variants = [x for x in seq if x not in s["work"]]
            if n == 12 and p == Z:
                variants += ["Прийняти умови відходу"]
        if key == "941" and WORK[4] in s["work"]:
            variants = ["Бути на прогоні · номер підготовлений"]
        if n == 12 and i == 2:
            variants = ["Конверт · " + b for b in boxes[p]]
        if p == K:
            roads = [x for x in ROADS if x not in s["roads"] and s["cash"] >= 60]
            tax = [] if s["tax"] else TAX
            if key == "120":
                variants = roads
            if key in ["220", "521"]:
                variants = tax
            if key == "520":
                variants = (
                    ["Прийняти внесок"] if flag(s, "party") else ["Влаштувати вечір"]
                )
            if key == "620":
                variants = (
                    roads
                    + tax
                    + (
                        ["Прийняти внесок"]
                        if flag(s, "party") and not flag(s, "money")
                        else []
                    )
                    + ["Огляд парку"]
                )
            if key == "820":
                variants = carts(s)
            if key in ["821", "1220"]:
                variants = parkchoices(s)
            if key in ["920", "1020"]:
                variants = carts(s) + roads + tax + ["Відкритий звіт про 80"]
            if key == "1122":
                variants = ["Відкласти · " + x for x in carts(s)] + [
                    "Передати справу колишнього мера на розгляд"
                ]
        if key in ["341", "542"]:
            variants = ["Подати номер під власним ім’ям"]
            if flag(s, "star") and not flag(s, "booking"):
                variants += ["Подати номер під зірочкою"]
        if key == "911":
            variants = ([WORK[2]] if WORK[2] not in s["work"] else []) + [
                "Виголосити заяву"
            ]
        if key == "1041":
            variants = [
                (
                    "Прийняти пропозицію"
                    if flag(s, "audition")
                    else "Домовитись про пізніший перегляд"
                )
            ]
        if key == "1101" and flag(s, "fight"):
            variants += ["Підслухати сварку"]
        if key == "1152":
            variants = ["Забрати свою кореспонденцію"] + [
                "Довірити історію · " + r for r in R if r != J
            ]
        if key == "1201":
            variants = ["Дати свідчення на службі", "Запитати костюмерку про Жизель"]
        if key == "1211":
            variants = ["Виступити проти цирку", "Відкликати заклик"]
        if key in ["930", "1230"]:
            variants = ["Проти Клодін", "Проти цирку"]
        if key == "1241":
            variants = ["Розповісти власну версію"] + (
                ["Захистити ангажемент"] if flag(s, "audition") else []
            )
        if key == "1251":
            variants = ["Оприлюднити справу батьків"] + [
                "Передати справу · " + x for x in R if x != J
            ]
        if key in ["131", "331"]:
            variants = ["Кампанія · відкритися", "Кампанія · мовчати"]
        if code in writer and flag(s, p + code) and not (code == "П3" and n == 7):
            variants = []
        if not variants:
            variants = [
                (
                    "Попросити підтвердження власного факту перед містом"
                    if any(x["share"] for x in s["logs"][p])
                    else "Спостерігати"
                )
            ]
        out.append(variants)
    return out


def selected(s, p):
    i, j = s["choices"][p][:2]
    return s["menu"][p][i][j]


def slot(s, p, i):
    return s["choices"][p][0] == i


def sent(s, code):
    return any(q["code"] == code for q in s["asks"])


def dispatch(s):
    for p in s["choices"]:
        name = selected(s, p)
        c = name[:3]
        if c not in questions:
            continue
        dest = next(x for x in R if x[:4] == name.split(" до ")[1][:4])
        title, mem, a, b = questions[c]
        if c == "З01":
            memory(s, D, quote(80))
        if c in ["З07", "З15", "З22"]:
            memory(s, Z, quote(84, 2)) if dest == Z or p == Z else None
        if c == "З06":
            sister(s)
        if c in ["З04", "З11", "З14", "З21"]:
            memory(s, G, quote(83))
        if c in ["З11", "З14", "З04"]:
            goal(s, Z, quote(84, 1))
        if c in ["З26", "З34"]:
            court(s)
            memory(s, G, quote(83, 2))
        if c == "З35":
            guilt(s)
        if c == "З30":
            love(s)
        if c == "З19":
            if dest == J:
                love(s)
                mem = "Ти пригадуєш останній вихід Голубки й маєш її світлину."
                a = "«Це Голубка. Після її падіння номер зняли». Показую світлину."
            else:
                sister(s)
                mem = "Ти пам’ятаєш домашній підпис сестри."
                a = "Вдома вона підписувалася Коломбою і малювала птаха."
        if c == "З08":
            a = "Місто погодило один вечір. Парк — " + s["park"]
        if c == "З13":
            sister(s)
            a = "Ось що я встановила."
        if c == "З17":
            a = "Я говоритиму про таку справу"
        if c == "З23":
            a = (
                "Покажу матеріал"
                if flag(s, "folder")
                else "Сторож бачив, хто заходив у парк."
            )
        if c == "З24":
            a = (
                "Я вже знайшов прізвище Леру."
                if flag(s, "surname")
                else "Я шукаю родину й хочу звірити ім’я."
            )
        if c == "З25":
            a = "Сайрусу я не скажу."
        if c == "З28":
            a = "Він хоче, щоб я відступив. " + flag(s, "demand")
        if c == "З32":
            a = "Я Жуль Леру. Моя сім’я заслужила правду." + (
                " Я знаю, за що їх стратили." if flag(s, "sentence") else ""
            )
        if c == "З36":
            a = (
                "Якщо роботи зупиняться, я відкличу свій заклик."
                if dest in s["calls"]
                else "Я не кликатиму людей, якщо роботи зупиняться."
            )
        if c == "З37":
            a = "Я скажу, що знаю і чого від тебе чекаю."
        repeat = flag(s, p + c)
        if repeat:
            title = "Підтвердиш свою відповідь на найближчій спільній події?"
            a = "Так, підтверджу."
            b = "Залишу приватною."
        memory(s, dest, mem)
        give(s, dest, title, IN, p)
        q = dict(
            who=p, to=dest, code=c, text=title, opts=[a, b], repeat=repeat, memory=mem
        )
        if c == "З23" and flag(s, "folder") and not repeat:
            q["docs"] = ["Парк", "Коломба"]
        if c in ["З13", "З17", "З25", "З37"] and not repeat:
            q["detail"] = True
        s["asks"].append(q)


def finish_questions(s):
    for q in s["asks"]:
        p, d, c = q["who"], q["to"], q["code"]
        ans = q.get("a", -1)
        msg = q["opts"][ans] if ans >= 0 else "Відповіді поки немає"
        if ans >= 0:
            mark(s, p + c)
        if ans == 0 and not q["repeat"]:
            if c == "З04":
                mark(s, "theatreInterest")
            if c == "З16":
                mark(s, "surname")
            if c in ["З11", "З14"]:
                mark(s, "booking")
            if c == "З12":
                mark(s, "exchange")
            if c == "З23" and "docs" in q:
                msg += " · " + folder(s, q["doc"])
            if c == "З19" and d == J:
                mark(s, "photoDue")
            if c == "З22":
                mark(s, "preg")
            if c == "З26" or c == "З34":
                mark(s, "confessG")
            if c == "З33":
                mark(s, "recommendation")
                later(
                    s,
                    Z,
                    "Агент отримав твою версію через Гідеона. Гідеон може підтвердити тільки отримання та те, що бачив.",
                    "Театр · З33А",
                )
                give(
                    s,
                    G,
                    "Підтвердження агента: версію Жизель отримано. Це не порука за виступ у Р9.",
                    OWN,
                    "Театр · З33А",
                    share=True,
                )
            if c == "З35":
                mark(s, "truthZ")
            if q.get("detail"):
                msg += " " + q.get("note", "")
            mark(s, c + "А")
        if ans >= 0 and not flag(s, "cited") and c in ["З05", "З15", "З16", "З29"]:
            mark(s, "mail", msg)
        later(s, p, msg, d + " · " + c)
        give(s, d, msg, LOG, "Відповідь для " + p)


def folder(s, k):
    if k == "Коломба":
        mark(s, "former_mayor")
    if flag(s, "exchange"):
        mark(s, "exchangeDue")
    return quote(435, {"Парк": 1, "Коломба": 2, "Свідчення": 3}[k])


def city(s, key, v):
    n = s["r"]
    old = s["park"]
    v = v.removeprefix("Відкласти · ")
    if v in ROADS:
        s["roads"][v] = 8 if n <= 6 else 12
        cost(s, -60)
        public(
            s,
            "Оплачено ремонт дороги · "
            + v
            + ". Відкриття в Р"
            + str(s["roads"][v])
            + ".",
        )
    elif v in TAX:
        s["tax"] = v
        if v == TAX[0]:
            cost(s, 60)
    elif v in carts(s):
        s["cart"] = v
        if "20" in v:
            cost(s, -20)
    elif v.startswith("Прийняти внесок"):
        mark(s, "money")
        cost(s, 40)
    elif key in ["221", "520"]:
        mark(s, "party")
    elif key in ["121", "321"]:
        mark(s, "pass")
    elif key == "420":
        s["park"] = "Огляд зупинено"
    elif key == "421":
        s["park"] = "Попередня згода"
    elif key == "721":
        s["park"] = DEAL
    elif key == "720" or v == "Зупинити роботи":
        s["park"] = STOP
    elif v == "Розірвати за 20":
        s["park"] = BREAK
        cost(s, -20)
    elif v == "Відкритий звіт про 80":
        mark(s, "report")
        public(
            s,
            "Лікарняний журнал підтверджує один рейс. Гідеон підписав 80 франків за два.",
        )
    elif key == "1120":
        mark(s, "agree")
        if old in [DEAL, BREAK]:
            mark(s, "exclusive")
            public(s, "Клодін обіцяє цирку виняткове право на наступні сезони.")
        else:
            s["park"] = DEAL
    elif key == "1121":
        mark(s, "anti")
        public(s, "Клодін відхиляє вимогу Сайруса.")
    elif v.startswith("Передати справу колишнього мера"):
        mark(s, "signature")
        public(s, "Клодін передає справу колишнього мера на відкритий розгляд.")
    if s["park"] != old:
        public(s, "Сторож · парк. " + s["park"])
        if n == 4 and key == "421":
            mark(s, "gate", secrets.choice([4, 8, 12]))
        if n == 12 and s["park"] != DEAL:
            mark(s, "anti")
    if n == 5 and flag(s, "party"):
        cost(s, 20)
    if n == 5 and s["cash"] < 0:
        raise ValueError("Каса")
    if n == 6 and v == "Огляд парку":
        give(
            s,
            K,
            "Огляд парку: запланований манеж заходить за межу звичайної ярмаркової площі на заповідну ділянку. Чинний стан: "
            + s["park"]
            + ". Огляд сам по собі не надає дозволу.",
            OWN,
            "Огляд парку",
            share=True,
        )
    if n == 6 and v == "Прийняти внесок":
        public(s, "Скарбник підтвердив 40 франків від цирку.")


def act(s, p):
    n = s["r"]
    i = s["choices"][p][0]
    v = selected(s, p)
    key = f"{n}{R.index(p)}{i}"
    title, text = menus[n, p][i]
    give(s, p, v + (" · автовибір" if s["choices"][p][2] else ""), LOG, "Хід")
    s["history"].append([n, p, v, s["choices"][p][2]])
    if p == K:
        city(s, key, v)
    if v.startswith(("Спостерігати", "Попросити підтвердження")):
        return
    if p == F and v not in WORK:
        sister(s)
    if p == Z and (v in WORK or key == "242"):
        memory(s, Z, quote(84))
    if p == Z and ("театр" in v.lower() or key in ["141", "341", "542"]):
        goal(s, Z, quote(84, 1))
    if v[:3] in questions:
        return
    if v[:2] in writer:
        code = v[:2]
        mark(s, p + code)
        t = writer[code].replace("[стан із журналу]", s["park"])
        if code == "П3":
            if flag(s, "p3") and n == 7:
                t = "Відкритий покажчик · продаж дитини."
            mark(s, "p3")
            mark(s, "surname")
        if code == "П4":
            mark(s, "former_mayor" if p == K else "death")
        if code == "П5":
            mark(s, "sentence")
        if code == "П2" and n == 6:
            give(s, p, t, OWN, "Писар")
        else:
            later(s, p, t, "Писар · " + code)
        return
    if v in WORK or key == "941":
        job = WORK[4] if key == "941" else v
        if job not in s["work"]:
            s["work"].append(job)
        if key == "941":
            mark(s, "replacement")
            give(s, Z, "Помічникові вже наказано навчити заміну.")
        return
    if n == 12 and i == 2:
        s["prep"][p] = v.split(" · ")[1]
        return
    if key in ["130", "530", "630"]:
        give(s, G, civic(s), OWN, "Касир")
        return
    if key in ["230", "330", "430"]:
        later(
            s,
            G,
            {
                "": "Купці скаржаться на невизначеність.",
                TAX[0]: "Великі ятки скаржаться на збір. Перевезення платне.",
                TAX[
                    1
                ]: "Великі ятки скаржаться на нерівність. Дрібні купці готові дати віз.",
            }[s["tax"]],
        )
        return
    if key == "231":
        later(s, G, "Грошей від цирку в касі немає.")
        return
    if key in ["131", "331"]:
        if "відкритися" in v:
            public(s, "Гідеон оголосив свою кандидатуру.")
            mark(s, "candidate")
        return
    if key in ["431", "631"]:
        mark(s, "program")
    if key in ["141", "341", "542", "641", "741"]:
        mark(s, "booking")
        later(
            s,
            Z,
            (
                quote(222, 2)
                if key == "141"
                else "Театр зарезервував час на пробу в Р9."
                + (" Зірочку повернуто." if "зірочкою" in v else "")
            ),
            "Театр",
        )
        return
    if key in ["242", "442"]:
        mark(s, "understudy")
    if key == "301":
        mark(s, "poster")
        later(
            s,
            F,
            "Біля імені Голубки пташка, якою сестра підписувалася вдома. Під нею «Де мій дім».",
            "Афіша",
        )
        return
    if key in ["351", "552"]:
        mark(s, "surname")
    if key == "552":
        later(s, J, "На старій багажній бірці написано «Жуль Леру».")
        return
    if key == "651":
        mark(s, "folder")
        mark(s, "surname")
        family(s)
        give(s, J, quote(435), OWN, "Папка", share=True)
        return
    if key == "711":
        public(s, "Парк · " + s["park"])
        return
    if key in ["730", "731", "930", "1230", "1130"]:
        s["calls"][G] = (
            "Мерія" if key in ["731", "1130"] or v == "Проти Клодін" else "Цирк"
        )
    if key in ["811", "1012", "1112", "1211"]:
        if v == "Відкликати заклик":
            s["calls"].pop(D, None)
        elif key != "1012":
            s["calls"][D] = "Цирк"
    if key == "801":
        mark(s, "death")
        mark(s, "silence")
        later(
            s,
            F,
            "Коломба загинула. Звістки рідним не надіслали.",
            "Лікарська помічниця",
        )
        return
    if key == "831":
        mark(s, "withdraw")
        public(s, "Гідеон знімає кандидатуру.")
        give(s, G, T[528])
        return
    if key == "832":
        give(s, K, quote(441), GIFT, G)
        return
    if key in ["841", "1141"]:
        mark(s, "packed")
    if key == "901":
        mark(s, "dress")
        later(
            s,
            F,
            "Сайрус знав про вагітність ще до виступу. "
            + quote_from(text)
            + " Я заговорю перед третьою неділею.",
            "Костюмерка",
        )
        return
    if key == "452":
        later(
            s,
            J,
            "Відкритий покажчик · «продаж дитини». Батьків забрали під варту.",
            "Наглядач",
        )
        return
    if key == "921":
        mark(s, "former_mayor")
        later(
            s,
            K,
            "Колишній мер на прохання Сайруса оформив загибель Коломби як випадковість без розтину. Він заперечує, що знав про задум до виступу.",
            "Колишній мер",
        )
        return
    if key == "910":
        mark(s, "obey")
        s["calls"].pop(D, None)
    if key == "912":
        give(
            s,
            F,
            "Отець визнає, що переконав сестру їхати саму, збрехавши вам обом.",
            GIFT,
            D,
        )
        return

    if key == "940":
        mark(s, "trip")
        mark(s, "audition", flag(s, "booking") or slot(s, G, 1))
        mark(s, "guarantee", slot(s, G, 1))
        later(
            s,
            Z,
            (
                "Театр пропонує ангажемент."
                if flag(s, "audition")
                else "Відбулася лише коротка співбесіда."
            ),
            "Агент",
        )
        return
    if key == "931":
        return
    if key == "951":
        mark(s, "witness")
        mark(s, "readyWitness", flag(s, "sentence"))
        mark(s, "sentence")
        later(
            s,
            J,
            "Батьків стратили. Свідок бачив, як Сайрус приніс скаргу без підпису. Пояснення для суду змінили.",
            "Судовий свідок",
        )
        return
    if key == "1002":
        mark(s, "accuse")
        public(s, "Сайрус визнає, що затримав звістку. Називає це турботою про родину.")
        return
    if key == "1041":
        mark(s, "accepted" if flag(s, "audition") else "reschedule")
        return
    if key == "1052":
        public(s, "Джоселін — Жуль Леру. Він вимагає перегляду справи.")
        return
    if key == "1101":
        give(
            s,
            F,
            quote(666)
            + "\n"
            + quote(666, 1)
            + (" " + quote(666, 2) if flag(s, "knows") else ""),
            OWN,
            "За завісою",
        )
        mark(s, "heard")
        return
    if key == "1102":
        later(
            s,
            F,
            (
                "Костюмерка погоджується свідчити."
                if flag(s, "dress")
                else "Жизель допомогла приховати смерть Коломби."
            ),
            "Костюмерка",
        )
        mark(s, "speak", flag(s, "dress"))
        return
    if key == "1132":
        give(
            s,
            J,
            "Гідеон готовий пояснити свою роль наодинці. Почуй його версію.",
            GIFT,
            G,
        )
        return
    if key == "1152" and v.startswith("Забрати"):
        love(s)
        mark(s, "L1")
        give(
            s,
            J,
            T[623].split("конверт. ")[-1] + "\n" + T[624],
            OWN,
            "Л1 · лист Коломби",
            share=True,
        )
        return
    if key in ["1152", "1251"]:
        a = "Я Жуль Леру. Моїх батьків стратили за моє вбивство. Скаргу приніс Сайрус."
        if " · " in v:
            give(s, v.split(" · ")[1], a, GIFT, J)
        else:
            public(s, a)
        return
    if key == "1201" and v.startswith("Запитати"):
        give(
            s,
            F,
            "Жизель брала участь у приховуванні смерті Коломби.",
            OWN,
            "Костюмерка",
        )
        return
    if key == "1240":
        mark(s, "obeyZ")
        return
    if key == "1241" and v.startswith("Захистити"):
        mark(s, "defend")
        mark(s, "accepted")
        return
    if key == "910":
        public(
            s,
            "Домінік відкликає підтримку спротиву або заявляє, що парафія не заперечує.",
        )
        return
    if key in [
        "611",
        "811",
        "930",
        "1012",
        "1112",
        "1130",
        "1211",
        "1230",
        "730",
        "731",
    ]:
        public(s, p + " · " + v)
        return
    if key in ["531", "911", "1030", "1032", "1231", "1221", "1201", "1241"]:
        give(s, p, "Виступи перед присутніми. " + v, OWN, "Жива сцена")
        return
    if n == 12 or key in [
        "120",
        "220",
        "620",
        "820",
        "821",
        "920",
        "1020",
        "1120",
        "1121",
        "1122",
        "520",
        "521",
        "911",
    ]:
        if p == K:
            give(s, p, civic(s))
        return
    later(s, p, text, title)


def quote_from(t):
    return re.search("«([^»]+)»", t)[1]


# Phase transitions are deliberately explicit. Live declarations come from the host.
PRE = {
    1: [12, 183, 184, 185, 186, 187],
    2: [225, 226, 227, 232, 233],
    3: [269, 270, 272],
    4: [312, 313],
    5: [354, 355, 356, 357, 358, 359],
    6: [399],
    7: [439, 442, *range(446, 454)],
    8: [489, 490, 530],
    9: [532, 533, 534, 535, 536, 537, 572],
    10: [577, 578, 579, 582, 583, 584, 572],
    11: [621, 622, 626, 627, 631],
    12: list(range(668, 680)),
}
POST = {
    1: [222, 223],
    2: [233, 268, 269],
    3: [307, 308, 309, 310],
    4: [119, 120, 348, 349, 350, 351, 352],
    5: [394, 395, 396, 397],
    6: [440, 441, 434, 435, 436, 437, 438],
    7: [442, 451],
    8: [119, 120, 526, 527, 528, 529],
    9: [573, 574, 575],
    10: [618, 582],
    11: [666, 621],
    12: [714, 527],
}
EXTRA = {
    "Прогін II": [443, 444, 438],
    "Біля дверей": [715],
    "Перед манежем": [716],
    "Прогін IV": [717],
    "Театр": [718, 729, 733, 737, 741, 745, 749],
    "Конверти": [750],
    "Бюлетені": [751],
    "Результати ночі": [],
    "Ультиматум": [1109],
    "Виявлення": [1118, 1120],
    "Сліди": [1121],
    "Зіставлення": [1122],
    "Версії": [1122],
    "Антракт": [268, 269],
    "Розкриття": [1121],
    "Підсумки": list(range(1303, 1309)) + [1310],
    "Епілог": [1311],
}


def phase(s, k):
    s.update(phase=k, step=s["step"] + 1, paused=False, end=0)


def opening(s):
    phase(s, "Вступ")
    n = s["r"] = s["r"] + 1
    s.update(choices={}, asks=[], menu={})
    if n == 12:
        mark(s, "pulpit", False)
    if n in [5, 9]:
        s["work"] = [x for x in s["work"] if x in WORK[4:]]
    if n in [4, 7, 10]:
        s["work"] = [x for x in s["work"] if x in WORK[:4]]
    for item in s["later"]:
        give(s, *item)
    s["later"] = []
    f = lambda k: flag(s, k)
    if f("exchangeDue"):
        give(
            s,
            J,
            "Покажчик · продаж дитини. Батьків забрали під варту.",
            OWN,
            "Наглядач",
            "exchange",
        )
    if f("former_mayor"):
        card(s, K, 436)
    if f("photoDue"):
        mark(s, "photo")
    if f("photo"):
        give(
            s,
            F,
            "На світлині твоя сестра. На звороті її пташка.",
            OWN,
            "Світлина",
            "photo",
        )
    if f("death"):
        card(s, F, 312)
        card(s, F, 354)
    if f("surname"):
        family(s)
    if n == 1:
        public(s, T[12].split(". ", 1)[1])
        public(s, T[183])
        card(s, D, 185)
        memory(s, K, quote(82))
    if n == 2:
        public(s, T[225].split("Актори")[0])
        for p in [J, Z]:
            give(s, p, "Актори" + T[225].split("Актори")[1] + " " + quote(226))
        card(s, J, 227)
        card(s, J, 228)
        if f("booking") or f("theatreInterest"):
            card(s, Z, 232)
    if n == 3:
        public(s, T[272])
        memory(s, Z, quote(84, 2))
        if f("star"):
            card(s, Z, 270)
    if n == 4:
        public(s, "Перша неділя. Після ходів — служба.")
    if n == 5:
        public(
            s,
            "Сайрус пропонує дати артистів на вечір без гонорару й оплатити їхні витрати.",
        )
        card(s, K, 359)
        if f("teach"):
            give(s, F, quote(358), OWN, "Праля", share=True)
    if n == 6:
        public(s, "Після ходів — звіт Клодін, дебати й другий прогін.")
    if n == 7:
        if f("mail"):
            for p in [Z, J]:
                give(s, p, "Сайрус дослівно цитує листування трупи. " + f("mail"))
            mark(s, "cited")
        card(s, J, 446)
        s["park"] = "Самовільні роботи"
        if not f("gate"):
            mark(s, "gate", secrets.choice([8, 12]))
        public(s, T[447].split(".")[0] + ". " + quote(448))
        if f("money"):
            public(s, "Сайрус першим виголошує заявку.")
        if f("campaignKnown"):
            give(
                s,
                G,
                "Припини кампанію проти цирку. Інакше Клодін почує про твою участь.",
                MEM,
                "Сайрус",
            )
        if f("folder"):
            for p in [J, Z]:
                give(
                    s,
                    p,
                    "Сайрус помітив зникнення папки. Він розпитує, хто був біля шатра.",
                )
        card(s, K, 449)
        give(s, G, quote(450) + " " + quote(442))
        give(
            s, J, "Підпис у реєстрі показує, що нинішній фінансист переписував вироки."
        )
        for p in [K, D]:
            give(
                s,
                p,
                "Сторож показує місце постійного цирку на заповідній землі. Чинної угоди ще немає.",
            )
        card(s, K, 452)
    if n == 8:
        if f("campaignKnown") and f("continued"):
            give(
                s,
                K,
                "Сайрус називає Гідеона учасником кампанії проти цирку.",
                GIFT,
                "Сайрус",
            )
        public(s, T[489].split(". ", 1)[1])
        court(s)
        memory(s, G, quote(83, 2))
        give(s, G, quote(490), MEM, "Ультиматум")
        give(s, K, T[530].split(". ", 1)[1], OWN, "Нічний віз")
    if n in [8, 12]:
        public(
            s,
            "Дороги відкриті · "
            + (", ".join(k for k, v in s["roads"].items() if v <= n) or "жодна"),
        )
    if n == 9:
        if f("program"):
            public(s, "На прийомі купець повторює передвиборчу обіцянку Гідеона.")
        give(
            s,
            Z,
            quote(532)
            + (
                " Час на пробу зарезервовано."
                if f("booking")
                else "Без поруки сьогодні можлива лише співбесіда."
            ),
        )
        mark(
            s,
            "demand",
            (
                "Відокремись від Гідеона."
                if G in s["calls"]
                else "Підтвердь, що парафія не заперечує проти цирку."
            ),
        )
        give(
            s,
            D,
            quote(534)
            + " "
            + f("demand")
            + "\n"
            + quote(535)
            + "\n"
            + T[536].split(" Якщо Домінік")[0],
            MEM,
            "Вимога директора",
        )
        if not f("withdraw"):
            public(s, "Касир · 80 франків за два рейси, підпис Гідеона. Виконано один.")
        give(s, J, quote(537), MEM, "Архів")
        if f("pressure"):
            give(s, F, "Староста пропонує тобі вести хор без нагляду отця.")
    if n == 10:
        if f("mail") and not f("cited"):
            for p in [Z, J]:
                give(s, p, "Сайрус цитує твою пошту. " + f("mail"))
        give(
            s,
            F,
            (
                "Я готова повторити все на службі за твоєї згоди."
                if f("silence")
                else quote(577, int(bool(f("death"))))
            ),
            OWN,
            "Помічниця",
        )
        mark(s, "death")
        mark(s, "silence")
        card(s, F, 354)
        if not f("obey"):
            give(
                s,
                F,
                "Візьміть тільки одну. Другу я залишу при собі.",
                OWN,
                "Приписка Домініка",
                share=True,
            )
        public(s, quote(583))
        give(s, K, T[584].split(". ", 1)[1])
        family(s)
    if n == 11:
        demand = (
            "Пообіцяй виняткове право на наступні сезони."
            if s["park"] in [BREAK, DEAL]
            else "Погодь передачу парку."
        )
        mark(
            s,
            "threat",
            (
                "Агітація проти Клодін"
                if f("collusion")
                else (
                    "Оприлюднення домовленості колишнього мера"
                    if f("signature")
                    else "Розголос підпису колишнього мера"
                )
            ),
        )
        if f("collusion") and f("money") and not f("terms"):
            mark(s, "threat", "Оприлюднення умови внеску")
        give(
            s,
            K,
            demand
            + " "
            + (quote(621) if not f("signature") else "")
            + " "
            + f("threat")
            + (" Віз буде відкликано." if s["cart"] == "Віз Сайруса" else ""),
        )
        card(s, K, 436)
        give(s, J, quote(622))
        if not f("witness"):
            give(s, J, quote(627), MEM, "Архів")
            mark(s, "sentence")
        guilt(s)
        if f("knows") or f("accuse") or f("replacement") or f("expose"):
            mark(s, "fight")
            give(s, F, quote(631))
    if n == 12:
        if not f("agree"):
            if s["cart"] == "Віз Сайруса":
                s["cart"] = ""
            threat = f("threat")
            if threat == "Розголос підпису колишнього мера":
                mark(s, "signature")
            if threat == "Оприлюднення домовленості колишнього мера":
                mark(s, "collusion")
            if threat == "Оприлюднення умови внеску":
                mark(s, "terms")
            public(
                s,
                {
                    "Розголос підпису колишнього мера": writer["П4"],
                    "Оприлюднення домовленості колишнього мера": "На прохання Сайруса колишній мер закрив справу без розтину.",
                    "Оприлюднення умови внеску": "За 40 франків Клодін надала Сайрусові першість.",
                }.get(threat, "Сайрус агітує проти Клодін."),
            )
        good = bool(s["cart"] and ROADS[0] in s["roads"])
        mark(s, "saved", good)
        public(
            s,
            "У Луїзи почалися передчасні пологи. "
            + (
                "Віз · " + s["cart"]
                if good
                else "Бракує "
                + ", ".join(
                    x
                    for x, y in [
                        ("дороги", ROADS[0] not in s["roads"]),
                        ("воза", not s["cart"]),
                    ]
                    if y
                )
            ),
        )
        card(s, A, 670 if good else 671)
        give(
            s,
            Z,
            "На афіші наступного сезону молода прима. "
            + quote(673)
            + " "
            + (quote(673, 1) if f("knows") else "Я звернуся до всіх антрепренерів."),
        )
        if f("dress"):
            give(s, F, quote(674), OWN, "Костюмерка", share=True)
            if f("heard") or f("speak"):
                give(s, F, "Я готова повторити це на службі.", OWN, "Костюмерка")
        if f("proofZ"):
            give(s, Z, "Сайрус збирається назвати тебе єдиною винуватицею.")


def startclock(s, now):
    n = s["r"]

    if (
        n == 11
        and not flag(s, "fight")
        and any(flag(s, k) for k in ["knows", "expose", "accuse"])
    ):
        mark(s, "fight")
        give(s, F, quote(631))

    if n < 13:
        s["menu"] = {p: options(s, p) for p in R}
    phase(s, "Вибір")
    s.update(end=now + 180, answered={}, choices={})


def crisis_reminders(s):
    checkout = {p: v for r, p, v, _ in s["history"] if r == 11}
    crisis = {
        F: (
            "Філомена вже знає про смерть Коломби."
            if flag(s, "death")
            else "Доля Коломби для тебе ще не підтверджена."
        ),
        D: "Сайрус тиснув через давню рекомендацію та парафіяльну касу.",
        K: "Сайрус вимагав рішення щодо парку. Стан парку · " + s["park"] + ".",
        G: (
            "Ти зняв кандидатуру."
            if flag(s, "withdraw")
            else "Сайрус погрожував розголосом міських рахунків."
        ),
        Z: "Сайрус показав афішу з новою примою та пригрозив розголосом.",
        J: (
            "Архів підтвердив, що Сайрус вивіз Жуля живим."
            if flag(s, "recognition")
            else "Справу про зниклого хлопчика можна звірити з архівними записами."
        ),
    }
    consequences = {
        F: "Твоє рішення щодо служби ще попереду.",
        D: "Твою позицію на третій службі почує громада.",
        K: "Рейс до лікарні " + ("відбувся." if flag(s, "saved") else "зірвався."),
        G: (
            "Тебе не буде в бюлетені."
            if flag(s, "withdraw")
            else "Громада ще оцінить твою публічну позицію."
        ),
        Z: (
            "Агент уже бачив твій номер."
            if flag(s, "audition")
            else "Зарезервованого місця за підсумком показу немає."
        ),
        J: "Сам обери, що зі своїх знахідок розповіси іншим.",
    }
    for p in R:
        previous = (" Твій хід Р11 · " + checkout[p] + ".") if p in checkout else ""
        give(
            s,
            p,
            crisis[p] + previous + " " + consequences[p],
            MEM,
            "Нагадування перед вибором",
            "crisis12",
        )


def dream(s):
    if flag(s, "avoid") or flag(s, "dream"):
        return
    card(s, J, 676 if s["park"] == DEAL else 677)
    mark(s, "dream")


def resolve(s):
    if s["r"] == 13:
        phase(s, "Версії")
        return
    for p in R:
        if p not in s["choices"]:
            s["choices"][p] = [0, 0, True]
    for p in (K, G, F, D, Z, J):
        act(s, p)
    n = s["r"]
    phase(s, "Подія")

    if n == 2 and WORK[3] in s["work"] and selected(s, D) == WORK[3]:
        later(s, D, "Купці бояться втратити площу на місяці.", "Сповідь", MEM, False)
    if n == 3:
        card(s, Z, 307)
    for p in R:
        v = selected(s, p)
        if v.startswith("Попросити підтвердження"):
            give(
                s,
                p,
                "Назви ведучому власний факт і його джерело. Свідок може підтвердити тільки побачене.",
                OWN,
                "Свідчення",
            )
    if n in [4, 8, 12]:
        w = s["work"]
        both = set(WORK[:2]) <= set(w)
        if both:
            give(s, F, T[133 + (n // 4 - 1) * 5])
        if WORK[2] in w:
            give(s, D, T[132 + (n // 4 - 1) * 5])
        if WORK[3] in w:
            if n == 4:
                card(s, D, 348)
            if flag(s, "gate") == n:
                give(s, D, quote(119), MEM, "Сповідь")
        else:
            public(s, quote(119, 1))
        public(
            s,
            "Хор · "
            + (
                "готовий"
                if both
                else (
                    "розходиться з органом"
                    if WORK[0] in w
                    else "пропускає вступ" if WORK[1] in w else "спів зривається"
                )
            )
            + ". Проповідь · "
            + ("підготовлена" if WORK[2] in w else "імпровізація"),
        )
        if n == 4:
            sister(s)
            card(s, F, 312)
            card(s, D, 81)
            memory(s, D, quote(80, 1))
            give(s, D, quote(352))
        if n == 8:
            give(s, D, quote(526))
            give(s, F, " / ".join(quote(529, i) for i in range(3)))
        if n == 12 and D in s["calls"] and slot(s, D, 1):
            mark(s, "cashProof")
            public(s, "Староста підтверджує приховану парафіяльну касу.")
    if n == 5:
        public(
            s,
            "Збір · "
            + str(20 * int(flag(s, "party")) + 40 * int(flag(s, "money")))
            + " фр. Внесок цирку · "
            + str(40 * int(flag(s, "money")))
            + ". "
            + quote(397),
        )
        court(s)
        if flag(s, "surname"):
            give(s, J, "Хлопчика звали Жуль.", MEM, "Архів")
    if n == 6:
        for p in [G, K]:
            give(s, p, civic(s), OWN, "Відомість дебатів")
        give(
            s, G, quote(441) + " Ти знав, що другого рейсу не було.", MEM, "До дебатів"
        )
        public(s, "Дебати Клодін та Гідеона.")
    if n == 9:
        if flag(s, "guarantee"):
            give(s, Z, quote(575))
        if slot(s, G, 1):
            public(s, "Гідеона бачили з агентом.")
    if n in [3, 9]:
        runshow(s)


def runshow(s):
    n = s["r"]
    gear = WORK[5] in s["work"]
    rep = WORK[4] in s["work"]
    result = "Зрив" if not gear else "Вдалий номер" if rep else "Невдалий номер"
    if n == 9:
        mark(s, "replaceFirst", flag(s, "trip") or (gear and not rep))
        if flag(s, "trip"):
            result = "Заміна відкриває прогін" if gear else "Зрив"
        if flag(s, "replaceFirst"):
            mark(s, "replacement")
            later(s, Z, "Перший вихід передано молодій артистці.", "Трупа")
    if n == 12:
        first = (
            "Жизель"
            if rep and (not flag(s, "replaceFirst") or flag(s, "returnFirst"))
            else "молода артистка"
        )
        if gear:
            result += " · першою виходить " + first
        public(s, result)
    s["stage"].append(result)
    if n < 12:
        for p in (Z, J):
            if (
                n == 6
                and p == J
                and flag(s, "folder")
                or n == 9
                and (p == J and flag(s, "witness") or p == Z and flag(s, "trip"))
            ):
                continue
            give(s, p, result, OWN, "Прогін " + str(n // 3))
    if n == 3:
        if gear and rep:
            give(s, J, "Помічник перемальовує декорації для другої виконавиці.")
        elif gear:
            give(s, Z, quote(308, -1))
    if n == 6 and gear and rep:
        give(s, Z, quote(444))
        mark(s, "replacement")


def theatre(s):
    f = lambda k: flag(s, k)
    idx = (
        0
        if not f("audition")
        else (
            1
            if f("proofZ")
            else (
                2
                if not f("accepted")
                else (
                    3
                    if (not f("obeyZ") or f("coverZ"))
                    and not (f("guarantee") or f("defend"))
                    else 4
                )
            )
        )
    )
    mark(s, "contract", idx == 4)
    give(
        s,
        Z,
        quote(729 + idx * 4)
        + (
            " Речі готові, можна піти."
            if idx == 4 and f("packed")
            else " Потрібно оформити відхід." if idx == 4 else ""
        ),
        OWN,
        "Театральний агент",
        "theatre-" + str(idx),
    )


TIMED = ["Вибір", "Запити", "Додаткова хвилина"]


def tick(s, now):
    if s["paused"]:
        return
    while s["phase"] in TIMED and now >= s["end"]:
        if s["phase"] == "Вибір":
            if s["r"] < 13:
                dispatch(s)
            offline = now - s["end"] > 5 and s["asks"]
            s.update(phase="Запити", end=s["end"] + 120)
            if offline:
                s.update(paused=True, left=120, technical=True)
                return
        elif s["phase"] == "Запити":
            finish_questions(s)
            if len(s["choices"]) < 6:
                s.update(phase="Додаткова хвилина", end=s["end"] + 60)
            else:
                resolve(s)
        else:
            resolve(s)


def candidates(s):
    allowed = [] if flag(s, "reserveLoss") == K else [K]
    return allowed + ([] if flag(s, "withdraw") else [G]) + [N]


def seal_ballots(s, actor):
    s["actor"] = actor
    phase(s, "Бюлетені")
    s["syrus"] = (
        K
        if K in candidates(s)
        and (s["park"] == DEAL or flag(s, "exclusive"))
        and not flag(s, "anti")
        else G if flag(s, "pro") and not flag(s, "withdraw") else N
    )


def finale(s):
    who = s["actor"]
    s["r"] = 13
    phase(s, "Результати ночі")
    give(
        s,
        who,
        "Ти виконавець. Сайрус загинув. Твоя картка місця: " + s["prep"][who],
        MEM,
        "Результат ночі",
    )


def finder(s):
    return F if s["actor"] != F else D


def discover(s):
    phase(s, "Виявлення")
    kind = s["prep"][s["actor"]]
    give(
        s,
        finder(s),
        "Ти знаходиш Сайруса. Він не дихає. "
        + places[kind][0]
        + " Після першого дзвінка Сайрус був живий. На другий він не відповів. Прогін · "
        + s["stage"][-1],
        MEM,
        "Приватна знахідка",
    )


def traces(s):
    phase(s, "Сліди")
    names = set(s["prep"].values())
    for k in sorted(names):
        public(s, places[k][1])
    for p, k in s["prep"].items():
        give(s, p, evidence[k, p][0], MEM, "Особиста обставина")
    if len(s["prep"]) < 2:
        for i in [0, 1]:
            public(s, quote(1291, i))


def compare(s):
    phase(s, "Зіставлення")
    who = s["actor"]
    k = s["prep"][who]
    for p, b in s["prep"].items():
        if not flag(s, "readEvidence" + p):
            public(s, evidence[b, p][0])
    give(s, finder(s), places[k][2], MEM, "Висновок огляду")
    t = evidence[k, who][1]
    if "Якщо театр" in t:
        t = (
            t.split("Якщо")[0]
            if flag(s, "knows")
            else "Камерист почув «" + quote(1243, 1) + "»."
        )
    give(s, finder(s), t, MEM, "Часове свідчення")


def personal(s):
    v = Counter([s["vote"].get(p, N) for p in R] + [s["syrus"]])
    win = next((x for x in (K, G) if v[x] >= 4), "Ніхто")
    public(
        s,
        "Вибори · "
        + ", ".join(x + " " + str(v[x]) for x in candidates(s))
        + ". Переміг кандидат · "
        + win,
    )
    if not flag(s, "saved"):
        public(s, "Луїза вижила. За життя дитини ще борються.")
    theatre(s)
    for p in R:
        guess = s["guess"].get(p, {})
        give(
            s,
            p,
            (
                "Версія правильна"
                if guess.get("who") == s["actor"]
                else "Версія не збіглася" if guess else "Версію не подано"
            )
            + ". "
            + {
                F: "Що ти встановила про сестру? Хто відповів за її смерть? Що зробиш із листами?",
                D: (
                    "Статус втрачено."
                    if flag(s, "cashProof") or flag(s, "fraud")
                    else "Статус збережено. Обговоріть довіру громади."
                )
                + (
                    " Філомена залишила службу."
                    if flag(s, "left")
                    else (
                        " Філомена веде хор незалежно."
                        if flag(s, "independent")
                        else " Філомена лишилася з тобою."
                    )
                ),
                K: "Парк · "
                + s["park"]
                + ". "
                + (
                    "Ти зняла кандидатуру. "
                    if flag(s, "reserveLoss") == K
                    else "Результат виборів · " + win + ". "
                )
                + (
                    "Луїзу та Розу врятовано."
                    if flag(s, "saved")
                    else "Рейс не відбувся."
                )
                + (
                    " Твої слова Луїзі · «" + flag(s, "promiseLuiza") + "»."
                    if flag(s, "promiseLuiza")
                    else ""
                ),
                G: (
                    "Ти знявся з виборів."
                    if flag(s, "withdraw")
                    else "Підсумок виборів · " + win
                ),
                Z: (
                    "Театр підтвердив ангажемент. "
                    if flag(s, "contract")
                    else "Ангажемент не підтверджено. "
                )
                + "Чи можеш справді піти?",
                J: "Що з’ясовано про родину? Як відповів Гідеон?"
                + (
                    " Ти прочитав, хто твій рідний батько. Кого ти називаєш батьком?"
                    if flag(s, "mother")
                    else ""
                )
                + (" Чи розповіси про дитину?" if flag(s, "L1") else "")
                + (
                    " Твоя відповідь Сайрусові · «" + flag(s, "dreamReply") + "»."
                    if flag(s, "dreamReply")
                    else ""
                ),
            }[p],
            OWN,
            "Особистий фінал",
        )


def controls(s):
    n = s["r"]
    h = s["phase"]
    fields = {}
    if h == "Вступ":
        fields = {
            1: {"wood": "Домінік прийняв допомогу столярів"},
            2: {"ticketSeen": "Жизель бачила квиток"},
            7: {"terms": "Клодін оголосила умову внеску"},
            12: {"avoid": "Джоселін відмовився бачити директора"},
        }.get(n, {})
    if h == "Подія":
        fields = {
            2: {
                "went": "Джоселін відвідав театр",
                "asked": "Розпитав про подання номера",
            },
            3: {"debt": "Жизель прикрила Джоселіна за зриву"},
            4: {
                "song": "Прозвучала пісня / показано афішу",
                "teach": "Філомена погодилась навчати",
            },
            8: {
                "pressure": "Домінік тиснув після відмови",
                "pulpit": "Із кафедри закликав проти цирку",
            },
            9: {"returnFirst": "Джоселін поручився за Жизель"},
            12: {
                "pulpit": "Із кафедри закликав проти цирку",
                "fraud": "Обман отця доведено / визнано при всіх",
            },
        }.get(n, {})
    if h == "Подія" and n == 3 and WORK[5] in s["work"]:
        fields = {}
    if (
        h == "Подія"
        and n == 9
        and not (
            flag(s, "debt")
            and flag(s, "trip")
            and WORK[5] in s["work"]
            and (not flag(s, "witness") or flag(s, "helper"))
        )
    ):
        fields = {}
    if h == "Вступ" and n == 7 and not flag(s, "money"):
        fields = {}
    if (
        h == "Подія"
        and n in [4, 8, 12]
        and flag(s, "gate") == n
        and WORK[3] in s["work"]
    ):
        fields["gateKeeper"] = "Отець попросив сторожа підтвердити обіцянку"
    if h == "Подія" and n == 12:
        fields["independent"] = "Філомена обрала незалежний хор і має підтримку"
        fields["left"] = "Філомена йде зі служби"
        if flag(s, "dress") and (flag(s, "heard") or flag(s, "speak")):
            fields["callWitness"] = (
                "Філомена погодилась на публічне свідчення костюмерки"
            )
    if h == "Антракт":
        fields = {"star": "Зірочку передано Жизелі"}
    if h == "Прогін II":
        fields = {"campaignKnown": "Сайрус довідався про кампанію Гідеона"}
        if not flag(s, "folder"):
            fields["helper"] = "Джоселін призначив помічника"
    if h == "Подія" and n == 7 and flag(s, "campaignKnown"):
        fields["continued"] = "Гідеон продовжив кампанію"
    if h in ["Біля дверей", "Прогін IV"]:
        fields = {
            "anti": "Клодін виступила проти Сайруса",
            "pro": "Гідеон підтримав цирк проти Клодін",
        }
        for who, target in s["calls"].items():
            if h == "Прогін IV" and not flag(s, "support" + who):
                continue
            fields["support" + who] = (
                f"{who} · {target} · підтримка іншого гравця є, вимога не виконана"
            )
    if h == "Сліди":
        fields = {
            "readEvidence" + p: p + " · обставину вже прочитали вголос"
            for p in s["prep"]
        }
    if h in ["Театр", "Розкриття"]:
        fields = {
            "proofZ": "Оприлюднено підтвердження співучасті Жизель",
            "coverZ": "Публічні докази приховування",
        }
    return fields


def nextstep(s, d, now):
    n = s["r"]
    h = s["phase"]
    f = lambda k: flag(s, k)
    check(h not in TIMED and h not in ["Лобі", "Епілог"])
    fields = controls(s)
    if "independent" in fields:
        check(
            not {"independent", "left"} <= set(d.get("flags", [])),
            "Оберіть один підсумок для Філомени: незалежний хор або відхід.",
        )
    for k in fields:
        if k in ("proofZ", "fraud", "coverZ", "avoid") and flag(s, k):
            continue
        mark(s, k, k in d.get("flags", []))
    if h == "Знайомство":
        opening(s)
    elif h == "Вступ" and n in [1, 2, 10, 12]:
        if n == 1:
            if f("wood"):
                s["work"].append(WORK[0])
                public(s, "Столярі допомогли парафії. Церква готова.")
            card(s, J, 187)
        if n == 2 and f("ticketSeen"):
            card(s, Z, 232)
        if n == 10:
            give(s, J, quote(578), MEM, "Архів")
            card(s, J, 579)
            mark(s, "recognition")
            mark(s, "surname")
            if f("readyWitness"):
                give(
                    s,
                    J,
                    "Я підтверджу перед людьми, хто подав скаргу.",
                    OWN,
                    "Судовий свідок",
                )
        if n == 12:
            dream(s)
            crisis_reminders(s)
        phase(s, "Перед вибором")
    elif h in ["Вступ", "Перед вибором"]:
        startclock(s, now)
    elif h == "Подія":
        if n == 2 and f("went") and f("asked"):
            card(s, J, 268)
            phase(s, "Антракт")
            return
        if n == 3:
            if WORK[5] not in s["work"]:
                card(s, J, 309)
            else:
                mark(s, "debt", False)
        if n == 4:
            if f("song") and (f("poster") or set(WORK[:2]) <= set(s["work"])):
                love(s)
                give(s, J, quote(350), MEM, "Пісня")
        if n == 6:
            if f("folder"):
                for k in range(1, 4):
                    give(s, J, quote(435, k), OWN, "Папка", share=True)
            give(s, G, "У твоєму кабінеті рилися. Аркуші зникли.")
            phase(s, "Прогін II")
            runshow(s)
            return
        if n == 9:
            mark(
                s,
                "returnFirst",
                f("returnFirst")
                and f("debt")
                and (not f("witness") or f("helper"))
                and WORK[5] in s["work"],
            )
        if n in [4, 8, 12] and f("gateKeeper") and f("gate") == n:
            public(s, "Сторож підтверджує обіцянку відчинити браму до рішення міста.")
        if n == 12 and f("callWitness") and f("dress") and (f("heard") or f("speak")):
            public(s, quote(674))
            mark(s, "proofZ")
        if n in [8, 12] and f("pulpit"):
            s["calls"][D] = "Цирк"
            if n == 12 and not f("cashProof"):
                public(s, "Староста підтвердив приховану касу.")
                mark(s, "cashProof")
        if n == 12:
            if f("independent") or f("left"):
                public(
                    s,
                    (
                        "Філомена очолила хор незалежно."
                        if f("independent")
                        else "Філомена залишила службу."
                    ),
                )
            if D in s["calls"] and not flag(s, "cashProof"):
                mark(s, "cashProof")
                public(s, "Староста підтверджує приховану касу після заклику.")
            phase(s, "Біля дверей")
        else:
            opening(s)
    elif h == "Антракт":
        opening(s)
    elif h == "Прогін II":
        opening(s)
    elif h == "Біля дверей":
        supported = [p + " — " + v for p, v in s["calls"].items() if f("support" + p)]
        public(
            s, "Підтримані вимоги перед прогоном · " + (", ".join(supported) or "немає")
        )
        phase(s, "Перед манежем")
    elif h == "Перед манежем":
        phase(s, "Прогін IV")
        runshow(s)
    elif h == "Прогін IV":
        supported = [p + " — " + v for p, v in s["calls"].items() if f("support" + p)]
        public(s, "Чинні вимоги після прогону · " + (", ".join(supported) or "немає"))
        phase(s, "Театр")
    elif h == "Театр":
        theatre(s)
        phase(s, "Конверти")
    elif h == "Конверти":
        active = [p for p in s["prep"] if s["keep"].get(p)]
        if active:
            seal_ballots(s, secrets.choice(active))
        else:
            phase(s, "Ультиматум")
            park_disputed = s["park"] in ["Попередня згода", "Самовільні роботи"]
            reserve = (
                K if park_disputed and not (f("signature") or f("collusion")) else D
            )
            s["reserve"] = reserve
            give(
                s,
                reserve,
                (
                    "Сайрус вимагає поступки у справі парку."
                    if reserve == K
                    else "Сайрус вимагає відступити у справі парафії."
                )
                + " Прийми виконання або відступи. Ціна відмови — "
                + (
                    "зняття кандидатури."
                    if reserve == K
                    else "втрата церковного статусу."
                ),
                MEM,
                "Ультиматум Сайруса",
            )
    elif h == "Ультиматум":
        reserve = s["reserve"]
        actor = reserve
        if not s.get("reserveAccepted"):
            mark(s, "reserveLoss", reserve)
            if reserve == D:
                mark(s, "fraud")
                public(s, "Домінік втратив церковний статус після викриття.")
            else:
                public(s, "Клодін зняла кандидатуру.")
            actor = D if reserve == K else K
        s["prep"].setdefault(actor, boxes[actor][0])
        seal_ballots(s, actor)
    elif h == "Бюлетені":
        finale(s)
    elif h == "Результати ночі":
        discover(s)
    elif h == "Виявлення":
        traces(s)
    elif h == "Сліди":
        compare(s)
    elif h == "Зіставлення":
        startclock(s, now)
    elif h == "Версії":
        phase(s, "Розкриття")
    elif h == "Розкриття":
        personal(s)
        phase(s, "Підсумки")
    elif h == "Підсумки":
        phase(s, "Епілог")
        for i in (27, 41, 46, 51, 55, 56, 57, 58):
            public(s, T[i].split(" Не припускайте")[0])
        public(s, T[624])
        public(
            s,
            "Парк · "
            + s["park"]
            + ". Креслення лишилося проєктом. Прав на цирк воно не передає.",
        )
    else:
        check(False)


def specials(s, p):
    n = s["r"]
    f = lambda k: flag(s, k)
    a = {}
    if n > 12 or n == 0:
        return a
    if p == J:
        can_meet = 10 <= n <= 12 and f("recognition") and not (f("avoid") or f("dream"))
        if can_meet:
            a["dream"] = "Запитати Сайруса про наступника"
        if can_meet or (n == 12 and s["phase"] == "Вступ" and not f("avoid")):
            a["avoid"] = "Відмовитися від зустрічі із Сайрусом"
        if 4 <= n <= 10 and f("love") and not f("photo"):
            a["photo"] = "Показати світлину Філомені"
        if f("recognition"):
            if not f("mother"):
                a["mother"] = "Прочитати записку матері"
            if f("mother"):
                if not f("father"):
                    a["father"] = "Приватно вимагати відповіді Сайруса"
                if not f("why"):
                    a["why"] = "Чому ми повернулися?"
    if p == F and f("death") and F + "354" in s["used"] and not f("notebook"):
        a["notebook"] = "Попросити зошит у хористки"
    return a


def player(s, p, d):
    op = d["op"]
    n = s["r"]
    h = s["phase"]
    if op == "read":
        s["read"][p] = min(int(d["id"]), len(s["logs"][p]))
        return
    check(not s["paused"], "Гра на паузі")
    if op == "choice":
        check(
            h in TIMED and (h == "Вибір" or p not in s["choices"]), "Вибір уже закритий"
        )
        if n == 13:
            check(d["who"] in R)
            s["guess"][p] = dict(who=d["who"], why=clean(d["why"]))
            s["choices"][p] = True
        else:
            i, j = d["i"], d["j"]
            check(
                type(i) == type(j) == int
                and 0 <= i < 3
                and 0 <= j < len(s["menu"][p][i])
            )
            name = s["menu"][p][i][j]
            check(h == "Вибір" or name[:3] not in questions)
            s["choices"][p] = [i, j, False]
        if h == "Додаткова хвилина" and len(s["choices"]) == 6:
            resolve(s)
    elif op == "answer":
        check(h == "Запити")
        q = next((q for q in s["asks"] if q["to"] == p and q["who"] == d["who"]), None)
        check(q and "a" not in q and d["a"] in [0, 1])
        if not d["a"] and "docs" in q:
            check(d.get("doc") in q["docs"])
            q["doc"] = d["doc"]
        if not d["a"] and "detail" in q:
            q["note"] = clean(d["note"])
        q["a"] = d["a"]
    elif op == "special":
        k = d["key"]
        check(k in specials(s, p))
        if k == "dream":
            dream(s)
            return
        mark(s, k)
        if k == "photo":
            give(
                s,
                F,
                "На світлині твоя сестра. На звороті її пташка.",
                OWN,
                "Світлина",
                "photo",
            )
        elif k != "avoid":
            card(s, p, dict(mother=580, why=630, father=628, notebook=356)[k])
    elif op == "sceneReply":
        scene = d["scene"]
        if scene == "promise":
            check(p == K and n == 10 and not flag(s, "promiseLuiza"))
            key, source = "promiseLuiza", "Слова Луїзі"
        elif scene == "dream":
            check(p == J and n <= 12 and flag(s, "dream") and not flag(s, "dreamReply"))
            key, source = "dreamReply", "Відповідь на пропозицію Сайруса"
        else:
            check(False)
        reply = clean(d["text"], 400)
        mark(s, key, reply)
        give(s, p, reply, LOG, source)
    elif op == "share":
        check(0 < n <= 12 and d["to"] in R + [A] and d["to"] != p)
        x = next((x for x in s["logs"][p] if x["id"] == d["id"] and x["share"]), None)
        check(x)
        k = p + str(x["id"]) + d["to"]
        check(k not in s["sent"], "Вже надіслано")
        text = d.get("excerpt", x["text"])
        check(
            isinstance(text, str) and text.strip() and text in x["text"],
            "Виберіть уривок із тексту картки",
        )
        s["sent"].append(k)
        give(s, d["to"], text, GIFT, p)
        give(s, p, "Передано · " + d["to"] + " · " + x["src"], LOG, "Передача")
        if d["to"] == A:
            if writer["П4"] in text or quote(435, 2) in text:
                mark(s, "signature")
            if cards[452] in text:
                mark(s, "collusion")
        if text != x["text"]:
            return
        if x["src"] == "Папка" and d["to"] in [K, A]:
            if x["text"] == quote(435, 2):
                card(s, K, 436)
                mark(s, "former_mayor")
            if flag(s, "exchange"):
                mark(s, "exchangeDue")
        if (
            d["to"] in [F, A]
            and "Гімнастка Коломба" in x["text"]
            or d["to"] in [F, A]
            and "Коломба. Смерть" in x["text"]
        ):
            mark(s, "death")
            sister(s)
            card(s, F, 312)
            card(s, F, 354)
        if d["to"] in [G, A] and "Леру" in x["text"]:
            court(s)
        if d["to"] == A and ("Я вбила її" in x["text"] or x["text"] == quote(674)):
            mark(s, "proofZ")
        if d["to"] == A and x["src"] == "Приписка Домініка":
            mark(s, "shownNote")
    elif op == "reserve":
        check(h == "Ультиматум" and s["reserve"] == p and "reserveAccepted" not in s)
        check(type(d["yes"]) is bool)
        s["reserveAccepted"] = d["yes"]
    elif op == "keep":
        check(
            h == "Конверти" and p not in s["keep"] and (not d["yes"] or p in s["prep"])
        )
        s["keep"][p] = bool(d["yes"])
    elif op == "vote":
        check(h == "Бюлетені" and p not in s["vote"] and d["who"] in candidates(s))
        s["vote"][p] = d["who"]
    else:
        check(False)
