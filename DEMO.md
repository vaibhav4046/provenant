# DEMO: the sanctions check in 2 minutes

If you cannot run it live, play [the recording](docs/media/screening_demo.mp4) (19 s).

Before the demo, start the tool once so that the lists download:

```bash
docker compose -f deploy/screening/compose.yml up --build -d
```

## 1. A spelling that a spreadsheet misses (0:00 to 0:40)

Open <http://127.0.0.1:8350>. Type `Muhamad Zaidan`, year of birth `1948`, and press **Check name**.

Say: "The US list writes this person as Muhammad Zaydan. An exact search finds nothing." Point at the score,
the reasons and the list entry.

## 2. A person decides (0:40 to 1:00)

Choose a decision, give your name and a reason, and save. Say: "The record is added. It is never edited."

## 3. A renamed ship (1:00 to 1:30)

Run this. The UK list calls this ship `KOROLEV PROSPECT`. The US list calls it `GALAXY`.

```bash
docker compose -f deploy/screening/compose.yml exec screen python -m provenant.sanctions screen "KOROLEV PROSPECT" --number 9826902
```

Say: "Names change. The ship number does not."

## 4. Honest numbers (1:30 to 2:00)

Show the table in `README.md`. Say: "At the same false alarm budget it finds more than plain fuzzy matching.
A review broke my first version, and I show what changed. Vector search did not help, so I did not use it."

Stop: `docker compose -f deploy/screening/compose.yml down`.
