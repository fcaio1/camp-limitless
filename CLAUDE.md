# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Pokémon TCG metagame analysis using the public [Limitless TCG API](https://docs.limitlesstcg.com/developer.html). Two deliverables: [notebooks/meta_analysis.ipynb](notebooks/meta_analysis.ipynb) (eleven sections: top cards, deck share + share by tournament size, Pokémon/Trainer/Energy split, archetype drill-down + combos, performance + matchup matrix + winrate by Swiss phase + mirror rate, field behavior (drops/ties/pilot experience), weekly meta diversity, rare/tech choices, data quality) and a Streamlit dashboard ([app.py](app.py) + [dashboard/](dashboard/)). The [limitless/](limitless/) package is the reusable library behind both.

Python 3.13+ required. The user works in PowerShell on Windows — prefer PowerShell syntax (`.\.venv\Scripts\Activate.ps1`, not `source .venv/bin/activate`).

## Common commands

```powershell
# IMPORTANTE: use o python do venv, nao o global - dev deps (pytest, black,
# flake8, responses) so estao instaladas la.
.venv/Scripts/python.exe -m pytest

# Install (editable + dev deps; add the app extra for Streamlit)
pip install -e ".[dev,app]"

# Run full test suite (coverage gate is 80% — pyproject fails the run below that)
pytest

# Run a single test file / single test
pytest tests/test_collector.py
pytest tests/test_collector.py::test_collect_recent_filters_by_min_players

# Skip the coverage gate (useful while iterating on one test)
pytest tests/test_client.py --no-cov

# Format & lint (Black line length is 88, target py313)
black limitless dashboard tests app.py
flake8 limitless dashboard tests app.py

# Open the analysis notebook
jupyter notebook notebooks/meta_analysis.ipynb

# Run the Streamlit dashboard (needs the [app] extra)
streamlit run app.py

# Sanity-check rapido com dados reais (sem re-coletar via HTTP):
.venv/Scripts/python.exe -c "import pandas as pd; print(pd.read_parquet('notebooks/cache/standings.parquet').head())"
```

The project uses **only public Limitless endpoints** (`/tournaments`, `/standings`, `/pairings`) and requires **no API key** — there is no `LIMITLESS_API_KEY` handling anywhere. `.env` is optional and only overrides `LIMITLESS_BASE_URL` / `LIMITLESS_CACHE_DIR` / `LIMITLESS_DEFAULT_GAME` (see [.env.example](.env.example)).

## Architecture

Data flows in one direction: **HTTP → cache → tidy DataFrames → pure analysis functions → notebook/dashboard plots**. Each module has one job and the boundaries matter.

### Pipeline layers

1. **[limitless/client.py](limitless/client.py) — `LimitlessClient`**: thin requests wrapper around the Limitless REST endpoints. Owns retry logic (`RETRY_STATUSES = {429, 500, 502, 503, 504}`), honors `Retry-After`, falls back to exponential backoff capped at `MAX_BACKOFF=60s`. `min_interval` enables proactive throttling between requests. Anything related to HTTP behavior (retry, throttle) belongs here — not in the collector.

2. **[limitless/cache.py](limitless/cache.py) — `JsonCache` + `write_dataframe`/`read_dataframe`**: two-tier disk cache. JSON envelopes (`{value, saved_at, ttl_seconds}`) keyed by SHA1 of the cache key; Parquet files for final DataFrames. `ttl_seconds=None` means "never expires" — used for immutable data (completed-tournament standings). Cache files live under `cache/` (gitignored).

3. **[limitless/collector.py](limitless/collector.py) — `collect_recent()`**: orchestrator. Pages `/tournaments`, applies `CollectFilters` (date, min players, format), fetches each tournament's standings and pairings, then flattens into four tidy DataFrames:
   - `tournaments_df` — one row per tournament
   - `standings_df` — one row per (tournament, player)
   - `cards_df` — **one row per (tournament, player, card)** — this is the canonical fact table that every card analysis builds on
   - `matches_df` — one row per match (from `/pairings`); feeds the matchup analyses

   **Gotcha**: `placing=0` em `standings_df` é o sentinela de `_safe_int` para dados inválidos/ausentes (placings reais começam em 1). Filtre `placing > 0` em qualquer análise de performance.

   **Gotcha (drops)**: `standings_df` também tem `drop` — `0` = jogador foi até o fim (campo `null` da API), `>0` = rodada em que se retirou. Mesmo idioma de sentinela do `placing`. ~metade do campo droppa, e dropados têm placing ~3x pior, então **toda métrica de performance exclui `drop > 0`** (veja invariante em `analysis.py` abaixo).

   Caching strategy here is deliberate: tournament-list pages get a 10-minute TTL (`TOURNAMENTS_LIST_TTL`) since new tournaments appear over time; individual standings are cached forever (completed tournaments don't change). When a single format is requested, it's pushed server-side as a query param to reduce traffic.

   **Resume on API failure**: se a API falhar no loop por torneio (`requests.RequestException` — ex: `429` após esgotar os retries do client), `collect_recent` **não levanta**: loga e retorna `CollectedData.complete=False` (default `True`). O progresso fica no cache JSON por torneio — os Parquets finais **só são gravados quando a coleta termina completa** (parcial não regrava, evitando reescrever os 4 arquivos a cada passe de retomada). Como a coleta reconstrói tudo do cache, re-rodar retoma de onde parou. O fetch (falível) fica separado da acumulação (pura), então o torneio que falhou fica inteiro de fora do parcial. A célula de coleta do notebook usa isso pra retomar em loop até `complete`.

4. **[limitless/analysis.py](limitless/analysis.py)**: pure functions over `cards_df`. **Critical invariant**: a "deck" is identified by `tournament_id + player`, not by `player` or `deck_name` alone. The internal `_with_deck_uid()` helper enforces this — collapsing on `player` would inflate `avg_copies` past 4 because the same player appears in multiple tournaments. If you add new aggregations, use the same deck-uid pattern. Plot helpers (`plot_*`) lazy-import matplotlib so importing the analysis module stays cheap, and they take **precomputed result frames** (e.g. `plot_deck_performance(deck_performance(...))`, `plot_matchup_heatmap(matchup_matrix(...))`) so table and chart share one computation — keep that pattern for new plots.

   **Choosing the input DataFrame**: análises de **cartas** (`top_cards`, `cards_by_archetype`, `rare_cards`, `category_distribution`, `deck_share`) recebem `cards_df` e usam `_with_deck_uid()` para deduplicar. Análises de **performance/campo do deck** (`avg_placement`, `winrate`, `deck_performance`, `drop_rate`, `tie_rate`, `performance_by_experience`, `grinder_performance_by_deck`, `deck_share_by_size`) recebem `standings_df` direto — cada linha já é 1 deck, sem precisar deduplicar. Análises de **partida** (`matchup_table`, `winrate_by_phase`, `mirror_rate`) recebem `matches_df` e filtram `_NON_ARCHETYPE`; `winrate_by_phase` reusa o helper `_decided_long` (expansão forward/backward das partidas decididas, compartilhado com `matchup_table`). `meta_diversity_by_week` é a única função que recebe `tournaments_df` — é a fonte da data do torneio (merge `tournament_id == id`).

   **Placing absoluto vs normalizado**: `placing` é a posição absoluta no torneio (1 até N). Torneios variam de 50 a 377+ jogadores, então comparações entre arquétipos pedem normalização: `placing / tamanho_torneio * 100`. Veja `avg_placing_pct` em `avg_placement()`.

   **Exclusão de drops (invariante)**: `avg_placement`, `winrate`, `placement_distribution`, `card_performance_by_archetype`, `tie_rate`, as médias de `performance_by_experience`/`grinder_performance_by_deck` e `plot_placement_distribution` filtram `drop == 0` — quem se retirou não reflete a força do deck. A ordem importa: o `tournament_size` do `avg_placing_pct` é calculado **antes** de remover os drops (denominador = campo completo, `placing > 0`), e os drops saem só da agregação. Mantenha esse padrão em novas métricas de performance. Exceções deliberadas: `drop_rate` (os drops são o objeto), e as contagens de composição (`deck_share_by_size`, o share de grinders, a experiência do piloto) contam dropados — share e experiência medem participação, não resultado.

5. **[limitless/config.py](limitless/config.py) — `load_settings()`**: reads `.env` via `python-dotenv`, returns an immutable `Settings` dataclass. Creates `cache_dir` on load.

6. **[limitless/models.py](limitless/models.py)**: frozen dataclasses for domain types (`Tournament`, `Standing`, `CardEntry`). Currently `CardEntry` is the only one actively used by the collector → analysis path; the others are reserved for typed APIs that aren't wired up yet.

### Dashboard layer

The Streamlit frontend is three thin modules; computation never lives here:

- **[dashboard/data.py](dashboard/data.py)** — I/O boundary: loads the four parquet files from `notebooks/cache/` into a `DashboardData` bundle and re-collects via `collect_recent`. `data_version()` returns a cheap token (name+mtime+size of the parquets) stored on `DashboardData.version`.
- **[dashboard/compute.py](dashboard/compute.py)** — the only bridge between Streamlit and `limitless.analysis`: thin `@st.cache_data` wrappers, one per analysis. DataFrame args use the `_` prefix (Streamlit skips hashing them); the cache key is the `version` token + widget params. **Rule**: sections call `compute.*` for computation, never `analysis.*` directly — `st.tabs` runs all tab bodies on every rerun, so uncached calls recompute everything on each widget interaction. `analysis.plot_*` calls stay direct, fed by the cached frames.
- **[dashboard/sections.py](dashboard/sections.py)** — widgets + rendering per tab, no logic.

The refresh button invalidates everything via `st.cache_data.clear()`. Note: `_load()` in [app.py](app.py) is itself cached with no key, so parquet changes made from outside (e.g. the notebook re-collects) only surface after the refresh button or an app restart — the `version` token keys the compute entries to whatever snapshot `_load` returned, it does not watch the disk.

### Decklist parsing nuance

`parse_decklist()` in [limitless/collector.py](limitless/collector.py) accepts **two shapes** because the API returns either:
- a dict keyed by section (`{"pokemon": [...], "trainer": [...], "energy": [...]}`) — normal Pokémon TCG response, and
- a flat list — categorized as `"Unknown"`.

`DECK_SECTION_TO_CATEGORY` maps section keys (lowercased) to the canonical category strings used everywhere downstream (`"Pokemon"`, `"Trainer"`, `"Energy"`). Keep these strings consistent — analysis functions filter on them.

### Testing patterns

Tests use `MagicMock` for the client (see [tests/test_collector.py](tests/test_collector.py)) and the `responses` library for HTTP-level tests of the client itself (see [tests/test_client.py](tests/test_client.py)). When adding new collector tests, mock at the `LimitlessClient` boundary, not at `requests`.

## Coding standards

User's coding standards live in `C:\Users\fcaio\.claude\rules\Behavior.md` (loaded globally). Highlights that bind in this repo:

- **TDD is mandatory** — write the test first, then implementation. Coverage gate is 80% (enforced by `[tool.coverage.report] fail_under = 80` in [pyproject.toml](pyproject.toml)).
- **PEP8 + Black (88 cols) + type hints + docstrings** on all functions.
- **Try/except at boundaries** (HTTP, file I/O, JSON parse) — see how [limitless/client.py](limitless/client.py) and [limitless/cache.py](limitless/cache.py) handle this. Don't wrap pure logic in try/except.
- **Don't over-abstract** — single-use helpers stay inline. Three uses → extract.
- **Comments explain WHY, not WHAT.** The existing comments in [limitless/collector.py](limitless/collector.py) (e.g. the deck-uid invariant in `analysis.py`) are the model.
- **Commit messages**: `<type>: <summary>` (feat/fix/refactor/test/docs/style/chore), present-tense imperative, body explains why. Co-author trailer uses the model currently running (never pin a version — see `Behavior.md`): `Co-Authored-By: Claude <modelo atual> <noreply@anthropic.com>`.
