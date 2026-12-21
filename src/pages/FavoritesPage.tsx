import { useState } from 'react'
import { ItemCard } from '../components/ItemCard'
import { loadFavorites, toggleFavorite } from '../lib/storage'

export function FavoritesPage() {
  const [favorites, setFavorites] = useState(() => loadFavorites())

  if (favorites.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-300 bg-white/70 p-6 text-center">
        <p className="text-sm text-slate-600">还没有收藏。</p>
        <p className="mt-1 text-xs text-slate-400">在今日或历史卡片点「收藏」，就能在这里查看。</p>
        <a
          href="#/today"
          className="mt-3 inline-block rounded-xl border border-slate-200 px-4 py-2 text-sm font-medium text-slate-700 active:bg-slate-50"
        >
          去今日页
        </a>
      </div>
    )
  }

  return (
    <div className="space-y-3">
      <p className="px-1 text-xs text-slate-400">
        共 {favorites.length} 条收藏（按收藏时间倒序），仅保存在本浏览器。
      </p>
      {favorites.map((entry) => (
        <ItemCard
          key={entry.key}
          item={entry.item}
          readOnly
          favorite
          onToggleFavorite={() => setFavorites(toggleFavorite(entry.item))}
        />
      ))}
    </div>
  )
}
