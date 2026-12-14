import { fireEvent, render, screen } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import ModelViewer from './ModelViewer.svelte'

vi.mock('./model-viewer', () => ({
  mountModelViewer: vi.fn(async () => ({ dispose: vi.fn() })),
}))

function setFullscreenElement(element: Element | null) {
  Object.defineProperty(document, 'fullscreenElement', { configurable: true, value: element })
  document.dispatchEvent(new Event('fullscreenchange'))
}

afterEach(() => {
  setFullscreenElement(null)
})

describe('ModelViewer', () => {
  it('toggles fullscreen on the viewer from its corner button', async () => {
    const user = userEvent.setup()
    const requestFullscreen = vi.fn(async () => {})
    const exitFullscreen = vi.fn(async () => {})
    Object.defineProperty(HTMLElement.prototype, 'requestFullscreen', {
      configurable: true,
      value: requestFullscreen,
    })
    Object.defineProperty(document, 'exitFullscreen', { configurable: true, value: exitFullscreen })

    const { container } = render(ModelViewer, { url: '/api/assets/a/file', format: 'stl' })
    const viewer = container.querySelector('.model-viewer')!

    await user.click(screen.getByRole('button', { name: 'Fullscreen' }))
    expect(requestFullscreen).toHaveBeenCalledTimes(1)
    expect(requestFullscreen.mock.contexts[0]).toBe(viewer)

    setFullscreenElement(viewer)
    await fireEvent(document, new Event('fullscreenchange'))
    await user.click(await screen.findByRole('button', { name: 'Exit fullscreen' }))
    expect(exitFullscreen).toHaveBeenCalledTimes(1)
  })
})
