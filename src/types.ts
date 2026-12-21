export type Category = 'industry' | 'english' | 'other'

export interface EnglishSentence {
  en: string
  zh: string
  tts_url?: string | null
  picture?: string | null
}

export interface EnglishWord {
  word: string
  phonetic?: string | null
  part_of_speech?: string | null
  definition_zh?: string | null
  definition_en?: string | null
  example_en?: string | null
  example_zh?: string | null
  audio_url?: string | null
  source_url?: string | null
}

export interface EnglishArticle {
  level: number
  title: string
  text: string
  url?: string | null
}

export interface ItemExtra {
  sentence?: EnglishSentence
  word?: EnglishWord
  article?: EnglishArticle
  [key: string]: unknown
}

export interface Item {
  id: string
  category: Category
  title: string
  summary: string
  content?: string
  url: string
  source: string
  published_at?: string | null
  language?: string
  tags?: string[]
  extra?: ItemExtra
}

export interface DayData {
  schema_version: number
  date: string
  generated_at: string
  items: Item[]
}

export interface IndexDay {
  date: string
  categories: Category[]
  titles?: Partial<Record<Category, string>>
}

export interface IndexData {
  schema_version: number
  latest_date: string
  days: IndexDay[]
}
