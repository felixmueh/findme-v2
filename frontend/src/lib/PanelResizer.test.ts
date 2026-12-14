import { fireEvent, render, screen } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import PanelResizer from './PanelResizer.svelte'

function setup(width = 400) {
  const onResize = vi.fn()
  render(PanelResizer, { width, min: 260, max: 900, defaultWidth: 310, onResize })
  return { onResize, handle: screen.getByRole('separator', { name: 'Resize asset panel' }) }
}

describe('PanelResizer', () => {
  it('widens the panel when dragged left and narrows it when dragged right', async () => {
    const { onResize, handle } = setup(400)

    await fireEvent.pointerDown(handle, { clientX: 1000, pointerId: 1, button: 0 })
    await fireEvent.pointerMove(handle, { clientX: 880, pointerId: 1 })
    expect(onResize).toHaveBeenLastCalledWith(520)

    await fireEvent.pointerMove(handle, { clientX: 1050, pointerId: 1 })
    expect(onResize).toHaveBeenLastCalledWith(350)

    await fireEvent.pointerUp(handle, { clientX: 1050, pointerId: 1 })
    onResize.mockClear()
    await fireEvent.pointerMove(handle, { clientX: 500, pointerId: 1 })
    expect(onResize).not.toHaveBeenCalled()
  })

  it('keeps the width within its bounds', async () => {
    const { onResize, handle } = setup(400)

    await fireEvent.pointerDown(handle, { clientX: 1000, pointerId: 1, button: 0 })
    await fireEvent.pointerMove(handle, { clientX: 0, pointerId: 1 })
    expect(onResize).toHaveBeenLastCalledWith(900)
    await fireEvent.pointerMove(handle, { clientX: 2000, pointerId: 1 })
    expect(onResize).toHaveBeenLastCalledWith(260)
  })

  it('resizes with arrow keys and resets on double-click', async () => {
    const user = userEvent.setup()
    const { onResize, handle } = setup(400)

    handle.focus()
    await user.keyboard('{ArrowLeft}')
    expect(onResize).toHaveBeenLastCalledWith(440)
    await user.keyboard('{ArrowRight}')
    expect(onResize).toHaveBeenLastCalledWith(360)

    await user.dblClick(handle)
    expect(onResize).toHaveBeenLastCalledWith(310)
  })
})
