<script lang="ts">
  import { texts } from '../lib/texts'
  import type { WordCard } from '../lib/types'
  import Listen from './Listen.svelte'

  let {
    word,
    locale,
    soundUrl,
    auto = true,
  }: { word: WordCard; locale: string; soundUrl: (path: string) => string; auto?: boolean } = $props()
</script>

<p class="kind">{texts.newWord}</p>
<div class="word">
  <h1 class="writing" lang={locale}><span>{word.text}</span></h1>
  <p>{word.meanings.join(', ')}</p>
</div>
{#if word.audio}
  <Listen url={soundUrl(word.audio.path)} synthetic={word.audio.synthetic} {auto} />
{/if}
{#if word.example}
  <div class="example">
    <p class="writing" lang={locale}>{word.example.text}</p>
    <p class="translation">{word.example.translation}</p>
    {#if word.example.ai}<p class="origin">{texts.writtenByAi}</p>{/if}
  </div>
{/if}

<style>
  .kind,
  .translation {
    color: var(--faded);
  }
  .word {
    display: grid;
    gap: 0.75rem;
  }
  .word p {
    font-size: 1.25rem;
  }
  h1 {
    font-size: clamp(2.25rem, 12vw, 3.25rem);
    line-height: 1.25;
    font-weight: 400;
    overflow-wrap: anywhere;
  }
  /* A highlighter marks what is new. */
  h1 span {
    background: linear-gradient(transparent 58%, var(--marker) 58%, var(--marker) 92%, transparent 92%);
    box-decoration-break: clone;
    -webkit-box-decoration-break: clone;
    padding: 0 0.15em;
    margin-left: -0.15em;
  }
  .example {
    font-size: 1.1875rem;
  }
  .origin {
    margin-top: 0.5rem;
    color: var(--faded);
    font-size: 0.875rem;
  }
</style>
