# Chrome Web Store Submission

## 이름

inSSa SSAFY Sync

## 짧은 설명

SSAFY 공지 및 개인 학습 데이터를 자동으로 동기화합니다.

## 상세 설명

inSSa SSAFY Sync는 사용자가 직접 로그인해 보고 있는 SSAFY 페이지의 DOM 데이터를 읽어 inSSa 서비스로 전송하는 Chrome Extension입니다.

- SSAFY 공지 데이터 동기화
- 학사규정 데이터 동기화
- Quest/평가 상태 동기화
- 교육현황 데이터 동기화
- inSSa 캘린더 기반 일정 관리와 연동

이 Extension은 SSAFY ID/PASSWORD, 쿠키, 세션, 토큰을 읽거나 저장하지 않습니다. 사용자가 정상적으로 볼 수 있는 현재 페이지 DOM 데이터만 정제해 전송합니다.

## 권한 사용 이유

### activeTab

사용자가 현재 열어 둔 SSAFY 페이지의 상태를 확인하고, popup에서 수동 동기화를 실행하기 위해 사용합니다.

### scripting

content script와 현재 탭 간 상호작용을 위해 사용합니다.

### storage

서버 URL, 마지막 동기화 시간, 1시간 중복 전송 방지 기록을 저장하기 위해 사용합니다.

### host_permissions

- `https://edu.ssafy.com/*`: 사용자가 직접 로그인해 보고 있는 SSAFY 페이지 DOM을 읽기 위해 사용합니다.
- `https://inssa-backend.onrender.com/*`: 정제된 JSON을 inSSa 서버 API로 전송하기 위해 사용합니다.

## 카테고리

Productivity

## 보안 설명

서버는 사용자를 대신해 SSAFY에 로그인하지 않습니다. Extension은 쿠키나 세션을 직접 읽지 않으며, 사용자가 현재 볼 수 있는 DOM 데이터만 사용합니다.
