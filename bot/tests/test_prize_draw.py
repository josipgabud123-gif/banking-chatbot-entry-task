"""
Test akcije nagradne igre `prize_draw`.

Dvije razine:

1. Test ugovora - akcija se pokrece kao zaseban proces kojem JSON stize na
   stdin, tocno kako to radi `core/actions.py`. Provjerava da akcija cita
   ulaz, da na stdout ispisuje tocno jedan JSON i nista drugo, te da se
   `core.actions_sdk` moze importirati iz tog konteksta.

2. Testovi logike - `handle()` se poziva izravno. Oko 200 puta brze, pa su
   utrke s desecima paralelnih prijava izvedive bez cekanja.

Pokretanje (iz korijena projekta):

    docker compose exec api .venv/bin/python bot/tests/test_prize_draw.py
"""

import importlib.util
import json
import os
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import redis
import yaml

ROOT = Path(__file__).resolve().parents[2]
ACTION = ROOT / "bot" / "actions" / "prize_draw.py"
ROUTES = ROOT / "bot" / "routes.yaml"

sys.path.insert(0, str(ROOT))

from core.actions_sdk import ActionInput  # noqa: E402

passed = 0
failed = 0


# ---------------------------------------------------------------- ucitavanje akcije

def load_action():
    """Ucitava akciju kao modul. `bot/actions/` nije paket (nema __init__.py),
    pa se datoteka ucitava po putanji umjesto obicnim importom."""
    spec = importlib.util.spec_from_file_location("prize_draw_action", ACTION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ACTION_MODULE = load_action()


# ---------------------------------------------------------------- konfiguracija

def load_config() -> dict:
    """Vraca `config:` blok rute prize_draw iz routes.yaml."""
    data = yaml.safe_load(ROUTES.read_text(encoding="utf-8"))
    for route in data["routes"]:
        if route["id"] == "prize_draw":
            return route["on_enter"]["config"]
    raise RuntimeError("Ruta 'prize_draw' ne postoji u routes.yaml")


CONFIG = load_config()
PRIZES = CONFIG["prizes"]
PREFIX = CONFIG["key_prefix"]


# ---------------------------------------------------------------- Redis

def redis_client() -> redis.Redis:
    return redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True)


def reset_draw() -> None:
    """Brise sve kljuceve ove igre - svaki scenarij krece od punog fonda."""
    client = redis_client()
    for key in client.scan_iter(f"{PREFIX}:*"):
        client.delete(key)


def slot_owners() -> list:
    """Tko drzi koje mjesto, po redu. None = mjesto je slobodno."""
    client = redis_client()
    owners = []
    for index in range(1, len(PRIZES) + 1):
        raw = client.get(f"{PREFIX}:slot:{index}")
        owners.append(json.loads(raw)["user"] if raw else None)
    return owners


def leftover_locks() -> list:
    return list(redis_client().scan_iter(f"{PREFIX}:lock:*"))


# ---------------------------------------------------------------- ulazni podaci

def anonymous() -> dict:
    return {"user_id": None, "username": None, "is_anonymous": True}


def known(name: str) -> dict:
    return {"user_id": name, "username": name, "is_anonymous": False}


def build_payload(user: dict, conversation_id: str) -> dict:
    """Isti oblik koji gradi `_build_payload` u core/actions.py."""
    return {
        "event": "route_entry",
        "user": user,
        "conversation": {"conversation_id": conversation_id},
        "message": {"text": "I want to enter the prize draw"},
        "route": {
            "id": "prize_draw",
            "name": "Prize Draw Entry",
            "description": "Nagradna igra",
        },
        "config": CONFIG,
    }


# ---------------------------------------------------------------- dva nacina poziva

def enter(user: dict, conversation_id: str) -> dict:
    """Izravni poziv handle(). Brzo - koristi se za testove logike."""
    payload = build_payload(user, conversation_id)
    result = ACTION_MODULE.handle(ActionInput.model_validate(payload))
    return result.model_dump()


def enter_subprocess(user: dict, conversation_id: str,
                     redis_url: str | None = None) -> subprocess.CompletedProcess:
    """Pokretanje kao zaseban proces - tocno kako to radi aplikacija.
    Vraca cijeli CompletedProcess da se moze provjeriti i stdout i stderr."""
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    if redis_url is not None:
        env["REDIS_URL"] = redis_url

    return subprocess.run(
        [sys.executable, str(ACTION)],
        input=json.dumps(build_payload(user, conversation_id)),
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )


# ---------------------------------------------------------------- provjera

def check(label: str, condition: bool, detail: str = "") -> None:
    global passed, failed
    if condition:
        passed += 1
        print(f"  OK  {label}")
    else:
        failed += 1
        print(f"  XX  {label}  {detail}")


# ---------------------------------------------------------------- ugovor sa SDK-om

def s0_ugovor() -> None:
    print("\nS0  ugovor sa SDK-om (akcija kao zaseban proces)")
    reset_draw()
    process = enter_subprocess(known("ana"), "c-ugovor")

    check("proces je zavrsio uredno", process.returncode == 0, process.stderr[-300:])
    check("nesto je ispisano na stdout", bool(process.stdout.strip()),
          process.stderr[-300:])

    redci = [r for r in process.stdout.strip().splitlines() if r.strip()]
    check("na stdout je tocno jedan redak (nema zalutalog print-a)",
          len(redci) == 1, f"{len(redci)} redaka")

    try:
        result = json.loads(process.stdout)
    except json.JSONDecodeError as exc:
        check("stdout je valjan JSON", False, str(exc))
        return

    check("stdout je valjan JSON", True)
    check("JSON ima polje 'ok'", "ok" in result)
    check("JSON ima polje 'variables'", "variables" in result)
    check("akcija je procitala korisnika sa stdina",
          result["variables"].get("user_key") == "ana")
    check("ishod je pobjeda", result["variables"].get("outcome") == "won")


def s0b_redis_nedostupan() -> None:
    print("\nS0b  Redis nije dostupan (akcija kao zaseban proces)")
    reset_draw()
    process = enter_subprocess(known("ana"), "c-pad",
                               redis_url="redis://nepostojeci-host:6379/0")

    check("proces nije pukao nego je uredno zavrsio", process.returncode == 0)

    try:
        result = json.loads(process.stdout)
    except json.JSONDecodeError as exc:
        check("SDK je gresku pretvorio u JSON", False, str(exc))
        return

    check("SDK je gresku pretvorio u JSON", True)
    check("ok je False", result["ok"] is False)
    check("greska je zabiljezena", bool(result.get("error")))
    check("nijedno mjesto nije dirnuto", slot_owners() == [None] * len(PRIZES))


# ---------------------------------------------------------------- scenariji logike

def s1_anonimni() -> None:
    print("\nS1  anonimni korisnik ne moze sudjelovati")
    reset_draw()
    variables = enter(anonymous(), "c-anon")["variables"]

    check("outcome je 'anonymous'", variables["outcome"] == "anonymous",
          variables["outcome"])
    check("nije dodijeljena nagrada", variables["prize"] is None)
    check("nije dodijeljena pozicija", variables["position"] is None)
    check("fond je netaknut", slot_owners() == [None] * len(PRIZES))


def s2_prvi_pobjednik() -> None:
    print("\nS2  prvi poznati korisnik osvaja prvu nagradu")
    reset_draw()
    variables = enter(known("ana"), "c-ana")["variables"]

    check("outcome je 'won'", variables["outcome"] == "won", variables["outcome"])
    check("pozicija je 1", variables["position"] == 1, str(variables["position"]))
    check("nagrada je prva iz liste", variables["prize"] == PRIZES[0],
          str(variables["prize"]))
    check("vrijeme prijave je zapisano", variables["claimed_at"] is not None)
    check("Redis biljezi korisnika na mjestu 1", slot_owners()[0] == "ana")


def s3_isti_razgovor() -> None:
    print("\nS3  isti korisnik ponovno u istom razgovoru")
    reset_draw()
    enter(known("ana"), "c-ana")
    variables = enter(known("ana"), "c-ana")["variables"]

    check("outcome je 'already_won'", variables["outcome"] == "already_won",
          variables["outcome"])
    check("vraca istu poziciju", variables["position"] == 1)
    check("vraca istu nagradu", variables["prize"] == PRIZES[0])
    check("drugo mjesto je i dalje slobodno", slot_owners()[1] is None)


def s4_novi_razgovor() -> None:
    print("\nS4  isti korisnik iz NOVOG razgovora")
    reset_draw()
    enter(known("ana"), "c-ana-1")
    variables = enter(known("ana"), "c-ana-2")["variables"]

    check("outcome je 'already_won'", variables["outcome"] == "already_won",
          variables["outcome"])
    check("vraca istu poziciju", variables["position"] == 1)
    check("stanje je vezano uz korisnika, ne uz razgovor",
          slot_owners().count("ana") == 1)


def s5_redom() -> None:
    print("\nS5  razliciti korisnici redom osvajaju preostale nagrade")
    reset_draw()
    imena = [f"korisnik{i}" for i in range(1, len(PRIZES) + 1)]

    for ocekivana_pozicija, ime in enumerate(imena, start=1):
        variables = enter(known(ime), f"c-{ime}")["variables"]
        check(
            f"{ime} dobiva poziciju {ocekivana_pozicija}",
            variables["outcome"] == "won"
            and variables["position"] == ocekivana_pozicija,
            f"{variables['outcome']} / {variables['position']}",
        )
        check(
            f"{ime} dobiva nagradu '{PRIZES[ocekivana_pozicija - 1]}'",
            variables["prize"] == PRIZES[ocekivana_pozicija - 1],
        )

    check("sva mjesta su popunjena", slot_owners() == imena)


def s6_iscrpljen_fond() -> None:
    print("\nS6  korisnik nakon sto je fond iscrpljen")
    reset_draw()
    for i in range(1, len(PRIZES) + 1):
        enter(known(f"korisnik{i}"), f"c-{i}")

    variables = enter(known("zakasnio"), "c-zakasnio")["variables"]

    check("outcome je 'exhausted'", variables["outcome"] == "exhausted",
          variables["outcome"])
    check("nema nagrade", variables["prize"] is None)
    check("nema pozicije", variables["position"] is None)
    check("nijedno mjesto nije ostalo prazno", slot_owners().count(None) == 0)


def s7_oblik_rezultata() -> None:
    print("\nS7  ActionResult odgovara stvarnom ishodu")
    reset_draw()

    pobjeda = enter(known("ana"), "c-ana")
    check("pobjeda ima ok=True", pobjeda["ok"] is True)
    check("pobjeda ima poruku za korisnika",
          bool(pobjeda["assistant_message_override"]))
    check("poruka spominje osvojenu nagradu",
          PRIZES[0] in pobjeda["assistant_message_override"])

    ocekivani_kljucevi = {
        "outcome", "user_key", "position", "prize", "claimed_at", "prizes_total",
    }
    check(
        "variables sadrzi sve kljuceve za analizu",
        ocekivani_kljucevi <= set(pobjeda["variables"]),
        str(ocekivani_kljucevi - set(pobjeda["variables"])),
    )
    check("prizes_total odgovara konfiguraciji",
          pobjeda["variables"]["prizes_total"] == len(PRIZES))
    check("user_key je identitet korisnika",
          pobjeda["variables"]["user_key"] == "ana")

    anon = enter(anonymous(), "c-anon")
    check("odbijanje anonimnog nije greska (ok=True)", anon["ok"] is True)
    check("anonimni nema user_key", anon["variables"]["user_key"] is None)


# ---------------------------------------------------------------- utrke

def s8_utrka_razliciti() -> None:
    print("\nS8  mnogo razlicitih korisnika u istom trenutku")
    reset_draw()
    broj_korisnika = len(PRIZES) * 10

    def pokusaj(i: int) -> dict:
        return enter(known(f"trkac{i}"), f"c-trkac{i}")["variables"]

    with ThreadPoolExecutor(max_workers=broj_korisnika) as pool:
        ishodi = list(pool.map(pokusaj, range(broj_korisnika)))

    broj = Counter(v["outcome"] for v in ishodi)
    pobjednici = [v for v in ishodi if v["outcome"] == "won"]
    owners = slot_owners()

    check(f"tocno {len(PRIZES)} pobjednika", broj["won"] == len(PRIZES),
          str(dict(broj)))
    check(
        f"ostalih {broj_korisnika - len(PRIZES)} dobiva 'exhausted'",
        broj["exhausted"] == broj_korisnika - len(PRIZES),
        str(dict(broj)),
    )
    check(
        "svaka pozicija dodijeljena tocno jednom",
        sorted(v["position"] for v in pobjednici) == list(range(1, len(PRIZES) + 1)),
    )
    check("nijedna nagrada nije izgorjela", owners.count(None) == 0)
    check("nijedan korisnik ne drzi dva mjesta", len(owners) == len(set(owners)))
    check("nema zaostalih brava", leftover_locks() == [], str(leftover_locks()))


def s9_utrka_isti() -> None:
    print("\nS9  isti korisnik salje mnogo prijava u istom trenutku")
    reset_draw()
    broj_pokusaja = 50

    def pokusaj(i: int) -> dict:
        return enter(known("uporni"), f"c-uporni-{i}")["variables"]

    with ThreadPoolExecutor(max_workers=broj_pokusaja) as pool:
        ishodi = list(pool.map(pokusaj, range(broj_pokusaja)))

    broj = Counter(v["outcome"] for v in ishodi)
    owners = slot_owners()

    check("tocno jedna pobjeda", broj["won"] == 1, str(dict(broj)))
    check(
        "ostale prijave su odbijene kao ponovljene",
        broj["already_won"] + broj["in_progress"] == broj_pokusaja - 1,
        str(dict(broj)),
    )
    check("zauzeo je tocno jedno mjesto", owners.count("uporni") == 1)
    check(f"preostalo je {len(PRIZES) - 1} slobodnih mjesta",
          owners.count(None) == len(PRIZES) - 1)
    check("nema zaostalih brava", leftover_locks() == [], str(leftover_locks()))


# ---------------------------------------------------------------- main

SCENARIJI = [
    s0_ugovor,
    s0b_redis_nedostupan,
    s1_anonimni,
    s2_prvi_pobjednik,
    s3_isti_razgovor,
    s4_novi_razgovor,
    s5_redom,
    s6_iscrpljen_fond,
    s7_oblik_rezultata,
    s8_utrka_razliciti,
    s9_utrka_isti,
]


def main() -> int:
    print(f"Akcija  : {ACTION}")
    print(f"Prefiks : {PREFIX}")
    print(f"Nagrade : {len(PRIZES)} -> {PRIZES}")

    for scenarij in SCENARIJI:
        scenarij()

    reset_draw()

    print("\n" + "-" * 60)
    print(f"UKUPNO: {passed} proslo, {failed} palo")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())