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

## Recordings

Voice recordings are personal data. They are never part of this repository.

- The microphone is open only between two taps, and for at most twelve seconds.
- LaLab does not store recordings. They pass through memory and a temporary file that is deleted at once.
  Only the verdict is kept: word, score, weakest sound.
- If a speech key is set, each recording goes to Azure in the region you chose, together with the expected
  text. User names are never sent. Without a key, nothing leaves the server.
- `LALAB_SPEECH_MONTHLY_SECONDS` limits how much is sent, so that no mistake can become expensive.
