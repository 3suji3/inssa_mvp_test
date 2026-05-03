# Extension Test Flow

## Vue/Django 연동 확인 절차

1. Chrome에서 `https://edu.ssafy.com`에 직접 로그인합니다.
2. SSAFY 공지, 학사규정, Quest/평가, 교육현황 중 하나의 페이지로 이동합니다.
3. Extension content script가 자동 실행되는지 DevTools Console에서 확인합니다.
4. Console에서 아래 로그를 확인합니다.

```txt
[inSSa] Page extracted
[inSSa] Detected page_type
[inSSa] Sync start
[inSSa] Sync success
```

5. Django 서버에서 `/api/sync/upload-extension-data/` 요청이 성공했는지 확인합니다.
6. Django DB에 Notice, Schedule, Evaluation, AIDocument 데이터가 반영되었는지 확인합니다.
7. Vue 웹앱을 새로고침합니다.
8. Home, Calendar, Notice 화면에서 데이터가 반영되었는지 확인합니다.

## 중복 방지 확인

- 같은 SSAFY 페이지를 1시간 안에 다시 열면 자동 동기화가 생략되어야 합니다.
- Console에서 아래 로그를 확인합니다.

```txt
[inSSa] Auto sync skipped: duplicate prevention active
```

## 수동 동기화 확인

1. Extension popup을 엽니다.
2. `Manual sync`를 클릭합니다.
3. popup 메시지가 `Data was sent to inSSa.`로 바뀌는지 확인합니다.
4. Console 또는 Django 로그에서 서버 전송 성공을 확인합니다.
