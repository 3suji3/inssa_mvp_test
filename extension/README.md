# inSSa SSAFY Sync Extension

Chrome Web Store 배포를 목표로 정리한 Manifest V3 확장 프로그램입니다.

## 설치 방법

### Chrome Web Store

1. Chrome Web Store에서 `inSSa SSAFY Sync`를 검색합니다.
2. `Chrome에 추가`를 클릭합니다.
3. 사용자가 `https://edu.ssafy.com`에 직접 로그인합니다.
4. 공지/학사규정/Quest/교육현황 페이지를 열면 현재 페이지 DOM이 inSSa 서버로 동기화됩니다.

### 개발자 모드

1. Chrome에서 `chrome://extensions`로 이동합니다.
2. `Developer mode`를 켭니다.
3. `Load unpacked`를 클릭합니다.
4. 프로젝트의 `extension/` 폴더를 선택합니다.

## 서버 URL

production backend URL:

```txt
https://inssa-backend.onrender.com
```

Web Store 제출용 `manifest.json`에는 다음 host permission이 포함됩니다.

```json
[
  "https://edu.ssafy.com/*",
  "https://inssa-backend.onrender.com/*"
]
```

## 사용 방법

- SSAFY 사이트에는 사용자가 직접 로그인합니다.
- 확장 프로그램은 사용자가 현재 보고 있는 SSAFY 페이지 DOM만 읽습니다.
- 같은 페이지는 1시간 안에 자동 재전송하지 않습니다.
- popup의 `Manual sync` 버튼으로 현재 페이지를 즉시 전송할 수 있습니다.
- 서버 URL은 popup에서 변경할 수 있지만, Web Store 배포 기본값은 production backend입니다.

## 데이터 수집 방식

- 서버가 SSAFY에 접속하지 않습니다.
- SSAFY ID/PASSWORD를 입력받거나 저장하지 않습니다.
- 쿠키, 세션, 토큰을 읽거나 저장하지 않습니다.
- 공지, 학사규정, Quest/평가, 교육현황 화면에서 텍스트/이미지 URL/링크/table 데이터를 정제해 전송합니다.
- 점수/성적처럼 민감할 수 있는 값은 가능한 한 마스킹합니다.

## 보안 정책

- SSAFY ID/PASSWORD 저장 안함
- 쿠키/세션 저장 안함
- 토큰 저장 안함
- 로그인 우회, CAPTCHA 우회, 인증 우회 안함
- 사용자가 정상적으로 볼 수 있는 DOM 데이터만 사용
- Extension은 필수 기능이 아니라 고급 사용자용 선택 기능

## Web Store 업로드 준비

- Extension 이름: `inSSa SSAFY Sync`
- 짧은 설명: `SSAFY 공지 및 개인 학습 데이터를 자동으로 동기화합니다.`
- English description: `Sync visible SSAFY page DOM data to inSSa without storing credentials, cookies, or session tokens.`
- 카테고리: Productivity
- 아이콘: `icons/icon16.png`, `icons/icon48.png`, `icons/icon128.png`
- 제출 문서: `privacy.md`, `store-description.md`, `screenshots-guide.md`, `test-flow.md`

## 권한 사용 이유

- `activeTab`: 사용자가 열어 둔 SSAFY 탭의 상태를 popup에서 확인하고 수동 동기화를 실행하기 위해 사용합니다.
- `scripting`: 현재 탭의 content script와 상호작용하기 위해 사용합니다.
- `storage`: 서버 URL, 마지막 동기화 시간, 1시간 중복 전송 방지 기록을 저장하기 위해 사용합니다.
- `https://edu.ssafy.com/*`: 사용자가 직접 로그인해 보고 있는 SSAFY 페이지 DOM을 읽기 위해 사용합니다.
- `https://inssa-backend.onrender.com/*`: 정제된 JSON을 inSSa 서버 API로 전송하기 위해 사용합니다.
