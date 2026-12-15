/**
 * Get the exchange rate to save with a receipt or payment.
 *
 * Rates are how much of the foreign currency equals 1 unit of the trip's
 * currency, such as 17.15 for pesos on a USD trip.
 *
 * @param value - What the person typed, which can be blank
 * @param currency - Currency of the receipt or payment
 * @param baseCurrency - The trip's currency
 * @returns The typed rate, or null to let the backend use the rate for the date
 */
export function exchangeRateToSave(
  value: string,
  currency: string,
  baseCurrency: string
): number | null {
  if (currency === baseCurrency) return null

  const rate = parseFloat(value)
  return rate > 0 ? rate : null
}
