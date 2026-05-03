import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import App from './App.vue'
import HomeView from './views/HomeView.vue'
import CalendarView from './views/CalendarView.vue'
import ScheduleDetailView from './views/ScheduleDetailView.vue'
import ScheduleFormView from './views/ScheduleFormView.vue'
import OCRUploadView from './views/OCRUploadView.vue'
import ChatView from './views/ChatView.vue'
import NoticeView from './views/NoticeView.vue'
import MyStatusView from './views/MyStatusView.vue'
import './styles.css'

const routes = [
  { path: '/', component: HomeView },
  { path: '/calendar', component: CalendarView },
  { path: '/schedules/new', component: ScheduleFormView },
  { path: '/schedules/:id', component: ScheduleDetailView },
  { path: '/schedules/:id/edit', component: ScheduleFormView },
  { path: '/ocr', component: OCRUploadView },
  { path: '/chat', component: ChatView },
  { path: '/notices', component: NoticeView },
  { path: '/my-status', component: MyStatusView },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

createApp(App).use(router).mount('#app')
