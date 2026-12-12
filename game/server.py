"""One process, one durable room. Run behind an HTTPS proxy."""

import io, os, threading, sqlite3, hashlib, json, base64, copy, contextlib, asyncio
from collections import defaultdict, deque
import qrcode
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, FileResponse
from engine import *

URL = os.getenv("ORIGIN", "http://127.0.0.1:8000").rstrip("/")
secure = URL.startswith("https://")
if not secure and not URL.startswith(("http://127.0.0.1:", "http://localhost:")):
    raise RuntimeError("Потрібен HTTPS")
COOKIE = "__Host-circus" if secure else "circus"
path = Path(os.getenv("DATA", BASE / "data"))
path.mkdir(mode=0o700, exist_ok=True)
db = sqlite3.connect(path / "party.sqlite3", check_same_thread=False)
db.execute(
    "CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY, data TEXT NOT NULL)"
)


def hashit(v):
    return hashlib.sha256(v.encode()).hexdigest()


def token():
    return secrets.token_urlsafe(32)


def password(v):
    check(isinstance(v, str) and 10 <= len(v) <= 160, "Пароль від 10 до 160 символів")
    return Argon2id(
        salt=os.urandom(16), length=32, iterations=3, lanes=1, memory_cost=65536
    ).derive_phc_encoded(v.encode())


def verify(v):
    try:
        Argon2id.verify_phc_encoded(v.encode(), state["password"])
        return True
    except Exception:
        return False


def save():
    with db:
        db.execute(
            "REPLACE INTO state VALUES(1,?)", (json.dumps(state, ensure_ascii=False),)
        )


row = db.execute("SELECT data FROM state").fetchone()
if row:
    state = json.loads(row[0])
else:
    setup = os.getenv("OWNER_SETUP") or token()
    check(len(setup) >= 20, "Надто короткий OWNER_SETUP")
    state = dict(setup=hashit(setup), admin="", room=None)
    save()
    print("Одноразове налаштування:", URL + "/host#setup=" + setup, flush=True)
if state["room"]:
    check(state["room"]["ver"] == VERSION, "Спершу завершіть партію на її редакції")
lock = threading.RLock()
seen = {}
attempts = defaultdict(deque)


def clock():
    s = state["room"]
    if s and s["phase"] in TIMED and not s["paused"] and time.time() >= s["end"]:
        tick(s, time.time())
        s["rev"] += 1
        save()


@contextlib.asynccontextmanager
async def life(app):
    async def loop():
        while True:
            with lock:
                clock()
            await asyncio.sleep(0.25)

    task = asyncio.create_task(loop())
    yield
    task.cancel()


app = FastAPI(lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def headers(req, handler):
    if req.method == "POST" and (
        req.headers.get("origin") != URL
        or req.headers.get("x-game") != "1"
        or int(req.headers.get("content-length", "999999")) > 16000
    ):
        return JSONResponse({"error": "Перевірте адресу ORIGIN"}, 403)
    r = await handler(req)
    r.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:",
        }
    )
    return r


@app.get("/")
@app.get("/host")
def home():
    return FileResponse(BASE / "web/index.html")


@app.get("/ui.js")
def js():
    return FileResponse(BASE / "web/ui.js", media_type="text/javascript")


@app.get("/look.css")
def css():
    return FileResponse(BASE / "web/look.css", media_type="text/css")


def who(req):
    return hashit(req.cookies.get(COOKIE, ""))


def isadmin(sid):
    return sid == state["admin"]


@app.get("/book")
def book(req: Request):
    if not isadmin(who(req)):
        raise HTTPException(403)
    return FileResponse(
        BOOK,
        media_type="text/html",
        headers={"Content-Disposition": "attachment; filename=book.html"},
    )


def person(s, sid):
    return (
        next((x for x in s["players"].values() if x["sid"] == sid), None) if s else None
    )


def status(s):
    if s["phase"] == "Лобі":
        return []
    if s["phase"] == "Перед вибором":
        return {1: [187], 2: [232, 233], 10: [578, 579, 582], 12: [675, 678, 679]}.get(
            s["r"], []
        )
    if s["phase"] in EXTRA:
        return EXTRA[s["phase"]]
    return (POST if s["phase"] == "Подія" else PRE).get(s["r"], [])


def progress(s, p):
    h = s["phase"]
    if h == "Конверти":
        return p in s["keep"]
    if h == "Бюлетені":
        return p in s["vote"]
    return p in s["choices"]


def common(s):
    return {k: s[k] for k in ["phase", "step", "r", "rev", "paused"]} | dict(
        seconds=max(0, s["left"] if s["paused"] else s.get("end", 0) - time.time()),
        size=len(s["players"]),
    )


def snapshot(s, sid):
    if isadmin(sid):
        if not s:
            return dict(view="host", phase="Немає партії")
        h = s["phase"]
        n = s["r"]
        v = common(s)
        roster = [
            dict(
                name=x["name"],
                id=k,
                sex=x["sex"],
                role=x.get("role"),
                online=time.time() - seen.get(x["sid"], 0) < 10,
                done=progress(s, x.get("role")),
            )
            for k, x in s["players"].items()
        ]
        v.update(
            view="host",
            roster=roster,
            requests=(
                [q["to"] for q in s["asks"] if "a" not in q] if h == "Запити" else []
            ),
            flags=controls(s),
            checked=[k for k in controls(s) if flag(s, k)],
            city=civic(s),
            work=s["work"],
            stage=s["stage"],
            calls=s["calls"],
            notes=s["hostlog"][-45:],
            roles=R,
            guide=[T[i] for i in status(s) if T[i]],
            live=live_options(s),
            technical=s.get("technical", False),
            dealt=bool(n or h == "Знайомство"),
        )
        if h in ["Виявлення", "Сліди", "Зіставлення"]:
            v["finder"] = finder(s)
        if h == "Ультиматум":
            v["reserveReceived"] = "reserveAccepted" in s
        if h == "Лобі":
            v["join"] = URL + "/#join=" + s["invite"]
        if s.get("transfer"):
            v["transfer"] = {k: t for k, t in s["transfer"].items() if k != "sid"}
        v["privateJournal"] = [
            dict(role=p, src=i["src"], r=i["r"])
            for p in R
            for i in s["logs"][p]
            if i["cat"] not in [PUB, LOG] and i["r"] == n
        ]
        v["actionPrompts"] = [
            p + " · " + v
            for r, p, v, _ in s["history"]
            if r == n and n < 12 and s["phase"] not in TIMED
        ]
        v["journal"] = [
            x for x in s["history"] if not x[2].startswith("Конверт") and x[0] < 12
        ]
        v["cityEvents"] = [x for x in s["logs"][F] if x["cat"] == PUB][-10:]
        if h in ["Розкриття", "Підсумки", "Епілог"]:
            v["actor"] = s["actor"]
        if h == "Версії":
            v["versions"] = s["guess"]
        return v
    x = person(s, sid)
    if not x:
        if s and s.get("transfer", {}).get("sid") == sid:
            return dict(view="pending")
        return dict(view="guest", ready=bool(state.get("password")))
    seen[sid] = time.time()
    p = x.get("role")
    v = common(s) | dict(view="player", name=x["name"], sex=x["sex"], role=p)
    if not p:
        return v
    v.update(
        log=s["logs"][p],
        read=s["read"].get(p, 0),
        goal=s["targets"].get(p, ""),
        special=specials(s, p),
        others=R + [A],
        done=progress(s, p),
    )
    if s["phase"] in TIMED:
        if s["r"] == 13:
            v.update(suspects=R, guess=s["guess"].get(p))
        else:
            v.update(menu=s["menu"][p], chosen=s["choices"].get(p))
    v["outgoing"] = [
        dict(
            to=q["to"],
            code=q["code"],
            text=q["text"],
            status=(
                "Відповідь готується до видачі"
                if "a" in q
                else (
                    "Очікує відповіді"
                    if s["phase"] == "Запити"
                    else "Відповіді поки немає"
                )
            ),
        )
        for q in s["asks"]
        if q["who"] == p
    ]
    if s["phase"] == "Запити":
        v["asks"] = [q for q in s["asks"] if q["to"] == p]
    if p == K and s["r"] == 10 and not flag(s, "promiseLuiza"):
        v["sceneReply"] = "promise"
    if p == J and s["r"] <= 12 and flag(s, "dream") and not flag(s, "dreamReply"):
        v["sceneReply"] = "dream"
    if s["phase"] == "Конверти":
        v["box"] = s["prep"].get(p)
    if s["phase"] == "Ультиматум":
        if s["reserve"] == p:
            v["reserve"] = True
            v["done"] = "reserveAccepted" in s
        else:
            v.update(phase="Між сценами", done=False)
    if s["phase"] in ["Результати ночі", "Виявлення"]:
        v["phase"] = "Останній вечір"
    if s["phase"] == "Бюлетені":
        v["candidates"] = candidates(s)
    return v


@app.get("/api")
def get(req: Request):
    with lock:
        clock()
        return JSONResponse(snapshot(state["room"], who(req)))


@app.get("/qr")
def qr(req: Request, mode: str = "join"):
    with lock:
        s = state["room"]
        if not isadmin(who(req)) or not s:
            raise HTTPException(403)
        if mode == "join" and s["phase"] == "Лобі":
            value = URL + "/#join=" + s["invite"]
        elif mode == "move" and "transfer" in s:
            value = s["transfer"]["link"]
        else:
            raise HTTPException(400)
    buf = io.BytesIO()
    qrcode.make(value).save(buf, format="PNG")
    from fastapi.responses import Response

    return Response(buf.getvalue(), media_type="image/png")


def live_options(s):
    n = s["r"]
    items = {}
    if not 1 <= n <= 13:
        return items
    if n <= 4:
        items.update(
            sis="Філомена згадала сестру",
            letters="Згадано листи або смерть при Домініку",
            ref="Розмова з отцем про від’їзд",
            trade="Гідеон і театр",
            gym="Жизель згадала гімнастку",
        )
    if n <= 7:
        items.update(
            leru="Гідеон почув Леру", leave="Філомена запитала Гідеона про від’їзд"
        )
    if n >= 4 and n <= 10:
        items.update(death="Філомена почула про смерть сестри")
    if n <= 11:
        items.update(
            expose="Сайрус почув намір його викрити",
            accuse="Публічне звинувачення щодо Коломби",
            knows="Сайрус дізнався про театр",
            direct="Пряме запитання про провину Жизель",
            signature="Підпис мера оприлюднено",
            collusion="Домовленість мера викрито",
        )
    if n >= 4:
        items.update(fraud="Публічно доведено обман отця")
    if 4 <= n <= 10:
        items.update(photoMeet="Джоселін показує світлину")
    if n >= 7 and flag(s, "money"):
        items.update(terms="Умова внеску публічна")
    return {k: v for k, v in items.items() if not flag(s, k)}


def host(s, d):
    op = d["op"]
    h = s["phase"]
    if op == "rotate":
        check(h == "Лобі")
        s["invite"] = token()
    elif op == "remove":
        check(h == "Лобі")
        s["players"].pop(d["id"])
    elif op == "start":
        check(
            h == "Лобі"
            and len(s["players"]) == 6
            and all(
                time.time() - seen.get(x["sid"], 0) < 10 for x in s["players"].values()
            ),
            "Зачекайте на шість підключень",
        )
        for sex, group in [("Ж", [F, K, Z]), ("Ч", [D, G, J])]:
            secrets.SystemRandom().shuffle(group)
            for x in s["players"].values():
                if x["sex"] == sex:
                    p = x["role"] = group.pop()
                    give(s, p, T[71 + R.index(p)], FIRST, "Стартова картка")
        s["targets"].update(
            dict(
                zip(
                    R,
                    [
                        "Підготуй хор і знайди звістку про сестру.",
                        "Поверни церкві її вплив.",
                        "Виграй вибори.",
                        "Виграй вибори.",
                        "Вбережи кар’єру.",
                        "Знайди слід своєї родини.",
                    ],
                )
            )
        )
        phase(s, "Знайомство")
        s["invite"] = ""
    elif op == "pause":
        check(h in TIMED)
        if s["paused"]:
            s.update(paused=False, end=time.time() + s["left"], technical=False)
        else:
            s.update(paused=True, left=max(0, s["end"] - time.time()))
    elif op == "finish":
        check(h in TIMED[1:] and not s["paused"] and d.get("confirm") == True)
        if h == "Запити":
            finish_questions(s)
        resolve(s)
    elif op == "next":
        nextstep(s, d, time.time())
    elif op == "rebind":
        check(
            h != "Лобі" and d["id"] in s["players"] and (h not in TIMED or s["paused"])
        )
        s["transfer"] = dict(id=d["id"], link=URL + "/#move=" + token(), pending=False)
    elif op == "cancel":
        s.pop("transfer", None)
    elif op == "undoNote":
        check(s["hostlog"] and " · Журнал · " in s["hostlog"][-1])
        s["hostlog"].pop()
    elif op == "approve":
        t = s["transfer"]
        check(t["pending"] and t["pin"] == d["pin"])
        s["players"][t["id"]]["sid"] = t["sid"]
        del s["transfer"]
    elif op == "note":
        to = d["to"]
        check(to in R + [A, "Журнал"])
        text = clean(d["text"], 1500)
        if to != "Журнал":
            give(s, to, text, PUB if to == A else GIFT, "Сцена наживо")
        s["hostlog"].append(f"Р{s['r']} · {to} · {text}")
    elif op == "live":
        k = d["key"]
        check(k in live_options(s))
        mark(s, k)
        if k == "sis":
            sister(s)
        if k == "death":
            sister(s)
            card(s, F, 312)
            card(s, F, 354)
        if k == "letters":
            card(s, D, 81)
        if k == "ref":
            memory(s, D, quote(80))
        if k == "trade":
            memory(s, G, quote(83))
        if k == "gym":
            memory(s, Z, quote(84, 2))
        if k == "leru":
            court(s)
        if k == "leave":
            memory(s, G, quote(223))
        if k == "direct":
            guilt(s)
        if k == "photoMeet":
            love(s)
            mark(s, "photo")
            give(
                s,
                F,
                "На світлині твоя сестра. На звороті її пташка.",
                OWN,
                "Світлина",
                "photo",
            )
        s["hostlog"].append(f"Р{s['r']} · {k}")
    else:
        check(False)


def perform(req, d):
    sid = who(req)
    op = d["op"]
    s = state["room"]
    result = {}
    session = None
    if op in ["setup", "login", "recover", "change", "reset"]:
        ip = req.client.host
        bucket = attempts[ip]
        now = time.time()
        while bucket and bucket[0] < now - 60:
            bucket.popleft()
        check(len(bucket) < 10, "Забагато спроб. Зачекайте хвилину.")
        bucket.append(now)
        if op in ["setup", "recover"]:
            key = "setup" if op == "setup" else "recovery"
            check(
                state.get(key) and secrets.compare_digest(hashit(d["key"]), state[key]),
                "Недійсний ключ",
            )
            state.pop(key)
            result["recovery"] = token()
            state["recovery"] = hashit(result["recovery"])
        else:
            check(verify(d["pass"]), "Хибний пароль")
        if op in ["change", "reset"]:
            check(isadmin(sid))
        if op == "reset":
            check(d.get("confirm") == "СКИНУТИ")
            state["room"] = None
            return result, None
        if op != "login":
            state["password"] = password(d["new"])
        check(not person(s, sid), "Відкрийте окремий браузер для ведучого")
        session = token()
        state["admin"] = hashit(session)
    elif op == "create":
        check(isadmin(sid) and s is None)
        state["room"] = newgame()
    elif op == "logout":
        check(isadmin(sid))
        state["admin"] = ""
    elif op == "join":
        check(s and not isadmin(sid) and s["phase"] == "Лобі", "Вступ закритий")
        x = person(s, sid)
        sex = d["sex"]
        name = clean(d["name"], 28)
        check(
            x or secrets.compare_digest(s["invite"], d["key"]), "Скануйте актуальний QR"
        )
        check(
            sex in ["Ж", "Ч"]
            and sum(1 for y in s["players"].values() if y != x and y["sex"] == sex) < 3,
            "Усі місця цієї групи зайняті",
        )
        check(
            all(
                y == x or y["name"].casefold() != name.casefold()
                for y in s["players"].values()
            ),
            "Ім’я вже використано",
        )
        if not x:
            session = token()
            x = {"sid": hashit(session)}
            s["players"][token()] = x
        x.update(name=name, sex=sex)
        seen[x["sid"]] = time.time()
    elif op == "move":
        t = s["transfer"]
        check(
            not person(s, sid)
            and not isadmin(sid)
            and not t["pending"]
            and t["link"] == URL + "/#move=" + d["key"]
        )
        session = token()
        t.update(pending=True, sid=hashit(session), pin=secrets.token_hex(3))
        result["pin"] = t["pin"]
    else:
        check(s and d.get("step") == s["step"], "Стан змінився. Перевірте екран.")
        if isadmin(sid):
            host(s, d)
        else:
            x = person(s, sid)
            check(x and "role" in x, "Немає доступу")
            player(s, x["role"], d)
    if s:
        s["rev"] += 1
    return result, session


@app.post("/api")
def post(req: Request, d: dict):
    global state
    with lock:
        clock()
        before = copy.deepcopy(state)
        try:
            result, session = perform(req, d)
            save()
        except Exception as error:
            state = before
            if isinstance(error, (ValueError, KeyError, IndexError, TypeError)):
                return JSONResponse(
                    {
                        "error": (
                            str(error)
                            if isinstance(error, ValueError)
                            else "Недоступна операція"
                        )
                    },
                    400,
                )
            raise
        r = JSONResponse(result)
        if session:
            r.set_cookie(
                COOKIE,
                session,
                max_age=604800,
                secure=secure,
                httponly=True,
                samesite="lax",
            )
        return r


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host=os.getenv("BIND", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
        access_log=False,
    )
