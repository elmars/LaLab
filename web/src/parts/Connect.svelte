<script lang="ts">
  import type { Api } from '../lib/api'
  import { texts } from '../lib/texts'
  import type { Alone, Together } from '../lib/types'

  let {
    page,
    api,
    busy,
    onchange,
  }: {
    page: Alone
    api: Api
    busy: boolean
    onchange: (action: () => Promise<Together>) => void
  } = $props()
</script>

{#each page.invitations as name, n (name)}
  <section>
    <p class="from">{texts.invitationFrom(name)}</p>
    <p class="means">{texts.invitationMeans}</p>
    <button
      class={n ? 'outlined' : 'primary'}
      type="button"
      disabled={busy}
      onclick={() => onchange(() => api.accept(name))}>{texts.accept}</button
    >
    <button class="quiet" type="button" disabled={busy} onclick={() => onchange(() => api.decline(name))}
      >{texts.decline}</button
    >
  </section>
{:else}
  <p>{texts.togetherExplained}</p>
{/each}

{#if page.invited}
  {const name = $derived(page.invited)}
  <section>
    <p class="from">{texts.invited(name)}</p>
    <button class="quiet" type="button" disabled={busy} onclick={() => onchange(() => api.decline(name))}
      >{texts.withdraw}</button
    >
  </section>
{:else if page.people.length}
  <section>
    <h2>{texts.inviteHeading}</h2>
    {#each page.people as name (name)}
      <button class="outlined" type="button" disabled={busy} onclick={() => onchange(() => api.invite(name))}
        >{texts.invite(name)}</button
      >
    {/each}
  </section>
{:else if !page.invitations.length}
  <p class="means">{texts.nobodyThere}</p>
{/if}

<style>
  section {
    display: grid;
    gap: 0.75rem;
  }
  h2 {
    font-size: 1.25rem;
  }
  .from {
    font-size: 1.25rem;
    font-weight: 700;
    line-height: 1.35;
    overflow-wrap: anywhere;
  }
  .means {
    color: var(--faded);
  }
</style>
