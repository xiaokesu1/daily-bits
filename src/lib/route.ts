export type Route = 'today' | 'history' | 'me'

export function parseRoute(hash: string): Route {
  const path = hash.replace(/^#\/?/, '').split('?')[0]
  if (path === 'history' || path === 'me') return path
  return 'today'
}
