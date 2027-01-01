// Talks to the server and tells the ways apart in which that can fail.

import type {
  Arena,
  DuelKind,
  Known,
  Me,
  PairPage,
  People,
  Practice,
  PracticeItem,
  Progress,
  Reply,
  Session,
  Spoken,
  Told,
} from './types'

const TIMEOUT_MS = 15_000
// The server itself waits up to ten seconds for the speech service.
const LISTENING_TIMEOUT_MS = 25_000

export type FailureKind = 'offline' | 'signed-out' | 'server' | 'refused'

export class ApiError extends Error {
  constructor(readonly kind: FailureKind) {
    super(kind)
  }
}

export interface Given {
  /** Stays the same when an answer is sent again, so that it counts only once. */
  answerId: string
  answer: string
  giveUp: boolean
  /** Written although the exercise asks to say it. */
  typed?: boolean
}

export interface SpokenAnswer {
  answerId: string
  sessionId: string
  step: number
  round: number
}

export type Answer = Given & SpokenAnswer

/** Nothing at all means that the question does not apply. */
export interface AboutAnswer {
  value?: string
  pronoun?: string | null
  later?: boolean
  sessionId?: string
}

export type Api = ReturnType<typeof createApi>

export function createApi(base: string, fetcher: typeof fetch = (...args) => fetch(...args)) {
  interface Options {
    method?: 'GET' | 'POST' | 'PUT' | 'DELETE'
    keepalive?: boolean
  }

  async function request<T>(path: string, body?: unknown, options: Options = {}): Promise<T> {
    const recording = body instanceof Blob
    let response: Response
    try {
      response = await fetcher(`${base}/api${path}`, {
        method: options.method ?? (body === undefined ? 'GET' : 'POST'),
        body: body === undefined ? undefined : recording ? body : JSON.stringify(body),
        headers:
          body === undefined
            ? {}
            : { 'content-type': recording ? 'application/octet-stream' : 'application/json' },
        keepalive: options.keepalive ?? false,
        credentials: 'include',
        // The proxy answers with a redirect to its login page once somebody is signed out.
        redirect: 'manual',
        signal: AbortSignal.timeout(recording ? LISTENING_TIMEOUT_MS : TIMEOUT_MS),
      })
    } catch {
      throw new ApiError('offline')
    }
    if (response.type === 'opaqueredirect' || response.status === 401) throw new ApiError('signed-out')
    if (response.status >= 500) throw new ApiError('server')
    if (!response.ok) throw new ApiError('refused')
    if (response.status === 204) return undefined as T
    if (!response.headers.get('content-type')?.includes('json')) throw new ApiError('signed-out')
    return (await response.json()) as T
  }

  return {
    me: (quiet = false) => request<Me>(`/me${quiet ? '?quiet=true' : ''}`),
    startSession: (minutes: number, extra = false, quiet = false) =>
      request<Session>('/session', { minutes, extra, quiet }),
    answer: (a: Answer) =>
      request<Reply>('/answers', {
        answer_id: a.answerId,
        session_id: a.sessionId,
        step: a.step,
        round: a.round,
        answer: a.answer,
        give_up: a.giveUp,
        typed: a.typed ?? false,
      }),
    say: (a: SpokenAnswer, recording: Blob) =>
      request<Spoken>(
        `/answers/spoken?${new URLSearchParams({
          answer_id: a.answerId,
          session_id: a.sessionId,
          step: String(a.step),
          round: String(a.round),
        })}`,
        recording,
      ),
    tryOut: (item: { kind: PracticeItem['kind'] | 'about'; id: string }, recording: Blob) =>
      request<Spoken>(`/speech/${item.kind}/${encodeURIComponent(item.id)}`, recording),
    practice: () => request<Practice>('/practice'),
    dispute: (resultId: string) => request<void>(`/speech-results/${resultId}/dispute`, {}),
    /** The running total of one visit, so that a report may be sent twice. */
    time: (visit: string, seconds: number) => request<{ today: number }>('/time', { visit, seconds }, { keepalive: true }),
    about: () => request<Known[]>('/about'),
    tell: (key: string, { sessionId, ...answer }: AboutAnswer) =>
      request<Told>(
        `/about/${encodeURIComponent(key)}`,
        { ...answer, session_id: sessionId ?? null },
        { method: 'PUT' },
      ),
    forget: (key: string) =>
      request<void>(`/about/${encodeURIComponent(key)}`, undefined, { method: 'DELETE' }),
    progress: () => request<Progress>('/progress'),
    people: () => request<People>('/together'),
    invite: (username: string) => request<People>('/together/invite', { username }),
    accept: (username: string) => request<People>('/together/accept', { username }),
    /** Turns an invitation down, or takes back my own. */
    decline: (username: string) => request<People>('/together/decline', { username }),
    pair: (id: string) => request<PairPage>(`/together/pairs/${id}`),
    endPair: (id: string) => request<People>(`/together/pairs/${id}/end`, {}),
    proposeStake: (id: string, text: string) => request<PairPage>(`/together/pairs/${id}/stake`, { text }),
    agreeToStake: (id: string, proposal: string) =>
      request<PairPage>(`/together/pairs/${id}/stake/agree`, { proposal }),
    /** Starts a duel, or returns the one that is open already. */
    challenge: (pairId: string, kind: DuelKind, quiet: boolean) =>
      request<Arena>(`/together/pairs/${pairId}/duels`, { kind, quiet }),
    duel: (id: string) => request<Arena>(`/together/duels/${id}`),
    answerDuel: (id: string, task: number, { answerId, answer, giveUp }: Given) =>
      request<Reply>(`/together/duels/${id}/answers`, {
        answer_id: answerId,
        task,
        answer: giveUp ? '' : answer,
      }),
    sayInDuel: (id: string, answerId: string, recording: Blob) =>
      request<Spoken>(`/together/say/${id}?${new URLSearchParams({ answer_id: answerId })}`, recording),
    stopDuel: (id: string) => request<Arena>(`/together/duels/${id}/stop`, {}),
    report: (exerciseId: string) =>
      request<void>('/reports', { kind: 'content', exercise_id: exerciseId }),
    soundUrl: (path: string, slow = false) => `${base}/api/${path}${slow && path.includes('?') ? '&slow=true' : ''}`,
  }
}
