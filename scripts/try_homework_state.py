"""Druhý pokus: hľadá, kde EduPage drží stav odovzdania domácej úlohy.

Knižnica edupage-api pri úlohách vracia is_done vždy False, aj keď je úloha odovzdaná.
Tento skript vypíše všetky "skryté" polia (additional_data) pri domácich úlohách,
aby sme videli, či je tam niečo ako stav/odovzdané. Nič neukladá.

Spustenie: python scripts/try_homework_state.py
"""

import json
import sys
from getpass import getpass

from edupage_api import Edupage
from edupage_api.exceptions import BadCredentialsException

# typy udalostí, ktoré súvisia s úlohami (vrátane tých, ktoré knižnica nepozná)
HOMEWORK_TYPES = {"homework", "h_homework", "etesthw", "homeworkstudentstav", "testpridelenie"}


def kind_of(event):
    return event.event_type.value if event.event_type else "neznámy"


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

    events = edupage.get_notifications()
    homework = [e for e in events if kind_of(e) in HOMEWORK_TYPES]
    print(f"Udalostí súvisiacich s úlohami: {len(homework)}\n")

    for e in homework[:6]:
        print("=" * 60)
        print(f"typ: {kind_of(e)}   text: {str(e.text)[:60]}")
        print(f"is_done: {e.is_done}   done_at: {e.done_at}")
        # additional_data je slovník so všetkým, čo EduPage poslal; vypíšeme iba názvy polí a krátke hodnoty
        for key, value in (e.additional_data or {}).items():
            print(f"  {key:25} {json.dumps(value, ensure_ascii=False, default=str)[:70]}")

    # udalosti, ktoré knižnica nepozná - možno je stav odovzdania práve medzi nimi
    unknown = [e for e in events if e.event_type is None]
    print("\n" + "=" * 60)
    print(f"Neznáme typy ({len(unknown)}), iba polia:")
    for e in unknown[:5]:
        print(f"  {sorted((e.additional_data or {}).keys())}")

    edupage.logout()


if __name__ == "__main__":
    main()
