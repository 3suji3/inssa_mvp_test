<template>
  <section class="page">
    <div class="page-head">
      <h1 class="page-title">공지</h1>
    </div>
    <div class="grid two">
      <form class="card form" @submit.prevent="create">
        <h2>공지 등록</h2>
        <p v-if="error" class="error">{{ error }}</p>
        <label class="field">제목<input v-model="form.title" required /></label>
        <label class="field">내용<textarea v-model="form.content" /></label>
        <label class="field">이미지 URL<input v-model="form.image_url" /></label>
        <label class="field">원본 URL<input v-model="form.original_url" /></label>
        <button>등록</button>
      </form>
      <div class="card">
        <h2>공지 목록</h2>
        <div class="list">
          <button v-for="notice in notices" :key="notice.id" class="item" style="text-align:left;color:#172033;background:white" @click="selected = notice">
            <strong>{{ notice.title }}</strong>
            <p class="muted">{{ notice.content.slice(0, 80) }}</p>
          </button>
        </div>
      </div>
    </div>
    <div v-if="selected" class="card" style="margin-top:16px">
      <h2>{{ selected.title }}</h2>
      <p>{{ selected.content }}</p>
      <img v-if="selected.image_url" :src="selected.image_url" style="max-width:100%; border-radius:8px" />
      <p v-if="selected.original_url"><a :href="selected.original_url" target="_blank">원본 보기</a></p>
    </div>
  </section>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { api } from '../api'

const notices = ref([])
const selected = ref(null)
const error = ref('')
const form = reactive({ title: '', content: '', image_url: '', original_url: '' })

async function load() {
  notices.value = (await api.get('/notices/')).data
  if (!selected.value && notices.value.length) selected.value = notices.value[0]
}

async function create() {
  error.value = ''
  try {
    await api.post('/notices/', form)
    Object.assign(form, { title: '', content: '', image_url: '', original_url: '' })
    await load()
  } catch {
    error.value = '공지 등록에 실패했습니다.'
  }
}

onMounted(load)
</script>
