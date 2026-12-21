import { useEffect, useMemo, useState } from 'react'
import { calcStreak, formatDateCn, shiftDate, todayShanghai, weekdayIndexMondayFirst } from '../lib/date'
import { loadCheckins } from '../lib/storage'

const WEEK_HEADERS = ['一', '二', '三', '四', '五', '六', '日']

export function MePage() {
  const today = todayShanghai()
  const [checkins, setCheckins] = useState<string[]>(() => loadCheckins())

  useEffect(() => {
    const refresh = () => setCheckins(loadCheckins())
    window.addEventListener('storage', refresh)
    return () => window.removeEventListener('storage', refresh)
  }, [])

  const checkinSet = useMemo(() => new Set(checkins), [checkins])
  const streak = calcStreak(checkinSet, today)
  const total = checkinSet.size
  const days = useMemo(() => Array.from({ length: 30 }, (_, index) => shiftDate(today, index - 29)), [today])
  const leading = weekdayIndexMondayFirst(days[0])

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs text-slate-500">连续打卡</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">
            {streak}
            <span className="ml-1 text-sm font-normal text-slate-500">天</span>
          </p>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <p className="text-xs text-slate-500">累计打卡</p>
          <p className="mt-1 text-2xl font-bold text-slate-900">
            {total}
            <span className="ml-1 text-sm font-normal text-slate-500">天</span>
          </p>
        </div>
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex items-baseline justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900">最近 30 天</h2>
          <span className="text-[11px] text-slate-400">
            {days[0]} 至 {days[days.length - 1]}
          </span>
        </div>

        <div className="mt-3 grid grid-cols-7 gap-1.5 text-center">
          {WEEK_HEADERS.map((label) => (
            <div key={label} className="text-[11px] font-medium text-slate-400">
              {label}
            </div>
          ))}
          {Array.from({ length: leading }, (_, index) => (
            <div key={`blank-${index}`} aria-hidden="true" />
          ))}
          {days.map((dayStr) => {
            const checked = checkinSet.has(dayStr)
            const isToday = dayStr === today
            const base = 'flex aspect-square items-center justify-center rounded-lg text-xs '
            const style = checked
              ? `bg-emerald-500 font-semibold text-white${isToday ? ' ring-2 ring-emerald-200' : ''}`
              : isToday
                ? 'border border-slate-300 bg-white font-medium text-slate-700'
                : 'bg-slate-50 text-slate-400'
            return (
              <div
                key={dayStr}
                className={base + style}
                title={`${formatDateCn(dayStr)}${checked ? ' 已打卡' : ''}`}
                aria-label={`${dayStr}${checked ? ' 已打卡' : ''}`}
              >
                {Number(dayStr.slice(8))}
              </div>
            )
          })}
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-slate-500">
          <span className="flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5 rounded bg-emerald-500" />
            已打卡
          </span>
          <span className="flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5 rounded border border-slate-300 bg-white" />
            今天
          </span>
        </div>

        {total === 0 ? (
          <p className="mt-3 rounded-xl bg-slate-50 px-3 py-2 text-xs text-slate-500">
            还没有打卡记录，去
            <a href="#/today" className="font-medium text-blue-600">
              {' '}
              今日页{' '}
            </a>
            完成第一次打卡吧。
          </p>
        ) : null}
      </section>

      <p className="px-1 text-xs leading-relaxed text-slate-400">
        打卡与已学状态仅保存在当前浏览器（localStorage），不跨设备；清理浏览器数据会丢失记录。
      </p>
    </div>
  )
}
