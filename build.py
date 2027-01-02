#!/usr/bin/env python3
"""피피백서 웹페이지 만들기.

  python3 build.py                                  페이지 다시 만들기
  python3 build.py add <화> <제목> <그림 폴더> <글 파일> <장수> [확인값 파일]
                                                    새 화를 넣고 페이지 다시 만들기
  python3 build.py reel <화> <영상 파일> <확인값 파일> [표지 위치 ms]
                                                    이미 넣은 화에 릴스 영상 붙이기
"""
import hashlib, html, json, pathlib, re, shutil, subprocess, sys
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent
DATA = ROOT / 'episodes.json'
BASE = 'https://pubboy.github.io/craft-peepee-images/'
INSTA = 'https://www.instagram.com/craft_peepee/'
esc = html.escape


def load():
    return sorted(json.loads(DATA.read_text('utf-8')), key=lambda e: e['no']) if DATA.exists() else []


def add(no, title, src, textfile, pages, sums=None):
    no, pages, src = int(no), int(pages), pathlib.Path(src)
    eps = [e for e in load() if e['no'] != no]
    if no != 1 and no - 1 not in [e['no'] for e in eps]:
        sys.exit(f'{no - 1}화가 아직 없습니다. 순서대로 넣어야 합니다.')
    want = {}
    if sums:
        for line in pathlib.Path(sums).read_text('utf-8').splitlines():
            m = re.match(r'([0-9a-f]{64})\s+(\S+)$', line)
            if m:
                want[m[2]] = m[1]
        missing = [f'{i}.jpg' for i in range(1, pages + 1) if f'{i}.jpg' not in want]
        if missing or f'{pages + 1}.jpg' in want:
            sys.exit('장수가 확인값 파일과 다릅니다.')
    blobs = []
    for i in range(1, pages + 1):
        b = (src / f'{i}.jpg').read_bytes()
        if want and hashlib.sha256(b).hexdigest() != want[f'{i}.jpg']:
            sys.exit(f'{i}.jpg가 승인본 확인값과 다릅니다. 아무것도 바꾸지 않았습니다.')
        blobs.append(b)
    raw = pathlib.Path(textfile).read_bytes()
    if want.get('글과_해시태그.txt', hashlib.sha256(raw).hexdigest()) != hashlib.sha256(raw).hexdigest():
        sys.exit('글이 승인본 확인값과 다릅니다. 아무것도 바꾸지 않았습니다.')
    out = ROOT / 'episodes' / str(no)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for i, b in enumerate(blobs, 1):
        (out / f'{i}.jpg').write_bytes(b)
    im = Image.open(out / '1.jpg').convert('RGB')
    im.resize((640, 640 * im.height // im.width), Image.LANCZOS).save(out / 'cover.jpg', quality=86)
    eps.append({'no': no, 'title': title, 'pages': pages, 'text': raw.decode('utf-8').strip()})
    DATA.write_text(json.dumps(sorted(eps, key=lambda e: e['no']), ensure_ascii=False, indent=1) + '\n', 'utf-8')


def reel(no, video, sums, cover_ms=500):
    no, eps = int(no), load()
    ep = next((e for e in eps if e['no'] == no), None)
    if not ep:
        sys.exit(f'{no}화가 아직 없습니다. 먼저 add로 넣어야 합니다.')
    data = pathlib.Path(video).read_bytes()
    if hashlib.sha256(data).hexdigest() not in re.findall(r'\b[0-9a-f]{64}\b', pathlib.Path(sums).read_text('utf-8')):
        sys.exit('영상이 승인본 확인값과 다릅니다. 아무것도 바꾸지 않았습니다.')
    out = ROOT / 'episodes' / str(no)
    (out / 'reel.mp4').write_bytes(data)
    size = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                                    'stream=width,height', '-of', 'csv=p=0', str(out / 'reel.mp4')], text=True)
    w, h = map(int, size.strip().split(',')[:2])
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', str(int(cover_ms) / 1000), '-i', str(out / 'reel.mp4'), '-frames:v', '1',
                    '-vf', 'scale=720:-2', '-q:v', '3', str(out / 'reel.jpg')], check=True)
    ep['reel'] = {'w': w, 'h': h, 'v': hashlib.sha256(data).hexdigest()[:8]}
    DATA.write_text(json.dumps(eps, ensure_ascii=False, indent=1) + '\n', 'utf-8')


def article(text):
    """인스타 글을 제목·문단·목록으로 바꾼다. 해시태그와 ➰ 줄은 뺀다."""
    out, head, kind = [], '', None

    def close():
        nonlocal kind
        if kind:
            out.append(f'</{kind}>')
        kind = None

    for line in (l.strip() for l in text.splitlines()):
        if not line or line == '➰' or re.match(r'#\S', line):
            continue
        m = re.match(r'\[피피백서\]\s*\d+화\.\s*(.+)', line)
        num, dot = re.match(r'\d+\.\s+(.+)', line), re.match(r'·\s*(.+)', line)
        if m:                      # 이 줄 앞의 공통 안내 문구는 페이지 아래에 따로 있다
            close(); out.clear(); head = m[1]
        elif line.startswith('■'):
            close(); out.append(f'<h3>{esc(line[1:].strip())}</h3>')
        elif num or dot:
            k = 'ol' if num else 'ul'
            if kind != k:
                close(); out.append(f'<{k}>'); kind = k
            out.append(f'<li>{esc((num or dot)[1])}</li>')
        else:
            close(); out.append(f'<p>{esc(line)}</p>')
    close()
    return head, '\n'.join(out)


def page(title, desc, image, url, up, body, cls):
    v = hashlib.sha256((ROOT / 'assets/style.css').read_bytes()).hexdigest()[:8]
    return f'''<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="theme-color" content="#50c3f5">
<meta property="og:type" content="website">
<meta property="og:site_name" content="피피백서">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:image" content="{BASE}{image}">
<meta property="og:url" content="{BASE}{url}">
<link rel="icon" href="{up}assets/icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Black+Han+Sans&family=Noto+Sans+KR:wght@400;700&display=swap">
<link rel="stylesheet" href="{up}assets/style.css?v={v}">
</head>
<body class="{cls}">
{body}
<footer>
<p>크래프트피피를 더욱 맛있게 즐기기 위한 백서!<br>재미를 위해 과장된 만화적 표현을 사용했습니다.</p>
<p><a href="{INSTA}">인스타그램 @craft_peepee</a></p>
</footer>
</body>
</html>
'''


def build():
    eps = load()
    anis = [e for e in eps if e.get('reel')]
    cards = '\n'.join(
        f'<li><a href="{e["no"]}/"><img src="episodes/{e["no"]}/cover.jpg" width="640" height="800" alt="">'
        f'<b>{e["no"]}화</b> <span>{esc(e["title"])}</span></a>'
        + (f'<a class="ani" href="{e["no"]}/ani/" aria-label="{e["no"]}화 애니로 보기">▶ 애니</a>' if e.get('reel') else '')
        + '</li>' for e in eps)
    pick = '<a class="btn" href="1/">웹툰으로 보기</a>'
    if anis:
        pick += f'<a class="btn alt" href="{anis[0]["no"]}/ani/">애니로 보기</a>'
    (ROOT / 'index.html').write_text(page(
        '피피백서', '맥주요정 피피가 알려 주는 맥주 이야기. 1화부터 순서대로 보세요.', 'episodes/1/1.jpg', '', '',
        f'''<header class="hero">
<div class="say">
<h1>피피백서</h1>
<p>맥주요정 피피가 알려 주는 맥주 이야기</p>
<div class="pick">{pick}</div>
</div>
<img class="pp" src="assets/peepee.png?v=2" width="961" height="1193" alt="두 팔을 벌린 피피">
</header>
<main>
<h2>전체 {len(eps)}화</h2>
<ol class="list">
{cards}
</ol>
</main>''', 'home'), 'utf-8')

    for i, e in enumerate(eps):
        episode(e, eps[i - 1] if i else None, eps[i + 1] if i + 1 < len(eps) else None, False)
        if e.get('reel'):
            episode(e, eps[i - 1] if i else None, eps[i + 1] if i + 1 < len(eps) else None, True)
    print(f'{len(eps)}화까지 만들었습니다.')


def episode(e, prev, nxt, ani):
    """한 화의 페이지. 웹툰은 /N/, 애니는 /N/ani/. 다음 화와 이전 화는 보던 방식으로 잇고, 애니가 없는 화는 웹툰으로 잇는다."""
    n, up = e['no'], '../../' if ani else '../'
    head, body = article(e['text'])

    def to(x):
        return f'{up}{x["no"]}/' + ('ani/' if ani and x.get('reel') else '')

    tabs = ''
    if e.get('reel'):
        here = ' aria-current="page"'
        tabs = (f'<nav class="tabs" aria-label="보는 방식"><a href="{up}{n}/"{"" if ani else here}>웹툰</a>'
                f'<a href="{up}{n}/ani/"{here if ani else ""}>애니</a></nav>\n')
    if ani:
        v = e['reel']
        show = (f'<div class="reel"><video controls playsinline preload="metadata" width="{v["w"]}" height="{v["h"]}" '
                f'poster="{up}episodes/{n}/reel.jpg?v={v["v"]}" src="{up}episodes/{n}/reel.mp4?v={v["v"]}" '
                f'aria-label="피피백서 {n}화 애니"></video></div>')
    else:
        show = '<div class="comic">\n' + '\n'.join(
            f'<img src="{up}episodes/{n}/{p}.jpg" width="1080" height="1350" alt="피피백서 {n}화 {p}쪽"'
            + (' loading="lazy"' if p > 2 else '') + '>' for p in range(1, e['pages'] + 1)) + '\n</div>'
    if nxt:
        end = (f'<a class="next" href="{to(nxt)}"><img src="{up}episodes/{nxt["no"]}/cover.jpg" width="640" height="800" alt="" loading="lazy">'
               f'<span><b>다음 화</b>{nxt["no"]}화. {esc(nxt["title"])}</span></a>')
    else:
        end = (f'<div class="wait"><p><b>여기까지가 최신 화입니다.</b><br>다음 화 소식은 인스타그램에서 알려 드립니다.</p>'
               f'<a class="btn" href="{INSTA}">인스타그램 보기</a></div>')
    links = (f'<a href="{to(prev)}">이전 화</a>' if prev else '') + f'<a href="{up}">전체 목록</a>'
    d = ROOT / str(n) / 'ani' if ani else ROOT / str(n)
    d.mkdir(parents=True, exist_ok=True)
    name = f'피피백서 {n}화. {e["title"]}' + (' (애니)' if ani else '')
    (d / 'index.html').write_text(page(
        name, head, f'episodes/{n}/1.jpg', f'{n}/' + ('ani/' if ani else ''), up,
        f'''<nav class="top"><a class="logo" href="{up}">피피백서</a><span>{n}화. {esc(e["title"])}</span></nav>
<main>
<h1 class="sr">{esc(name)}</h1>
{tabs}{show}
{end}
<article>
<h2>{esc(head)}</h2>
{body}
</article>
<nav class="more">{links}</nav>
</main>''', 'read'), 'utf-8')


if __name__ == '__main__':
    if sys.argv[1:2] == ['add']:
        add(*sys.argv[2:])
    if sys.argv[1:2] == ['reel']:
        reel(*sys.argv[2:])
    build()
