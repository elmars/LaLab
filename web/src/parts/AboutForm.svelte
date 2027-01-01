<script lang="ts">
  import { texts } from '../lib/texts'
  import type { Question } from '../lib/types'

  let {
    question,
    value = '',
    pronoun = null,
    lang,
    busy,
    refused,
    onsave,
  }: {
    question: Question
    value?: string
    pronoun?: string | null
    lang: string
    busy: boolean
    /** The server did not take the last answer. */
    refused: boolean
    onsave: (value: string, pronoun: string | null) => void
  } = $props()

  // svelte-ignore state_referenced_locally
  let text = $state(value)
  // svelte-ignore state_referenced_locally
  let chosen = $state(pronoun)
  const pronouns = $derived(Object.keys(question.frames))
  const frame = $derived((chosen && question.frames[chosen]) ?? question.frame ?? question.frames[pronouns[0] ?? ''] ?? '___')
  const parts = $derived(frame.split('___'))
  const ready = $derived(text.trim() !== '' && (chosen !== null || pronouns.length === 0))

  function save(event: SubmitEvent) {
    event.preventDefault()
    if (ready && !busy) onsave(text.trim(), chosen)
  }
</script>

<form onsubmit={save}>
  {#if pronouns.length}
    <fieldset>
      <legend>{texts.whichPronoun}</legend>
      {#each pronouns as name (name)}
        <label>
          <input type="radio" name="pronoun" value={name} bind:group={chosen} disabled={busy} />
          <span class="writing" {lang}>{name}</span>
          <small>{question.pronouns[name]}</small>
        </label>
      {/each}
    </fieldset>
  {/if}
  <label class="frame writing" {lang}>
    <span>{parts[0]}</span>
    <input
      type="text"
      aria-label={question.label}
      autocomplete="off"
      autocapitalize="words"
      spellcheck="false"
      enterkeyhint="done"
      maxlength="30"
      disabled={busy}
      bind:value={text}
    /><span>{parts[1]}</span>
  </label>
  {#if refused}<p role="alert">{texts.onlyNames}</p>{/if}
  <button class="primary" type="submit" disabled={!ready || busy}>{texts.save}</button>
</form>

<style>
  form {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 1.5rem;
  }
  fieldset {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    margin: 0;
    padding: 0;
    border: 0;
  }
  legend {
    padding: 0 0 0.5rem;
    color: var(--faded);
  }
  fieldset label {
    position: relative;
    display: flex;
    align-items: baseline;
    gap: 0.4rem;
    min-height: 2.75rem;
    padding: 0.5rem 0.9rem;
    border: 2px solid var(--rule);
    border-radius: 0.5rem;
  }
  fieldset label:has(:checked) {
    border-color: var(--ink);
    background: var(--sheet);
  }
  fieldset label:has(:focus-visible) {
    outline: 3px solid var(--ink);
    outline-offset: 3px;
  }
  fieldset input {
    position: absolute;
    opacity: 0;
    pointer-events: none;
  }
  small {
    color: var(--faded);
    font-size: 0.9375rem;
  }
  .frame {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    font-size: 1.625rem;
    line-height: 1.5;
  }
  .frame input {
    flex: 1 1 7rem;
    width: 7rem;
    margin-left: 0.35em;
    padding: 0.1rem 0;
    border: 0;
    border-bottom: 2px solid var(--ink);
    border-radius: 0;
    background: none;
    color: inherit;
    font: inherit;
  }
  .frame input:focus-visible {
    outline: none;
    border-bottom-width: 3px;
    margin-bottom: -1px;
  }
  [role='alert'] {
    color: var(--pencil);
  }
</style>
