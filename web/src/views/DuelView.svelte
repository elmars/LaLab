<script lang="ts">
  import type { Api, Given } from '../lib/api'
  import { ApiError } from '../lib/api'
  import { texts } from '../lib/texts'
  import type { Arena, DuelKind, Me } from '../lib/types'
  import DuelResult from '../parts/DuelResult.svelte'
  import PlayHeader from '../parts/PlayHeader.svelte'
  import VoiceDuel from '../parts/VoiceDuel.svelte'
  import Exercise from './Exercise.svelte'

  let {
    duel,
    me,
    api,
    learned,
    quiet,
    busy,
    onreload,
    onchallenge,
    onleave,
  }: {
    duel: Arena
    me: Me
    api: Api
    /** Seconds spent learning today. */
    learned: number
    quiet: boolean
    busy: boolean
    /** Asks the server how this duel stands. */
    onreload: () => void
    onchallenge: (kind: DuelKind) => void
    onleave: () => void
  } = $props()

  // The server knows how far somebody is, so closing the page loses nothing.
  // svelte-ignore state_referenced_locally
  let played = $state(duel.played)
  const playing = $derived(duel.status === 'open' && !duel.done)

  /** Expired, ended, or played on another device meanwhile: the server knows what comes next. */
  async function guarded<T>(request: Promise<T>): Promise<T> {
    try {
      return await request
    } catch (error) {
      if (error instanceof ApiError && error.kind === 'refused') onreload()
      throw error
    }
  }

  const answer = (task: number) => (given: Given) => guarded(api.answerDuel(duel.id, task, given))

  function next() {
    played++
    window.scrollTo(0, 0)
    if (played >= duel.size) onreload()
  }
</script>

{#if playing}
  <PlayHeader share={played / duel.size} seconds={learned} leave={texts.duelPause} {onleave} />
  {#if duel.kind === 'voice'}
    <VoiceDuel {duel} {me} {api} {guarded} onplayed={(tries) => (played = tries)} onfinish={onreload} />
  {:else}
    {#key played}
      {const exercise = $derived(duel.tasks[played])}
      {#if exercise}<Exercise {exercise} {me} {api} {quiet} submit={answer(played)} onfinish={next} />{/if}
    {/key}
  {/if}
{:else}
  <DuelResult {duel} {busy} {onchallenge} {onleave} />
{/if}
