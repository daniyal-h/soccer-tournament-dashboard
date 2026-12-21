# Database

Seed generation tools and static tournament data for MatchTrack.

The database folder is responsible for creating and storing historical tournament snapshots. Runtime data refreshes are handled by the backend through admin refresh endpoints.

---

## Structure

```txt
database/
  constants/
    tournaments.py      supported tournaments with local DB ids, API-Football ids, and seasons

  scripts/
    generators/         one-time scripts that generate SQL seed files from API-Football

    seeds/
      generated/        temporary generated SQL artifacts (gitignored)

      static/           committed tournament snapshots
        global/         shared seed data (tournaments.sql)
        <tournament>/   one folder per tournament, e.g. world-cup-2026/, euro-2024/

      seed-all.ps1      seeds all static SQL files into a target database

  utils/
    football_api_client.py       HTTP client for API-Football requests

  .env                  local environment variables (never committed)
  .env.example          template for required environment variables
```

---

## Environmental Variables

Used for generating static data.

```env
API_FOOTBALL_API_KEY=your_api_key_here
DATABASE_URL=postgresql://app_user:app_password@db:5432/app_db
```

---

## Generators

Generators fetch tournament data from API-Football and output SQL files to:

```txt
scripts/seeds/generated/
```

Generated files are gitignored because they are derived artifacts rather than source-of-truth data.

Run locally from the repository root (generators cover every tournament in `database/constants/tournaments.py`):

```bash
python database/scripts/generators/generate_teams_seed.py
python database/scripts/generators/generate_standings_seed.py
...
```

Generators and their output files:

| Generator                              | Output                                  | Static seed name                              |
| -------------------------------------- | --------------------------------------- | --------------------------------------------- |
| `generate_teams_seed.py`               | `teams.sql`                             | `01-teams.sql`                                |
| `generate_standings_seed.py`           | `tournament_teams.sql`, `standings.sql` | `02-tournament-teams.sql`, `03-standings.sql` |
| `generate_matches_seed.py`             | `matches.sql`                           | `04-matches.sql`                              |
| `generate_players_seed.py`             | `players.sql`, `team_players.sql`       | `05-players.sql`, `06-team-players.sql`       |
| `generate_match_events_seed.py`        | `match_events.sql`                      | `07-match-events.sql`                         |
| `generate_team_rankings_seed.py`       | `tournament_team_ranks.sql`             | `08-tournament-team-ranks.sql`                |
| `generate_player_leaderboards_seed.py` | `player_leaderboards.sql`               | `09-player-leaderboards.sql`                  |

After verifying generated output locally, promote stable snapshots into `scripts/seeds/static/<tournament>/` using the numbered file names above. `seed-all.ps1` lists every seed file explicitly and applies them in this numbered order (`global/tournaments.sql` first, then each step for every tournament), so referenced rows exist before the rows that depend on them. New seed files must be added to that list.

---

## Seeding Databases

### Local Docker Database

Seed all committed static data:

```powershell
.\database\scripts\seeds\seed-all.ps1
```

### Remote PostgreSQL / Neon

Install PostgreSQL client tools (`psql`) and set `DATABASE_URL` in `database/.env`.

The same script automatically switches to direct PostgreSQL mode when the connection string is not a local Docker Compose database.
