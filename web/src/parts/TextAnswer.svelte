<script lang="ts">
  import { tick } from 'svelte'
  import { texts } from '../lib/texts'

  let {
    value = $bindable(),
    lang,
    keys,
    disabled,
  }: { value: string; lang: string; keys: string; disabled: boolean } = $props()

  let field: HTMLInputElement

  const focus = (node: HTMLInputElement) => node.focus()

  async function insert(letter: string) {
    const start = field.selectionStart ?? value.length
    const end = field.selectionEnd ?? value.length
    value = value.slice(0, start) + letter + value.slice(end)
    await tick()
    field.focus()
    field.setSelectionRange(start + letter.length, start + letter.length)
  }
</script>

<div class="answer">
  <!-- Any help from the keyboard would give the answer away. -->
  <input
    class="writing"
    type="text"
    aria-label={texts.answerLabel}
    {lang}
    {disabled}
    autocomplete="off"
    autocorrect="off"
    autocapitalize="off"
    spellcheck="false"
    enterkeyhint="send"
    maxlength="500"
    bind:value
    bind:this={field}
    {@attach focus}
  />
  {#if keys}
    <div class="keys">
      {#each keys as letter (letter)}
        <!-- Without preventDefault the field loses its cursor and the keyboard closes. -->
        <button
          class="writing"
          type="button"
          {disabled}
          onpointerdown={(event) => event.preventDefault()}
          onclick={() => insert(letter)}>{letter}</button
        >
      {/each}
    </div>
  {/if}
</div>

<style>
  .answer {
    display: grid;
    gap: 0.75rem;
  }
  input {
    width: 100%;
    padding: 0.35rem 0;
    border: 0;
    border-bottom: 2px solid var(--ink);
    border-radius: 0;
    background: none;
    color: inherit;
    font-size: 1.625rem;
    line-height: 1.4;
  }
  input:focus-visible {
    outline: none;
    border-bottom-width: 3px;
    margin-bottom: -1px;
  }
  .keys {
    display: flex;
    gap: 0.5rem;
  }
  .keys button {
    min-width: 3.25rem;
    min-height: 2.75rem;
    border: 0;
    border-radius: 0.375rem;
    background: var(--sheet);
    box-shadow: 0 1px 0 var(--rule);
    font-size: 1.375rem;
    line-height: 1;
  }
</style>
