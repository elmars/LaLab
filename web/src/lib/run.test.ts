import { describe, expect, test } from 'vitest'
import { advance, createRun, current, EXTRA_ROUNDS, share, summary, withSteps, type Outcome } from './run'
import type { Session, Step } from './types'

const exercise = (id: string): Step => ({
  type: 'exercise',
  new: false,
  exercise: { id, type: 'read_meaning', kind: 'word', skill: 'read', prompt: id, choices: [], audio: null },
})
const intro: Step = {
  type: 'intro',
  new: true,
  word: { text: 'x', meanings: ['y'], audio: null, example: null },
}
const session = (...steps: Step[]): Session => ({ id: 's', steps })
const right: Outcome = { solved: true, tries: 1, solution: 'ok' }
const wrong: Outcome = { solved: false, tries: 2, solution: 'ok' }

describe('order of a session', () => {
  test('goes through the steps one by one and ends', () => {
    let run = createRun(session(intro, exercise('a')))
    expect(current(run)).toMatchObject({ index: 0, round: 0 })
    run = advance(run)
    expect(current(run)).toMatchObject({ index: 1, round: 0 })
    expect(current(advance(run, right))).toBeNull()
  })

  test('goes on at the same place when the sentences change', () => {
    let run = advance(createRun(session(intro, exercise('Anna'))))
    run = withSteps(run, session(intro, exercise('Ben')).steps)
    expect(current(run)).toMatchObject({ index: 1, step: { exercise: { prompt: 'Ben' } } })
  })

  test('an empty session is over at once', () => {
    expect(current(createRun(session()))).toBeNull()
  })

  test('an unsolved exercise comes back at the end as an extra round', () => {
    let run = createRun(session(exercise('a'), exercise('b')))
    run = advance(run, wrong)
    expect(current(run)).toMatchObject({ index: 1, round: 0 })
    run = advance(run, right)
    expect(current(run)).toMatchObject({ index: 0, round: 1 })
    expect(current(advance(run, right))).toBeNull()
  })

  test('solved after a hint does not come back', () => {
    const run = createRun(session(exercise('a')))
    expect(current(advance(run, { ...right, tries: 2 }))).toBeNull()
  })

  test('nobody is stuck on the same exercise for ever', () => {
    let run = createRun(session(exercise('a')))
    let shown = 0
    while (current(run)) {
      run = advance(run, wrong)
      shown++
    }
    expect(shown).toBe(1 + EXTRA_ROUNDS)
  })
})

describe('share of the session that is done', () => {
  test('never goes backwards', () => {
    let run = createRun(session(exercise('a'), exercise('b')))
    const seen = [share(run)]
    for (const outcome of [wrong, right, wrong, right]) {
      run = advance(run, outcome)
      seen.push(share(run))
    }
    expect(seen).toEqual([0, 0, 0.5, 0.5, 1])
  })
})

describe('summary', () => {
  test('counts first tries and lists what went wrong once', () => {
    let run = createRun(session(intro, exercise('a'), exercise('b'), exercise('c')))
    run = advance(run)
    run = advance(run, right)
    run = advance(run, { solved: true, tries: 2, solution: 'B!' })
    run = advance(run, { ...wrong, solution: 'C!' })
    run = advance(run, { ...wrong, solution: 'C!' })
    expect(summary(run)).toEqual({
      exercises: 3,
      firstTry: 1,
      missed: [
        { prompt: 'b', solution: 'B!' },
        { prompt: 'c', solution: 'C!' },
      ],
    })
  })
})
