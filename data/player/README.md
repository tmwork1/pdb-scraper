# data/player — 上位入賞チームのデータ

このディレクトリは構築記事パイプライン(`player/`)の入出力データ置き場。`season*.json` と `derived/` のファイルは元データから機械的に生成されたもので、
`season*.json` が poke-guide の `ranked_teams` / `ranked_team_members`(poke-guide の `migrations/010_ranked_teams.sql`)への投入元になる。
**`season*.json` と `derived/` は手で編集しない。** 作り直す手順は下の「再生成」を参照。

パスは特記が無い限り pdb-scraper(以下 PDB)ルートからの相対。`../poke-guide` は兄弟リポジトリ poke-guide を指す。
このパイプラインは poke-guide から移設したもので、**移設前の経緯は poke-guide の git log(`scripts/ranker`、`docs/ranker`)を参照**。

## 配置

| パス | 中身 |
| --- | --- |
| `data/player/ranking/s{n}_single_ranked_teams.json` | 公式ランキング(元データ) |
| `data/player/pokedb_html/` | 構築記事検索HTML(元データ) |
| `data/player/season{NN}_{rule}.json` | 投入用の統合データ(下記) |
| `data/player/derived/` | 中間生成物・全体レポート(下記) |
| `player/` | スクリプト群(`*.py`、`name-aliases.json`、`champions-vocab.json`、`EXTRACTION_SPEC.md`) |

## 元データ

| ファイル | 中身 |
| --- | --- |
| `data/player/ranking/s{n}_single_ranked_teams.json` | 公式ランキング。各シーズンの上位チーム。種族・フォルム・タイプ・持ち物・レートを持つが、**技/努力値/性格/特性は入っていない** |
| `data/player/pokedb_html/M{n}_single_p{page}.html` | 構築記事検索の全ページ分(1ページ100件)。記事URL・タイトル・プレイヤー名を持つ |

チームと記事は `(season, rank)` で結合する(レート値も一致することを確認済み)。

## 生成物

| ファイル | 中身 |
| --- | --- |
| `data/player/season{NN}_{rule}.json` | 投入用の統合データ。シーズン×ルールごとに1ファイル(`season01_single.json`〜。ダブルは `_double` だが、記事キーにルールが無くパイプライン未対応のため現状は作られない)。poke-guide の日次GitHub Actionsが GitHub 上の main の raw URL から取得して本番DBへ投入する(ローカル投入時は `npm run ranker:seed -- ../pdb-scraper/data/player`) |
| `data/player/derived/articles-index.json` | HTMLから抜いた構築記事の索引 |
| `data/player/derived/extraction-report.json` | どの経路で何件取れたか、検証で何を弾いたかの記録(全シーズン分) |

### `season{NN}_{rule}.json` の形式

ヘッダーは使用率JSON(`data/pokemon/`)と同じキーで、シーズン共通の値をチームごとに繰り返さない。

```json
{
  "season": 1, "season_name": "M-1",
  "rule": 0, "rule_name": "single",
  "updated_at": "2026-06-04 22:50:11",
  "ev_scale": { "per_stat_max": 32, "total": 66, "note": "…" },
  "teams": [ { "rank": 1, "rating": …, "trainer_name": …, "article_url": …, "article_type": …,
               "article_title": …, "article_host": …, "members": [ … ] } ]
}
```

- `article_type` は `article_url` のホストだけで決めたURLの種類(後で記事を読むときの目安)。`video`(youtube.com・youtu.be・nicovideo.jp・nico.ms・twitch.tv)/`social`(x.com・twitter.com。サブドメイン含む)/`article`(それ以外のブログ・note・pokesol・掲示板・fanbox 等)/`null`(URLなし)。個体情報が取れたかは反映しない(`extraction_issues` が担う)。判定は `player/common.py` の `article_type_of()`。poke-guide の seed は読まない。
- DBに入る値への対応: `season_name` → `ranked_teams.season`('M-1')、`season` → `season_number`、`rule` 0 → 'シングル'・1 → 'ダブル'、`updated_at` → `source_updated_at`。
- poke-guide の seed は `season01_single.json` から連番で読み、ファイルが無くなったところで終了する。**連番に欠番を作ってはいけない**(欠番以降は読まれず、投入されない)。
- 全ファイルから1つの sha256 を作って前回投入時と比べ、変わっていれば全件を投入し直す。1シーズンの更新でもその1ファイルだけが差分になる。
- `season*.json` は `ranking/` の外(`data/player` 直下)に置くので、`ranking/*.json` の glob には入らない。

## カバー範囲

| | 件数 |
| --- | --- |
| チーム | 1447(M-1 527 / M-2 223 / M-3 291 / M-4 223 / M-5 183) |
| メンバー | 8677 |
| 構築記事があるチーム | 1447 |
| 記事から個体情報が取れたチーム | 1180 |
| 記事があるのに何も取れなかったチーム | 267(x.com 111 / pokesol.app 43 / note.com 23 / YouTube 14 / 本文が画像のみ 等) |
| 個体情報が入ったメンバー | 6716(pokesol 2817 / LLM 3899) |
| 技が入ったメンバー | 6594 |
| 努力値が入ったメンバー | 4653 |
| 性格 / 特性が入ったメンバー | 5335 / 5166 |

「記事があるのに取れなかった267件」は**抽出の失敗ではない**。構築記事の多くは個体情報を
画像(スクリーンショット)で貼っており、本文テキストには数値が存在しない。
x.com 111件とYouTube 14件がその代表で、残りも本文が画像だけの記事。

一度「本文に無い」と判定した20件を読み直したところ12件は実際には拾えた。内訳は
(a) 韓国語記事(blog.naver.com)の翻訳漏れ、(b) 技だけ書かれている記事を
「努力値が無いから」と落としていた取りこぼし、(c) **yakkun.com 4件の文字化け**。
(c) は EUC-JP のページをUTF-8として読んでいた `player/html2text.py` 側のバグで、
charset宣言を見るように直した(この4件は表形式で努力値まで完全に取れた)。
非UTF-8のサイトを追加するときは同じ罠に注意すること。

努力値が4653件しか無いのは、記事が数値ではなく「HB:特化リザードンのニトロチャージ耐え」
「S:準速マスカーニャ抜き」という**調整意図**で書く慣習によるもの。数値に復元できないものは
入れていない(推測で埋めない)。

## 個体情報(技/努力値/性格/特性)の出どころ

記事のホストによって取得方法と精度が違うため、`ranked_team_members.extraction_source` に必ず残している。

- **`pokesol`** — pokesol.app の記事は本文に `<div data-type="pokemon-card" data-nature-id=... data-move-ids=... data-evs=...>` として個体情報が構造化されて埋まっている。さらに `<記事URL>.data`(React Routerのturbo-streamペイロード)を取ると ID→日本語名のマスタも同梱されている。**LLMを介さず決定的に読める**ので `confidence` は常に `high`。95件中85件がこの経路。
- **`llm`** — それ以外(はてなブログ/note/blog.naver.com 等)は散文なので、Haiku subagentに `player/EXTRACTION_SPEC.md` の仕様で読ませている。LLMの出力はそのまま信じず、`player/build_ranked_teams.py` で次の4段階の検算にかけてから採用する。

  1. **表記ゆれの解決** — 記事は「地震」「剣舞」「ステロ」「適応力」のように漢字・略称で書くので、`player/name-aliases.json` で正式名に寄せる。解決できない名前は採用しない(捏造を通さないため)。
  2. **語彙の照合** — 技名/特性名が実在するかを確認する。`../poke-guide/public/master-data/autocomplete/{moves,abilities}.json` **だけでは足りない**(パラパラチャージ・ひけんちえなみ・ルミナコリドー・わざわいのかぎ 等のチャンピオンズ追加技が入っていない)ため、`player/champions-vocab.json` と和集合を取る。
  3. **努力値の検証** — 各項目0〜32・合計66以下で検証する(合計65や64の振り残しは実データにも存在する正当な配分なので、66ちょうどは要求しない)。一部の項目しか書かれていない出力は、残りを0とみなした合計が**ちょうど66**になるときだけ0で埋める。届かなければ復元できないので不採用。
  4. **スロットの割り当て直し** — LLMは個体を**記事に出てくる順**で番号付けしがちで、公式ランキングの並び順とずれる(実際にM-1 2位でアーマーガアとハラバリーの技が入れ替わっていた)。`../poke-guide/vendor/jpoke` のlearnsetsと特性表を使い、「その種族が覚えられる技か」で総当たり的に割り当て直す。**922体中109体がこれで直っている。** 直してもなお半分以上の技が非整合な個体は値を残したまま `confidence` を `low` に落とす。

  落ちた値は `extraction-report.json` の `rejected_by_validation` に残る。
  検算後の技の整合率は LLM由来 3012/3069 (98.1%)、pokesol由来 1991/2025 (98.3%) で、
  **LLM由来の不整合率は「learnsetデータ自体の欠け」と同水準**に収まっている。
- **`NULL`** — 構築記事が無いチーム、または記事に個体情報が無かった場合。
  x.com(29件)とYouTube(3件)は本文が画像/動画で、テキストからは何も取れない。

補足: このデータセットには**テラスタルが1件も存在しない**(HTMLのテラスアイコン1800枠すべてが空、
pokesolのカードも `data-tera-type` を持たない)。チャンピオンズはメガシンカ主体のルールのため。
`tera_type` 列は将来のシーズン用に残してあるが、現状は全てNULLになる。
LLMが「テラスタイプ」として返してきた値は記事の読み違いでしかないので採用しない
(実測でも7件すべてが根拠の無い「ノーマル」だった)。落とした値は
`extraction-report.json` の `rejected_by_validation.tera` に残る。

## species_key — アプリ側の語彙への対応づけ

各メンバーには、公式ランキングの表記(`species_name` / `form_name`)とは別に
**`species_key`**(アプリ内の正式な種族名 = `../poke-guide/public/master-data/autocomplete/pokemon.json` の
`name` = `owned_pokemon.species_name` と同じ語彙)を付けている。表記が2通りあるのは、

- 公式ランキングはフォルムを別列で持つ(`species_name`='ロトム' + `form_name`='ウォッシュロトム')が、
  アプリは名前に畳み込む('ウォッシュロトム')
- 公式ランキングはメガシンカを**進化前+メガストーン**で表す(ギャラドス@ギャラドスナイト)が、
  アプリは種族名そのものを'メガギャラドス'にして持ち物欄をメガストーンに固定する
  (`../poke-guide/src/lib/box-id/shared-core.ts` の `resolveMegaStoneItem`)

ため。`species_name` のまま集計するとフォルム違いが1種族に潰れ、メガ個体のデータが
ユーザーの編集画面に一生届かない。変換は `player/build_ranked_teams.py` の `species_key_of()` が行い、
機械的な規則では導けないフォルム(「ばけたすがた」→アプリ側に区別無し、
「パルデアのすがた・ブレイズしゅ」→'ケンタロス(パルデア炎)')は明示表 `FORM_SPECIES_KEYS` に置く。
**表に無いフォルムが出てきたらエラーで止まる**(新シーズンでサジェストから静かに漏れるより落ちたほうがよい)。
実測 8677体すべて解決、うち2839体がメガストーン所持でメガ後の種族名になる。
ヒヤッキー@ゴルーグナイトのように**使えないメガストーンを持った個体が3件実在する**ため、
図鑑番号が一致するときだけメガ後の名前に寄せている。

この `species_key` を使って、上位入賞チームの個体は poke-guide の匿名集計サジェスト
(`refresh_popular_builds()`、poke-guide の `migrations/011_ranked_teams_in_suggestions.sql`)の母集団にも入る。
ウェイトはユーザー登録個体と同じ1個体1票。

## 英数字の半角統一

技名/持ち物名/フォルム名などの固有名詞に含まれる英数字は、**必ず半角**で記録する
(jpoke = `../poke-guide/vendor/jpoke` の語彙、および `../poke-guide/public/master-data` の語彙と同じ表記に揃えるため)。

公式ランキングJSON(メガストーン名の「リザードナイトＹ」等)にも pokesol.app のマスタ
(技名の「１０まんボルト」等)にも全角英数字が混ざって来る。`player/build_ranked_teams.py` の
`norm()`(`unicodedata.normalize('NFKC', ...)`)が出力に載せる直前に必ず通すことで統一している。
**新しく文字列を出力に足す処理を書くときは、必ず `norm()` を通してから `members` / `out_teams` に入れること。**

これは表記の見た目だけの問題ではない: 全角のまま `item_name` を持たせていた時期は、
`mega_by_stone`(`../poke-guide/public/master-data/autocomplete/mega-stones.json`、半角キー)と
一致せず、メガストーン所持個体が `species_key` 上ただの進化前種族として扱われてしまう
実害があった(2026-08-02 修正。148体が正しく `メガ〇〇` に付け替わった)。

`player/champions-vocab.json`(語彙補完)も同じ理由で半角に揃えてある。
ここに全角の技名/特性名を追加すると、`norm()` で半角化された記事由来の値と
一致せず、実在する技が「未知の技」として黙って捨てられる。

## 再生成

新シーズン追加時の実行手順は `.claude/skills/player/SKILL.md` を参照(pdb-scraper で `/player` を起動)。
cwd は PDB ルートで、スクリプトは `uv run python player/<script>.py ...` で実行する。
`build_ranked_teams.py` は `--data`(既定 `data/player`)・`--poke-guide`(既定 `../poke-guide`。master-data と `vendor/jpoke` を読む)・`--cache` を取る。

公式ランキングJSON・記事検索HTMLの取得は `player/` の取得スクリプト(`fetch_pokedb` 系。詳細は SKILL.md P0)でローカルから行う。
**GitHub Actions では回せない**: champs.pokedb.tokyo は GitHub ホストランナーのIPからのアクセスを
トップページ含め全て 403 で弾く(2026-09-17 に確認。UA・Referer を変えても不変)。
一度 poke-guide で日次CI(`ranker-fetch.yml`)にしたが、この理由で撤去した。
検索HTML(`data/player/pokedb_html/`)は確定済みシーズンのキャッシュとしてコミットする(スクリプトは最新シーズン以外を取り直さない)。
進行中シーズンのものは毎回差分が出るので、シーズン確定後にまとめてコミットする。

**DBへの投入は poke-guide 側で行う**(pdb-scraper はデータ生成まで)。`season*.json` を更新したら commit して main へ push すれば、poke-guide の GitHub Actions が毎日
`https://raw.githubusercontent.com/tmwork1/pdb-scraper/main/data/player/season01_single.json` から連番で(`season02_single.json`、…)ファイルが無くなるまで取得し、
全ファイルをまとめた内容(sha256)が前回投入時から変わっていれば本番DBへ全件 seed + サジェスト再集計する(push はユーザーの判断)。
ローカルDBへは poke-guide で `npm run ranker:seed -- ../pdb-scraper/data/player`、本番へ即時反映したいときは `npm run ranker:seed:prod` か、ワークフロー sync-ranked-teams の手動実行。
2026-09-18 に、M-4/M-5 を含む統合データ(当時は `derived/ranked-teams.json` 1本)の追加後も本番への投入手順がなく、M-3 までしか表示されない漏れが判明した。
以後は本番投入まで行い、`ranked_teams` のシーズン別件数を `season*.json` と照合する。

`season*.json` をそのままコミットしてあるのは、**LLM抽出を再実行しなくてもDBを再現できるようにするため**。
