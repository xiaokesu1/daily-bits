import { useEffect, useRef, useState } from 'react'
import { ItemCard } from '../components/ItemCard'
import { CATEGORY_LABEL, CATEGORY_ORDER } from '../lib/categories'
import { loadDay, loadIndex } from '../lib/data'
import { formatDateCn, todayShanghai } from '../lib/date'
import { itemKey, learnedItemsForDate, loadCheckins, loadFavorites, loadLearned, toggleFavorite } from '../lib/storage'
import type { Category, DayData, IndexData, Item } from '../types'

type IndexState =
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'ready'; index: IndexData }

type DetailState =
  | { status: 'idle' }
  | { status: 'loading'; date: string }
  | { status: 'error'; date: string; message: string }
  | { status: 'ready'; date: string; day: DayData }

const MAX_HISTORY_DAYS = 30

export function HistoryPage() {
  const [indexState, setIndexState] = useState<IndexState>({ status: 'loading' })
  const [reloadKey, setReloadKey] = useState(0)
  const [detail, setDetail] = useState<DetailState>({ status: 'idle' })
  const requestId = useRef(0)
  const [checkins] = useState<string[]>(() => loadCheckins())
  const [learned] = useState(() => loadLearned())
  const [favorites, setFavorites] = useState(() => loadFavorites())
  const today = todayShanghai()

  useEffect(() => {
    let cancelled = false
    setIndexState({ status: 'loading' })
    async function run() {
      try {
        const index = await loadIndex()
        if (!cancelled) setIndexState({ status: 'ready', index })
      } catch (err) {
        if (!cancelled) {
          setIndexState({ status: 'error', message: err instanceof Error ? err.message : '加载失败' })
        }
      }
    }
    void run()
    return () => {
      cancelled = true
    }
  }, [reloadKey])

  async function openDay(date: string) {
    const id = ++requestId.current
    setDetail({ status: 'loading', date })
    try {
      const day = await loadDay(date)
      if (id === requestId.current) setDetail({ status: 'ready', date, day })
    } catch (err) {
      if (id === requestId.current) {
        setDetail({ status: 'error', date, message: err instanceof Error ? err.message : '加载失败' })
      }
    }
  }

  function handleToggleDay(date: string) {
    if (detail.status !== 'idle' && detail.date === date) {
      requestId.current += 1
      setDetail({ status: 'idle' })
      return
    }
    void openDay(date)
  }

  function handleToggleFavorite(item: Item) {
    setFavorites(toggleFavorite(item))
  }

  if (indexState.status === 'loading') {
    return (
      <div className="space-y-2" aria-label="正在加载历史列表">
        {[0, 1, 2].map((index) => (
          <div key={index} className="h-24 animate-pulse rounded-2xl border border-slate-200 bg-white" />
        ))}
      </div>
    )
  }

  if (indexState.status === 'error') {
    return (
      <div className="rounded-2xl border border-rose-100 bg-rose-50 p-4 text-sm text-rose-700">
        <p>历史列表加载失败：{indexState.message}</p>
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

  const days = indexState.index.days.slice(0, MAX_HISTORY_DAYS)
  if (days.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white/70 p-6 text-center">
        <p className="text-sm text-slate-600">还没有历史内容（默认保留最近 30 天）。</p>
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

  const checkinSet = new Set(checkins)
  const favoriteKeys = new Set(favorites.map((entry) => entry.key))

  return (
    <div className="space-y-3">
      <p className="px-1 text-xs text-slate-400">保留最近 30 天，共 {days.length} 天；点开查看当天全部推荐内容。</p>
      <ul className="space-y-2">
        {days.map((dayEntry) => {
          const isOpen = detail.status !== 'idle' && detail.date === dayEntry.date
          const checked = checkinSet.has(dayEntry.date)
          return (
            <li key={dayEntry.date} className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
              <button
                type="button"
                onClick={() => handleToggleDay(dayEntry.date)}
                aria-expanded={isOpen}
                className="w-full p-4 text-left active:bg-slate-50"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-slate-900">{formatDateCn(dayEntry.date)}</span>
                    {dayEntry.date === today ? (
                      <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">今天</span>
                    ) : null}
                    {checked ? (
                      <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700">已打卡</span>
                    ) : null}
                  </div>
                  <span className="shrink-0 text-xs text-slate-400">{isOpen ? '收起' : '查看'}</span>
                </div>
                <div className="mt-2 space-y-1">
                  {CATEGORY_ORDER.map((category: Category) => {
                    const title = dayEntry.titles?.[category]
                    if (!title) return null
                    return (
                      <p key={category} className="truncate text-xs text-slate-500">
                        <span className="text-slate-400">{CATEGORY_LABEL[category]} · </span>
                        {title}
                      </p>
                    )
                  })}
                </div>
              </button>

              {isOpen ? (
                <div className="border-t border-slate-100 bg-slate-50/60 p-3">
                  {detail.status === 'loading' ? (
                    <div className="space-y-2" aria-label="正在加载当天内容">
                      {[0, 1, 2].map((index) => (
                        <div key={index} className="h-24 animate-pulse rounded-xl bg-white" />
                      ))}
                    </div>
                  ) : null}
                  {detail.status === 'error' ? (
                    <div className="rounded-xl bg-rose-50 p-3 text-xs text-rose-700">
                      <p>加载失败：{detail.message}</p>
                      <button
                        type="button"
                        onClick={() => void openDay(dayEntry.date)}
                        className="mt-2 rounded-lg border border-rose-200 bg-white px-3 py-1 text-xs font-medium text-rose-700"
                      >
                        重试
                      </button>
                    </div>
                  ) : null}
                  {detail.status === 'ready'
                    ? (() => {
                        const groups = new Map<Category, Item[]>()
                        for (const category of CATEGORY_ORDER) groups.set(category, [])
                        for (const item of detail.day.items) {
                          const group = groups.get(item.category)
                          if (group) group.push(item)
                        }
                        const learnedKeys = new Set(learnedItemsForDate(learned, detail.date))
                        return (
                          <div className="space-y-3">
                            {CATEGORY_ORDER.map((category) => {
                              const group = groups.get(category) ?? []
                              if (group.length === 0) {
                                return (
                                  <div
                                    key={category}
                                    className="rounded-xl border border-dashed border-slate-200 bg-white p-3 text-xs text-slate-400"
                                  >
                                    {CATEGORY_LABEL[category]} 暂无内容
                                  </div>
                                )
                              }
                              return (
                                <div key={category} className="space-y-2">
                                  {group.map((item) => {
                                    const key = itemKey(item)
                                    return (
                                      <ItemCard
                                        key={item.id}
                                        item={item}
                                        learned={learnedKeys.has(key)}
                                        readOnly
                                        favorite={favoriteKeys.has(key)}
                                        onToggleFavorite={() => handleToggleFavorite(item)}
                                      />
                                    )
                                  })}
                                </div>
                              )
                            })}
                          </div>
                        )
                      })()
                    : null}
                </div>
              ) : null}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
