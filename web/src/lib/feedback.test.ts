import { describe, expect, test } from 'vitest'
import { explain, mark, unbroken } from './feedback'
import type { Reply } from './types'

const reply = (extra: Partial<Reply>): Reply => ({
  result: 'wrong',
  final: false,
  message: null,
  tag: null,
  hint_index: null,
  solution: null,
  rule: null,
  ...extra,
})

describe('marking the place', () => {
  test('splits the answer around the word in question', () => {
    expect(mark('Jag köper  huset inte.', 2)).toEqual({ before: 'Jag köper', word: 'huset', after: 'inte.' })
  })

  test('a missing last word has nothing to underline', () => {
    expect(mark('Jag köper', 2)).toEqual({ before: 'Jag köper', word: null, after: '' })
  })

  test('punctuation of its own is not counted as a word', () => {
    expect(mark('Jag – köper huset', 1)).toEqual({ before: 'Jag –', word: 'köper', after: 'huset' })
  })

  test('nothing to mark without a hint', () => {
    expect(mark('hus', null)).toBeNull()
  })
})

describe('endings in explanations', () => {
  test('a hyphen never ends up alone at the end of a line', () => {
    expect(unbroken('en-Wörter: -or oder -er')).toBe('en-\u2060Wörter: -\u2060or oder -\u2060er')
  })
})

describe('explanation', () => {
  test('uses the message of the pack first', () => {
    expect(explain(reply({ result: 'known_error', message: 'Vor dem Objekt.' }), 'a b')).toBe('Vor dem Objekt.')
  })

  test('explains articles', () => {
    expect(explain(reply({ result: 'known_error', tag: 'article_missing' }), 'hus')).toContain('Artikel')
    expect(explain(reply({ result: 'known_error', tag: 'article_wrong' }), 'en hus')).toContain('Artikel')
  })

  test('tells another form of the word from a wrong word', () => {
    expect(explain(reply({ result: 'known_error', tag: 'other_form' }), 'en lampan')).toContain('Form')
  })

  test('says that words are missing at the end', () => {
    expect(explain(reply({ hint_index: 2 }), 'Jag köper')).toContain('fehlt')
  })

  test('points to the marked word', () => {
    expect(explain(reply({ hint_index: 0 }), 'Jag köper')).toContain('markierte')
  })

  test('a single wrong word needs no marking', () => {
    expect(explain(reply({ hint_index: 0 }), 'Maus')).not.toContain('markierte')
  })

  test('says so when it was only a typo', () => {
    expect(explain(reply({ result: 'typo', final: true }), 'grannne')).toContain('Tippfehler')
  })

  test('does not ask for another try once the solution is shown', () => {
    expect(explain(reply({ final: true, hint_index: 0, solution: 'Haus' }), 'Maus')).toBeNull()
  })

  test('a right answer needs no explanation', () => {
    expect(explain(reply({ result: 'correct', final: true }), 'hus')).toBeNull()
  })
})
