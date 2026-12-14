<script lang="ts">
  import type { ModelFormat } from './model-viewer'

  type Props = {
    url: string
    format: ModelFormat
  }

  let { url, format }: Props = $props()

  let container = $state<HTMLDivElement>()
  let status = $state<'loading' | 'ready' | 'error'>('loading')

  $effect(() => {
    const target = container
    if (!target) return
    const controller = new AbortController()
    let dispose: (() => void) | undefined
    status = 'loading'
    import('./model-viewer')
      .then(({ mountModelViewer }) => mountModelViewer(target, url, format, controller.signal))
      .then((handle) => {
        if (controller.signal.aborted) {
          handle.dispose()
          return
        }
        dispose = handle.dispose
        status = 'ready'
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          console.error('model preview failed', error)
          status = 'error'
        }
      })
    return () => {
      controller.abort()
      dispose?.()
    }
  })
</script>

<div class="model-viewer" bind:this={container} title="Drag to orbit, scroll to zoom, double-click to reset">
  {#if status === 'loading'}
    <span class="model-viewer-status">Loading model…</span>
  {:else if status === 'error'}
    <span class="model-viewer-status">Could not load model</span>
  {/if}
</div>
