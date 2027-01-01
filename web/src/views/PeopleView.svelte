<script lang="ts">
  import type { Api } from '../lib/api'
  import { texts } from '../lib/texts'
  import type { People } from '../lib/types'

  let {
    people,
    api,
    busy,
    onchange,
    onaccept,
    onopen,
    onback,
  }: {
    people: People
    api: Api
    busy: boolean
    /** Does something that returns everybody as it is afterwards. */
    onchange: (action: () => Promise<People>) => void
    onaccept: (name: string) => void
    onopen: (pairId: string) => void
    onback: () => void
  } = $props()

  // An invitation is the one thing to answer first. Otherwise, somebody who waits for me.
  const first = $derived(
    people.invitations.length ? null : (people.connected.find((c) => c.waiting) ?? people.connected[0]),
  )
</script>

<button class="quiet" type="button" onclick={onback}>{texts.back}</button>
<h1>{texts.together}</h1>

{#each people.invitations as name, n (name)}
  <section>
    <p class="from">{texts.invitationFrom(name)}</p>
    <p class="means">{texts.invitationMeans}</p>
    <button class={n ? 'outlined' : 'primary'} type="button" disabled={busy} onclick={() => onaccept(name)}
      >{texts.accept}</button
    >
    <button class="quiet" type="button" disabled={busy} onclick={() => onchange(() => api.decline(name))}
      >{texts.decline}</button
    >
  </section>
{/each}

{#if people.connected.length}
  <div class="ways">
    {#each people.connected as person (person.id)}
      <button
        class={{ first: person === first }}
        type="button"
        disabled={busy}
        onclick={() => onopen(person.id)}
      >
        <strong>{person.name}</strong>
        <span>{person.waiting ? texts.waitingHere[person.waiting] : texts.nothingWaits}</span>
      </button>
    {/each}
  </div>
{:else if !people.invitations.length}
  <p>{texts.togetherExplained}</p>
{/if}

{#each people.invited as name (name)}
  <section>
    <p>{texts.invited(name)}</p>
    <button class="quiet" type="button" disabled={busy} onclick={() => onchange(() => api.decline(name))}
      >{texts.withdraw}</button
    >
  </section>
{/each}

{#if people.people.length}
  <section>
    <h2>{texts.inviteHeading}</h2>
    {#each people.people as name (name)}
      <button class="outlined" type="button" disabled={busy} onclick={() => onchange(() => api.invite(name))}
        >{texts.invite(name)}</button
      >
    {/each}
  </section>
{:else if !people.invitations.length && !people.connected.length && !people.invited.length}
  <p class="means">{texts.nobodyThere}</p>
{/if}

<style>
  h1 {
    font-size: 2.25rem;
    line-height: 1.2;
  }
  section {
    display: grid;
    gap: 0.75rem;
    overflow-wrap: anywhere;
  }
  h2 {
    font-size: 1.25rem;
  }
  .from {
    font-size: 1.25rem;
    font-weight: 700;
    line-height: 1.35;
  }
  .means {
    color: var(--faded);
  }
</style>
