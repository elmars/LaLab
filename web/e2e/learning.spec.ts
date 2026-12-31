import { expect, test, type Page } from '@playwright/test'

const meanings: Record<string, string> = {
  jag: 'ich',
  köpa: 'kaufen',
  hus: 'Haus',
  inte: 'nicht',
  stor: 'groß',
}
const PROXY_SECRET = 'test-proxy-secret'

async function open(page: Page, user: string) {
  await page.route('**/*', (route) =>
    route.continue({
      headers: {
        ...route.request().headers(),
        'x-authentik-username': user,
        'x-lalab-proxy-secret': PROXY_SECRET,
      },
    }),
  )
  await page.goto('/')
}

const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const answer = (page: Page) => page.getByLabel('Deine Antwort')

test('a whole session: five new words, ten exercises, one mistake with a second try', async ({ page }) => {
  const problems: string[] = []
  page.on('console', (message) => message.type() === 'error' && problems.push(message.text()))
  page.on('pageerror', (error) => problems.push(error.message))
  await open(page, 'anna')
  await expect(page.getByRole('heading', { name: 'Hallo anna' })).toBeVisible()
  const address = page.url()
  await page.getByRole('button', { name: /Heute lernen/ }).click()

  for (let n = 0; n < 5; n++) {
    await expect(page.getByText('Neues Wort')).toBeVisible()
    await button(page, 'Weiter').click()
  }

  // Listening: only one try, so a wrong answer comes back at the end.
  const heard: string[] = []
  for (let n = 0; n < 5; n++) {
    await expect(page.getByText('Was hörst du?')).toBeVisible()
    await expect(button(page, 'Anhören')).toBeVisible()
    await page.getByRole('group', { name: 'Deine Antwort' }).getByRole('button').first().click()
    await expect(page.getByRole('status')).toBeVisible()
    heard.push(await page.getByRole('status').innerText())
    await button(page, 'Weiter').click()
  }

  for (let n = 0; n < 5; n++) {
    await expect(page.getByText('Was heißt das auf Deutsch?')).toBeVisible()
    const word = await page.getByTestId('prompt').innerText()
    if (n === 0) {
      await answer(page).fill('falsch')
      await button(page, 'Prüfen').click()
      await expect(page.getByRole('status')).toContainText('Noch nicht ganz')
      await answer(page).fill(meanings[word]!)
      await button(page, 'Nochmal prüfen').click()
    } else {
      await answer(page).fill(meanings[word]!)
      await answer(page).press('Enter')
    }
    await expect(page.getByRole('status')).toContainText('Richtig')
    await button(page, 'Weiter').click()
  }

  // Extra rounds for what was heard wrongly, until the session ends.
  while (!(await page.getByRole('heading', { name: 'Geschafft' }).isVisible())) {
    const option = page.getByRole('group', { name: 'Deine Antwort' }).getByRole('button').first()
    await expect(option.or(page.getByRole('heading', { name: 'Geschafft' }))).toBeVisible()
    if (!(await option.isVisible())) break
    await option.click()
    await button(page, 'Weiter').click()
  }
  const smooth = 4 + heard.filter((text) => text.startsWith('Richtig\n') || text === 'Richtig').length
  await expect(page.getByText(`${smooth} von 10 Aufgaben`)).toBeVisible()
  expect(page.url(), 'the address must not change, or iOS asks for the microphone again').toBe(address)
  expect(problems).toEqual([])
})

test('a new rule with every kind of grammar exercise', async ({ page }) => {
  await open(page, 'ben')
  await page.getByRole('button', { name: /Heute lernen/ }).click()

  // Reviews come first. Whoever recognises a word is now asked to write it.
  const written: Record<string, string> = {
    ich: 'jag',
    kaufen: 'köpa',
    Haus: 'ett hus',
    nicht: 'inte',
    groß: 'stor',
  }
  for (let n = 0; n < 5; n++) {
    await expect(page.getByText('Schreib das Wort')).toBeVisible()
    const meaning = await page.getByTestId('prompt').innerText()
    if (meaning === 'Haus') {
      await answer(page).fill('hus')
      await answer(page).press('Enter')
      await expect(page.getByRole('status')).toContainText('Der Artikel fehlt.')
    }
    await answer(page).fill(written[meaning]!)
    await answer(page).press('Enter')
    await expect(page.getByRole('status')).toContainText('Richtig')
    // The word stays in view, so that its spelling is the last thing seen.
    await expect(page.getByRole('status')).toContainText(written[meaning]!)
    await button(page, 'Weiter').click()
  }

  await expect(page.getByRole('heading', { name: 'Wo „inte“ steht' })).toBeVisible()
  await button(page, 'Weiter').click()

  await button(page, 'inte').click()
  await expect(page.getByRole('status')).toContainText('Richtig')
  await button(page, 'Weiter').click()

  // The keys for å, ä and ö write where the cursor is.
  await answer(page).pressSequentially('kper')
  await answer(page).press('ArrowLeft')
  await answer(page).press('ArrowLeft')
  await answer(page).press('ArrowLeft')
  await button(page, 'ö').click()
  await expect(answer(page)).toHaveValue('köper')
  await answer(page).press('Enter')
  await expect(page.getByRole('status')).toContainText('Richtig')
  await button(page, 'Weiter').click()

  // A known mistake: the place is marked, then the solution comes with the rule.
  const words = page.getByRole('group', { name: 'Verfügbare Wörter' })
  for (const word of ['jag', 'köper', 'huset', 'inte']) {
    await words.getByRole('button', { name: word, exact: true }).click()
  }
  await button(page, 'Prüfen').click()
  await expect(page.getByRole('status')).toContainText('„inte“ steht vor dem Objekt.')
  await expect(page.locator('mark')).toHaveText('huset')
  await button(page, 'Nochmal prüfen').click()
  await expect(page.getByRole('status')).toContainText('Jag köper inte huset.')
  await expect(page.getByRole('status')).toContainText('direkt nach dem gebeugten Verb')
  await button(page, 'Weiter').click()

  await answer(page).fill('jag köper inte')
  await answer(page).press('Enter')
  await button(page, 'Weiter').click()

  // The missed one is back. Tiles can be taken away again.
  await words.getByRole('button', { name: 'huset', exact: true }).click()
  await page.getByRole('group', { name: 'Dein Satz' }).getByRole('button', { name: 'huset' }).click()
  for (const word of ['jag', 'köper', 'inte', 'huset']) {
    await words.getByRole('button', { name: word, exact: true }).click()
  }
  await button(page, 'Prüfen').click()
  await expect(page.getByRole('status')).toContainText('Richtig')
  await button(page, 'Weiter').click()
  await expect(page.getByText('7 von 9 Aufgaben')).toBeVisible()

  await button(page, 'Zur Startseite').click()
  await button(page, 'Fortschritt').click()
  await expect(page.getByText('Zuletzt 3 von 4 richtig')).toBeVisible()
  await expect(page.getByText('in Übung')).toBeVisible()
})

test('a lost connection costs nothing: the same answer is sent again', async ({ page }) => {
  await open(page, 'cleo')
  await page.getByRole('button', { name: /Heute lernen/ }).click()
  for (let n = 0; n < 5; n++) await button(page, 'Weiter').click()
  const ids: string[] = []
  await page.route('**/api/answers', async (route) => {
    ids.push(route.request().postDataJSON().answer_id)
    // The server gets the first one, but its reply is lost.
    if (ids.length > 1) return route.fallback()
    await route.fetch({
      headers: {
        ...route.request().headers(),
        'x-authentik-username': 'cleo',
        'x-lalab-proxy-secret': PROXY_SECRET,
      },
    })
    await route.abort()
  })
  await page.getByRole('group', { name: 'Deine Antwort' }).getByRole('button').first().click()
  await expect(page.getByRole('alert')).toContainText('Keine Verbindung')
  await button(page, 'Nochmal versuchen').click()
  await expect(page.getByRole('status')).toBeVisible()
  expect(ids[1]).toBe(ids[0])
  expect(ids).toHaveLength(2)
})

test('giving up shows the solution without a reproach', async ({ page }) => {
  await open(page, 'emil')
  await page.getByRole('button', { name: /Heute lernen/ }).click()
  for (let n = 0; n < 5; n++) await button(page, 'Weiter').click()
  await button(page, 'Weiß ich nicht').click()
  await expect(page.getByRole('status')).toContainText('So ist es richtig')
  await expect(page.getByRole('status')).not.toContainText('falsch')
  await expect(button(page, 'Weiter')).toBeInViewport({ ratio: 1 })
})

test('a mistake in the content can be reported, even after a hiccup', async ({ page }) => {
  await open(page, 'fina')
  await page.getByRole('button', { name: /Heute lernen/ }).click()
  for (let n = 0; n < 5; n++) await button(page, 'Weiter').click()
  await button(page, 'Weiß ich nicht').click()
  let failed = false
  await page.route('**/api/reports', (route) => {
    if (failed) return route.fallback()
    failed = true
    return route.abort()
  })
  await button(page, 'Fehler in der Aufgabe melden').click()
  await page.getByRole('button', { name: /Wirklich melden/ }).click()
  await expect(page.getByRole('alert')).toContainText('Keine Verbindung')
  await expect(button(page, 'Weiter'), 'a failed report must not block the session').toBeVisible()
  await button(page, 'Nochmal versuchen').click()
  await expect(page.getByText('Gemeldet.')).toBeVisible()
  await expect(page.getByRole('alert')).toBeHidden()
})

test('being signed out offers a way back in', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('alert')).toContainText('nicht mehr angemeldet')
  await expect(button(page, 'Neu anmelden')).toBeVisible()
})

test('fits a small phone without sideways scrolling', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 568 })
  await open(page, 'dora')
  const overflow = () =>
    page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  expect(await overflow()).toBe(0)
  await page.getByRole('button', { name: /Heute lernen/ }).click()
  await expect(page.getByText('Neues Wort')).toBeVisible()
  expect(await overflow()).toBe(0)
})
