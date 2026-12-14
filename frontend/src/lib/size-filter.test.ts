import { describe, expect, it } from 'vitest'
import { formatBytes, parseSizeInput } from './size-filter'

describe('parseSizeInput', () => {
  it('reads bare numbers as megabytes', () => {
    expect(parseSizeInput('5')).toBe(5_000_000)
    expect(parseSizeInput(' 0.5 ')).toBe(500_000)
  })

  it('reads decimal unit suffixes case-insensitively', () => {
    expect(parseSizeInput('200k')).toBe(200_000)
    expect(parseSizeInput('200 KB')).toBe(200_000)
    expect(parseSizeInput('1.5mb')).toBe(1_500_000)
    expect(parseSizeInput('2G')).toBe(2_000_000_000)
    expect(parseSizeInput('750 b')).toBe(750)
  })

  it('treats an empty field as no bound', () => {
    expect(parseSizeInput('')).toBeNull()
    expect(parseSizeInput('   ')).toBeNull()
  })

  it('rejects text that is not a size', () => {
    expect(parseSizeInput('big')).toBe('invalid')
    expect(parseSizeInput('5 TB')).toBe('invalid')
    expect(parseSizeInput('-3')).toBe('invalid')
  })
})

describe('formatBytes', () => {
  it('uses decimal units with one significant decimal below ten', () => {
    expect(formatBytes(512)).toBe('512 B')
    expect(formatBytes(1_800_000)).toBe('1.8 MB')
    expect(formatBytes(12_400)).toBe('12 KB')
    expect(formatBytes(4_768_065_977)).toBe('4.8 GB')
    expect(formatBytes(179_000_000)).toBe('179 MB')
  })
})
