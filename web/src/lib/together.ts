import { texts } from './texts'
import type { Duel, DuelKind, PairPage } from './types'

const KINDS: DuelKind[] = ['words', 'voice']

/**
 * The kind of duel that deserves the one strong button: first what waits for me, then something new.
 * While somebody learns quietly, it is nothing that has to be heard or said.
 */
export function nextUp({ duels }: PairPage, quiet = false): DuelKind | null {
  const waits = (kind: DuelKind) => {
    const open = duels[kind]?.open
    return !!open && !open.done && !(quiet && open.aloud)
  }
  const isFree = (kind: DuelKind) =>
    duels[kind]?.open === null && duels[kind]?.missing_words === 0 && !(quiet && kind === 'voice')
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
