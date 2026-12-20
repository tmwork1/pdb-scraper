"""player パイプライン共通のキー生成・HTTPヘッダー。"""
import zlib
from collections import defaultdict
from urllib.parse import urlparse

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')
# champs.pokedb.tokyo はブラウザ以外のUAを403で弾くため、必ずこのUAを使う。
# GitHub Actions のホストランナーIPはUAに関係なく403(2026-09-17確認)なのでCIからは叩けない。
HEADERS = {'User-Agent': UA, 'Accept-Language': 'ja,en;q=0.8'}


_VIDEO_HOSTS = ('youtube.com', 'youtu.be', 'nicovideo.jp', 'nico.ms', 'twitch.tv')
_SOCIAL_HOSTS = ('x.com', 'twitter.com')


def article_type_of(url):
    """URLの種類を、ホストだけで機械的に決める: 'video'(動画)/'social'(SNS投稿)/'article'(それ以外)。
    URLなしは None。ホストは完全一致か「.ドメイン」の後方一致で見る(foox.com を x.com と誤判定しない)。
    記事から個体情報が取れたかどうかは反映しない(それは extraction_issues が担う)。"""
    if not url:
        return None
    host = (urlparse(url).hostname or '').lower()
    def hit(domains):
        return any(host == d or host.endswith('.' + d) for d in domains)
    if hit(_VIDEO_HOSTS):
        return 'video'
    if hit(_SOCIAL_HOSTS):
        return 'social'
    return 'article'


def key_of(season, rank):
    """記事/チームのキャッシュキー。season は 'M-1' 形式、戻り値は 'M1_00001' 形式。
    同順位の別チームを区別しないので、直接使わず article_keys() / team_keys() を通すこと。"""
    return f"{season.replace('-', '')}_{rank:05d}"


def _unique_keys(entries):
    """[(season, rank, 図鑑番号のリスト)] → 同じ並びのキーのリスト。

    レートが同値だと別人のチームが同じ順位になる。そのときだけ編成から作った接尾辞を付けて
    'M5_00767_1a2b3c4d' のように分ける。出現順の連番にしないのは、ランキングJSONと検索HTMLで
    同順位内の並びが逆になっていることがあり、別人の記事に紐づいてしまうため。
    同じ順位で編成も同じもの(1人が記事を2本登録した場合)は同じキーになる。
    """
    sigs = [tuple(sorted(d for d in dexes if d)) for _, _, dexes in entries]
    by_rank = defaultdict(set)
    for (season, rank, _), sig in zip(entries, sigs):
        by_rank[season, rank].add(sig)
    return [key_of(season, rank) if len(by_rank[season, rank]) == 1
            else f"{key_of(season, rank)}_{zlib.crc32(repr(sig).encode()):08x}"
            for (season, rank, _), sig in zip(entries, sigs)]


def article_keys(articles):
    """記事索引(articles-index.json の全件) → {キー: 記事}。同じキーの記事が複数あれば後勝ち。"""
    keys = _unique_keys([(a['season'], a['rank'], [int(p['dex']) for p in a['pokemons']])
                         for a in articles])
    return dict(zip(keys, articles))


def team_keys(season, teams):
    """公式ランキングJSONの1シーズン分の teams → 同じ並びのキーのリスト。"""
    return _unique_keys([(season, t['rank'], [int(p['id'].split('-')[0]) for p in t['team'] if p['id']])
                         for t in teams])
