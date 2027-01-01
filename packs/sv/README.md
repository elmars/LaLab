# Swedish for German speakers

Lessons 1 to 4: 101 words, 200 sentences and 8 grammar patterns with 128 exercises.

## Where the content comes from

Words, sentences, rules and exercises were written for LaLab by an AI (Claude). Nothing was copied from a
textbook or a word list. **No native speaker has read them.** The app marks these sentences, and every
exercise has a button to report a mistake.

`checked_by: dictionary-and-parser` means that the sentence passed these checks, none of which rely on the
AI that wrote it:

| Check | Against |
| --- | --- |
| Spelling of every word | Hunspell dictionary for Swedish |
| Word forms and genders | [UniMorph](https://github.com/unimorph/swe), the Universal Dependencies treebanks [Talbanken](https://github.com/UniversalDependencies/UD_Swedish-Talbanken) and [LinES](https://github.com/UniversalDependencies/UD_Swedish-LinES), [Grammatical Framework](https://github.com/GrammaticalFramework/gf-rgl) |
| Article and noun agree, plural after numbers, place of the verb | spaCy, model `sv_core_news_lg`, plus rules |
| Both languages say the same | The word lists here, compared word by word with spaCy's German model |
| Translations of single words | [GF WordNet](https://github.com/GrammaticalFramework/gf-wordnet), which covers 70 of 101. The others are function words and very common verbs |

`sounds.yaml` says which letters make which sound, so that the app can point at the right letters. The number of
sounds of every word was compared with the pronunciation dictionary
[Braxen](https://github.com/sprakbankental/braxen). The tips for German speakers follow from comparing both sound
systems. Like the rest, no native speaker has read them.

These sources were only used for checking and are not part of this repository. The checks find wrong forms and
wrong word order. They do not find a sentence that is correct but that nobody would say.

## Rules for new content

`uv run python -m lalab.pack ../packs/sv` (in `server/`) has to pass. Among other things it makes sure that a
sentence only uses words taught so far. Teaching order is the order in `words.yaml`.
