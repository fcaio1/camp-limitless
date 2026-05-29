# camp-limitless

Análise do **metagame do Pokémon TCG** usando a API pública do
[Limitless TCG](https://docs.limitlesstcg.com/developer.html).

O projeto coleta torneios recentes, decks usados e cartas dos decklists,
e responde quatro perguntas no notebook `notebooks/meta_analysis.ipynb`:

1. Top cartas mais jogadas no meta
2. Cartas mais usadas por arquétipo (ex: Charizard ex, Dragapult ex)
3. Distribuição Pokémon / Treinador / Energia
4. Cartas raras / tech choices

## Pré-requisitos

- Python **3.13+**
- PowerShell (Windows) — os comandos abaixo assumem PowerShell

## Setup

```powershell
# 1. Criar e ativar venv
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instalar (inclui dev deps: pytest, black, flake8, responses)
pip install -e ".[dev]"

# 3. (Opcional) Configurar credenciais
Copy-Item .env.example .env
# A variável é LIMITLESS_API_KEY. A key é OPCIONAL: sem ela,
# /tournaments e /standings continuam funcionando, só com rate limits
# mais restritos (e client.game_decks() fica indisponível). Para gerar
# uma key: https://play.limitlesstcg.com/account/settings/api

# 4. Rodar testes (coverage gate: 80%)
pytest

# 5. Lint e format
black limitless tests
flake8 limitless tests

# 6. Abrir o notebook
jupyter notebook notebooks/meta_analysis.ipynb
```

## Estrutura

```
limitless/        # Módulo Python (HTTP, cache, coleta, análise)
notebooks/        # Jupyter notebook com gráficos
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
client = LimitlessClient(settings.api_key, settings.base_url)

filters = CollectFilters(
    min_date=date.today() - timedelta(days=30),
    min_players=64,
    max_tournaments=20,
    # formats=("STANDARD",) é o default — use formats=() para não filtrar
)
data = collect_recent(client, filters, cache_dir=settings.cache_dir)
print(data.tournaments_df.head())
print(data.cards_df.head())
```
