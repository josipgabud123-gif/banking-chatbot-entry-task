# Predaja — praktični zadatak

## Što je gdje

| zadatak | implementacija | obrazloženje |
|---|---|---|
| 1 — proširenje bankarskih tema | `bot/routes.yaml`, `bot/corpus/` | `bot/ZADATAK1.md` |
| 2 — nagradna igra „Najbrži prst" | `bot/routes.yaml`, `bot/actions/prize_draw.py` | `bot/ZADATAK2.md` |
| 3 — analiza povijesti razgovora | — | `analysis/izvjestaj.ipynb` |

### Testovi Zadatka 2

```
docker compose exec api .venv/bin/python bot/tests/test_prize_draw.py
```

Jedanaest scenarija, 65 provjera. Pokriva svih osam traženih provjera iz zadatka
plus dvije utrke s paralelnim prijavama. Test sam čisti Redis prije svakog
scenarija, pa se može pokretati više puta zaredom.

### Bilježnica Zadatka 3

`analysis/izvjestaj.ipynb` sadrži spremljene izlaze i može se čitati bez
pokretanja. Za ponovno izvršavanje potreban je venv:

```
python -m venv analysis\.venv
.\analysis\.venv\Scripts\python.exe -m pip install pandas matplotlib openpyxl jupyterlab ipykernel
```

Analiza ne traži pokrenutu aplikaciju — radi nad izvozom
`analysis/export_baseline_100.xlsx`.

---

## Promjena izvan direktorija `bot/`

Zadatak traži da implementacija ostane unutar `bot/`. Jedna izmjena je izvan tog
direktorija:

**`Dockerfile`** — `python:3.12-slim` → `python:3.13-slim`

`pyproject.toml` sadrži `requires-python = ">=3.13"`, a `.python-version` sadrži
`3.13`. S Pythonom 3.12 `uv sync` ne prolazi i image se ne gradi, pa se projekt
bez te izmjene ne može pokrenuti.

Osim toga, materijali Zadatka 3 nalaze se u `analysis/`, kako zadatak izričito
traži.

Nema drugih izmjena izvan `bot/`.

---

## Napomena o podacima za Zadatak 3

Baza `data/app.db` danas sadrži 123 razgovora. Analiza obuhvaća **100 sintetičkih
razgovora** iz razdoblja 1.4.–24.5.2026.

Preostala 23 razgovora (7., 9. i 11.12.2026.) nastala su tijekom vlastitog
testiranja pri radu na Zadacima 1 i 2 i isključena su iz analize. Korišteni izvoz
`analysis/export_baseline_100.xlsx` snimljen je prije početka rada, pa ih ne
sadrži.

Obrazloženje isključenja nalazi se u poglavlju 1 bilježnice.
