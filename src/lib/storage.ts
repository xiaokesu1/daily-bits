import type { Category, Item } from '../types'
import { isValidDateStr } from './date'

const CHECKINS_KEY = 'dailybits:v1:checkins'
const LEARNED_KEY = 'dailybits:v1:learned'
const FAVORITES_KEY = 'dailybits:v1:favorites'
const VIEW_KEY = 'dailybits:v1:view'
const CATEGORIES: Category[] = ['industry', 'english', 'other']

export type LearnedState = Partial<Record<string, string[]>>
export type ViewState = Partial<Record<string, Partial<Record<Category, number>>>>

export interface FavoriteRecord {
  saved_at: string
  item: Item
}

export interface FavoriteEntry extends FavoriteRecord {
  key: string
}

function readStorage(key: string): string | null {
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

function writeStorage(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value)
  } catch {
    // localStorage 不可用（隐私模式/配额满）时忽略，仅当前会话内存生效
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

export function isCategory(value: unknown): value is Category {
  return typeof value === 'string' && (CATEGORIES as string[]).includes(value)
}

export function itemKey(item: Item): string {
  return item.url || item.id
}

// ---------------- 打卡 ----------------

export function loadCheckins(): string[] {
  const raw = readStorage(CHECKINS_KEY)
  if (!raw) return []
  try {
    const data: unknown = JSON.parse(raw)
    if (!Array.isArray(data)) return []
    const dates = data.filter((value): value is string => typeof value === 'string' && isValidDateStr(value))
    return Array.from(new Set(dates)).sort()
  } catch {
    return []
  }
}

function saveCheckins(dates: string[]): string[] {
  const normalized = Array.from(new Set(dates)).sort()
  writeStorage(CHECKINS_KEY, JSON.stringify(normalized))
  return normalized
}

export function addCheckin(date: string): string[] {
  return saveCheckins([...loadCheckins(), date])
}

export function removeCheckin(date: string): string[] {
  return saveCheckins(loadCheckins().filter((item) => item !== date))
}

// ---------------- 已学（按条目 URL/id，按日期记录） ----------------

export function loadLearned(): LearnedState {
  const raw = readStorage(LEARNED_KEY)
  if (!raw) return {}
  try {
    const data: unknown = JSON.parse(raw)
    if (!isRecord(data)) return {}
    const result: LearnedState = {}
    for (const [date, value] of Object.entries(data)) {
      if (!isValidDateStr(date) || !Array.isArray(value)) continue
      const keys = Array.from(new Set(value.filter((entry): entry is string => typeof entry === 'string' && entry.length > 0)))
      if (keys.length > 0) result[date] = keys
    }
    return result
  } catch {
    return {}
  }
}

export function learnedItemsForDate(state: LearnedState, date: string): string[] {
  return state[date] ?? []
}

export function setItemLearned(date: string, key: string, learned: boolean): LearnedState {
  const state = loadLearned()
  const current = new Set(state[date] ?? [])
  if (learned) current.add(key)
  else current.delete(key)
  const next = Array.from(current)
  if (next.length > 0) state[date] = next
  else delete state[date]
  writeStorage(LEARNED_KEY, JSON.stringify(state))
  return state
}

// ---------------- 收藏（按 URL 去重，保存条目快照） ----------------

function isStoredItem(value: unknown): value is Item {
  return (
    isRecord(value) &&
    typeof value.title === 'string' &&
    typeof value.url === 'string' &&
    typeof value.id === 'string' &&
    isCategory(value.category)
  )
}

function loadFavoriteMap(): Record<string, FavoriteRecord> {
  const raw = readStorage(FAVORITES_KEY)
  if (!raw) return {}
  try {
    const data: unknown = JSON.parse(raw)
    if (!isRecord(data)) return {}
    const map: Record<string, FavoriteRecord> = {}
    for (const [key, value] of Object.entries(data)) {
      if (!isRecord(value) || !isStoredItem(value.item)) continue
      map[key] = {
        saved_at: typeof value.saved_at === 'string' ? value.saved_at : '',
        item: value.item,
      }
    }
    return map
  } catch {
    return {}
  }
}

export function loadFavorites(): FavoriteEntry[] {
  const map = loadFavoriteMap()
  return Object.entries(map)
    .map(([key, record]) => ({ key, ...record }))
    .sort((a, b) => {
      if (a.saved_at !== b.saved_at) return a.saved_at < b.saved_at ? 1 : -1
      return a.key < b.key ? -1 : a.key > b.key ? 1 : 0
    })
}

export function toggleFavorite(item: Item): FavoriteEntry[] {
  const map = loadFavoriteMap()
  const key = itemKey(item)
  if (map[key]) {
    delete map[key]
  } else {
    map[key] = { saved_at: new Date().toISOString(), item }
  }
  writeStorage(FAVORITES_KEY, JSON.stringify(map))
  return loadFavorites()
}

// ---------------- 推荐切换位置（按日期+分类记当前第几条） ----------------

export function loadViewState(): ViewState {
  const raw = readStorage(VIEW_KEY)
  if (!raw) return {}
  try {
    const data: unknown = JSON.parse(raw)
    if (!isRecord(data)) return {}
    const result: ViewState = {}
    for (const [date, value] of Object.entries(data)) {
      if (!isValidDateStr(date) || !isRecord(value)) continue
      const day: Partial<Record<Category, number>> = {}
      for (const category of CATEGORIES) {
        const index = value[category]
        if (typeof index === 'number' && Number.isInteger(index) && index >= 0) day[category] = index
      }
      if (Object.keys(day).length > 0) result[date] = day
    }
    return result
  } catch {
    return {}
  }
}

export function activeIndexFor(state: ViewState, date: string, category: Category): number {
  const index = state[date]?.[category]
  return typeof index === 'number' && index >= 0 ? index : 0
}

export function setActiveIndex(date: string, category: Category, index: number): ViewState {
  const state = loadViewState()
  state[date] = { ...(state[date] ?? {}), [category]: index }
  writeStorage(VIEW_KEY, JSON.stringify(state))
  return state
}
