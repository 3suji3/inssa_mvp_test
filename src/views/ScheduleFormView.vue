<template>
  <section class="page">
    <h1 class="page-title">{{ isEdit ? '일정 수정' : '일정 추가' }}</h1>
    <form class="card form" @submit.prevent="save">
      <p v-if="error" class="error">{{ error }}</p>
      <label class="field">제목<input v-model="form.title" required /></label>
      <label class="field">카테고리<select v-model="form.category"><option v-for="[value, label] in categories" :key="value" :value="value">{{ label }}</option></select></label>
      <div class="grid two">
        <label class="field">시작일<input type="date" v-model="form.start_date" /></label>
        <label class="field">종료일<input type="date" v-model="form.end_date" /></label>
      </div>
      <div class="grid two">
        <label class="field">시작 시간<input type="time" v-model="form.start_time" /></label>
        <label class="field">종료 시간<input type="time" v-model="form.end_time" /></label>
      </div>
      <label class="field">설명<textarea v-model="form.description" /></label>
      <label><input type="checkbox" v-model="form.is_important" /> 중요 일정</label>
      <div class="toolbar">
        <button>저장</button>
        <RouterLink to="/calendar"><button type="button" class="secondary">취소</button></RouterLink>
      </div>
    </form>
  </section>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, categories } from '../api'

const route = useRoute()
const router = useRouter()
const isEdit = computed(() => Boolean(route.params.id))
const error = ref('')
const form = reactive({
  title: '',
  category: 'personal',
  start_date: '',
  end_date: '',
  start_time: '',
  end_time: '',
  description: '',
  is_important: false,
})

function cleanPayload() {
  return Object.fromEntries(Object.entries(form).map(([key, value]) => [key, value === '' ? null : value]))
}

async function load() {
  if (!isEdit.value) return
  const data = (await api.get(`/schedules/${route.params.id}/`)).data
  Object.assign(form, data)
}

async function save() {
  error.value = ''
  try {
    const payload = cleanPayload()
    const res = isEdit.value
      ? await api.put(`/schedules/${route.params.id}/`, payload)
      : await api.post('/schedules/', payload)
    router.push(`/schedules/${res.data.id}`)
  } catch {
    error.value = '일정을 저장하지 못했습니다. 입력값을 확인해 주세요.'
  }
}

onMounted(load)
</script>
