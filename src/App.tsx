import { useEffect, useState } from 'react'
import { FavoritesPage } from './pages/FavoritesPage'
import { HistoryPage } from './pages/HistoryPage'
import { MePage } from './pages/MePage'
import { TodayPage } from './pages/TodayPage'
import { parseRoute, type Route } from './lib/route'

const TABS: { route: Route; label: string; href: string }[] = [
  { route: 'today', label: '今日', href: '#/today' },
  { route: 'history', label: '历史', href: '#/history' },
  { route: 'favorites', label: '收藏', href: '#/favorites' },
  { route: 'me', label: '我的', href: '#/me' },
]

const TITLES: Record<Route, string> = {
  today: '今日三件事',
  history: '历史内容',
  favorites: '我的收藏',
  me: '我的打卡',
}

export default function App() {
  const [route, setRoute] = useState<Route>(() => parseRoute(window.location.hash))

  useEffect(() => {
    if (!window.location.hash) {
      window.history.replaceState(null, '', '#/today')
    }
    const onHashChange = () => setRoute(parseRoute(window.location.hash))
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-2xl flex-col px-4 pb-24 pt-6">
      <header className="mb-5">
        <p className="text-xs font-medium tracking-widest text-slate-500">每天学一点 · Daily Bits</p>
        <h1 className="mt-1 text-2xl font-bold text-slate-900">{TITLES[route]}</h1>
      </header>

      <main className="flex-1">
        {route === 'today' && <TodayPage />}
        {route === 'history' && <HistoryPage />}
        {route === 'favorites' && <FavoritesPage />}
        {route === 'me' && <MePage />}
      </main>

      <nav className="fixed inset-x-0 bottom-0 z-10 border-t border-slate-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur">
        <div className="mx-auto grid max-w-2xl grid-cols-4">
          {TABS.map((tab) => {
            const active = route === tab.route
            return (
              <a
                key={tab.route}
                href={tab.href}
                aria-current={active ? 'page' : undefined}
                className={`flex flex-col items-center gap-0.5 py-3 text-sm font-medium ${
                  active ? 'text-slate-900' : 'text-slate-400'
                }`}
              >
                <span>{tab.label}</span>
                <span className={`h-1 w-1 rounded-full ${active ? 'bg-slate-900' : 'bg-transparent'}`} />
              </a>
            )
          })}
        </div>
      </nav>
    </div>
  )
}
