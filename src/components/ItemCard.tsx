import { CATEGORY_META } from '../lib/categories'
import type { Item } from '../types'

function safeHttpUrl(url: string | null | undefined): string | null {
  if (!url || !/^https?:\/\//i.test(url)) return null
  return url
}

interface ItemCardProps {
  item: Item
  learned?: boolean
  readOnly?: boolean
  onToggleLearned?: () => void
  favorite?: boolean
  onToggleFavorite?: () => void
}

export function ItemCard({
  item,
  learned = false,
  readOnly = false,
  onToggleLearned,
  favorite = false,
  onToggleFavorite,
}: ItemCardProps) {
  const meta = CATEGORY_META[item.category]
  const url = safeHttpUrl(item.url)
  const extra = item.category === 'english' ? item.extra : undefined
  const sentence = extra?.sentence
  const word = extra?.word
  const article = extra?.article
  const sentenceAudio = safeHttpUrl(sentence?.tts_url)
  const wordAudio = safeHttpUrl(word?.audio_url)
  const wordSource = safeHttpUrl(word?.source_url)
  const articleUrl = safeHttpUrl(article?.url)
  const dateLabel = item.published_at ? item.published_at.slice(0, 10) : ''
  const hideSummary = Boolean(item.category === 'english' && !sentence && (word || article))

  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex items-center justify-between gap-2">
        <span className={`shrink-0 whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-medium ${meta.badgeClass}`}>
          {meta.label}
        </span>
        <span className="min-w-0 flex-1 truncate text-right text-xs text-slate-400">{item.source}</span>
      </div>

      <h2 className="mt-3 text-lg font-semibold leading-snug text-slate-900">{item.title}</h2>
      {item.summary && !hideSummary ? (
        <p className="mt-2 text-sm leading-relaxed text-slate-600">{item.summary}</p>
      ) : null}

      {sentence ? (
        <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
          <span>每日一句</span>
          {sentenceAudio ? (
            <a href={sentenceAudio} target="_blank" rel="noopener noreferrer" className="font-medium text-blue-600">
              听句子发音
            </a>
          ) : null}
        </div>
      ) : null}

      {word ? (
        <div className="mt-2 rounded-xl bg-slate-50 p-3 text-sm">
          <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
            <p className="font-semibold text-slate-900">{word.word}</p>
            {word.phonetic ? <span className="text-xs text-slate-500">{word.phonetic}</span> : null}
            {word.part_of_speech ? <span className="text-xs text-slate-400">{word.part_of_speech}</span> : null}
          </div>
          {word.definition_zh ? <p className="mt-1.5 text-slate-700">{word.definition_zh}</p> : null}
          {word.definition_en ? <p className="mt-1 text-slate-600">{word.definition_en}</p> : null}
          {word.example_en ? <p className="mt-2 text-slate-700">{word.example_en}</p> : null}
          {word.example_zh ? <p className="mt-0.5 text-xs text-slate-500">{word.example_zh}</p> : null}
          {wordAudio || wordSource ? (
            <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
              {wordAudio ? (
                <a href={wordAudio} target="_blank" rel="noopener noreferrer" className="font-medium text-blue-600">
                  听单词发音
                </a>
              ) : null}
              {wordSource ? (
                <a href={wordSource} target="_blank" rel="noopener noreferrer" className="font-medium text-blue-600">
                  单词详情 ↗
                </a>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}

      {article ? (
        <div className="mt-2 rounded-xl border border-sky-100 bg-sky-50/50 p-3 text-sm">
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-medium text-sky-700">分级短文 · Level {article.level}</p>
            {articleUrl ? (
              <a
                href={articleUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="shrink-0 text-xs font-medium text-blue-600"
              >
                查看原文 ↗
              </a>
            ) : null}
          </div>
          <p className="mt-1 text-sm font-semibold text-slate-900" lang="en">
            {article.title}
          </p>
          <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-slate-700" lang="en">
            {article.text}
          </p>
        </div>
      ) : null}

      {item.content && !sentence && !word && !article ? (
        <p className="mt-3 whitespace-pre-line text-sm leading-relaxed text-slate-700">{item.content}</p>
      ) : null}

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          {readOnly ? (
            learned ? (
              <span className="rounded-full bg-emerald-50 px-2.5 py-1 font-medium text-emerald-700">已学</span>
            ) : null
          ) : (
            <button
              type="button"
              aria-pressed={learned}
              onClick={onToggleLearned}
              className={`rounded-full px-2.5 py-1 font-medium transition-colors ${
                learned
                  ? 'bg-emerald-600 text-white'
                  : 'border border-slate-200 bg-white text-slate-600 active:bg-slate-50'
              }`}
            >
              {learned ? '已学' : '标记已学'}
            </button>
          )}
          {onToggleFavorite ? (
            <button
              type="button"
              aria-pressed={favorite}
              onClick={onToggleFavorite}
              className={`rounded-full px-2.5 py-1 font-medium transition-colors ${
                favorite
                  ? 'bg-amber-500 text-white'
                  : 'border border-slate-200 bg-white text-slate-600 active:bg-slate-50'
              }`}
            >
              {favorite ? '已收藏' : '收藏'}
            </button>
          ) : null}
          {dateLabel ? <span className="text-slate-400">{dateLabel}</span> : null}
        </div>
        {url ? (
          <a href={url} target="_blank" rel="noopener noreferrer" className="font-medium text-blue-600">
            查看原文 ↗
          </a>
        ) : (
          <span className="text-slate-400">无原文链接</span>
        )}
      </div>
    </article>
  )
}
