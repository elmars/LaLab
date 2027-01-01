<script lang="ts">
  import { texts } from '../lib/texts'
  import Clock from './Clock.svelte'

  let {
    share,
    seconds,
    leave,
    onleave,
  }: {
    /** What is done, from 0 to 1. */
    share: number
    /** Learnt today. */
    seconds: number
    /** What the cross does, in words. */
    leave: string
    onleave: () => void
  } = $props()
</script>

<header>
  <progress max="1" value={share} aria-label={texts.progress}></progress>
  <Clock {seconds} />
  <button type="button" aria-label={leave} onclick={onleave}>
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 5l14 14M19 5L5 19" /></svg>
  </button>
</header>

<style>
  header {
    display: flex;
    align-items: center;
    gap: 1rem;
  }
  progress {
    flex: 1;
    height: 0.375rem;
    border: 0;
    border-radius: 1rem;
    appearance: none;
    background: var(--rule);
    overflow: hidden;
  }
  progress::-webkit-progress-bar {
    background: var(--rule);
  }
  progress::-webkit-progress-value {
    background: var(--ink);
  }
  progress::-moz-progress-bar {
    background: var(--ink);
  }
  button {
    display: grid;
    place-items: center;
    width: 2.75rem;
    height: 2.75rem;
    margin-right: -0.6rem;
    border: 0;
    background: none;
  }
  svg {
    width: 1.375rem;
    fill: none;
    stroke: currentColor;
    stroke-width: 2.25;
    stroke-linecap: round;
  }
</style>
