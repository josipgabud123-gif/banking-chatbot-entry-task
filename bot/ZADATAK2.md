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

---

## 10. Razdvajanje pitanja od prijave

### Problem

Ruta `prize_draw` izvršava akciju koja korisnika **stvarno prijavljuje** u igru.
Prvotna verzija imala je samo primjere namjere prijave, ali semantički usmjerivač
na nju je slao i obična **pitanja** o igri:

| poruka | ruta | pouzdanost |
|---|---|---|
| Who can participate in the prize draw? | `prize_draw` | **0,922** |
| Am I eligible for the prize draw? | `prize_draw` | 0,917 |
| How does the prize draw work? | `prize_draw` | 0,820 |
| What prizes can I win? | `prize_draw` | 0,797 |
| Did I win anything? | `prize_draw` | 0,611 |

Osam od devet probnih pitanja pokretalo je akciju. Korisnik koji je samo pitao
koje nagrade postoje potrošio bi time svoju **jedinu** prijavu.

To je u neskladu s člankom 5 pravila igre: *„Korisnik sudjeluje tako da chatbotu
jasno izrazi želju za prijavom"* — pitanje nije jasna želja za prijavom.

### Rješenje

Dodana je zasebna ruta `prize_draw_info` tipa `rag` koja odgovara na pitanja o
igri iz dokumenta s pravilima, bez ikakve izmjene stanja.

| ruta | tip | namjera | učinak |
|---|---|---|---|
| `prize_draw` | llm + akcija | *prijavi me* | izvršava prijavu |
| `prize_draw_info` | rag | *reci mi o igri* | odgovara iz pravila, **ne mijenja stanje** |

Primjeri su razdvojeni po **glagolskom načinu**: `prize_draw` zadržava samo
zapovjedne formulacije („Enter me into the contest"), a iz njega su uklonjena
dva pitanja koja su ga vukla na pogrešnu stranu („How do I join the giveaway?",
„Can I take part in the prize draw?"). `prize_draw_info` dobiva isključivo
upitne formulacije.

`response_style` nove rute izričito nalaže da se korisnika ne prijavljuje i da mu
se, ako želi sudjelovati, kaže neka to jasno izrazi.

### Mjerenje

Testirano **parafrazama kojih nema među primjerima** — vlastiti primjeri uvijek
pogađaju sami sebe i ništa ne dokazuju.

Prvi krug: **7/9 pitanja**, 6/6 prijava. Dva promašaja:

| poruka | išla na | razlog |
|---|---|---|
| Am I eligible for the prize draw? | `prize_draw` 0,863 | pitanje o pravu sudjelovanja |
| Is the competition free to enter? | `prize_draw` 0,731 | sadrži „to enter" |

Dodana su **dva primjera, jedan po rupi**, i to susjedne formulacije a ne sami
probni upiti („Am I allowed to join the prize draw?", „Does entering the
competition cost anything?").

Drugi krug: **9/9 pitanja, 6/6 prijava.**

Regresija nad svih 12 ruta: **29/29** — nijedna postojeća ruta nije oštećena.
Testovi akcije: **65/65**.

### Zabilježena posljedica — smanjena marža fallbacka

Poruka `Who won the world cup in 1998?` prije izmjene imala je rezultat **0,450**,
nakon izmjene **0,520**, uz prag 0,55.

Približila se primjeru *„Who can participate in the prize draw?"* zbog zajedničkog
obrasca „Who … in …" i blizine „won" i „win". I dalje završava u fallbacku, ali
marža je pala s 0,100 na **0,030**.

Nije popravljeno namjerno: preformuliranje tog primjera oslabilo bi rutu na
pitanju koje stvarni korisnici doista postavljaju. Bilježi se kao poznata
posljedica — pri svakoj budućoj izmjeni ruta tu stavku treba pratiti, uz onu
već zabilježenu u `ZADATAK1.md` (0,553 uz prag 0,55).

### Corpus — zašto engleski, a ne priloženi hrvatski dokument

Ruta je najprije povezana s priloženim dokumentom
`corpus/pravila_nagradne_igre_najbrzi_prst.md`, koji je do tada stajao nekorišten
u projektu. Mjerenje je pokazalo dva kvara.

**Bot je odgovarao na hrvatskom**, dok sve ostale rute odgovaraju na engleskom:

> *„Prema pravilima nagradne igre „Najbrži prst", postoje šest nagrada…"*

Izričita uputa u `response_style` da se odgovara na engleskom to je riješila, ali
je ostao drugi, teži problem.

**Odgovor je bio činjenično kriv na najvažnijem pravilu:**

> P: „Who can participate in the prize draw?"
> O: *„participation in the prize draw is open to all users. **There are no
> restrictions on who can participate**, and no purchase or subscription is
> required."*

Članak 4 pravila kaže suprotno — pravo sudjelovanja imaju **samo** identificirani
korisnici. Dohvaćen je ulomak o besplatnosti („nije uvjetovano kupnjom") i model
ga je poopćio u „nema ograničenja".

To je isti obrazac zabilježen u `ZADATAK1.md` (poglavlje 6.2): `llama3.2:3b`
spaja pravilo i susjednu tvrdnju kad nisu izričito razdvojeni. Uz to je
embedding model jednojezično engleski (poglavlje 6.1), pa je hrvatski corpus
u ovom sustavu ionako u nepovoljnom položaju.

**Rješenje:** napisan je `corpus/prize_draw_rules.md` — engleska radna verzija
istih pravila, strukturirana za mali model:

- **besplatnost i pravo sudjelovanja su u odvojenim sekcijama**, a u sekciji o
  cijeni stoji izričita negacija: *„The fact that taking part is free does not
  remove the requirement to be an identified user."*;
- zabrana anonimnog sudjelovanja ponovljena je i proširena
  (*„never receives a prize and never occupies a place in the prize pool"*);
- razlika između pitanja i prijave upisana je **u sam corpus**, ne samo u prompt:
  *„Asking a question about the prize draw is not an entry."*

Izvorni hrvatski dokument ostaje u projektu nepromijenjen.

### Provjera odgovora nakon izmjene

| pitanje | ishod |
|---|---|
| Who can participate in the prize draw? | točno — samo identificirani korisnici |
| Can anonymous users take part? | točno — izričito ne |
| What prizes can I win? | točno — svih šest, točnim redoslijedom |
| Is the competition free to enter? | točno |

Dva daljnja pitanja (*„Can I win more than one prize?"*,
*„What happens after all the prizes are gone?"*) nisu potvrđena jer je okolina
pala pod opterećenjem modela — API je izgubio vezu prema Ollami. Sadržaj za oba
pokriven je u corpusu zasebnim sekcijama („One entry per user", „When the prize
pool runs out"), ali **odgovor nije izmjeren** i to se ovdje bilježi kao
neprovjereno.
