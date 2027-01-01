<script lang="ts">
  import type { Api } from '../lib/api'
  import { advance, createRun, current, EXTRA_ROUNDS, share, summary, withSteps } from '../lib/run'
  import { texts } from '../lib/texts'
  import type { Me, Session } from '../lib/types'
  import Intro from '../parts/Intro.svelte'
  import PlayHeader from '../parts/PlayHeader.svelte'
  import Rule from '../parts/Rule.svelte'
  import AboutStep from './AboutStep.svelte'
  import Exercise from './Exercise.svelte'
  import SayExercise from './SayExercise.svelte'

  let {
    session,
    me,
    api,
    learned,
    quiet,
    onleave,
    onmore,
  }: {
    session: Session
    me: Me
    api: Api
    /** Seconds spent learning today. */
    learned: number
    quiet: boolean
    onleave: () => void
    onmore: () => void
  } = $props()

  // svelte-ignore state_referenced_locally
  let run = $state.raw(createRun(session))
  const turn = $derived(current(run))
  const result = $derived(summary(run))
  // Who cannot speak now cannot do so for the next word either.
  let typing = $state(false)

  const focus = (node: HTMLButtonElement) => node.focus({ preventScroll: true })

  $effect(() => {
    void run.position
    window.scrollTo(0, 0)
  })
</script>

{#if turn}
  <PlayHeader share={share(run)} seconds={learned} leave={texts.leave} {onleave} />
  {#key run.position}
    {#if turn.step.type === 'exercise' && turn.step.exercise.type === 'say_word' && !typing}
      <SayExercise
        exercise={turn.step.exercise}
        sessionId={run.sessionId}
        step={turn.index}
        round={turn.round}
        {me}
        {api}
        ontype={() => (typing = true)}
        onfinish={(outcome) => (run = advance(run, outcome))}
      />
    {:else if turn.step.type === 'exercise'}
      <Exercise
        exercise={turn.step.exercise}
        submit={(given) =>
          api.answer({ ...given, sessionId: run.sessionId, step: turn.index, round: turn.round })}
        lastRound={turn.round >= EXTRA_ROUNDS}
        {me}
        {api}
        onfinish={(outcome) => (run = advance(run, outcome))}
      />
    {:else if turn.step.type === 'about'}
      <AboutStep
        question={turn.step.question}
        sessionId={run.sessionId}
        {me}
        {api}
        {quiet}
        onsteps={(steps) => (run = withSteps(run, steps))}
        onfinish={() => (run = advance(run))}
      />
    {:else}
      {#if turn.step.type === 'intro'}
        <Intro word={turn.step.word} locale={me.locale} soundUrl={api.soundUrl} auto={!quiet && !typing} />
      {:else}
        <Rule rule={turn.step.rule} locale={me.locale} />
      {/if}
      <button class="primary" type="button" {@attach focus} onclick={() => (run = advance(run))}
        >{texts.next}</button
      >
    {/if}
  {/key}
{:else}
  <h1>{session.steps.length ? texts.done : texts.nothingDue}</h1>
  <p>{session.steps.length ? texts.doneCount(result.firstTry, result.exercises) : texts.nothingDueHint}</p>
  {#if learned >= 60}<p>{texts.doneTime(learned)}</p>{/if}
  {#if result.missed.length}
    <section>
      <h2>{texts.missed}</h2>
      <ul>
        {#each result.missed as { prompt, solution }, n (n)}
          <li>
            {#if prompt}<span>{prompt}</span>{/if}
            <span class="writing">{solution}</span>
          </li>
        {/each}
      </ul>
    </section>
  {/if}
  <button class="primary" type="button" onclick={onmore}>{texts.more}</button>
  <button class="quiet" type="button" onclick={onleave}>{texts.home}</button>
{/if}

<style>
  h1 {
    margin-top: 2rem;
    font-size: 2.25rem;
    line-height: 1.2;
  }
  h2 {
    font-size: 1.125rem;
  }
  ul {
    padding: 0;
    list-style: none;
  }
  li {
    display: grid;
    padding: 0.75rem 0;
    border-bottom: 1px solid var(--rule);
  }
  li span:not(.writing) {
    color: var(--faded);
  }
  li .writing {
    font-size: 1.1875rem;
  }
</style>
