<script lang="ts">
  import { ApiError, type Api, type FailureKind, type Given } from '../lib/api'
  import type { Outcome } from '../lib/run'
  import { texts } from '../lib/texts'
  import type { Exercise, Me, Reply } from '../lib/types'
  import ChoiceAnswer from '../parts/ChoiceAnswer.svelte'
  import Failure from '../parts/Failure.svelte'
  import Feedback from '../parts/Feedback.svelte'
  import Listen from '../parts/Listen.svelte'
  import TextAnswer from '../parts/TextAnswer.svelte'
  import TileAnswer from '../parts/TileAnswer.svelte'

  let {
    exercise,
    submit,
    me,
    api,
    lastRound = true,
    quiet = false,
    onfinish,
  }: {
    exercise: Exercise
    submit: (given: Given) => Promise<Reply>
    me: Me
    api: Api
    /** Whether a mistake is settled with this answer, or comes back later. */
    lastRound?: boolean
    /** Nothing makes a sound by itself. */
    quiet?: boolean
    onfinish: (outcome: Outcome) => void
  } = $props()

  const GAP = /_{2,}/
  const BASE_LANGUAGE = 'de'

  let answer = $state('')
  let given = $state('')
  let reply = $state<Reply | null>(null)
  let tries = $state(0)
  let gaveUp = $state(false)
  let pending = $state<Given | null>(null)
  let failure = $state<{ kind: FailureKind; retry: () => void } | null>(null)
  let report = $state<'offered' | 'asking' | 'sent'>('offered')

  // Somebody who cannot speak right now writes the word instead.
  const typed = $derived(exercise.type === 'say_word')
  const asksForMeaning = $derived(exercise.type === 'hear_meaning' || exercise.type === 'read_meaning')
  const answerLang = $derived(asksForMeaning ? BASE_LANGUAGE : me.locale)
  const promptLang = $derived(
    ['read_meaning', 'choice', 'gap', 'transform'].includes(exercise.type) ? me.locale : BASE_LANGUAGE,
  )
  const byTap = $derived(exercise.type === 'hear_meaning' || exercise.type === 'choice')
  const gap = $derived(exercise.prompt.split(GAP))
  const final = $derived(reply?.final ?? false)
  const solved = $derived(reply?.result === 'correct' || reply?.result === 'typo')
  const locked = $derived(pending !== null || final)

  async function send(text: string, giveUp = false) {
    if (locked || (!giveUp && !text.trim())) return
    answer = text
    pending = { answerId: crypto.randomUUID(), answer: text, giveUp, typed }
    await deliver()
  }

  /** Sends the pending answer, unchanged and under the same id when it is sent again. */
  async function deliver() {
    if (!pending) return
    failure = null
    try {
      reply = await submit(pending)
      given = pending.answer
      gaveUp = pending.giveUp && reply.result !== 'correct' && reply.result !== 'typo'
      tries++
      pending = null
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      failure = { kind: error.kind, retry: deliver }
    }
  }

  async function sendReport() {
    failure = null
    try {
      await api.report(exercise.id)
      report = 'sent'
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      failure = { kind: error.kind, retry: sendReport }
    }
  }

  const finish = () => onfinish({ solved, tries, solution: reply?.solution ?? '' })
  const focus = (node: HTMLButtonElement) => node.focus()
</script>

<div class="task">
  <h1>{texts.instructions[typed ? 'write_word' : exercise.type]}</h1>
  {#if exercise.audio && !typed}
    <Listen url={api.soundUrl(exercise.audio)} auto={exercise.type === 'hear_meaning' && !quiet} />
  {/if}
  {#if exercise.prompt}
    <p class={['prompt writing', { short: exercise.kind === 'word' }]} lang={promptLang} data-testid="prompt">
      {#if gap.length > 1}{gap[0]}<span class={['gap', { filled: answer, solution: final }]}
          >{reply?.solution ?? answer}</span
        >{gap.slice(1).join(' … ')}{:else}{exercise.prompt}{/if}
    </p>
  {/if}
</div>

<form
  onsubmit={(event) => {
    event.preventDefault()
    if (final) finish()
    else void send(answer)
  }}
>
  {#if byTap}
    <ChoiceAnswer
      choices={exercise.choices}
      chosen={answer}
      solution={reply?.solution ?? null}
      lang={answerLang}
      disabled={locked}
      onchoose={(choice) => send(choice)}
    />
  {:else if !final}
    {#if reply}<Feedback {reply} answer={given} lang={answerLang} />{/if}
    {#if exercise.type === 'order'}
      <TileAnswer bind:value={answer} tiles={exercise.choices} lang={answerLang} disabled={locked} />
    {:else}
      <TextAnswer
        bind:value={answer}
        lang={answerLang}
        keys={asksForMeaning ? '' : me.distinct_letters}
        disabled={locked}
      />
    {/if}
  {/if}

  {#if reply && final}
    <Feedback
      {reply}
      answer={given}
      lang={answerLang}
      comesBack={!solved && !lastRound}
      {gaveUp}
      showSolution={!byTap && gap.length === 1}
    />
  {/if}

  {#if failure}
    <Failure kind={failure.kind} onretry={failure.retry} />
  {/if}
  {#if final}
    <div class="actions">
      <button class="primary" type="submit" {@attach focus}>{texts.next}</button>
      {#if report === 'sent'}
        <p class="reported">{texts.reported}</p>
      {:else}
        <button
          class="quiet"
          type="button"
          onclick={() => (report === 'asking' ? sendReport() : (report = 'asking'))}
          >{report === 'asking' ? texts.reportConfirm : texts.report}</button
        >
      {/if}
    </div>
  {:else if !failure}
    <div class="actions">
      {#if !byTap}
        <button class="primary" type="submit" disabled={locked || !answer.trim()}
          >{reply ? texts.checkAgain : texts.check}</button
        >
      {/if}
      <button class="quiet" type="button" disabled={locked} onclick={() => send(answer, true)}
        >{texts.giveUp}</button
      >
    </div>
  {/if}
</form>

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
    font-size: 1.5rem;
    line-height: 1.5;
    overflow-wrap: anywhere;
  }
  .short {
    font-size: clamp(2rem, 10vw, 2.75rem);
    line-height: 1.3;
  }
  .gap {
    display: inline-block;
    min-width: 4rem;
    min-height: 1.5em;
    vertical-align: bottom;
    border-bottom: 2px solid var(--rule);
    text-align: center;
  }
  .filled {
    border-bottom-color: var(--ink);
  }
  .solution {
    border-bottom-color: var(--moss);
    color: var(--moss);
    font-weight: 700;
  }
  form {
    display: grid;
    gap: 1.5rem;
  }
  .actions {
    display: grid;
    gap: 0.5rem;
  }
  .reported {
    color: var(--faded);
    padding: 0.6rem 0;
  }
</style>
