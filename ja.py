#!/usr/bin/env python3
"""일본 곡 한국어 뜻 — ja.json (메아리 0.7.3~)

노래방 곡 목록(kirin765/norebang-data + extra.json)의 일본 곡마다 Gemini 로
  ko   = 제목의 한국어 뜻 (夜に駆ける → 밤을 달리다, Lemon → 레몬)
  read = 한자 제목을 일본어로 읽은 소리 (夜に駆ける → 요루니 카케루)
  tie  = 괄호 속 쓰인 곳 (映画 'バクマン' OST → 영화 '바쿠만' OST)
가수마다
  ko   = 한국 팬들이 쓰는 한글 이름 (サカナクション → 사카낙션)
을 만들어 ja.json 에 모은다. (메아리 0.7.8~) 일본 곡이 다 끝나면 같은 실행이 이어서, 이름에 한글·가나·한자가 없는
다른 가수(MC THE MAX · DAY6 · Taylor Swift …)의 한글 이름(엠씨더맥스 · 데이식스 · 테일러 스위프트, 알려진 한국 이름이
따로 있으면 그것도 — BTS → 방탄소년단 · 비티에스)을 kart 에 모은다 (0.7.7 실기기: '엠씨더맥스'로 찾으면 안 나왔음). 메아리는 곡 목록을 확인할 때 받아서 곡 줄 둘째 줄에 보여 주고, 찾기에도 쓴다.

- 일본 곡은 메아리와 같은 규칙으로 고른다 (같은 곡 TJ·금영 합치기 → 글자 → 같은 1000번대의 다수).
- 가나만 있는 제목의 읽기는 메아리가 규칙으로 만들므로 read 는 한자가 든 제목만.
- 한자 제목은 사전 읽기(pykakasi)와 견줘 자음이 다르면 사전 읽기도 read2 로 남긴다 (찾기에서 둘 다 됨).
- 한 번에 SONG_BATCH 곡(가수는 ARTIST_BATCH 명)씩 묻는다. Gemini 무료 한도(모델마다 하루 몇십 번 · 분당 5번)에
  걸리면 그날은 거기까지 하고, 다음 실행(매일)에 이어서 한다. 이미 한 곡은 다시 묻지 않는다 (새 곡만).
- 처음엔 무작위 표본 SAMPLE_N 곡만 만들어 ja-sample.json 에 둔다. 사람이 검토하고 ja-fix.json 의 "go" 를 true 로
  바꾸면 다음 실행부터 전부 한다. 틀린 것은 ja-fix.json 에 적으면 ja.json 을 쓸 때 덮어쓴다.

실행: GEMINI_API_KEY=… python ja.py --auto      (표본이 없으면 표본, go 면 전부, 아니면 기다림)
      python ja.py --sample   (표본 다시) · python ja.py --full (go 와 상관없이 전부)
      python ja.py --stats    (Gemini 없이 일본 곡·가수 수만)
"""
import argparse
import datetime
import gzip
import json
import os
import pathlib
import random
import re
import sqlite3
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / 'ja.json'
SAMPLE = ROOT / 'ja-sample.json'
FIX = ROOT / 'ja-fix.json'
EXTRA = ROOT / 'extra.json'
NOREBANG = 'https://raw.githubusercontent.com/kirin765/norebang-data/'
API = os.environ.get('JA_API') or 'https://generativelanguage.googleapis.com/v1beta/'  # JA_API 는 시험용
KST = datetime.timezone(datetime.timedelta(hours=9))

SONG_BATCH = 250  # 한 번에 묻는 곡 수 (2026-12-10: 150 → 250 — 무료 한도가 하루 Flash 20번 안팎이라 요청 수를 줄임, 150곡 응답 45초 안팎)
ARTIST_BATCH = 250  # 한 번에 묻는 가수 수
KART_BATCH = 250  # (0.7.8) 다른 가수 한글 이름 — 한 번에 묻는 가수 수
SAMPLE_N = 200  # 표본 곡 수
SEED = 20261210  # 표본 고르기 (같은 곡 목록이면 같은 표본)
WAIT = float(os.environ.get('JA_WAIT') or 13)  # 요청 사이 쉬는 초 (무료 분당 5번, JA_WAIT 는 시험용)
RUN_MINUTES = 100  # 한 번 실행에서 묻는 시간 (하루 한도가 먼저 참 — 2026-12-10 40분에서 늘림: 한 번에 한도까지)
TIMEOUT = 420  # 요청 하나를 기다리는 초
MODELS = 2  # 쓰는 모델 수 (가장 새 Flash 부터. 같은 품질을 지키려고 둘까지만)
FALLBACK = ['gemini-3.8-flash', 'gemini-3.6-flash']  # 모델 목록을 못 읽었을 때


# ---------------------------------------------------------------------------
# 메아리 곡 찾기 엔진(src/shared/songs.js)과 같은 글자 정리 · 같은 곡 합치기 · 나라 나눔
# ---------------------------------------------------------------------------
RE_KANA = re.compile('[ぁ-ヿ]')
RE_HAN = re.compile('[一-鿿]')
RE_KO = re.compile('[가-힣]')
# 중국어에만 쓰는 글자 (songs.js RE_ZH 그대로)
RE_ZH = re.compile('[你她们們这這说說吗嗎呢吧啊么麼没沒为爱见过还让对时后现发问觉东车长门间关开边头样语谁讲谢话请认识议读买卖钱银铁错锋锁闪闭闻阳阴阵陈际难预领题风飞饭马鱼鸟龙机个乐伤梦听云飘泪烟恋亲丽别动场处备复够奋妈宁实宠岁岛师带帮广应弃张弹归录彻忆忧怀态总恶惊战报择换据无显晓术杀杂权杨杰极枪样桥检欢气汉测济浓涛满灭灵烧热牵犹狮环现电疯盖盘离种积稳穷笔简类紧红约级纪纯纸线练组细织终经结给络绝统继续绿缘罗职联脑脸艺节苏获营蓝虽补观规视觉计认记讨许论设证评词试诗话该误谈谊谱贝负财败货贵资赏赢赶跃轮软轻辉输达运进远连选遗释针钟锁长闷闹队陆险随隐顶顺须顾预领颜飞验鸡龟]')
HIDDEN = re.compile('[​-‏⁠﻿︎️]')
PAREN = re.compile(r'[(\[（【]')


def kata_to_hira(s):
    return ''.join(chr(ord(c) - 0x60) if 'ァ' <= c <= 'ヶ' else c for c in s)


def norm(s):
    s = re.sub('[^ㄱ-ㆎ]+', lambda m: unicodedata.normalize('NFKC', m.group(0)), str(s))
    s = kata_to_hira(s.lower())
    return ''.join(c for c in s if unicodedata.category(c)[0] in 'LN')


def base_title(s):
    t = str(s)
    for _ in range(4):
        n = re.sub(r'\s*[(\[（【][^()\[\]（）【】]*[)\]）】]', '', t)
        if n == t:
            break
        t = n
    t = re.sub(r'\s*[(\[（【].*$', '', t).strip()
    return t or str(s).strip()


def merge(rows):
    """rows = [('TJ'|'KY', 번호, 제목, 가수)] → 곡 목록 (TJ·금영 같은 곡은 하나로)"""
    by = {}
    out = []
    for br, num, title, artist in rows:
        brand = 'KY' if br in ('KY', 'K') else 'TJ'
        num = int(num or 0)
        title = HIDDEN.sub('', str(title or '')).strip()
        artist = HIDDEN.sub('', str(artist or '')).strip()
        if not title or not num:
            continue
        key = norm(base_title(title)) + '|' + norm(base_title(artist))
        s = by.get(key)
        if s is None:
            s = {'t': title, 'a': artist, 'tj': 0, 'ky': 0, 'nums': []}
            by[key] = s
            out.append(s)
        k2 = 'tj' if brand == 'TJ' else 'ky'
        if not s[k2]:
            s[k2] = num
        elif num != s[k2]:
            s[k2] = max(num, s[k2])
        nk = ('T' if brand == 'TJ' else 'K') + str(num)
        if nk not in s['nums']:
            s['nums'].append(nk)
        if brand == 'TJ':
            s['t'] = title
            s['a'] = artist
    # 나라: 글자로 확실한 것 먼저, 애매한 것은 같은 1000번대의 다수로
    bucket = {}

    def bkey(s):
        return 'T%d' % (s['tj'] // 1000) if s['tj'] else 'K%d' % (s['ky'] // 1000)

    for s in out:
        both = s['t'] + s['a']
        if RE_KANA.search(both):
            c = 'jp'
        elif RE_KO.search(both):
            c = 'ko'
        elif RE_HAN.search(both):
            c = 'zh' if RE_ZH.search(both) else '?han'
        else:
            c = '?en'
        s['c'] = c
        b = bucket.setdefault(bkey(s), {'ko': 0, 'jp': 0, 'zh': 0, 'en': 0})
        if c == '?en':
            b['en'] += 1
        elif c[0] != '?':
            b[c] += 1
    for s in out:
        if s['c'][0] != '?':
            continue
        b = bucket[bkey(s)]
        if s['c'] == '?han':
            s['c'] = 'zh' if b['zh'] > b['jp'] * 2 and RE_HAN.search(s['t']) and not re.match(r'^[\x20-\x7e]+$', s['a']) else 'jp'
        else:
            s['c'] = 'ko' if b['ko'] > b['en'] else 'jp' if b['jp'] > b['en'] else 'pop'
    for s in out:
        # 열쇠: 대표 번호(TJ 먼저) + 다른 번호들 — 메아리는 어느 번호로든 찾음
        main = 'T%d' % s['tj'] if s['tj'] else 'K%d' % s['ky']
        s['k'] = ' '.join([main] + [n for n in s['nums'] if n != main])
        s['bt'] = base_title(s['t'])
        s['ba'] = base_title(s['a'])
    return out


# ---------------------------------------------------------------------------
# 가나 → 한글 (songs.js kanaToHangul 그대로) · 자음 뼈대 (songs.js skel)
# ---------------------------------------------------------------------------
CHO = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ'
JUNG = 'ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ'
JONG = ['', 'ㄱ', 'ㄲ', 'ㄳ', 'ㄴ', 'ㄵ', 'ㄶ', 'ㄷ', 'ㄹ', 'ㄺ', 'ㄻ', 'ㄼ', 'ㄽ', 'ㄾ', 'ㄿ', 'ㅀ', 'ㅁ', 'ㅂ', 'ㅄ', 'ㅅ', 'ㅆ', 'ㅇ', 'ㅈ', 'ㅊ', 'ㅋ', 'ㅌ', 'ㅍ', 'ㅎ']
KANA_ROWS = {
    'あいうえお': ('ㅇ', 'ㅏㅣㅜㅔㅗ'), 'かきくけこ': ('ㅋ', 'ㅏㅣㅜㅔㅗ'), 'がぎぐげご': ('ㄱ', 'ㅏㅣㅜㅔㅗ'),
    'さしすせそ': ('ㅅ', 'ㅏㅣㅡㅔㅗ'), 'ざじずぜぞ': ('ㅈ', 'ㅏㅣㅡㅔㅗ'), 'たちつてと': ('ㅌㅊㅊㅌㅌ', 'ㅏㅣㅡㅔㅗ'),
    'だぢづでど': ('ㄷㅈㅈㄷㄷ', 'ㅏㅣㅡㅔㅗ'), 'なにぬねの': ('ㄴ', 'ㅏㅣㅜㅔㅗ'), 'はひふへほ': ('ㅎ', 'ㅏㅣㅜㅔㅗ'),
    'ばびぶべぼ': ('ㅂ', 'ㅏㅣㅜㅔㅗ'), 'ぱぴぷぺぽ': ('ㅍ', 'ㅏㅣㅜㅔㅗ'), 'まみむめも': ('ㅁ', 'ㅏㅣㅜㅔㅗ'),
    'やゆよ': ('ㅇ', 'ㅑㅠㅛ'), 'らりるれろ': ('ㄹ', 'ㅏㅣㅜㅔㅗ'), 'わゐゑを': ('ㅇ', 'ㅘㅣㅔㅗ'), 'ぁぃぅぇぉ': ('ㅇ', 'ㅏㅣㅜㅔㅗ'),
    'ゃゅょ': ('ㅇ', 'ㅑㅠㅛ'), 'ゎ': ('ㅇ', 'ㅘ'), 'ゔ': ('ㅂ', 'ㅜ'),
}
KANA = {}
for _row, (_c, _v) in KANA_ROWS.items():
    for _i, _k in enumerate(_row):
        KANA[_k] = (_c[_i] if len(_c) > 1 else _c, _v[_i])
YOON = {'ゃ': 'ㅑ', 'ゅ': 'ㅠ', 'ょ': 'ㅛ'}
YOON_J = {'ゃ': 'ㅏ', 'ゅ': 'ㅜ', 'ょ': 'ㅗ'}
SMALL_V = {'ぁ': 'ㅏ', 'ぃ': 'ㅣ', 'ぅ': 'ㅜ', 'ぇ': 'ㅔ', 'ぉ': 'ㅗ'}
W_V = {'ㅏ': 'ㅘ', 'ㅣ': 'ㅟ', 'ㅔ': 'ㅞ', 'ㅗ': 'ㅝ'}


def join(c, v, t=''):
    return chr(0xAC00 + CHO.index(c) * 588 + JUNG.index(v) * 28 + max(0, JONG.index(t or '')))


def split(ch):
    c = ord(ch) - 0xAC00
    return CHO[c // 588], JUNG[(c % 588) // 28], JONG[c % 28]


def kana_to_hangul(src):
    s = re.sub(r'[\s・·、。!?！？~〜「」『』"\'.,\-–—]', '', kata_to_hira(unicodedata.normalize('NFKC', str(src))))
    if not s or not re.fullmatch('[ぁ-ゖー]+', s):
        return ''
    syl = []
    i = 0
    while i < len(s):
        k = s[i]
        nx = s[i + 1] if i + 1 < len(s) else ''
        if k == 'ー':
            i += 1
            continue
        if k == 'ん':
            if syl and not syl[-1][2]:
                syl[-1][2] = 'ㄴ'
            else:
                syl.append(['ㅇ', 'ㅡ', 'ㄴ'])
            i += 1
            continue
        if k == 'っ':
            if syl and not syl[-1][2]:
                syl[-1][2] = 'ㅅ'
            i += 1
            continue
        if k not in KANA:
            return ''
        c, v = KANA[k]
        if nx in YOON and k in 'きぎしじちぢにひびぴみり':
            v = YOON_J[nx] if k in 'じちぢ' else YOON[nx]
            i += 1
        elif nx in SMALL_V:
            sv = SMALL_V[nx]
            if k in ('う', 'ゔ', 'ふ'):
                v = W_V.get(sv, sv)
            elif k in ('て', 'で'):
                v = 'ㅠ' if sv == 'ㅜ' else sv
            else:
                v = sv
            i += 1
        syl.append([c, v, ''])
        i += 1
    return ''.join(join(*x) for x in syl)


SK_CHO = {'ㄲ': 'ㄱ', 'ㅋ': 'ㄱ', 'ㄸ': 'ㄷ', 'ㅌ': 'ㄷ', 'ㅃ': 'ㅂ', 'ㅍ': 'ㅂ', 'ㅉ': 'ㅈ', 'ㅊ': 'ㅈ', 'ㅆ': 'ㅅ'}
SK_JONG = {'ㄱ': 'ㄱ', 'ㄲ': 'ㄱ', 'ㅋ': 'ㄱ', 'ㄴ': 'ㄴ', 'ㅇ': 'ㄴ', 'ㅁ': 'ㅁ', 'ㄹ': 'ㄹ', 'ㅂ': 'ㅂ', 'ㅍ': 'ㅂ'}


def skel(s):
    out = ''
    for ch in str(s or ''):
        if not ('가' <= ch <= '힣'):
            continue
        c, v, t = split(ch)
        if c == 'ㅎ' and v in 'ㅜㅘㅝㅞㅟㅚㅙ':
            out += 'ㅂ'
        elif c != 'ㅇ':
            out += SK_CHO.get(c, c)
        if t in SK_JONG:
            out += SK_JONG[t]
    return re.sub(r'(.)\1+', r'\1', out)


_KKS = None


def dict_read(bt):
    """한자 제목의 사전 읽기 (pykakasi) → 한글. 없으면 ''"""
    global _KKS
    if not RE_HAN.search(bt):
        return ''
    if _KKS is None:
        try:
            import pykakasi
            _KKS = pykakasi.kakasi()
        except ImportError:
            _KKS = False
    if not _KKS:
        return ''
    jp = re.sub(r'\s+[-–—]\s+[\x20-\x7e]+$', '', bt)  # 夜鷹 - Yodaka → 夜鷹
    return ''.join(h for h in (kana_to_hangul(x['hira']) for x in _KKS.convert(jp)) if h)


# ---------------------------------------------------------------------------
# 곡 목록 받기
# ---------------------------------------------------------------------------
def get(url, timeout=300):
    return urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'ytkk-charts'}), timeout=timeout).read()


def load_rows(log, db_path=None):
    if db_path:
        raw = pathlib.Path(db_path).read_bytes()
        ver = {'version': 'local'}
    else:
        ver = json.loads(get(NOREBANG + 'main/version.json', 60))
        url = str(ver.get('db_url', ''))
        if not url.startswith(NOREBANG):
            raise RuntimeError('곡 목록 주소가 예상과 달라요: ' + url[:120])
        raw = get(url)
    if raw[:2] == b'\x1f\x8b':
        raw = gzip.decompress(raw)
    rows = []
    with tempfile.TemporaryDirectory() as d:
        f = pathlib.Path(d) / 'songs.db'
        f.write_bytes(raw)
        con = sqlite3.connect(str(f))
        for b, n, t, a in con.execute('SELECT brand, number, title, artist FROM songs ORDER BY rowid'):
            b = str(b or '').upper()
            if b in ('TJ', 'KY') and n:
                try:
                    rows.append((b, int(n), str(t or ''), str(a or '')))
                except ValueError:
                    pass
        con.close()
    have = {r[0] + str(r[1]) for r in rows}
    extra = 0
    if EXTRA.exists():
        for r in json.loads(EXTRA.read_text(encoding='utf-8')).get('rows', []):
            b = 'KY' if r[0] == 'K' else 'TJ'
            if b + str(r[1]) not in have:
                rows.append((b, int(r[1]), r[2], r[3]))
                have.add(b + str(r[1]))
                extra += 1
    log.append('곡 목록 %s · %d줄 (빠진 번호 %d곡 더함)' % (ver.get('version'), len(rows), extra))
    return rows


def japanese(rows):
    songs = [s for s in merge(rows) if s['c'] == 'jp']
    artists = {}
    for s in songs:
        ba = s['ba']
        if not ba or RE_KO.search(ba):
            continue
        a = artists.setdefault(ba, {'n': ba, 's': []})
        if len(a['s']) < 2 and s['bt'] not in a['s']:
            a['s'].append(s['bt'])
    return songs, list(artists.values())


def latin_only(s):
    return bool(s) and not (RE_KO.search(s) or RE_KANA.search(s) or RE_HAN.search(s))


def others(rows, jnames):
    """(0.7.8) 이름에 한글·가나·한자가 없는 다른 가수 (일본 곡 가수 빼고) — 곡이 많은 가수부터.
    메아리는 가수를 norm(이름)으로 묶으므로 'MC THE MAX' · 'M.C THE MAX!' 는 한 가수 — 여기서도 하나로 묻는다"""
    jn = {norm(n) for n in jnames}
    by = {}
    for s in merge(rows):
        ba = s['ba']
        # 베트남어·태국어·러시아어 가수(라틴 확장 글자 너머)는 한국 사람이 한글로 찾지 않아 묻지 않음
        if not latin_only(ba) or any(c.isalpha() and ord(c) > 0x24F for c in ba):
            continue
        n = norm(ba)
        if not n or n in jn:
            continue
        a = by.get(n)
        if a is None:
            a = by[n] = {'n': ba, 's': [], 'c': 0, 'names': []}
        a['c'] += 1
        if ba not in a['names']:
            a['names'].append(ba)
        if len(a['s']) < 2 and s['bt'] not in a['s']:
            a['s'].append(s['bt'])
    return sorted(by.values(), key=lambda a: (-a['c'], a['n']))


# ---------------------------------------------------------------------------
# Gemini
# ---------------------------------------------------------------------------
SONG_PROMPT = """너는 J-POP·애니송을 잘 아는 번역가다. 한국의 노래방 앱에서 일본 노래 제목 아래에 작게 보여 줄 한국어 뜻과, 한국 사람이 한글로 그 곡을 찾을 때 쓸 읽는 소리를 만든다.

입력은 JSON 배열이다. 곡마다 k(열쇠), t(노래방 곡 목록의 제목 그대로 — 괄호 속은 쓰인 곳이나 설명), a(가수).
출력은 같은 순서로 곡마다 {"k", "ko", "read", "tie"} 하나씩. k 는 입력 그대로. 값은 모두 문자열이고, 모르면 지어내지 말고 "".

ko — 제목(괄호 앞 본제목)의 한국어 뜻
- 일본어 제목은 자연스러운 한국어로 번역한다. 한국에서 널리 쓰는 번역 제목이 있으면 그것을 쓴다. (夜に駆ける → 밤을 달리다, 新宝島 → 신보물섬, 残酷な天使のテーゼ → 잔혹한 천사의 테제, 小さな恋のうた → 작은 사랑의 노래)
- 말장난·지어낸 말·이름처럼 번역할 수 없으면 가장 가까운 풀이나 한글 표기. (サクラキミワタシ → 벚꽃 너 나, ケセラセラ → 케세라세라)
- 영어·로마자 제목은 한국 사람이 흔히 쓰는 한글 표기. (Lemon → 레몬, Pretender → 프리텐더, LOST CORNER → 로스트 코너, Bling-Bang-Bang-Born → 블링 뱅 뱅 본)
- 숫자·기호는 그대로 두고 한자 숫자는 숫자로. (M八七 → M87, 1991 → 1991)
- "일본어 - 영어" 꼴(夜鷹 - Yodaka)이면 일본어 쪽의 뜻.
- 가나·한자를 남기지 않는다.

read — 본제목을 일본어로 읽은 소리를 한글로. 본제목에 한자가 들어 있을 때만, 아니면 ""
- 이 노래에서 실제로 부르는 읽기를 쓴다 (本気 → 마지, 運命 을 さだめ 로 부르면 사다메). 확실하지 않으면 보통 읽기.
- 표기: か·た행은 ㅋ·ㅌ (카, 타), つ 는 츠, っ 는 앞 글자의 ㅅ받침, ん 은 앞 글자의 받침, 장음은 쓰지 않는다 (東京 → 토쿄), 낱말 사이는 띄운다. (夜に駆ける → 요루니 카케루, 新宝島 → 신타카라지마, 怪獣の花唄 → 카이쥬노 하나우타)
- 본제목에 섞인 영어·로마자는 뺀다.

tie — 괄호 속이 쓰인 곳(애니·영화·드라마·게임·CM·방송의 주제가·삽입곡)이면 한국어로, 아니면 ""
- 모양: 갈래 '작품' 쓰임. ((映画 'バクマン' OST) → 영화 '바쿠만' OST, (TVアニメ '推しの子' OP) → 애니 '최애의 아이' OP, (TVアニメ 'チ。 ―地球の運動について―' OST) → 애니 '지。 -지구의 운동에 대하여-' OST)
- 갈래는 애니 · 극장판 · 영화 · 드라마 · 게임 · 특촬 · 방송 · 기타 중에서 고른다. 작품 이름은 한국 정식 제목이 있으면 그것(시즌·부제까지 원문과 같은 것), 없으면 한글 표기.
- CM 은 갈래 자리에 회사 이름: (資生堂 'ANESSA' CM) → 시세이도 '아네사' CM, ('SoftBank music project' CM) → 소프트뱅크 CM. 'CM' 을 두 번 쓰지 않는다.
- 쓰임은 원문에 있는 것만 짧게 (OP · ED · OST · 주제가 · 삽입곡 · 테마곡).
- feat·ver·remix·가수 이름·다른 언어 제목 같은 괄호는 ""."""

ARTIST_PROMPT = """너는 J-POP·애니송을 잘 아는 사람이다. 한국의 노래방 앱에서 일본 가수 이름 옆에 보여 주고, 한국 사람이 한글로 찾을 때 쓸 한글 이름을 만든다.

입력은 JSON 배열이다. 가수마다 n(노래방 곡 목록의 가수 이름 그대로), s(그 가수의 곡 제목 한두 개 — 누구인지 가리는 데만 쓴다).
출력은 같은 순서로 {"n", "ko"} 하나씩. n 은 입력 그대로.

ko — 한국 팬들이 흔히 쓰는 한글 이름
- 예: YOASOBI → 요아소비, サカナクション → 사카낙션, 米津玄師 → 요네즈 켄시, 宇多田ヒカル → 우타다 히카루, Mrs. GREEN APPLE → 미세스 그린 애플, King Gnu → 킹누, Official髭男dism → 오피셜히게단디즘, あいみょん → 아이묭, ツキ → 츠키, MONGOL800 → 몽골800
- 사람 이름은 일본어 읽기대로 성 이름 순서 (米津玄師 → 요네즈 켄시). 여럿이면 원래 구분자 그대로 (米津玄師 & 宇多田ヒカル → 요네즈 켄시 & 우타다 히카루).
- 가나·한자·로마자를 남기지 않는다 (숫자는 그대로).
- 읽기를 모르는 이름은 ""."""

KART_PROMPT = """너는 한국 가요와 팝송을 잘 아는 사람이다. 한국의 노래방 앱에서 가수 이름이 영어·로마자로만 적혀 있어 한글로 찾으면 안 나온다. 한국 사람이 그 가수를 한글로 찾을 때 쓰는 이름을 만든다.

입력은 JSON 배열이다. 가수마다 n(노래방 곡 목록의 가수 이름 그대로), s(그 가수의 곡 제목 한두 개 — 누구인지 가리는 데만 쓴다).
출력은 같은 순서로 {"n", "ko"} 하나씩. n 은 입력 그대로. ko 는 한글 이름 배열 (많아야 셋, 한국에서 가장 흔히 쓰는 것을 맨 앞에).

ko — 한국 사람이 그 가수를 부르는 한글 이름
- 한국 가수·그룹은 한국에서 쓰는 이름. 영어 이름과 따로 널리 알려진 한국 이름이 있으면 그것을 맨 앞에, 영어 이름을 읽은 소리를 그다음에.
  (MC THE MAX → 엠씨더맥스, DAY6 → 데이식스, 10CM → 십센치, K.Will → 케이윌, AKMU → 악뮤 · 악동뮤지션, BTS → 방탄소년단 · 비티에스, god → 지오디, SEVENTEEN → 세븐틴, IU → 아이유, NCT DREAM → 엔시티 드림, (G)I-DLE → 아이들 · 여자아이들)
- 외국 가수는 한국에서 흔히 쓰는 한글 표기. (Taylor Swift → 테일러 스위프트, Beatles → 비틀즈, Ed Sheeran → 에드 시런, Maroon 5 → 마룬 파이브 · 마룬5, Queen → 퀸)
- 숫자는 한국에서 부르는 대로 (2AM → 투에이엠, 4MEN → 포맨, 10CM → 십센치). 숫자를 그대로 쓰는 게 흔하면 그것도 (마룬5).
- 여럿이면 원래 구분자 그대로 (A & B → 에이 & 비). feat·with·vs 는 그대로 둬도 된다.
- 영어 알파벳을 남기지 않는다.
- 누구인지 모르거나 읽기가 애매한 한두 글자 이름(M, J, T)은 곡 제목으로 누구인지 알 때만, 모르면 []."""


class Quota(Exception):
    pass


class BadKey(Exception):
    pass


class Gemini:
    def __init__(self, key, log):
        self.key = key
        self.log = log
        self.models = []
        self.dead = set()
        self.last = 0.0
        self.calls = 0
        self.used = {}

    def _req(self, method, path, body=None, timeout=60):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(API + path, data=data, method=method,
                                     headers={'content-type': 'application/json', 'x-goog-api-key': self.key})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode('utf-8', 'replace')

    def pick_models(self):
        st, txt = self._req('GET', 'models?pageSize=1000')
        if st in (400, 401, 403):
            raise BadKey('키가 맞지 않아요 (응답 %d) — 저장소 비밀값 GEMINI_API_KEY 를 확인해 주세요' % st)
        found = []
        if st == 200:
            for m in json.loads(txt).get('models', []):
                name = str(m.get('name', '')).replace('models/', '')
                mm = re.fullmatch(r'gemini-(\d+(?:\.\d+)?)-flash', name)
                if mm and 'generateContent' in m.get('supportedGenerationMethods', []):
                    found.append((float(mm.group(1)), name))
        found.sort(reverse=True)
        self.models = [n for _, n in found][:MODELS] or FALLBACK[:MODELS]
        self.log.append('모델: ' + ' → '.join(self.models) + ('' if found else ' (목록을 못 읽어 기본값)'))

    def ask(self, prompt, items, schema):
        """items(JSON 배열)를 물어 배열로 받는다. 모든 모델이 오늘 한도면 Quota"""
        body = {
            'systemInstruction': {'parts': [{'text': prompt}]},
            'contents': [{'role': 'user', 'parts': [{'text': json.dumps(items, ensure_ascii=False)}]}],
            'generationConfig': {'responseMimeType': 'application/json', 'responseSchema': schema},  # Gemini 3 은 온도 기본값(1.0) 권장
        }
        for model in self.models:
            if model in self.dead:
                continue
            tries = 0
            while True:
                wait = WAIT - (time.time() - self.last)
                if wait > 0:
                    time.sleep(wait)
                self.last = time.time()
                self.calls += 1
                t0 = time.time()
                try:
                    st, txt = self._req('POST', 'models/%s:generateContent' % model, body, TIMEOUT)
                except Exception as e:  # 시간 초과 · 끊김
                    st, txt = 0, str(e)
                took = time.time() - t0
                if st == 200:
                    out = self._parse(txt)
                    if out is not None:
                        self.used[model] = self.used.get(model, 0) + 1
                        self.log.append('  %s · %d개 → %d개 · %.0f초' % (model, len(items), len(out), took))
                        return out, model
                    self.log.append('  %s · 답을 못 읽음 (%.0f초): %s' % (model, took, txt[:200].replace('\n', ' ')))
                    tries += 1
                    if tries >= 2:
                        return [], model
                    continue
                if st == 404:
                    self.log.append('  %s · 없는 모델' % model)
                    self.dead.add(model)
                    break
                if st in (401, 403) or (st == 400 and 'API key' in txt):
                    raise BadKey('키가 맞지 않아요 (응답 %d) — 저장소 비밀값 GEMINI_API_KEY 를 확인해 주세요' % st)
                if st == 429:
                    per_day = 'PerDay' in txt or 'per day' in txt.lower()
                    m = re.search(r'"retryDelay":\s*"(\d+)', txt)
                    delay = int(m.group(1)) if m else 60
                    if per_day or delay > 120 or tries >= 3:
                        self.log.append('  %s · 오늘 한도 (응답 429)' % model)
                        self.dead.add(model)
                        break
                    self.log.append('  %s · 분당 한도, %d초 쉼' % (model, delay + 2))
                    time.sleep(delay + 2)
                    tries += 1
                    continue
                if st == 400 and 'thinking' in txt.lower() and body['generationConfig'].get('thinkingConfig'):
                    del body['generationConfig']['thinkingConfig']
                    continue
                self.log.append('  %s · 응답 %s (%.0f초): %s' % (model, st, took, txt[:200].replace('\n', ' ')))
                tries += 1
                if tries >= 3:
                    return [], model
                time.sleep(20)
        raise Quota('모든 모델이 오늘 한도예요')

    @staticmethod
    def _parse(txt):
        try:
            j = json.loads(txt)
            parts = j['candidates'][0]['content']['parts']
            text = ''.join(p.get('text', '') for p in parts if not p.get('thought'))
            out = json.loads(text)
            return out if isinstance(out, list) else None
        except Exception:
            return None


SONG_SCHEMA = {'type': 'ARRAY', 'items': {'type': 'OBJECT', 'properties': {
    'k': {'type': 'STRING'}, 'ko': {'type': 'STRING'}, 'read': {'type': 'STRING'}, 'tie': {'type': 'STRING'}},
    'required': ['k', 'ko', 'read', 'tie'], 'propertyOrdering': ['k', 'ko', 'read', 'tie']}}
KART_SCHEMA = {'type': 'ARRAY', 'items': {'type': 'OBJECT', 'properties': {
    'n': {'type': 'STRING'}, 'ko': {'type': 'ARRAY', 'items': {'type': 'STRING'}}}, 'required': ['n', 'ko'], 'propertyOrdering': ['n', 'ko']}}
ARTIST_SCHEMA = {'type': 'ARRAY', 'items': {'type': 'OBJECT', 'properties': {
    'n': {'type': 'STRING'}, 'ko': {'type': 'STRING'}}, 'required': ['n', 'ko'], 'propertyOrdering': ['n', 'ko']}}


def clean(v, n=80):
    v = re.sub(r'\s+', ' ', str(v or '')).strip()
    return v[:n]


def tidy_song(s, r):
    """Gemini 답 하나를 검사해 [ko, read, tie, read2]"""
    ko = clean(r.get('ko'))
    read = clean(r.get('read'))
    tie = clean(r.get('tie'))
    if RE_KANA.search(ko) or RE_HAN.search(ko) or ko == s['bt'] or not re.search(r'[가-힣0-9]', ko):
        ko = ''
    if not RE_HAN.search(s['bt']) or not re.fullmatch(r'[가-힣 ]+', read):
        read = ''
    if not PAREN.search(s['t']) or RE_KANA.search(tie) or RE_HAN.search(tie) or not RE_KO.search(tie):
        tie = ''
    d = dict_read(s['bt'])
    read2 = d if d and read and skel(d) != skel(read) else (d if d and not read else '')
    return [ko, read, tie, read2]


def tidy_artist(r):
    ko = clean(r.get('ko'))
    # 'feat.'·'with'·'vs' 같은 이음말은 영어 그대로 둬도 됨 (표본에서 'OSTER project feat.初音ミク' 7명이 빈칸이었음)
    bare = re.sub(r'(?i)\b(feat|ft|with|vs)\b\.?', '', ko)
    if RE_KANA.search(ko) or RE_HAN.search(ko) or not RE_KO.search(ko) or re.search('[A-Za-z]', bare):
        ko = ''
    return ko


def tidy_kart(r):
    """(0.7.8) 다른 가수 한글 이름 — 한글이 있고 가나·한자·영어 알파벳이 없는 것만, 같은 이름(띄어쓰기만 다름)은 하나, 많아야 셋"""
    out = []
    vals = r.get('ko') if isinstance(r, dict) else r
    if isinstance(vals, str):
        vals = [vals]
    for v in vals or []:
        ko = clean(v, 60)
        bare = re.sub(r'(?i)\b(feat|ft|with|vs)\b\.?', '', ko)
        if not ko or RE_KANA.search(ko) or RE_HAN.search(ko) or not RE_KO.search(ko) or re.search('[A-Za-z]', bare):
            continue
        if any(norm(x) == norm(ko) for x in out):
            continue
        out.append(ko)
        if len(out) >= 3:
            break
    return out


def ask_kart(gem, batch, log):
    out, model = gem.ask(KART_PROMPT, [{'n': a['n'], 's': a['s']} for a in batch], KART_SCHEMA)
    names = {a['n'] for a in batch}
    got = {}
    for r in out:
        if isinstance(r, dict) and r.get('n') in names and r['n'] not in got:
            got[r['n']] = tidy_kart(r)
    if len(got) < len(batch):
        log.append('  답이 빠진 가수 %d명 (다음에 다시)' % (len(batch) - len(got)))
    return got, model


def ask_songs(gem, batch, log):
    out, model = gem.ask(SONG_PROMPT, [{'k': s['k'], 't': s['t'], 'a': s['a']} for s in batch], SONG_SCHEMA)
    by = {s['k']: s for s in batch}
    got = {}
    for r in out:
        if isinstance(r, dict) and r.get('k') in by and r['k'] not in got:
            got[r['k']] = tidy_song(by[r['k']], r)
    if len(got) < len(batch):
        log.append('  답이 빠진 곡 %d개 (다음에 다시)' % (len(batch) - len(got)))
    return got, model


def ask_artists(gem, batch, log):
    out, model = gem.ask(ARTIST_PROMPT, [{'n': a['n'], 's': a['s']} for a in batch], ARTIST_SCHEMA)
    names = {a['n'] for a in batch}
    got = {}
    for r in out:
        if isinstance(r, dict) and r.get('n') in names and r['n'] not in got:
            got[r['n']] = tidy_artist(r)
    if len(got) < len(batch):
        log.append('  답이 빠진 가수 %d명 (다음에 다시)' % (len(batch) - len(got)))
    return got, model


# ---------------------------------------------------------------------------
# 파일
# ---------------------------------------------------------------------------
def now_kst():
    return datetime.datetime.now(KST)


def read_json(p, empty):
    try:
        return json.loads(p.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return empty


def load_state():
    """지금까지 만든 것: {열쇠: [ko, read, tie, read2]}, {가수: ko}, (0.7.8) {다른 가수: [한글 이름…]}"""
    j = read_json(OUT, {})
    songs = {r[0]: r[1:5] for r in j.get('songs', [])}
    artists = {r[0]: r[1] for r in j.get('artists', [])}
    kart = {r[0]: list(r[1:]) for r in j.get('kart', []) if r}
    return songs, artists, kart


def kart_fixes():
    """ja-fix.json 의 kart: {가수: 한글 이름 또는 [이름…]} — 묻기 전에도 ja.json 에 들어감 (Claude 가 먼저 적어 둔 것 포함)"""
    out = {}
    for n, v in (read_json(FIX, {}).get('kart', {}) or {}).items():
        out[n] = tidy_kart({'ko': v})
    return out


def write_out(songs, artists, total, log, kart=None):
    """ja.json 쓰기 (고침 파일을 덮어씀). 바뀐 것이 없으면 그대로"""
    fix = read_json(FIX, {})
    fs = fix.get('songs', {}) or {}
    fa = fix.get('artists', {}) or {}
    rows = []
    for k in sorted(songs, key=lambda x: (x[0], int(x.split()[0][1:]))):
        v = list(songs[k])
        for one in k.split():
            f = fs.get(one)
            if f:
                for i, name in enumerate(['ko', 'read', 'tie', 'read2']):
                    if name in f:
                        v[i] = f[name]
        rows.append([k] + v)
    arts = [[n, fa.get(n, ko)] for n, ko in sorted(artists.items())]
    old = read_json(OUT, {})
    km = dict(kart if kart is not None else {r[0]: list(r[1:]) for r in old.get('kart', []) if r})
    km.update(kart_fixes())
    karts = [[n] + v for n, v in sorted(km.items()) if v]
    if old.get('songs') == rows and old.get('artists') == arts and old.get('kart', []) == karts:
        return False
    out = {
        'version': now_kst().strftime('%Y-%m-%d %H:%M'),
        'v': 1,
        'note': '일본 곡 한국어 뜻 (메아리). songs = [번호 열쇠(T TJ · K 금영, 띄어 여럿), 뜻, 읽는 소리, 쓰인 곳, 사전 읽기], artists = [가수, 한글 이름], kart = [영어·로마자 이름 가수, 한글 이름, 다른 한글 이름…] (0.7.8~)',
        'total': total,
        'songs': rows,
        'artists': arts,
        'kart': karts,
    }
    tmp = OUT.with_suffix('.tmp')
    tmp.write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    tmp.replace(OUT)
    return True


def run_sample(gem, songs, artists, log):
    rnd = random.Random(SEED)
    pick = sorted(rnd.sample(songs, min(SAMPLE_N, len(songs))), key=lambda s: s['k'])
    names = []
    for s in pick:
        if s['ba'] and not RE_KO.search(s['ba']) and s['ba'] not in names:
            names.append(s['ba'])
    amap = {a['n']: a for a in artists}
    pa = [amap[n] for n in names if n in amap]
    log.append('표본: 곡 %d · 가수 %d' % (len(pick), len(pa)))
    res_s, res_a, models = {}, {}, set()
    for i in range(0, len(pick), SONG_BATCH):
        got, m = ask_songs(gem, pick[i:i + SONG_BATCH], log)
        res_s.update(got)
        models.add(m)
    for i in range(0, len(pa), ARTIST_BATCH):
        got, m = ask_artists(gem, pa[i:i + ARTIST_BATCH], log)
        res_a.update(got)
        models.add(m)
    out = {
        'version': now_kst().strftime('%Y-%m-%d %H:%M'),
        'seed': SEED,
        'models': sorted(models),
        'note': '검토용 표본. dict = 사전(pykakasi) 읽기, diff = 사전 읽기와 자음이 다름',
        'songs': [dict(k=s['k'], t=s['t'], a=s['a'], ko=v[0], read=v[1], tie=v[2], dict=dict_read(s['bt']),
                       diff=bool(v[3] and v[1])) for s in pick for v in [res_s.get(s['k'])] if v],
        'missing': [s['k'] for s in pick if s['k'] not in res_s],
        'artists': [dict(n=a['n'], s=a['s'], ko=res_a[a['n']]) for a in pa if a['n'] in res_a],
    }
    SAMPLE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    log.append('ja-sample.json 저장: 곡 %d · 가수 %d · 빠짐 %d' % (len(out['songs']), len(out['artists']), len(out['missing'])))


def run_full(gem, songs, artists, log, kart_todo=None):
    done_s, done_a, done_k = load_state()
    # 표본에서 만든 것도 쓴다 (같은 물음)
    smp = read_json(SAMPLE, {})
    for r in smp.get('songs', []):
        if r['k'] not in done_s:
            s = {'t': r['t'], 'bt': base_title(r['t'])}
            done_s[r['k']] = tidy_song(s, r)
    for r in smp.get('artists', []):
        if tidy_artist(r):  # 빈칸이었던 가수는 다시 묻는다
            done_a.setdefault(r['n'], tidy_artist(r))
    have = set()
    for k in done_s:
        have.update(k.split())
    todo_a = [a for a in artists if a['n'] not in done_a]
    todo_s = [s for s in songs if not any(n in have for n in s['k'].split())]
    kart_todo = kart_todo or []
    fixed_k = kart_fixes()
    todo_k = [a for a in kart_todo if a['n'] not in done_k and a['n'] not in fixed_k]
    log.append('할 것: 가수 %d / %d · 곡 %d / %d · 다른 가수 한글 이름 %d / %d' % (
        len(todo_a), len(artists), len(todo_s), len(songs), len(todo_k), len(kart_todo)))
    end = time.time() + RUN_MINUTES * 60
    total = {'songs': len(songs), 'artists': len(artists), 'kart': len(kart_todo)}

    def out():
        return write_out(done_s, done_a, total, log, done_k)

    try:
        for todo, size, fn, done in ((todo_a, ARTIST_BATCH, ask_artists, done_a), (todo_s, SONG_BATCH, ask_songs, done_s),
                                     (todo_k, KART_BATCH, ask_kart, done_k)):
            if fn is ask_kart:
                got_n = set(' '.join(done_s).split())
                if any(a['n'] not in done_a for a in artists) or any(not any(n in got_n for n in s['k'].split()) for s in songs):
                    break  # (0.7.8) 다른 가수 이름은 일본 곡이 다 끝난 뒤에 (무료 한도를 같은 프로젝트에서 나눠 씀)
            i = 0
            fails = 0
            while i < len(todo) and time.time() < end:
                batch = todo[i:i + size]
                got, _ = fn(gem, batch, log)
                if not got:
                    fails += 1
                    if fails >= 3:
                        log.append('  세 번 연달아 답이 없어 멈춤')
                        break
                    size = max(20, size // 2)
                    continue
                fails = 0
                for k, v in got.items():
                    done[k] = v
                i += len(batch)
                out()
    except Quota as e:
        log.append(str(e) + ' — 다음 실행에 이어서 해요')
    out()
    have = set(' '.join(done_s).split())
    left_s = sum(1 for s in songs if not any(n in have for n in s['k'].split()))
    log.append('ja.json: 곡 %d (남은 곡 %d) · 가수 %d (남은 가수 %d) · 다른 가수 한글 이름 %d (남은 %d, 빈칸 %d)' % (
        len(done_s), left_s, len(done_a), sum(1 for a in artists if a['n'] not in done_a),
        len(done_k) + len(fixed_k), sum(1 for a in kart_todo if a['n'] not in done_k and a['n'] not in fixed_k),
        sum(1 for v in done_k.values() if not v)))


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group()
    g.add_argument('--auto', action='store_true')
    g.add_argument('--sample', action='store_true')
    g.add_argument('--full', action='store_true')
    g.add_argument('--stats', action='store_true')
    ap.add_argument('--db', help='곡 목록 파일 (시험용, 없으면 kirin765 최신판을 받음)')
    a = ap.parse_args()
    log = []
    try:
        rows = load_rows(log, a.db)
        songs, artists = japanese(rows)
        kart_todo = others(rows, [a['n'] for a in artists])
        kanji = sum(1 for s in songs if RE_HAN.search(s['bt']))
        log.append('일본 곡 %d (한자 제목 %d · 괄호 %d) · 가수 %d · 영어·로마자 이름의 다른 가수 %d' % (
            len(songs), kanji, sum(1 for s in songs if PAREN.search(s['t'])), len(artists), len(kart_todo)))
        if a.stats:
            return 0
        mode = 'sample' if a.sample else 'full' if a.full else 'auto'
        if mode == 'auto':
            if not SAMPLE.exists():
                mode = 'sample'
            elif read_json(FIX, {}).get('go'):
                mode = 'full'
            else:
                log.append('표본(ja-sample.json) 검토를 기다리는 중 — 검토가 끝나면 ja-fix.json 의 "go" 를 true 로')
                return 0
        key = os.environ.get('GEMINI_API_KEY', '').strip()
        if not key:
            log.append('GEMINI_API_KEY 비밀값이 없어요 — 저장소 Settings → Secrets and variables → Actions')
            return 0 if os.environ.get('JA_TRIGGER') == 'schedule' else 1
        gem = Gemini(key, log)
        gem.pick_models()
        if mode == 'sample':
            run_sample(gem, songs, artists, log)
        else:
            run_full(gem, songs, artists, log, kart_todo)
        log.append('Gemini 요청 %d번 (%s)' % (gem.calls, ', '.join('%s %d' % kv for kv in gem.used.items()) or '성공 없음'))
        return 0
    except BadKey as e:
        log.append(str(e))
        return 1
    finally:
        print('\n'.join(log))


if __name__ == '__main__':
    sys.exit(main())
