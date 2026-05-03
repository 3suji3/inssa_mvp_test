# inSSa SSAFY Sync Extension

Chrome Web Store 배포를 목표로 정리한 Manifest V3 확장 프로그램입니다.

## 설치 방법

### Web Store

1. Chrome Web Store에서 `inSSa SSAFY Sync` 검색
2. `Chrome에 추가` 클릭
3. `edu.ssafy.com`에 직접 로그인
4. 공지/평가/교육현황 페이지를 열면 자동 동기화가 실행됩니다.

### 개발자 모드

1. Chrome에서 `chrome://extensions` 접속
2. `Developer mode` 활성화
3. `Load unpacked` 클릭
4. 프로젝트의 `extension/` 폴더 선택

## 사용 방법

- SSAFY 사이트에 사용자가 직접 로그인합니다.
- 공지/학사규정/Quest/교육현황 페이지를 열면 content script가 현재 DOM을 읽습니다.
- 같은 페이지는 1시간 안에 자동 재전송하지 않습니다.
- popup에서 `수동 동기화`를 누르면 현재 페이지를 즉시 전송할 수 있습니다.
- 서버 URL은 popup에서 변경할 수 있습니다.

## 데이터 수집 방식

- 사용자가 현재 브라우저에서 볼 수 있는 DOM만 읽습니다.
- 서버가 SSAFY에 접속하지 않습니다.
- 자동 페이지 순회는 하지 않습니다.
- 공지, 학사규정, Quest/평가, 교육현황 화면의 텍스트/이미지 URL/링크를 정제해 전송합니다.
- 점수/성적처럼 민감할 수 있는 값은 마스킹합니다.

## 보안 정책

- SSAFY ID/PASSWORD 저장 안함
- 쿠키/세션 저장 안함
- 세션 토큰 저장 안함
- 로그인 우회, CAPTCHA 우회, 인증 우회 안함
- DOM 데이터만 사용
- Extension은 필수가 아니라 고급 사용자용 선택 기능

## Web Store 업로드 준비

- Extension 이름: `inSSa SSAFY Sync`
- 한글 설명: `사용자가 직접 로그인한 SSAFY 페이지의 DOM 데이터를 읽어 inSSa 일정/공지 서비스와 동기화합니다.`
- English description: `Sync visible SSAFY page DOM data to inSSa without storing credentials, cookies, or session tokens.`
- 카테고리: Productivity
- 아이콘: `icons/icon16.png`, `icons/icon48.png`, `icons/icon128.png`
- 스크린샷 설명:
  - SSAFY 페이지에서 자동 동기화 상태를 보여주는 popup
  - 서버 URL 설정과 수동 동기화 버튼
  - inSSa 캘린더/공지 화면에 반영된 데이터

## 권한 사용 이유

- `activeTab`: 사용자가 열어둔 SSAFY 탭 상태를 popup에서 확인하고 수동 동기화하기 위해 사용
- `scripting`: popup에서 현재 탭의 content script와 상호작용하기 위해 사용
- `storage`: 서버 URL, 마지막 동기화 시간, 1시간 중복 전송 방지 기록을 저장하기 위해 사용
- `https://edu.ssafy.com/*`: 사용자가 직접 로그인해 볼 수 있는 SSAFY 페이지 DOM을 읽기 위해 사용
- backend host permission: 정제된 JSON을 inSSa 서버 API로 전송하기 위해 사용

## 배포 전 체크

`manifest.json`의 `https://your-backend.onrender.com/*`를 실제 Render backend URL로 교체하세요.
