import { texts } from './texts'
import type { Connected, Duel, DuelKind } from './types'

const KINDS: DuelKind[] = ['words', 'voice']

/** The kind of duel that deserves the one strong button: first what waits for me, then something new. */
export function nextUp({ duels }: Connected): DuelKind | null {
  const waits = (kind: DuelKind) => duels[kind]?.open?.done === false
  const isFree = (kind: DuelKind) => duels[kind]?.open === null && duels[kind]?.missing_words === 0
  return KINDS.find(waits) ?? KINDS.find(isFree) ?? null
}

export function outcomeOf(duel: Duel, partner: string): string {
  if (!duel.result) return texts.expired
  const { winner } = duel.result
  return winner ? texts.goesTo(winner === 'me' ? null : partner) : texts.draw
}

export const pairsOfScores = (score: { mine: number; theirs: number }, partner: string) =>
  [
    [texts.you, score.mine],
    [partner, score.theirs],
  ] as const
