// iOS only lets a sound start by itself on an element that was played by a tap before.
// One element for everything therefore keeps that permission for the whole session.
let element: HTMLAudioElement | undefined
let turn = 0

/** Starts a sound. False if there is none to be had, which is different from not being allowed to start. */
export async function play(url: string): Promise<boolean> {
  turn++
  element ??= new Audio()
  element.src = url
  try {
    await element.play()
  } catch (error) {
    // Refused without a tap, or interrupted by the next sound. The button stays available.
    return !(error instanceof DOMException && error.name === 'NotSupportedError')
  }
  return true
}

/** Plays one sound after the other, until something else is played. */
export async function playInTurn(urls: readonly string[]): Promise<boolean> {
  for (const url of urls) {
    if (!(await play(url)) || !element) return false
    const [mine, current] = [turn, element]
    await new Promise<void>((resolve) => {
      for (const event of ['ended', 'pause', 'error', 'emptied']) {
        current.addEventListener(event, () => resolve(), { once: true })
      }
    })
    if (turn !== mine) return true
  }
  return true
}

export const silence = () => element?.pause()
