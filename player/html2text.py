"""キャッシュした記事HTMLを、subagentに読ませるためのプレーンテキストに落とす。

生HTMLのままではブログのナビ/広告/スクリプトでトークンを食い潰すため、本文らしき部分だけ残す。
表(<table>)は行区切りを保持する — 構築記事は個体情報を表で書くことが多く、
セルの区切りが消えると努力値の読み取りが壊れるため。
画像しか無い記事は alt / img src を残しておき、「本文に情報が無い」ことを後段が判定できるようにする。
"""
import json, os, re, sys, glob
from concurrent.futures import ProcessPoolExecutor
from bs4 import BeautifulSoup

CHARSET_RE = re.compile(rb'charset=["\']?([A-Za-z0-9_-]+)', re.I)


def read_html(path):
    """宣言された charset に従ってデコードする。

    UTF-8決め打ちで読むと EUC-JP のサイト(yakkun.com 等)が丸ごと文字化けし、
    「本文に個体情報が無い記事」に見えてしまう。実際に4件これで取りこぼした。
    """
    raw = open(path, 'rb').read()
    m = CHARSET_RE.search(raw[:4000])
    encodings = [m.group(1).decode('ascii', 'ignore')] if m else []
    encodings += ['utf-8', 'cp932', 'euc_jp']
    for enc in encodings:
        try:
            return raw.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode('utf-8', errors='replace')

DROP = ['script', 'style', 'noscript', 'svg', 'iframe', 'nav', 'header', 'footer',
        'aside', 'form', 'button', 'select']
# 本文コンテナの候補(はてな/note/naver/独自CMSでよく使われるもの)を優先度順に試す
BODY_SELECTORS = [
    'div.entry-content', 'div.hatenablog-entry', 'article.entry',
    'div.note-common-styles__textnote-body', 'div#note-body',
    'div.se-main-container', 'div#postViewArea',
    'article', 'main', 'div#content', 'body',
]


def to_text(html):
    soup = BeautifulSoup(html, 'html.parser')
    for t in soup(DROP):
        t.decompose()

    root = None
    for sel in BODY_SELECTORS:
        found = soup.select(sel)
        if found:
            root = max(found, key=lambda e: len(e.get_text()))
            if len(root.get_text(strip=True)) > 200 or sel == 'body':
                break
    if root is None:
        root = soup

    # 表とリストの構造を壊さないよう、セル/行の区切りを明示的な記号に置換してから text 化する
    for td in root.find_all(['td', 'th']):
        td.insert_after(' | ')
    for tr in root.find_all(['tr', 'li', 'p', 'div', 'br', 'h1', 'h2', 'h3', 'h4']):
        tr.insert_after('\n')
    for img in root.find_all('img'):
        alt = (img.get('alt') or '').strip()
        img.replace_with(f'\n[IMG{" alt=" + alt if alt else ""}]\n')

    text = root.get_text()
    text = re.sub(r'[ \t　]+', ' ', text)
    text = re.sub(r' *\n *', '\n', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def pokesol_body(path):
    """pokesol.app の .data から、カードが6枚未満の記事の本文HTML(article.body)を返す。

    6枚そろった記事は build_pokesol.py の構造化カードで足りるので対象外(None)。
    6枚未満の記事は、カードに入らなかった個体が本文の散文で書かれていることがあるため、
    LLM に回せるよう本文を読む(make_tasks.py は元々「6枚未満ならLLMへ」という作り)。
    """
    from build_pokesol import build, route_data
    from turbo import decode
    res = build(path)
    if not res.get('ok') or len(res['members']) >= 6:
        return None
    return (route_data(decode(path)).get('article') or {}).get('body') or ''


def convert(path):
    """1ファイル分の変換(並列実行用)。戻り値は (key, 本文テキストまたはNone=対象外, エラー)。"""
    key = os.path.splitext(os.path.basename(path))[0]
    try:
        if path.endswith('.data'):
            body = pokesol_body(path)
            if body is None:
                return key, None, None
            return key, to_text(body), None
        return key, to_text(read_html(path)), None
    except Exception as e:
        return key, '' if path.endswith('.html') else None, e


if __name__ == '__main__':
    cache, outdir = sys.argv[1], sys.argv[2]
    os.makedirs(outdir, exist_ok=True)
    # 出力を直列版と同じにするため、入力の順序(html→data、それぞれキー順)を固定し、結果もその順で集める
    paths = (sorted(glob.glob(os.path.join(cache, '*.html')))
             + sorted(glob.glob(os.path.join(cache, '*.data'))))
    with ProcessPoolExecutor(max_workers=min(6, os.cpu_count() or 1)) as ex:
        results = list(ex.map(convert, paths, chunksize=16))
    rows = []
    for key, txt, err in results:
        if err:
            print('FAIL', key, err)
        if txt is None:
            continue
        open(os.path.join(outdir, key + '.txt'), 'w', encoding='utf-8').write(txt)
        rows.append({'key': key, 'chars': len(txt), 'imgs': txt.count('[IMG')})
    rows.sort(key=lambda r: r['chars'])
    json.dump(rows, open(os.path.join(outdir, '_sizes.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    total = sum(r['chars'] for r in rows)
    print(f'{len(rows)} files, total {total:,} chars, median '
          f'{rows[len(rows) // 2]["chars"]:,}, max {rows[-1]["chars"]:,}')
    print('smallest 10:', [(r['key'], r['chars']) for r in rows[:10]])
