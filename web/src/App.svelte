<script lang="ts">
  import { ApiError, createApi, type FailureKind } from './lib/api'
  import { createStopwatch } from './lib/stopwatch'
  import { isQuiet, rememberQuiet } from './lib/quiet'
  import { texts } from './lib/texts'
  import type { Arena, DuelKind, Me, Practice, Progress, Session, Together } from './lib/types'
  import Failure from './parts/Failure.svelte'
  import DuelView from './views/DuelView.svelte'
  import Home from './views/Home.svelte'
  import PracticeView from './views/PracticeView.svelte'
  import ProgressView from './views/ProgressView.svelte'
  import SessionView from './views/SessionView.svelte'
  import TogetherView from './views/TogetherView.svelte'

  // Empty means: the server that delivered this page. An app for iOS would set its address here.
  const api = createApi(import.meta.env.VITE_API_BASE ?? '')

  type View =
    | { name: 'home' }
    | { name: 'session'; session: Session }
    | { name: 'practice'; practice: Practice }
    | { name: 'progress'; progress: Progress }
    | { name: 'together'; page: Together }
    | { name: 'duel'; duel: Arena }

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
      // It appears at the top, and some pages are long.
      window.scrollTo(0, 0)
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
  /** The page about the two of us, after doing something there if `action` is given. */
  const showTogether = (action = api.together) =>
    attempt(async () => {
      const page = await action().catch((error) => {
        // The other one was faster, so what is needed is the page as it is now.
        if (error instanceof ApiError && error.kind === 'refused') return api.together()
        throw error
      })
      if (view.name !== 'together') window.scrollTo(0, 0)
      view = { name: 'together', page }
    })
  const openDuel = (action: () => Promise<Arena>) =>
    attempt(async () => {
      let duel: Arena
      try {
        duel = await action()
      } catch (error) {
        if (error instanceof ApiError && error.kind === 'refused') return leaveDuel()
        throw error
      }
      const before = view.name
      view = { name: 'duel', duel }
      window.scrollTo(0, 0)
      if (before !== 'duel') stopwatch.start(learned)
    })
  const playDuel = (id: string) => openDuel(() => api.duel(id))
  const challenge = (kind: DuelKind) => openDuel(() => api.challenge(kind))
  async function leaveDuel() {
    await stopwatch.stop()
    await showTogether()
  }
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
    <Home
      {me}
      {busy}
      {learned}
      {quiet}
      onquiet={beQuiet}
      onstart={start}
      onpractise={practise}
      ontogether={() => showTogether()}
      onprogress={showProgress}
    />
  {:else if view.name === 'practice'}
    <PracticeView practice={view.practice} {me} {api} {learned} onback={goHome} />
  {:else if view.name === 'progress'}
    <ProgressView progress={view.progress} onback={goHome} />
  {:else if view.name === 'together'}
    <TogetherView
      page={view.page}
      {api}
      {busy}
      onchange={showTogether}
      onplay={playDuel}
      onchallenge={challenge}
      onback={goHome}
    />
  {:else if view.name === 'duel'}
    {const { duel } = $derived(view)}
    {#key duel}
      <DuelView
        {duel}
        {me}
        {api}
        {learned}
        {busy}
        onreload={() => playDuel(duel.id)}
        onchallenge={challenge}
        onleave={leaveDuel}
      />
    {/key}
  {:else}
    {#key view.session.id}
      <SessionView session={view.session} {me} {api} {learned} {quiet} onleave={goHome} onmore={more} />
    {/key}
  {/if}
</main>
