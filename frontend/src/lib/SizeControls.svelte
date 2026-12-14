<script lang="ts">
  import { type SizeSort, parseSizeInput } from './size-filter'

  export type SizeFilter = {
    sort: SizeSort
    minSizeBytes: number | null
    maxSizeBytes: number | null
  }

  type Props = {
    onChange: (filter: SizeFilter) => void
  }

  let { onChange }: Props = $props()

  let sort = $state<SizeSort>('relevance')
  let minText = $state('')
  let maxText = $state('')

  const minParsed = $derived(parseSizeInput(minText))
  const maxParsed = $derived(parseSizeInput(maxText))
  const rangeInverted = $derived(
    typeof minParsed === 'number' && typeof maxParsed === 'number' && minParsed > maxParsed
  )

  function bound(parsed: number | null | 'invalid') {
    return parsed === 'invalid' || rangeInverted ? null : parsed
  }

  function report() {
    onChange({ sort, minSizeBytes: bound(minParsed), maxSizeBytes: bound(maxParsed) })
  }
</script>

<div class="size-controls" role="group" aria-label="Size filter and sort">
  <select aria-label="Sort results" bind:value={sort} onchange={report}>
    <option value="relevance">Relevance</option>
    <option value="size_desc">Largest</option>
    <option value="size_asc">Smallest</option>
  </select>
  <input
    type="text"
    inputmode="decimal"
    autocomplete="off"
    placeholder="Min MB"
    title="Minimum file size: a number in MB, or e.g. 500k, 2g"
    aria-label="Minimum file size"
    aria-invalid={minParsed === 'invalid'}
    bind:value={minText}
    oninput={report}
  />
  <input
    type="text"
    inputmode="decimal"
    autocomplete="off"
    placeholder="Max MB"
    title="Maximum file size: a number in MB, or e.g. 500k, 2g"
    aria-label="Maximum file size"
    aria-invalid={maxParsed === 'invalid' || rangeInverted}
    bind:value={maxText}
    oninput={report}
  />
</div>
