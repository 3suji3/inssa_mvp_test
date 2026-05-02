<template>
  <section class="page">
    <div class="page-head">
      <h1 class="page-title">공지 목록</h1>
    </div>

    <div class="card" style="margin-bottom:16px">
      <div class="toolbar">
        <input
          v-model="searchInput"
          class="search-input"
          placeholder="공지 제목 또는 내용을 검색하세요"
          @keyup.enter="applySearch"
        />
        <button @click="applySearch" :disabled="loading">검색</button>
        <button class="secondary" @click="resetSearch" :disabled="loading">초기화</button>
        <select v-model.number="pageSize" @change="changePageSize">
          <option :value="10">10개</option>
          <option :value="20">20개</option>
          <option :value="50">50개</option>
        </select>
      </div>
      <p class="muted">총 {{ count }}개 중 {{ page }}페이지 / {{ totalPages }}페이지</p>
    </div>

    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="loading" class="loading">공지를 불러오는 중입니다...</p>

    <div class="grid two">
      <div class="card">
        <div class="list">
          <button
            v-for="notice in notices"
            :key="notice.id"
            class="item notice-list-item"
            :class="{ selected: selected?.id === notice.id }"
            @click="selected = notice"
          >
            <strong>{{ notice.title }}</strong>
            <span class="muted">{{ formatDate(notice.published_at || notice.created_at) }}</span>
            <p class="muted">{{ preview(notice.content) }}</p>
          </button>
          <p v-if="!notices.length && !loading" class="muted">표시할 공지가 없습니다.</p>
        </div>

        <div class="pagination">
          <button class="secondary" @click="goPage(page - 1)" :disabled="page <= 1 || loading">이전</button>
          <button
            v-for="pageNumber in pageNumbers"
            :key="pageNumber"
            class="secondary"
            :class="{ active: pageNumber === page }"
            @click="goPage(pageNumber)"
            :disabled="loading"
          >
            {{ pageNumber }}
          </button>
          <button class="secondary" @click="goPage(page + 1)" :disabled="page >= totalPages || loading">다음</button>
        </div>
      </div>

      <div class="card notice-detail">
        <template v-if="selected">
          <h2>{{ selected.title }}</h2>
          <p class="muted">{{ formatDate(selected.published_at || selected.created_at) }}</p>
          <p class="notice-content">{{ selected.content }}</p>
          <img v-if="selected.image_url" :src="selected.image_url" />
          <p v-if="selected.original_url || selected.detail_url">
            <a :href="selected.original_url || selected.detail_url" target="_blank">원본 보기</a>
          </p>
        </template>
        <p v-else class="muted">왼쪽 목록에서 공지를 선택하세요.</p>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { getNotices } from '../api'

const notices = ref([])
const selected = ref(null)
const page = ref(1)
const pageSize = ref(10)
const totalPages = ref(1)
const count = ref(0)
const search = ref('')
const searchInput = ref('')
const loading = ref(false)
const error = ref('')

const pageNumbers = computed(() => {
  const start = Math.max(1, page.value - 2)
  const end = Math.min(totalPages.value, start + 4)
  return Array.from({ length: end - start + 1 }, (_, index) => start + index)
})

function preview(content) {
  const text = (content || '').replace(/\s+/g, ' ').trim()
  return text.length > 110 ? `${text.slice(0, 110)}...` : text
}

function formatDate(value) {
  if (!value) return ''
  return String(value).slice(0, 10)
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const res = await getNotices({ page: page.value, pageSize: pageSize.value, search: search.value })
    notices.value = res.data.results
    page.value = res.data.page
    pageSize.value = res.data.page_size
    totalPages.value = res.data.total_pages
    count.value = res.data.count
    selected.value = notices.value.find((notice) => notice.id === selected.value?.id) || notices.value[0] || null
  } catch {
    error.value = '공지 목록을 불러오지 못했습니다.'
  } finally {
    loading.value = false
  }
}

function applySearch() {
  search.value = searchInput.value.trim()
  page.value = 1
  load()
}

function resetSearch() {
  searchInput.value = ''
  search.value = ''
  page.value = 1
  load()
}

function goPage(nextPage) {
  if (nextPage < 1 || nextPage > totalPages.value) return
  page.value = nextPage
  load()
}

function changePageSize() {
  page.value = 1
  load()
}

onMounted(load)
</script>
