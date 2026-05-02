<template>
  <RouterLink :to="`/schedules/${schedule.id}`" class="item" :class="{ important: schedule.is_important || schedule.exam_alert }">
    <div class="toolbar" style="justify-content:space-between">
      <strong>{{ schedule.title }}</strong>
      <span class="badge" :class="{ red: schedule.is_important || schedule.exam_alert }">{{ ddayLabel(schedule) }}</span>
    </div>
    <div class="muted">{{ categoryLabel(schedule.category) }} · {{ schedule.start_date || '날짜 확인 필요' }}</div>
    <p v-if="schedule.exam_alert" class="error">{{ schedule.exam_alert }}</p>
  </RouterLink>
</template>

<script setup>
import { categoryLabel, ddayLabel } from '../api'

defineProps({
  schedule: { type: Object, required: true },
})
</script>
