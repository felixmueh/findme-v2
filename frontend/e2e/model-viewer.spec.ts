import { expect, test, type Page } from '@playwright/test'

// Self-contained: mocks only the endpoints the app calls for one model asset.

const modelAsset = {
  asset_id: 'asset-ranger',
  source_id: 'models',
  source_display_name: 'Models',
  relative_path: 'Rangers/Ranger.stl',
  filename: 'Ranger.stl',
  stem: 'Ranger',
  extension: '.stl',
  directory: 'Rangers',
  size_bytes: 284,
  media_type: 'model',
}

/** Binary STL of a tetrahedron. */
function tetrahedronStl() {
  const vertices = [
    [0, 0, 0],
    [10, 0, 0],
    [0, 10, 0],
    [0, 0, 10],
  ]
  const faces = [
    [0, 2, 1],
    [0, 1, 3],
    [0, 3, 2],
    [1, 2, 3],
  ]
  const buffer = Buffer.alloc(84 + faces.length * 50)
  buffer.writeUInt32LE(faces.length, 80)
  faces.forEach((face, index) => {
    let offset = 84 + index * 50 + 12
    for (const vertex of face) {
      for (const coordinate of vertices[vertex]) {
        buffer.writeFloatLE(coordinate, offset)
        offset += 4
      }
    }
  })
  return buffer
}

async function routeModelApi(page: Page) {
  await page.route('**/api/**', async (route) => {
    const url = new URL(route.request().url())
    if (url.pathname === '/api/search/query') {
      const body = route.request().postDataJSON() as { result_shape?: string }
      if (body.result_shape === 'directories') {
        await route.fulfill({ json: { directories: [] } })
      } else {
        await route.fulfill({
          json: { total: 1, cards: [{ kind: 'asset', asset: modelAsset }], has_more: false, next_offset: 1 },
        })
      }
    } else if (url.pathname === '/api/assets/asset-ranger') {
      const fileUrl = '/api/assets/asset-ranger/file'
      await route.fulfill({
        json: {
          asset: modelAsset,
          actions: {
            open: { id: 'open', label: 'Open', url: fileUrl },
            copy: { id: 'copy', label: 'Copy', url: fileUrl, enabled: false },
            copy_thumbnail: { id: 'copy_thumbnail', label: 'Copy Thumbnail', url: null, enabled: false },
            download: { id: 'download', label: 'Download', url: `${fileUrl}?download=1` },
            copy_path: { id: 'copy_path', label: 'Copy path', value: '/models/Rangers/Ranger.stl' },
            copy_foundryvtt_path: { id: 'copy_foundryvtt_path', label: 'Copy FoundryVTT path', value: 'Rangers/Ranger.stl' },
          },
          model_preview: { url: fileUrl, format: 'stl' },
        },
      })
    } else if (url.pathname === '/api/assets/asset-ranger/file') {
      await route.fulfill({ contentType: 'model/stl', body: tetrahedronStl() })
    } else if (url.pathname === '/api/search-profiles') {
      await route.fulfill({
        json: {
          profiles: [{ id: 'default', name: 'Default', kind: 'default', version: 1, sort_order: 0 }],
          session: {
            search_session: 'test-session',
            active_profile_id: 'default',
            active_profile_name: 'Default',
            active_profile_kind: 'default',
            dirty_scoring: false,
            dirty_selection: false,
            dirty: false,
          },
          settings: [],
        },
      })
    } else if (url.pathname === '/api/tags') {
      await route.fulfill({ json: { tags: [] } })
    } else if (url.pathname === '/api/index-jobs/current') {
      await route.fulfill({ json: { job: null } })
    } else {
      await route.fulfill({ status: 404, json: { detail: 'not mocked' } })
    }
  })
}

async function expectFullscreenButtonVisibleInPreview(page: Page) {
  const button = page.getByRole('button', { name: 'Fullscreen' })
  const preview = (await page.locator('.preview').boundingBox())!
  const buttonBox = (await button.boundingBox())!
  expect(buttonBox.y + buttonBox.height).toBeLessThanOrEqual(preview.y + preview.height)
  expect(buttonBox.x + buttonBox.width).toBeLessThanOrEqual(preview.x + preview.width)
  const hit = await page.evaluate(
    ([x, y]) => Boolean(document.elementFromPoint(x, y)?.closest('.model-viewer-fullscreen')),
    [buttonBox.x + buttonBox.width / 2, buttonBox.y + buttonBox.height / 2],
  )
  expect(hit).toBe(true)
}

test('keeps the 3D viewer and its fullscreen button inside the preview when the panel is widened', async ({
  page,
}) => {
  await page.setViewportSize({ width: 1500, height: 950 })
  await routeModelApi(page)
  await page.goto('/')

  await page.getByRole('button', { name: /Ranger\.stl/ }).click()
  await expect(page.locator('.model-viewer canvas')).toBeVisible()
  await expectFullscreenButtonVisibleInPreview(page)

  const handle = (await page.getByRole('separator', { name: 'Resize asset panel' }).boundingBox())!
  await page.mouse.move(handle.x + 4, handle.y + 300)
  await page.mouse.down()
  await page.mouse.move(handle.x - 296, handle.y + 300, { steps: 8 })
  await page.mouse.up()

  await expect
    .poll(async () => (await page.locator('.asset-panel').boundingBox())!.width)
    .toBeGreaterThan(550)
  await expect
    .poll(async () => {
      const canvas = (await page.locator('.model-viewer canvas').boundingBox())!
      const preview = (await page.locator('.preview').boundingBox())!
      return canvas.height <= preview.height + 0.5
    })
    .toBe(true)
  await expectFullscreenButtonVisibleInPreview(page)
})
