// The course of one session: which step is next, and what comes back because it went wrong.

import type { Session, Step } from './types'

export const EXTRA_ROUNDS = 3

export interface Outcome {
  solved: boolean
  tries: number
  solution: string
}

interface Turn {
  index: number
  round: number
}

export interface Run {
  readonly sessionId: string
  readonly steps: readonly Step[]
  readonly turns: readonly Turn[]
  readonly position: number
  readonly outcomes: ReadonlyMap<number, Outcome>
}

export function createRun(session: Session): Run {
  return {
    sessionId: session.id,
    steps: session.steps,
    turns: session.steps.map((_, index) => ({ index, round: 0 })),
    position: 0,
    outcomes: new Map(),
  }
}

export function current(run: Run): (Turn & { step: Step }) | null {
  const turn = run.turns[run.position]
  const step = turn && run.steps[turn.index]
  return step ? { ...turn, step } : null
}

export function advance(run: Run, outcome?: Outcome): Run {
  const turn = run.turns[run.position]
  if (!turn) return run
  const again = outcome && !outcome.solved && turn.round < EXTRA_ROUNDS
  return {
    ...run,
    position: run.position + 1,
    turns: again ? [...run.turns, { index: turn.index, round: turn.round + 1 }] : run.turns,
    // Only the first round is a measurement, the rest is practice.
    outcomes: outcome && turn.round === 0 ? new Map(run.outcomes).set(turn.index, outcome) : run.outcomes,
  }
}

/** What is still to come reads differently once somebody has told something about themselves. */
export const withSteps = (run: Run, steps: readonly Step[]): Run => ({ ...run, steps })

/** Part of the session that is done, from 0 to 1. Exercises that will come back are not done. */
export function share(run: Run): number {
  if (run.steps.length === 0) return 1
  const open = new Set(run.turns.slice(run.position).map((turn) => turn.index))
  return 1 - open.size / run.steps.length
}

export function summary(run: Run) {
  const outcomes = [...run.outcomes].sort(([a], [b]) => a - b)
  const smooth = ({ solved, tries }: Outcome) => solved && tries === 1
  return {
    exercises: outcomes.length,
    firstTry: outcomes.filter(([, outcome]) => smooth(outcome)).length,
    missed: outcomes
      .filter(([, outcome]) => !smooth(outcome))
      .map(([index, { solution }]) => {
        const step = run.steps[index]
        return { prompt: step?.type === 'exercise' ? step.exercise.prompt : '', solution }
      }),
  }
}
