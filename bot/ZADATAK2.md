# Zadatak 2 — Nagradna igra „Najbrži prst"

Kratko obrazloženje implementacije.

- Ruta: `prize_draw` (`bot/routes.yaml`)
- Akcija: `bot/actions/prize_draw.py`
- Test: `bot/tests/test_prize_draw.py`

---

## 1. Kako je modelirano stanje

Fond nagrada je **fiksan niz od 6 mjesta**. Svako mjesto je zaseban Redis ključ:

```
prize_draw:v1:slot:1   ->  {"user": "ana",   "at": 1765432101.23}
prize_draw:v1:slot:2   ->  {"user": "marko", "at": 1765432103.87}
...
prize_draw:v1:slot:6
```

Redni broj ključa je ujedno i redoslijed prijave, a time i nagrada —
`slot:1` nosi prvu nagradu iz liste `prizes:` u `routes.yaml`, `slot:2` drugu i tako dalje.
Nagrade se ne zapisuju u Redis; Redis čuva samo **tko** je zauzeo koje mjesto i **kada**.
Nagrada se izvodi iz konfiguracije po poziciji.

Vrijednost je JSON zato što je trebalo zapisati dvije stvari odjednom —
korisnika i trenutak prijave — a `SET` prima samo jednu vrijednost.

Uz to postoji i privremeni ključ brave:

```
prize_draw:v1:lock:<korisnik>     TTL 10 s
```

### Zašto ne jedan ključ s listom

Razmatrana je varijanta u kojoj je cijela igra jedan ključ (lista ili set svih prijava).
Odbačena je jer bi tada dva istovremena zahtjeva morala čitati, mijenjati i vraćati istu
vrijednost — klasičan *read-modify-write*, koji bez `WATCH`/`MULTI`/`EXEC` ili Lua skripte
nije siguran. Rastavljanjem fonda na 6 neovisnih ključeva problem nestaje:
svako mjesto se zauzima jednom jedinom atomarnom naredbom.

---

## 2. Kako se sprječava dvostruka dodjela nagrade

Mjesto se zauzima naredbom:

```
SET prize_draw:v1:slot:N <podaci> NX
```

`NX` znači *postavi samo ako ključ ne postoji*. Redis obrađuje naredbe
jednu po jednu u jednoj petlji, pa kod dva istovremena zahtjeva za isto mjesto
**točno jedan** dobije `OK`, a drugi dobije `nil` i ide pokušati na sljedeće mjesto.
Nema trenutka u kojem bi oba mislila da su uspjela.

Akcija prvo pročita sva mjesta jednim `MGET`-om da zna gdje ima smisla pokušati,
ali se na taj pročitani snimak **ne oslanja** — odluka pada tek na `SET NX`.
`MGET` je ovdje samo ušteda, a ne dio sigurnosne logike.

Ako se mjesto u međuvremenu popunilo, petlja ide dalje; ako su sva zauzeta,
ishod je `exhausted`.

---

## 3. Kako se sprječava dvostruka prijava istog korisnika

Dvije razine:

**Provjera** — nakon `MGET`-a akcija prođe kroz sve zauzete slotove i pogleda
je li među njima već taj korisnik. Ako jest, vraća `already_won` s izvornom
pozicijom, nagradom i vremenom. Budući da je ključ identiteta `user_id` /
`username`, a ne `conversation_id`, isti korisnik dobiva isti odgovor i iz
potpuno novog razgovora.

**Brava** — provjera iznad čita stanje u jednom trenutku. Da dvije prijave
istog korisnika ne bi obje prošle provjeru prije nego što je ijedna upisala svoj
slot, na početku se pokušava postaviti:

```
SET prize_draw:v1:lock:<korisnik> 1 NX EX 10
```

Prvi zahtjev dobije bravu i nastavlja. Drugi je ne dobije i vraća `in_progress`
— uz uvjet da u međuvremenu nije već vidio zapisanu pobjedu, u kojem slučaju
ide ispravniji odgovor `already_won`.

Brava se otpušta u `finally` bloku, dakle i kad akcija pukne.
`EX 10` je osigurač za slučaj da proces bude nasilno prekinut prije `finally`:
nakon 10 sekundi Redis sam briše bravu. Vrijednost je odabrana da bude
**veća ili jednaka** `timeout_seconds` akcije — da brava ne istekne dok akcija
još radi.

Važno: brava štiti **samo od dvostruke prijave istog korisnika**. Ne služi kao
globalna brava nad fondom i ne usporava različite korisnike — oni se i dalje
utrkuju paralelno, a `SET NX` po slotu ih razdvaja.

---

## 4. Zašto nema izgorjelih nagrada

„Izgorjela" nagrada je mjesto koje je označeno kao zauzeto, a nitko ga nije dobio.
Nastaje kad se rezervacija i dodjela rade u dva koraka, pa proces padne između njih.

Ovdje toga nema jer su rezervacija i dodjela **isti korak**: u trenutku kad
`SET NX` uspije, u ključu već stoji ime pobjednika. Ne postoji stanje
„zauzeto, ali bez vlasnika".

Ako Redis nije dostupan, iznimku hvata `run_action` iz SDK-a i vraća
`ok: false` s porukom — nijedan ključ nije dirnut.

---

## 5. Zašto baš te Redis naredbe

| Naredba | Zašto |
|---|---|
| `SET ... NX` | atomarno zauzimanje; jedina naredba koja sama po sebi rješava utrku |
| `SET ... NX EX` | isto, uz automatsko oslobađanje brave ako proces nestane |
| `MGET` | sva mjesta u jednom odlasku na server umjesto 6 odvojenih `GET`-ova |
| `DEL` | otpuštanje brave u `finally` |

Namjerno **nije** korišteno:

- **Lua / `EVAL`** — nije potrebno. Lua rješava slučaj kad više naredbi mora
  proći kao cjelina; ovdje je cijela kritična odluka jedna jedina naredba.
- **`WATCH` / `MULTI` / `EXEC`** — optimističko zaključavanje traži petlju
  ponovnog pokušaja. Pod opterećenjem se zahtjevi međusobno obaraju i petlja
  se produljuje. `SET NX` daje isti rezultat bez ijednog ponavljanja.
- **`INCR` kao brojač prijava** — brojač kaže koliko ih je bilo, ali ne i tko
  je bio koji po redu. Trebalo je i jedno i drugo.
- **`SADD` / `ZADD`** — set bi spriječio dvostruki unos istog korisnika, ali
  ne dodjeljuje poziciju atomarno; i dalje bi trebalo zasebno odlučiti koje je
  mjesto čije.

---

## 6. Reset i nova instanca igre

Svi ključevi nose prefiks iz konfiguracije:

```yaml
config:
  key_prefix: prize_draw:v1
```

Nova igra pokreće se promjenom prefiksa u `prize_draw:v2` i restartom API-ja.
Stari ključevi ostaju netaknuti, pa je povijest prethodne igre i dalje dostupna.

Tvrdi reset postojeće igre (briše podatke):

```
redis-cli --scan --pattern 'prize_draw:v1:*' | xargs redis-cli DEL
```

---

## 7. Kako doći do prijava kad igra završi

Dvije neovisne evidencije:

**Redis** — `MGET prize_draw:v1:slot:1 ... :6` vraća pobjednike po redu,
sa zapisanim vremenom prijave u svakom zapisu.

**Povijest razgovora** — svaka akcija vraća strukturirane vrijednosti
(`outcome`, `user_key`, `position`, `prize`, `claimed_at`, `prizes_total`)
koje se spremaju uz poruku. Preko ekrana **History** i izvoza u Excel
dobiva se popis **svih** prijava, uključujući i one neuspješne
(`anonymous`, `already_won`, `exhausted`) — što Redis ne čuva, jer u njemu
ostaju samo pobjednici.

---

## 8. Ishodi akcije

| `outcome` | Kada | `ok` |
|---|---|---|
| `anonymous` | korisnik nema identitet | `true` |
| `won` | zauzeo slobodno mjesto | `true` |
| `already_won` | već ima mjesto od prije | `true` |
| `in_progress` | druga njegova prijava se upravo obrađuje | `true` |
| `exhausted` | sva mjesta zauzeta | `true` |
| `error` | fond nagrada nije konfiguriran | `false` |

`ok` je `false` samo kod stvarne greške. Uredno odbijanje
(anoniman korisnik, prazan fond) nije greška nego valjan ishod,
pa ostaje `true`.

---

## 9. Testiranje

### Pokretanje

Iz korijena projekta, uz pokrenut `docker compose`:

```
docker compose exec api .venv/bin/python bot/tests/test_prize_draw.py
```

Test sam čisti Redis prije svakog scenarija i nakon posljednjeg, pa se može
pokretati koliko god puta bez posljedica na stanje igre. Izlazni kod je `0`
ako je sve prošlo, inače `1`.

### Struktura

Test je u `bot/tests/test_prize_draw.py` i radi na dvije razine.

**Ugovor sa SDK-om** (`S0`, `S0b`) — akcija se pokreće kao **zaseban proces**
kojem JSON stiže na stdin, točno onako kako to radi `core/actions.py`.
Payload je ista struktura koju gradi `_build_payload`. Ovo je jedini način
da se provjeri ono što izravni poziv funkcije ne vidi:

- da akcija ispravno čita ulaz sa stdina;
- da na stdout ispisuje **točno jedan redak** — zalutali `print()` bi u
  produkciji srušio parsiranje rezultata, a test to hvata;
- da se `core.actions_sdk` može importirati iz konteksta podprocesa;
- da `run_action` pad Redisa pretvara u uredan `ok: false` umjesto u iznimku.

**Logika** (`S1`–`S9`) — `handle()` se poziva izravno, bez podprocesa.
Oko 200 puta brže (4 ms naspram 850 ms po pozivu), pa su utrke s nekoliko
desetaka paralelnih prijava izvedive bez čekanja. Način pokretanja ne mijenja
logiku koja se testira, a ugovor je već pokriven u `S0`.

### Pokriveni scenariji

| | Scenarij | Način |
|---|---|---|
| S0 | ugovor sa SDK-om: stdin, jedan JSON na stdout | podproces |
| S0b | Redis nedostupan — `ok: false`, fond netaknut | podproces |
| S1 | anonimni korisnik ne može sudjelovati | izravno |
| S2 | prvi poznati korisnik osvaja prvu nagradu | izravno |
| S3 | isti korisnik ponovno u istom razgovoru | izravno |
| S4 | isti korisnik iz novog razgovora | izravno |
| S5 | različiti korisnici redom osvajaju ostatak | izravno |
| S6 | korisnik nakon iscrpljenog fonda | izravno |
| S7 | `ActionResult` odgovara stvarnom ishodu | izravno |
| S8 | 60 različitih korisnika u istom trenutku | izravno |
| S9 | isti korisnik, 50 prijava u istom trenutku | izravno |

S1–S7 pokrivaju popis provjera iz zadatka. S0b i S8–S9 pokrivaju pitanje
*„što ako dvije prijave stignu u gotovo istom trenutku"*.

### Što utrke dokazuju

`S8` šalje deseterostruko više korisnika nego što ima nagrada i provjerava:

- broj pobjednika je točno jednak broju nagrada;
- svaka pozicija je dodijeljena točno jednom;
- **nijedno mjesto nije ostalo prazno** — nema izgorjelih nagrada;
- nijedan korisnik ne drži dva mjesta;
- nakon svega nema zaostalih `lock:*` ključeva.

`S9` šalje 50 prijava istog korisnika odjednom i očekuje točno jednu pobjedu.
Ostale završavaju kao `already_won` ili `in_progress` — koje od to dvoje ovisi
o tome je li zahtjev stigao prije ili nakon što je prvi upisao svoje mjesto;
oba su ispravna ishoda, pa se zbrajaju.

Iako se `handle()` poziva izravno, dretve se stvarno preklapaju: Python otpušta
GIL dok čeka odgovor od Redisa. Utrka se ionako odvija u Redisu, a ne u Pythonu.

### Konfiguracija nije duplicirana

Test čita nagrade i prefiks iz `bot/routes.yaml`, ne iz vlastitog popisa.
Promjena fonda nagrada u konfiguraciji automatski mijenja i očekivanja testa.
