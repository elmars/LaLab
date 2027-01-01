import { describe, expect, test } from 'vitest'
import { createAnswerIds } from './answerIds'
import { nextUp, outcomeOf, pairsOfScores } from './together'
import type { Connected, Duel, DuelOffer } from './types'

const duel = (values: Partial<Duel> = {}): Duel => ({
  id: 'd',
  kind: 'words',
  status: 'open',
  challenger: 'me',
  expires_at: '2027-01-18T09:00:00+00:00',
  done: false,
  played: 0,
  size: 6,
  score: null,
  partner_done: false,
  result: null,
  word: null,
  ...values,
})
const offer = (values: Partial<DuelOffer> = {}): DuelOffer => ({ open: null, missing_words: 0, ...values })
const next = (words: DuelOffer, voice: DuelOffer | null = null) =>
  nextUp({ duels: { words, voice } } as Connected)

describe('what to do next', () => {
  test('a duel that waits for me goes first', () => {
    expect(next(offer(), offer({ open: duel({ kind: 'voice' }) }))).toBe('voice')
    expect(next(offer({ open: duel() }), offer())).toBe('words')
  })

  test('otherwise a new one can be started', () => {
    expect(next(offer(), offer())).toBe('words')
    expect(next(offer({ open: duel({ done: true }) }), offer())).toBe('voice')
    expect(next(offer({ missing_words: 2 }), offer())).toBe('voice')
  })

  test('sometimes there is nothing to do but wait', () => {
    expect(next(offer({ open: duel({ done: true }) }), null)).toBeNull()
    expect(next(offer({ missing_words: 5 }), offer({ missing_words: 1 }))).toBeNull()
  })
})

describe('how a duel ended', () => {
  const ended = (mine: number, theirs: number, winner: 'me' | 'partner' | null) =>
    outcomeOf(duel({ status: 'finished', result: { mine, theirs, winner } }), 'ben')

  test('winning and losing sound the same', () => {
    expect(ended(5, 4, 'me')).toBe('Das Duell geht an dich')
    expect(ended(4, 5, 'partner')).toBe('Das Duell geht an ben')
    expect(ended(4, 4, null)).toBe('Unentschieden')
  })

  test('without a result it has expired', () => {
    expect(outcomeOf(duel({ status: 'expired' }), 'ben')).toBe('Abgelaufen')
  })
})

test('scores are named', () => {
  expect(pairsOfScores({ mine: 3, theirs: 0 }, 'ben')).toEqual([
    ['Du', 3],
    ['ben', 0],
  ])
})

test('a recording that is sent again keeps its id', () => {
  let n = 0
  const idOf = createAnswerIds(() => `id-${++n}`)
  const [first, second] = [new Blob(['a']), new Blob(['a'])]
  expect([idOf(first), idOf(first), idOf(second), idOf(second)]).toEqual(['id-1', 'id-1', 'id-2', 'id-2'])
})
