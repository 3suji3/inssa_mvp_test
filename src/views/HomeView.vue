<template>
  <section class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">inSSa</h1>
        <p class="muted">SSAFY 공지와 일정을 한 곳에서 확인하고, 내 상태는 필요한 만큼만 직접 관리합니다.</p>
      </div>
      <div class="toolbar">
        <RouterLink to="/calendar"><button>캘린더 보기</button></RouterLink>
        <RouterLink to="/notices"><button class="secondary">공지 보기</button></RouterLink>
      </div>
    </div>

    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="loading" class="loading">데이터를 불러오는 중입니다...</p>

    <div class="card section-card">
      <div class="section-head">
        <div>
          <span class="badge">일반 사용자</span>
          <h2>SSAFY 공지/일정 데이터</h2>
          <p class="muted">관리자가 수집한 SSAFY 공지와 일정 데이터를 기반으로 캘린더를 제공합니다.</p>
        </div>
      </div>
      <div class="stats-grid">
        <div class="stat">
          <strong>{{ formatDateTime(syncStatus?.last_synced_at) }}</strong>
          <span>마지막 업데이트</span>
        </div>
        <div class="stat">
          <strong>{{ syncStatus?.counts?.notices ?? 0 }}</strong>
          <span>등록된 공지</span>
        </div>
        <div class="stat">
          <strong>{{ syncStatus?.counts?.schedules ?? schedules.length }}</strong>
          <span>등록된 일정</span>
        </div>
      </div>
      <div class="toolbar">
        <RouterLink to="/calendar"><button>캘린더 보기</button></RouterLink>
        <RouterLink to="/notices"><button class="secondary">공지 보기</button></RouterLink>
      </div>
    </div>

    <div class="grid two" style="margin-top:16px">
      <div class="card section-card">
        <span class="badge">일반 사용자</span>
        <h2>내 평가 상태 관리</h2>
        <p class="muted">평가 결과나 과락 여부를 직접 입력하면 내 일정과 함께 확인할 수 있습니다.</p>
        <div class="toolbar">
          <RouterLink to="/my-status"><button>내 평가 상태 입력</button></RouterLink>
          <RouterLink to="/my-status"><button class="secondary">내 상태 보기</button></RouterLink>
        </div>
      </div>

      <div class="card section-card">
        <span class="badge red">관리자 전용</span>
        <h2>관리자 데이터 업로드</h2>
        <p class="muted">로컬 수집기로 생성한 normalized_data.json을 업로드하여 전체 서비스 데이터에 반영합니다.</p>
        <div class="toolbar">
          <input type="file" accept=".json,application/json" @change="onFileChange" />
          <button @click="uploadJson" :disabled="uploadLoading || !uploadFile">JSON 업로드 및 반영</button>
        </div>
        <p class="muted">TODO: 관리자 인증이 연결되면 이 영역은 관리자에게만 노출합니다.</p>
        <p v-if="uploadMessage" class="muted">{{ uploadMessage }}</p>
        <span class="badge">{{ uploadState }}</span>
      </div>
    </div>

    <div class="card section-card" style="margin-top:16px">
      <div class="section-head">
        <div>
          <span class="badge">선택 기능</span>
          <h2>고급 사용자용 자동 동기화</h2>
          <p class="muted">
            Chrome Extension을 설치하면 사용자가 직접 로그인한 SSAFY 페이지에서 개인 평가/교육현황 데이터를 자동으로 동기화할 수 있습니다.
            Extension은 필수가 아니며, 일반 사용자는 설치하지 않아도 서비스를 사용할 수 있습니다.
          </p>
        </div>
      </div>
      <div class="toolbar">
        <a href="#extension-guide" @click.prevent="showExtensionGuide = !showExtensionGuide">
          <button class="secondary">Extension 사용 방법 보기</button>
        </a>
      </div>
      <div v-if="showExtensionGuide" id="extension-guide" class="guide">
        <p>1. Chrome 확장 프로그램 관리 화면에서 프로젝트의 extension 폴더를 Load unpacked로 불러옵니다.</p>
        <p>2. 사용자가 edu.ssafy.com에 직접 로그인합니다.</p>
        <p>3. 보고 있는 SSAFY 페이지에서 확장 프로그램의 현재 페이지 수집을 누릅니다.</p>
        <p>4. 서버로 전송하면 개인 데이터 동기화 API로 반영됩니다.</p>
        <p class="muted">서버는 SSAFY ID/PASSWORD, 쿠키, 세션을 저장하지 않습니다.</p>
      </div>
    </div>

    <div class="grid two" style="margin-top:16px">
      <div class="card">
        <h2>오늘 일정</h2>
        <div class="list">
          <ScheduleItem v-for="schedule in today" :key="schedule.id" :schedule="schedule" />
          <p v-if="!today.length && !loading" class="muted">오늘 등록된 일정이 없습니다.</p>
        </div>
      </div>
      <div class="card">
        <h2>다가오는 주요 일정</h2>
        <div class="list">
          <ScheduleItem v-for="schedule in important" :key="schedule.id" :schedule="schedule" />
          <p v-if="!important.length && !loading" class="muted">다가오는 주요 일정이 없습니다.</p>
        </div>
      </div>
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
const syncStatus = ref(null)
const uploadFile = ref(null)
const uploadLoading = ref(false)
const uploadState = ref('대기 중')
const uploadMessage = ref('')
const showExtensionGuide = ref(false)

const todayKey = new Date().toISOString().slice(0, 10)
const important = computed(() => schedules.value
  .filter((s) => s.start_date && s.start_date >= todayKey)
  .filter((s) => s.is_important || s.exam_alert)
  .sort((a, b) => `${a.start_date || ''}${a.start_time || ''}`.localeCompare(`${b.start_date || ''}${b.start_time || ''}`))
  .slice(0, 6))

function formatDateTime(value) {
  if (!value) return '업데이트 전'
  return String(value).replace('T', ' ').slice(0, 16)
}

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
    error.value = '데이터를 불러오지 못했습니다. 서버 상태를 확인해 주세요.'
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

onMounted(load)
</script>
