import { useEffect, useState } from 'react'
import { ItemCard } from '../components/ItemCard'
import { CATEGORY_LABEL, CATEGORY_ORDER } from '../lib/categories'
import { loadDay, loadIndex } from '../lib/data'
import { todayShanghai } from '../lib/date'
import type { Category, DayData, Item } from '../types'

type State =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; day: DayData; isFallback: boolean }

export function TodayPage() {
  const [state, setState] = useState<State>({ status: 'loading' })

  useEffect(() => {
    let cancelled = false
    async function run() {
      try {
        const index = await loadIndex()
        const today = todayShanghai()
        const dates = index.days.map((d) => d.date)
        const target = dates.includes(today) ? today : index.latest_date
        const day = await loadDay(target)
        if (!cancelled) setState({ status: 'ready', day, isFallback: target !== today })
      } catch (err) {
        if (!cancelled) {
          setState({ status: 'error', message: err instanceof Error ? err.message : '加载失败' })
        }
      }
    }
    void run()
    return () => {
      cancelled = true
    }
  }, [])

  if (state.status === 'loading') {
    return <p className="rounded-2xl bg-white p-6 text-center text-sm text-slate-500">正在加载今日内容…</p>
  }

  if (state.status === 'error') {
    return (
      <div className="rounded-2xl border border-rose-100 bg-rose-50 p-4 text-sm text-rose-700">
        加载失败：{state.message}
      </div>
    )
  }

  const byCategory = new Map<Category, Item>(state.day.items.map((item) => [item.category, item]))

  return (
    <div className="space-y-3">
      {state.isFallback && (
        <p className="rounded-xl bg-amber-50 px-3 py-2 text-xs text-amber-700">
          今日内容尚未更新，展示最近一天（{state.day.date}）的内容。
        </p>
      )}
      <p className="px-1 text-xs text-slate-400">{state.day.date}</p>
      {CATEGORY_ORDER.map((category) => {
        const item = byCategory.get(category)
        if (item) return <ItemCard key={category} item={item} />
        return (
          <div
            key={category}
            className="rounded-2xl border border-dashed border-slate-200 p-4 text-sm text-slate-400"
          >
            {CATEGORY_LABEL[category]} 暂无内容
          </div>
        )
      })}
    </div>
  )
}
