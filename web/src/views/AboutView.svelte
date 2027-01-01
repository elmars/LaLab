<script lang="ts">
  import { ApiError, type Api, type FailureKind } from '../lib/api'
  import { texts } from '../lib/texts'
  import type { Known, Me } from '../lib/types'
  import AboutForm from '../parts/AboutForm.svelte'
  import Failure from '../parts/Failure.svelte'

  let { known, me, api, onback }: { known: Known[]; me: Me; api: Api; onback: () => void } = $props()

  // svelte-ignore state_referenced_locally
  let list = $state.raw(known)
  let editing = $state<string | null>(null)
  let busy = $state(false)
  let refused = $state(false)
  let failure = $state<{ kind: FailureKind; retry: () => void } | null>(null)

  async function change(action: () => Promise<unknown>) {
    busy = true
    refused = false
    failure = null
    try {
      await action()
      list = await api.about()
      editing = null
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      if (error.kind === 'refused') refused = true
      else failure = { kind: error.kind, retry: () => change(action) }
    } finally {
      busy = false
    }
  }
</script>

<button class="quiet" type="button" onclick={onback}>{texts.back}</button>
<h1>{texts.aboutYou}</h1>
<p>{list.length ? texts.aboutYouHint : texts.nothingKnown}</p>
{#if failure}<Failure kind={failure.kind} onretry={failure.retry} />{/if}
<ul>
  {#each list as entry (entry.key)}
    <li>
      <h2>{entry.label}</h2>
      {#if editing === entry.key}
        <AboutForm
          question={entry}
          value={entry.value}
          pronoun={entry.pronoun}
          lang={me.locale}
          {busy}
          {refused}
          onsave={(value, pronoun) => void change(() => api.tell(entry.key, { value, pronoun }))}
        />
        <button class="quiet" type="button" disabled={busy} onclick={() => (editing = null)}>{texts.cancel}</button>
      {:else}
        <p class="writing" lang={me.locale}>{entry.sentence}</p>
        <div>
          <button
            class="quiet"
            type="button"
            disabled={busy}
            aria-label={`${texts.change}: ${entry.label}`}
            onclick={() => ((editing = entry.key), (refused = false))}>{texts.change}</button
          >
          <button
            class="quiet"
            type="button"
            disabled={busy}
            aria-label={`${texts.forget}: ${entry.label}`}
            onclick={() => void change(() => api.forget(entry.key))}>{texts.forget}</button
          >
        </div>
      {/if}
    </li>
  {/each}
</ul>

<style>
  h1 {
    font-size: 2.25rem;
    line-height: 1.2;
  }
  h1 + p {
    color: var(--faded);
  }
  h2 {
    color: var(--faded);
    font-size: 1rem;
    font-weight: 400;
  }
  ul {
    padding: 0;
    list-style: none;
  }
  li {
    display: grid;
    gap: 0.25rem;
    padding: 1rem 0 0.5rem;
    border-top: 1px solid var(--rule);
  }
  li p {
    font-size: 1.3125rem;
  }
  li div {
    display: flex;
    gap: 1.5rem;
  }
</style>
