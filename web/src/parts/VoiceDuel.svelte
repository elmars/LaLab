<script lang="ts">
  import { createAnswerIds } from '../lib/answerIds'
  import { ApiError, type Api, type FailureKind } from '../lib/api'
  import { texts } from '../lib/texts'
  import type { Arena, Me, Spoken } from '../lib/types'
  import Failure from './Failure.svelte'
  import Listen from './Listen.svelte'
  import Speak from './Speak.svelte'

  let {
    duel,
    me,
    api,
    guarded,
    onplayed,
    onfinish,
  }: {
    duel: Extract<Arena, { kind: 'voice' }>
    me: Me
    api: Api
    guarded: <T>(request: Promise<T>) => Promise<T>
    onplayed: (tries: number) => void
    onfinish: () => void
  } = $props()

  // svelte-ignore state_referenced_locally
  let tries = $state(duel.played)
  // svelte-ignore state_referenced_locally
  let best = $state(duel.score)
  let stopping = $state(false)
  let failure = $state<{ kind: FailureKind; retry: () => void } | null>(null)

  const over = $derived(tries >= duel.size)
  const model = $derived(api.soundUrl(duel.audio))
  const answerId = createAnswerIds()
  const submit = (recording: Blob) => guarded(api.sayInDuel(duel.id, answerId(recording), recording))

  function take(reply: Spoken) {
    if (reply.verdict === 'no_speech' || reply.verdict === 'unavailable') return
    tries++
    best = Math.max(best ?? 0, reply.score ?? 0)
    onplayed(tries)
  }

  async function stop() {
    stopping = true
    failure = null
    try {
      await guarded(api.stopDuel(duel.id))
      onfinish()
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      failure = { kind: error.kind, retry: stop }
    } finally {
      stopping = false
    }
  }

  const focus = (node: HTMLButtonElement) => node.focus({ preventScroll: true })
</script>

<div class="item">
  <p class="instruction">{texts.sameWord}</p>
  <h1 class="writing" lang={me.locale}>{duel.word}</h1>
  <p class="meaning">{duel.meaning}</p>
</div>
<div class="voices">
  <Listen url={model} />
  <Listen url={api.soundUrl(duel.audio, true)} label={texts.listenSlowly} />
</div>

<p class="tries" data-testid="tries">
  {texts.tryOf(Math.min(tries + 1, duel.size), duel.size)}{#if best !== null}<span>{texts.best(best)}</span>{/if}
</p>
<Speak {submit} {model} {api} lang={me.locale} locked={over || stopping} onreply={take} />

{#if failure}<Failure kind={failure.kind} onretry={failure.retry} />{/if}
{#if over}
  <button class="primary" type="button" {@attach focus} onclick={onfinish}>{texts.next}</button>
{:else if tries && !failure}
  <button class="outlined" type="button" disabled={stopping} onclick={stop}>{texts.keepBest}</button>
{/if}

<style>
  .item {
    display: grid;
    gap: 0.25rem;
  }
  .instruction,
  .meaning,
  .tries {
    color: var(--faded);
  }
  h1 {
    font-size: clamp(2.25rem, 12vw, 3rem);
    font-weight: 400;
    line-height: 1.3;
    overflow-wrap: anywhere;
  }
  .meaning {
    font-size: 1.1875rem;
  }
  .voices {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
  }
  .tries {
    display: flex;
    justify-content: space-between;
    gap: 1rem;
  }
</style>
