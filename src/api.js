import axios from 'axios'

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8010'

export const api = axios.create({
  baseURL: `${API_BASE_URL.replace(/\/$/, '')}/api`,
})

export const categories = [
  ['monthly_exam', '월말평가'],
  ['subject_exam', '과목평가'],
  ['special_lecture', '특강'],
  ['application', '신청'],
  ['project', '프로젝트'],
  ['personal', '개인 일정'],
]

export function categoryLabel(value) {
  return categories.find(([key]) => key === value)?.[1] || value
}

export function ddayLabel(schedule) {
  if (schedule.d_day === null || schedule.d_day === undefined) return '날짜 확인 필요'
  if (schedule.d_day === 0) return 'D-Day'
  if (schedule.d_day > 0) return `D-${schedule.d_day}`
  return `D+${Math.abs(schedule.d_day)}`
}

export function getNotices({ page = 1, pageSize = 10, search = '' } = {}) {
  return api.get('/notices/', {
    params: {
      page,
      page_size: pageSize,
      search: search || undefined,
    },
  })
}

export function uploadNormalizedData(file) {
  const formData = new FormData()
  formData.append('file', file)
  return api.post('/sync/upload-json/', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}
