import { expect, test } from '@playwright/test'
import { SPEAKING } from '../playwright.config'
import { answer, button, open } from './people'

test('LaLab asks who it talks to, and uses the answers at once', async ({ page }) => {
  const problems: string[] = []
  page.on('console', (message) => message.type() === 'error' && problems.push(message.text()))
  page.on('pageerror', (error) => problems.push(error.message))
  await open(page, 'frida', SPEAKING)
  await expect(page.getByRole('heading', { name: 'Hallo frida' })).toBeVisible()
  await page.getByRole('button', { name: /Heute lernen/ }).click()

  await expect(page.getByRole('heading', { name: 'Vad heter du?' })).toBeVisible()
  await expect(button(page, 'Trifft auf mich nicht zu')).toBeHidden()
  await expect(button(page, 'Antworten')).toBeDisabled()
  await page.getByLabel('Dein Name').fill('Fr1da')
  await button(page, 'Antworten').click()
  await expect(page.getByRole('alert')).toContainText('Bitte nur einen Namen')
  problems.length = 0 // The browser itself notes that the answer was refused.
  await page.getByLabel('Dein Name').fill('Frida')
  await page.getByLabel('Dein Name').press('Enter')
  await expect(page.getByText('Jag heter Frida.')).toBeVisible()
  await expect(button(page, 'Jetzt sprechen')).toBeVisible()
  await button(page, 'Weiter').click()

  await expect(page.getByRole('heading', { name: 'Vem är viktig för dig?' })).toBeVisible()
  await page.getByLabel('Ein Mensch, der dir wichtig ist').fill('Anna-Lena')
  await expect(button(page, 'Antworten'), 'the pronoun is missing').toBeDisabled()
  await page.getByText('han', { exact: true }).click()
  await page.getByText('hon', { exact: true }).click()
  const wider = () => document.documentElement.scrollWidth - document.documentElement.clientWidth
  const inside = (form: HTMLElement) => form.scrollWidth - form.clientWidth
  expect(await page.evaluate(wider)).toBe(0)
  expect(await page.locator('form').evaluate(inside)).toBe(0)
  await button(page, 'Antworten').click()
  await expect(page.getByText('Hon heter Anna-Lena.')).toBeVisible()
  await button(page, 'Weiter').click()

  // The last exercise of the new rule is about this person.
  const wanted = page.getByTestId('prompt').getByText('Anna-Lena kauft nicht.')
  // A choice has nothing to skip, so it gets any answer.
  const skip = button(page, 'Weiß ich nicht').or(button(page, 'stort'))
  const next = button(page, 'Weiter')
  for (let n = 0; n < 20 && !(await wanted.isVisible()); n++) {
    await expect(skip.or(next).first()).toBeVisible()
    if (await skip.first().isVisible()) await skip.first().click()
    await next.click()
    await expect(page.getByRole('status')).toBeHidden()
  }
  await answer(page).fill('Anna-Lena köper inte')
  await answer(page).press('Enter')
  await expect(page.getByRole('status')).toContainText('Richtig')
  expect(problems).toEqual([])

  await button(page, 'Einheit beenden').click()
  await expect(page.getByRole('heading', { name: 'Hallo Frida' })).toBeVisible()
})

test('what LaLab knows can be changed and deleted', async ({ page }) => {
  await open(page, 'frida', SPEAKING)
  await button(page, 'Fortschritt').click()
  await button(page, 'Was LaLab über dich weiß').click()
  await expect(page.getByRole('listitem')).toHaveCount(2)
  await button(page, 'Ändern: Ein Mensch, der dir wichtig ist').click()
  await expect(page.getByRole('radio', { name: 'hon' })).toBeChecked()
  await page.getByText('han', { exact: true }).click()
  await page.getByLabel('Ein Mensch, der dir wichtig ist').fill('Karl')
  await button(page, 'Antworten').click()
  await expect(page.getByText('Han heter Karl.')).toBeVisible()
  await button(page, 'Löschen: Dein Name').click()
  await expect(page.getByRole('listitem')).toHaveCount(1)
  await button(page, 'Zurück').click()
  await button(page, 'Zurück').click()
  await expect(page.getByRole('heading', { name: 'Hallo frida' })).toBeVisible()
})

test('a question can wait, or not apply at all', async ({ page }) => {
  await open(page, 'frida')
  await page.getByRole('button', { name: /Heute lernen/ }).click()
  await button(page, 'Frag mich später').click()
  await expect(page.getByRole('heading', { name: 'Vem är viktig för dig?' })).toBeVisible()
  await button(page, 'Trifft auf mich nicht zu').click()
  await expect(page.getByText('Schreib das Wort')).toBeVisible()
})
