<script lang="ts">
  import { play } from '../lib/player'
  import { texts } from '../lib/texts'

  let { url, auto = false, synthetic = false }: { url: string; auto?: boolean; synthetic?: boolean } =
    $props()

  $effect(() => {
    if (auto) void play(url)
  })
</script>

<div>
  <button type="button" onclick={() => play(url)}>
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4.5v15l13-7.5z" /></svg>
    {texts.listen}
  </button>
  {#if synthetic}<small>{texts.syntheticVoice}</small>{/if}
</div>

<style>
  div {
    display: flex;
    align-items: center;
    gap: 1rem;
  }
  button {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    min-height: 3rem;
    padding: 0.5rem 1.1rem 0.5rem 0.9rem;
    border: 2px solid var(--ink);
    border-radius: 2rem;
    background: none;
    font-weight: 600;
  }
  svg {
    width: 1.3rem;
    fill: currentColor;
  }
  small {
    color: var(--faded);
  }
</style>
