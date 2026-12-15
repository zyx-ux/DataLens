import { describe, expect, it } from 'vitest'
import { formatBytes, formatNumber, missingRate } from './format'

describe('dataset display formats', () => {
  it('uses binary file units', () => {
    expect(formatBytes(900)).toBe('900 B')
    expect(formatBytes(1536)).toBe('1.5 KiB')
    expect(formatBytes(10 * 1024 ** 2)).toBe('10 MiB')
  })

  it('keeps zero separate from unavailable values and preserves tiny numbers', () => {
    expect(formatNumber(0)).toBe('0')
    expect(formatNumber(null)).toBe('—')
    expect(formatNumber(0.000025)).toBe('2.5E-5')
  })

  it('calculates the missing rate across all cells and handles zero cells', () => {
    expect(missingRate(1, 4, 5)).toBe('5.0%')
    expect(missingRate(0, 0, 0)).toBe('0.0%')
  })
})
