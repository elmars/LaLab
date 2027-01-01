import { expect, test, type Browser, type Page } from '@playwright/test'
import { SPEAKING } from '../playwright.config'
import { microphones, pretendToSpeak, speak } from './microphone'
import { answer, button, open } from './people'

const meanings: Record<string, string> = {
  jag: 'ich',
  köpa: 'kaufen',
  hus: 'Haus',
  inte: 'nicht',
  stor: 'groß',
}
const written = Object.fromEntries(
  Object.entries(meanings).map(([word, meaning]) => [meaning, word === 'hus' ? 'ett hus' : word]),
)

const together = (page: Page) => page.getByRole('button', { name: /^Zu zweit/ })
const duel = (page: Page, kind: string) => page.getByRole('button', { name: new RegExp(`^${kind}`) })
const overflow = (page: Page) =>
  page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)

/** Two people, each with a phone of their own. */
async function couple(browser: Browser, one: string, other: string, address = '/') {
  const pages = [await browser.newPage(), await browser.newPage()] as const
  const problems: string[] = []
  for (const [n, page] of pages.entries()) {
    page.on('pageerror', (error) => problems.push(error.message))
    await pretendToSpeak(page)
    await open(page, [one, other][n]!, address)
  }
  return { first: pages[0], second: pages[1], problems }
}

async function connect(first: Page, second: Page, one: string, other: string) {
  await together(first).click()
  await button(first, `${other} einladen`).click()
  await expect(first.getByText(`Deine Einladung an ${other} ist unterwegs.`)).toBeVisible()
  await second.reload()
  await expect(together(second)).toContainText(`Einladung von ${one}`)
  await together(second).click()
  await button(second, 'Annehmen').click()
  await expect(second.getByRole('heading', { name: `Du und ${one}` })).toBeVisible()
  await first.reload()
  await together(first).click()
  await expect(first.getByRole('heading', { name: `Du und ${other}` })).toBeVisible()
}

/** Answers one task as well as possible: what is only heard has to be guessed. */
async function solve(page: Page): Promise<boolean> {
  const prompt = page.getByTestId('prompt')
  const option = page.getByRole('group', { name: 'Deine Antwort' }).getByRole('button').first()
  await expect(prompt.or(option)).toBeVisible()
  if (await prompt.isVisible()) {
    const text = await prompt.innerText()
    await answer(page).fill(meanings[text] ?? written[text]!)
    await answer(page).press('Enter')
  } else {
    await option.click()
  }
  await expect(page.getByRole('status')).toBeVisible()
  const right = /^Richtig(\n|$)/.test(await page.getByRole('status').innerText())
  await button(page, 'Weiter').click()
  return right
}

test('from an invitation to the result of a word duel', async ({ browser }) => {
  const { first: greta, second: hugo, problems } = await couple(browser, 'greta', 'hugo')
  await connect(greta, hugo, 'greta', 'hugo')

  await duel(greta, 'Wortduell').click()
  await expect(greta.getByTestId('clock')).toBeVisible()
  let right = 0
  for (let n = 0; n < 2; n++) right += Number(await solve(greta))

  // Closing the page loses nothing but the time it takes to come back.
  await greta.reload()
  await expect(together(greta)).toContainText('Dein Duell mit hugo wartet')
  await together(greta).click()
  await expect(duel(greta, 'Wortduell')).toContainText('2 von 5 sind gespielt')
  await duel(greta, 'Wortduell').click()
  for (let n = 2; n < 5; n++) right += Number(await solve(greta))
  await expect(greta.getByRole('heading', { name: 'Gespielt' })).toBeVisible()
  await expect(greta.getByText(`Du hast ${right} von 5 richtig.`)).toBeVisible()
  await expect(greta.getByText('Jetzt ist hugo dran.')).toBeVisible()

  await hugo.reload()
  await expect(together(hugo)).toContainText('greta hat dich herausgefordert')
  await together(hugo).click()
  await duel(hugo, 'Wortduell').click()
  for (let n = 0; n < 5; n++) {
    await button(hugo, 'Weiß ich nicht').click()
    await expect(hugo.getByRole('status')).toContainText('So ist es richtig')
    await expect(hugo.getByText('Die Aufgabe kommt am Ende noch einmal.')).toBeHidden()
    await button(hugo, 'Weiter').click()
  }
  await expect(hugo.getByRole('heading', { name: 'Das Duell geht an greta' })).toBeVisible()
  await expect(hugo.getByRole('status')).toContainText(`${right}\ngreta`)
  await button(hugo, 'Zurück zu euch').click()
  await expect(hugo.getByTestId('finished')).toContainText(`0 : ${right}`)

  await button(greta, 'Zurück zu euch').click()
  await expect(greta.getByTestId('finished')).toContainText('Das Duell geht an dich')
  await duel(greta, 'Wortduell').click()
  await expect(greta.getByRole('button', { name: 'Duell unterbrechen' })).toBeVisible()
  await greta.getByRole('button', { name: 'Duell unterbrechen' }).click()
  await button(greta, 'Zurück').click()
  await expect(greta.getByRole('heading', { name: 'Hallo greta' })).toBeVisible()
  expect(problems).toEqual([])
})

test('a pronunciation duel: one word, three tries, and stopping early', async ({ browser }) => {
  const { first: ines, second: jonas, problems } = await couple(browser, 'ines', 'jonas', SPEAKING)
  await connect(ines, jonas, 'ines', 'jonas')
  await expect(ines.getByText('Dafür fehlen euch noch 4 Wörter')).toBeVisible()

  await duel(ines, 'Aussprache-Duell').click()
  await expect(ines.getByRole('heading', { name: 'ett hus' })).toBeVisible()
  await expect(button(ines, 'Anhören')).toBeVisible()
  await expect(button(ines, 'Dabei bleiben')).toBeHidden()
  await expect(ines.getByTestId('tries')).toHaveText('Versuch 1 von 3')
  await speak(ines)
  await expect(ines.getByTestId('marked')).toHaveText('ett hus')
  await expect(ines.getByTestId('tries')).toContainText('Versuch 2 von 3')
  await expect(ines.getByTestId('tries')).toContainText('Bisher 92 Punkte')

  await ines.reload()
  await together(ines).click()
  await duel(ines, 'Aussprache-Duell').click()
  await expect(ines.getByTestId('tries')).toContainText('Versuch 2 von 3')
  await speak(ines)
  await expect(ines.getByTestId('tries')).toContainText('Versuch 3 von 3')
  await speak(ines)
  await expect(ines.getByRole('status')).toContainText('von 100 Punkten')
  await expect(ines.getByRole('button', { name: /sprechen$/ })).toBeHidden()
  await button(ines, 'Weiter').click()
  await expect(ines.getByText('Dein bester Versuch hat 92 Punkte.')).toBeVisible()
  expect(await microphones(ines)).toBe(0)

  await jonas.reload()
  await together(jonas).click()
  await duel(jonas, 'Aussprache-Duell').click()
  await speak(jonas)
  await button(jonas, 'Dabei bleiben').click()
  await expect(jonas.getByRole('heading', { name: 'Unentschieden' })).toBeVisible()
  await expect(button(jonas, 'Noch ein Duell')).toBeVisible()
  expect(problems).toEqual([])
})

test('a stake is proposed, answered with another one, and agreed', async ({ browser }) => {
  const { first: kira, second: leo, problems } = await couple(browser, 'kira', 'leo')
  await connect(kira, leo, 'kira', 'leo')
  const question = 'Worum spielt ihr diese Woche?'
  await expect(button(kira, 'Vorschlagen')).toBeDisabled()
  await kira.getByLabel(question).fill('Kocht am Sonntag')
  await button(kira, 'Vorschlagen').click()
  await expect(kira.getByText('leo muss noch zustimmen')).toBeVisible()
  await expect(button(kira, 'Einverstanden')).toBeHidden()

  await leo.reload()
  await expect(together(leo)).toContainText('kira schlägt einen Einsatz vor')
  await together(leo).click()
  await expect(leo.getByText('Kocht am Sonntag')).toBeVisible()
  await button(leo, 'Etwas anderes vorschlagen').click()
  await leo.getByLabel(question).fill('Lädt ins Kino ein')
  await leo.getByLabel(question).press('Enter')
  await expect(leo.getByText('kira muss noch zustimmen')).toBeVisible()

  // Kira still sees the old page. Changing the own text now would be fine, agreeing is not offered.
  await kira.reload()
  await together(kira).click()
  await button(kira, 'Einverstanden').click()
  await expect(kira.getByText('Abgemacht, bis Sonntag')).toBeVisible()
  await expect(button(kira, 'Ändern')).toBeHidden()
  await expect(button(kira, 'Etwas anderes vorschlagen')).toBeHidden()

  // Leo's page is old as well: a late change is refused, and the page shows what holds.
  await button(leo, 'Ändern').click()
  await leo.getByLabel(question).fill('Doch nicht')
  await button(leo, 'Vorschlagen').click()
  await expect(leo.getByText('Abgemacht, bis Sonntag')).toBeVisible()
  await expect(leo.getByText('Lädt ins Kino ein')).toBeVisible()
  expect(problems).toEqual([])
})

test('when the connection ends, an open duel leads back without an error', async ({ browser }) => {
  const { first: otto, second: pia, problems } = await couple(browser, 'otto', 'pia')
  await connect(otto, pia, 'otto', 'pia')
  await duel(otto, 'Wortduell').click()
  await expect(button(otto, 'Weiß ich nicht')).toBeVisible()
  await button(pia, 'Verbindung beenden').click()
  await expect(pia.getByText('Dann werden eure Duelle und Einsätze gelöscht')).toBeVisible()
  await button(pia, 'Ja, beenden').click()
  await expect(button(pia, 'otto einladen')).toBeVisible()
  await button(otto, 'Weiß ich nicht').click()
  await expect(button(otto, 'pia einladen')).toBeVisible()
  await expect(otto.getByRole('alert')).toBeHidden()
  expect(problems).toEqual([])
})

test('everything fits a small phone, even with a long name', async ({ browser }) => {
  const name = 'nils.with.a.long.name@mail.example.org'
  const { first: maja, second: nils } = await couple(browser, 'maja', name, SPEAKING)
  for (const page of [maja, nils]) await page.setViewportSize({ width: 320, height: 568 })
  await together(maja).click()
  await expect(button(maja, `${name} einladen`)).toBeVisible()
  expect(await overflow(maja), 'people to invite').toBe(0)
  await button(maja, 'Zurück').click()
  await connect(maja, nils, 'maja', name)
  await maja.getByLabel('Worum spielt ihr diese Woche?').fill('W'.repeat(80))
  await button(maja, 'Vorschlagen').click()
  await expect(maja.getByText('muss noch zustimmen')).toBeVisible()
  expect(await overflow(maja), 'the page for two').toBe(0)
  await duel(maja, 'Aussprache-Duell').click()
  await expect(button(maja, 'Anhören')).toBeVisible()
  expect(await overflow(maja), 'a pronunciation duel').toBe(0)
  await maja.getByRole('button', { name: 'Duell unterbrechen' }).click()
  await duel(maja, 'Wortduell').click()
  for (let n = 0; n < 5; n++) {
    await button(maja, 'Weiß ich nicht').click()
    expect(await overflow(maja), 'a task').toBe(0)
    await button(maja, 'Weiter').click()
  }
  await expect(maja.getByRole('heading', { name: 'Gespielt' })).toBeVisible()
  expect(await overflow(maja), 'the end of a duel').toBe(0)
})
