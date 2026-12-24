import { isIP } from 'node:net'

const methods = new Set(['GET', 'POST', 'PUT', 'PATCH', 'DELETE'])
const requestHeaders = ['cookie', 'content-type', 'x-csrf-token', 'idempotency-key', 'origin']
const responseHeaders = ['content-type', 'content-disposition', 'x-csrf-token', 'x-request-id', 'retry-after']

function error(status, code, message) {
  return Response.json({ error: { code, message } }, { status, headers: { 'Cache-Control': 'private, no-store' } })
}

export default {
  async fetch(request) {
    const { BACKEND_URL, FRONTEND_ORIGIN, PFA_PROXY_SECRET, VERCEL_ENV } = process.env
    const url = new URL(request.url)
    if (VERCEL_ENV !== 'production' || !/^https:\/\/[a-z0-9-]+\.onrender\.com$/.test(BACKEND_URL)
        || !/^[A-Za-z0-9]{32,}$/.test(PFA_PROXY_SECRET) || !FRONTEND_ORIGIN) {
      return error(503, 'proxy_unavailable', 'The finance service is unavailable.')
    }
    const origin = request.headers.get('origin')
    const ip = request.headers.get('x-vercel-forwarded-for')
    if (url.origin !== FRONTEND_ORIGIN || !methods.has(request.method) || !isIP(ip ?? '')
        || (origin && origin !== FRONTEND_ORIGIN) || (request.method !== 'GET' && !origin)) {
      return error(403, 'forbidden', 'Use the configured application to access this service.')
    }

    // Vercel rewrites can supply the original path as a route parameter.
    const routes = url.searchParams.getAll('route')
    const path = url.pathname === '/api/proxy' && routes.length === 1 ? '/api/' + routes[0] : url.pathname
    url.searchParams.delete('route')
    if (!/^\/api\/[a-zA-Z0-9_-]+(?:\/[a-zA-Z0-9_-]+)*$/.test(path) || path === '/api/proxy') {
      return error(404, 'not_found', 'Unknown API path.')
    }
    const target = new URL(BACKEND_URL)
    target.pathname = path
    target.search = url.search
    const headers = new Headers({ 'X-PFA-Proxy': PFA_PROXY_SECRET, 'X-PFA-Client-IP': ip })
    for (const name of requestHeaders) {
      const value = request.headers.get(name)
      if (value) headers.set(name, value)
    }

    try {
      const upstream = await fetch(target, {
        method: request.method, headers, body: request.body, duplex: 'half',
        redirect: 'manual', signal: AbortSignal.timeout(85_000),
      })
      const type = upstream.headers.get('content-type') ?? ''
      if (upstream.status !== 204 && !/^(application\/(json|pdf)|text\/csv)(;|$)/i.test(type)) {
        await upstream.body?.cancel()
        return error(503, 'starting', 'The finance service may be starting. Please try again shortly.')
      }
      const outgoing = new Headers({ 'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff' })
      for (const name of responseHeaders) {
        const value = upstream.headers.get(name)
        if (value) outgoing.set(name, value)
      }
      for (const cookie of upstream.headers.getSetCookie()) outgoing.append('Set-Cookie', cookie)
      return new Response(upstream.body, { status: upstream.status, headers: outgoing })
    } catch {
      return error(503, 'unavailable', 'The finance service is taking longer than usual. Please try again.')
    }
  },
}
