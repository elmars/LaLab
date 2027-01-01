import type { Page } from '@playwright/test'

/** One second of sound instead of a microphone: not every browser can pretend to have one. */
export async function pretendToSpeak(page: Page, permission: 'granted' | 'denied' = 'granted') {
  await page.addInitScript((allowed) => {
    const rate = 16000
    const bytes = new DataView(new ArrayBuffer(44 + rate * 2))
    const text = (at: number, value: string) =>
      [...value].forEach((c, i) => bytes.setUint8(at + i, c.charCodeAt(0)))
    text(0, 'RIFF')
    bytes.setUint32(4, 36 + rate * 2, true)
    text(8, 'WAVEfmt ')
    bytes.setUint32(16, 16, true)
    bytes.setUint16(20, 1, true)
    bytes.setUint16(22, 1, true)
    bytes.setUint32(24, rate, true)
    bytes.setUint32(28, rate * 2, true)
    bytes.setUint16(32, 2, true)
    bytes.setUint16(34, 16, true)
    text(36, 'data')
    bytes.setUint32(40, rate * 2, true)
    for (let n = 0; n < rate; n++) bytes.setInt16(44 + n * 2, 9000 * Math.sin(n / 8), true)

    const open = { count: 0 }
    Object.assign(window, { microphone: open })
    class Recorder {
      static isTypeSupported = () => true
      state = 'inactive'
      mimeType = 'audio/wav'
      ondataavailable?: (event: { data: Blob }) => void
      onstop?: () => void
      start() {
        this.state = 'recording'
      }
      stop() {
        this.state = 'inactive'
        this.ondataavailable?.({ data: new Blob([bytes.buffer], { type: 'audio/wav' }) })
        this.onstop?.()
      }
    }
    Object.defineProperty(window, 'MediaRecorder', { value: Recorder })
    Object.defineProperty(navigator, 'mediaDevices', {
      value: {
        getUserMedia: async () => {
          if (allowed !== 'granted') throw new DOMException('no', 'NotAllowedError')
          open.count++
          return { getTracks: () => [{ stop: () => open.count--, onended: null }] }
        },
      },
    })
  }, permission)
}

export const microphones = (page: Page) =>
  page.evaluate(() => (window as unknown as { microphone: { count: number } }).microphone.count)

export async function speak(page: Page) {
  await page.getByRole('button', { name: /^(Tippen und|Noch einmal) sprechen$/ }).click()
  await page.getByRole('button', { name: /^Fertig/ }).click()
}
