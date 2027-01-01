<script lang="ts">
  import { ApiError, createApi, type FailureKind } from './lib/api'
  import { createStopwatch } from './lib/stopwatch'
  import { isQuiet, rememberQuiet } from './lib/quiet'
  import { texts } from './lib/texts'
  import type { Known, Me, Practice, Progress, Session } from './lib/types'
  import Failure from './parts/Failure.svelte'
  import AboutView from './views/AboutView.svelte'
  import Home from './views/Home.svelte'
  import PracticeView from './views/PracticeView.svelte'
  import ProgressView from './views/ProgressView.svelte'
  import SessionView from './views/SessionView.svelte'

  // Empty means: the server that delivered this page. An app for iOS would set its address here.
  const api = createApi(import.meta.env.VITE_API_BASE ?? '')

  type View =
    | { name: 'home' }
    | { name: 'session'; session: Session }
    | { name: 'practice'; practice: Practice }
    | { name: 'progress'; progress: Progress }
    | { name: 'about'; known: Known[] }

  // Views change without changing the address, because iOS then asks for the microphone again.
  let view = $state.raw<View>({ name: 'home' })
  let me = $state.raw<Me | null>(null)
  let busy = $state(false)
  let learned = $state(0)
  let quiet = $state(isQuiet())
  let failure = $state<{ kind: FailureKind; retry: () => void } | null>(null)

  async function attempt(action: () => Promise<void>) {
    busy = true
    failure = null
    try {
      await action()
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      failure = { kind: error.kind, retry: () => attempt(action) }
    } finally {
      busy = false
    }
  }

  const stopwatch = createStopwatch({
    report: async (visit, seconds) => (await api.time(visit, seconds)).today,
    onchange: (seconds) => (learned = seconds),
  })

  $effect(() => {
    const ticking = setInterval(stopwatch.tick, 1000)
    return () => clearInterval(ticking)
  })

  const start = (minutes: number, extra = false) =>
    attempt(async () => {
      const session = await api.startSession(minutes, extra, quiet)
      await stopwatch.stop()
      view = { name: 'session', session }
      stopwatch.start(learned)
    })
  /** Goes on right away: with what is left of today, or with new words once that is done. */
  const more = () =>
    attempt(async () => {
      me = await api.me(quiet)
      await start(20, me.done)
    })
  function beQuiet(wanted: boolean) {
    quiet = wanted
    rememberQuiet(wanted)
    // What is left to do today depends on it.
    void refresh()
  }
  const practise = () =>
    attempt(async () => {
      view = { name: 'practice', practice: await api.practice() }
      stopwatch.start(learned)
    })
  const showProgress = () =>
    attempt(async () => {
      view = { name: 'progress', progress: await api.progress() }
    })
  const showAbout = () =>
    attempt(async () => {
      view = { name: 'about', known: await api.about() }
    })
  const refresh = () =>
    attempt(async () => {
      me = await api.me(quiet)
      learned = me.today.seconds
    })
  async function goHome() {
    view = { name: 'home' }
    await stopwatch.stop()
    await refresh()
  }

  void refresh()
</script>

<!-- iOS may close the page without another word once it is hidden. -->
<svelte:document onvisibilitychange={() => void stopwatch.flush()} />
<svelte:window onpointerdown={stopwatch.touch} onkeydown={stopwatch.touch} />

<main>
  {#if failure}
    <Failure kind={failure.kind} onretry={failure.retry} />
  {/if}
  {#if !me}
    {#if busy}<p>{texts.loading}</p>{/if}
  {:else if view.name === 'home'}
    <Home {me} {busy} {learned} {quiet} onquiet={beQuiet} onstart={start} onpractise={practise} onprogress={showProgress} />
  {:else if view.name === 'practice'}
    <PracticeView practice={view.practice} {me} {api} {learned} onback={goHome} />
  {:else if view.name === 'progress'}
    <ProgressView progress={view.progress} onabout={showAbout} onback={goHome} />
  {:else if view.name === 'about'}
    <AboutView known={view.known} {me} {api} onback={showProgress} />
  {:else}
    {#key view.session.id}
      <SessionView session={view.session} {me} {api} {learned} {quiet} onleave={goHome} onmore={more} />
    {/key}
  {/if}
</main>
