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
          <h2>SSAFY 데이터 동기화</h2>
          <p class="muted">
            로컬 개발 환경에서는 직접 로그인 후 수집할 수 있고, 배포 환경에서는 JSON 업로드로 데이터를 반영합니다.
          </p>
        </div>
        <span class="badge">{{ syncState }}</span>
      </div>

      <div class="grid two">
        <div>
          <h3>전체 SSAFY 데이터 가져오기</h3>
          <p class="muted">처음 사용할 때 실행합니다. 공지, 학사규정, 평가, 교육현황 데이터를 전체 수집합니다.</p>
          <button @click="startSync('full')" :disabled="syncLoading || isProduction">전체 SSAFY 데이터 가져오기</button>
        </div>
        <div>
          <h3>최신 변경사항만 가져오기</h3>
          <p class="muted">새 공지와 새 평가/점수만 빠르게 확인합니다. 학사규정은 다시 수집하지 않습니다.</p>
          <button class="secondary" @click="startSync('incremental')" :disabled="syncLoading || isProduction">최신 변경사항만 가져오기</button>
        </div>
      </div>

      <p v-if="isProduction" class="muted">Playwright 수집은 로컬 개발 환경에서만 사용할 수 있습니다. 배포 서버에서는 아래 JSON 업로드를 사용하세요.</p>
      <div v-if="sessionId" class="toolbar" style="margin-top:12px">
        <button @click="confirmSync" :disabled="syncLoading">로그인 완료 후 수집 시작</button>
        <span class="muted">선택한 모드: {{ selectedModeLabel }}</span>
      </div>
      <p v-if="syncMessage" class="muted">{{ syncMessage }}</p>
      <p v-if="syncStatus?.last_synced_at" class="muted">마지막 반영: {{ syncStatus.last_synced_at }}</p>
    </div>

    <div class="card" style="margin-bottom:16px">
      <div class="page-head" style="margin-bottom:8px">
        <div>
          <h2>SSAFY 데이터 업로드</h2>
          <p class="muted">
            배포 환경에서는 SSAFY 크롤링을 직접 실행할 수 없습니다. 로컬에서 생성한 normalized_data.json을 업로드하면 서비스 데이터로 반영됩니다.
          </p>
        </div>
        <span class="badge">{{ uploadState }}</span>
      </div>
      <div class="toolbar">
        <input type="file" accept=".json,application/json" @change="onFileChange" />
        <button @click="uploadJson" :disabled="uploadLoading || !uploadFile">JSON 업로드 및 반영</button>
      </div>
      <p v-if="uploadMessage" class="muted">{{ uploadMessage }}</p>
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
          <p v-if="!important.length && !loading" class="muted">다가오는 주요 일정이 없습니다.</p>
        </div>
      </div>
    </div>

    <div class="grid three" style="margin-top:16px">
      <RouterLink class="card" to="/ocr">
        <h3>OCR 일정 생성</h3>
        <p class="muted">공지 이미지를 텍스트로 확인한 뒤 일정 초안을 만듭니다.</p>
      </RouterLink>
      <RouterLink class="card" to="/notices">
        <h3>공지 목록</h3>
        <p class="muted">저장된 공지를 확인하고 AI 답변 근거로 활용합니다.</p>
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
import { api, uploadNormalizedData } from '../api'
import ScheduleItem from '../components/ScheduleItem.vue'

const today = ref([])
const schedules = ref([])
const loading = ref(false)
const error = ref('')
const sessionId = ref('')
const selectedMode = ref('incremental')
const syncLoading = ref(false)
const syncState = ref('대기 중')
const syncMessage = ref('')
const syncStatus = ref(null)
const uploadFile = ref(null)
const uploadLoading = ref(false)
const uploadState = ref('대기 중')
const uploadMessage = ref('')
const isProduction = import.meta.env.PROD

const todayKey = new Date().toISOString().slice(0, 10)
const selectedModeLabel = computed(() => selectedMode.value === 'full' ? '전체 수집' : '최신 변경사항')
const important = computed(() => schedules.value
  .filter((s) => s.start_date && s.start_date >= todayKey)
  .filter((s) => s.is_important || s.exam_alert)
  .sort((a, b) => `${a.start_date || ''}${a.start_time || ''}`.localeCompare(`${b.start_date || ''}${b.start_time || ''}`))
  .slice(0, 6))

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [todayRes, scheduleRes, statusRes] = await Promise.all([
      api.get('/schedules/today/'),
      api.get('/schedules/'),
      api.get('/sync/status/'),
    ])
    today.value = todayRes.data
    schedules.value = scheduleRes.data
    syncStatus.value = statusRes.data
  } catch (err) {
    error.value = '일정을 불러오지 못했습니다. Django 서버가 실행 중인지 확인해 주세요.'
  } finally {
    loading.value = false
  }
}

function onFileChange(event) {
  uploadFile.value = event.target.files?.[0] || null
  uploadMessage.value = uploadFile.value ? uploadFile.value.name : ''
}

async function uploadJson() {
  if (!uploadFile.value) return
  uploadLoading.value = true
  uploadState.value = '업로드 중'
  uploadMessage.value = 'JSON을 업로드하고 DB에 반영하는 중입니다.'
  try {
    const res = await uploadNormalizedData(uploadFile.value)
    uploadState.value = '반영 완료'
    uploadMessage.value = res.data.message
    await load()
  } catch (err) {
    uploadState.value = '실패'
    uploadMessage.value = err.response?.data?.message || 'JSON 업로드에 실패했습니다.'
  } finally {
    uploadLoading.value = false
  }
}

async function startSync(mode) {
  if (isProduction) {
    syncMessage.value = '이 기능은 로컬 개발 환경에서만 사용할 수 있습니다. 배포 서버에서는 JSON 업로드를 사용하세요.'
    return
  }
  if (mode === 'incremental' && syncStatus.value && !syncStatus.value.has_sync_state) {
    syncState.value = '초기 데이터 없음'
    syncMessage.value = '초기 데이터가 없습니다. 먼저 전체 SSAFY 데이터 가져오기를 실행해 주세요.'
    return
  }
  syncLoading.value = true
  selectedMode.value = mode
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
  syncMessage.value = '로그인 상태 확인 후 선택한 모드로 데이터를 수집합니다. 창을 닫지 마세요.'
  try {
    syncState.value = '데이터 수집 중'
    const res = await api.post('/sync/latest/confirm/', {
      session_id: sessionId.value,
      mode: selectedMode.value,
    })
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
