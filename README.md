# camp-limitless

Análise do **metagame do Pokémon TCG** usando a API pública do
[Limitless TCG](https://docs.limitlesstcg.com/developer.html).

O projeto coleta torneios recentes, decks e cartas dos decklists e entrega as
análises em duas frentes: o notebook `notebooks/meta_analysis.ipynb` e um
dashboard Streamlit (`app.py`). Entre as perguntas respondidas:

1. Top cartas mais jogadas no meta
2. Cartas mais usadas por arquétipo (ex: Charizard ex, Dragapult ex)
3. Distribuição Pokémon / Treinador / Energia
4. Performance dos arquétipos (classificação média + winrate)
5. Matriz de matchup (winrate head-to-head deck-vs-deck)
6. Cartas raras / tech choices

> **Não requer chave de API.** A coleta usa apenas os endpoints públicos do
> Limitless (`/tournaments`, `/standings`, `/pairings`).

## Pré-requisitos

- Python **3.13+**
- PowerShell (Windows) — os comandos abaixo assumem PowerShell

## Setup

```powershell
# 1. Criar e ativar venv
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instalar (dev = pytest/black/flake8/responses; app = streamlit)
pip install -e ".[dev,app]"

# 3. Rodar testes (coverage gate: 80%)
pytest

# 4. Lint e format
black limitless dashboard tests app.py
flake8 limitless dashboard tests app.py
```

O `.env` é **opcional** — só é necessário se quiser sobrescrever algum default
(`LIMITLESS_BASE_URL`, `LIMITLESS_CACHE_DIR`, `LIMITLESS_DEFAULT_GAME`). Veja
`.env.example`.

## Dashboard (Streamlit)

```powershell
streamlit run app.py
```

Quatro abas: **visão geral** (participação dos arquétipos + split por
categoria), **top cartas & techs**, **explorar arquétipo** (cartas,
performance e combos) e **performance & matchups** (scatter, boxplot e
heatmap de matchup). A barra lateral tem o botão **Atualizar dados**, que
re-coleta da API para o mesmo cache do notebook (`notebooks/cache/`); as
análises ficam cacheadas entre interações e são invalidadas no refresh.

## Notebook

```powershell
jupyter notebook notebooks/meta_analysis.ipynb
```

Nove seções: setup, filtros e coleta, top cartas, participação dos
arquétipos, distribuição por categoria, drill-down por arquétipo (com
combos), performance (média, quartis e matriz de matchup), cartas
raras/techs e apêndice de qualidade dos dados.

A coleta tem **retomada automática**: se a API falhar no meio (ex: rate
limit `429`), o progresso fica no cache por torneio e a célula re-tenta
sozinha até completar; os Parquets finais só são gravados quando a coleta
termina completa.

## Estrutura

```
app.py            # Entry point do dashboard Streamlit
dashboard/        # Frontend: data (I/O), compute (cache), sections (tabs)
limitless/        # Biblioteca (HTTP, cache, coleta, análise)
notebooks/        # Notebook de análise + parquet em notebooks/cache/
tests/            # Testes unitários (pytest)
cache/            # Cache de respostas da API (gitignored)
```

A arquitetura do pipeline (HTTP → cache → DataFrames tidy → análise) está
documentada em [CLAUDE.md](CLAUDE.md).

## Uso programático

```python
from datetime import date, timedelta
from limitless import LimitlessClient, load_settings
from limitless.collector import CollectFilters, collect_recent

settings = load_settings()
client = LimitlessClient(settings.base_url, min_interval=0.5)

filters = CollectFilters(
    min_date=date.today() - timedelta(days=30),
    min_players=64,
    max_tournaments=20,
    # formats=("STANDARD",) é o default — use formats=() para não filtrar
)
data = collect_recent(client, filters, cache_dir=settings.cache_dir)
# 4 DataFrames tidy: tournaments_df, standings_df, cards_df, matches_df
print(data.tournaments_df.head())
print(data.cards_df.head())
```
