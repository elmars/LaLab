<script lang="ts">
  import { clock } from '../lib/stopwatch'
  import { texts } from '../lib/texts'
  import type { Progress, Skill } from '../lib/types'

  let { progress, onabout, onback }: { progress: Progress; onabout: () => void; onback: () => void } = $props()

  const order: Skill[] = ['hear', 'read', 'write', 'say']
  // A long list of what is still to come would only discourage.
  const near = $derived(
    progress.grammar.filter((p) => p.status !== 'open' || p.lesson <= progress.lesson.number + 1),
  )
  const skills = $derived(order.map((name) => ({ name, ...progress.words[name] })))
</script>

<button class="quiet" type="button" onclick={onback}>{texts.back}</button>
<h1>{texts.progress}</h1>

<section>
  <h2>{texts.today}</h2>
  <dl class="today">
    <div>
      <dd>{progress.today.new_words}</dd>
      <dt>{texts.newWords}</dt>
    </div>
    <div>
      <dd>{texts.solvedOf(progress.today.solved, progress.today.answers)}</dd>
      <dt>{texts.solved}</dt>
    </div>
    <div>
      <dd>{clock(progress.today.seconds)}</dd>
      <dt>{texts.time}</dt>
    </div>
  </dl>
  {#if progress.days}<p>{texts.days(progress.days)}</p>{/if}
</section>

<section>
  <h2>{texts.lesson(progress.lesson.number)}</h2>
  <progress max={progress.lesson.size} value={progress.lesson.met} aria-label={texts.wordsHeading}></progress>
  {#if progress.level}<p>{texts.level(progress.level.name, progress.level.lesson, progress.level.of)}</p>{/if}
  <p>{texts.lessonWords(progress.lesson.met, progress.lesson.size)}</p>
</section>

<section>
  <h2>{texts.wordsHeading}</h2>
  <dl>
    {#each skills as { name, met, secure } (name)}
      <div>
        <dt>{texts.skills[name]}</dt>
        <dd>{met ? texts.practised(met) : texts.notMet}</dd>
        {#if secure}<dd class="detail mastered">{texts.secure(secure)}</dd>{/if}
      </div>
    {/each}
  </dl>
  <p>{texts.wordsExplained}</p>
</section>

<section>
  <h2>{texts.grammarHeading}</h2>
  <dl>
    {#each near as pattern (pattern.id)}
      <div class={{ open: pattern.status === 'open' }}>
        <dt>{pattern.title}</dt>
        <dd class={{ mastered: pattern.status === 'mastered' }}>{texts.status[pattern.status]}</dd>
        <dd class="detail">
          {pattern.of ? texts.lastAnswers(pattern.right, pattern.of) : texts.lesson(pattern.lesson)}
        </dd>
      </div>
    {/each}
  </dl>
  {#if near.length < progress.grammar.length}
    <p>{texts.laterRules}</p>
  {/if}
</section>

<button class="quiet" type="button" onclick={onabout}>{texts.aboutYou}</button>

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
  .today {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 0.75rem;
  }
  .today > div {
    display: flex;
    flex-direction: column;
    padding: 0.5rem 0;
    border-bottom: 2px solid var(--ink);
  }
  .today dd {
    font-size: 1.375rem;
    font-weight: 700;
    font-variant-numeric: tabular-nums;
    line-height: 1.3;
  }
  .today dt {
    color: var(--faded);
    font-size: 0.9375rem;
    font-weight: 400;
    line-height: 1.3;
  }
  progress {
    width: 100%;
    height: 0.75rem;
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
  dl:not(.today) > div {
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
