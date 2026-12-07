/**
 * DeepProof - Sender Review Browser Tests
 *
 * Frames 12, 12A and 12B.
 *
 * Independent frontend presentation.
 */

import {
  expect,
  test,
} from '@playwright/test'

import type { Page } from '@playwright/test'

// 1. Preview navigation

async function openReview(
  page: Page,

  frame: '12' | '12A' | '12B' =
    '12',
) {
  await page.goto(
    `/preview.html?frame=${frame}`,
  )

  await expect(
    page.locator('.sender-review-page'),
  ).toBeVisible()

  await expect(
    page.locator('#sender-review-heading'),
  ).toHaveText('Review Request')

  if (frame === '12A') {
    await expect(
      page.getByRole('dialog', {
        name: 'Confirm this request?',
      }),
    ).toBeVisible()
  }

  if (frame === '12B') {
    await expect(
      page.getByRole('dialog', {
        name: 'Reject this request?',
      }),
    ).toBeVisible()
  }
}

// 2. Responsive overflow check

async function expectNoOverflow(
  page: Page,
) {
  const dimensions =
    await page.evaluate(() => ({
      viewport:
        document.documentElement.clientWidth,

      document:
        document.documentElement.scrollWidth,
    }))

  expect(
    dimensions.document,
  ).toBeLessThanOrEqual(
    dimensions.viewport + 1,
  )
}

// 3. Sender Review presentation

test.describe(
  'Frame 12 - Sender Review',
  () => {
    test(
      'renders the correct page',
      async ({ page }) => {
        await openReview(page)

        await expect(
          page.getByRole('heading', {
            name: 'Review Request',
            level: 1,
          }),
        ).toBeVisible()
      },
    )

    test(
      'shows the locked request details',
      async ({ page }) => {
        await openReview(page)

        await expect(
          page.getByText(
            'Locked request',
            { exact: true },
          ),
        ).toBeVisible()

        await expect(
          page.getByText(
            'USD 4,850.00',
            { exact: true },
          ),
        ).toBeVisible()

        await expect(
          page.getByText(
            'Northbridge Supplies',
            { exact: true },
          ),
        ).toBeVisible()
      },
    )

    test(
      'displays device and countdown information',
      async ({ page }) => {
        await openReview(page)

        await expect(
          page.getByRole('heading', {
            name: 'Response Device',
          }),
        ).toBeVisible()

        await expect(
          page.getByRole('heading', {
            name: 'Time Remaining',
          }),
        ).toBeVisible()

        await expect(
          page.locator('.sender-countdown'),
        ).toHaveText('08:32')
      },
    )

    test(
      'uses the shared heading and body fonts',
      async ({ page }) => {
        await openReview(page)

        await page.evaluate(async () => {
          await document.fonts.ready
        })

        const headingFont =
          await page.locator(
            '#sender-review-heading',
          ).evaluate(element =>
            getComputedStyle(element)
              .fontFamily,
          )

        const bodyFont =
          await page.locator(
            '.sender-review-heading p',
          ).evaluate(element =>
            getComputedStyle(element)
              .fontFamily,
          )

        expect(headingFont)
          .toContain('Space Grotesk')

        expect(bodyFont)
          .toContain('Inter')
      },
    )

    test(
      'uses a single full-shell wave background',
      async ({ page }) => {
        await openReview(page)

        const wave =
          page.locator(
            '.sender-review-background',
          )

        await expect(
          wave.locator(
            '.dp-background-waves svg',
          ),
        ).toHaveCount(1)

        await expect(
          wave.locator('svg'),
        ).toBeVisible()

        const shellBounds =
          await page.locator(
            '.app-shell',
          ).boundingBox()

        const waveBounds =
          await wave.boundingBox()

        expect(shellBounds)
          .not.toBeNull()

        expect(waveBounds)
          .not.toBeNull()

        if (
          shellBounds &&
          waveBounds
        ) {
          expect(
            Math.abs(
              shellBounds.width -
              waveBounds.width,
            ),
          ).toBeLessThanOrEqual(2)

          expect(
            waveBounds.height,
          ).toBeGreaterThanOrEqual(
            shellBounds.height - 2,
          )
        }
      },
    )

    test(
      'uses the Figma desktop content width',
      async ({ page }) => {
        await page.setViewportSize({
          width: 1440,
          height: 1024,
        })

        await openReview(page)

        const bounds =
          await page.locator(
            '.sender-review-page',
          ).boundingBox()

        expect(bounds)
          .not.toBeNull()

        if (bounds) {
          expect(bounds.width)
            .toBeCloseTo(960, 0)
        }
      },
    )

    test(
      'uses equal desktop decision button widths',
      async ({ page }) => {
        await page.setViewportSize({
          width: 1440,
          height: 1024,
        })

        await openReview(page)

        const confirm =
          await page.getByRole('button', {
            name: 'Confirm',
            exact: true,
          }).boundingBox()

        const reject =
          await page.getByRole('button', {
            name: 'Reject',
            exact: true,
          }).boundingBox()

        expect(confirm)
          .not.toBeNull()

        expect(reject)
          .not.toBeNull()

        if (confirm && reject) {
          expect(confirm.width)
            .toBeCloseTo(216, 0)

          expect(reject.width)
            .toBeCloseTo(216, 0)

          expect(confirm.height)
            .toBeGreaterThanOrEqual(48)

          expect(reject.height)
            .toBeGreaterThanOrEqual(48)

          expect(confirm.y)
            .toBeCloseTo(reject.y, 0)
        }
      },
    )

    test(
      'does not display a premature outcome',
      async ({ page }) => {
        await openReview(page)

        await expect(
          page.getByRole('heading', {
            name: 'Directly Authorised',
          }),
        ).toHaveCount(0)

        await expect(
          page.getByRole('button', {
            name: 'View Receipt',
          }),
        ).toHaveCount(0)
      },
    )

    for (const width of [
      1440,
      1024,
      768,
      430,
      390,
      360,
      320,
    ]) {
      test(
        `fits a ${width}px viewport`,
        async ({ page }) => {
          await page.setViewportSize({
            width,
            height: 900,
          })

          await openReview(page)

          await expectNoOverflow(page)

          for (const label of [
            'Confirm',
            'Reject',
          ]) {
            const button =
              page.getByRole('button', {
                name: label,
                exact: true,
              })

            await expect(button)
              .toBeEnabled()

            const bounds =
              await button.boundingBox()

            expect(bounds)
              .not.toBeNull()

            if (bounds) {
              expect(bounds.height)
                .toBeGreaterThanOrEqual(44)
            }
          }
        },
      )
    }
  },
)

// 4. Inbox navigation

test.describe(
  'Inbox to Sender Review navigation',
  () => {
    test(
      'opens the selected pending direct request',
      async ({ page }) => {
        await page.setViewportSize({
          width: 1440,
          height: 1024,
        })

        await page.goto(
          '/preview.html?frame=11A',
        )

        await expect(
          page.getByRole('heading', {
            name: 'Inbox',
            level: 1,
          }),
        ).toBeVisible()

        await page.getByRole('row')
          .filter({
            hasText: 'Jamie Chen',
          })
          .getByRole('button', {
            name: 'Review',
            exact: true,
          })
          .click()

        await expect(
          page.getByRole('heading', {
            name: 'Review Request',
            level: 1,
          }),
        ).toBeVisible()

        await expect(
          page.locator(
            '.sender-request-id',
          ),
        ).toHaveText(
          'Request DP-1040',
        )
      },
    )

    test(
      'opens the second request without showing the first record',
      async ({ page }) => {
        await page.setViewportSize({
          width: 1440,
          height: 1024,
        })

        await page.goto(
          '/preview.html?frame=11A',
        )

        await page.getByRole('row')
          .filter({
            hasText: 'Morgan Ellis',
          })
          .getByRole('button', {
            name: 'Review',
            exact: true,
          })
          .click()

        await expect(
          page.locator(
            '.sender-request-id',
          ),
        ).toHaveText(
          'Request DP-1041',
        )

        await expect(
          page.getByText(
            'Example contract document',
          ),
        ).toBeVisible()
      },
    )

    test(
      'Back to Inbox returns to the Inbox',
      async ({ page }) => {
        await openReview(page)

        await page.getByRole('link', {
          name: 'Back to Inbox',
        }).click()

        await expect(
          page.getByRole('heading', {
            name: 'Inbox',
            level: 1,
          }),
        ).toBeVisible()
      },
    )
  },
)

// 5. Confirm Request popup

test.describe(
  'Frame 12A - Confirm Request',
  () => {
    test(
      'Confirm opens the correct dialog',
      async ({ page }) => {
        await openReview(page)

        await page.getByRole('button', {
          name: 'Confirm',
          exact: true,
        }).click()

        await expect(
          page.getByRole('dialog', {
            name: 'Confirm this request?',
          }),
        ).toBeVisible()
      },
    )

    test(
      'displays irreversible response guidance',
      async ({ page }) => {
        await openReview(page, '12A')

        await expect(
          page.getByRole('dialog'),
        ).toContainText(
          'Once accepted, your signed response cannot be changed.',
        )
      },
    )

    test(
      'Cancel returns without recording a response',
      async ({ page }) => {
        await openReview(page, '12A')

        await page.getByRole('dialog')
          .getByRole('button', {
            name: 'Cancel',
            exact: true,
          }).click()

        await expect(
          page.getByRole('dialog'),
        ).not.toBeVisible()

        await expect(
          page.getByRole('button', {
            name: 'Confirm',
            exact: true,
          }),
        ).toBeEnabled()

        await expect(
          page.getByRole('heading', {
            name: 'Preview response recorded',
          }),
        ).toHaveCount(0)
      },
    )

    test(
      'confirmation records only a local preview response',
      async ({ page }) => {
        await openReview(page, '12A')

        await page.getByRole('dialog')
          .getByRole('button', {
            name: 'Confirm Request',
            exact: true,
          }).click()

        await expect(
          page.getByRole('dialog'),
        ).not.toBeVisible()

        await expect(
          page.getByRole('heading', {
            name: 'Preview response recorded',
          }),
        ).toBeVisible()

        await expect(
          page.locator(
            '.sender-local-result',
          ),
        ).toContainText(
          'Example confirmation selected.',
        )

        await expect(
          page.locator(
            '.sender-local-result',
          ),
        ).toContainText(
          'No signed response was submitted or accepted by the backend.',
        )
      },
    )

    test(
      'prevents another response in the same review',
      async ({ page }) => {
        await openReview(page, '12A')

        await page.getByRole('dialog')
          .getByRole('button', {
            name: 'Confirm Request',
            exact: true,
          }).click()

        for (const label of [
          'Confirm',
          'Reject',
        ]) {
          await expect(
            page.getByRole('button', {
              name: label,
              exact: true,
            }),
          ).toHaveCount(0)
        }
      },
    )

    test(
      'shows the local response in a read-only dialog',
      async ({ page }) => {
        await openReview(page, '12A')

        await page.getByRole('dialog')
          .getByRole('button', {
            name: 'Confirm Request',
            exact: true,
          }).click()

        await page.getByRole('button', {
          name: 'View Response',
          exact: true,
        }).click()

        await expect(
          page.getByRole('dialog', {
            name: 'Response Details',
          }),
        ).toContainText(
          'Response: Confirmed',
        )
      },
    )
  },
)

// 6. Reject Request popup

test.describe(
  'Frame 12B - Reject Request',
  () => {
    test(
      'Reject opens the correct dialog',
      async ({ page }) => {
        await openReview(page)

        await page.getByRole('button', {
          name: 'Reject',
          exact: true,
        }).click()

        await expect(
          page.getByRole('dialog', {
            name: 'Reject this request?',
          }),
        ).toBeVisible()
      },
    )

    test(
      'Cancel retains the pending review',
      async ({ page }) => {
        await openReview(page, '12B')

        await page.getByRole('dialog')
          .getByRole('button', {
            name: 'Cancel',
            exact: true,
          }).click()

        await expect(
          page.getByRole('dialog'),
        ).not.toBeVisible()

        await expect(
          page.getByRole('button', {
            name: 'Reject',
            exact: true,
          }),
        ).toBeEnabled()
      },
    )

    test(
      'rejection records only a local preview response',
      async ({ page }) => {
        await openReview(page, '12B')

        await page.getByRole('dialog')
          .getByRole('button', {
            name: 'Reject Request',
            exact: true,
          }).click()

        await expect(
          page.locator(
            '.sender-local-result',
          ),
        ).toContainText(
          'Example rejection selected.',
        )

        await expect(
          page.getByRole('button', {
            name: 'Reject',
            exact: true,
          }),
        ).toHaveCount(0)
      },
    )

    test(
      'displays the recorded rejection as read-only',
      async ({ page }) => {
        await openReview(page, '12B')

        await page.getByRole('dialog')
          .getByRole('button', {
            name: 'Reject Request',
            exact: true,
          }).click()

        await page.getByRole('button', {
          name: 'View Response',
          exact: true,
        }).click()

        await expect(
          page.getByRole('dialog', {
            name: 'Response Details',
          }),
        ).toContainText(
          'Response: Rejected',
        )
      },
    )
  },
)

// 7. Shared responsive popup tests

const POPUP_FRAMES = [
  {
    frame: '12A',
    confirmLabel: 'Confirm Request',
  },
  {
    frame: '12B',
    confirmLabel: 'Reject Request',
  },
] as const

for (const item of POPUP_FRAMES) {
  test.describe(
    `Frame ${item.frame} popup layout`,
    () => {
      test(
        'Escape closes the popup',
        async ({ page }) => {
          await openReview(
            page,
            item.frame,
          )

          await page.keyboard.press(
            'Escape',
          )

          await expect(
            page.getByRole('dialog'),
          ).not.toBeVisible()
        },
      )

      for (const width of [
        1440,
        430,
        390,
        320,
      ]) {
        test(
          `popup fits a ${width}px viewport`,
          async ({ page }) => {
            await page.setViewportSize({
              width,
              height: 800,
            })

            await openReview(
              page,
              item.frame,
            )

            const dialog =
              page.getByRole('dialog')

            const bounds =
              await dialog.boundingBox()

            expect(bounds)
              .not.toBeNull()

            if (bounds) {
              expect(bounds.width)
                .toBeLessThanOrEqual(421)

              expect(bounds.x)
                .toBeGreaterThanOrEqual(0)

              expect(
                bounds.x + bounds.width,
              ).toBeLessThanOrEqual(
                width + 1,
              )
            }

            for (const label of [
              'Cancel',
              item.confirmLabel,
            ]) {
              const button =
                dialog.getByRole('button', {
                  name: label,
                  exact: true,
                })

              await expect(button)
                .toBeVisible()

              const buttonBounds =
                await button.boundingBox()

              expect(buttonBounds)
                .not.toBeNull()

              if (buttonBounds) {
                expect(
                  buttonBounds.height,
                ).toBeGreaterThanOrEqual(44)
              }
            }

            await expectNoOverflow(page)
          },
        )
      }
    },
  )
}