import { texts } from './texts'
import type { Reply } from './types'

const hasLetters = (part: string) => /[\p{L}\p{N}]/u.test(part)

/** Splits an answer around the word at `index`. Counts words the way the server does. */
export function mark(answer: string, index: number | null) {
  if (index === null) return null
  const parts = answer.split(/\s+/).filter(Boolean)
  const words = parts.flatMap((part, position) => (hasLetters(part) ? [position] : []))
  const at = words[index]
  if (at === undefined) return { before: parts.join(' '), word: null, after: '' }
  return {
    before: parts.slice(0, at).join(' '),
    word: parts[at] ?? null,
    after: parts.slice(at + 1).join(' '),
  }
}

/** Keeps "en-Wörter" and "-er" on one line, with an invisible joiner after each hyphen. */
export const unbroken = (text: string) => text.replaceAll('-', '-\u2060')

export function explain(reply: Reply, answer: string): string | null {
  if (reply.result === 'correct') return null
  if (reply.result === 'typo') return texts.typo
  if (reply.message) return unbroken(reply.message)
  if (reply.tag === 'article_missing') return texts.articleMissing
  if (reply.tag === 'article_wrong') return texts.articleWrong
  if (reply.tag === 'other_form') return texts.otherForm
  if (reply.final) return null
  const place = mark(answer, reply.hint_index)
  if (!place || !answer.trim()) return texts.notYet
  if (place.word === null) return texts.wordsMissing
  return place.before || place.after ? texts.lookAtMarked : texts.notYet
}
