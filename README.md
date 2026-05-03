# SSAFY Manual Login Session Check

This PoC verifies and extracts limited SSAFY page data from a Playwright browser session that the user logs into manually.

It does not store SSAFY ID/PASSWORD, read credentials from `.env`, save cookies, or save Playwright session state.

## Run

```powershell
python -m pip install playwright
python -m playwright install chromium
python ssafy_manual_login_check.py
```

When Chromium opens, log in to SSAFY directly in the browser. After login finishes, press Enter in the terminal. The script then checks and extracts these pages:

- `notice`: `/edu/board/notice/list.do`
- `academic_rule`: `/edu/board/rule/list.do`
- `quest_evaluation`: `/edu/lectureroom/questevaluation/questEvaluationList.do`
- `grade_status`: `/edu/mycampus/gradestatus/gradeStatusList.do`

## Outputs

The script writes:

- `outputs/requested_data.json`
- `outputs/summary.json`
- `outputs/debug_log.json`
- per-page HTML files
- per-page screenshots

`outputs/`, `*.png`, `*.html`, and `.env` are ignored by git because saved HTML/JSON can contain personal information.

## Extraction Behavior

## HTML Analysis Notes

The extraction logic is based on the latest saved HTML files in `outputs/`.

- Notice list: rows are in `table.default-tbl tbody tr`; titles use `td.link a[onclick*=fnDetail]`; detail navigation is JavaScript `fnDetail('<brdItmSeq>')`, so the script clicks the matching anchor in Playwright.
- Academic rules: rows are in `table.accordian-list.no-script-rule.each-script`; section titles use `a.faq-title`; each answer is the following `tr.reply .faq-desc`, which often contains image-only rule content.
- Quest/evaluation: data is present in the HTML, not an iframe; each item is an `li` containing `.mql-infor`, with title in `.mql-tt .tit`, category in `.quest-cate-q` or `.quest-cate-t`, and score/result in `.result-pass`, `.result-fail`, and `.txt-score`.
- Grade status: data is present in the HTML, not an iframe; evaluation sections use `.section-header-wrap` followed by `.evaluation-list-table table tbody tr`.

For normal pages, the script extracts visible tables, links, images, repeated list/card/row blocks, and major text blocks. Fallback whole-page text is used only when no table, detail page, or structured block can be extracted.

For notice-like list pages, the script finds same-domain detail candidates from `href`, `onclick`, and `data-*` attributes, then follows or clicks at most 5 detail pages. It extracts each detail page's title, content, images, attached links, and detail URL. External-domain links are not followed.

For the academic rules page, the script searches for accordion/toggle candidates using `a`, `button`, `role=button`, `aria-expanded`, `onclick`, and class-name fallback selectors such as `toggle`, `accordion`, `fold`, `view`, and `detail`. It prioritizes the known academic-rule section labels, clicks at most 20 candidates with a short delay, compares body text length before/after clicking, and stores the clicked element's surrounding DOM as `title`, `content`, `tables`, `images`, and `links`.

For Quest/evaluation and grade-status pages, the script uses tables first, then repeated blocks such as `ul/li`, `dl/dt/dd`, `div[class*=list]`, `div[class*=table]`, `div[class*=row]`, `div[class*=card]`, and grouped inline text.

`outputs/debug_log.json` records the guessed page type, counts for links/tables/images/buttons/click targets, selector candidates, clicked elements, extracted entry titles, detail URLs, fallback usage, and selector or function-level errors. Extraction errors do not stop the full run.

## Options

```powershell
python ssafy_manual_login_check.py --base-url https://edu.ssafy.com --keep-open
```

- `--base-url`: override the SSAFY base URL.
- `--login-url`: override the login page URL.
- `--outputs-dir`: change the output directory.
- `--keep-open`: keep the browser open after extraction.

## Success And Failure Criteria

Success means the page did not redirect to login, did not show access-denied/session-expired text, and had non-empty body text.

Failure means login redirect, access denied, empty page, lost session, or extraction exception. Extraction failures do not stop the full run; they are recorded in `outputs/summary.json` and `outputs/debug_log.json`.

## MVP Web App

The repo now includes a Vue + Django MVP for inSSa.

### 운영 구조

inSSa는 세 가지 사용자 흐름을 가진다.

1. 일반 사용자

- 회원가입/로그인 후 공지/일정/캘린더를 바로 사용한다.
- Extension 설치 없이 서비스 사용이 가능하다.
- 공통 공지/일정 데이터는 관리자가 업로드한 데이터를 기반으로 제공된다.
- 개인 평가 상태는 직접 입력 방식으로 시작한다.

2. 관리자

- 로컬 환경에서 SSAFY 데이터를 수집한다.
- `outputs/normalized_data.json`을 서버에 업로드한다.
- 업로드된 공통 데이터는 전체 사용자에게 제공된다.
- 서버에서 SSAFY 로그인이나 크롤링을 수행하지 않는다.

3. 고급 사용자

- Chrome Extension을 선택적으로 설치한다.
- 사용자가 직접 로그인한 SSAFY 페이지의 DOM에서 개인 데이터를 추출한다.
- ID/PASSWORD, 쿠키, 세션은 저장하지 않는다.
- Extension은 필수가 아니라 고급 사용자용 선택 기능이다.

### 왜 서버 자동 크롤링을 하지 않는가

- SSAFY는 로그인 기반 서비스이므로 서버 자동 크롤링을 하려면 사용자 ID/PASSWORD 또는 세션 쿠키 저장이 필요해진다.
- 이는 보안상 위험하고 서비스 책임 범위가 커진다.
- 개인 점수/평가/교육현황은 민감 데이터이므로 서버가 직접 접근하지 않는다.
- 서버는 SSAFY ID/PASSWORD를 저장하지 않는다.
- 서버는 SSAFY 세션 쿠키를 저장하지 않는다.
- 서버는 사용자를 대신해 SSAFY에 로그인하지 않는다.
- 공통 데이터는 관리자 수집 후 업로드한다.
- 개인 데이터는 사용자 직접 입력 또는 선택형 Extension으로 처리한다.

### Backend

```powershell
python -m pip install django djangorestframework django-cors-headers openai
python manage.py migrate
python manage.py import_ssafy_data --clear
python manage.py runserver 127.0.0.1:8010
```

`import_ssafy_data` imports `outputs/normalized_data.json` into:

- schedules from `calendar_candidates`
- notices from `notices`
- rules from `rules`
- evaluations from `evaluations`
- AI documents from `ai_documents`

The crawler is not attached to the web app. It remains a separate manual-login PoC and data import source only.

### Frontend

```powershell
npm.cmd install
npm.cmd run dev -- --port 5176 --host 127.0.0.1
```

Open `http://127.0.0.1:5176`.

The frontend defaults to `http://127.0.0.1:8010` and appends `/api` for API requests. Override with `VITE_API_BASE_URL` if needed.

### CORS For Local Development

`django-cors-headers` is enabled in `backend/settings.py`. Local Vue dev origins on ports `5173` through `5176` are listed, and `CORS_ALLOW_ALL_ORIGINS = True` is enabled for MVP development.

After changing CORS settings, restart Django:

```powershell
python manage.py runserver 127.0.0.1:8010
```

### Main API

- `GET /api/schedules/`
- `GET /api/schedules/today/`
- `GET /api/schedules/<id>/`
- `POST /api/schedules/`
- `PUT /api/schedules/<id>/`
- `DELETE /api/schedules/<id>/`
- `GET /api/notices/`
- `GET /api/notices/<id>/`
- `POST /api/notices/`
- `POST /api/ocr/extract/`
- `POST /api/schedules/from-ocr/`
- `POST /api/ai/chat/`
- `POST /api/sync/latest/start/`
- `POST /api/sync/latest/confirm/`
- `POST /api/sync/upload-json/`
- `POST /api/sync/upload-extension-data/`
- `GET /api/sync/status/`

OpenAI is optional. If `OPENAI_API_KEY` is not set, the chat endpoint returns a local answer based on stored schedules/notices/documents.

### Web SSAFY Sync

The Home screen has a "최신 SSAFY 데이터 가져오기" card.

1. Click `SSAFY 로그인 창 열기`.
2. Django launches a local Playwright Chromium browser with `headless=False`.
3. Log in to SSAFY directly in that browser.
4. Click `로그인 완료 후 수집 시작` in the web app.
5. The backend validates the current Playwright session, extracts SSAFY pages, writes `outputs/requested_data.json`, writes `outputs/normalized_data.json`, imports the data into SQLite, then closes the browser session.

Security constraints:

- The web app never asks for SSAFY ID/PASSWORD.
- Cookies/session/storage state are not saved to files.
- Automatic login, CAPTCHA bypass, and auth bypass are not implemented.
- This server-launched Playwright flow is for local MVP development only. In production, replace it with a Chrome Extension or local agent.

### 배포 서버에 데이터 넣는 방법

배포 환경에서는 서버에서 SSAFY Playwright 크롤링을 직접 실행하지 않습니다. 로컬에서 생성한 `normalized_data.json`을 웹으로 업로드해 DB에 반영합니다.

1. 로컬에서 최신 데이터 생성

```bash
python ssafy_manual_login_check.py
python normalize_requested_data.py
```

2. 생성된 파일 확인

```bash
outputs/normalized_data.json
```

3. 배포된 웹사이트 접속

4. Home 화면의 `SSAFY 데이터 업로드`에서 `normalized_data.json` 업로드

5. 업로드 완료 후 캘린더/공지/AI 화면 확인

### Chrome Extension MVP

`extension/` 폴더는 Manifest V3 기반 로컬 MVP 확장 프로그램입니다.

1. Chrome에서 `chrome://extensions` 열기
2. Developer mode 활성화
3. `Load unpacked` 선택
4. 프로젝트의 `extension/` 폴더 선택
5. 사용자가 `https://edu.ssafy.com`에 직접 로그인
6. 공지/Quest/교육현황 페이지를 직접 열고 확장 프로그램에서 `현재 페이지 수집`
7. 서버 URL을 확인한 뒤 `서버로 전송`

확장 프로그램은 SSAFY ID/PASSWORD, 쿠키, 세션 토큰을 읽거나 저장하지 않습니다. 사용자가 현재 브라우저에서 볼 수 있는 DOM 텍스트/이미지/링크만 정제해 `/api/sync/upload-extension-data/`로 전송합니다.

배포 백엔드가 정해지면 `extension/manifest.json`의 `host_permissions`에 다음 형식의 URL을 추가하세요.

```json
"https://your-backend.onrender.com/*"
```

## Deployment Guide

Deploy in this order:

1. Backend Render
2. Render PostgreSQL 연결
3. Backend URL 확인
4. Frontend Vercel
5. VITE_API_BASE_URL에 Render 주소 넣기

### Backend 배포(Render)

Build Command:

```bash
bash render-build.sh
```

Start Command:

```bash
gunicorn backend.wsgi:application
```

Environment Variables:

```env
DEBUG=False
ALLOWED_HOSTS=your-render-domain.onrender.com
CORS_ALLOW_ALL_ORIGINS=True
DATABASE_URL=Render PostgreSQL URL
```

배포 환경에서는 Playwright 기반 SSAFY 크롤링 기능을 사용하지 않습니다. Render 빌드 중 `outputs/normalized_data.json`이 있으면 import하고, 없으면 import를 건너뜁니다.

### Frontend 배포(Vercel)

Build Command:

```bash
npm run build
```

Output Directory:

```txt
dist
```

Environment Variables:

```env
VITE_API_BASE_URL=https://your-render-domain.onrender.com
```

## Chrome Web Store Extension Plan

`extension/` 폴더는 Manifest V3 기준으로 Chrome Web Store 업로드를 준비한 구조입니다.

설치 흐름:

1. 내부 테스트 단계에서는 Chrome `chrome://extensions`에서 Developer mode를 켜고 `Load unpacked`로 `extension/` 폴더를 로드합니다.
2. 안정화 후 Chrome Web Store에 등록합니다.
3. Web Store 등록 후 사용자는 `Chrome에 추가`만 누르면 됩니다.

사용 흐름:

1. 사용자가 `edu.ssafy.com`에 직접 로그인합니다.
2. 공지/Quest/교육현황 페이지를 직접 엽니다.
3. Extension content script가 현재 페이지 DOM을 읽습니다.
4. 같은 페이지는 1시간 안에 자동 재전송하지 않습니다.
5. 정제된 JSON만 `/api/sync/upload-extension-data/`로 전송합니다.

보안 원칙:

- SSAFY ID/PASSWORD 저장 안함
- 쿠키/세션 저장 안함
- 세션 토큰 저장 안함
- 서버가 SSAFY에 대신 로그인하지 않음
- 사용자가 현재 브라우저에서 볼 수 있는 DOM 데이터만 사용
- Extension은 필수가 아니라 고급 사용자용 선택 기능

Web Store 제출 전 확인:

- `extension/manifest.json`의 `https://your-backend.onrender.com/*`를 실제 Render backend URL로 교체
- `extension/README.md`의 권한 사용 이유, 한글/영문 설명, 스크린샷 설명 확인
- 권한은 `activeTab`, `scripting`, `storage`로 최소화 유지
