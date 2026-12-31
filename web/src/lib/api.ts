// Talks to the server and tells the ways apart in which that can fail.

import type { Me, Progress, Reply, Session } from './types'

const TIMEOUT_MS = 15_000

export type FailureKind = 'offline' | 'signed-out' | 'server' | 'refused'

export class ApiError extends Error {
  constructor(readonly kind: FailureKind) {
    super(kind)
  }
}

export interface Answer {
  /** Stays the same when an answer is sent again, so that it counts only once. */
  answerId: string
  sessionId: string
  step: number
  round: number
  answer: string
  giveUp: boolean
}

export type Api = ReturnType<typeof createApi>

export function createApi(base: string, fetcher: typeof fetch = (...args) => fetch(...args)) {
  async function request<T>(path: string, body?: unknown): Promise<T> {
    let response: Response
    try {
      response = await fetcher(`${base}/api${path}`, {
        method: body === undefined ? 'GET' : 'POST',
        body: body === undefined ? undefined : JSON.stringify(body),
        headers: body === undefined ? {} : { 'content-type': 'application/json' },
        credentials: 'include',
        // The proxy answers with a redirect to its login page once somebody is signed out.
        redirect: 'manual',
        signal: AbortSignal.timeout(TIMEOUT_MS),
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
    me: () => request<Me>('/me'),
    startSession: (minutes: number) => request<Session>('/session', { minutes }),
    answer: (a: Answer) =>
      request<Reply>('/answers', {
        answer_id: a.answerId,
        session_id: a.sessionId,
        step: a.step,
        round: a.round,
        answer: a.answer,
        give_up: a.giveUp,
      }),
    progress: () => request<Progress>('/progress'),
    report: (exerciseId: string) =>
      request<void>('/reports', { kind: 'content', exercise_id: exerciseId }),
    audioUrl: (file: string) => `${base}/api/audio/${encodeURIComponent(file)}`,
  }
}
