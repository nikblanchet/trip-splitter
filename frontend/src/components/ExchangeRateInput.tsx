import { useEffect, useId, useState } from 'react'
import { getExchangeRate } from '../lib/api'

interface ExchangeRateInputProps {
  baseCurrency: string
  currency: string
  date: string
  value: string
  onChange: (value: string) => void
}

/**
 * Optional exchange rate for an amount that is not in the trip's currency.
 *
 * When it is left blank, the backend uses the rate for the date. That rate is
 * shown as the placeholder so people can compare it with what they paid.
 * Renders nothing when there is nothing to convert.
 */
export default function ExchangeRateInput({
  baseCurrency,
  currency,
  date,
  value,
  onChange,
}: ExchangeRateInputProps) {
  const inputId = useId()
  const [lookup, setLookup] = useState<{ key: string; rate: number | null } | null>(null)

  const needsRate = currency !== baseCurrency
  const rateDate = date || new Date().toISOString().split('T')[0]
  const lookupKey = `${baseCurrency}-${currency}-${rateDate}`

  useEffect(() => {
    if (!needsRate) return

    let isCurrent = true
    getExchangeRate(baseCurrency, currency, rateDate)
      .then((result) => result.rate as number)
      .catch(() => null)
      .then((rate) => {
        if (isCurrent) setLookup({ key: lookupKey, rate })
      })

    return () => {
      isCurrent = false
    }
  }, [needsRate, baseCurrency, currency, rateDate, lookupKey])

  if (!needsRate) return null

  // Ignore a result for a currency or date that has since been changed
  const automaticRate = lookup?.key === lookupKey ? lookup.rate : undefined

  return (
    <div>
      <label htmlFor={inputId} className="block text-sm font-medium text-gray-700 mb-1">
        Exchange rate (optional)
      </label>
      <div className="flex items-center gap-2">
        <span className="text-gray-700 whitespace-nowrap">1 {baseCurrency} =</span>
        <input
          id={inputId}
          type="number"
          step="any"
          min="0"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={automaticRate?.toString()}
          className="w-full min-w-0 border border-gray-300 rounded-lg px-4 py-3 focus:outline-none focus:ring-2 focus:ring-blue-500 text-base min-h-[44px]"
        />
        <span className="text-gray-700">{currency}</span>
      </div>
      {automaticRate === null ? (
        <p className="mt-1 text-sm text-red-600">
          No automatic rate found. Enter one so balances can be calculated.
        </p>
      ) : (
        <p className="mt-1 text-sm text-gray-500">Leave blank to use the rate for the date.</p>
      )}
    </div>
  )
}
