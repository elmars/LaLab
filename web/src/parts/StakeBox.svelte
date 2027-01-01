<script lang="ts">
  import { texts } from '../lib/texts'
  import type { Stake } from '../lib/types'

  let {
    stake,
    partner,
    busy,
    onpropose,
    onagree,
  }: {
    stake: Stake | null
    partner: string
    busy: boolean
    onpropose: (text: string) => void
    onagree: (proposal: string) => void
  } = $props()

  let writing = $state(false)
  let text = $state('')

  const focus = (node: HTMLInputElement) => node.focus({ preventScroll: true })

  function write() {
    text = stake?.by === 'me' ? stake.text : ''
    writing = true
  }
</script>

<div class="stake">
  {#if stake && !writing}
    <p class="what">{stake.text}</p>
    <p class="state">
      {stake.agreed
        ? texts.stakeAgreed
        : stake.by === 'me'
          ? texts.stakeMine(partner)
          : texts.stakeTheirs(partner)}
    </p>
    {#if !stake.agreed}
      {#if stake.by === 'partner'}
        <button class="outlined" type="button" disabled={busy} onclick={() => onagree(stake.proposal)}
          >{texts.agree}</button
        >
      {/if}
      <button class="quiet" type="button" onclick={write}
        >{stake.by === 'me' ? texts.changeStake : texts.otherStake}</button
      >
    {/if}
  {:else}
    <form
      onsubmit={(event) => {
        event.preventDefault()
        if (!text.trim()) return
        writing = false
        onpropose(text)
      }}
    >
      <label for="stake">{texts.stakeQuestion}</label>
      <!-- svelte-ignore a11y_autofocus -->
      <input
        id="stake"
        class="writing"
        type="text"
        maxlength="80"
        autocomplete="off"
        enterkeyhint="send"
        aria-describedby="stake-hint"
        bind:value={text}
        {@attach (node) => {
          if (writing) focus(node)
        }}
      />
      <p class="state" id="stake-hint">{texts.stakeHint}</p>
      <button class="outlined" type="submit" disabled={busy || !text.trim()}>{texts.propose}</button>
      {#if writing}
        <button class="quiet" type="button" onclick={() => (writing = false)}>{texts.cancel}</button>
      {/if}
    </form>
  {/if}
</div>

<style>
  .stake,
  form {
    display: grid;
    gap: 0.5rem;
  }
  .what {
    font-size: 1.25rem;
    font-weight: 700;
    line-height: 1.35;
  }
  .state {
    color: var(--faded);
  }
  label {
    font-weight: 600;
  }
  input {
    width: 100%;
    padding: 0.35rem 0;
    border: 0;
    border-bottom: 2px solid var(--ink);
    border-radius: 0;
    background: none;
    color: inherit;
    font-size: 1.25rem;
    line-height: 1.4;
  }
</style>
