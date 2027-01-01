<script lang="ts">
  import { ApiError, createApi, type FailureKind } from './lib/api'
  import { createStopwatch } from './lib/stopwatch'
  import { isQuiet, rememberQuiet } from './lib/quiet'
  import { texts } from './lib/texts'
  import type { Arena, DuelKind, Known, Me, PairPage, People, Practice, Progress, Session } from './lib/types'
  import Failure from './parts/Failure.svelte'
  import AboutView from './views/AboutView.svelte'
  import DuelView from './views/DuelView.svelte'
  import Home from './views/Home.svelte'
  import PairView from './views/PairView.svelte'
  import PeopleView from './views/PeopleView.svelte'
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
    | { name: 'people'; people: People }
    | { name: 'pair'; page: PairPage }
    | { name: 'duel'; duel: Arena }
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
  const showAbout = () =>
    attempt(async () => {
      view = { name: 'about', known: await api.about() }
    })
  /** Whoever was faster, or ended the connection: what is needed then is what holds now. */
  const orElse = <T,>(action: () => Promise<T>, instead: () => Promise<T>) =>
    action().catch((error) => {
      if (error instanceof ApiError && error.kind === 'refused') return instead()
      throw error
    })
  function show(next: View) {
    if (view.name !== next.name) window.scrollTo(0, 0)
    view = next
  }

  // With a single connection there is nobody to choose, so the list is left out.
  let skipped = $state(false)
  const showPeople = (action = api.people) =>
    attempt(async () => {
      skipped = false
      show({ name: 'people', people: await orElse(action, api.people) })
    })
  const showTogether = () =>
    attempt(async () => {
      const people = await api.people()
      const [only, another] = people.connected
      skipped = !!only && !another && !people.invitations.length
      if (only && skipped) await showPair(only.id)
      else show({ name: 'people', people })
    })
  const accept = (name: string) =>
    attempt(async () => {
      const people = await orElse(() => api.accept(name), api.people)
      const pair = people.connected.find((c) => c.name === name)
      if (pair) await showPair(pair.id)
      else show({ name: 'people', people })
    })
  const showPair = (id: string, action = () => api.pair(id)) =>
    attempt(async () => {
      const asItIs = () => orElse<PairPage | null>(() => api.pair(id), async () => null)
      const page = await orElse<PairPage | null>(action, asItIs)
      if (page) show({ name: 'pair', page })
      else await showPeople()
    })

  const openDuel = (pairId: string, action: () => Promise<Arena>) =>
    attempt(async () => {
      const duel = await orElse<Arena | null>(action, async () => null)
      if (!duel) return leaveDuel(pairId)
      const playing = view.name === 'duel'
      view = { name: 'duel', duel }
      window.scrollTo(0, 0)
      if (!playing) stopwatch.start(learned)
    })
  const playDuel = (pairId: string, id: string) => openDuel(pairId, () => api.duel(id))
  const challenge = (pairId: string, kind: DuelKind) =>
    openDuel(pairId, () => api.challenge(pairId, kind, quiet))
  async function leaveDuel(pairId: string) {
    await stopwatch.stop()
    await showPair(pairId)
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
      ontogether={showTogether}
      onprogress={showProgress}
    />
  {:else if view.name === 'practice'}
    <PracticeView practice={view.practice} {me} {api} {learned} onback={goHome} />
  {:else if view.name === 'progress'}
    <ProgressView progress={view.progress} onabout={showAbout} onback={goHome} />
  {:else if view.name === 'about'}
    <AboutView known={view.known} {me} {api} onback={showProgress} />
  {:else if view.name === 'people'}
    <PeopleView
      people={view.people}
      {api}
      {busy}
      onchange={showPeople}
      onaccept={accept}
      onopen={(id) => showPair(id)}
      onback={goHome}
    />
  {:else if view.name === 'pair'}
    {const { page } = $derived(view)}
    <PairView
      {page}
      {api}
      {quiet}
      {busy}
      onchange={(action) => showPair(page.id, action)}
      onplay={(id) => playDuel(page.id, id)}
      onchallenge={(kind) => challenge(page.id, kind)}
      onend={() => showPeople(() => api.endPair(page.id))}
      onothers={skipped ? () => showPeople() : undefined}
      onback={skipped ? goHome : () => showPeople()}
    />
  {:else if view.name === 'duel'}
    {const { duel } = $derived(view)}
    {#key duel}
      <DuelView
        {duel}
        {me}
        {api}
        {learned}
        {quiet}
        {busy}
        onreload={() => playDuel(duel.pair, duel.id)}
        onchallenge={(kind) => challenge(duel.pair, kind)}
        onleave={() => leaveDuel(duel.pair)}
      />
    {/key}
  {:else}
    {#key view.session.id}
      <SessionView session={view.session} {me} {api} {learned} {quiet} onleave={goHome} onmore={more} />
    {/key}
  {/if}
</main>
