"""ranker パイプライン共通のキー生成・HTTPヘッダー。"""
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
    """記事/チームのキャッシュキー。season は 'M-1' 形式、戻り値は 'M1_00001' 形式。"""
    return f"{season.replace('-', '')}_{rank:05d}"
