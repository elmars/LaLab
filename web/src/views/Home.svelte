<script lang="ts">
  import { texts } from '../lib/texts'
  import type { Me } from '../lib/types'

  let {
    me,
    busy,
    learned,
    onstart,
    onpractise,
    onprogress,
  }: {
    me: Me
    busy: boolean
    learned: number
    onstart: (minutes: number, extra?: boolean) => void
    onpractise: () => void
    onprogress: () => void
  } = $props()
</script>

<h1 class="writing">{texts.greeting(me.username)}</h1>
<p class="today" data-testid="today">
  {#if me.done}<strong>{texts.doneToday}</strong>{/if}
  {texts.learnedToday(learned)}
</p>
<div class="ways">
  {#if me.done}
    <button class="learn" type="button" disabled={busy} onclick={() => onstart(20, true)}>
      <strong>{texts.more}</strong>
      <span>{texts.moreHint}</span>
    </button>
  {:else}
    <button class="learn" type="button" disabled={busy} onclick={() => onstart(20)}>
      <strong>{texts.learn}</strong>
      <span>{texts.learnHint}</span>
    </button>
    <button type="button" disabled={busy} onclick={() => onstart(7)}>
      <strong>{texts.review}</strong>
      <span>{texts.reviewHint}</span>
    </button>
  {/if}
  {#if me.speaking}
    <button type="button" disabled={busy} onclick={onpractise}>
      <strong>{texts.practise}</strong>
      <span>{texts.practiseHint}</span>
    </button>
  {/if}
</div>
<button class="quiet" type="button" onclick={onprogress}>{texts.progress}</button>

<style>
  h1 {
    margin-top: 12dvh;
    padding-bottom: 0.4rem;
    border-bottom: 2px solid var(--ink);
    font-size: clamp(2rem, 10vw, 2.75rem);
    font-weight: 400;
    line-height: 1.3;
    overflow-wrap: anywhere;
  }
  .today {
    margin-top: -0.75rem;
    color: var(--faded);
  }
  .today strong {
    display: block;
    color: var(--moss);
    font-size: 1.0625rem;
  }
  .ways {
    display: grid;
    gap: 0.75rem;
  }
  .ways button {
    display: grid;
    gap: 0.1rem;
    padding: 1rem 1.25rem;
    border: 2px solid var(--ink);
    border-radius: 0.5rem;
    background: none;
    text-align: left;
  }
  .ways .learn {
    padding-block: 1.5rem;
    background: var(--ink);
    color: var(--paper);
  }
  strong {
    font-size: 1.25rem;
    font-weight: 700;
  }
  .ways button:disabled {
    opacity: 0.6;
  }
</style>
