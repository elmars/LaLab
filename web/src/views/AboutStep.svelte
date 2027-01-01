<script lang="ts">
  import { ApiError, type AboutAnswer, type Api, type FailureKind } from '../lib/api'
  import { texts } from '../lib/texts'
  import type { Me, Question, Step, Told } from '../lib/types'
  import AboutForm from '../parts/AboutForm.svelte'
  import Failure from '../parts/Failure.svelte'
  import Listen from '../parts/Listen.svelte'
  import Speak from '../parts/Speak.svelte'

  let {
    question,
    sessionId,
    me,
    api,
    quiet,
    onsteps,
    onfinish,
  }: {
    question: Question
    sessionId: string
    me: Me
    api: Api
    quiet: boolean
    /** The rest of the session, now with what was just told. */
    onsteps: (steps: Step[]) => void
    onfinish: () => void
  } = $props()

  let busy = $state(false)
  let refused = $state(false)
  let told = $state.raw<Told | null>(null)
  let failure = $state<{ kind: FailureKind; retry: () => void } | null>(null)

  const focus = (node: HTMLButtonElement) => node.focus({ preventScroll: true })

  async function tell(answer: AboutAnswer) {
    busy = true
    refused = false
    failure = null
    try {
      const reply = await api.tell(question.key, { ...answer, sessionId })
      if (!reply.sentence) return onfinish()
      if (reply.steps) onsteps(reply.steps)
      told = reply
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      if (error.kind === 'refused') refused = true
      else failure = { kind: error.kind, retry: () => tell(answer) }
    } finally {
      busy = false
    }
  }
</script>

<p class="kind">{texts.aQuestionForYou}</p>
<div class="question">
  <h1 class="writing" lang={me.locale}>{question.question}</h1>
  <p>{question.translation}</p>
</div>
{#if failure}<Failure kind={failure.kind} onretry={failure.retry} />{/if}
{#if told}
  <p class="sentence writing" role="status" lang={me.locale}>{told.sentence}</p>
  {#if told.audio}
    <Listen url={api.soundUrl(told.audio)} synthetic auto={!quiet} />
    {#if me.speaking && !quiet}
      <Speak
        submit={(recording) => api.tryOut({ kind: 'about', id: question.key }, recording)}
        model={api.soundUrl(told.audio)}
        lang={me.locale}
        {api}
      />
    {/if}
  {/if}
  <p class="note">{texts.nowPersonal}</p>
  <button class="primary" type="button" {@attach focus} onclick={onfinish}>{texts.next}</button>
{:else}
  {#if question.hint}<p>{question.hint}</p>{/if}
  <AboutForm
    {question}
    lang={me.locale}
    {busy}
    {refused}
    onsave={(value, pronoun) => void tell({ value, pronoun })}
  />
  <div class="others">
    {#if question.declinable}
      <button class="quiet" type="button" disabled={busy} onclick={() => void tell({})}>{texts.notForMe}</button>
    {/if}
    <button class="quiet" type="button" disabled={busy} onclick={() => void tell({ later: true })}
      >{texts.askLater}</button
    >
  </div>
  <p class="note">{me.listening ? texts.whereItGoesWithVoice : texts.whereItGoes}</p>
{/if}

<style>
  .kind,
  .question p,
  .note {
    color: var(--faded);
  }
  .question {
    display: grid;
    gap: 0.5rem;
  }
  h1 {
    font-size: clamp(1.875rem, 9vw, 2.5rem);
    font-weight: 400;
    line-height: 1.25;
  }
  .sentence {
    font-size: 1.625rem;
    line-height: 1.5;
  }
  .others {
    display: flex;
    flex-wrap: wrap;
    gap: 0 1.5rem;
  }
  .note {
    font-size: 0.9375rem;
  }
</style>
