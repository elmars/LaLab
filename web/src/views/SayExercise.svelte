<script lang="ts">
  import { ApiError, type Api, type FailureKind } from '../lib/api'
  import type { Outcome } from '../lib/run'
  import { texts } from '../lib/texts'
  import type { Exercise, Me, Spoken } from '../lib/types'
  import Failure from '../parts/Failure.svelte'
  import Listen from '../parts/Listen.svelte'
  import Speak from '../parts/Speak.svelte'

  let {
    exercise,
    sessionId,
    step,
    round,
    me,
    api,
    ontype,
    onfinish,
  }: {
    exercise: Exercise
    sessionId: string
    step: number
    round: number
    me: Me
    api: Api
    ontype: () => void
    /** Without an outcome, the word simply comes back another day. */
    onfinish: (outcome?: Outcome) => void
  } = $props()

  let tries = $state(0)
  let solution = $state<string | null>(null)
  let recognised = $state(false)
  let revealed = $state(false)
  let stuck = $state(false)
  let pending = false
  let failure = $state<{ kind: FailureKind; retry: () => void } | null>(null)

  const model = $derived(revealed && exercise.audio ? api.soundUrl(exercise.audio) : null)
  const base = $derived({ sessionId, step, round })

  let answerId = crypto.randomUUID()
  let lastRecording: Blob | null = null

  function submit(recording: Blob) {
    // The same recording sent again after a lost connection must not count twice.
    if (recording !== lastRecording) answerId = crypto.randomUUID()
    lastRecording = recording
    return api.say({ ...base, answerId }, recording)
  }

  function take(reply: Spoken) {
    if (reply.verdict === 'unavailable') {
      stuck = revealed = true
      return
    }
    if (reply.verdict === 'no_speech') return
    tries++
    recognised = reply.verdict !== 'not_recognised'
    if (recognised || reply.final) revealed = true
    if (reply.final) solution = reply.solution ?? ''
  }

  async function giveUp() {
    if (pending) return
    pending = true
    failure = null
    try {
      const reply = await api.answer({ ...base, answerId: crypto.randomUUID(), answer: '', giveUp: true })
      solution = reply.solution ?? ''
      recognised = false
      revealed = true
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      failure = { kind: error.kind, retry: giveUp }
    } finally {
      pending = false
    }
  }

  const focus = (node: HTMLButtonElement) => node.focus({ preventScroll: true })
</script>

<div class="task">
  <h1>{texts.instructions.say_word}</h1>
  <p class="prompt writing" lang="de" data-testid="prompt">{exercise.prompt}</p>
</div>

{#if solution && !recognised}
  <div>
    <p class="label">{texts.solution}</p>
    <p class="solution writing" lang={me.locale}>{solution}</p>
  </div>
{/if}
{#if model}<Listen url={model} synthetic />{/if}

<Speak
  {submit}
  {model}
  {api}
  lang={me.locale}
  locked={solution !== null}
  onreply={take}
  onblocked={() => (stuck = true)}
/>

{#if failure}<Failure kind={failure.kind} onretry={failure.retry} />{/if}
{#if solution !== null}
  <button
    class="primary"
    type="button"
    {@attach focus}
    onclick={() => onfinish({ solved: recognised, tries, solution: solution ?? '' })}>{texts.next}</button
  >
{:else}
  <div class="actions">
    {#if !revealed}
      <button class="quiet" type="button" onclick={ontype}>{texts.typeInstead}</button>
    {/if}
    <button class="quiet" type="button" onclick={giveUp}>{texts.giveUp}</button>
    {#if stuck}
      <button class="quiet" type="button" onclick={() => onfinish()}>{texts.withoutSpeaking}</button>
    {/if}
  </div>
{/if}

<style>
  .task {
    display: grid;
    gap: 1rem;
  }
  h1 {
    color: var(--faded);
    font-size: 1.0625rem;
    font-weight: 500;
  }
  .prompt {
    font-size: clamp(2rem, 10vw, 2.75rem);
    line-height: 1.3;
    overflow-wrap: anywhere;
  }
  .label {
    color: var(--faded);
  }
  .solution {
    color: var(--moss);
    font-size: 1.75rem;
    font-weight: 700;
    line-height: 1.4;
  }
  .actions {
    display: grid;
    gap: 0.5rem;
  }
</style>
