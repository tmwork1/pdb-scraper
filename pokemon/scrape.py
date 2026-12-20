"""バトルデータベース チャンピオンズ (champs.pokedb.tokyo) からポケモンごとの使用率データを取得する。

1シーズン×1ルールにつき1つのJSONファイル (data/pokemon/season01_single.json など) に保存する。

使い方:
    uv run pokemon/scrape.py                      # 全シーズン × シングル・ダブル
    uv run pokemon/scrape.py --season 1 3-5       # シーズン1,3,4,5
    uv run pokemon/scrape.py --season 9 --rule 0  # シーズン9のシングルのみ
    uv run pokemon/scrape.py --season 9 --force   # 保存済みでも取り直す
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import requests
from bs4 import BeautifulSoup, Tag

BASE_URL = "https://champs.pokedb.tokyo"
RULE_NAMES = {0: "single", 1: "double"}
STATS = ("H", "A", "B", "C", "D", "S")
USER_AGENT = "pdb-scraper/0.1 (personal use)"


class Fetcher:
    """リクエスト間隔を空け、失敗時はリトライする HTTP クライアント。"""

    def __init__(self, interval: float, retries: int = 3) -> None:
        self.interval = interval
        self.retries = retries
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self._last = 0.0

    def get(self, path: str, params: dict) -> BeautifulSoup:
        for attempt in range(1, self.retries + 1):
            wait = self._last + self.interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                res = self.session.get(BASE_URL + path, params=params, timeout=30)
                res.raise_for_status()
                return BeautifulSoup(res.text, "html.parser")
            except requests.RequestException as e:
                if attempt == self.retries:
                    raise
                print(f"  リトライ {attempt}/{self.retries - 1}: {e}", file=sys.stderr)
                time.sleep(self.interval * 2**attempt)
        raise AssertionError("unreachable")


# ---------- 一覧ページ ----------


def parse_list_page(soup: BeautifulSoup) -> dict:
    title = soup.title.get_text() if soup.title else ""
    m = re.search(r"シーズン(\S+?)（", title)
    season_name = m.group(1) if m else None

    updated_at = None
    for tag in soup.select(".season-action-tags .tag"):
        m = re.fullmatch(r"(\d{4})/(\d{1,2})/(\d{1,2}) (\d{1,2}):(\d{2})", tag.get_text(strip=True))
        if m:
            updated_at = datetime(*map(int, m.groups())).isoformat(timespec="minutes")
            break

    pokemon = []
    for a in soup.select("a.list-pokemon"):
        m = re.search(r"/pokemon/show/([^?]+)", a["href"])
        pokemon.append(
            {
                "rank": int(a.select_one(".pokemon-rank").get_text(strip=True)),
                "id": m.group(1),
                "name": a.select_one(".pokemon-name").get_text(strip=True),
            }
        )

    seasons = sorted(
        {int(o["value"]) for o in soup.select('select[name="season"] option') if o.get("value", "").isdigit()}
    )
    return {"season_name": season_name, "updated_at": updated_at, "pokemon": pokemon, "seasons": seasons}


# ---------- 個別ページ ----------


def _card(soup: BeautifulSoup, heading: str) -> Tag | None:
    h3 = soup.find("h3", string=heading)
    return h3.find_parent(class_="card") if h3 else None


def _pie_chart(soup: BeautifulSoup, heading: str) -> dict[str, float]:
    """特性・能力補正・持ち物カードの x-data に埋め込まれた JSON を読む。"""
    card = _card(soup, heading)
    if card is None:
        return {}
    m = re.fullmatch(r"\s*window\.usagePieChart\((.*)\)\s*", card.get("x-data", ""), re.S)
    if not m:
        return {}
    entries = sorted(json.loads(m.group(1)), key=lambda e: e["rank"])
    return {e["name"]: float(e["rate"]) for e in entries}


def _rate(text: str) -> float:
    return float(text.strip().rstrip("%"))


def parse_moves(soup: BeautifulSoup) -> dict[str, float]:
    card = _card(soup, "技")
    if card is None:
        return {}
    moves = [json.loads(e["data-move-detail"]) for e in card.select("[data-move-detail]")]
    moves.sort(key=lambda d: d["rank"])
    return {d["name"]: float(d["rate"]) for d in moves}


def spread_key(points: dict[str, int]) -> str:
    """{"A": 32, "B": 2, "S": 32} -> "A32-B2-S32" (HABCDS順、0は省略)。全部0なら "無振り"。"""
    return "-".join(f"{s}{points[s]}" for s in STATS if points.get(s)) or "無振り"


def parse_stat_points(soup: BeautifulSoup) -> dict[str, float]:
    raw = soup.find(attrs={"x-show": "statViewMode === 'raw'"})
    if raw is None:
        return {}
    result: dict[str, float] = {}
    for li in raw.select("li.usage-list-item--stats"):
        points = {}
        for chip in li.select(".pokemon-stat-spread__chip"):
            label = chip.select_one(".pokemon-stat-spread__label").get_text(strip=True)
            points[label] = int(chip.select_one(".pokemon-stat-spread__value").get_text(strip=True))
        # サイト上で同じ配分が複数行に分かれていることがあるので合計する
        key = spread_key(points)
        rate = _rate(li.select_one(".usage-rate").get_text())
        result[key] = round(result.get(key, 0.0) + rate, 1)
    return result


def parse_teammates(soup: BeautifulSoup) -> dict[str, str]:
    """{名前: 図鑑ID}。キーの並びはサイトの順位順。"""
    card = _card(soup, "同じチーム")
    if card is None:
        return {}
    result = {}
    for li in card.select("li.usage-list-item"):
        link = li.select_one("a.usage-pokemon-link")
        if link is None:
            continue
        m = re.search(r"/pokemon/show/([^?]+)", link["href"])
        result[link.get_text(strip=True)] = m.group(1)
    return result


def parse_show_page(soup: BeautifulSoup) -> dict:
    return {
        "moves": parse_moves(soup),
        "abilities": _pie_chart(soup, "特性"),
        "natures": _pie_chart(soup, "能力補正"),
        "items": _pie_chart(soup, "持ち物"),
        "stat_points": parse_stat_points(soup),
        "teammates": parse_teammates(soup),
    }


# ---------- 実行 ----------


def output_path(out_dir: Path, season: int, rule: int) -> Path:
    return out_dir / f"season{season:02d}_{RULE_NAMES[rule]}.json"


def scrape(fetcher: Fetcher, season: int, rule: int, listing: dict) -> dict:
    entries = []
    total = len(listing["pokemon"])
    for i, p in enumerate(listing["pokemon"], 1):
        print(f"  [{i}/{total}] {p['name']}", flush=True)
        soup = fetcher.get(f"/pokemon/show/{p['id']}", {"season": season, "rule": rule})
        entries.append({**p, **parse_show_page(soup)})
    return {
        "season": season,
        "season_name": listing["season_name"],
        "rule": rule,
        "rule_name": RULE_NAMES[rule],
        "updated_at": listing["updated_at"],
        "fetched_at": datetime.now().isoformat(timespec="seconds"),
        "pokemon": entries,
    }


def parse_seasons(values: list[str]) -> list[int]:
    seasons: set[int] = set()
    for v in values:
        if "-" in v:
            lo, hi = map(int, v.split("-", 1))
            seasons.update(range(lo, hi + 1))
        else:
            seasons.add(int(v))
    return sorted(seasons)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--season", nargs="+", metavar="N", help="シーズン番号 (例: 1 3-5)。省略時はサイトにある全シーズン")
    ap.add_argument("--rule", nargs="+", type=int, choices=sorted(RULE_NAMES), help="0=シングル 1=ダブル。省略時は両方")
    ap.add_argument("--out", type=Path, default=Path("data/pokemon"), help="出力先ディレクトリ (既定: data/pokemon)")
    ap.add_argument("--force", action="store_true", help="保存済みのファイルも取り直して上書きする")
    ap.add_argument("--interval", type=float, default=1.0, help="リクエスト間隔の秒数 (既定: 1.0)")
    args = ap.parse_args()

    fetcher = Fetcher(args.interval)
    rules = sorted(set(args.rule)) if args.rule else sorted(RULE_NAMES)
    if args.season:
        seasons = parse_seasons(args.season)
    else:
        seasons = parse_list_page(fetcher.get("/pokemon/list", {"season": 1, "rule": 0}))["seasons"]

    args.out.mkdir(parents=True, exist_ok=True)
    failed = []
    for season in seasons:
        for rule in rules:
            path = output_path(args.out, season, rule)
            if path.exists() and not args.force:
                print(f"スキップ (保存済み): {path}")
                continue
            print(f"シーズン{season} {RULE_NAMES[rule]}: 一覧を取得")
            try:
                listing = parse_list_page(fetcher.get("/pokemon/list", {"season": season, "rule": rule}))
                if not listing["pokemon"]:
                    print("  データなし。スキップ")
                    continue
                data = scrape(fetcher, season, rule, listing)
            except requests.RequestException as e:
                print(f"  失敗: {e}", file=sys.stderr)
                failed.append(path.name)
                continue
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(path)
            print(f"  保存: {path} ({len(data['pokemon'])}匹)")

    if failed:
        print(f"失敗したもの: {', '.join(failed)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
