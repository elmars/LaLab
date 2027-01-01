<script lang="ts">
  import { pairsOfScores } from '../lib/together'

  let { score, partner }: { score: { mine: number; theirs: number }; partner: string } = $props()
</script>

<dl>
  {#each pairsOfScores(score, partner) as [name, points], n (n)}
    <div>
      <dd>{points}</dd>
      <dt>{name}</dt>
    </div>
  {/each}
</dl>

<style>
  dl {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 0.75rem;
  }
  div {
    display: flex;
    flex-direction: column;
    min-width: 0;
    padding: 0.5rem 0;
    border-bottom: 2px solid var(--ink);
  }
  dd {
    font-size: 2rem;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    line-height: 1.2;
  }
  dt {
    color: var(--faded);
    overflow-wrap: anywhere;
  }
</style>
