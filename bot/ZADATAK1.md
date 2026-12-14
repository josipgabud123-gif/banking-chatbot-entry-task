# Zadatak 1 — Proširenje bankarskih tema

Kratko obrazloženje implementacije.

Dodane rute: `branch_atm_info` (rag), `payments_transfers` (rag),
`digital_banking_support` (static).

---

## 1. Kako su odabrane teme

Teme nisu birane po osjećaju nego **mjerenjem prije pisanja ijedne rute**.

Postupak: kandidat-tema se formulira kao nekoliko korisničkih poruka, poruke se
puste kroz postojeći semantički usmjerivač, i gleda se gdje završe. Tema koja
već pada na neku postojeću rutu s visokom pouzdanošću nije prazan prostor nego
preklapanje — nova ruta bi se s postojećom otimala oko istih poruka.

| kandidat | pada na | rezultat | odluka |
|---|---|---|---|
| prijava prijevare / phishing | `card_blocking` | **0,714** | odbačeno |
| prigovor / žalba | `agent_handoff` | 0,640 | odbačeno |
| otvaranje računa | `agent_handoff` | 0,626 | odbačeno |
| poslovnice i bankomati | — | 0,47–0,53 → fallback | **uzeto** |
| plaćanja i transferi | — | 0,42–0,54 → fallback | **uzeto** |
| digitalno bankarstvo | — | fallback | **uzeto** |

Odbačeni su i pojedinačni primjeri unutar prihvaćenih tema:
`The ATM kept my card` → `card_blocking` **0,762**;
`How do I pay someone at another bank?` → `agent_handoff` 0,650.
Oba opisuju situaciju koju postojeća ruta već pokriva bolje.

**Prag usmjerivača je 0,55.** Tema čije poruke padaju ispod toga doista nije
pokrivena; tema koja prelazi 0,6 na postojećoj ruti jest.

## 2. Zašto ti tipovi ruta

**`branch_atm_info` i `payments_transfers` su `rag`**, jer su to teme s
**činjeničnim sadržajem koji se mijenja** — radna vremena, limiti podizanja,
rokovi izvršenja, cijene prijenosa. Takav sadržaj pripada u dokument koji se
održava odvojeno od konfiguracije, a ne u fiksni tekst odgovora. Uz to je
odgovor različit za svako pitanje unutar teme, pa statički tekst ne bi prolazio.

**`digital_banking_support` je `static`**, jer je odgovor na sve varijante
pitanja **isti i mora biti isti**: demo ne može resetirati lozinku ni otključati
račun, a pristupni problemi rješavaju se isključivo kroz provjerene kanale.
Tema gdje je jedini ispravan odgovor „ovo se ovdje ne radi, idite tamo" ne treba
ni dohvat ni generiranje — statički tekst je točniji, brži i ne može halucinirati.

Zahtjev da najmanje jedna ruta bude `rag` ispunjen je dvjema rutama.

## 3. Kako su birani primjeri

Polazna postavka: **primjer koji sam napišeš uvijek pogađa sam sebe.** Ako rutu
provjeravaš njezinim vlastitim primjerima, mjeriš da je kosinusna sličnost teksta
sa samim sobom visoka — što ništa ne dokazuje.

Zato je korišten ovaj ciklus:

1. napisati početni skup primjera;
2. sastaviti **parafraze koje nisu među primjerima** i pustiti ih kroz usmjerivač;
3. gdje parafraza promaši, dodati **jedan** primjer koji pokriva tu rupu;
4. ponoviti regresiju nad **svim** rutama, da novi primjer nije nešto ukrao.

Primjeri su namjerno raznoliki po registru: izravno pitanje
(„What is an IBAN?"), opis problema („Why was my transfer returned?"),
molba („How do I set up a standing order?") i kolokvijalna formulacija
(„Is there a cash machine around here?"). Uključena je i jedna poruka s
tipfelerom, jer ih stvarni korisnici pišu.

Primjer se dodaje **tek kad mjerenje pokaže rupu**, jedan po rupi. Dodavanje
primjera „za svaki slučaj" širi rutu u tuđi prostor i izaziva obrnute promašaje.

## 4. Što je provjereno

| provjera | rezultat |
|---|---|
| parafraze iste namjere na istu rutu | da |
| nepovezane poruke u fallback | 3/3 (`Peru`, `pizza`, `world cup`) |
| RAG ruta koristi očekivani dokument | da, izolirane kolekcije po ruti |
| sadržaj odgovora odgovara tipu rute | da |
| novi primjeri ne kvare postojeće rute | **29/29 regresija, 11 ruta** |

---

## 5. Dvojbeni i pogrešno klasificirani upiti

### 5.1 „Where do I find my account number for a transfer?" — ostavljeno namjerno

Ide na `account_balance` (0,664), a ne na `payments_transfers` (0,585).

Pokušaj popravka dodavanjem primjera *„Where do I find my IBAN for a payment?"*
**nije imao učinka** — rezultat je ostao 0,664 do tisućinke. Za embedding model
„IBAN" (tehnički pojam) i „account number" (svakodnevni izraz) nisu dovoljno
bliski.

**Odluka: ostavljeno kako jest.** Poruka je stvarno dvosmislena. „Account number"
je osobni podatak o računu, a `account_balance` je po opisu zadužen za
*„balance, transactions, salary, or personal account data"* — na pitanje
*„What is my account number?"* ta bi ruta bila ispravan izbor.

Otimanje te poruke tražilo bi primjer s riječima „account number" u ruti
`payments_transfers`, što gura primjere u tuđi teritorij i riskira obrnuti
promašaj kod stvarnih upita o stanju računa.

**Granicu koja je dvojbena i čovjeku bolje je dokumentirati nego otimati.**

### 5.2 Tanka margina

*„How do I make a monthly payment happen automatically?"* → `payments_transfers`
**0,553**, uz prag **0,55**. Prolazi s rezervom od 0,003.

Svaka buduća ruta koja dotakne ponavljajuća plaćanja, pretplate ili rate mogla bi
je preuzeti. Pri dodavanju novih ruta tu stavku treba posebno pratiti; ako padne,
dodati primjer tipa *„How do I pay the same amount every month?"*.

**Prolaz nije isto što i siguran prolaz** — vrijedi gledati maržu, ne samo
prošlo/palo.

---

## 6. Uočena ograničenja sustava

Nalazi iz rada koji nisu greške implementacije nego svojstva sustava.

### 6.1 Embedding model je jednojezičan

| konfiguracija | rezultat |
|---|---|
| engleski primjeri + engleski upiti | 14/14 |
| engleski primjeri + **hrvatski** upiti | **0/12**, sve fallback (0,418–0,510) |
| hrvatski primjeri + hrvatski upiti | 6/10 |

U potpuno hrvatskoj konfiguraciji **fallback prestaje raditi**: nebankarske poruke
dosežu visoke rezultate — *„Koji je glavni grad Perua?"* → `loan_info` **0,690**,
*„Preporuči mi recept za pizzu"* → `account_balance` **0,626**. Iste poruke na
engleskom daju 0,411 i 0,453, dakle uredan fallback.

Na hrvatskom se skala stisne prema gore i razmak između prave namjere i šuma
nestaje, pa prag od 0,55 više ne razdvaja.

**Zato su sve rute pisane na engleskom.** Za hrvatsko tržište bio bi nužan
višejezični embedding model (`bge-m3`, `multilingual-e5`).

### 6.2 Mali model proturječi sam sebi kad sekcija sadrži pravilo i iznimku

Pojavilo se dvaput tijekom pisanja corpusa:

> *„Can I get cash at 2am?"* → **„No, you cannot get cash at 2am.** According to
> the ATM availability, the ATM network is available 24 hours a day…"

Dohvat je u oba slučaja bio **ispravan** — vraćen je točan ulomak. Problem je bio
u tome što je sekcija sadržavala i pravilo i iznimku (radno vrijeme poslovnica uz
dostupnost bankomata). `llama3.2:3b` primijeni pravilo i na iznimku.

**Rješenje:** razdvojiti sekcije i **izričito negirati**
(„The 15:00 cut-off time does not apply to instant payments").

Corpus za mali model ne piše se kao za čovjeka — bez kontrasta unutar sekcije i
eksplicitno i ono što je očito.

### 6.3 Ograničenje zapisano u corpusu jače je od istog ograničenja u promptu

> *„Is there a cash machine around here?"* → „Yes, there are ATMs around here. You
> can find them in the city centre, **which is a short walk from here**."

Bot nema podatak o lokaciji korisnika. Uzrok je bila rečenica u corpusu
(*„The city centre of every larger city has at least one branch and several
ATMs"*), a uputa u `response_style` da ne tvrdi lokaciju **nije** bila dovoljna —
model slijedi sadržaj prije upute.

**Rješenje:** ukloniti rečenicu iz corpusa i u dokument upisati što bot ne može
znati.

### 6.4 Pozitivna ocjena ne znači točan odgovor

Na pitanje *„Do you work on weekends?"* bot je odgovorio samo „Branches are closed
on Sunday and on public holidays" — izostavio je da je subota otvorena 08:00–13:00
i da bankomati rade 0–24. Odgovor je dobio ocjenu **Positive**.

Ocjena mjeri dojam, ne činjeničnu potpunost. Isti zaključak korišten je i u
analizi u Zadatku 3.

### 6.5 Više pitanja u jednoj poruci

Usmjerivač bira **jednu** rutu za cijelu poruku. Na tri pitanja odjednom model je
odgovorio 2/3 točno, a jedan odgovor se odnosio na asistenta umjesto na banku
(„I do not work on weekends").

Očekivano ograničenje arhitekture, ne greška — vrijedi ga opisati, ne krpati.

### 6.6 Tiha korupcija konfiguracije

Izostavljena crtica (`- `) ispred `id:` nove rute **ne izaziva grešku**. Ključevi
nove rute prepišu prethodnu rutu, koja nestane, a loader prijavi `OK, 7 ruta` bez
upozorenja. Nova ruta pritom naslijedi `on_enter` izbrisane rute.

**Detekcija:** nakon svake izmjene `routes.yaml` prebrojati rute, ne samo gledati
je li loader prošao. YAML greška koja ne pukne opasnija je od one koja pukne.

---

## 7. Napomena o promjeni izvan `bot/`

`Dockerfile` je promijenjen s `python:3.12-slim` na `python:3.13-slim`.

Razlog: `pyproject.toml` ima `requires-python = ">=3.13"`, a `.python-version`
sadrži `3.13`. S Pythonom 3.12 `uv sync` ne prolazi i image se ne gradi.

To je **jedina** izmjena izvan direktorija `bot/` u cijeloj predaji.
