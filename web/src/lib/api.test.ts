import { describe, expect, test } from 'vitest'
import { ApiError, createApi } from './api'

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })

function api(...replies: (Response | Error)[]) {
  const calls: { url: string; init: RequestInit }[] = []
  const fetcher = async (url: string | URL | Request, init?: RequestInit) => {
    calls.push({ url: String(url), init: init ?? {} })
    const reply = replies.shift()
    if (!reply) throw new Error('unexpected request')
    if (reply instanceof Error) throw reply
    return reply
  }
  return { api: createApi('https://lab.example', fetcher), calls }
}

const kind = async (promise: Promise<unknown>) => {
  try {
    await promise
  } catch (error) {
    if (error instanceof ApiError) return error.kind
    throw error
  }
  return 'no error'
}

describe('requests', () => {
  test('go to the configured server', async () => {
    const { api: a, calls } = api(json({ username: 'anna' }))
    expect(await a.me()).toEqual({ username: 'anna' })
    expect(calls[0]?.url).toBe('https://lab.example/api/me')
  })

  test('an answer carries everything the server needs', async () => {
    const { api: a, calls } = api(json({ result: 'correct' }))
    await a.answer({ answerId: 'id-1', sessionId: 's', step: 3, round: 1, answer: 'hus', giveUp: false })
    expect(calls[0]?.init.method).toBe('POST')
    expect(JSON.parse(String(calls[0]?.init.body))).toEqual({
      answer_id: 'id-1',
      session_id: 's',
      step: 3,
      round: 1,
      answer: 'hus',
      give_up: false,
      typed: false,
    })
  })

  test('giving up in a duel sends nothing that could be right', async () => {
    const { api: a, calls } = api(json({}), json({}))
    await a.answerDuel('d', 2, { answerId: 'id-1', answer: 'hus', giveUp: true })
    await a.answerDuel('d', 3, { answerId: 'id-2', answer: 'hus', giveUp: false })
    expect(calls[0]?.url).toBe('https://lab.example/api/together/duels/d/answers')
    expect(calls.map(({ init }) => JSON.parse(String(init.body)))).toEqual([
      { answer_id: 'id-1', task: 2, answer: '' },
      { answer_id: 'id-2', task: 3, answer: 'hus' },
    ])
  })

  test('what somebody tells is replaced and deleted under its own address', async () => {
    const { api: a, calls } = api(json({ sentence: 'x' }), new Response(null, { status: 204 }))
    await a.tell('home', { value: 'Ystad', pronoun: null, sessionId: 's' })
    await a.forget('home')
    expect(calls.map(({ url, init }) => [init.method, url])).toEqual([
      ['PUT', 'https://lab.example/api/about/home'],
      ['DELETE', 'https://lab.example/api/about/home'],
    ])
    expect(JSON.parse(String(calls[0]?.init.body))).toEqual({ value: 'Ystad', pronoun: null, session_id: 's' })
  })

  test('a reply without content is fine', async () => {
    const { api: a } = api(new Response(null, { status: 204 }))
    await expect(a.report('g08-01')).resolves.toBeUndefined()
  })

  test('a slow version exists of the synthetic voice only', () => {
    const { soundUrl } = api().api
    expect(soundUrl('voice/word/hus?voice=0', true)).toMatch(/\/api\/voice\/word\/hus\?voice=0&slow=true$/)
    expect(soundUrl('audio/a.mp3', true)).toMatch(/\/api\/audio\/a\.mp3$/)
  })
})

describe('failures are told apart', () => {
  test('no network', async () => {
    expect(await kind(api(new TypeError('Failed to fetch')).api.me())).toBe('offline')
  })

  test('signed out, as the server says it', async () => {
    expect(await kind(api(json({}, 401)).api.me())).toBe('signed-out')
  })

  test('signed out, as the proxy says it: a redirect to the login page', async () => {
    const redirect = Object.defineProperty(new Response(null), 'type', { value: 'opaqueredirect' })
    expect(await kind(api(redirect).api.me())).toBe('signed-out')
  })

  test('signed out, as the proxy says it: a login page instead of data', async () => {
    const page = new Response('<html>', { headers: { 'content-type': 'text/html' } })
    expect(await kind(api(page).api.me())).toBe('signed-out')
  })

  test('the server failed', async () => {
    expect(await kind(api(json({}, 500)).api.me())).toBe('server')
  })

  test('a proxy error page is a server failure, not a login', async () => {
    const page = new Response('<html>', { status: 502, headers: { 'content-type': 'text/html' } })
    expect(await kind(api(page).api.me())).toBe('server')
  })
})
