<template>
  <div class="app-shell">
    <aside class="sidebar">
      <RouterLink class="brand" to="/">inSSa</RouterLink>
      <nav>
        <RouterLink to="/">홈</RouterLink>
        <RouterLink to="/calendar">캘린더</RouterLink>
        <RouterLink to="/schedules/new">일정 추가</RouterLink>
        <RouterLink to="/ocr">OCR 일정 생성</RouterLink>
        <RouterLink to="/chat">AI 비서</RouterLink>
        <RouterLink to="/notices">공지</RouterLink>
      </nav>
    </aside>
    <main class="main">
      <RouterView />
    </main>
  </div>
</template>
