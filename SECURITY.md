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

## What people tell about themselves

Lessons ask for a first name, a town and the like, so that sentences are about the learner.

- The answers are in the table `about`. Everybody sees, changes and deletes only their own.
- A sentence that is read aloud or checked goes to the speech service as it is, with these names in it. The
  user name from the proxy is never sent, and nothing tells the service whose sentence it is.
- Only names and places are accepted: letters, spaces, hyphens and apostrophes, at most 30 characters.
- Deleting an answer also deletes the stored readings of its sentences.

## Recordings

Voice recordings are personal data. They are never part of this repository.

- The microphone is open only between two taps, and for at most twelve seconds.
- LaLab does not store recordings. They pass through memory and a temporary file that is deleted at once.
  Only the verdict is kept: word, score, weakest sound.
- If a speech key is set, each recording goes to Azure in the region you chose, together with the expected
  text. Without a key, nothing leaves the server.
- Members of the group in `LALAB_NO_RECORDING_GROUP` are never recorded, for example children. They can
  still listen and write. LaLab reads the groups from the header in `LALAB_GROUPS_HEADER`, which the proxy
  must overwrite like the user name. If that header does not arrive, nobody counts as a member.
- `LALAB_SPEECH_MONTHLY_SECONDS` limits how much is sent, so that no mistake can become expensive.
