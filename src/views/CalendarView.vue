<template>
  <section class="page">
    <div class="page-head">
      <h1 class="page-title">캘린더</h1>
      <div class="toolbar">
        <input type="month" v-model="monthKey" />
        <select v-model="category">
          <option value="">전체</option>
          <option v-for="[value, label] in categories" :key="value" :value="value">{{ label }}</option>
        </select>
        <RouterLink to="/schedules/new"><button>일정 추가</button></RouterLink>
      </div>
    </div>
    <p v-if="error" class="error">{{ error }}</p>
    <div class="calendar-grid">
      <button v-for="day in days" :key="day.date" class="day-cell" :class="{ today: day.isToday, selected: day.date === selectedDate }" @click="selectedDate = day.date">
        <div class="day-num">{{ day.label }}</div>
        <RouterLink v-for="schedule in schedulesByDate[day.date] || []" :key="schedule.id" class="pill" :to="`/schedules/${schedule.id}`">
          {{ schedule.title }}
        </RouterLink>
      </button>
    </div>
    <div class="card" style="margin-top:16px">
      <h2>{{ selectedDate }} 일정</h2>
      <div class="list">
        <ScheduleItem v-for="schedule in schedulesByDate[selectedDate] || []" :key="schedule.id" :schedule="schedule" />
        <p v-if="!(schedulesByDate[selectedDate] || []).length" class="muted">선택한 날짜의 일정이 없습니다.</p>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { api, categories } from '../api'
import ScheduleItem from '../components/ScheduleItem.vue'

const today = new Date()
const monthKey = ref(`${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}`)
const selectedDate = ref(today.toISOString().slice(0, 10))
const category = ref('')
const schedules = ref([])
const error = ref('')

const days = computed(() => {
  const [year, month] = monthKey.value.split('-').map(Number)
  const last = new Date(year, month, 0).getDate()
  return Array.from({ length: last }, (_, index) => {
    const date = `${year}-${String(month).padStart(2, '0')}-${String(index + 1).padStart(2, '0')}`
    return { date, label: index + 1, isToday: date === new Date().toISOString().slice(0, 10) }
  })
})

const schedulesByDate = computed(() => schedules.value.reduce((acc, schedule) => {
  const key = schedule.start_date || 'unknown'
  acc[key] = acc[key] || []
  acc[key].push(schedule)
  return acc
}, {}))

async function load() {
  error.value = ''
  try {
    const params = {}
    if (category.value) params.category = category.value
    const res = await api.get('/schedules/', { params })
    schedules.value = res.data
  } catch {
    error.value = '캘린더 데이터를 불러오지 못했습니다.'
  }
}

watch(category, load)
onMounted(load)
</script>
