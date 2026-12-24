import assert from 'node:assert/strict'
import test from 'node:test'
import proxy from '../api/proxy.js'

const origin = 'https://portfolio.example.com'
const backend = 'https://service-example.onrender.com'
const secret = 'a'.repeat(64)
Object.assign(process.env, {
  VERCEL_ENV: 'production', FRONTEND_ORIGIN: origin, BACKEND_URL: backend, PFA_PROXY_SECRET: secret,
})

function request(path, options = {}) {
  return new Request(origin + path, {
    ...options, headers: { 'x-vercel-forwarded-for': '192.0.2.1', ...options.headers },
  })
}

test('proxy forwards only approved headers and preserves both cookies and CSRF rotation', async t => {
  t.mock.method(globalThis, 'fetch', async (target, init) => {
    assert.equal(target.href, backend + '/api/auth/login')
    assert.equal(init.headers.get('x-pfa-proxy'), secret)
    assert.equal(init.headers.get('x-pfa-client-ip'), '192.0.2.1')
    assert.equal(init.headers.get('x-forwarded-for'), null)
    assert.equal(init.headers.get('x-csrf-token'), 'example')
    assert.equal(init.headers.get('cookie'), '__Host-pfa_csrf=example')
    assert.equal(await new Response(init.body).text(), '{}')
    return Response.json({}, { headers: [
      ['set-cookie', '__Host-pfa_session=example; Path=/; HttpOnly; Secure'],
      ['set-cookie', '__Host-pfa_csrf=rotated; Path=/; HttpOnly; Secure'],
      ['x-csrf-token', 'rotated'],
    ] })
  })
  const result = await proxy.fetch(request('/api/proxy?route=auth%2Flogin', {
    method: 'POST', body: '{}', headers: {
      origin, 'x-pfa-proxy': 'spoof', 'x-pfa-client-ip': 'spoof', 'x-forwarded-for': 'spoof',
      cookie: '__Host-pfa_csrf=example', 'x-csrf-token': 'example',
    },
  }))
  assert.equal(result.status, 200)
  assert.equal(result.headers.getSetCookie().length, 2)
  assert.equal(result.headers.get('x-csrf-token'), 'rotated')
  assert.equal(result.headers.get('cache-control'), 'private, no-store')
})

test('rejects cross-origin writes and paths that could escape the API prefix', async t => {
  const call = t.mock.method(globalThis, 'fetch', () => { throw new Error('Unexpected call') })
  assert.equal((await proxy.fetch(request('/api/auth/login', { method: 'POST' }))).status, 403)
  assert.equal((await proxy.fetch(request('/api/expenses', { headers: { origin: 'https://other.example.com' } }))).status, 403)
  assert.equal((await proxy.fetch(request('/api/proxy?route=..%2Fdocs'))).status, 404)
  assert.equal(call.mock.callCount(), 0)
})

test('downloads retain the query, bytes and content disposition', async t => {
  t.mock.method(globalThis, 'fetch', async target => {
    assert.equal(target.href, backend + '/api/reports/pdf?month=2026-01')
    return new Response('%PDF-', { headers: { 'content-type': 'application/pdf', 'content-disposition': 'attachment' } })
  })
  const result = await proxy.fetch(request('/api/reports/pdf?month=2026-01'))
  assert.equal(result.headers.get('content-disposition'), 'attachment')
  assert.equal(await result.text(), '%PDF-')
})

test('a Render cold start returns JSON instead of an HTML login response', async t => {
  t.mock.method(globalThis, 'fetch', async () => new Response('<html>Starting</html>', { headers: { 'content-type': 'text/html' } }))
  const result = await proxy.fetch(request('/api/auth/csrf'))
  assert.equal(result.status, 503)
  assert.equal((await result.json()).error.code, 'starting')
})
