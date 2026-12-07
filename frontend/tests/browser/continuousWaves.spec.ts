/**
 * DeepProof - Continuous Wave Regression Tests
 *
 * Validates decorative background treatment
 * without accessing the backend.
 */

import {
  expect,
  test,
} from '@playwright/test'

const FRAMES = [
  {
    frame: '07',
    selector: '.onboarding-status-page',
  },
  {
    frame: '11A',
    selector: '.inbox-page',
  },
  {
    frame: '11C',
    selector: '.inbox-page',
  },
  {
    frame: '11D',
    selector: '.inbox-page',
  },
  {
    frame: '12',
    selector: '.sender-review-page',
  },
  {
    frame: '14A',
    selector: '.verification-result-page',
  },
  {
    frame: '14B',
    selector: '.verification-result-page',
  },
  {
    frame: '14D',
    selector: '.verification-result-page',
  },
  {
    frame: '16C',
    selector: '.circle-rules-page',
  },
  {
    frame: '18',
    selector: '.profile-page',
  },
] as const

for (const item of FRAMES) {
  test.describe(
    `Frame ${item.frame} continuous waves`,
    () => {
      test(
        'retains the original decorative SVG',
        async ({ page }) => {
          await page.goto(
            `/preview.html?frame=${item.frame}`,
          )

          const content =
            page.locator(item.selector)

          await expect(content)
            .toBeVisible()

          const waves =
            content.locator(
              '.dp-background-waves',
            )

          await expect(waves)
            .toHaveCount(1)

          await expect(
            waves.locator('svg'),
          ).toHaveCount(1)

          await expect(
            waves.locator('svg'),
          ).toHaveAttribute(
            'viewBox',
            '0 0 1440 900',
          )
        },
      )

      test(
        'loads the repeated original artwork',
        async ({ page }) => {
          await page.goto(
            `/preview.html?frame=${item.frame}`,
          )

          const waves =
            page.locator(item.selector)
              .locator(
                '.dp-background-waves',
              )

          await expect(waves)
            .toBeVisible()

          const background =
            await waves.evaluate(
              element => {
                const before =
                  getComputedStyle(
                    element,
                    '::before',
                  )

                const after =
                  getComputedStyle(
                    element,
                    '::after',
                  )

                return {
                  beforeImage:
                    before.backgroundImage,

                  afterImage:
                    after.backgroundImage,

                  beforeTransform:
                    before.transform,

                  beforeMask:
                    before.maskImage,
                }
              },
            )

          expect(
            background.beforeImage,
          ).not.toBe('none')

          expect(
            background.afterImage,
          ).not.toBe('none')

          expect(
            background.beforeTransform,
          ).not.toBe('none')

          expect(
            background.beforeMask,
          ).not.toBe('none')
        },
      )

      test(
        'background remains noninteractive',
        async ({ page }) => {
          await page.goto(
            `/preview.html?frame=${item.frame}`,
          )

          const waves =
            page.locator(item.selector)
              .locator(
                '.dp-background-waves',
              )

          await expect(waves)
            .toHaveAttribute(
              'aria-hidden',
              'true',
            )

          await expect(waves)
            .toHaveCSS(
              'pointer-events',
              'none',
            )
        },
      )

      for (const width of [
        1440,
        1024,
        768,
        390,
        320,
      ]) {
        test(
          `does not overflow at ${width}px`,
          async ({ page }) => {
            await page.setViewportSize({
              width,
              height: 900,
            })

            await page.goto(
              `/preview.html?frame=${item.frame}`,
            )

            await expect(
              page.locator(item.selector),
            ).toBeVisible()

            const dimensions =
              await page.evaluate(
                () => ({
                  documentWidth:
                    document.documentElement
                      .scrollWidth,

                  viewportWidth:
                    document.documentElement
                      .clientWidth,
                }),
              )

            expect(
              dimensions.documentWidth,
            ).toBeLessThanOrEqual(
              dimensions.viewportWidth + 1,
            )
          },
        )
      }
    },
  )
}

// Homepage remains independently styled.

test(
  'preserves the approved Homepage wave layers',
  async ({ page }) => {
    await page.goto(
      '/preview.html?frame=home',
    )

    await expect(
      page.getByRole('heading', {
        level: 1,
        name: 'Verify Requests Before You Act',
      }),
    ).toBeVisible()

    await expect(
      page.locator(
        '.home-wave-system .home-wave-layer',
      ),
    ).toHaveCount(4)
  },
)

// Expanded technical information must not
// cause the decorative background to overflow.

test(
  'expanded verification details preserve background layout',
  async ({ page }) => {
    await page.goto(
      '/preview.html?frame=14A',
    )

    await page.getByRole('button', {
      name: /technical details/i,
    }).click()

    await expect(
      page.getByRole('heading', {
        name: 'Verification information',
      }),
    ).toBeVisible()

    await expect(
      page.locator(
        '.verification-result-page .dp-background-waves',
      ),
    ).toBeVisible()
  },
)

// Confirmation dialogs retain their existing
// functionality over the new background.

for (const item of [
  {
    frame: '12A',
    title: 'Confirm this request?',
  },
  {
    frame: '12B',
    title: 'Reject this request?',
  },
  {
    frame: '18A',
    title: 'Edit Profile',
  },
  {
    frame: '18B',
    title: 'Change Password',
  },
  {
    frame: '18C',
    title: 'Log out?',
  },
]) {
  test(
    `Frame ${item.frame} dialog remains functional`,
    async ({ page }) => {
      await page.goto(
        `/preview.html?frame=${item.frame}`,
      )

      const dialog =
        page.getByRole('dialog', {
          name: item.title,
        })

      await expect(dialog)
        .toBeVisible()

      await page.keyboard.press('Escape')

      await expect(dialog)
        .not.toBeVisible()
    },
  )
}