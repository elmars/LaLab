<script lang="ts">
  import { texts } from '../lib/texts'
  import type { Me } from '../lib/types'

  let {
    me,
    busy,
    learned,
    onstart,
    onpractise,
    ontogether,
    onprogress,
  }: {
    me: Me
    busy: boolean
    learned: number
    onstart: (minutes: number, extra?: boolean) => void
    onpractise: () => void
    ontogether: () => void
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
    <button class="first" type="button" disabled={busy} onclick={() => onstart(20, true)}>
      <strong>{texts.more}</strong>
      <span>{texts.moreHint}</span>
    </button>
  {:else}
    <button class="first" type="button" disabled={busy} onclick={() => onstart(20)}>
      <strong>{texts.learn}</strong>
      <span>{texts.learnHint}</span>
    </button>
    <button type="button" disabled={busy} onclick={() => onstart(7)}>
      <strong>{texts.review}</strong>
      <span>{texts.reviewHint}</span>
    </button>
  {/if}
  <button type="button" disabled={busy} onclick={ontogether}>
    <strong>{texts.together}</strong>
    <span>{texts.togetherHint(me.together.waiting)}</span>
  </button>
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
</style>
