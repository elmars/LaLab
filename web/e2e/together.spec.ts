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
  await expect(greta.getByTestId('clock'), 'time in a duel is learning time').toContainText(/0:0[1-9]/)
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

test('silence costs no try, and a weaker try does not count', async ({ browser }) => {
  const { first: wilma, second: xaver } = await couple(browser, 'wilma', 'xaver', SPEAKING)
  await connect(wilma, xaver, 'wilma', 'xaver')
  await duel(wilma, 'Aussprache-Duell').click()
  const replies = [
    { verdict: 'no_speech', score: null },
    { verdict: 'unavailable', score: null },
    { verdict: 'pass', score: 90 },
    { verdict: 'pass', score: 70 },
  ]
  await wilma.route('**/api/together/say/*', (route) =>
    route.fulfill({ json: { id: null, words: [], tip: null, final: false, ...replies.shift() } }),
  )
  const tries = wilma.getByTestId('tries')
  await speak(wilma)
  await expect(wilma.getByRole('status')).toContainText('Ich habe nichts gehört')
  await expect(tries).toHaveText('Versuch 1 von 3')
  await speak(wilma)
  await expect(wilma.getByRole('status')).toContainText('nicht erreichbar')
  await expect(tries).toHaveText('Versuch 1 von 3')
  await speak(wilma)
  await expect(tries).toContainText('Bisher 90 Punkte')
  await speak(wilma)
  await expect(tries).toContainText('Versuch 3 von 3')
  await expect(tries).toContainText('Bisher 90 Punkte')
})

test('a stake is proposed, answered with another one, and agreed', async ({ browser }) => {
  const { first: kira, second: leo, problems } = await couple(browser, 'kira', 'leo')
  await connect(kira, leo, 'kira', 'leo')
  const question = 'Worum spielt ihr diese Woche?'
  await expect(button(kira, 'Vorschlagen')).toBeDisabled()
  await kira.getByLabel(question).fill('Deckt am Sonntag den Tisch')
  await button(kira, 'Vorschlagen').click()
  await expect(kira.getByText('leo muss noch zustimmen')).toBeVisible()
  await expect(button(kira, 'Einverstanden')).toBeHidden()

  await leo.reload()
  await expect(together(leo)).toContainText('kira schlägt einen Einsatz vor')
  await together(leo).click()
  await expect(leo.getByText('Deckt am Sonntag den Tisch')).toBeVisible()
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

test('three people: each pair has its own duel, and ending one leaves the other', async ({ browser }) => {
  const { first: rolf, second: sanna, problems } = await couple(browser, 'rolf', 'sanna')
  const tilda = await browser.newPage()
  await open(tilda, 'tilda')
  await connect(rolf, sanna, 'rolf', 'sanna')
  await duel(rolf, 'Wortduell').click()
  await button(rolf, 'Duell unterbrechen').click()

  await together(tilda).click()
  await button(tilda, 'sanna einladen').click()
  await sanna.reload()
  await expect(together(sanna)).toContainText('Einladung von tilda, und noch mehr')
  await together(sanna).click()
  await expect(sanna.getByText('tilda möchte mit dir zusammen lernen.')).toBeVisible()
  await button(sanna, 'Annehmen').click()
  await expect(sanna.getByRole('heading', { name: 'Du und tilda' })).toBeVisible()
  await expect(duel(sanna, 'Wortduell')).toContainText('Bis zu zehn Wörter')
  await button(sanna, 'Zurück').click()

  await expect(sanna.getByRole('button', { name: /^rolf/ })).toContainText('Hat dich herausgefordert')
  await expect(sanna.getByRole('button', { name: /^tilda/ })).toContainText('Wochenziel und Duelle')
  await sanna.getByRole('button', { name: /^rolf/ }).click()
  await expect(duel(sanna, 'Wortduell')).toContainText('rolf hat dich herausgefordert')
  await duel(sanna, 'Wortduell').click()
  await button(sanna, 'Duell unterbrechen').click()
  await expect(sanna.getByRole('heading', { name: 'Du und rolf' })).toBeVisible()

  // Rolf sees neither Tilda's connection nor that there is one.
  await rolf.reload()
  await together(rolf).click()
  await expect(rolf.getByRole('heading', { name: 'Du und sanna' })).toBeVisible()
  await expect(rolf.getByText('tilda')).toBeHidden()

  await button(sanna, 'Verbindung beenden').click()
  await button(sanna, 'Ja, beenden').click()
  await expect(sanna.getByRole('button', { name: /^tilda/ })).toBeVisible()
  await expect(button(sanna, 'rolf einladen')).toBeVisible()
  await button(sanna, 'Zurück').click()
  await together(sanna).click()
  await expect(sanna.getByRole('heading', { name: 'Du und tilda' }), 'only one is left').toBeVisible()
  await button(sanna, 'Mit jemand anderem lernen').click()
  await expect(button(sanna, 'rolf einladen')).toBeVisible()
  expect(problems).toEqual([])
})

test('learning quietly, a duel needs neither ears nor a voice', async ({ browser }) => {
  const { first: uwe, second: vera } = await couple(browser, 'uwe', 'vera', SPEAKING)
  await connect(uwe, vera, 'uwe', 'vera')
  await duel(vera, 'Aussprache-Duell').click()
  await button(vera, 'Duell unterbrechen').click()
  await button(uwe, 'Zurück').click()
  await uwe.getByRole('switch', { name: /Leise lernen/ }).click()
  await together(uwe).click()
  const spoken = duel(uwe, 'Aussprache-Duell')
  await expect(spoken).toContainText('nichts für leise Momente')
  await expect(spoken).not.toHaveClass(/first/)
  await expect(duel(uwe, 'Wortduell')).toHaveClass(/first/)
  const request = uwe.waitForRequest('**/duels')
  await duel(uwe, 'Wortduell').click()
  expect((await request).postDataJSON()).toEqual({ kind: 'words', quiet: true })
  for (let n = 0; n < 5; n++) {
    await expect(answer(uwe), 'everything is written').toBeVisible()
    await expect(button(uwe, 'Anhören')).toBeHidden()
    await button(uwe, 'Weiß ich nicht').click()
    await button(uwe, 'Weiter').click()
  }
  await expect(uwe.getByRole('heading', { name: 'Gespielt' })).toBeVisible()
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
