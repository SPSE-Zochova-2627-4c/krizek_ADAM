"""Tretí pokus: stiahne VŠETKY udalosti z EduPage za posledných 30 dní a hľadá stav odovzdania úloh.

1. Všetko uloží do súboru instance/edupage_dump.json (instance/ je v .gitignore, obsahuje osobné údaje!).
2. Vypíše prehľad: pre každý typ udalosti zoznam polí, ktoré má.
3. Vypíše všetky polia, ktorých názov alebo hodnota pripomína stav/odovzdanie
   (stav, done, odovzd, submit, state, splnen, hotov...).
4. Pri každej domácej úlohe skúsi nájsť iné udalosti s rovnakým id/superid
   (napr. "confirmation" alebo "homeworkstudentstav" k tej istej úlohe).

Spustenie: python scripts/dump_edupage_month.py
"""

import json
import os
import re
import sys
from collections import defaultdict
from datetime import date, timedelta
from getpass import getpass

from edupage_api import Edupage
from edupage_api.exceptions import BadCredentialsException

DAYS = 30
OUTPUT = "instance/edupage_dump.json"  # instance/ je v .gitignore, súbor sa teda nedostane na GitHub
# slová, ktoré môžu znamenať stav odovzdania
STATE_WORDS = re.compile(r"stav|done|odovz|submit|state|splnen|hotov|finish|result|vysledok|confirm", re.I)
HOMEWORK_TYPES = {"homework", "h_homework", "etesthw", "homeworkstudentstav", "testpridelenie", "testvysledok"}


def kind_of(event):
    return event.event_type.value if event.event_type else "neznámy"


def to_dict(event):
    """Jedna udalosť ako obyčajný slovník (dá sa uložiť do JSON)."""
    return {
        "type": kind_of(event),
        "event_id": event.event_id,
        "timestamp": str(event.timestamp),
        "event_time": str(event.event_time),
        "text": str(event.text),
        "is_done": event.is_done,
        "done_at": str(event.done_at),
        "other_id": event.other_id,
        "response_to": getattr(event, "response_to", None),
        "data": event.additional_data or {},
    }


def walk(value, path=""):
    """Prejde vnorené slovníky/zoznamy a vráti všetky dvojice (cesta, hodnota)."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from walk(v, f"{path}[{i}]")
    else:
        yield path, value


def main():
    subdomain = input("Prefix školy: ").strip()
    username = input("Prihlasovacie meno: ").strip()
    password = getpass("Heslo: ")

    edupage = Edupage()
    try:
        if edupage.login(username, password, subdomain) is not None:
            sys.exit("Účet vyžaduje dvojfaktorové overenie.")
    except BadCredentialsException:
        sys.exit("Zlé meno alebo heslo.")

    # história za posledných 30 dní (get_notifications vracia iba časť)
    since = date.today() - timedelta(days=DAYS)
    try:
        events = edupage.get_notification_history(since)
    except Exception as error:
        print(f"História zlyhala ({type(error).__name__}), použijem bežný zoznam.")
        events = edupage.get_notifications()
    rows = [to_dict(e) for e in events]
    print(f"Udalostí za posledných {DAYS} dní: {len(rows)}")

    os.makedirs("instance", exist_ok=True)
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2, default=str)
    print(f"Všetko uložené do {OUTPUT} (NEcommituj ho!)\n")

    # 2. aké polia má ktorý typ
    print("=== Polia podľa typu ===")
    fields = defaultdict(set)
    for r in rows:
        fields[r["type"]].update(p.split("[")[0] for p, _ in walk(r["data"]))
    for kind in sorted(fields):
        print(f"{kind:22} {', '.join(sorted(fields[kind]))[:200]}")

    # 3. polia, ktoré vyzerajú ako stav
    print("\n=== Polia podobné stavu/odovzdaniu ===")
    seen = set()
    for r in rows:
        for p, v in walk(r["data"]):
            if STATE_WORDS.search(p) or (isinstance(v, str) and STATE_WORDS.search(v) and len(v) < 40):
                key = (r["type"], p, str(v)[:30])
                if key not in seen:
                    seen.add(key)
                    print(f"  {r['type']:20} {p:35} = {str(v)[:40]}")

    # 4. udalosti, ktoré odkazujú na tú istú úlohu
    print("\n=== Súvisiace udalosti k domácim úlohám ===")
    homework = [r for r in rows if r["type"] in HOMEWORK_TYPES and r["data"]]
    for hw in homework[:15]:
        ids = {str(hw["data"].get(k)) for k in ("id", "superid", "planid", "testid") if hw["data"].get(k)}
        ids.add(str(hw["event_id"]))
        related = [r for r in rows if r is not hw and (
            str(r["other_id"]) in ids or str(r["response_to"]) in ids
            or any(str(v) in ids for _, v in walk(r["data"])))]
        print(f"- [{hw['type']}] {hw['text'][:50]}  termín {hw['data'].get('date', '?')}")
        for r in related[:5]:
            print(f"     ↳ {r['type']:18} is_done={r['is_done']}  {r['text'][:40]}  polia: {sorted(r['data'])[:8]}")

    edupage.logout()


if __name__ == "__main__":
    main()
