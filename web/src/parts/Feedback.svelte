<script lang="ts">
  import { explain, mark, unbroken } from '../lib/feedback'
  import { texts } from '../lib/texts'
  import type { Reply } from '../lib/types'

  let {
    reply,
    answer,
    lang,
    comesBack = false,
    gaveUp = false,
    showSolution = true,
  }: {
    reply: Reply
    answer: string
    lang: string
    comesBack?: boolean
    gaveUp?: boolean
    showSolution?: boolean
  } = $props()

  const solved = $derived(reply.result === 'correct' || reply.result === 'typo')
  const explanation = $derived(explain(reply, answer))
  const verdict = $derived(
    solved ? texts.right : gaveUp ? texts.gaveUp : reply.final ? texts.wrong : texts.almost,
  )
  const place = $derived(solved || gaveUp ? null : mark(answer, reply.hint_index))
  const several = $derived(answer.trim().includes(' '))
</script>

<div role="status" class={{ calm: solved || gaveUp }}>
  <p class="verdict">{verdict}</p>
  {#if place && several}
    <p class="writing given" {lang}>
      {place.before}
      {#if place.word}<mark>{place.word}</mark>{:else}<mark class="gap" aria-hidden="true"></mark>{/if}
      {place.after}
    </p>
  {/if}
  {#if explanation}<p>{explanation}</p>{/if}
  {#if reply.solution && showSolution}
    <div>
      {#if reply.result !== 'correct' && !gaveUp}<p class="label">{texts.solution}</p>{/if}
      <p class="writing solution" {lang}>{reply.solution}</p>
    </div>
  {/if}
  {#if reply.rule}
    <div>
      <p class="label">{texts.rule}</p>
      <p class="rule">{unbroken(reply.rule)}</p>
    </div>
  {/if}
  {#if comesBack}<p class="label">{texts.comesBack}</p>{/if}
</div>

<style>
  div {
    display: grid;
    gap: 0.75rem;
  }
  div div {
    gap: 0.1rem;
  }
  .verdict {
    color: var(--pencil);
    font-size: 1.375rem;
    font-weight: 700;
  }
  .calm .verdict {
    color: var(--moss);
  }
  .rule {
    white-space: pre-line;
  }
  .label {
    color: var(--faded);
  }
  .given,
  .solution {
    font-size: 1.375rem;
    line-height: 1.6;
  }
  .solution {
    color: var(--moss);
    font-weight: 700;
    line-height: 1.4;
  }
  /* The red pencil. */
  mark {
    background: none;
    color: inherit;
    text-decoration: underline wavy var(--pencil) 2px;
    text-underline-offset: 0.3em;
  }
  .gap {
    display: inline-block;
    width: 2.5rem;
    border-bottom: 3px solid var(--pencil);
  }
</style>
