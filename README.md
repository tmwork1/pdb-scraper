# pdb-scraper

[バトルデータベース チャンピオンズ](https://champs.pokedb.tokyo/) からポケモンごとの使用率データと、上位入賞チームの個体情報を取得し、
1シーズン×1ルールにつき1つのJSONファイルに保存するスクリプト群。

## 役割と配置

| 役割 | スクリプト | データ | 詳細 |
|---|---|---|---|
| pokemon(ポケモン単位の使用率) | `pokemon/scrape.py` | `data/pokemon/season*_{single,double}.json` | 下の「使い方」「出力」 |
| player(プレイヤー単位の上位入賞チーム。構築記事パイプライン) | `player/*.py` | `data/player/` | 下の「構築記事パイプライン」、`.claude/skills/player/SKILL.md`、`data/player/README.md` |

コマンドはいずれも pdb-scraper ルートを cwd として実行する。

## 使い方

```
uv run pokemon/scrape.py                      # サイトにある全シーズン × シングル・ダブル
uv run pokemon/scrape.py --season 1 3-5       # シーズン1,3,4,5
uv run pokemon/scrape.py --season 9 --rule 0  # シーズン9のシングルのみ
uv run pokemon/scrape.py --season 9 --force   # 保存済みでも取り直して上書き
```

| オプション | 内容 |
|---|---|
| `--season N ...` | シーズン番号。`3-5` のような範囲も可。省略時は全シーズン |
| `--rule 0 1` | 0=シングル、1=ダブル。省略時は両方 |
| `--out DIR` | 出力先 (既定 `data/pokemon/`) |
| `--force` | 保存済みのファイルも取り直す (既定はスキップ) |
| `--interval SEC` | リクエスト間隔 (既定 1.0秒) |

一覧ページに載っている全ポケモンの個別ページを1件ずつ取得するので、1シーズン×1ルールで数分かかる。

## 出力(使用率データ)

`data/pokemon/season01_single.json` (ダブルは `_double`)

```json
{
  "season": 1, "season_name": "M-1",
  "rule": 0, "rule_name": "single",
  "updated_at": "2026-05-13T01:16",
  "fetched_at": "2026-12-05T12:00:00",
  "pokemon": [
    {
      "rank": 1, "id": "0445-00", "name": "ガブリアス",
      "moves":     {"じしん": 99.0, "げきりん": 59.9},
      "abilities": {"さめはだ": 99.1, "すながくれ": 0.9},
      "natures":   {"ようき": 68.6, "いじっぱり": 17.0},
      "items":     {"きあいのタスキ": 38.8, "こだわりスカーフ": 31.9},
      "stat_points": {"H2-A32-S32": 55.5, "A32-B2-S32": 7.7},
      "teammates": {"アシレーヌ": "0730-00", "アーマーガア": "0823-00"}
    }
  ]
}
```

- 割合はサイト表示どおりの % の数値。技・特性・性格・持ち物・能力ポイントは `名前: 割合` の辞書で、キーの並びはサイトの順位順。
- `stat_points` はサイトの能力ポイント「個別」表示。キーは振ったステータスを HABCDS 順に `-` でつないだもの (0 は省略、全部 0 なら `"無振り"`)。サイト上で同じ配分が複数行ある場合は割合を合計する。
- `teammates` は `名前: 図鑑ID` の辞書で、キーの並びはサイトの順位順。
- `updated_at` はサイトの一覧ページにある更新日時。

## 構築記事パイプライン(上位入賞チーム)

公式ランキングの上位入賞チームについて、構築記事から個体情報(技・努力値・性格・特性)を抽出し、
poke-guide に投入するための `data/player/season{NN}_{rule}.json`(シーズン×ルール別。現状はシングルのみ)を作る。poke-guide から移設したもの
(移設前の経緯は poke-guide の git log の `scripts/ranker`、`docs/ranker` を参照)。

### 配置

```
player/                     # スクリプト(*.py)、name-aliases.json、champions-vocab.json、EXTRACTION_SPEC.md
data/player/ranking/        # 公式ランキング s*_single_ranked_teams.json
data/player/pokedb_html/    # 構築記事検索HTML
data/player/season01_single.json …  # 投入用データ(シーズン×ルール別。build_ranked_teams.py の出力)
data/player/derived/        # articles-index.json, extraction-report.json
```

cwd は pdb-scraper ルート。`build_ranked_teams.py` は兄弟リポジトリ `../poke-guide`(master-data と `vendor/jpoke`)を読む。

### 主要コマンド

```
uv run python player/fetch_pokedb.py [--rule single] [--seasons auto|1,2,3]   # ランキングJSON・記事検索HTML・索引を最新化
uv run python player/download_articles.py data/player/derived/articles-index.json $CACHE
uv run python player/build_pokesol.py $CACHE $CACHE/pokesol.json
uv run python player/html2text.py $CACHE $CACHE/text
uv run python player/make_tasks.py $CACHE data/player $CACHE/tasks --target-per-batch 20
uv run python player/build_ranked_teams.py --cache $CACHE [--data data/player] [--poke-guide ../poke-guide]   # LLM抽出(Haiku並列)の後に統合・検算
```

`$CACHE` はリポジトリ外の記事HTMLキャッシュ用ディレクトリ。全手順(LLM抽出の委任を含む)は `.claude/skills/player/SKILL.md`(`/player`)、
データの意味・検算・既知の罠は [`data/player/README.md`](data/player/README.md) を参照。
DB投入は poke-guide 側。`data/player/season*.json` を更新したら commit して main へ push すれば、poke-guide の GitHub Actions が毎日
`https://raw.githubusercontent.com/tmwork1/pdb-scraper/main/data/player/season01_single.json` から連番で(`season02_single.json`、…)ファイルが無くなるまで取得し、
全ファイルをまとめた内容(sha256)が前回投入時から変わっていれば本番DBへ全件 seed + サジェスト再集計する(push はユーザーの判断)。
ローカルDBへは poke-guide で `npm run ranker:seed -- ../pdb-scraper/data/player`、本番へ即時反映したいときは `npm run ranker:seed:prod` か、ワークフロー sync-ranked-teams の手動実行。
