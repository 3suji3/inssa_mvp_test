<template>
  <section class="page">
    <div class="page-head">
      <div>
        <h1 class="page-title">캘린더</h1>
        <p class="muted">{{ currentMonthLabel }}</p>
      </div>
      <div class="toolbar">
        <button class="secondary" @click="moveMonth(-1)">이전 달</button>
        <button class="secondary" @click="goToday">오늘</button>
        <button class="secondary" @click="moveMonth(1)">다음 달</button>
        <select v-model="category">
          <option value="">전체</option>
          <option v-for="[value, label] in categories" :key="value" :value="value">{{ label }}</option>
        </select>
        <RouterLink to="/schedules/new"><button>일정 추가</button></RouterLink>
      </div>
    </div>

    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="loading" class="loading">캘린더 데이터를 불러오는 중입니다...</p>

    <div class="calendar-month">
      <div v-for="weekday in weekdays" :key="weekday" class="weekday">{{ weekday }}</div>
      <button
        v-for="day in calendarDays"
        :key="day.key"
        class="day-cell"
        :class="{ today: day.isToday, selected: day.date === selectedDate, muted: !day.inMonth }"
        @click="day.date && (selectedDate = day.date)"
      >
        <div class="day-top">
          <span class="day-num">{{ day.label }}</span>
          <span v-if="day.isToday" class="today-label">오늘</span>
        </div>
        <div class="day-events">
          <RouterLink
            v-for="schedule in visibleSchedules(day.date)"
            :key="schedule.id"
            class="pill"
            :class="{ urgent: isPriority(schedule) }"
            :title="schedule.title"
            :to="`/schedules/${schedule.id}`"
            @click.stop
          >
            {{ schedule.title }}
          </RouterLink>
          <span v-if="extraCount(day.date) > 0" class="more">+{{ extraCount(day.date) }}개 더</span>
        </div>
      </button>
    </div>

    <div class="card" style="margin-top:16px">
      <h2>{{ selectedDate }} 일정</h2>
      <div class="list">
        <ScheduleItem v-for="schedule in schedulesByDate[selectedDate] || []" :key="schedule.id" :schedule="schedule" />
        <p v-if="!(schedulesByDate[selectedDate] || []).length" class="muted">선택한 날짜에 일정이 없습니다.</p>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { api, categories } from '../api'
import ScheduleItem from '../components/ScheduleItem.vue'

const now = new Date()
const monthCursor = ref(new Date(now.getFullYear(), now.getMonth(), 1))
const selectedDate = ref(toDateKey(now))
const category = ref('')
const schedules = ref([])
const loading = ref(false)
const error = ref('')
const weekdays = ['일', '월', '화', '수', '목', '금', '토']

const currentMonthLabel = computed(() => `${monthCursor.value.getFullYear()}년 ${monthCursor.value.getMonth() + 1}월`)

const calendarDays = computed(() => {
  const year = monthCursor.value.getFullYear()
  const month = monthCursor.value.getMonth()
  const first = new Date(year, month, 1)
  const start = new Date(year, month, 1 - first.getDay())
  return Array.from({ length: 42 }, (_, index) => {
    const date = new Date(start)
    date.setDate(start.getDate() + index)
    const dateKey = toDateKey(date)
    return {
      key: `${dateKey}-${index}`,
      date: dateKey,
      label: date.getDate(),
      inMonth: date.getMonth() === month,
      isToday: dateKey === toDateKey(new Date()),
    }
  })
})

const schedulesByDate = computed(() => {
  const grouped = {}
  for (const schedule of schedules.value) {
    const key = schedule.start_date
    if (!key) continue
    grouped[key] = grouped[key] || []
    grouped[key].push(schedule)
  }
  for (const key of Object.keys(grouped)) {
    grouped[key].sort((a, b) => `${a.start_time || ''}${a.title}`.localeCompare(`${b.start_time || ''}${b.title}`))
  }
  return grouped
})

function toDateKey(date) {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function visibleSchedules(date) {
  return (schedulesByDate.value[date] || []).slice(0, 3)
}

function extraCount(date) {
  return Math.max((schedulesByDate.value[date] || []).length - 3, 0)
}

function isPriority(schedule) {
  return ['monthly_exam', 'subject_exam', 'application'].includes(schedule.category) || schedule.is_important
}

function moveMonth(delta) {
  monthCursor.value = new Date(monthCursor.value.getFullYear(), monthCursor.value.getMonth() + delta, 1)
}

function goToday() {
  const today = new Date()
  monthCursor.value = new Date(today.getFullYear(), today.getMonth(), 1)
  selectedDate.value = toDateKey(today)
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const params = {}
    if (category.value) params.category = category.value
    const res = await api.get('/schedules/', { params })
    schedules.value = res.data
  } catch {
    error.value = '캘린더 데이터를 불러오지 못했습니다.'
  } finally {
    loading.value = false
  }
}

watch(category, load)
onMounted(load)
</script>
