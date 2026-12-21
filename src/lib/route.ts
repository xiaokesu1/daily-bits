export type Route = 'today' | 'history' | 'favorites' | 'me'

export function parseRoute(hash: string): Route {
  const path = hash.replace(/^#\/?/, '').split('?')[0]
  if (path === 'history' || path === 'favorites' || path === 'me') return path
  return 'today'
}
