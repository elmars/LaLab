import { expect, test, type Page } from '@playwright/test'
import { SPEAKING } from '../playwright.config'
import { microphones, pretendToSpeak, speak } from './microphone'
import { answer, button, open } from './people'

/** Free practice, turned to one word. */
async function practise(page: Page, word: string) {
  await page.getByRole('button', { name: /Aussprache üben/ }).click()
  const heading = page.getByRole('heading', { level: 1 })
  for (let n = 0; n < 5 && (await heading.innerText()) !== word; n++) await button(page, 'Nächstes').click()
  await expect(heading).toHaveText(word)
}

test('a weak sound is marked, explained, and right at the second try', async ({ page }) => {
  await pretendToSpeak(page)
  await open(page, 'sara', SPEAKING)
  await practise(page, 'ett hus')
  await expect(button(page, 'Anhören')).toBeVisible()
  await expect(button(page, 'Langsam')).toBeVisible()
  await speak(page)
  await expect(page.getByRole('status')).toContainText('eine Stelle üben wir noch')
  await expect(page.getByTestId('marked').locator('.weak')).toHaveText('u')
  await expect(page.getByTestId('marked')).toHaveText('ett hus')
  await expect(page.getByRole('status')).toContainText('„u“ in „hus“')
  await expect(page.getByRole('status')).toContainText('Schieb die Lippen eng nach vorn.')
  await expect(button(page, 'Vorbild und deine Aufnahme')).toBeVisible()
  expect(await microphones(page), 'the microphone is closed after speaking').toBe(0)
  await button(page, 'Das stimmt nicht').click()
  await expect(page.getByText('Notiert.')).toBeVisible()
  await speak(page)
  await expect(page.getByRole('status')).toContainText('Klingt gut')
  await expect(page.getByTestId('marked').locator('.weak')).toHaveCount(0)
})

test('sentences can be practised too', async ({ page }) => {
  await pretendToSpeak(page)
  await open(page, 'siv', SPEAKING)
  await page.getByRole('button', { name: /Aussprache üben/ }).click()
  await button(page, 'Sätze').click()
  await speak(page)
  await expect(page.getByRole('status')).toContainText('von 100 Punkten')
})

test('a service that fails blames nobody', async ({ page }) => {
  await pretendToSpeak(page)
  await open(page, 'stina', SPEAKING)
  await practise(page, 'stor')
  await speak(page)
  await expect(page.getByRole('status')).toContainText('gerade nicht erreichbar')
  await expect(button(page, 'Vorbild und deine Aufnahme')).toBeVisible()
})

test('without permission there is an explanation and a way on', async ({ page }) => {
  await pretendToSpeak(page, 'denied')
  await open(page, 'sven', SPEAKING)
  await page.getByRole('button', { name: /Aussprache üben/ }).click()
  await page.getByRole('button', { name: 'Jetzt sprechen' }).click()
  await expect(page.getByRole('alert')).toContainText('darf das Mikrofon nicht nutzen')
  await expect(button(page, 'Nächstes')).toBeEnabled()
})

test('words are said within a session, and the day can go on', async ({ page }) => {
  await pretendToSpeak(page)
  const problems: string[] = []
  page.on('pageerror', (error) => problems.push(error.message))
  await open(page, 'ben', SPEAKING)
  await page.getByRole('button', { name: /Heute lernen/ }).click()
  const prompt = page.getByTestId('prompt')
  const seen = new Set<string>()
  // Ben knows all five words, so each has to be written and said. The rule comes after them.
  for (let n = 0; n < 10; n++) {
    const meaning = await prompt.innerText()
    if (await page.getByText('Sprich das Wort').isVisible()) {
      seen.add(meaning)
      await expect(button(page, 'Anhören')).toBeHidden()
      await speak(page)
      if (meaning === 'groß') {
        await expect(page.getByRole('status')).toContainText('nicht erreichbar')
        await button(page, 'Ohne Sprechen weiter').click()
        continue
      }
      if (meaning === 'nicht') {
        await expect(page.getByRole('status')).toContainText('nicht als das gesuchte Wort erkannt')
        await expect(page.getByText('inte', { exact: true })).toBeHidden()
        await speak(page)
        await expect(page.getByText('inte', { exact: true })).toBeVisible()
      }
      if (meaning === 'Haus') {
        await expect(page.getByTestId('marked')).toHaveText('ett hus')
        const again = page.getByRole('button', { name: 'Noch einmal sprechen' })
        if (await again.isVisible()) await speak(page)
        await expect(page.getByRole('status')).toContainText('Klingt gut')
      }
      await button(page, 'Weiter').click()
    } else {
      await button(page, 'Weiß ich nicht').click()
      await button(page, 'Weiter').click()
    }
    await expect(page.getByRole('status')).toBeHidden()
  }
  expect([...seen].sort()).toEqual(['Haus', 'groß', 'ich', 'kaufen', 'nicht'].sort())
  await expect(page.getByRole('heading', { name: 'Wo „inte“ steht' })).toBeVisible()
  expect(problems).toEqual([])
})

test('who cannot speak right now types instead', async ({ page }) => {
  await pretendToSpeak(page)
  await open(page, 'bea', SPEAKING)
  await page.getByRole('button', { name: /Heute lernen/ }).click()
  while (!(await page.getByText('Sprich das Wort').isVisible())) {
    await button(page, 'Weiß ich nicht').click()
    await button(page, 'Weiter').click()
    await expect(page.getByRole('status')).toBeHidden()
  }
  await button(page, 'Lieber schreiben').click()
  await expect(page.getByText('Schreib das Wort', { exact: false })).toBeVisible()
  await expect(answer(page)).toBeVisible()
  await button(page, 'Weiß ich nicht').click()
  await button(page, 'Weiter').click()
  await expect(page.getByText('Sprich das Wort'), 'it stays that way for this session').toBeHidden()
})

test('learning quietly is remembered', async ({ page }) => {
  await open(page, 'bea', SPEAKING)
  const quiet = page.getByRole('switch', { name: /Leise lernen/ })
  await expect(quiet).not.toBeChecked()
  await quiet.click()
  await page.reload()
  await expect(quiet).toBeChecked()
  const request = page.waitForRequest('**/api/session')
  await page.getByRole('button', { name: /lernen/ }).first().click()
  expect((await request).postDataJSON()).toMatchObject({ quiet: true })
  await expect(page.getByText('Sprich das Wort')).toBeHidden()
})

test('the clock runs while learning and is still there afterwards', async ({ page }) => {
  await page.clock.install()
  await open(page, 'klara', SPEAKING)
  await expect(page.getByTestId('today')).toHaveText('Heute noch keine Minute gelernt')
  await page.getByRole('button', { name: /Heute lernen/ }).click()
  await expect(page.getByTestId('clock')).toContainText('0:0')
  for (let n = 0; n < 4; n++) {
    await page.clock.runFor(20_000)
    await page.mouse.click(5, 300)
  }
  await expect(page.getByTestId('clock')).toContainText(/1:2[0-3]/)
  await page.clock.runFor(600_000)
  await expect(page.getByTestId('clock'), 'nobody is there any more').toContainText(/2:(19|2[0-3])/)
  await button(page, 'Einheit beenden').click()
  await expect(page.getByTestId('today')).toHaveText('Heute 2 Minuten gelernt')
  await page.reload()
  await expect(page.getByTestId('today')).toHaveText('Heute 2 Minuten gelernt')
})

test('after the daily portion, going on is one tap away', async ({ page }) => {
  await open(page, 'clara', SPEAKING)
  // The server knows when a day is done. Here only what the page makes of it matters.
  await page.route('**/api/me', async (route) => {
    const reply = await route.fetch({
      headers: {
        ...route.request().headers(),
        'x-authentik-username': 'clara',
        'x-lalab-proxy-secret': 'test-proxy-secret',
      },
    })
    await route.fulfill({ json: { ...(await reply.json()), done: true } })
  })
  await page.reload()
  await expect(page.getByTestId('today')).toContainText('Dein Tagespensum ist geschafft.')
  const request = page.waitForRequest('**/api/session')
  await page.getByRole('button', { name: /Weiterlernen/ }).click()
  expect((await request).postDataJSON()).toEqual({ minutes: 20, extra: true, quiet: false })
  await expect(page.getByText('Neues Wort')).toBeVisible()
  await button(page, 'Einheit beenden').click()
  await button(page, 'Fortschritt').click()
  await expect(page.getByRole('heading', { name: 'Heute' })).toBeVisible()
  await expect(page.getByText('0 von 5 Wörtern kennengelernt')).toBeVisible()
})
