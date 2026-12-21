import { useEffect, useMemo, useState } from 'react'
import { ItemCard } from '../components/ItemCard'
import { CATEGORY_LABEL, CATEGORY_ORDER } from '../lib/categories'
import { loadDay, loadIndex } from '../lib/data'
import { calcStreak, formatDateCn, todayShanghai } from '../lib/date'
import {
  activeIndexFor,
  addCheckin,
  itemKey,
  learnedItemsForDate,
  loadCheckins,
  loadFavorites,
  loadLearned,
  loadViewState,
  removeCheckin,
  setActiveIndex,
  setItemLearned,
  toggleFavorite,
} from '../lib/storage'
import type { Category, DayData, Item } from '../types'

type State =
  | { status: 'loading' }
  | { status: 'empty' }
  | { status: 'error'; message: string }
  | { status: 'ready'; day: DayData; isFallback: boolean }

export function TodayPage() {
  const [state, setState] = useState<State>({ status: 'loading' })
  const [reloadKey, setReloadKey] = useState(0)
  const [checkins, setCheckins] = useState<string[]>(() => loadCheckins())
  const [learned, setLearned] = useState(() => loadLearned())
  const [viewState, setViewState] = useState(() => loadViewState())
  const [favorites, setFavorites] = useState(() => loadFavorites())

  useEffect(() => {
    let cancelled = false
    setState({ status: 'loading' })
    async function run() {
      try {
        const index = await loadIndex()
        const dates = index.days.map((day) => day.date)
        if (dates.length === 0) {
          if (!cancelled) setState({ status: 'empty' })
          return
        }
        const today = todayShanghai()
        const preferred = dates.includes(today) ? today : dates.includes(index.latest_date) ? index.latest_date : dates[0]
        const ordered = Array.from(new Set([preferred, ...(index.latest_date ? [index.latest_date] : []), ...dates]))
        let lastError: unknown = null
        for (const candidate of ordered) {
          try {
            const day = await loadDay(candidate)
            if (day.items.length === 0) continue
            if (!cancelled) setState({ status: 'ready', day, isFallback: candidate !== today })
            return
          } catch (err) {
            lastError = err
          }
        }
        throw lastError instanceof Error ? lastError : new Error('暂无可展示的内容')
      } catch (err) {
        if (!cancelled) setState({ status: 'error', message: err instanceof Error ? err.message : '加载失败' })
      }
    }
    void run()
    return () => {
      cancelled = true
    }
  }, [reloadKey])

  const today = todayShanghai()
  const checkedIn = checkins.includes(today)
  const streak = useMemo(() => calcStreak(checkins, today), [checkins, today])
  const learnedKeys = useMemo(() => learnedItemsForDate(learned, today), [learned, today])
  const favoriteKeys = useMemo(() => new Set(favorites.map((entry) => entry.key)), [favorites])

  const groups = useMemo(() => {
    const map = new Map<Category, Item[]>()
    for (const category of CATEGORY_ORDER) map.set(category, [])
    if (state.status === 'ready') {
      for (const item of state.day.items) {
        const group = map.get(item.category)
        if (group) group.push(item)
      }
    }
    return map
  }, [state])

  const learnedCount = useMemo(() => {
    const learnedSet = new Set(learnedKeys)
    let count = 0
    for (const group of groups.values()) {
      for (const item of group) {
        if (learnedSet.has(itemKey(item))) count += 1
      }
    }
    return count
  }, [groups, learnedKeys])

  function handleCheckin() {
    setCheckins(checkedIn ? removeCheckin(today) : addCheckin(today))
  }

  function handleToggleLearned(item: Item) {
    const key = itemKey(item)
    const isLearned = learnedKeys.includes(key)
    setLearned(setItemLearned(today, key, !isLearned))
  }

  function handleToggleFavorite(item: Item) {
    setFavorites(toggleFavorite(item))
  }

  function handleNextRecommendation(category: Category, length: number) {
    if (length <= 1) return
    const current = activeIndexFor(viewState, today, category)
    const clamped = Math.min(Math.max(current, 0), length - 1)
    setViewState(setActiveIndex(today, category, (clamped + 1) % length))
  }

  if (state.status === 'loading') {
    return (
      <div className="space-y-3" aria-label="正在加载今日内容">
        <div className="h-4 w-28 animate-pulse rounded bg-slate-200" />
        {[0, 1, 2].map((index) => (
          <div key={index} className="h-36 animate-pulse rounded-2xl border border-slate-200 bg-white" />
        ))}
      </div>
    )
  }

  if (state.status === 'empty') {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white/70 p-6 text-center">
        <p className="text-sm text-slate-600">还没有内容，等待每日更新。</p>
        <button
          type="button"
          onClick={() => setReloadKey((key) => key + 1)}
          className="mt-3 rounded-xl border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700 active:bg-slate-50"
        >
          重新加载
        </button>
      </div>
    )
  }

  if (state.status === 'error') {
    return (
      <div className="rounded-2xl border border-rose-100 bg-rose-50 p-4 text-sm text-rose-700">
        <p>加载失败：{state.message}</p>
        <button
          type="button"
          onClick={() => setReloadKey((key) => key + 1)}
          className="mt-3 rounded-lg border border-rose-200 bg-white px-3 py-1.5 text-xs font-medium text-rose-700 active:bg-rose-50"
        >
          重试
        </button>
      </div>
    )
  }

  const shownDate = state.day.date

  return (
    <div className="space-y-3">
      {state.isFallback ? (
        <p className="rounded-xl bg-amber-50 px-3 py-2 text-xs leading-relaxed text-amber-700">
          今日内容尚未更新，展示最近一天（{shownDate}）的内容。
        </p>
      ) : null}

      <div className="flex items-center justify-between px-1">
        <p className="text-xs text-slate-400">{formatDateCn(shownDate)}</p>
        <p className="text-xs text-slate-400">已学 {learnedCount} 条</p>
      </div>

      {CATEGORY_ORDER.map((category) => {
        const group = groups.get(category) ?? []
        if (group.length === 0) {
          return (
            <div
              key={category}
              className="rounded-2xl border border-dashed border-slate-200 p-4 text-sm text-slate-400"
            >
              {CATEGORY_LABEL[category]} 暂无内容
            </div>
          )
        }
        const rawIndex = activeIndexFor(viewState, today, category)
        const activeIndex = Math.min(Math.max(rawIndex, 0), group.length - 1)
        const item = group[activeIndex]
        const key = itemKey(item)
        return (
          <div key={category} className="space-y-1.5">
            {group.length > 1 ? (
              <div className="flex items-center justify-between px-1 text-xs text-slate-500">
                <span>推荐 {activeIndex + 1}/{group.length}</span>
                <button
                  type="button"
                  onClick={() => handleNextRecommendation(category, group.length)}
                  className="rounded-full border border-slate-200 bg-white px-3 py-1 font-medium text-slate-600 active:bg-slate-50"
                >
                  换一条
                </button>
              </div>
            ) : null}
            <ItemCard
              item={item}
              learned={learnedKeys.includes(key)}
              onToggleLearned={() => handleToggleLearned(item)}
              favorite={favoriteKeys.has(key)}
              onToggleFavorite={() => handleToggleFavorite(item)}
            />
          </div>
        )
      })}

      <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex items-center justify-between gap-3">
          <div className="min-w-0">
            <p className="text-sm font-medium text-slate-900">
              {checkedIn ? '今日已打卡' : '看完了就打个卡吧'}
            </p>
            <p className="mt-1 text-xs leading-relaxed text-slate-500">
              {checkedIn
                ? `已连续打卡 ${streak} 天（记录仅保存在本浏览器）`
                : streak > 0
                  ? `当前连续 ${streak} 天，今天打卡别断`
                  : '打卡与已学/收藏状态仅保存在本浏览器'}
            </p>
          </div>
          {checkedIn ? (
            <div className="flex shrink-0 flex-col items-end gap-1">
              <span className="rounded-full bg-emerald-50 px-3 py-1.5 text-sm font-medium text-emerald-700">
                已打卡
              </span>
              <button
                type="button"
                onClick={handleCheckin}
                className="text-xs text-slate-400 underline-offset-2 hover:underline"
              >
                撤销
              </button>
            </div>
          ) : (
            <button
              type="button"
              onClick={handleCheckin}
              className="shrink-0 rounded-xl bg-slate-900 px-4 py-2.5 text-sm font-medium text-white active:scale-[0.98]"
            >
              完成今日打卡
            </button>
          )}
        </div>
      </section>
    </div>
  )
}
