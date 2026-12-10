# ytkk-charts

프로젝터의 **YouTube 노래방** 앱이 받아 가는 TJ·금영 노래방 인기곡 목록입니다 (개인 사용).

- 매달 4일 오전 10시쯤 GitHub Actions가 `collect.py`로 TJ·금영 사이트의 인기곡을 모아 `charts.json`을 새로 만듭니다. (신곡은 아래 '신곡' — 매주)
- TV는 일주일에 한 번 `https://raw.githubusercontent.com/aceroms/ytkk-charts/main/charts.json`을 확인하고, 새 목록이면 "받을까요?"라고 물어봅니다.
- 목록 하나를 못 가져오면 그 목록은 지난 내용을 그대로 둡니다. 하나도 못 가져오면 Actions가 실패(빨간 표시)로 끝나고 `charts.json`은 바뀌지 않습니다.
- 같은 실행에서 `collect.py --extra`가 **TJ 곡 목록 자료에 빠진 번호**(예: 28000~28699번 일본 곡)를 TJ 사이트에서 하나씩 찾아 `extra.json`에 모읍니다. TV는 곡 목록을 확인할 때(일주일에 한 번) 이 파일도 받아서, 곡 목록에 없는 번호만 더합니다. 묻지 않아요.

## 신곡 (news.json, 2026-12-09 — 메아리만 씀)

- 매주 월요일 오전 10시 37분쯤 `collect.py --news`가 TJ 최신곡(`tjmedia.com/song/recent_song`)과 금영 이달의 신곡(`kysing.kr/latest/`, 10곡씩 여러 쪽)을 모아 `news.json`을 만들어요. 매달 4일 실행에서도 함께 해요.
- 목록마다 이달 신곡 전부(곡 번호가 큰 순). 그중 30곡을 고르는 건 메아리가 해요(인기곡에도 든 곡 → 부른 적 있는 가수 → 남는 자리는 부른 갈래 비율대로). 못 가져온 목록은 지난 `news.json` 그대로, 화면 모양은 `debug/tjnew.*`·`debug/kynew.*`.
- 인기곡 `charts.json`과 따로 둔 까닭: 기존 'YouTube 노래방' 앱은 `charts.json`이 바뀌면 받을지 물어봐요. 신곡을 거기 넣으면 매주 물어보게 돼요. 메아리는 `news.json`을 따로 받아 '신곡' 탭으로 보여 줘요(인기곡 TOP 100 에도 든 곡은 '인기 ○위').
- 손으로 신곡만 모으기: **Actions → 인기곡 모으기 → Run workflow → only: news**. 1~2분이면 끝나요(인기곡·빠진 번호는 안 함).

## 일본 곡 한국어 뜻 (ja.json, 2026-12-10 — 메아리 0.7.3~)

- 곡 목록(kirin765/norebang-data + `extra.json`)의 일본 곡(약 8천 곡, 메아리와 같은 규칙으로 고름)과 그 가수(약 2,600명)를 `ja.py`가 Gemini에 묶음으로 물어 `ja.json`을 만들어요. 곡마다 **뜻**(夜に駆ける → 밤을 달리다), **읽는 소리**(요루니 카케루, 한자 제목만), **쓰인 곳**(괄호 속 → 애니 '최애의 아이' OP), 가수마다 **한글 이름**(サカナクション → 사카낙션).
- 메아리는 곡 목록을 확인할 때 받아서 곡 줄 둘째 줄에 '뜻 · 쓰인 곳 · 가수 한글'을 보여 주고, 뜻·읽는 소리·가수 한글(과 그 초성)로도 찾아요. 못 받으면 지금처럼 원문만.
- 한자 제목은 사전 읽기(pykakasi)와 견줘서, 자음이 다르면 사전 읽기도 같이 남겨요(찾기에서 둘 다 됨).
- 키: 저장소 비밀값 `GEMINI_API_KEY` (Google AI Studio 프로젝트 **YTKK Charts**, 키 `ytkk-charts-actions-YYYYMM` — 메아리 앱 키와 따로).
- 매일 오후 6시 23분쯤 `.github/workflows/ja.yml`이 돌아요. 무료 한도(모델마다 하루 몇십 번)에 걸리면 그날은 거기까지, 다음 날 이어서. 다 만든 뒤에는 새 곡만 물어요(없으면 Gemini를 부르지 않음).
- **처음 한 번**: Actions → **일본 곡 한국어 뜻** → Run workflow → 무작위 표본 200곡이 `ja-sample.json`에 생겨요. 검토가 끝나면 `ja-fix.json`의 `"go"`를 `true`로 바꾸고, 그다음 실행부터 전부 만들어요.
- 틀린 뜻·읽기·이름은 `ja-fix.json`에 적으면 `ja.json`을 쓸 때 덮어써요 (`songs` = 번호 열쇠 → 고칠 칸, `artists` = 가수 이름 → 한글).
- 실행 기록의 `한국어 뜻 만들기` 단계에 '할 것: 가수 ○ · 곡 ○', 요청마다 모델·개수·걸린 시간, 끝에 남은 곡 수가 나와요. '키가 맞지 않아요'면 비밀값을 다시 넣어 주세요.

## 처음 한 번 (핸드폰으로도 돼요)

1. github.com 오른쪽 위 `+` → **New repository**
   - Repository name: `ytkk-charts`
   - **Public** (TV가 키 없이 받으려면 공개여야 해요. 곡 번호·제목·가수만 들어 있어요)
   - Create repository
2. 저장소 화면에서 **uploading an existing file** → `charts.json`, `collect.py`, `README.md` 올리기 → Commit changes
3. **Add file → Create new file**
   - 파일 이름 칸에 `.github/workflows/charts.yml` 그대로 입력 (슬래시를 넣으면 폴더가 만들어져요)
   - `charts.yml` 내용을 붙여 넣고 Commit changes
4. **Actions** 탭 → (처음이면 사용 허락 버튼) → 왼쪽 **인기곡 모으기** → **Run workflow**
   - 초록색 ✓: 성공. 실행 기록의 `TJ·금영 인기곡 모으기` 단계에서 목록마다 "성공 100곡 / 실패 — 이유"를 볼 수 있어요
   - 빨간색 ✗: 아래 '안 될 때' 참고
5. TV: 노래방 → 설정 → **인기곡 지금 확인** → "새 인기곡 목록이 있어요" → 받기

## 파일

| 파일 | 내용 |
|---|---|
| `charts.json` | TV가 받는 목록. 처음 파일은 앱에 들어 있던 11월 12일 목록과 같아요 (그래서 TV가 묻지 않아요) |
| `collect.py` | 모으는 프로그램 (Python + Playwright). 위쪽 `SOURCES`에 주소와 누를 탭 이름이 있어요 |
| `news.json` | (메아리) TJ·금영 이달의 신곡, 매주 월요일. 처음 실행 전에는 없어요 |
| `extra.json` | TJ 빠진 번호 목록 (`rows` 찾은 곡 · `none` 사이트에도 없던 번호와 확인한 날). 처음 실행 전에는 없어요 |
| `.github/workflows/charts.yml` | 자동 실행 설정 (매달 4일 모두 · 매주 월요일 신곡만) |
| `ja.py` · `.github/workflows/ja.yml` | (메아리) 일본 곡 한국어 뜻 만들기 · 매일 실행 |
| `ja.json` | (메아리) 일본 곡 뜻·읽는 소리·쓰인 곳 · 가수 한글. 표본 검토 전에는 없어요 |
| `ja-sample.json` · `ja-fix.json` | 검토용 표본 200곡 · 고침 파일(`go` = 전부 만들기) |
| `debug/` | 못 가져온 목록의 화면 모양 (목록.txt 요약 · .html · .jpg). 다 성공하면 없어져요 |

## charts.json 모양

```json
{
  "version": "2026-12-04",
  "label": "12월 4일",
  "lists": [
    { "id": "ky100", "title": "금영 인기 TOP 100", "kw": "금영 인기", "big": "100", "src": "금영",
      "sub": "금영 월간 인기곡", "c": ["#c93f27", "#fff4ef"], "br": "KY",
      "rows": [[55791, "나는 반딧불", "황가람"]] }
  ]
}
```

TV는 받기 전에 모양을 검사해요: version은 `YYYY-MM-DD`, 목록 1~12개, 목록마다 곡 5~200개, `br`은 `TJ`/`KY`, `src`는 `TJ`/`금영`, 색은 `#rrggbb` 두 개. 하나라도 어긋나면 받지 않고 지금 목록을 그대로 써요.

## 빠진 번호 (extra.json)

- 앱 곡 목록(kirin765/norebang-data)에서 TJ 번호가 100번마다 90곡보다 적은 곳을 빠진 곳으로 봐요. 지금은 일본 곡 번호대(25000~29999 · 52000~52999 · 68000~68999)만 찾아요 (`collect.py`의 `EXTRA_RANGES`).
- 처음에 아는 번호(26730·27121)로 사이트를 한 번 검색해 보고, 그때 사이트가 보낸 요청을 번호만 바꿔 다시 보내요. 번호 하나에 1초 안팎이라 처음엔 15~35분 걸려요. 35분이 넘으면 나머지는 다음 달에 이어서 해요.
- 사이트에도 없던 번호는 `none`에 날짜와 함께 두고 180일 동안 다시 찾지 않아요.
- 실행 기록의 `TJ 빠진 번호 모으기` 단계에 "찾아볼 빠진 번호 ○개 · 찾은 곡 ○곡"이 나와요. 실패하면 `debug/tjextra.txt`(사이트에서 본 요청·응답 요약)와 화면 모양이 남아요. AI에게 그 파일을 보여 주고 `collect.py`의 `TjNumber`를 고쳐 달라고 하세요.
- 이 단계가 실패해도 인기곡(`charts.json`)은 그대로 올라가요.

## 안 될 때

- **사이트가 GitHub 서버를 막는 경우**: 곡 목록을 모으는 다른 저장소(kirin765/norebang-data)도 가끔 이런 일이 있어 PC에서 모은다고 해요. 그럴 때는 Windows PC에서:
  ```
  pip install "playwright>=1.50"
  python -m playwright install chromium
  python collect.py
  ```
  만들어진 `charts.json`을 저장소에 다시 올리면(Upload files) 돼요.
- **'실패 — 탭을 못 찾음'**: 사이트의 탭 이름이 바뀐 거예요. `collect.py`의 `SOURCES`에서 이름을 화면에 보이는 글자로 고쳐요.
- **'○곡만 읽혔어요'·'○○ 목록과 똑같아요'**: 사이트 화면 모양이 바뀌었거나 탭이 안 눌린 거예요. 저장소의 `debug/목록.txt`(예: `debug/kyjp.txt`)에 그 화면에서 읽은 줄들이 남아 있어요. AI에게 그 파일을 보여 주고 `collect.py`를 고쳐 달라고 하세요.
- 공개 저장소에 60일 동안 아무 변화가 없으면 GitHub이 예약 실행을 멈출 수 있어요. 메일이 오면 Actions 탭에서 다시 켜 주세요.
