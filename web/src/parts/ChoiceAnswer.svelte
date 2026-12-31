<script lang="ts">
  import { texts } from '../lib/texts'

  let {
    choices,
    chosen,
    solution,
    lang,
    disabled,
    onchoose,
  }: {
    choices: string[]
    chosen: string
    solution: string | null
    lang: string
    disabled: boolean
    onchoose: (choice: string) => void
  } = $props()
</script>

<div role="group" aria-label={texts.answerLabel}>
  {#each choices as choice (choice)}
    <button
      class={[
        'writing',
        {
          right: choice === solution,
          wrong: solution !== null && choice === chosen && choice !== solution,
        },
      ]}
      type="button"
      {lang}
      {disabled}
      onclick={() => onchoose(choice)}>{choice}</button
    >
  {/each}
</div>

<style>
  div {
    display: grid;
  }
  button {
    min-height: 3.5rem;
    padding: 0.5rem 0;
    border: 0;
    border-bottom: 1px solid var(--rule);
    background: none;
    font-size: 1.375rem;
    line-height: 1.4;
    text-align: left;
  }
  .right {
    color: var(--moss);
    font-weight: 700;
    border-bottom: 3px solid var(--moss);
  }
  .wrong {
    color: var(--pencil);
    text-decoration: line-through;
  }
</style>
