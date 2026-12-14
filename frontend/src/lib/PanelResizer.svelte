<script lang="ts">
  // Drag handle on the left edge of a right-hand panel: dragging left widens it.
  type Props = {
    width: number
    min: number
    max: number
    defaultWidth: number
    onResize: (width: number) => void
  }

  let { width, min, max, defaultWidth, onResize }: Props = $props()

  const KEY_STEP = 40
  let drag: { pointerId: number; startX: number; startWidth: number } | null = null

  function clamp(value: number) {
    return Math.round(Math.min(max, Math.max(min, value)))
  }

  function handlePointerDown(event: PointerEvent) {
    if (event.button !== 0) return
    event.preventDefault()
    drag = { pointerId: event.pointerId, startX: event.clientX, startWidth: width }
    ;(event.currentTarget as HTMLElement).setPointerCapture?.(event.pointerId)
  }

  function handlePointerMove(event: PointerEvent) {
    if (!drag || event.pointerId !== drag.pointerId) return
    onResize(clamp(drag.startWidth + drag.startX - event.clientX))
  }

  function endDrag(event: PointerEvent) {
    if (drag && event.pointerId === drag.pointerId) drag = null
  }

  function handleKeydown(event: KeyboardEvent) {
    if (event.key === 'ArrowLeft') onResize(clamp(width + KEY_STEP))
    else if (event.key === 'ArrowRight') onResize(clamp(width - KEY_STEP))
    else return
    event.preventDefault()
  }
</script>

<!-- A focusable separator with a value is an interactive ARIA widget. -->
<!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions -->
<div
  class="panel-resizer"
  role="separator"
  aria-label="Resize asset panel"
  aria-orientation="vertical"
  aria-valuenow={width}
  aria-valuemin={min}
  aria-valuemax={max}
  tabindex="0"
  title="Drag to resize, double-click to reset"
  onpointerdown={handlePointerDown}
  onpointermove={handlePointerMove}
  onpointerup={endDrag}
  onpointercancel={endDrag}
  onkeydown={handleKeydown}
  ondblclick={() => onResize(clamp(defaultWidth))}
></div>
