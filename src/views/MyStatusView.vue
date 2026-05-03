<template>
  <section class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">내 평가 상태 관리</h1>
        <p class="muted">MVP에서는 직접 입력 흐름의 자리만 마련했습니다. 실제 저장 기능은 다음 단계에서 연결합니다.</p>
      </div>
      <RouterLink to="/calendar"><button class="secondary">캘린더로 돌아가기</button></RouterLink>
    </div>

    <div class="grid two">
      <div class="card form">
        <h2>내 상태 입력</h2>
        <label class="field">평가명<input v-model="draft.title" placeholder="예: 월말평가" /></label>
        <label class="field">상태
          <select v-model="draft.status">
            <option>확인 필요</option>
            <option>응시 예정</option>
            <option>완료</option>
            <option>위험</option>
          </select>
        </label>
        <label class="field">메모<textarea v-model="draft.memo" placeholder="내가 확인해야 할 내용을 적어두세요." /></label>
        <button @click="savePlaceholder">내 상태 보기</button>
      </div>

      <div class="card">
        <h2>내 상태</h2>
        <p class="muted">아직 서버 저장은 연결되지 않았습니다.</p>
        <div class="item">
          <strong>{{ draft.title || '평가명 미입력' }}</strong>
          <p>{{ draft.status }}</p>
          <p class="muted">{{ draft.memo || '메모 없음' }}</p>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { reactive } from 'vue'

const draft = reactive({
  title: '',
  status: '확인 필요',
  memo: '',
})

function savePlaceholder() {
  // TODO: 로그인 사용자별 개인 평가 상태 저장 API를 연결한다.
}
</script>
