# FIFA World Cup 2026 — Prediction Game (Odoo 19)

A fun engagement module: app users predict World Cup match scores, earn points,
and compete on a live scoreboard.

> **Status:** backend skeleton. The player-facing website/portal UI is the next step.

## Scoring

| Outcome | Points |
|---|---|
| Exact score | 3 |
| Right winner **and** goal difference | 2 |
| Right winner only | 1 |
| Wrong winner | 0 |

## Rules built in

- Matches are visible to players within **72 hours** before kick-off (`is_upcoming_72h`).
- A prediction can be edited until **12 hours** before kick-off, then it **locks** (`is_locked`).
- One prediction per player per match; nicknames are unique.

## Models

| Model | Purpose |
|---|---|
| `worldcup.match` | A fixture: two `res.country` teams, kick-off, result, status. |
| `worldcup.player` | A user + unique nickname; computed total points and rank. |
| `worldcup.prediction` | A player's guessed score; computes points and the lock state. |

## Install / update (Docker)

```bash
# from E:\Bunker
docker exec odoo odoo -d learn -i fifa_world_cup_2026 --stop-after-init   # install
docker exec odoo odoo -d learn -u fifa_world_cup_2026 --stop-after-init   # update after edits
docker compose restart odoo
```

Then open http://localhost:8069 → app **World Cup 2026**.

## Demo data

Installing with demo data creates 4 players, 5 matches (finished / open / locked /
out-of-window) and predictions, so the scoreboard is populated immediately
(ElProfe 6, Pelao 4, GoalMachine 2, Checho 2).
