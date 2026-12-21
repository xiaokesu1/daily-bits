import { CATEGORY_META } from '../lib/categories'
import type { Item } from '../types'

function safeHttpUrl(url: string): string | null {
  return /^https?:\/\//i.test(url) ? url : null
}

export function ItemCard({ item }: { item: Item }) {
  const meta = CATEGORY_META[item.category]
  const url = safeHttpUrl(item.url)
  const english = item.category === 'english' ? item.extra : undefined

  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-center justify-between gap-2">
        <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${meta.badgeClass}`}>
          {meta.label}
        </span>
        <span className="truncate text-xs text-slate-400">{item.source}</span>
      </div>

      <h2 className="mt-3 text-lg font-semibold leading-snug text-slate-900">{item.title}</h2>
      <p className="mt-2 text-sm leading-relaxed text-slate-600">{item.summary}</p>

      {english?.sentence && (
        <div className="mt-3 rounded-xl bg-emerald-50/60 p-3 text-sm">
          <p className="font-medium text-slate-900">{english.sentence.en}</p>
          <p className="mt-1 text-slate-600">{english.sentence.zh}</p>
        </div>
      )}

      {english?.word && (
        <div className="mt-2 rounded-xl bg-slate-50 p-3 text-sm">
          <p className="font-semibold text-slate-900">
            {english.word.word}
            {english.word.phonetic ? (
              <span className="ml-2 font-normal text-slate-500">{english.word.phonetic}</span>
            ) : null}
          </p>
          {english.word.definition_zh && <p className="mt-1 text-slate-700">{english.word.definition_zh}</p>}
          {english.word.definition_en && <p className="mt-1 text-slate-500">{english.word.definition_en}</p>}
          {english.word.example_en && <p className="mt-2 text-slate-700">{english.word.example_en}</p>}
          {english.word.example_zh && <p className="text-slate-500">{english.word.example_zh}</p>}
        </div>
      )}

      {item.content && (
        <p className="mt-3 whitespace-pre-line text-sm leading-relaxed text-slate-700">{item.content}</p>
      )}

      <div className="mt-4 flex items-center justify-between text-xs text-slate-400">
        <span>{item.published_at ? item.published_at.slice(0, 10) : '—'}</span>
        {url ? (
          <a href={url} target="_blank" rel="noopener noreferrer" className="font-medium text-blue-600">
            查看原文 ↗
          </a>
        ) : (
          <span>无原文链接</span>
        )}
      </div>
    </article>
  )
}
