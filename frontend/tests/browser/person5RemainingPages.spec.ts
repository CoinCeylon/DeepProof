/**
 * DeepProof - Remaining Person 5 Browser Tests
 *
 * Frames 14A, 14B, 14D,
 * 18, 18A, 18B and 18C.
 *
 * Independent frontend presentation tests.
 */

import {
  expect,
  test,
} from '@playwright/test'

import type {
  Page,
} from '@playwright/test'

// 1. Expected frame information

const OUTCOME_FRAMES = [
  {
    frame: '14A',
    outcome: 'Directly Authorised',
  },
  {
    frame: '14B',
    outcome: 'Rejected',
  },
  {
    frame: '14D',
    outcome: 'Unverified',
  },
] as const

const POPUP_FRAMES = [
  {
    frame: '18A',
    heading: 'Edit Profile',
  },
  {
    frame: '18B',
    heading: 'Change Password',
  },
  {
    frame: '18C',
    heading: 'Log out?',
  },
] as const

// 2. Preview navigation

async function openFrame(
  page: Page,
  frame: string,
) {
  await page.goto(
    `/preview.html?frame=${encodeURIComponent(frame)}`,
  )

  const outcome =
    OUTCOME_FRAMES.find(
      item => item.frame === frame,
    )?.outcome

  if (outcome) {
    await expect(
      page.locator(
        '.verification-result-page',
      ),
    ).toBeVisible()

    await expect(
      page.getByRole('heading', {
        level: 1,
        name: 'Request Details',
        exact: true,
      }),
    ).toBeVisible()

    await expect(
      page.locator('.result-outcome-banner')
        .getByRole('heading', {
          name: outcome,
          exact: true,
        }),
    ).toBeVisible()

    return
  }

  const popup =
    POPUP_FRAMES.find(
      item => item.frame === frame,
    )

  if (
    frame === '18' ||
    popup
  ) {
    await expect(
      page.locator('.profile-page'),
    ).toBeVisible()

    /*
     * A native modal makes background content
     * inert. For an initially open popup, check
     * the underlying heading through its ID
     * rather than an accessible-role lookup.
     */

    await expect(
      page.locator('#profile-page-heading'),
    ).toHaveText('Profile and Settings')

    if (popup) {
      await expect(
        page.getByRole('dialog'),
      ).toBeVisible()

      await expect(
        page.getByRole('dialog')
          .getByRole('heading', {
            name: popup.heading,
            exact: true,
          }),
      ).toBeVisible()
    } else {
      await expect(
        page.getByRole('heading', {
          level: 1,
          name: 'Profile and Settings',
          exact: true,
        }),
      ).toBeVisible()
    }

    return
  }

  throw new Error(
    `Unsupported test frame: ${frame}`,
  )
}

// 3. Responsive overflow validation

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

// 4. Shared typography

async function expectSharedFonts(
  page: Page,
) {
  await page.evaluate(async () => {
    await document.fonts.ready
  })

  const heading =
    page.getByRole('heading', {
      level: 1,
    })

  const headingFont =
    await heading.evaluate(element =>
      getComputedStyle(element).fontFamily,
    )

  expect(
    headingFont,
  ).toContain('Space Grotesk')
}

// 5. Shared wave artwork

async function expectSharedWaves(
  page: Page,
) {
  await expect(
    page.locator(
      '.app-shell .dp-background-waves svg',
    ),
  ).toHaveCount(1)

  await expect(
    page.locator(
      '.app-shell .dp-background-waves svg',
    ),
  ).toBeVisible()
}

// 6. Verification outcomes

for (const item of OUTCOME_FRAMES) {
  test.describe(
    `Frame ${item.frame}`,
    () => {
      test(
        'renders the request details heading',
        async ({ page }) => {
          await openFrame(page, item.frame)

          await expect(
            page.getByRole('heading', {
              level: 1,
              name: 'Request Details',
            }),
          ).toBeVisible()
        },
      )

      test(
        'displays the correct outcome',
        async ({ page }) => {
          await openFrame(page, item.frame)

          await expect(
            page.locator(
              '.result-outcome-banner',
            ).getByRole('heading', {
              name: item.outcome,
              exact: true,
            }),
          ).toBeVisible()
        },
      )

      test(
        'uses shared heading typography',
        async ({ page }) => {
          await openFrame(page, item.frame)

          await expectSharedFonts(page)
        },
      )

      test(
        'displays shared wave artwork',
        async ({ page }) => {
          await openFrame(page, item.frame)

          await expectSharedWaves(page)
        },
      )

      test(
        'does not expose new decision submission',
        async ({ page }) => {
          await openFrame(page, item.frame)

          await expect(
            page.getByRole('button', {
              name: 'Confirm',
              exact: true,
            }),
          ).toHaveCount(0)

          await expect(
            page.getByRole('button', {
              name: 'Reject',
              exact: true,
            }),
          ).toHaveCount(0)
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
          `fits a ${width}px viewport`,
          async ({ page }) => {
            await page.setViewportSize({
              width,
              height: 900,
            })

            await openFrame(
              page,
              item.frame,
            )

            await expectNoOverflow(page)
          },
        )
      }
    },
  )
}

// 7. Technical details inside Frame 14A

test.describe(
  'Frame 14A - Technical details',
  () => {
    test(
      'technical details are initially collapsed',
      async ({ page }) => {
        await openFrame(page, '14A')

        await expect(
          page.getByRole('button', {
            name: /technical details/i,
          }),
        ).toHaveAttribute(
          'aria-expanded',
          'false',
        )
      },
    )

    test(
      'expands and collapses technical information',
      async ({ page }) => {
        await openFrame(page, '14A')

        const toggle =
          page.getByRole('button', {
            name: /technical details/i,
          })

        await toggle.click()

        await expect(toggle)
          .toHaveAttribute(
            'aria-expanded',
            'true',
          )

        await expect(
          page.getByRole('heading', {
            name: 'Verification information',
          }),
        ).toBeVisible()

        await toggle.click()

        await expect(toggle)
          .toHaveAttribute(
            'aria-expanded',
            'false',
          )
      },
    )

    test(
      'displays separate proof and receipt information',
      async ({ page }) => {
        await openFrame(page, '14A')

        await page.getByRole('button', {
          name: /technical details/i,
        }).click()

        await expect(
          page.getByRole('heading', {
            name: 'Corroboration proof',
          }),
        ).toBeVisible()

        await expect(
          page.getByRole('heading', {
            name: 'Receipt information',
          }),
        ).toBeVisible()
      },
    )

    for (const width of [
      1440,
      390,
      320,
    ]) {
      test(
        `expanded details fit ${width}px`,
        async ({ page }) => {
          await page.setViewportSize({
            width,
            height: 900,
          })

          await openFrame(page, '14A')

          await page.getByRole('button', {
            name: /technical details/i,
          }).click()

          await expect(
            page.getByRole('heading', {
              name: 'Verification information',
            }),
          ).toBeVisible()

          await expectNoOverflow(page)
        },
      )
    }
  },
)


// 8. Profile and Settings

test.describe(
  'Frame 18 - Profile and Settings',
  () => {
    test(
      'renders the profile heading',
      async ({ page }) => {
        await openFrame(page, '18')

        await expect(
          page.getByRole('heading', {
            level: 1,
            name: 'Profile and Settings',
          }),
        ).toBeVisible()
      },
    )

    test(
      'provides an enabled Edit Profile action',
      async ({ page }) => {
        await openFrame(page, '18')

        await expect(
          page.getByRole('button', {
            name: 'Edit Profile',
            exact: true,
          }),
        ).toBeEnabled()
      },
    )

    test(
      'uses shared heading typography',
      async ({ page }) => {
        await openFrame(page, '18')

        await expectSharedFonts(page)
      },
    )

    test(
      'uses shared wave artwork',
      async ({ page }) => {
        await openFrame(page, '18')

        await expectSharedWaves(page)
      },
    )

    test(
      'does not expose provisioning retry',
      async ({ page }) => {
        await openFrame(page, '18')

        await expect(
          page.getByRole('button', {
            name: /retry provisioning/i,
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
      320,
    ]) {
      test(
        `profile fits a ${width}px viewport`,
        async ({ page }) => {
          await page.setViewportSize({
            width,
            height: 900,
          })

          await openFrame(page, '18')

          await expectNoOverflow(page)
        },
      )
    }
  },
)

// 9. Edit Profile interactions

test.describe(
  'Frame 18A - Edit Profile',
  () => {
    test(
      'opens the Edit Profile dialog',
      async ({ page }) => {
        await openFrame(page, '18')

        await page.getByRole('button', {
          name: 'Edit Profile',
          exact: true,
        }).click()

        await expect(
          page.getByRole('dialog', {
            name: 'Edit Profile',
          }),
        ).toBeVisible()
      },
    )

    test(
      'email address is read-only',
      async ({ page }) => {
        await openFrame(page, '18A')

        await expect(
          page.getByRole('dialog')
            .getByLabel('Email address'),
        ).not.toBeEditable()
      },
    )

    test(
      'Escape closes the dialog',
      async ({ page }) => {
        await openFrame(page, '18A')

        await page.keyboard.press('Escape')

        await expect(
          page.getByRole('dialog'),
        ).not.toBeVisible()
      },
    )

    test(
      'validates an empty name',
      async ({ page }) => {
        await openFrame(page, '18A')

        const dialog =
          page.getByRole('dialog')

        await dialog.getByLabel(
          'Full name',
        ).fill('')

        await dialog.getByRole('button', {
          name: 'Save Changes',
        }).click()

        await expect(
          dialog.getByText(
            'Please enter your full name.',
          ),
        ).toBeVisible()
      },
    )

    test(
      'updates the example name locally',
      async ({ page }) => {
        await openFrame(page, '18A')

        const dialog =
          page.getByRole('dialog')

        await dialog.getByLabel(
          'Full name',
        ).fill('Taylor Morgan')

        await dialog.getByRole('button', {
          name: 'Save Changes',
        }).click()

        await expect(dialog)
          .not.toBeVisible()

        await expect(
          page.locator('.profile-information')
            .getByText('Taylor Morgan'),
        ).toBeVisible()

        await expect(
          page.locator('.profile-feedback'),
        ).toContainText(
          'Example profile updated locally.',
        )
      },
    )

    test(
      'Cancel discards unsaved changes',
      async ({ page }) => {
        await openFrame(page, '18A')

        const dialog =
          page.getByRole('dialog')

        await dialog.getByLabel(
          'Full name',
        ).fill('Unsaved Example')

        await dialog.getByRole('button', {
          name: 'Cancel',
          exact: true,
        }).click()

        await expect(dialog)
          .not.toBeVisible()

        await expect(
          page.locator('.profile-information')
            .getByText('Alex Morgan', {
              exact: true,
            }),
        ).toBeVisible()
      },
    )
  },
)

// 10. Change Password interactions

test.describe(
  'Frame 18B - Change Password',
  () => {
    test(
      'opens from Profile and Settings',
      async ({ page }) => {
        await openFrame(page, '18')

        await page.getByRole('button', {
          name: 'Change Password',
          exact: true,
        }).click()

        await expect(
          page.getByRole('dialog', {
            name: 'Change Password',
          }),
        ).toBeVisible()
      },
    )

    test(
      'contains all three password fields',
      async ({ page }) => {
        await openFrame(page, '18B')

        const dialog =
          page.getByRole('dialog')

        for (const label of [
          'Current password',
          'New password',
          'Confirm new password',
        ]) {
          await expect(
            dialog.getByLabel(label, {
              exact: true,
            }),
          ).toHaveAttribute(
            'type',
            'password',
          )
        }
      },
    )

    test(
      'password visibility controls are independent',
      async ({ page }) => {
        await openFrame(page, '18B')

        const dialog =
          page.getByRole('dialog')

        await dialog.getByRole('button', {
          name: 'Show new password',
          exact: true,
        }).click()

        await expect(
          dialog.getByLabel('New password', {
            exact: true,
          }),
        ).toHaveAttribute('type', 'text')

        await expect(
          dialog.getByLabel(
            'Current password',
            { exact: true },
          ),
        ).toHaveAttribute(
          'type',
          'password',
        )

        await dialog.getByRole('button', {
          name: 'Hide new password',
          exact: true,
        }).click()

        await expect(
          dialog.getByLabel('New password', {
            exact: true,
          }),
        ).toHaveAttribute(
          'type',
          'password',
        )
      },
    )

    test(
      'rejects mismatched example passwords',
      async ({ page }) => {
        await openFrame(page, '18B')

        const dialog =
          page.getByRole('dialog')

        await dialog.getByLabel(
          'Current password',
          { exact: true },
        ).fill('example-current-password')

        await dialog.getByLabel(
          'New password',
          { exact: true },
        ).fill('example-new-password')

        await dialog.getByLabel(
          'Confirm new password',
          { exact: true },
        ).fill('different-example-password')

        await dialog.getByRole('button', {
          name: 'Save Changes',
        }).click()

        await expect(
          dialog.getByRole('alert'),
        ).toHaveText(
          'Your passwords do not match.',
        )
      },
    )

    test(
      'valid example form does not change a real password',
      async ({ page }) => {
        await openFrame(page, '18B')

        const dialog =
          page.getByRole('dialog')

        await dialog.getByLabel(
          'Current password',
          { exact: true },
        ).fill('example-current-password')

        await dialog.getByLabel(
          'New password',
          { exact: true },
        ).fill('example-new-password')

        await dialog.getByLabel(
          'Confirm new password',
          { exact: true },
        ).fill('example-new-password')

        await dialog.getByRole('button', {
          name: 'Save Changes',
        }).click()

        await expect(dialog)
          .not.toBeVisible()

        await expect(
          page.locator('.profile-feedback'),
        ).toContainText(
          'No password was changed.',
        )
      },
    )

    test(
      'closing and reopening clears password fields',
      async ({ page }) => {
        await openFrame(page, '18B')

        const dialog =
          page.getByRole('dialog')

        await dialog.getByLabel(
          'Current password',
          { exact: true },
        ).fill('example-current-password')

        await dialog.getByRole('button', {
          name: 'Cancel',
          exact: true,
        }).click()

        await page.getByRole('button', {
          name: 'Change Password',
          exact: true,
        }).click()

        await expect(
          page.getByRole('dialog')
            .getByLabel(
              'Current password',
              { exact: true },
            ),
        ).toHaveValue('')
      },
    )
  },
)

// 11. Log Out interactions

test.describe(
  'Frame 18C - Log Out',
  () => {
    test(
      'opens the logout confirmation',
      async ({ page }) => {
        await openFrame(page, '18')

        await page.getByRole('button', {
          name: 'Log Out',
          exact: true,
        }).click()

        await expect(
          page.getByRole('dialog', {
            name: 'Log out?',
          }),
        ).toBeVisible()
      },
    )

    test(
      'Cancel retains the profile preview',
      async ({ page }) => {
        await openFrame(page, '18C')

        await page.getByRole('dialog')
          .getByRole('button', {
            name: 'Cancel',
            exact: true,
          }).click()

        await expect(
          page.getByRole('dialog'),
        ).not.toBeVisible()

        await expect(
          page.getByRole('heading', {
            name: 'Profile and Settings',
            level: 1,
          }),
        ).toBeVisible()
      },
    )

    test(
      'confirmation ends only the local preview session',
      async ({ page }) => {
        await openFrame(page, '18C')

        await page.getByRole('dialog')
          .getByRole('button', {
            name: 'Log Out',
            exact: true,
          }).click()

        await expect(
          page.getByRole('heading', {
            name: 'Preview session ended',
            level: 1,
          }),
        ).toBeVisible()

        await expect(
          page.getByText(
            'No real authenticated session has been changed.',
          ),
        ).toBeVisible()
      },
    )
  },
)

// 12. Responsive popup dimensions

for (const item of POPUP_FRAMES) {
  test.describe(
    `Frame ${item.frame} popup`,
    () => {
      for (const width of [
        1440,
        390,
        320,
      ]) {
        test(
          `fits a ${width}px viewport`,
          async ({ page }) => {
            await page.setViewportSize({
              width,
              height: 800,
            })

            await openFrame(
              page,
              item.frame,
            )

            const dialog =
              page.getByRole('dialog')

            await expect(dialog)
              .toBeVisible()

            const bounds =
              await dialog.boundingBox()

            expect(bounds).not.toBeNull()

            if (bounds) {
              expect(bounds.x)
                .toBeGreaterThanOrEqual(0)

              expect(
                bounds.x + bounds.width,
              ).toBeLessThanOrEqual(
                width + 1,
              )

              expect(bounds.width)
                .toBeLessThanOrEqual(461)
            }

            await expectNoOverflow(page)
          },
        )
      }
    },
  )
}

// 13. Invalid preview handling

test(
  'unsupported frames do not fall back to Homepage',
  async ({ page }) => {
    await page.goto(
      '/preview.html?frame=invalid-frame',
    )

    await expect(
      page.getByRole('heading', {
        name: 'Screen not included in this preview',
        level: 1,
      }),
    ).toBeVisible()

    await expect(
      page.getByRole('heading', {
        name: 'Verify Requests Before You Act',
      }),
    ).toHaveCount(0)
  },
)