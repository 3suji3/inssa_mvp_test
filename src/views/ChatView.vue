<template>
  <section class="page">
    <h1 class="page-title">SSAFY AI 비서</h1>
    <div class="card chat-box">
      <div v-for="(msg, index) in messages" :key="index" class="message" :class="msg.role">
        {{ msg.text }}
        <div v-if="msg.sources?.length" style="margin-top:10px">
          <strong>근거</strong>
          <ul>
            <li v-for="source in msg.sources" :key="source.title">{{ source.type }} · {{ source.title }} <span v-if="source.date">({{ source.date }})</span></li>
          </ul>
        </div>
      </div>
      <p v-if="error" class="error">{{ error }}</p>
      <form class="toolbar" @submit.prevent="send">
        <input v-model="message" style="flex:1; padding:11px; border:1px solid #cbd5e1; border-radius:8px" placeholder="이번 주 시험 일정 알려줘" />
        <button :disabled="loading">{{ loading ? '답변 중...' : '전송' }}</button>
      </form>
    </div>
  </section>
</template>

<script setup>
import { ref } from 'vue'
import { api } from '../api'

const message = ref('')
const messages = ref([
  { role: 'ai', text: '저장된 SSAFY 일정/공지 안에서만 답변합니다. 근거가 부족하면 확인 필요라고 말할게요.' },
])
const loading = ref(false)
const error = ref('')

async function send() {
  if (!message.value.trim()) return
  const userText = message.value
  messages.value.push({ role: 'user', text: userText })
  message.value = ''
  loading.value = true
  error.value = ''
  try {
    const res = await api.post('/ai/chat/', { message: userText })
    messages.value.push({
      role: 'ai',
      text: `${res.data.answer}${res.data.need_verification ? '\n\n확인 필요' : ''}`,
      sources: res.data.sources,
    })
  } catch {
    error.value = 'AI 답변을 생성하지 못했습니다.'
  } finally {
    loading.value = false
  }
}
</script>
