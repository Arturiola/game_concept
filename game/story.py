"""Immutable content compiler. Never serve the private directory to players."""

from pathlib import Path
from bs4 import BeautifulSoup
import re, hashlib

BASE = Path(__file__).resolve().parent
BOOK = next((BASE / "private").glob("Ost*.html"))
raw = BOOK.read_text(encoding="utf-8")
VERSION = hashlib.sha256(raw.encode()).hexdigest()
if VERSION != "e59337dd466460e642e8b6431abf5eb8181b4355611253665da2b05ba9ac8e33":
    raise RuntimeError(
        "Відновіть оригінал сценарію v4. Зміна рядків порушує порядок карток."
    )
doc = BeautifulSoup(raw, "html.parser")
R = ["Філомена", "Домінік", "Клодін", "Гідеон", "Жизель", "Джоселін"]
F, D, K, G, Z, J = R
T = [""] + [
    re.sub("<[^>]*>", "", l.replace("</p><p>", "\n")).strip() for l in raw.splitlines()
]


def quote(n, i=0):
    return re.findall("«([^»]*)»", T[n])[i]


cards = {
    i: re.search("<span>(.*?)</span>", raw[raw.index(line) :], re.S)[1]
    for i, line in enumerate([""] + raw.splitlines())
    if line.startswith('<p class="private">')
}
rounds = [h for h in doc.find_all("h2") if re.match("Р[0-9]+[.]", h.text)]
menus = {}
questions = {}
writer = {}
for n, h in enumerate(rounds[:12], 1):
    for row in h.find_next("table").tbody.find_all("tr"):
        name, c = row.find_all("td")
        actions = []
        for tag in c.find_all("strong"):
            actions.append(
                (
                    tag.text,
                    tag.next_sibling.strip().removeprefix("→").strip().rstrip("."),
                )
            )
        assert len(actions) == 3
        menus[n, name.text] = actions
for row in doc.select("tbody tr"):
    c = [x.get_text(strip=False) for x in row.find_all("td")]
    if not c:
        continue
    if re.match("З[0-9]{2} ", c[0]):
        questions[c[0][:3]] = [row.td.contents[-1].strip(), *c[1:]]
    if re.fullmatch("П[1-5]", c[0]):
        writer[c[0]] = c[1].split("»")[0][1:]
assert len(menus) == 72 and len(questions) == 37 and len(writer) == 5
places = {T[i]: T[i + 1 : i + 4] for i in range(1137, 1166, 6)}
evidence = {tuple(T[i].split(" · ")): T[i + 1 : i + 3] for i in range(1186, 1246, 5)}
# The crisis table defines the order. The evidence table only supplies cards.
boxes = {
    row.find_all("td")[1].get_text(strip=True): [
        name.get_text(strip=True) for name in row.find_all("td")[3].find_all("strong")
    ]
    for row in doc.find(string="Раунд особистої кризи")
    .find_parent("table")
    .tbody.find_all("tr")
}
assert set(boxes) == set(R) and all(len(names) == 2 for names in boxes.values())
assert {(name, role) for role, names in boxes.items() for name in names} == set(
    evidence
)
