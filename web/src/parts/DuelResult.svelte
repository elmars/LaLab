<script lang="ts">
  import { texts } from '../lib/texts'
  import { outcomeOf } from '../lib/together'
  import type { Arena, DuelKind } from '../lib/types'
  import Scores from './Scores.svelte'

  let {
    duel,
    busy,
    onchallenge,
    onleave,
  }: {
    duel: Arena
    busy: boolean
    onchallenge: (kind: DuelKind) => void
    onleave: () => void
  } = $props()

  const focus = (node: HTMLButtonElement) => node.focus({ preventScroll: true })
</script>

<div class="head" role="status">
  <p class="kind">
    {texts.duelKinds[duel.kind]}
    {#if duel.word}<span class="writing">„{duel.word}“</span>{/if}
  </p>
  {#if duel.status === 'open'}
    <h1>{texts.played}</h1>
    <p>{texts.duelScore[duel.kind](duel.score ?? 0, duel.size)}</p>
    <p>{texts.waitingFor(duel.partner)}</p>
  {:else}
    <h1>{outcomeOf(duel, duel.partner)}</h1>
    {#if duel.result}
      <Scores score={duel.result} partner={duel.partner} />
      {#if duel.kind === 'voice' && !duel.result.winner && duel.result.mine !== duel.result.theirs}
        <p>{texts.voiceDraw}</p>
      {/if}
    {:else}
      <p>{texts.expiredExplained}</p>
    {/if}
  {/if}
</div>

{#if duel.status === 'open'}
  <button class="primary" type="button" {@attach focus} onclick={onleave}>{texts.toTogether}</button>
{:else}
  <button class="primary" type="button" disabled={busy} {@attach focus} onclick={() => onchallenge(duel.kind)}
    >{texts.anotherDuel}</button
  >
  <button class="quiet" type="button" onclick={onleave}>{texts.toTogether}</button>
{/if}

<style>
  .head {
    display: grid;
    gap: 0.75rem;
    margin-top: 2rem;
    overflow-wrap: anywhere;
  }
  .kind {
    color: var(--faded);
  }
  h1 {
    font-size: 2.25rem;
    line-height: 1.2;
  }
</style>
