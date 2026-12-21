import type { Category } from '../types'
import { isValidDateStr } from './date'

const CHECKINS_KEY = 'dailybits:v1:checkins'
const READ_KEY = 'dailybits:v1:read'
const CATEGORIES: Category[] = ['industry', 'english', 'other']

export type ReadState = Partial<Record<string, Category[]>>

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
    // localStorage 不可用（隐私模式等）时忽略，仅当前会话内存生效
  }
}

function isCategory(value: unknown): value is Category {
  return typeof value === 'string' && (CATEGORIES as string[]).includes(value)
}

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

export function loadReadState(): ReadState {
  const raw = readStorage(READ_KEY)
  if (!raw) return {}
  try {
    const data: unknown = JSON.parse(raw)
    if (typeof data !== 'object' || data === null || Array.isArray(data)) return {}
    const result: ReadState = {}
    for (const [date, value] of Object.entries(data as Record<string, unknown>)) {
      if (!isValidDateStr(date) || !Array.isArray(value)) continue
      const categories = Array.from(new Set(value.filter(isCategory)))
      if (categories.length > 0) result[date] = categories
    }
    return result
  } catch {
    return {}
  }
}

export function learnedForReadState(state: ReadState, date: string): Category[] {
  return state[date] ?? []
}

export function setLearned(date: string, category: Category, learned: boolean): ReadState {
  const state = loadReadState()
  const current = new Set(state[date] ?? [])
  if (learned) current.add(category)
  else current.delete(category)
  const next = Array.from(current)
  if (next.length > 0) state[date] = next
  else delete state[date]
  writeStorage(READ_KEY, JSON.stringify(state))
  return state
}
