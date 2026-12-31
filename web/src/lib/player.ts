// iOS only lets a sound start by itself on an element that was played by a tap before.
// One element for everything therefore keeps that permission for the whole session.
let element: HTMLAudioElement | undefined

export async function play(url: string): Promise<void> {
  element ??= new Audio()
  element.src = url
  try {
    await element.play()
  } catch {
    // Refused without a tap, or interrupted by the next sound. The button stays available.
  }
}
