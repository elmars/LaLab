<script lang="ts">
  import type { MarkedWord } from '../lib/types'

  let { words, lang }: { words: MarkedWord[]; lang: string } = $props()
</script>

<p class="writing" {lang} data-testid="marked">
  {#each words as word, n (n)}{#if n}{' '}{/if}<span class="word"
      >{#each word.sounds as sound, i (i)}<span class={sound.mark}>{sound.letters}</span>{/each}</span
    >{/each}
</p>

<style>
  p {
    font-size: clamp(1.75rem, 9vw, 2.5rem);
    line-height: 1.5;
    overflow-wrap: anywhere;
  }
  /* The same pencil that marks mistakes in writing. */
  .weak {
    color: var(--pencil);
    text-decoration: underline wavy var(--pencil) 2px;
    text-underline-offset: 0.25em;
  }
  .good {
    color: var(--moss);
  }
</style>
