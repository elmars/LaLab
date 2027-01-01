<script lang="ts">
  import { ApiError, type Api, type FailureKind } from '../lib/api'
  import { playInTurn } from '../lib/player'
  import { MicrophoneError, record, type MicrophoneFailure, type Take } from '../lib/recorder'
  import { texts } from '../lib/texts'
  import type { Spoken } from '../lib/types'
  import Failure from './Failure.svelte'
  import Marked from './Marked.svelte'

  let {
    submit,
    model,
    lang,
    api,
    seconds = 6,
    locked = false,
    onreply,
    onblocked,
  }: {
    submit: (recording: Blob) => Promise<Spoken>
    /** Address of the voice to compare with. Null while it would give the answer away. */
    model: string | null
    lang: string
    api: Api
    /** The longest recording. */
    seconds?: number
    locked?: boolean
    onreply?: (reply: Spoken) => void
    onblocked?: () => void
  } = $props()

  let phase = $state<'ready' | 'opening' | 'recording' | 'checking'>('ready')
  let take: Take | null = null
  let recording = $state.raw<Blob | null>(null)
  let reply = $state.raw<Spoken | null>(null)
  let blocked = $state<MicrophoneFailure | null>(null)
  let failure = $state<{ kind: FailureKind; retry: () => void } | null>(null)
  let disputed = $state(false)
  let gone = false

  const own = $derived(recording ? URL.createObjectURL(recording) : null)
  const good = $derived(reply?.verdict === 'pass' || reply?.verdict === 'unsure')

  $effect(() => {
    const url = own
    return () => {
      if (url) URL.revokeObjectURL(url)
    }
  })
  $effect(() => () => {
    gone = true
    take?.stop()
  })

  async function toggle() {
    if (phase === 'recording') return take?.stop()
    if (phase !== 'ready' || locked) return
    phase = 'opening'
    blocked = failure = null
    try {
      take = await record(seconds * 1000)
    } catch (error) {
      if (!(error instanceof MicrophoneError)) throw error
      blocked = error.kind
      phase = 'ready'
      onblocked?.()
      return
    }
    // Left while iOS was still asking for permission.
    if (gone) take.stop()
    phase = 'recording'
    const spoken = await take.result
    take = null
    if (gone) return
    recording = spoken
    reply = null
    disputed = false
    await check()
  }

  async function check() {
    if (!recording) return
    phase = 'checking'
    failure = null
    try {
      reply = await submit(recording)
      onreply?.(reply)
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      failure = { kind: error.kind, retry: check }
    } finally {
      phase = 'ready'
    }
  }

  async function dispute() {
    if (!reply?.id) return
    try {
      await api.dispute(reply.id)
      disputed = true
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      failure = { kind: error.kind, retry: dispute }
    }
  }
</script>

{#if reply}
  <div class="result" role="status">
    {#if reply.words.length}<Marked words={reply.words} {lang} />{/if}
    <p class={['verdict', { good }]}>
      {texts.verdict[reply.verdict]}
      {#if reply.score !== null && reply.verdict !== 'not_recognised'}<small>{texts.score(reply.score)}</small
        >{/if}
    </p>
    {#if reply.tip}
      <p class="tip">
        <strong>{reply.tip.missing ? texts.tipMissing(reply.tip.word) : texts.tipAt(reply.tip.letters, reply.tip.word)}</strong>
        {#if !reply.tip.missing}{reply.tip.text ?? texts.tipListen}{/if}
      </p>
    {/if}
  </div>
{/if}

{#if blocked}<p class="blocked" role="alert">{texts.microphone[blocked]}</p>{/if}
{#if failure}<Failure kind={failure.kind} onretry={failure.retry} />{/if}

{#if !locked && !failure}
  <button
    class={['speak', { live: phase === 'recording' }]}
    style:--time="{seconds}s"
    type="button"
    disabled={phase === 'checking' || phase === 'opening'}
    onclick={toggle}
  >
    <svg viewBox="0 0 24 24" aria-hidden="true">
      {#if phase === 'recording'}
        <rect x="7" y="7" width="10" height="10" rx="1.5" />
      {:else}
        <rect x="9" y="3" width="6" height="11" rx="3" />
        <path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3" />
      {/if}
    </svg>
    <span>
      {#if phase === 'recording'}{texts.stopSpeaking}<small>{texts.listening}</small>
      {:else if phase === 'checking'}{texts.checking}
      {:else}{reply ? texts.speakAgain : texts.speak}{/if}
    </span>
  </button>
{/if}

{#if reply && phase === 'ready'}
  <div class="after">
    {#if own && model}
      <button class="quiet" type="button" onclick={() => playInTurn([model, own])}>{texts.compare}</button>
    {/if}
    {#if disputed}<p class="noted">{texts.disputed}</p>
    {:else if reply.id && reply.verdict !== 'pass'}
      <button class="quiet" type="button" onclick={dispute}>{texts.dispute}</button>
    {/if}
  </div>
{/if}

<style>
  .result {
    display: grid;
    gap: 0.5rem;
  }
  .verdict {
    font-size: 1.25rem;
    font-weight: 700;
    line-height: 1.35;
  }
  .verdict.good {
    color: var(--moss);
  }
  small {
    display: block;
    color: var(--faded);
    font-size: 0.9375rem;
    font-weight: 400;
  }
  .tip strong {
    display: block;
  }
  .blocked,
  .noted {
    color: var(--faded);
  }
  .speak {
    position: relative;
    isolation: isolate;
    display: flex;
    align-items: center;
    gap: 1rem;
    min-height: 4.5rem;
    padding: 0.75rem 1.5rem;
    overflow: hidden;
    border: 2px solid var(--ink);
    border-radius: 3rem;
    background: var(--ink);
    color: var(--paper);
    font-size: 1.125rem;
    font-weight: 650;
    text-align: left;
  }
  .speak small {
    color: inherit;
  }
  .speak:disabled {
    opacity: 0.6;
  }
  .live {
    border-color: var(--pencil);
    background: none;
    color: var(--ink);
  }
  /* Fills up while the recording runs, so that nobody is cut off by surprise. */
  .live::before {
    content: '';
    position: absolute;
    inset: 0;
    z-index: -1;
    background: var(--pencil);
    opacity: 0.22;
    transform-origin: left;
    animation: fill var(--time) linear both;
  }
  @keyframes fill {
    from {
      transform: scaleX(0);
    }
  }
  svg {
    flex: none;
    width: 2rem;
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
  }
  svg rect {
    fill: currentColor;
  }
  .live svg {
    color: var(--pencil);
  }
  .after {
    display: grid;
    gap: 0.25rem;
  }
</style>
