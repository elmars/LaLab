<script lang="ts">
  import { clock } from '../lib/stopwatch'
  import { texts } from '../lib/texts'

  let { seconds }: { seconds: number } = $props()
</script>

<span class="clock" title={texts.todayLabel} data-testid="clock">
  <span class="label">{texts.todayLabel}</span>
  {clock(seconds)}
</span>

<style>
  .clock {
    color: var(--faded);
    font-variant-numeric: tabular-nums;
  }
  .label {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
    white-space: nowrap;
  }
</style>
