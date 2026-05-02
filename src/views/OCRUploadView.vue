<template>
  <section class="page">
    <div class="page-head">
      <h1 class="page-title">OCR 일정 생성</h1>
    </div>
    <div class="grid two">
      <form class="card form" @submit.prevent="extract">
        <p v-if="error" class="error">{{ error }}</p>
        <label class="field">공지 이미지<input type="file" accept="image/*" @change="file = $event.target.files[0]" /></label>
        <label class="field">Mock OCR 텍스트<textarea v-model="ocrText" placeholder="이미지 없이 테스트할 텍스트를 입력해도 됩니다." /></label>
        <button :disabled="loading">{{ loading ? '처리 중...' : 'OCR 텍스트 추출' }}</button>
      </form>
      <div class="card form">
        <label class="field">OCR 결과 확인<textarea v-model="ocrText" /></label>
        <button class="secondary" @click="makeDraft">일정으로 변환</button>
      </div>
    </div>
    <div v-if="draft" class="card" style="margin-top:16px">
      <h2>일정 초안</h2>
      <ScheduleDraftForm :draft="draft" @saved="$router.push('/calendar')" />
    </div>
  </section>
</template>

<script setup>
import { ref } from 'vue'
import { api } from '../api'
import ScheduleDraftForm from '../components/ScheduleDraftForm.vue'

const file = ref(null)
const ocrText = ref('')
const draft = ref(null)
const loading = ref(false)
const error = ref('')

async function extract() {
  loading.value = true
  error.value = ''
  try {
    const data = new FormData()
    if (file.value) data.append('image', file.value)
    if (ocrText.value) data.append('mock_text', ocrText.value)
    const res = await api.post('/ocr/extract/', data)
    ocrText.value = res.data.text
  } catch {
    error.value = 'OCR 텍스트를 추출하지 못했습니다.'
  } finally {
    loading.value = false
  }
}

async function makeDraft() {
  const res = await api.post('/schedules/from-ocr/', { text: ocrText.value })
  draft.value = res.data.draft
}
</script>
