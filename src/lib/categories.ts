import type { Category } from '../types'

export const CATEGORY_ORDER: Category[] = ['industry', 'english', 'other']

export const CATEGORY_LABEL: Record<Category, string> = {
  industry: '行业知识',
  english: '英语知识',
  other: '杂谈',
}

export const CATEGORY_META: Record<Category, { label: string; badgeClass: string }> = {
  industry: { label: CATEGORY_LABEL.industry, badgeClass: 'bg-blue-50 text-blue-700' },
  english: { label: CATEGORY_LABEL.english, badgeClass: 'bg-emerald-50 text-emerald-700' },
  other: { label: CATEGORY_LABEL.other, badgeClass: 'bg-amber-50 text-amber-700' },
}
