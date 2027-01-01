import type { Page } from '@playwright/test'

export const PROXY_SECRET = 'test-proxy-secret'

/** Opens the app the way the reverse proxy delivers it once somebody has signed in. */
export async function open(page: Page, user: string, address = '/') {
  await page.route('**/*', (route) =>
    route.continue({
      headers: {
        ...route.request().headers(),
        'x-authentik-username': user,
        'x-lalab-proxy-secret': PROXY_SECRET,
      },
    }),
  )
  await page.goto(address)
}

export const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
export const answer = (page: Page) => page.getByLabel('Deine Antwort')
