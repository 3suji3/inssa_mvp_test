<template>
  <section class="page">
    <div class="page-head">
      <h1 class="page-title">오늘의 inSSa</h1>
      <div class="toolbar">
        <RouterLink to="/calendar"><button>캘린더 보기</button></RouterLink>
        <RouterLink to="/chat"><button class="secondary">AI 비서</button></RouterLink>
      </div>
    </div>

    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="loading" class="loading">일정을 불러오는 중입니다...</p>

    <div class="card" style="margin-bottom:16px">
      <div class="page-head" style="margin-bottom:8px">
        <div>
          <h2>최신 SSAFY 데이터 가져오기</h2>
          <p class="muted">SSAFY 로그인 정보는 저장하지 않습니다. 버튼을 누르면 SSAFY 로그인 창이 열리고, 사용자가 직접 로그인한 뒤 현재 화면에서 수집을 시작합니다.</p>
        </div>
        <span class="badge">{{ syncState }}</span>
      </div>
      <div class="toolbar">
        <button @click="startSync" :disabled="syncLoading">SSAFY 로그인 창 열기</button>
        <button class="secondary" @click="confirmSync" :disabled="!sessionId || syncLoading">로그인 완료 후 수집 시작</button>
      </div>
      <p v-if="syncMessage" class="muted">{{ syncMessage }}</p>
      <p v-if="syncStatus?.last_synced_at" class="muted">마지막 반영: {{ syncStatus.last_synced_at }}</p>
    </div>

    <div class="grid two">
      <div class="card">
        <h2>오늘 일정</h2>
        <div class="list">
          <ScheduleItem v-for="schedule in today" :key="schedule.id" :schedule="schedule" />
          <p v-if="!today.length && !loading" class="muted">오늘 등록된 일정이 없습니다.</p>
        </div>
      </div>
      <div class="card">
        <h2>다가오는 중요 일정</h2>
        <div class="list">
          <ScheduleItem v-for="schedule in important" :key="schedule.id" :schedule="schedule" />
          <p v-if="!important.length && !loading" class="muted">중요 일정이 없습니다.</p>
        </div>
      </div>
    </div>

    <div class="grid three" style="margin-top:16px">
      <RouterLink class="card" to="/ocr">
        <h3>OCR 일정 생성</h3>
        <p class="muted">공지 이미지나 텍스트에서 일정 초안을 만듭니다.</p>
      </RouterLink>
      <RouterLink class="card" to="/notices">
        <h3>공지 관리</h3>
        <p class="muted">공지 텍스트를 등록하고 AI 답변 근거로 사용합니다.</p>
      </RouterLink>
      <RouterLink class="card" to="/schedules/new">
        <h3>개인 일정 추가</h3>
        <p class="muted">SSAFY 생활에 필요한 개인 일정을 직접 등록합니다.</p>
      </RouterLink>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import ScheduleItem from '../components/ScheduleItem.vue'

const today = ref([])
const schedules = ref([])
const loading = ref(false)
const error = ref('')
const sessionId = ref('')
const syncLoading = ref(false)
const syncState = ref('대기 중')
const syncMessage = ref('')
const syncStatus = ref(null)

const todayKey = new Date().toISOString().slice(0, 10)
const important = computed(() => schedules.value
  .filter((s) => s.start_date && s.start_date >= todayKey)
  .filter((s) => s.is_important || s.exam_alert)
  .sort((a, b) => `${a.start_date || ''}${a.start_time || ''}`.localeCompare(`${b.start_date || ''}${b.start_time || ''}`))
  .slice(0, 6))

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [todayRes, scheduleRes] = await Promise.all([
      api.get('/schedules/today/'),
      api.get('/schedules/'),
    ])
    today.value = todayRes.data
    schedules.value = scheduleRes.data
    syncStatus.value = (await api.get('/sync/status/')).data
  } catch (err) {
    error.value = '일정을 불러오지 못했습니다. Django 서버가 실행 중인지 확인해 주세요.'
  } finally {
    loading.value = false
  }
}

async function startSync() {
  syncLoading.value = true
  syncState.value = '대기 중'
  syncMessage.value = ''
  try {
    const res = await api.post('/sync/latest/start/')
    sessionId.value = res.data.session_id
    syncMessage.value = res.data.message
    syncState.value = '로그인 대기 중'
  } catch {
    syncState.value = '실패'
    syncMessage.value = 'SSAFY 로그인 창을 열지 못했습니다. Django 서버 로그를 확인해 주세요.'
  } finally {
    syncLoading.value = false
  }
}

async function confirmSync() {
  syncLoading.value = true
  syncState.value = '로그인 확인 중'
  syncMessage.value = '로그인 상태 확인 및 데이터 수집을 시작합니다. 창을 닫지 마세요.'
  try {
    syncState.value = '데이터 수집 중'
    const res = await api.post('/sync/latest/confirm/', { session_id: sessionId.value })
    syncState.value = res.data.success ? '완료' : '실패'
    syncMessage.value = res.data.message
    sessionId.value = ''
    await load()
  } catch (err) {
    syncState.value = '실패'
    syncMessage.value = err.response?.data?.message || '동기화에 실패했습니다.'
  } finally {
    syncLoading.value = false
  }
}

onMounted(load)
</script>
