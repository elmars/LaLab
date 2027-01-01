import { beforeEach, describe, expect, test, vi } from 'vitest'
import { clock, createStopwatch, IDLE_AFTER } from './stopwatch'

let time = 0
let visible = true
let today = 0
let ids = 0
const report = vi.fn(async (_visit: string, seconds: number) => 100 + seconds)

const make = () =>
  createStopwatch({
    report,
    onchange: (seconds) => (today = seconds),
    visible: () => visible,
    now: () => time,
    newId: () => `visit-${++ids}`,
  })

function pass(watch: ReturnType<typeof make>, seconds: number, busy = true) {
  for (let n = 0; n < seconds; n++) {
    time += 1000
    if (busy) watch.touch()
    watch.tick()
  }
}

beforeEach(() => {
  time = ids = today = 0
  visible = true
  report.mockClear()
  report.mockImplementation(async (_visit, seconds) => 100 + seconds)
})

describe('learning time', () => {
  test('continues from what was learnt earlier today', () => {
    const watch = make()
    watch.start(100)
    expect(today).toBe(100)
    pass(watch, 10)
    expect(today).toBe(110)
  })

  test('stands still when nobody does anything, and in the background', () => {
    const watch = make()
    watch.start(0)
    pass(watch, 300, false)
    expect(today).toBe(IDLE_AFTER / 1000 - 1)
    visible = false
    pass(watch, 30)
    expect(today).toBe(59)
    visible = true
    pass(watch, 5)
    expect(today).toBe(64)
  })

  test('a device that slept does not count', () => {
    const watch = make()
    watch.start(0)
    time += 3_600_000
    watch.touch()
    watch.tick()
    expect(today).toBe(2)
  })

  test('reports the running total of the visit', async () => {
    const watch = make()
    watch.start(100)
    pass(watch, 31)
    expect(report.mock.calls).toEqual([
      ['visit-1', 15],
      ['visit-1', 30],
    ])
    await watch.stop()
    expect(report).toHaveBeenLastCalledWith('visit-1', 31)
    pass(watch, 30)
    expect(report).toHaveBeenCalledTimes(3)
  })

  test('a report that failed is made up for', async () => {
    const watch = make()
    watch.start(0)
    report.mockRejectedValueOnce(new Error('offline'))
    pass(watch, 15)
    await vi.waitFor(() => expect(report).toHaveBeenCalledTimes(1))
    await Promise.resolve()
    await watch.stop()
    expect(report).toHaveBeenLastCalledWith('visit-1', 15)
    expect(report).toHaveBeenCalledTimes(2)
  })

  test('time from another device is added', async () => {
    const watch = make()
    watch.start(0)
    pass(watch, 15)
    await watch.flush()
    pass(watch, 1)
    expect(today).toBe(116)
  })

  test('nothing is measured before a start', () => {
    const watch = make()
    pass(watch, 60)
    expect(today).toBe(0)
    expect(report).not.toHaveBeenCalled()
  })
})

test('time of day is easy to read', () => {
  expect([0, 9, 60, 754, 3600, 3725].map(clock)).toEqual(['0:00', '0:09', '1:00', '12:34', '1:00:00', '1:02:05'])
})
