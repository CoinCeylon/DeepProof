import {
  test,
  expect,
} from '@playwright/test'

import type { Page } from '@playwright/test'

async function openLayout(
  page: Page,
  path = '/dashboard',
) {
  await page.goto(
    `/tests/browser/index.html?path=${encodeURIComponent(path)}`,
  )

  await expect(
    page.getByRole('main'),
  ).toBeVisible()
}

function navigation(page: Page) {
  return page.getByRole('navigation', {
    name: 'Primary navigation',
  })
}

async function expectNoOverflow(page: Page) {
  const overflow = await page.evaluate(() =>
    document.documentElement.scrollWidth >
    window.innerWidth,
  )

  expect(overflow).toBe(false)
}

// 1. Responsive layout at six viewport widths.

for (const width of [
  1440, 1024, 1023, 768, 767, 390, 320, 293, 280,
]) {
  test(`responsive layout at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({
      width,
      height: 900,
    })

    await openLayout(page)

    await expect(
      page.getByRole('banner'),
    ).toBeVisible()

    await expect(
      page.getByRole('heading', {
        name: 'Dashboard',
        exact: true,
      }),
    ).toBeVisible()

    if (width >= 1024) {
      await expect(
        navigation(page),
      ).toBeVisible()

      await expect(
        page.locator('.app-menu-toggle'),
      ).toBeHidden()
    } else {
      await expect(
        navigation(page),
      ).toBeHidden()

      await expect(
        page.getByRole('button', {
          name: 'Open navigation',
        }),
      ).toBeVisible()

      await page.getByRole('button', {
        name: 'Open navigation',
      }).click()

      await expect(
        navigation(page),
      ).toBeVisible()

      await expectNoOverflow(page)
    }

    await expectNoOverflow(page)
  })
}

// 2. Primary navigation.

const destinations = [
  ['Dashboard', 'Dashboard'],
  ['My Requests', 'My Requests'],
  ['Inbox', 'Inbox'],
  ['Circle', 'Circle Management'],
  ['Receipts', 'My Receipts'],
  ['Profile', 'Profile and Settings'],
] as const

for (const [label, heading] of destinations) {
  test(`desktop navigation: ${label}`, async ({
    page,
  }) => {
    await page.setViewportSize({
      width: 1440,
      height: 900,
    })

    await openLayout(
      page,
      label === 'Dashboard'
        ? '/requests'
        : '/dashboard',
    )

    const link =
      label === 'Profile'
        ? page.getByRole('link', {
            name: 'Open profile and settings',
          })
        : navigation(page).getByRole('link', {
            name: label,
            exact: true,
          })

    await link.click()

    await expect(
      page.getByRole('heading', {
        name: heading,
        exact: true,
      }),
    ).toBeVisible()

    if (label === 'Circle') {
      await expect(
        page.getByRole('heading', {
          name: 'Browser Test Family',
          exact: true,
        }),
      ).toBeVisible()

      await expect(
        page.getByRole('heading', {
          name: 'Browser Test Member',
          exact: true,
        }),
      ).toBeVisible()

      await expect(
        page.getByText(
          'Please select an authenticated session.',
          { exact: true },
        ),
      ).toHaveCount(0)
    }

    await expect(link).toHaveAttribute(
      'aria-current',
      'page',
    )
  })
}

// 3. Nested route navigation.

const nestedRoutes = [
  ['/requests/req_test', 'My Requests'],
  ['/inbox/direct/ch_test', 'Inbox'],
  ['/inbox/corroboration/req_test', 'Inbox'],
  ['/circle/devices', 'Circle'],
  ['/circle/rules', 'Circle'],
  ['/receipts/verify', 'Receipts'],
] as const

for (const [path, label] of nestedRoutes) {
  test(`active parent at ${path}`, async ({
    page,
  }) => {
    await page.setViewportSize({
      width: 1440,
      height: 900,
    })

    await openLayout(page, path)

    await expect(
      navigation(page).getByRole('link', {
        name: label,
        exact: true,
      }),
    ).toHaveAttribute('aria-current', 'page')

    await expect(
      navigation(page).locator(
        '[aria-current="page"]',
      ),
    ).toHaveCount(1)
  })
}

// 4. Mobile interaction.

test.describe('Mobile navigation', () => {
  test.use({
    viewport: {
      width: 390,
      height: 844,
    },
  })

  test('opens and closes navigation', async ({
    page,
  }) => {
    await openLayout(page)

    const toggle =
      page.locator('.app-menu-toggle')

    await expect(toggle).toHaveAttribute(
      'aria-expanded',
      'false',
    )

    await toggle.click()

    await expect(
      navigation(page),
    ).toBeVisible()

    await expect(toggle).toHaveAttribute(
      'aria-expanded',
      'true',
    )

    await toggle.click()

    await expect(
      navigation(page),
    ).toBeHidden()
  })

  test('closes after selecting a destination', async ({
    page,
  }) => {
    await openLayout(page)

    await page.getByRole('button', {
      name: 'Open navigation',
    }).click()

    await navigation(page).getByRole('link', {
      name: 'My Requests',
      exact: true,
    }).click()

    await expect(
      page.getByRole('heading', {
        name: 'My Requests',
        exact: true,
      }),
    ).toBeVisible()

    await expect(
      navigation(page),
    ).toBeHidden()
  })

  test('Escape restores keyboard focus', async ({
    page,
  }) => {
    await openLayout(page)

    const toggle =
      page.locator('.app-menu-toggle')

    await toggle.click()

    await navigation(page).getByRole('link', {
      name: 'Inbox',
      exact: true,
    }).focus()

    await page.keyboard.press('Escape')

    await expect(
      navigation(page),
    ).toBeHidden()

    await expect(toggle).toBeFocused()
  })

  test('skip link focuses main content', async ({
    page,
  }) => {
    await openLayout(page)

    const skipLink = page.getByRole('link', {
      name: 'Skip to main content',
    })

    await skipLink.focus()

    await page.keyboard.press('Enter')

    await expect(
      page.getByRole('main'),
    ).toBeFocused()
  })

  test('closed navigation is excluded from tab order', async ({
    page,
  }) => {
    await openLayout(page)

    await page.getByRole('link', {
      name: 'Skip to main content',
    }).focus()

    await page.keyboard.press('Tab')

    await expect(
      page.getByRole('link', {
        name: 'DeepProof',
        exact: true,
      }),
    ).toBeFocused()

    await page.keyboard.press('Tab')

    await expect(
      page.locator('.app-menu-toggle'),
    ).toBeFocused()

    await page.keyboard.press('Tab')

    await expect(
      page.getByRole('link', {
        name: 'Open profile and settings',
      }),
    ).toBeFocused()
  })

  test('open navigation is keyboard accessible', async ({
    page,
  }) => {
    await openLayout(page)

    const toggle =
      page.locator('.app-menu-toggle')

    await toggle.focus()

    await page.keyboard.press('Enter')

    await expect(
      navigation(page),
    ).toBeVisible()

    await page.keyboard.press('Tab')

    await expect(
      navigation(page).getByRole('link', {
        name: 'Dashboard',
        exact: true,
      }),
    ).toBeFocused()
  })
})

// 5. Protected layout and runtime stability.

test('signed-out users cannot access protected layout', async ({
  page,
}) => {
  await page.goto(
    '/tests/browser/index.html?signedOut=true',
  )

  await expect(
    page.getByRole('heading', {
      name: 'Welcome to DeepProof',
    }),
  ).toBeVisible()

  await expect(
    page.locator('[data-layout="protected"]'),
  ).toHaveCount(0)

  await expect(
    navigation(page),
  ).toHaveCount(0)

  await expect(
    page.getByRole('heading', {
      name: 'Dashboard',
      exact: true,
    }),
  ).toHaveCount(0)

  await expect(
    page.locator('#app-main-content'),
  ).toHaveCount(0)
})

test('layout renders without uncaught browser errors', async ({
  page,
}) => {
  const errors: string[] = []

  page.on('pageerror', (error) => {
    errors.push(error.message)
  })

  await page.setViewportSize({
    width: 1440,
    height: 900,
  })

  await openLayout(page)

  await navigation(page).getByRole('link', {
    name: 'Inbox',
    exact: true,
  }).click()

  await expect(
    page.getByRole('heading', {
      name: 'Inbox',
      exact: true,
    }),
  ).toBeVisible()

  expect(errors).toEqual([])
})


test.describe('Wireframe-aligned desktop layout', () => {
  test.use({
    viewport: { width: 1440, height: 900 },
  })

  test('renders horizontal navigation inside the header', async ({
    page,
  }) => {
    await openLayout(page)

    const header = page.getByRole('banner')

    await expect(
      header.getByRole('navigation', {
        name: 'Primary navigation',
      }),
    ).toBeVisible()

    const links = navigation(page).getByRole('link')

    await expect(links).toHaveCount(5)

    const positions = await links.evaluateAll(
      (elements) =>
        elements.map((element) => {
          const rect = element.getBoundingClientRect()

          return {
            x: rect.x,
            y: rect.y,
          }
        }),
    )

    const first = positions[0]

    if (!first) {
      throw new Error('Navigation links are missing.')
    }

    for (const position of positions) {
      expect(Math.abs(position.y - first.y))
        .toBeLessThanOrEqual(2)
    }

    for (let i = 1; i < positions.length; i++) {
      const current = positions[i]
      const previous = positions[i - 1]

      if (!current || !previous) {
        throw new Error('Navigation position missing.')
      }

      expect(current.x).toBeGreaterThan(previous.x)
    }
  })

  test('renders a visible and successfully loaded brand logo', async ({
    page,
  }) => {
    await openLayout(page)

    const logo = page.getByRole('banner')
      .getByRole('link', { name: 'DeepProof' })
      .locator('img')

    await expect(logo).toBeVisible()

    await expect.poll(
      () => logo.evaluate(
        (image: HTMLImageElement) =>
          image.complete && image.naturalWidth > 0,
      ),
    ).toBe(true)
  })

  test('renders the footer below main content', async ({
    page,
  }) => {
    await openLayout(page)

    const main = await page.getByRole('main')
      .boundingBox()

    const footer = page.getByRole('contentinfo')

    await expect(footer).toBeVisible()

    const footerBox = await footer.boundingBox()

    if (!main || !footerBox) {
      throw new Error('Layout dimensions unavailable.')
    }

    expect(footerBox.y)
      .toBeGreaterThanOrEqual(main.y + main.height - 1)
  })

  test('does not render a sidebar', async ({ page }) => {
    await openLayout(page)

    await expect(
      page.locator('.app-sidebar, #app-sidebar-container'),
    ).toHaveCount(0)
  })

  test('renders an underline for the active navigation link', async ({
    page,
  }) => {
    await openLayout(page)

    const active = navigation(page).locator(
      '[aria-current="page"]',
    )

    await expect(active).toHaveCount(1)

    const underlineHeight = await active.evaluate(
      (element) =>
        parseFloat(
          getComputedStyle(element, '::after').height,
        ),
    )

    expect(underlineHeight).toBeGreaterThan(0)
  })
})

test.describe('Additional mobile accessibility', () => {
  test.use({
    viewport: { width: 390, height: 844 },
  })

  test('moves focus to main content after navigation', async ({
    page,
  }) => {
    await openLayout(page)

    await page.getByRole('button', {
      name: 'Open navigation',
    }).click()

    await navigation(page).getByRole('link', {
      name: 'My Requests',
    }).click()

    await expect(navigation(page)).toBeHidden()
    await expect(page.getByRole('main')).toBeFocused()
  })

  test('expands navigation below the brand row', async ({
    page,
  }) => {
    await openLayout(page)

    await page.getByRole('button', {
      name: 'Open navigation',
    }).click()

    const brand = await page.getByRole('link', {
      name: 'DeepProof',
    }).boundingBox()

    const nav = await navigation(page).boundingBox()

    if (!brand || !nav) {
      throw new Error('Navigation dimensions unavailable.')
    }

    expect(nav.y)
      .toBeGreaterThanOrEqual(brand.y + brand.height - 1)

    await expectNoOverflow(page)
  })
})


test.describe('DeepProof design system', () => {
  test.use({
    viewport: { width: 1440, height: 900 },
  })

  test('loads locally hosted application fonts', async ({
    page,
  }) => {
    await openLayout(page)

    const fonts = await page.evaluate(async () => {
      const bodyFaces = await document.fonts.load(
        '400 16px "Inter Variable"',
        'DeepProof',
      )

      const headingFaces = await document.fonts.load(
        '700 32px "Space Grotesk Variable"',
        'Dashboard',
      )

      return {
        bodyLoaded: bodyFaces.some(
          (face) => face.status === 'loaded',
        ),
        headingLoaded: headingFaces.some(
          (face) => face.status === 'loaded',
        ),
      }
    })

    expect(fonts.bodyLoaded).toBe(true)
    expect(fonts.headingLoaded).toBe(true)
  })

  test('applies Inter to application text', async ({
    page,
  }) => {
    await openLayout(page)

    const font = await page.locator('body').evaluate(
      (element) => getComputedStyle(element).fontFamily,
    )

    expect(font).toContain('Inter Variable')
  })

  test('applies Space Grotesk to headings', async ({
    page,
  }) => {
    await openLayout(page)

    const font = await page.getByRole('heading', {
      name: 'Dashboard',
      exact: true,
    }).evaluate(
      (element) => getComputedStyle(element).fontFamily,
    )

    expect(font).toContain('Space Grotesk Variable')
  })

  test('applies the shared page background', async ({
    page,
  }) => {
    await openLayout(page)

    const shell = page.locator('.app-shell')

    await expect(shell).toHaveClass(
      /dp-dashboard-theme/,
    )

    await expect(shell).toHaveCSS(
      'color-scheme',
      'dark',
    )

    await expect(shell).toHaveCSS(
      'background-color',
      'rgba(0, 0, 0, 0)',
    )

    const waves = shell.locator(
      '.dp-dashboard-background-waves',
    )

    await expect(waves).toHaveCount(1)
    await expect(waves).toBeVisible()
    await expect(waves).toHaveCSS('position', 'fixed')

    const pageToken = await shell.evaluate(
      element => getComputedStyle(element)
        .getPropertyValue('--dp-bg-page')
        .trim(),
    )

    expect(pageToken.toLowerCase())
      .toBe('#080f20')

    const image = await waves.evaluate(
      element => getComputedStyle(element).backgroundImage,
    )

    expect(image).toContain('linear-gradient')
    expect(image).toContain('rgb(20, 19, 46)')
    expect(image).toContain('rgb(11, 20, 40)')
    expect(image).toContain('rgb(6, 19, 35)')

    await expect(
      waves.locator('svg'),
    ).toHaveCount(1)
  })

  test('applies the shared active navigation colour', async ({
    page,
  }) => {
    await openLayout(page)

    await expect(
      navigation(page).locator('[aria-current="page"]'),
    ).toHaveCSS(
      'color',
      'rgb(196, 181, 253)',
    )
  })

  test('respects reduced motion preferences', async ({
    page,
  }) => {
    await page.emulateMedia({
      reducedMotion: 'reduce',
    })

    await openLayout(page)

    const duration = await page.evaluate(() =>
      getComputedStyle(document.documentElement)
        .getPropertyValue('--dp-duration-fast')
        .trim(),
    )

    expect(duration).toBe('0ms')
  })

  test('maintains accessible text contrast', async ({
    page,
  }) => {
    await openLayout(page)

    const results = await page.evaluate(() => {
      const style = getComputedStyle(
        document.documentElement,
      )

      function luminance(hex: string) {
        const value = hex.trim().replace('#', '')

        const channels = [
          value.slice(0, 2),
          value.slice(2, 4),
          value.slice(4, 6),
        ].map((channel) => {
          const n = parseInt(channel, 16) / 255

          return n <= 0.04045
            ? n / 12.92
            : Math.pow((n + 0.055) / 1.055, 2.4)
        })

        return (
          0.2126 * (channels[0] ?? 0) +
          0.7152 * (channels[1] ?? 0) +
          0.0722 * (channels[2] ?? 0)
        )
      }

      const pairs = [
        ['--dp-text-primary', '--dp-bg-page'],
        ['--dp-text-secondary', '--dp-bg-surface'],
        ['--dp-text-muted', '--dp-bg-page'],
        ['--dp-text-inverse', '--dp-action-primary'],
        ['--dp-authorised-text', '--dp-authorised-bg'],
        ['--dp-rejected-text', '--dp-rejected-bg'],
        ['--dp-not-authorised-text', '--dp-not-authorised-bg'],
        ['--dp-unverified-text', '--dp-unverified-bg'],
        ['--dp-pending-text', '--dp-pending-bg'],
        ['--dp-cancelled-text', '--dp-cancelled-bg'],
      ]

      return pairs.map(([foreground, background]) => {
        const a = luminance(
          style.getPropertyValue(foreground!),
        )

        const b = luminance(
          style.getPropertyValue(background!),
        )

        return {
          foreground,
          background,
          ratio:
            (Math.max(a, b) + 0.05) /
            (Math.min(a, b) + 0.05),
        }
      })
    })

    for (const result of results) {
      expect(
        result.ratio,
        `${result.foreground} on ${result.background}`,
      ).toBeGreaterThanOrEqual(4.5)
    }
  })
})

test('extra-small header controls remain inside the viewport', async ({
  page,
}) => {
  await page.setViewportSize({
    width: 293,
    height: 608,
  })

  await openLayout(page)

  const controls = [
    page.getByRole('link', { name: 'DeepProof' }),
    page.getByRole('button', { name: 'Open navigation' }),
    page.getByRole('link', {
      name: 'Open profile and settings',
    }),
  ]

  for (const control of controls) {
    await expect(control).toBeVisible()

    const bounds = await control.boundingBox()

    if (!bounds) {
      throw new Error('Header control bounds unavailable.')
    }

    expect(bounds.x).toBeGreaterThanOrEqual(0)

    expect(bounds.x + bounds.width)
      .toBeLessThanOrEqual(293)
  }

  await expectNoOverflow(page)
})
