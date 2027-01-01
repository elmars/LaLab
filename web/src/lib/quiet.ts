// Remembers on this device whether somebody wants to learn without speaking and listening.

const KEY = 'lalab-quiet'

export function isQuiet(): boolean {
  try {
    return localStorage.getItem(KEY) === 'yes'
  } catch {
    return false
  }
}

export function rememberQuiet(quiet: boolean) {
  try {
    if (quiet) localStorage.setItem(KEY, 'yes')
    else localStorage.removeItem(KEY)
  } catch {
    // Private browsing. It still holds until the page is closed.
  }
}
