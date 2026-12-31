<script lang="ts">
  import { texts } from '../lib/texts'
  import type { Progress, Skill } from '../lib/types'

  let { progress, onback }: { progress: Progress; onback: () => void } = $props()

  const order: Skill[] = ['hear', 'read', 'write', 'say']
  const skills = $derived(order.map((name) => ({ name, ...progress.words[name] })))
</script>

<button class="quiet" type="button" onclick={onback}>{texts.back}</button>
<h1>{texts.progress}</h1>

<section>
  <h2>{texts.wordsHeading}</h2>
  <dl>
    {#each skills as { name, met, secure } (name)}
      <div>
        <dt>{texts.skills[name]}</dt>
        <dd>{met ? texts.secureOf(secure, met) : texts.notMet}</dd>
      </div>
    {/each}
  </dl>
  <p>{texts.wordsExplained}</p>
</section>

<section>
  <h2>{texts.grammarHeading}</h2>
  <dl>
    {#each progress.grammar as pattern (pattern.id)}
      <div class={{ open: pattern.status === 'open' }}>
        <dt>{pattern.title}</dt>
        <dd class={{ mastered: pattern.status === 'mastered' }}>{texts.status[pattern.status]}</dd>
        <dd class="detail">
          {pattern.of ? texts.lastAnswers(pattern.right, pattern.of) : texts.lesson(pattern.lesson)}
        </dd>
      </div>
    {/each}
  </dl>
</section>

<style>
  h1 {
    font-size: 2.25rem;
    line-height: 1.2;
  }
  section {
    display: grid;
    gap: 0.5rem;
  }
  h2 {
    font-size: 1.25rem;
  }
  section > p,
  .detail,
  .open dd {
    color: var(--faded);
  }
  dl > div {
    display: grid;
    grid-template-columns: 1fr auto;
    column-gap: 1rem;
    padding: 0.75rem 0;
    border-bottom: 1px solid var(--rule);
  }
  dt {
    font-weight: 600;
  }
  .open dt {
    font-weight: 400;
  }
  .detail {
    grid-column: 1;
  }
  .mastered {
    color: var(--moss);
    font-weight: 700;
  }
</style>
