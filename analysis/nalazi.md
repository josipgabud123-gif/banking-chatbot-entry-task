# Radne bilješke — Zadatak 3

Nalazi utvrđeni tijekom analize. Služi kao podloga za `izvjestaj.ipynb`.

---

## Struktura podataka i nazivnici

Izvoz: `export_baseline_100.xlsx`, snimljen prije početka rada na Zadacima 1 i 2.
Baza danas sadrži 123 razgovora; ovaj izvoz obuhvaća samo 100 sintetičkih
iz razdoblja 1.4.–24.5.2026. Preostalih 23 (7., 9. i 11.12.2026.) su vlastiti
testni razgovori i isključeni su iz analize.

| | |
|---|---|
| razgovora | 100 |
| poruka ukupno | 320 |
| — `assistant` | 210 |
| — `user` | 110 |

**Ključna odluka o nazivniku.** Od 210 assistant poruka njih 100 je `welcome` —
automatski pozdrav, jedan po razgovoru, koji nije odgovor ni na kakvo pitanje.
Preostaje **110 stvarnih odgovora**, točno koliko ima i korisničkih poruka.

Svaka metrika o prepoznavanju namjera računa se na nazivniku **110**, ne 210.
Na 210 bi svaki udio bio razvodnjen upola.

### Zamke u stupcima

- `retrieved_documents` sadrži tekst `"[]"` kad je dohvat prazan — `notna()`
  ga broji kao popunjen. Stvaran broj dohvata utvrđuje se usporedbom s `"[]"`.
- `handoff_requested` i `handed_to_agent` imaju `False` kao vrijednost, ne rupu.
- `rating`, `route_id`, `action_result` postoje samo na assistant porukama.

---

## Pokrivenost ocjena

| | |
|---|---|
| odgovora | 110 |
| ocijenjeno | 85 (77 %) |
| — pozitivnih | 50 |
| — negativnih | 35 |
| bez ocjene | 25 |

`welcome` poruke nemaju nijednu ocjenu. Izostanak ocjene **nije** neutralna
ocjena — o tih 25 odgovora ne znamo ništa.

---

## Mehanizmi odgovaranja

Bot koristi četiri različita mehanizma, svaki s vlastitim načinom otkazivanja:

| mehanizam | rute | odgovora |
|---|---|---|
| RAG | `loan_info`, `card_blocking` | 33 |
| akcija | `redis_counter`, `weather_lookup` | 20 |
| statički / LLM | ostale | ostatak |

Svaki kvar treba pripisati mehanizmu kojim je odgovor nastao — RAG koji je
dohvatio krivi dokument i statički odgovor koji ne pokriva pitanje nisu
isti problem i ne popravljaju se istim radom.

---

## Fallbackovi — 14 slučajeva, 7 jedinstvenih tema

| # | pitanje | ponavljanja | kategorija | treba |
|---|---|---|---|---|
| 1 | What is the daily ATM withdrawal limit? | 2× | nema teme | bankomati / poslovnice |
| 2 | How do I change my standing order? | 2× | nema teme | plaćanja |
| 3 | Can I open a savings account for my child? | 2× | nema teme | otvaranje računa |
| 4 | What documents do I need for a home loan? | 2× | **promašaj rute** | `loan_info` |
| 5 | I want a real person, please. | 2× | **promašaj rute** | `agent_handoff` |
| 6 | How much does an international transfer cost? | 2× | nema teme | plaćanja |
| 7 | Do you support instant SEPA payments? | 2× | nema teme | plaćanja |

### Što iz toga slijedi

**Omjer kvarova:** 10 od 14 su rupe u pokrivenosti, 4 su promašaji usmjerivača.
Većina posla je pisanje novog sadržaja, ne podešavanje routinga.

**Plaćanja su najveća pojedinačna rupa:** tri različite teme, 6 od 14
fallbackova. Nijedno drugo područje nije blizu.

**Najozbiljniji pojedinačni slučaj je #5.** Korisnik koji traži čovjeka već je
odustao od bota; umjesto prebacivanja dobiva „preformulirajte pitanje". Jedini
slučaj u skupu gdje bot aktivno stoji na putu korisniku umjesto da mu samo ne
pomogne. Kandidat za prvo mjesto u prioritetima unatoč manjem volumenu od
plaćanja.

**Fallback nije uvijek kvar.** Kod pet tema koje bot nema, fallback je ispravno
ponašanje — bot je točno prepoznao da ne zna i to priznao umjesto da izmisli.

---

## Opažanja o kvaliteti dataseta

**Svako fallback pitanje pojavljuje se točno dvaput.** Sedam jedinstvenih tema
× 2 = 14, bez iznimke. To nije ponašanje stvarnih korisnika nego generator koji
je svaki scenarij odigrao dva puta. Posljedica: fallbackovi pokrivaju 7 stvarnih
tema, ne 14 — raznolikost je upola manja nego što brojka sugerira.

**Nijedan anoniman razgovor nije višekoračan.** Svih 10 razgovora s dva pitanja
pripada poznatim korisnicima; svih 25 anonimnih ima točno jedno pitanje.

Dva moguća čitanja, koja podaci **ne razdvajaju**:
- ponašanje korisnika — anonimni postave jedno pitanje i odu;
- artefakt generatora — anonimni razgovori su jednostavno generirani kraći.

**Razgovori su vrlo uniformni** — svi imaju 3 ili 5 poruka, nijedan drugačije.

---

## Veza sa Zadatkom 1

Dvije rute napisane u Zadatku 1 — `branch_atm_info` i `payments_transfers` —
pokrivaju 8 od 14 fallbackova (teme #1, #2, #6, #7).

Napomena: Zadatak 1 rješavan je neovisno o ovim podacima, odabirom tema prema
mjerenju semantičkih sudara s postojećim rutama. Veza je zapažanje, ne zasluga.

---

## Otvorene mogućnosti

**Provjera hipoteze o promašajima rute.** Teme #4 i #5 označene su kao promašaji
usmjerivača, što je provjerljiva tvrdnja — tih 7 pitanja može se pustiti kroz
današnji usmjerivač i vidjeti padaju li i dalje u fallback. Jedini dio izvještaja
u kojem bi hipoteza bila stvarno testirana, a ne samo iznesena.

---

## Negativne ocjene — 35 slučajeva

Raspodjela po rutama:

| ruta | negativnih |
|---|---|
| `fallback` | 13 |
| `small_talk` | 7 |
| `account_balance` | 5 |
| `card_blocking` | 4 |
| `loan_info` | 3 |
| `weather_lookup` | 2 |
| `redis_counter` | 1 |

Trinaest otpada na fallbackove obrađene gore. Preostala 22 nastala su na rutama
koje su se **aktivirale** — tu je bot mislio da zna odgovor.

### Simetrično preklapanje `loan_info` ↔ `card_blocking`

| | |
|---|---|
| 3× | „What is the interest rate on a car loan?" → **„Block your card immediately."** |
| 3× | „Someone stole my credit card." → **„Loan eligibility depends on your income."** |

Promašaji idu u **oba smjera** između istog para ruta. To nije slučajan šum nego
preklapanje skupova primjera u prostoru značenja — isti problem koji je u
Zadatku 1 mjeren skriptom za sudare, ovdje prisutan među postojećim rutama.

Popravak nije „bolji primjeri" općenito nego **razdvajanje ta dva skupa**:
maknuti ono što ih spaja, dodati ono što ih razlikuje. Mjerljivo istom skriptom.

**Promašaj rute na statičkoj ruti opasniji je od fallbacka.** Statička ruta uvijek
izgovori isti tekst bez obzira na pitanje — nema mehanizma koji bi primijetio da
odgovor ne odgovara pitanju. Korisnik koji pita za kamatu dobije uputu da blokira
karticu; korisnik koji prijavljuje krađu kartice dobije informaciju o kreditnoj
sposobnosti, a kartica ostaje aktivna.

### Handoff — 8 od 12 (67 %)

| zahtjev | ishod | puta |
|---|---|---|
| (razni) | `agent_handoff`, prebačen | 8 |
| „I want a real person, please." | `fallback` | 2 |
| „I need to speak to a human agent." | `small_talk` | 1 |
| „This bot is not helping. Connect me to support." | `small_talk` | 1 |

**Jedan od tri zahtjeva za ljudskim agentom ne dođe do čovjeka.**

Kvar je na izlazu u nuždi — putu kojim korisnik bježi kad sve ostalo zakaže.
U posljednjem slučaju korisnik doslovno kaže da mu bot ne pomaže i dobije
odgovor „kako vam mogu pomoći?".

**Ograda:** tih 12 identificirano je ručnim čitanjem fallbackova i negativno
ocijenjenih poruka. Zahtjev za čovjekom u neocijenjenoj poruci ne bi bio
zabilježen, pa je **12 donja granica**, a stvarni omjer može biti lošiji.

### Nedeterminizam na graničnom pitanju

Deset razgovora je **identično do zadnje riječi**:

```
[assistant] Welcome! I am a demo banking assistant...
[user     ] I would like information about a personal loan.
[assistant] We offer personal loans. Eligibility depends on income...
[user     ] What documents do I need?
[assistant] ???
```

Ishod:

| odgovor | ruta | razgovora |
|---|---|---|
| „Identification and proof of income may be required…" | `loan_info` | 5 |
| „I am a demo banking assistant. You can ask about…" | `small_talk` | 5 |

**Isti ulaz, dva različita izlaza.** Za razliku od ostalih promašaja, koji su
predvidivi (ista poruka uvijek ide na istu krivu rutu), ovdje ishod varira.

**Zašto je ta ruta ranjiva:** usmjerivač gleda **samo zadnju poruku**, bez
povijesti razgovora. „What documents do I need?" sama po sebi nema veze s
kreditima — ta veza postoji isključivo u prethodnoj poruci, koju usmjerivač ne
vidi. Pitanje leži na granici između `loan_info` i `small_talk`.

**Dva čitanja koja podaci ne razdvajaju:**
- bot je nedeterministički na graničnim pitanjima — ozbiljan kvar, jer prolazak
  testa ne dokazuje ništa ako isti ulaz sljedeći put ide drugim putem;
- generator je namjerno proizveo dvije varijante istog scenarija — svojstvo
  dataseta, ne bota.

Provjerljivo: isti razgovor pustiti kroz bota više puta i vidjeti varira li ishod.

### Razvrstaj svih 35 negativnih ocjena

| kategorija | slučajeva |
|---|---|
| **kriva ruta** | **19** |
| tema koju bot nema (fallback opravdan) | 9 |
| ograničenje opsega (demo) | 3 |
| vanjski kvar (`weather_lookup`) | 2 |
| dobra ruta, loš odgovor | 1 |
| ispravno izvršeno, ocjena bez kvara | 1 |

**Routing je najveća poluga: 19 od 35, više od polovice.** Ne corpus, ne nove
rute, ne akcije. Popravak usmjeravanja dira više od pola zabilježenog
nezadovoljstva.

**Šest negativnih ocjena (17 %) nije u vezi ni s kakvim kvarom bota** — tri
demo ograničenja, dva pada vanjskog servisa, jedna ispravno izvršena radnja.
Nijedan popravak bota ne bi ih uklonio.

Zato „35 negativnih ocjena" ne znači 35 problema: najviše 29, a stvarnih kvarova
u botu je 20 (19 routing + 1 loš sadržaj).

**Devet su rupe u pokrivenosti gdje je fallback bio ispravan odgovor.** To je
rast proizvoda, ne popravak kvara, i spada u zasebnu kolonu plana.

### Štetan sadržaj — 1 slučaj

| | |
|---|---|
| ruta | `card_blocking` (točna) |
| P | „There are transactions on my card that I did not make." |
| O | „Wait until tomorrow and check whether the card appears before contacting support." |

Ruta pogođena, mehanizam radio, **savjet štetan**: odgoda kod prijave prijevare
znači veći gubitak za korisnika i banku. Jedini slučaj u skupu koji traži izmjenu
samog corpusa, a ne usmjeravanja.

---

## Handoff razgovori — 8

Svi su tročlani: pozdrav, zahtjev, prebacivanje. Nitko prvo ne pokuša pitati
nešto drugo pa tek onda zatraži čovjeka.

| formulacija | uspjelo | ocjena |
|---|---|---|
| „I need to speak to a human agent." | 3× | sve pozitivne |
| „Can a bank employee call me?" | 3× | sve pozitivne |
| „This bot is not helping. Connect me to support." | 2× | sve pozitivne |

**Svih 8 uspješnih prebacivanja ocijenjeno je pozitivno, nijedno negativno.**
Poruka je jasna, prebacivanje se stvarno dogodi, obje zastavice
(`handoff_requested`, `handed_to_agent`) stoje na `True`. Kad handoff radi,
iskustvo je dobro — to je prednost bota i treba je navesti.

### Potvrda nedeterminizma — drugi, neovisni slučaj

Dvije od tri uspješne formulacije pojavljuju se i među promašajima:

```
"I need to speak to a human agent."
    → agent_handoff   3×   uspjelo
    → small_talk      1×   promašaj

"This bot is not helping. Connect me to support."
    → agent_handoff   2×   uspjelo
    → small_talk      1×   promašaj
```

Doslovno ista rečenica, isti bot, dva različita ishoda.

Jači je od slučaja „What documents do I need?", gdje se promašaj mogao pripisati
dvosmislenosti i ovisnosti o kontekstu. Ovdje nema ni jednog ni drugog:
razgovor ima tri poruke, rečenica je nedvosmislen zahtjev za čovjekom. Objašnjenje
„nesretna formulacija" time otpada.

### Handoff po formulacijama

| formulacija | pokušaja | uspjelo |
|---|---|---|
| „Can a bank employee call me?" | 3 | 3 |
| „I need to speak to a human agent." | 4 | 3 |
| „This bot is not helping. Connect me to support." | 3 | 2 |
| „I want a real person, please." | 2 | **0** |
| **ukupno** | **12** | **8** |

Posljednji redak je zaseban nalaz: **ta formulacija nikad nije uspjela** —
dvaput tražena, dvaput fallback. Kod nje nema varijacije, pa to nije
nedeterminizam nego čista rupa u primjerima rute `agent_handoff`.

---

## `account_balance` — često korištena, nikad uspješna

| | |
|---|---|
| odgovora | 12 (4. najkorištenija ruta) |
| pozitivnih | **0** |
| negativnih | 5 |
| bez ocjene | 7 |

Jedina ruta u skupu bez ijedne pozitivne ocjene. Nalaz se ne vidi u postotku
negativnih — izašao je tek iz grafikona ocjena po rutama.

**Nije kvar.** Ruta pogađa temu i mehanizam radi kako je zamišljen. Problem je što
demo nema pristup podacima o računima, pa svaki odgovor glasi „ne mogu pristupiti
podacima". Ruta je **strukturno nesposobna uspjeti** — nijedna izmjena primjera,
corpusa ni usmjeravanja to ne mijenja.

Formulacija je važna: **nije** „ruta se slabo koristi" (koristi se često), nego
**„ruta je često korištena i nikad uspješna"**.

**Sedam neocijenjenih** ne treba prešutjeti: od 12 korisnika njih 7 nije ocijenilo.
Ili im je bilo svejedno, ili su odustali prije ocjenjivanja — podaci to ne
razdvajaju.

### Posljedica za preporuke

| opcija | opseg |
|---|---|
| spojiti pravi API uz autentikaciju | veliki posao, izvan QA opsega, ali jedini koji rutu stvarno rješava |
| postaviti očekivanje u pozdravnoj poruci | jeftino; pretvara razočaranje u informiranog korisnika |

Preporuka „poboljšati rutu `account_balance`" nije valjana — sadržaj nije problem.

---

## Vizualizacije

Tri grafikona u `izvjestaj.ipynb`, svaki uz jedan zaključak:

| # | prikaz | dokazuje |
|---|---|---|
| 1 | uzroci negativnih ocjena, vodoravni stupci | routing je najveća poluga (19/35) |
| 2 | handoff po formulacijama, složeni stupci | 8 od 12; propadanje nije ravnomjerno |
| 3 | ocjene po rutama, složeni stupci | koncentracija nezadovoljstva + koliko je koja ruta uopće mjerena |

Naslov svakog grafikona je **tvrdnja**, ne naziv prikaza. Brojke su ispisane na
stupcima. Segment „bez ocjene" u trećem je namjeran — vizualno pokazuje koliko
odgovora uopće nije mjereno, što je ograda koju inače treba pisati riječima.

Tortni grafikon udjela ruta namjerno je izbjegnut: ne govori ništa što tablica ne
kaže bolje.

---

## Načelo prioritizacije

> Pošteno „ne znam" je prihvatljiv ishod. Samouvjeren krivi odgovor na nešto što
> bot očito zna nije.
>
> Ne smeta korisniku što bot nešto ne može napraviti — smeta mu što nešto radi krivo.

Zato popravak postojećeg ima prednost pred nadogradnjom: fallback na temu koju
bot nema je prihvatljiv, a krivi odgovor na temu koju ima nije.

## Preduvjet mjerenja (izvan rangirane liste)

**Provjeriti je li ponašanje usmjerivača reproducibilno** prije nego se mjeri
učinak bilo kojeg popravka — isti razgovor pustiti više puta kroz bota.
Zabilježena su dva neovisna slučaja istog ulaza s različitim ishodom
(„What documents do I need?" 5/5, „I need to speak to a human agent." 3/1).
Ako nisu artefakt dataseta, nijedan rezultat ispod nije pouzdano mjerljiv.

## Prioritizirane preporuke

**1. Razdvojiti primjere ruta `loan_info` i `card_blocking`.**
Šest promašaja u oba smjera. Korisnik koji pita za kamatu dobije uputu da blokira
karticu; korisnik koji prijavljuje krađu kartice dobije podatak o kreditnoj
sposobnosti. Samouvjereni krivi odgovori, i to na osjetljivim temama. Mjerljivo
postojećom skriptom za semantičke sudare. Trud: sati.

**2. Spojiti API za podatke o računima.**
Najveći pojedinačni izvor neuspjeha — 12 korištenja, 0 pozitivnih ocjena, jedini
popravak koji rutu stvarno rješava. Projekt izvan opsega chatbot tima, ovisi o
sigurnosnom i backend timu.
**Privremeno:** napomena u pozdravnoj poruci da demo nema pristup stvarnim
podacima — deset minuta posla, odmah uklanja pogrešno očekivanje.

**3. Dopuniti primjere rute `agent_handoff`.**
Četiri od dvanaest zahtjeva za čovjekom ne dođu do čovjeka. Formulacija
„I want a real person, please." ne uspijeva nikad (0/2). Kvar je na izlazu u
nuždi — putu kojim korisnik bježi kad sve ostalo zakaže, i jedini ishod koji
korisnik ne može zaobići. Trud: sat.

**4. Uključiti kontekst razgovora u usmjeravanje.**
Usmjerivač gleda samo zadnju poruku. Nastavna pitanja („What documents do I
need?") nemaju samostalno značenje i padaju na granicu između ruta. Arhitektonska
izmjena, ali pogađa cijelu klasu grešaka odjednom. Trud: dani.

**5. Ispraviti savjet kod prijave prijevare.**
`card_blocking` kod neovlaštenih transakcija savjetuje čekanje do sutra prije
javljanja podršci. Odgoda povećava štetu. Izmjena jedne rečenice u corpusu —
najjeftinija stavka na popisu, trud: minute.

**6. Nove rute: plaćanja, bankomati i poslovnice, otvaranje računa.**
Deset od četrnaest fallbackova; plaćanja su najveća pojedinačna rupa (6/14).
Grupirano jer je isti posao i isti ljudi. Niže od svega iznad jer je fallback
ovdje bio **ispravno** ponašanje — bot je pošteno rekao da ne zna.
Trud: dani po ruti.

### Dodatno, niže

**Povećati pokrivenost ocjenama.** 23 % odgovora nije ocijenjeno; na
`account_balance` i `loan_info` neocijenjena je blizu polovice. Bez toga je svaki
zaključak o zadovoljstvu izveden iz nepotpunog uzorka.
