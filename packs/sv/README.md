# Swedish for German speakers

28 lessons: 708 words, 1380 sentences and 56 grammar patterns with 896 exercises. Lessons 1 to 20 are level A1,
lessons 21 to 28 the first third of A2.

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
| Translations of single words | [GF WordNet](https://github.com/GrammaticalFramework/gf-wordnet), which covers 555 of 708. The others are function words and very common verbs |

`sounds.yaml` says which letters make which sound, so that the app can point at the right letters. The number of
sounds of the words in lessons 1 to 4 was compared with the pronunciation dictionary
[Braxen](https://github.com/sprakbankental/braxen), and from lesson 5 on the entries were derived from it
(Copyright 2025 Swedish Agency for Accessible Media and Språkbanken Tal, Apache License 2.0). The tips for German speakers follow from comparing both sound
systems. Like the rest, no native speaker has read them.

The inflected forms in `words.yaml` were looked up in UniMorph. Apart from that, these sources were only used
for checking, and none of them is part of this repository. The checks find wrong forms and
wrong word order. They do not find a sentence that is correct but that nobody would say.

## Order of the lessons

The lessons follow level A1 of the Common European Framework: introducing oneself, shopping, family, languages and
work, the time, daily routine, food, ordering, home, weather, clothes, finding the way, free time, health, telling
about yesterday and a journey, comparing, plans and dates. A2 begins with work, travelling, the home, neighbours,
mornings and evenings, messages, reasons and childhood. `about.yaml` asks for a few names and places on the way,
so that the sentences are about the learner.

## Rules for new content

`uv run python -m lalab.pack ../packs/sv` (in `server/`) has to pass. Among other things it makes sure that a
sentence only uses words taught so far. Teaching order is the order in `words.yaml`.
