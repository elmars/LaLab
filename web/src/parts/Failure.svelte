<script lang="ts">
  import type { FailureKind } from '../lib/api'
  import { texts } from '../lib/texts'

  let { kind, onretry }: { kind: FailureKind; onretry: () => void } = $props()

  const signedOut = $derived(kind === 'signed-out')
</script>

<div role="alert">
  <p>{texts.failure[kind]}</p>
  <!-- Loading the page again takes the person through the login of the proxy. -->
  <button class="primary" type="button" onclick={() => (signedOut ? location.reload() : onretry())}>
    {signedOut ? texts.signIn : texts.retry}
  </button>
</div>

<style>
  div {
    display: grid;
    gap: 1rem;
  }
</style>
