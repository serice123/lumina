import { createRouter, createWebHistory } from 'vue-router'
import AppLayout from '@/layouts/AppLayout.vue'

/* 页面按需加载，避免首屏一次性拉取全部视图代码 */
const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    {
      path: '/',
      component: AppLayout,
      children: [
        { path: '', redirect: 'knowledge' },
        { path: 'knowledge', name: 'knowledge', component: () => import('@/views/KnowledgeView.vue') },
        { path: 'news', name: 'news', component: () => import('@/views/NewsView.vue') },
        { path: 'news/:id', name: 'news-detail', component: () => import('@/views/NewsDetailView.vue') },
        { path: 'review', name: 'review', component: () => import('@/views/QuestionReviewView.vue') },
        { path: 'practice', name: 'practice', component: () => import('@/views/PracticeView.vue') },
        { path: 'terms', name: 'terms', component: () => import('@/views/TermsView.vue') },
        { path: 'wrong', name: 'wrong', component: () => import('@/views/WrongBookView.vue') },
        { path: 'plans', name: 'plans', component: () => import('@/views/ReviewPlanView.vue') },
        /* 旧书签兼容：独立统计页已退役，落到错题本 */
        { path: 'stats', redirect: { name: 'wrong' } },
      ],
    },
  ],
})

export default router
