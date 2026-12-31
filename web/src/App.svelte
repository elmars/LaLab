<script lang="ts">
  import { ApiError, createApi, type FailureKind } from './lib/api'
  import { texts } from './lib/texts'
  import type { Me, Progress, Session } from './lib/types'
  import Failure from './parts/Failure.svelte'
  import Home from './views/Home.svelte'
  import ProgressView from './views/ProgressView.svelte'
  import SessionView from './views/SessionView.svelte'

  // Empty means: the server that delivered this page. An app for iOS would set its address here.
  const api = createApi(import.meta.env.VITE_API_BASE ?? '')

  type View =
    { name: 'home' } | { name: 'session'; session: Session } | { name: 'progress'; progress: Progress }

  // Views change without changing the address, because iOS then asks for the microphone again.
  let view = $state.raw<View>({ name: 'home' })
  let me = $state.raw<Me | null>(null)
  let busy = $state(false)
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

  const start = (minutes: number) =>
    attempt(async () => {
      view = { name: 'session', session: await api.startSession(minutes) }
    })
  const showProgress = () =>
    attempt(async () => {
      view = { name: 'progress', progress: await api.progress() }
    })
  const goHome = () => (view = { name: 'home' })

  void attempt(async () => {
    me = await api.me()
  })
</script>

<main>
  {#if failure}
    <Failure kind={failure.kind} onretry={failure.retry} />
  {/if}
  {#if !me}
    {#if busy}<p>{texts.loading}</p>{/if}
  {:else if view.name === 'home'}
    <Home {me} {busy} onstart={start} onprogress={showProgress} />
  {:else if view.name === 'progress'}
    <ProgressView progress={view.progress} onback={goHome} />
  {:else}
    <SessionView session={view.session} {me} {api} onleave={goHome} />
  {/if}
</main>
