// Measures time spent learning: only while a lesson is open, in view, and somebody is doing something.

export const IDLE_AFTER = 60_000
export const REPORT_EVERY = 15

interface Options {
  /** Sends the total of this visit and returns everything learnt today. */
  report: (visit: string, seconds: number) => Promise<number>
  onchange: (secondsToday: number) => void
  visible?: () => boolean
  now?: () => number
  newId?: () => string
}

export function createStopwatch({
  report,
  onchange,
  visible = () => !document.hidden,
  now = () => performance.now(),
  newId = () => crypto.randomUUID(),
}: Options) {
  let visit: string | null = null
  let earlier = 0
  let spent = 0
  let reported = 0
  let last = 0
  let touched = 0

  const today = () => earlier + Math.floor(spent)

  function start(secondsToday: number) {
    visit = newId()
    earlier = secondsToday
    spent = reported = 0
    last = touched = now()
    onchange(today())
  }

  const touch = () => (touched = now())

  /** To be called about once a second. */
  function tick() {
    if (!visit) return
    const time = now()
    // A long gap means that the device slept. Nobody was learning then.
    if (visible() && time - touched < IDLE_AFTER) spent += Math.min(time - last, 2000) / 1000
    last = time
    onchange(today())
    if (spent - reported >= REPORT_EVERY) void flush()
  }

  async function flush() {
    if (!visit || Math.floor(spent) <= Math.floor(reported)) return
    const [current, seconds] = [visit, Math.floor(spent)]
    reported = seconds
    try {
      const total = await report(current, seconds)
      // Another device may have added something. Whatever happened meanwhile stays on top.
      if (visit === current) earlier = Math.max(earlier, total - seconds)
    } catch {
      // The next report contains this time as well.
      if (visit === current) reported = Math.min(reported, seconds - 1)
    }
  }

  async function stop() {
    const last = flush()
    visit = null
    await last
  }

  return { start, touch, tick, flush, stop }
}

/** 754 becomes 12:34. */
export function clock(seconds: number): string {
  const [hours, minutes] = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60]
  const rest = String(seconds % 60).padStart(2, '0')
  return hours ? `${hours}:${String(minutes).padStart(2, '0')}:${rest}` : `${minutes}:${rest}`
}
