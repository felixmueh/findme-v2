<script lang="ts">
  import { Maximize2, Minimize2 } from 'lucide-svelte'
  import type { ModelFormat } from './model-viewer'

  type Props = {
    url: string
    format: ModelFormat
  }

  let { url, format }: Props = $props()

  let container = $state<HTMLDivElement>()
  let status = $state<'loading' | 'ready' | 'error'>('loading')
  let fullscreen = $state(false)

  $effect(() => {
    const update = () => {
      fullscreen = document.fullscreenElement !== null && document.fullscreenElement === container
    }
    document.addEventListener('fullscreenchange', update)
    return () => document.removeEventListener('fullscreenchange', update)
  })

  function toggleFullscreen() {
    if (fullscreen) void document.exitFullscreen()
    else void container?.requestFullscreen()
  }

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
  <button
    class="model-viewer-fullscreen"
    type="button"
    aria-label={fullscreen ? 'Exit fullscreen' : 'Fullscreen'}
    title={fullscreen ? 'Exit fullscreen (Esc)' : 'Fullscreen'}
    onclick={toggleFullscreen}
  >
    {#if fullscreen}
      <Minimize2 size={16} />
    {:else}
      <Maximize2 size={16} />
    {/if}
  </button>
</div>
