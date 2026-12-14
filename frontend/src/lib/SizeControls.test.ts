import { render, screen } from '@testing-library/svelte'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import SizeControls from './SizeControls.svelte'

describe('SizeControls', () => {
  it('reports sort changes and parsed size bounds', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()

    render(SizeControls, { onChange })

    await user.selectOptions(screen.getByRole('combobox', { name: 'Sort results' }), 'size_desc')
    expect(onChange).toHaveBeenLastCalledWith({ sort: 'size_desc', minSizeBytes: null, maxSizeBytes: null })

    await user.type(screen.getByRole('textbox', { name: 'Minimum file size' }), '2')
    await user.type(screen.getByRole('textbox', { name: 'Maximum file size' }), '5000k')
    expect(onChange).toHaveBeenLastCalledWith({
      sort: 'size_desc',
      minSizeBytes: 2_000_000,
      maxSizeBytes: 5_000_000,
    })
  })

  it('marks an unreadable size and leaves that bound unset', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()

    render(SizeControls, { onChange })
    const minimum = screen.getByRole('textbox', { name: 'Minimum file size' })

    await user.type(minimum, 'big')

    expect(minimum).toHaveAttribute('aria-invalid', 'true')
    expect(onChange).toHaveBeenLastCalledWith({ sort: 'relevance', minSizeBytes: null, maxSizeBytes: null })
  })

  it('drops a range whose minimum exceeds its maximum', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()

    render(SizeControls, { onChange })
    const maximum = screen.getByRole('textbox', { name: 'Maximum file size' })

    await user.type(screen.getByRole('textbox', { name: 'Minimum file size' }), '10')
    await user.type(maximum, '5')

    expect(maximum).toHaveAttribute('aria-invalid', 'true')
    expect(onChange).toHaveBeenLastCalledWith({ sort: 'relevance', minSizeBytes: null, maxSizeBytes: null })
  })
})
