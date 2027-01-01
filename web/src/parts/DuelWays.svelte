<script lang="ts">
  import { texts } from '../lib/texts'
  import { nextUp } from '../lib/together'
  import type { Duel, DuelKind, PairPage } from '../lib/types'

  let {
    page,
    quiet,
    busy,
    onplay,
    onchallenge,
  }: {
    page: PairPage
    quiet: boolean
    busy: boolean
    onplay: (duelId: string) => void
    onchallenge: (kind: DuelKind) => void
  } = $props()

  const first = $derived(nextUp(page, quiet))

  function invitation(duel: Duel) {
    if (duel.played) return texts.goOn(duel.played, duel.size)
    if (duel.challenger === 'partner') return texts.challenged(page.partner)
    return duel.partner_done ? texts.partnerPlayed(page.partner) : texts.yourTurn
  }
</script>

<div class="ways">
  {#each ['words', 'voice'] as const as kind (kind)}
    {const offer = $derived(page.duels[kind])}
    {const duel = $derived(offer?.open)}
    {#if duel && !duel.done}
      <button
        class={{ first: kind === first }}
        type="button"
        disabled={busy}
        onclick={() => onplay(duel.id)}
      >
        <strong>{texts.duelKinds[kind]}</strong>
        <span>{invitation(duel)}</span>
        {#if quiet && duel.aloud}<small>{texts.needsSound}</small>{/if}
        <small>{texts.openUntil(duel.expires_at)}</small>
      </button>
    {:else if duel}
      <div class="waits">
        <strong>{texts.duelKinds[kind]}</strong>
        <p>{texts.duelScore[kind](duel.score ?? 0, duel.size)}</p>
        <p>{texts.waitingFor(page.partner)}</p>
        <small>{texts.openUntil(duel.expires_at)}</small>
      </div>
    {:else if offer?.missing_words}
      <div class="waits">
        <strong>{texts.duelKinds[kind]}</strong>
        <p>{texts.duelMissing(offer.missing_words)}</p>
      </div>
    {:else if offer}
      <button class={{ first: kind === first }} type="button" disabled={busy} onclick={() => onchallenge(kind)}>
        <strong>{texts.duelKinds[kind]}</strong>
        <span>{texts.duelStart[kind]}</span>
        {#if quiet && kind === 'voice'}<small>{texts.needsSound}</small>{/if}
      </button>
    {/if}
  {/each}
</div>

<style>
  .waits {
    display: grid;
    gap: 0.1rem;
    padding: 1rem 1.25rem;
    border: 2px solid var(--rule);
    border-radius: 0.5rem;
    overflow-wrap: anywhere;
  }
  .waits p,
  .waits small {
    color: var(--faded);
  }
  small {
    font-size: 0.9375rem;
  }
</style>
