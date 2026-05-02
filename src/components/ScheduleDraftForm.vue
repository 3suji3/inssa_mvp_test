<template>
  <form class="form" @submit.prevent="save">
    <label class="field">제목<input v-model="local.title" /></label>
    <label class="field">카테고리<select v-model="local.category"><option v-for="[value, label] in categories" :key="value" :value="value">{{ label }}</option></select></label>
    <div class="grid two">
      <label class="field">시작일<input type="date" v-model="local.start_date" /></label>
      <label class="field">종료일<input type="date" v-model="local.end_date" /></label>
    </div>
    <label class="field">설명<textarea v-model="local.description" /></label>
    <label><input type="checkbox" v-model="local.is_important" /> 중요 일정</label>
    <p class="muted">신뢰도 {{ local.confidence }} · {{ local.need_review ? '확인 필요' : '확인됨' }}</p>
    <button>일정 저장</button>
  </form>
</template>

<script setup>
import { reactive, watch } from 'vue'
import { api, categories } from '../api'

const props = defineProps({ draft: { type: Object, required: true } })
const emit = defineEmits(['saved'])
const local = reactive({})

watch(() => props.draft, (value) => Object.assign(local, value), { immediate: true })

function cleanPayload() {
  return Object.fromEntries(Object.entries(local).map(([key, value]) => [key, value === '' ? null : value]))
}

async function save() {
  await api.post('/schedules/', cleanPayload())
  emit('saved')
}
</script>
