<script lang="ts">
  import { unbroken } from '../lib/feedback'
  import { texts } from '../lib/texts'
  import type { RuleCard } from '../lib/types'

  let { rule, locale }: { rule: RuleCard; locale: string } = $props()
</script>

<div class="head">
  <p class="quiet-text">{texts.newRule}</p>
  <h1><span>{rule.title}</span></h1>
</div>
<p class="rule">{unbroken(rule.rule)}</p>
<ul>
  {#each rule.examples as example (example.text)}
    <li>
      <p class="writing" lang={locale}>{example.text}</p>
      <p class="quiet-text">{example.translation}</p>
    </li>
  {/each}
</ul>
{#if rule.contrast}<p>{unbroken(rule.contrast)}</p>{/if}

<style>
  .head {
    display: grid;
    gap: 0.5rem;
  }
  h1 {
    font-size: 1.875rem;
    line-height: 1.3;
    font-weight: 700;
  }
  h1 span {
    background: linear-gradient(transparent 60%, var(--marker) 60%, var(--marker) 94%, transparent 94%);
    box-decoration-break: clone;
    -webkit-box-decoration-break: clone;
  }
  .rule {
    font-size: 1.25rem;
    line-height: 1.45;
    white-space: pre-line;
  }
  .quiet-text {
    color: var(--faded);
  }
  ul {
    display: grid;
    gap: 1rem;
    padding: 0;
    list-style: none;
  }
  li .writing {
    font-size: 1.375rem;
    line-height: 1.4;
  }
</style>
