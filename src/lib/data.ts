import type { Category, DayData, IndexData, IndexDay, Item } from '../types'
import { isValidDateStr } from './date'

const base = import.meta.env.BASE_URL
const CATEGORIES: Category[] = ['industry', 'english', 'other']

async function fetchJson(path: string): Promise<unknown> {
  let response: Response
  try {
    response = await fetch(`${base}${path}`, { cache: 'no-cache' })
  } catch {
    throw new Error('网络异常，无法加载内容')
  }
  if (!response.ok) throw new Error(`加载失败（HTTP ${response.status}）`)
  try {
    return (await response.json()) as unknown
  } catch {
    throw new Error('数据格式异常')
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isCategory(value: unknown): value is Category {
  return typeof value === 'string' && (CATEGORIES as string[]).includes(value)
}

export async function loadIndex(): Promise<IndexData> {
  const raw = await fetchJson('data/index.json')
  if (!isRecord(raw) || !Array.isArray(raw.days)) throw new Error('数据格式异常（index.json）')
  const days: IndexDay[] = []
  for (const entry of raw.days) {
    if (!isRecord(entry) || typeof entry.date !== 'string' || !isValidDateStr(entry.date)) continue
    const categories = Array.isArray(entry.categories) ? entry.categories.filter(isCategory) : []
    const titles: Partial<Record<Category, string>> = {}
    if (isRecord(entry.titles)) {
      for (const category of CATEGORIES) {
        const value = entry.titles[category]
        if (typeof value === 'string') titles[category] = value
      }
    }
    days.push({ date: entry.date, categories, titles })
  }
  const latest =
    typeof raw.latest_date === 'string' && isValidDateStr(raw.latest_date)
      ? raw.latest_date
      : (days[0]?.date ?? '')
  return {
    schema_version: typeof raw.schema_version === 'number' ? raw.schema_version : 1,
    latest_date: latest,
    days,
  }
}

export async function loadDay(date: string): Promise<DayData> {
  if (!isValidDateStr(date)) throw new Error('日期格式不正确')
  const raw = await fetchJson(`data/${date}.json`)
  if (!isRecord(raw) || !Array.isArray(raw.items)) throw new Error(`数据格式异常（${date}.json）`)
  const items: Item[] = []
  for (const entry of raw.items) {
    if (!isRecord(entry)) continue
    if (!isCategory(entry.category) || typeof entry.title !== 'string') continue
    items.push(entry as unknown as Item)
  }
  return {
    schema_version: typeof raw.schema_version === 'number' ? raw.schema_version : 1,
    date: typeof raw.date === 'string' ? raw.date : date,
    generated_at: typeof raw.generated_at === 'string' ? raw.generated_at : '',
    items,
  }
}
