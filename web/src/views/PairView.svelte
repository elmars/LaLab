<script lang="ts">
  import { texts } from '../lib/texts'
  import { outcomeOf } from '../lib/together'
  import type { Api } from '../lib/api'
  import type { DuelKind, PairPage } from '../lib/types'
  import DuelWays from '../parts/DuelWays.svelte'
  import Scores from '../parts/Scores.svelte'
  import StakeBox from '../parts/StakeBox.svelte'
  import WeekGoal from '../parts/WeekGoal.svelte'

  let {
    page,
    api,
    quiet,
    busy,
    onchange,
    onplay,
    onchallenge,
    onend,
    onothers,
    onback,
  }: {
    page: PairPage
    api: Api
    quiet: boolean
    busy: boolean
    /** Does something that returns the page as it is afterwards. */
    onchange: (action: () => Promise<PairPage>) => void
    onplay: (duelId: string) => void
    onchallenge: (kind: DuelKind) => void
    onend: () => void
    /** Not given where going back leads to the others anyway. */
    onothers?: () => void
    onback: () => void
  } = $props()

  let ending = $state(false)
  const { partner, week, last_week: last } = $derived(page)
</script>

<button class="quiet" type="button" onclick={onback}>{texts.back}</button>

<h1>{texts.togetherWith(partner)}</h1>

<WeekGoal goal={page.goal} {partner} />

<section>
  <h2>{texts.duels}</h2>
  <DuelWays {page} {quiet} {busy} {onplay} {onchallenge} />
</section>

<section>
  <h2>{texts.thisWeek}</h2>
  <p class="label">{texts.duelsWon}</p>
  <Scores score={week} {partner} />
  <h3>{texts.stake}</h3>
  {#key week.stake?.proposal}
    <StakeBox
      stake={week.stake}
      {partner}
      {busy}
      onpropose={(text) => onchange(() => api.proposeStake(page.id, text))}
      onagree={(proposal) => onchange(() => api.agreeToStake(page.id, proposal))}
    />
  {/key}
</section>

{#if last}
  <section data-testid="last-week">
    <h2>{texts.lastWeek}</h2>
    <p class="label">{texts.duelsWon}</p>
    <Scores score={last} {partner} />
    {#if last.stake}
      <h3>{texts.stake}</h3>
      <p class="what">{last.stake}</p>
      <p>{last.owes ? texts.owes(last.owes === 'me' ? null : partner) : texts.owesNobody}</p>
    {/if}
  </section>
{/if}

{#if page.finished.length}
  <section data-testid="finished">
    <h2>{texts.lastDuels}</h2>
    <ul>
      {#each page.finished as duel (duel.id)}
        <li>
          <span>
            {texts.duelKinds[duel.kind]}
            {#if duel.word}<span class="writing">„{duel.word}“</span>{/if}
          </span>
          {#if duel.result}<span class="points">{duel.result.mine} : {duel.result.theirs}</span>{/if}
          <span class="outcome">{outcomeOf(duel, partner)}</span>
        </li>
      {/each}
    </ul>
  </section>
{/if}

{#if onothers}
  <button class="quiet" type="button" onclick={onothers}>{texts.others}</button>
{/if}
{#if ending}
  <div class="ending">
    <p>{texts.endConfirm}</p>
    <button
      class="outlined"
      type="button"
      disabled={busy}
      onclick={() => {
        ending = false
        onend()
      }}>{texts.endYes}</button
    >
    <button class="quiet" type="button" onclick={() => (ending = false)}>{texts.endNo}</button>
  </div>
{:else}
  <button class="quiet" type="button" onclick={() => (ending = true)}>{texts.endTogether}</button>
{/if}

<style>
  h1 {
    font-size: 2.25rem;
    line-height: 1.2;
    overflow-wrap: anywhere;
  }
  section,
  .ending {
    display: grid;
    gap: 0.5rem;
    /* Names can be long, and everything in here mentions one. */
    overflow-wrap: anywhere;
  }
  h2 {
    font-size: 1.25rem;
  }
  h3 {
    margin: 0.5rem 0 0;
    color: var(--faded);
    font-size: 1.0625rem;
    font-weight: 400;
  }
  .label,
  .outcome {
    color: var(--faded);
  }
  .what {
    font-size: 1.25rem;
    font-weight: 700;
    line-height: 1.35;
  }
  ul {
    padding: 0;
    list-style: none;
  }
  li {
    display: grid;
    grid-template-columns: 1fr auto;
    column-gap: 1rem;
    padding: 0.75rem 0;
    border-bottom: 1px solid var(--rule);
  }
  .points {
    font-weight: 700;
    font-variant-numeric: tabular-nums;
  }
  .outcome {
    grid-column: 1;
  }
</style>
