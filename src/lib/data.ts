import type { DayData, IndexData } from '../types'

const base = import.meta.env.BASE_URL

async function fetchJson<T>(path: string): Promise<T> {
  const res = await fetch(`${base}${path}`, { cache: 'no-cache' })
  if (!res.ok) throw new Error(`HTTP ${res.status}: ${path}`)
  return (await res.json()) as T
}

export function loadIndex(): Promise<IndexData> {
  return fetchJson<IndexData>('data/index.json')
}

export function loadDay(date: string): Promise<DayData> {
  return fetchJson<DayData>(`data/${date}.json`)
}
