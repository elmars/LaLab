<script lang="ts">
  import type { Api } from '../lib/api'
  import { texts } from '../lib/texts'
  import type { Me, Practice } from '../lib/types'
  import Clock from '../parts/Clock.svelte'
  import Listen from '../parts/Listen.svelte'
  import Speak from '../parts/Speak.svelte'

  let {
    practice,
    me,
    api,
    learned,
    onback,
  }: { practice: Practice; me: Me; api: Api; learned: number; onback: () => void } = $props()

  let kind = $state<'words' | 'sentences'>('words')
  let position = $state(0)

  const items = $derived(practice[kind])
  const item = $derived(items[position % Math.max(1, items.length)])

  function choose(wanted: typeof kind) {
    kind = wanted
    position = 0
  }
</script>

<header>
  <button class="quiet" type="button" onclick={onback}>{texts.back}</button>
  <Clock seconds={learned} />
</header>
<div class="kinds" role="group" aria-label={texts.practise}>
  {#each ['words', 'sentences'] as const as name (name)}
    <button type="button" aria-pressed={kind === name} onclick={() => choose(name)}>{texts[name]}</button>
  {/each}
</div>

{#if item}
  {#key `${item.kind}:${item.id}`}
    <div class="item">
      <p class="count">{texts.position((position % items.length) + 1, items.length)}</p>
      <h1 class={['writing', { long: kind === 'sentences' }]} lang={me.locale}>{item.text}</h1>
      <p class="meaning">{item.meaning}</p>
    </div>
    <div class="voices">
      <Listen url={api.soundUrl(item.audio)} />
      <Listen url={api.soundUrl(item.audio, true)} label={texts.listenSlowly} />
    </div>
    <Speak
      submit={(recording) => api.tryOut(item, recording)}
      model={api.soundUrl(item.audio)}
      lang={me.locale}
      seconds={kind === 'words' ? 6 : 12}
      {api}
    />
    <button class="next" type="button" onclick={() => position++}>{texts.nextItem}</button>
  {/key}
{:else}
  <p>{texts.noPractice}</p>
{/if}

<style>
  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  .kinds {
    display: grid;
    grid-template-columns: 1fr 1fr;
    border: 2px solid var(--ink);
    border-radius: 0.5rem;
    overflow: hidden;
  }
  .kinds button {
    min-height: 2.75rem;
    border: 0;
    background: none;
    font-weight: 600;
  }
  .kinds button[aria-pressed='true'] {
    background: var(--ink);
    color: var(--paper);
  }
  .kinds button:focus-visible {
    outline-offset: -5px;
  }
  .item {
    display: grid;
    gap: 0.25rem;
  }
  .count,
  .meaning {
    color: var(--faded);
  }
  h1 {
    font-size: clamp(2.25rem, 12vw, 3rem);
    font-weight: 400;
    line-height: 1.3;
    overflow-wrap: anywhere;
  }
  h1.long {
    font-size: 1.75rem;
    line-height: 1.4;
  }
  .meaning {
    font-size: 1.1875rem;
  }
  .voices {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
  }
  .next {
    min-height: 3.25rem;
    border: 2px solid var(--ink);
    border-radius: 0.5rem;
    background: none;
    font-weight: 650;
  }
</style>
