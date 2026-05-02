<template>
  <section class="page">
    <p v-if="error" class="error">{{ error }}</p>
    <div v-if="schedule" class="card">
      <div class="page-head">
        <div>
          <h1 class="page-title">{{ schedule.title }}</h1>
          <p class="muted">{{ categoryLabel(schedule.category) }} · {{ schedule.start_date || '날짜 확인 필요' }}</p>
        </div>
        <div class="toolbar">
          <RouterLink :to="`/schedules/${schedule.id}/edit`"><button>수정</button></RouterLink>
          <button class="danger" @click="remove">삭제</button>
        </div>
      </div>
      <p v-if="schedule.exam_alert" class="error">{{ schedule.exam_alert }}</p>
      <p>{{ schedule.description }}</p>
      <p v-if="schedule.source_notice_url"><a :href="schedule.source_notice_url" target="_blank">원본 공지 보기</a></p>
    </div>
  </section>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, categoryLabel } from '../api'

const route = useRoute()
const router = useRouter()
const schedule = ref(null)
const error = ref('')

async function load() {
  try {
    schedule.value = (await api.get(`/schedules/${route.params.id}/`)).data
  } catch {
    error.value = '일정을 불러오지 못했습니다.'
  }
}

async function remove() {
  await api.delete(`/schedules/${route.params.id}/`)
  router.push('/calendar')
}

onMounted(load)
</script>
