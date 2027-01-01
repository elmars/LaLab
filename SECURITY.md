# Security

## Reporting a problem

Please use **Security → Report a vulnerability** on GitHub. Do not open a public issue.

## How LaLab is meant to run

LaLab trusts its reverse proxy to know who somebody is.

- The proxy signs people in and sets the user name header (`X-authentik-username` by default).
- The proxy also sets `X-LaLab-Proxy-Secret`. LaLab rejects every API request without it, and does not
  start if no secret is configured. Another container on the same network can therefore not pose as a user.
- The proxy must **overwrite** both headers if a client sends them.
- `/health` is the only route without sign-in. It tells whether the database answers, and nothing else.
- The database belongs on an internal network without internet access.

## Secrets

- Secrets are read from environment variables. None belongs in this repository, not even encrypted.
- `tools/check_secrets.py` runs before each commit and in CI, where it also reads the whole history.
- Put your own domains and names into `.privacy-denylist`. It is git-ignored.
- If a secret does get pushed, **revoke it first**. Removing it from the history does not make it safe again.

## Who sees what of whom

Everybody who signs in learns for themselves. Nobody sees the answers, progress or learning time of anybody else.
Learning together adds the following, and nothing more:

- Everybody who has opened LaLab can see the **user names** of the others who have, in order to invite them. Somebody
  who already has ten connections is left out of that list. Do not give access to people who should not see these names.
- Before an invitation is accepted, the other person sees that there is one and who sent it.
- Connected people see of each other, **for this week**: on how many days the other one learnt (at most five are shown)
  and how many words stuck (at most twenty). This includes the days of this week before they connected.
- They see whether the other one has finished an open duel, but not how far somebody is or how well it went. Once both
  have finished, they see both scores. Single answers, mistakes and recordings are never shown to the other one.
- The number of words missing for a duel says a little about what the other one knows.
- They see each other's proposals for the stake.
- Each connection stands for itself. Nobody is told who else somebody is connected with.
- Either side can end a connection at any time. Its duels, results and stakes are then **deleted** from the database.

## Recordings

Voice recordings are personal data. They are never part of this repository.

- The microphone is open only between two taps, and for at most twelve seconds.
- LaLab does not store recordings. They pass through memory and a temporary file that is deleted at once.
  Only the verdict is kept: word, score, weakest sound.
  For a try in a pronunciation duel, the marked letters and the tip are kept as well, until the connection ends.
- If a speech key is set, each recording goes to Azure in the region you chose, together with the expected
  text. User names are never sent. Without a key, nothing leaves the server.
- `LALAB_SPEECH_MONTHLY_SECONDS` limits how much is sent, so that no mistake can become expensive.
