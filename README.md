# LaLab

**Language Lab.** A self-hosted trainer for learning a language actively: you produce words, sentences
and sounds instead of tapping on answers. Built for one household, usable alone or together.

The first language pack is **Swedish for German speakers**. Languages live in packs, so nothing about
Swedish is hard-coded.

> **Status:** early development. Lessons 1 to 20 cover level A1, lessons 21 to 28 the first third of A2, for
> reading, writing, grammar, listening and speaking. The Swedish was written by an AI and checked with dictionaries and a parser, not yet by a native speaker.

## What makes it different

| Principle | In practice |
| --- | --- |
| Spaced retrieval | Every word and every grammar pattern has its own schedule ([FSRS](https://github.com/open-spaced-repetition/py-fsrs)) |
| Production first | You type and say things. Multiple choice is for listening and for meeting a new rule |
| Explained, then mixed grammar | A short rule, four focused exercises, then always mixed with older topics |
| About you | Lessons ask for your name or town in Swedish, and from then on the sentences are about you |
| Honest feedback | The app says "not sure" instead of guessing, above all for pronunciation |
| No streaks, no points for time | Progress means what you can recall, not how often you opened the app. Who wants to can challenge somebody else, see below. There are no all-time rankings |

## Learning together

Two people can connect, for example a couple, siblings, or a parent and a child. One invites, the other accepts.
Somebody can be connected with up to ten others, and each connection stands for itself. Everybody plays on their
own phone, when it suits them.

- **Weekly goal:** one bar that no one can fill alone. Half of it is days on which somebody learnt, the other half
  is words that were still there on a later day.
- **Word duel:** the same tasks for both, up to ten, about words that both have got right before. One try each,
  and speed does not count.
- **Pronunciation duel:** the same word for both, three tries, the best one counts. Less than three points apart is a
  draw, because the measurement is not finer than that. Needs the speech service.
- **Weekly stake:** something small that whoever wins fewer duels has to do. Both have to agree to it. Every week
  starts at zero.

The result of a duel appears once both have played. Duels never change when a word comes back.

## How it is built

- `server/` Python, FastAPI and PostgreSQL
- `web/` the page people learn with, Svelte and TypeScript
- `packs/` words, sentences, grammar and sounds of each language, as plain YAML
- `tools/` checks that keep secrets and private data out of this repository

Listening and speaking use an external speech service, Azure Speech. It gets the recording and the expected
text, which can contain names people told LaLab, but never who is learning. Recordings are not stored. Everything else stays on your server. Without a key for that
service, LaLab works all the same, but silently.

## Development

You need [uv](https://docs.astral.sh/uv/), PostgreSQL 16, Node.js 22 and Git.

```sh
git config core.hooksPath .githooks          # check for secrets before each commit
cd server
uv sync
export TEST_DATABASE_URL=postgresql://test:test@127.0.0.1:5432/test
uv run pytest

cd ../web
npm ci --ignore-scripts
npm test                                     # logic
npm run build && npx playwright test         # whole sessions in Safari's engine, as on an iPhone
```

Playwright needs its browser once: `npx playwright install webkit`. To use an installed Chrome instead,
set `E2E_CHROMIUM` to its path.

Settings come from environment variables only, see [.env.example](.env.example).

### Speech service

Once you have a key for Azure Speech, this finds out whether your pricing tier and region can score Swedish.
A synthetic voice speaks, so nobody has to record anything:

```sh
cd server
LALAB_SPEECH_KEY=... LALAB_SPEECH_REGION=germanywestcentral uv run python -m lalab.speech.check
```

## Running it

LaLab has no login of its own. It **must** sit behind a reverse proxy that signs people in and adds two
headers to each request: the user name, and a secret shared with LaLab. Read
[SECURITY.md](SECURITY.md) before you expose it to any network.

Each version is published as `ghcr.io/elmars/lalab:<version>`. It needs PostgreSQL 16 and the settings in
[.env.example](.env.example), and it runs with a read-only file system and without any privileges.

## Fonts

[Andika](https://software.sil.org/andika/) and [Schibsted Grotesk](https://github.com/schibsted/schibsted-grotesk),
both under the SIL Open Font License. The licence texts are in `web/public/fonts-licence.txt`.

## Licence

Not decided yet. Until a licence file is added, all rights are reserved.
