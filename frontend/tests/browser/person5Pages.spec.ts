/**
 * DeepProof - Person 5 Browser Regression Tests
 *
 * Covers:
 * - Public Homepage
 * - Frame 07: Onboarding Status
 * - Frame 16C: Verification Rules
 * - Shared footer information dialogs
 *
 * Uses the existing Playwright configuration,
 * browser harness and development previews.
 *
 * These tests validate browser presentation
 * and interaction, not live backend verification.
 */

import {
  test,
  expect,
} from '@playwright/test'

import type {
  Page,
  Locator,
} from '@playwright/test'

// 1. Browser navigation helpers

async function openHomepage(page: Page) {
  await page.goto(
    '/tests/browser/index.html?path=%2F&signedOut=true',
  )

  await expect(
    page.getByRole('heading', {
      level: 1,
      name: 'Verify Requests Before You Act',
    }),
  ).toBeVisible()

  await page.evaluate(async () => {
    await document.fonts.ready
  })
}

async function openOnboarding(page: Page) {
  await page.goto(
    '/preview.html?frame=07',
  )

  await expect(
    page.getByRole('heading', {
      name: 'Onboarding Status',
      exact: true,
    }),
  ).toBeVisible()

  await page.evaluate(async () => {
    await document.fonts.ready
  })
}

async function openCircleRules(page: Page) {
  await page.goto(
    '/tests/browser/index.html?path=%2Fcircle%2Frules',
  )

  await expect(
    page.getByRole('heading', {
      name: 'Verification Rules',
      exact: true,
    }),
  ).toBeVisible()

  await page.evaluate(async () => {
    await document.fonts.ready
  })
}

// 2. Browser measurement helpers

async function expectNoOverflow(page: Page) {
  const dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    document: document.documentElement.scrollWidth,
  }))

  expect(dimensions.document)
    .toBeLessThanOrEqual(dimensions.viewport + 1)
}

async function getDimensions(locator: Locator) {
  const box = await locator.boundingBox()

  if (!box) {
    throw new Error(
      'Expected visible element dimensions.',
    )
  }

  return box
}

function expectSimilar(
  first: number,
  second: number,
  tolerance = 2,
) {
  expect(
    Math.abs(first - second),
  ).toBeLessThanOrEqual(tolerance)
}

function technicalButton(
  page: Page,
  title: string,
) {
  return page.getByRole('button', {
    name: `Technical details: ${title}`,
    exact: true,
  })
}

async function technicalContent(
  page: Page,
  button: Locator,
) {
  const id = await button.getAttribute(
    'aria-controls',
  )

  if (!id) {
    throw new Error(
      'Technical details control is missing aria-controls.',
    )
  }

  return page.locator(
    `[id="${id}"]`,
  )
}

// 3. Desktop Homepage

test.describe('Person 5 Homepage desktop', () => {
  test.use({
    viewport: {
      width: 1440,
      height: 900,
    },
  })

  test('renders the complete public Homepage', async ({
    page,
  }) => {
    await openHomepage(page)

    await expect(
      page.getByRole('heading', {
        name: 'How It Works',
        exact: true,
      }),
    ).toBeVisible()

    await expect(
      page.getByRole('heading', {
        name: 'Why DeepProof?',
        exact: true,
      }),
    ).toBeVisible()

    await expect(
      page.getByRole('heading', {
        name: 'Verify Before You Act',
        exact: true,
      }),
    ).toBeVisible()

    await expect(
      page.locator('.home-step-card'),
    ).toHaveCount(3)

    await expect(
      page.locator('.home-feature-card'),
    ).toHaveCount(4)

    await expect(
      page.getByRole('contentinfo'),
    ).toBeVisible()
  })

  test('has three equal-width collapsed cards', async ({
    page,
  }) => {
    await openHomepage(page)

    const cards = page.locator(
      '.home-step-card',
    )

    await expect(cards).toHaveCount(3)

    const first = await getDimensions(
      cards.nth(0),
    )

    const second = await getDimensions(
      cards.nth(1),
    )

    const third = await getDimensions(
      cards.nth(2),
    )

    expectSimilar(
      first.width,
      second.width,
    )

    expectSimilar(
      first.width,
      third.width,
    )
  })

  test('has three equal-height collapsed cards', async ({
    page,
  }) => {
    await openHomepage(page)

    const cards = page.locator(
      '.home-step-card',
    )

    const first = await getDimensions(
      cards.nth(0),
    )

    const second = await getDimensions(
      cards.nth(1),
    )

    const third = await getDimensions(
      cards.nth(2),
    )

    expectSimilar(
      first.height,
      second.height,
    )

    expectSimilar(
      first.height,
      third.height,
    )
  })

  test('aligns collapsed technical controls', async ({
    page,
  }) => {
    await openHomepage(page)

    const buttons = page.locator(
      '.home-technical-button',
    )

    await expect(buttons).toHaveCount(3)

    const first = await getDimensions(
      buttons.nth(0),
    )

    const second = await getDimensions(
      buttons.nth(1),
    )

    const third = await getDimensions(
      buttons.nth(2),
    )

    expectSimilar(
      first.y,
      second.y,
    )

    expectSimilar(
      first.y,
      third.y,
    )

    expectSimilar(
      first.height,
      second.height,
    )

    expectSimilar(
      first.width,
      third.width,
    )
  })

  test('keeps all technical explanations collapsed initially', async ({
    page,
  }) => {
    await openHomepage(page)

    for (const title of [
      'Create a Request',
      'Get a Response',
      'Check the Result',
    ]) {
      const button = technicalButton(
        page,
        title,
      )

      await expect(button).toHaveAttribute(
        'aria-expanded',
        'false',
      )

      const content =
        await technicalContent(
          page,
          button,
        )

      await expect(content).toBeHidden()
    }
  })

  test('expands only the selected card', async ({
    page,
  }) => {
    await openHomepage(page)

    const first = technicalButton(
      page,
      'Create a Request',
    )

    const second = technicalButton(
      page,
      'Get a Response',
    )

    const third = technicalButton(
      page,
      'Check the Result',
    )

    await second.click()

    await expect(second).toHaveAttribute(
      'aria-expanded',
      'true',
    )

    await expect(first).toHaveAttribute(
      'aria-expanded',
      'false',
    )

    await expect(third).toHaveAttribute(
      'aria-expanded',
      'false',
    )

    const content =
      await technicalContent(
        page,
        second,
      )

    await expect(content).toBeVisible()

    await expect(content).toContainText(
      'Midnight',
    )
  })

  test('keeps the technical button position stable during expansion', async ({
    page,
  }) => {
    await openHomepage(page)

    const card = page.locator(
      '.home-step-card',
    ).first()

    const button = technicalButton(
      page,
      'Create a Request',
    )

    await button.scrollIntoViewIfNeeded()

    const cardBefore =
      await getDimensions(card)

    const buttonBefore =
      await getDimensions(button)

    await button.click()

    await expect(button).toHaveAttribute(
      'aria-expanded',
      'true',
    )

    const cardAfter =
      await getDimensions(card)

    const buttonAfter =
      await getDimensions(button)

    expectSimilar(
      buttonBefore.y - cardBefore.y,
      buttonAfter.y - cardAfter.y,
    )

    expectSimilar(
      buttonBefore.x - cardBefore.x,
      buttonAfter.x - cardAfter.x,
    )

    expect(cardAfter.height)
      .toBeGreaterThan(cardBefore.height)
  })

  test('does not resize unrelated cards when one expands', async ({
    page,
  }) => {
    await openHomepage(page)

    const cards = page.locator(
      '.home-step-card',
    )

    const secondBefore =
      await getDimensions(
        cards.nth(1),
      )

    const thirdBefore =
      await getDimensions(
        cards.nth(2),
      )

    await technicalButton(
      page,
      'Create a Request',
    ).click()

    const secondAfter =
      await getDimensions(
        cards.nth(1),
      )

    const thirdAfter =
      await getDimensions(
        cards.nth(2),
      )

    expectSimilar(
      secondBefore.height,
      secondAfter.height,
    )

    expectSimilar(
      thirdBefore.height,
      thirdAfter.height,
    )
  })

  test('restores the collapsed card height', async ({
    page,
  }) => {
    await openHomepage(page)

    const card = page.locator(
      '.home-step-card',
    ).first()

    const button = technicalButton(
      page,
      'Create a Request',
    )

    const before =
      await getDimensions(card)

    await button.click()

    await expect(button).toHaveAttribute(
      'aria-expanded',
      'true',
    )

    await button.click()

    await expect(button).toHaveAttribute(
      'aria-expanded',
      'false',
    )

    const after =
      await getDimensions(card)

    expectSimilar(
      before.height,
      after.height,
    )
  })

  test('supports keyboard expansion and collapse', async ({
    page,
  }) => {
    await openHomepage(page)

    const button = technicalButton(
      page,
      'Check the Result',
    )

    await button.focus()

    await expect(button).toBeFocused()

    await page.keyboard.press('Enter')

    await expect(button).toHaveAttribute(
      'aria-expanded',
      'true',
    )

    await page.keyboard.press('Space')

    await expect(button).toHaveAttribute(
      'aria-expanded',
      'false',
    )
  })

  test('preserves confirmed public navigation destinations', async ({
    page,
  }) => {
    await openHomepage(page)

    const getStarted = page.getByRole(
      'link',
      {
        name: 'Get Started',
        exact: true,
      },
    )

    await expect(getStarted).toHaveCount(3)

    for (const link of await getStarted.all()) {
      await expect(link).toHaveAttribute(
        'href',
        '/signup',
      )
    }

    await expect(
      page.getByRole('link', {
        name: 'Log in',
        exact: true,
      }),
    ).toHaveAttribute(
      'href',
      '/login',
    )
  })

  test('has no horizontal document overflow', async ({
    page,
  }) => {
    await openHomepage(page)

    await expectNoOverflow(page)
  })
})

// 4. Responsive Homepage

for (const width of [
  1024,
  768,
  430,
  390,
  360,
  320,
]) {
  test(`Homepage responsive layout at ${width}px`, async ({
    page,
  }) => {
    await page.setViewportSize({
      width,
      height: 844,
    })

    await openHomepage(page)

    await expectNoOverflow(page)

    const navigation = page.locator(
      '.home-nav',
    )

    const signup = navigation.getByRole(
      'link',
      {
        name: 'Get Started',
      },
    )

    await expect(signup).toBeVisible()

    await expect(
      navigation.getByRole('link', {
        name: 'Log in',
      }),
    ).toBeVisible()

    const navBox =
      await getDimensions(navigation)

    const signupBox =
      await getDimensions(signup)

    expect(signupBox.x)
      .toBeGreaterThanOrEqual(navBox.x)

    expect(
      signupBox.x + signupBox.width,
    ).toBeLessThanOrEqual(
      navBox.x + navBox.width + 1,
    )

    if (width <= 760) {
      const cards = page.locator(
        '.home-step-card',
      )

      const first = await getDimensions(
        cards.nth(0),
      )

      const second = await getDimensions(
        cards.nth(1),
      )

      const third = await getDimensions(
        cards.nth(2),
      )

      expectSimilar(
        first.width,
        second.width,
      )

      expectSimilar(
        second.width,
        third.width,
      )

      expectSimilar(
        first.x,
        second.x,
      )

      expectSimilar(
        second.x,
        third.x,
      )

      expect(second.y)
        .toBeGreaterThanOrEqual(
          first.y + first.height,
        )

      expect(third.y)
        .toBeGreaterThanOrEqual(
          second.y + second.height,
        )
    }
  })
}

test('mobile technical content expands without overflow', async ({
  page,
}) => {
  await page.setViewportSize({
    width: 390,
    height: 844,
  })

  await openHomepage(page)

  const button = technicalButton(
    page,
    'Get a Response',
  )

  await button.click()

  await expect(button).toHaveAttribute(
    'aria-expanded',
    'true',
  )

  const content =
    await technicalContent(
      page,
      button,
    )

  await expect(content).toBeVisible()

  await expectNoOverflow(page)
})

// 5. Frame 07 - Onboarding Status

test.describe('Person 5 Onboarding Status', () => {
  test('renders all four status cards', async ({
    page,
  }) => {
    await openOnboarding(page)

    for (const title of [
      'Membership',
      'Device',
      'Corroboration Credential',
      'Access Restrictions',
    ]) {
      await expect(
        page.getByRole('heading', {
          name: title,
          exact: true,
        }),
      ).toBeVisible()
    }
  })

  test('preserves the 480px desktop content maximum', async ({
    page,
  }) => {
    await page.setViewportSize({
      width: 1440,
      height: 900,
    })

    await openOnboarding(page)

    const content =
      await getDimensions(
        page.locator(
          '.onboarding-status-content',
        ),
      )

    expect(content.width)
      .toBeLessThanOrEqual(481)
  })

  test('does not grant dashboard access to a pending example account', async ({
    page,
  }) => {
    await openOnboarding(page)

    await expect(
      page.getByRole('button', {
        name: 'Continue to Dashboard',
      }),
    ).toBeDisabled()
  })

  test('does not expose an unsupported credential retry action', async ({
    page,
  }) => {
    await openOnboarding(page)

    await expect(
      page.getByRole('button', {
        name: 'Retry Provisioning',
      }),
    ).toHaveCount(0)
  })

  for (const width of [
    430,
    390,
    320,
  ]) {
    test(`Onboarding Status mobile layout at ${width}px`, async ({
      page,
    }) => {
      await page.setViewportSize({
        width,
        height: 844,
      })

      await openOnboarding(page)

      await expectNoOverflow(page)

      const content =
        await getDimensions(
          page.locator(
            '.onboarding-status-content',
          ),
        )

      const refresh =
        await getDimensions(
          page.getByRole('button', {
            name: 'Refresh Status',
          }),
        )

      const continueButton =
        await getDimensions(
          page.getByRole('button', {
            name: 'Continue to Dashboard',
          }),
        )

      expectSimilar(
        refresh.width,
        content.width,
      )

      expectSimilar(
        continueButton.width,
        content.width,
      )

      expect(refresh.height)
        .toBeGreaterThanOrEqual(43)

      expect(continueButton.height)
        .toBeGreaterThanOrEqual(43)
    })
  }
})

// 6. Frame 16C - Verification Rules

test.describe('Person 5 Verification Rules', () => {
  test('preserves the read-only policy presentation', async ({
    page,
  }) => {
    await openCircleRules(page)

    await expect(
      page.getByRole('heading', {
        name: 'Circle Management',
      }),
    ).toBeVisible()

    await expect(
      page.getByRole('status'),
    ).toContainText(
      'About these verification rules',
    )

    await expect(
      page.getByRole('textbox'),
    ).toHaveCount(0)

    await expect(
      page.getByRole('button', {
        name: /save/i,
      }),
    ).toHaveCount(0)
  })

  test('preserves the desktop form maximum width', async ({
    page,
  }) => {
    await page.setViewportSize({
      width: 1440,
      height: 900,
    })

    await openCircleRules(page)

    const content =
      await getDimensions(
        page.locator(
          '.circle-rules-content',
        ),
      )

    expect(content.width)
      .toBeLessThanOrEqual(961)
  })

  test('preserves the minimum read-only field height', async ({
    page,
  }) => {
    await openCircleRules(page)

    const fields = page.locator(
      '.circle-rule-value',
    )

    expect(await fields.count())
      .toBeGreaterThan(0)

    for (const field of await fields.all()) {
      const box =
        await getDimensions(field)

      expect(box.height)
        .toBeGreaterThanOrEqual(47)
    }
  })

  test('uses two policy field columns on desktop', async ({
    page,
  }) => {
    await page.setViewportSize({
      width: 1440,
      height: 900,
    })

    await openCircleRules(page)

    const grid = page.locator(
      '.circle-rules-grid',
    ).first()

    const fields = grid.locator(
      '.circle-rule-field',
    )

    const first =
      await getDimensions(
        fields.nth(0),
      )

    const second =
      await getDimensions(
        fields.nth(1),
      )

    expectSimilar(
      first.y,
      second.y,
    )

    expect(second.x)
      .toBeGreaterThan(first.x)

    expectSimilar(
      first.width,
      second.width,
    )

    expectSimilar(
      second.x - first.x - first.width,
      48,
    )
  })

  test('displays the verification-specific privacy explanation', async ({
    page,
  }) => {
    await openCircleRules(page)

    await expect(
      page.getByRole('heading', {
        name: 'Privacy During Verification',
      }),
    ).toBeVisible()

    await expect(
      page.getByText(
        /without revealing private credential information/i,
      ),
    ).toBeVisible()
  })

  for (const width of [
    430,
    390,
    320,
  ]) {
    test(`Verification Rules mobile layout at ${width}px`, async ({
      page,
    }) => {
      await page.setViewportSize({
        width,
        height: 844,
      })

      await openCircleRules(page)

      await expectNoOverflow(page)

      const fields = page.locator(
        '.circle-rules-grid',
      ).first().locator(
        '.circle-rule-field',
      )

      const first =
        await getDimensions(
          fields.nth(0),
        )

      const second =
        await getDimensions(
          fields.nth(1),
        )

      expectSimilar(
        first.x,
        second.x,
      )

      expectSimilar(
        first.width,
        second.width,
      )

      expect(second.y)
        .toBeGreaterThanOrEqual(
          first.y + first.height,
        )

      await expect(
        page.getByRole('navigation', {
          name: 'Circle management',
        }),
      ).toBeVisible()
    })
  }
})

// 7. Shared footer information dialogs

const screenOpeners = [
  {
    name: 'Homepage',
    open: openHomepage,
  },
  {
    name: 'Onboarding Status',
    open: openOnboarding,
  },
  {
    name: 'Verification Rules',
    open: openCircleRules,
  },
]

for (const screen of screenOpeners) {
  test(`${screen.name} opens and closes Privacy`, async ({
    page,
  }) => {
    await screen.open(page)

    const footer =
      page.getByRole('contentinfo')

    await footer.getByRole('button', {
      name: 'Privacy',
      exact: true,
    }).click()

    const dialog = page.getByRole(
      'dialog',
      {
        name: 'Privacy',
        exact: true,
      },
    )

    await expect(dialog).toBeVisible()

    await page.keyboard.press('Escape')

    await expect(dialog).toBeHidden()
  })

  test(`${screen.name} opens and closes Terms`, async ({
    page,
  }) => {
    await screen.open(page)

    const footer =
      page.getByRole('contentinfo')

    await footer.getByRole('button', {
      name: 'Terms',
      exact: true,
    }).click()

    const dialog = page.getByRole(
      'dialog',
      {
        name: 'Terms of Use',
        exact: true,
      },
    )

    await expect(dialog).toBeVisible()

    await dialog.getByRole('button', {
      name: 'Close dialog',
    }).click()

    await expect(dialog).toBeHidden()
  })

  test(`${screen.name} renders without uncaught browser errors`, async ({
    page,
  }) => {
    const errors: string[] = []

    page.on('pageerror', error => {
      errors.push(error.message)
    })

    await screen.open(page)

    await expect(
      page.getByRole('contentinfo'),
    ).toBeVisible()

    expect(errors).toEqual([])
  })
}

test('shared information dialog fits a narrow mobile screen', async ({
  page,
}) => {
  await page.setViewportSize({
    width: 320,
    height: 640,
  })

  await openHomepage(page)

  await page.getByRole('button', {
    name: 'Privacy',
    exact: true,
  }).click()

  const dialog = page.getByRole(
    'dialog',
    {
      name: 'Privacy',
      exact: true,
    },
  )

  await expect(dialog).toBeVisible()

  const box = await getDimensions(
    dialog,
  )

  expect(box.width)
    .toBeLessThanOrEqual(320)

  expect(box.height)
    .toBeLessThanOrEqual(640)

  expect(box.x)
    .toBeGreaterThanOrEqual(0)

  expect(box.y)
    .toBeGreaterThanOrEqual(0)

  expect(box.x + box.width)
    .toBeLessThanOrEqual(321)

  expect(box.y + box.height)
    .toBeLessThanOrEqual(641)

  await expect(
    dialog.getByRole('button', {
      name: 'Close dialog',
    }),
  ).toBeVisible()
})
