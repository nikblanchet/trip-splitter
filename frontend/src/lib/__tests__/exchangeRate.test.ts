import { describe, it, expect } from 'vitest'
import { exchangeRateToSave } from '../exchangeRate'

describe('exchangeRateToSave', () => {
  it('returns the typed rate for a foreign currency', () => {
    expect(exchangeRateToSave('17.15', 'MXN', 'USD')).toBe(17.15)
  })

  it('returns null when left blank, so the automatic rate is used', () => {
    expect(exchangeRateToSave('', 'MXN', 'USD')).toBeNull()
  })

  it('returns null for rates that cannot be used to convert', () => {
    expect(exchangeRateToSave('0', 'MXN', 'USD')).toBeNull()
    expect(exchangeRateToSave('-5', 'MXN', 'USD')).toBeNull()
  })

  it("returns null in the trip's own currency, even if a rate was typed", () => {
    expect(exchangeRateToSave('17.15', 'USD', 'USD')).toBeNull()
  })
})
