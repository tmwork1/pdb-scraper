---
name: player
description: 新シーズンの公式ランキングJSON(data/player/ranking/s{n}_single_ranked_teams.json)が増えたときに、対応する構築記事をダウンロード→機械抽出(pokesol)/LLM抽出(その他)→統合(season{NN}_{rule}.json 生成)までを pdb-scraper で行い、commit → push(ユーザー確認のうえ)で poke-guide の日次同期経由で本番へ反映する(即時/ローカル投入は poke-guide 側のコマンド)。手順の全体像と各生成物の意味は data/player/README.md に詳しい。「新シーズンの上位チームデータを取り込んで」「構築記事を解析してランキングDBを更新して」「playerを回して」「rankerを回して」「上位チームの個体情報を最新化して」といった依頼に使う。
---

# 上位入賞チーム データ更新パイプライン

`data/player/README.md`「再生成」節の手順(記事ダウンロード〜統合)を pdb-scraper で、本番反映は push 後の poke-guide 日次同期(GitHub Actions)に任せ、即時/ローカル投入だけ兄弟リポジトリ poke-guide(`../poke-guide`)で行う。公式ランキングJSON・記事検索HTMLの取得も P0 で `player/fetch_pokedb.py` により行う(champs.pokedb.tokyo は GitHub Actions のランナーIPを403で弾くため、CIには載せられない。→README「再生成」節)。

**コマンドの cwd**: P0〜P4 は pdb-scraper ルート(PDB)で `uv run python player/<script>.py ...`。P5〜P7 の commit/push は PDB、即時/ローカル投入だけ poke-guide(`../poke-guide`)で `npm run ...`。

**commit 方針**: pdb-scraper の変更は pdb-scraper で、poke-guide の変更は poke-guide でそれぞれ Coordinator が `git commit` する(**`git push` はユーザーに確認してから**。poke-guide は main の raw URL から取得するため、push が本番反映のトリガーになる)。特に指示のない限り各リポジトリの `main` で直接作業する。移設前の経緯は poke-guide の git log(`scripts/ranker`、`docs/ranker`)を参照。

**READMEの「カバー範囲」表の数値は更新が追いつかないことがある。** 対象シーズンの判定は表の記載を鵜呑みにせず、`data/player/ranking/s*_single_ranked_teams.json` の実ファイルと `data/player/season*.json` の有無・シーズン番号を突き合わせて判定する。

## 役割分担

| 役 | 担当 | やること | やってはいけないこと |
|---|---|---|---|
| Coordinator(メイン) | — | 対象シーズン判定、決定的スクリプトの実行、バッチ結果の検収、DB投入、commit | 大量の記事解釈を自分で丸抱えする |
| 記事抽出者 | **Haiku subagent**(`model: "haiku"`, `subagent_type: "general-purpose"`) | `tasks/<KEY>.md` を読み `player/EXTRACTION_SPEC.md` の仕様で `llm/<KEY>.json` を書く | git操作全般、`members` リストの水増し・推測補完 |
| 表記ゆれ辞書作成者 | Haiku subagent 1体 | `extraction-report.json` の `rejected_by_validation` を見て `name-aliases.json` の追記候補を作る | 語彙リストに実在しない技/特性名を右辺に置く |

**この工程はHaiku subagentで行う。** `EXTRACTION_SPEC.md` が元々Haiku subagent向けに設計されており(大量記事を安価に並列処理する前提)、既存の実測結果(README「個体情報の出どころ」節)もこの構成で出ている。変更する積極的理由が無い限りHaikuのまま踏襲する。

## 手順

### P0. 対象シーズンを判定する(PDB)

1. `data/player/README.md` を読む(生成物の意味・既知の罠を把握)。
2. `uv run python player/fetch_pokedb.py [--rule single] [--seasons auto|1,2,3]` を実行し、存在するシーズンのランキングJSON・記事検索HTML・記事索引を最新化する(進行中の最新シーズンだけ取り直す)。
3. `data/player/ranking/s*_single_ranked_teams.json` の一覧と `data/player/season{NN}_single.json` の一覧を比較し、未取り込みのシーズンを特定する。
4. 未取り込みシーズンが無ければ、ユーザーに「新シーズンなし」と報告して終了する。
5. 記事HTMLキャッシュ用の `$CACHE` ディレクトリ(リポジトリ外)をユーザーに確認する。過去の実行例は `C:\Users\tmtmp\ranker-cache`。

### P1. 記事索引・記事本文を取得する(PDB)

P0-2 でランキングJSON/記事索引は取得済み。`data/player/derived/articles-index.json` の対象シーズン件数が `s{n}_single_ranked_teams.json` のチーム数と一致しない場合のみ個別に取り直す:

```bash
uv run python player/fetch_team_json.py --seasons <n> --rule single --force
uv run python player/fetch_search_pages.py --seasons <n> --rule single --force
uv run python player/extract_articles.py data/player/derived/articles-index.json [data/player/pokedb_html]
```

続いて記事本体を落とす(常に実行):

```bash
uv run python player/download_articles.py data/player/derived/articles-index.json $CACHE
uv run python player/refetch_naver.py data/player/derived/articles-index.json $CACHE
```

### P2. 決定的抽出とタスク分割(PDB)

```bash
uv run python player/build_pokesol.py $CACHE $CACHE/pokesol.json
uv run python player/html2text.py $CACHE $CACHE/text
uv run python player/make_tasks.py $CACHE data/player $CACHE/tasks --target-per-batch 20
```

順序は build_pokesol → html2text → make_tasks のままにする(html2text は pokesol のカードが6枚未満の記事の本文も `text/` に出し、make_tasks がそれをLLMタスクにする。html2text は最大6プロセスで並列実行する)。
出力される `N tasks -> M batches` を記録する。`$CACHE/tasks/_batches.json` にバッチ内訳(KEY一覧)が入る。

### P3. LLM抽出(Haiku並列)

`$CACHE/tasks/_batches.json` の各バッチを1エージェントに割り当て、**バッチ数だけ並列で** Agent tool(`references/agent-prompts.md`「記事抽出者テンプレート」)を起動する。

- 各エージェントには `player/EXTRACTION_SPEC.md` をそのまま読ませる。要約や言い換えをして渡さない。
- 全バッチ完了後、`$CACHE/llm/*.json` の件数が P2で報告されたタスク総数と一致するか確認する。欠けているKEYがあれば、そのKEYだけを再度1エージェントに割り当てて回収する。

### P4. 統合・検算(PDB)

```bash
uv run python player/build_ranked_teams.py --cache $CACHE [--data data/player] [--poke-guide ../poke-guide]
```

(`--data` 既定 `data/player`、`--poke-guide` 既定 `../poke-guide`。poke-guide の master-data と `vendor/jpoke` を読むためで、こちらは引き続き poke-guide が兄弟ディレクトリに存在すること。)

- 「未知のフォルム: dex=… form=…」で止まったら `build_ranked_teams.py` の `FORM_SPECIES_KEYS` に追加する(右辺は `../poke-guide/public/master-data/autocomplete/pokemon.json` に実在する `name`。図鑑番号・タイプで対応を確かめ、確定できないものは足さずにユーザーへ報告)。
- 標準出力の `rejected_by_validation` を確認する。表記ゆれ(語彙に無い技名/特性名)が原因の却下が目立つ場合、`references/agent-prompts.md`「表記ゆれ辞書テンプレート」でHaiku 1体に `player/name-aliases.json` への追記候補を作らせ、追記後に build を再実行する。**2〜3回で収束すれば十分**(0件にする必要はない。実在しない/読み取れない技もある)。
- `data/player/derived/extraction-report.json` の件数(取得できたメンバー数・技/努力値/性格/特性の充足数)を、直近コミット時点の値と比較する。大きく劣化していれば抽出のどこかが壊れている疑いがあるので原因を特定してから先に進む。
- 先に pdb-scraper 側を commit する(P6a)。

### P5. 検証して commit する(PDB)

- `git status` で `data/player/ranking/` / `data/player/pokedb_html/` / `data/player/season*.json` / `data/player/derived/*.json` / `player/name-aliases.json` 以外に差分が無いか確認する(他セッションの未コミット変更を巻き込まない)。
- `data/player/README.md` の「カバー範囲」表を新しい数値に更新する。
- `.tmp-*` の消し忘れが無いか確認する。
- 変更ファイルを個別指定で `git add` し、Coordinatorが `git commit` する(`git push` はこの時点ではしない)。

### P6. push して本番へ反映する(ユーザー確認のうえ)

poke-guide の GitHub Actions が毎日 `https://raw.githubusercontent.com/tmwork1/pdb-scraper/main/data/player/season01_single.json` から連番(`season02_single.json`、…)でファイルが無くなるまで取得し、全ファイルをまとめた内容(sha256)が前回投入時から変わっていれば本番DBへ全件 seed + サジェスト再集計する。**連番に欠番を作らないこと**(欠番以降は読まれない)。
したがって **push すれば翌朝の日次同期で本番へ反映される**。push は必ずユーザーに確認してから行う。

### P7. 即時反映・ローカル投入(必要なときだけ、poke-guide で実行)

- ローカルDB: ローカルSupabaseが起動していることを確認し、`../poke-guide` で
  ```bash
  DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:54322/postgres npm run migrate
  DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:54322/postgres npm run ranker:seed -- ../pdb-scraper/data/player
  DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:54322/postgres npm run refresh-suggestions
  ```
  (`DATABASE_URL` は poke-guide の `.env.local` と同じ値。詳細は poke-guide のルート `CLAUDE.md`「ローカル開発環境」参照)
- 本番へ即時反映したいとき: push 後に poke-guide のワークフロー sync-ranked-teams を手動実行するか、`../poke-guide` で `npm run ranker:seed:prod`(migrate・seed・サジェスト再集計を順に実行。実行前に出力される `DATABASE_URL host` で接続先を確認する)。

**件数照合**: 反映後は poke-guide の `.env` の `DATABASE_URL` を指定して `psql "$DATABASE_URL" -c "SELECT season, count(*) FROM ranked_teams GROUP BY season ORDER BY season;"` を実行し、`data/player/season*.json` のシーズン別件数(各ファイルの `teams` の長さ)と一致することを確認する(同順位でも編成が違うチームは別行なので、ランキングJSONのユニークなチーム数と一致する。キャッシュのキーは同順位のときだけ編成由来のCRC接尾辞が付く。→README「元データ」)。

## 参照

- `data/player/README.md` — 生成物・データの意味の記録(手順ではなくこちらが正)。特に以下はP4の検算やトラブル時に読む
  - 「個体情報(技/努力値/性格/特性)の出どころ」— `build_ranked_teams.py` が行う4段階検算(表記ゆれ解決・語彙照合・努力値検証・スロット割り当て直し)の詳細
  - 「species_key — アプリ側の語彙への対応づけ」— `FORM_SPECIES_KEYS` に無いフォルムが出るとエラーで止まる理由
  - 「英数字の半角統一」— `norm()` を通し忘れるとメガストーン所持個体の判定が壊れた過去の実害
- `player/EXTRACTION_SPEC.md` — LLM抽出の出力スキーマと厳守ルール。agentへの指示に必ずそのまま渡す
- `references/agent-prompts.md` — 記事抽出者・表記ゆれ辞書作成者への委任テンプレート
