<script lang="ts">
  import { texts } from '../lib/texts'

  let {
    value = $bindable(),
    tiles,
    lang,
    disabled,
  }: { value: string; tiles: string[]; lang: string; disabled: boolean } = $props()

  // Positions instead of words, because a word can occur twice.
  let placed = $state<number[]>([])

  function set(next: number[]) {
    placed = next
    value = next.map((position) => tiles[position]).join(' ')
  }
</script>

<div class="line" role="group" aria-label={texts.yourSentence}>
  {#each placed as position (position)}
    <button
      class="writing"
      type="button"
      {lang}
      {disabled}
      onclick={() => set(placed.filter((p) => p !== position))}>{tiles[position]}</button
    >
  {/each}
</div>
<div class="stock" role="group" aria-label={texts.availableWords}>
  {#each tiles as tile, position (position)}
    <button
      class={['writing', { used: placed.includes(position) }]}
      type="button"
      {lang}
      disabled={disabled || placed.includes(position)}
      onclick={() => set([...placed, position])}>{tile}</button
    >
  {/each}
</div>

<style>
  div {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
  }
  .line {
    min-height: 3.75rem;
    padding-bottom: 0.4rem;
    border-bottom: 2px solid var(--ink);
  }
  button {
    min-height: 2.875rem;
    padding: 0.25rem 0.8rem;
    border: 0;
    border-radius: 0.375rem;
    background: var(--sheet);
    box-shadow: 0 1px 0 var(--rule);
    font-size: 1.3125rem;
  }
  .line button {
    padding: 0.25rem 0.3rem;
    background: none;
    box-shadow: none;
    color: inherit;
  }
  .used {
    visibility: hidden;
  }
</style>
