<script lang="ts">
  import { texts } from '../lib/texts'
  import type { Connected } from '../lib/types'

  let { goal, partner }: { goal: Connected['goal']; partner: string } = $props()
</script>

<section>
  <h2>{texts.goal}</h2>
  <progress max="1" value={goal.share} aria-label={texts.goal}></progress>
  <p class={{ reached: goal.share >= 1 }}>{texts.goalShare(goal.share)}</p>
  <table>
    <thead>
      <tr>
        <td></td>
        <th scope="col">{texts.you}</th>
        <th scope="col">{partner}</th>
        <th scope="col">{texts.goalBoth}</th>
      </tr>
    </thead>
    <tbody>
      {#each ['days', 'words'] as const as part (part)}
        <tr>
          <th scope="row">{texts.goalParts[part]}</th>
          <td>{goal[part].mine}</td>
          <td>{goal[part].theirs}</td>
          <td class="total">{texts.of(goal[part].total, goal[part].goal)}</td>
        </tr>
      {/each}
    </tbody>
  </table>
  <p class="explained">{texts.goalExplained(goal.days.most, goal.words.most)}</p>
</section>

<style>
  section {
    display: grid;
    gap: 0.5rem;
  }
  h2 {
    font-size: 1.25rem;
  }
  progress {
    width: 100%;
    height: 1rem;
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
    background: var(--moss);
  }
  progress::-moz-progress-bar {
    background: var(--moss);
  }
  .reached {
    color: var(--moss);
    font-weight: 700;
  }
  table {
    width: 100%;
    table-layout: fixed;
    border-collapse: collapse;
  }
  th,
  td {
    padding: 0.5rem 0.25rem;
    border-bottom: 1px solid var(--rule);
    line-height: 1.3;
    text-align: right;
    vertical-align: bottom;
    overflow-wrap: anywhere;
  }
  :is(th, td):first-child {
    width: 36%;
    padding-left: 0;
    text-align: left;
    overflow-wrap: normal;
  }
  :is(th, td):last-child {
    width: 28%;
    padding-right: 0;
  }
  thead th,
  .explained {
    color: var(--faded);
    font-size: 0.9375rem;
    font-weight: 400;
  }
  tbody td {
    font-variant-numeric: tabular-nums;
  }
  .total {
    font-weight: 700;
  }
</style>
