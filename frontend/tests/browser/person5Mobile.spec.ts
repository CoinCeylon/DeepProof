/**
 * DeepProof - Person 5 Mobile Regression Tests
 *
 * Covers all sixteen assigned frame presentations.
 *
 * Viewports:
 * 320px, 390px, 430px and 700px.
 */

import {
  expect,
  test,
} from '@playwright/test'

const FRAMES = [
  {
    frame: 'home',
    selector: '.home-page',
    heading: 'Verify Requests Before You Act',
  },
  {
    frame: '07',
    selector: '.onboarding-status-page',
  },
  {
    frame: '11A',
    selector: '.inbox-page',
    heading: 'Inbox',
  },
  {
    frame: '11C',
    selector: '.inbox-page',
    heading: 'Inbox',
  },
  {
    frame: '11D',
    selector: '.inbox-page',
    heading: 'Inbox',
  },
  {
    frame: '12',
    selector: '.sender-review-page',
    heading: 'Review Request',
  },
  {
    frame: '12A',
    selector: '.sender-review-page',
    heading: 'Review Request',
    dialog: 'Confirm this request?',
  },
  {
    frame: '12B',
    selector: '.sender-review-page',
    heading: 'Review Request',
    dialog: 'Reject this request?',
  },
  {
    frame: '14A',
    selector: '.verification-result-page',
    heading: 'Request Details',
    outcome: 'Directly Authorised',
  },
  {
    frame: '14B',
    selector: '.verification-result-page',
    heading: 'Request Details',
    outcome: 'Rejected',
  },
  {
    frame: '14D',
    selector: '.verification-result-page',
    heading: 'Request Details',
    outcome: 'Unverified',
  },
  {
    frame: '16C',
    selector: '.circle-rules-page',
  },
  {
    frame: '18',
    selector: '.profile-page',
    heading: 'Profile and Settings',
  },
  {
    frame: '18A',
    selector: '.profile-page',
    heading: 'Profile and Settings',
    dialog: 'Edit Profile',
  },
  {
    frame: '18B',
    selector: '.profile-page',
    heading: 'Profile and Settings',
    dialog: 'Change Password',
  },
  {
    frame: '18C',
    selector: '.profile-page',
    heading: 'Profile and Settings',
    dialog: 'Log out?',
  },
] as const

const WIDTHS = [
  320,
  390,
  430,
  700,
]

for (const item of FRAMES) {
  for (const width of WIDTHS) {
    test(
      `Frame ${item.frame} mobile ${width}px`,
      async ({ page }) => {
        await page.setViewportSize({
          width,
          height: 800,
        })

        await page.goto(
          `/preview.html?frame=${item.frame}`,
        )

        const content =
          page.locator(item.selector)

        await expect(content)
          .toBeVisible()

        const heading =
          content.locator('h1')

        await expect(heading)
          .toHaveCount(1)

        if ('heading' in item) {
          await expect(heading)
            .toHaveText(item.heading)
        }

        await expect(heading)
          .toHaveCSS(
            'font-size',
            item.frame === 'home'
              ? '32px'
              : '24px',
          )

        if ('outcome' in item) {
          await expect(
            content.locator(
              '.result-outcome-banner',
            ).getByRole('heading', {
              name: item.outcome,
              exact: true,
            }),
          ).toBeVisible()
        }

        await page.evaluate(async () => {
          await document.fonts.ready
        })

        const dimensions =
          await page.evaluate(() => ({
            viewport:
              document.documentElement
                .clientWidth,

            document:
              document.documentElement
                .scrollWidth,
          }))

        expect(
          dimensions.document,
        ).toBeLessThanOrEqual(
          dimensions.viewport + 1,
        )

        if ('dialog' in item) {
          const dialog =
            page.getByRole('dialog', {
              name: item.dialog,
            })

          await expect(dialog)
            .toBeVisible()

          await expect(
            dialog.getByRole('heading', {
              name: item.dialog,
            }),
          ).toHaveCSS(
            'font-size',
            '18px',
          )

          const bounds =
            await dialog.boundingBox()

          expect(bounds)
            .not.toBeNull()

          if (bounds) {
            expect(bounds.x)
              .toBeGreaterThanOrEqual(0)

            expect(
              bounds.x + bounds.width,
            ).toBeLessThanOrEqual(
              width + 1,
            )
          }

          for (
            const input of
            await dialog.locator('input').all()
          ) {
            await expect(input)
              .toHaveCSS(
                'font-size',
                '16px',
              )
          }

          for (
            const button of
            await dialog.locator(
              '.dp-dialog-actions .dp-button',
            ).all()
          ) {
            const buttonBounds =
              await button.boundingBox()

            expect(
              buttonBounds?.height ?? 0,
            ).toBeGreaterThanOrEqual(44)
          }

          await page.keyboard.press(
            'Escape',
          )

          await expect(dialog)
            .not.toBeVisible()
        }
      },
    )
  }
}