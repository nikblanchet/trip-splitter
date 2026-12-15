import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import ExchangeRateInput from '../ExchangeRateInput'
import { getExchangeRate } from '../../lib/api'

vi.mock('../../lib/api', () => ({ getExchangeRate: vi.fn() }))

const props = {
  baseCurrency: 'USD',
  currency: 'MXN',
  date: '2026-01-28',
  value: '',
  onChange: () => {},
}

describe('ExchangeRateInput', () => {
  beforeEach(() => {
    vi.mocked(getExchangeRate).mockReset().mockResolvedValue({ rate: 17.1547 })
  })

  it("shows nothing for the trip's own currency", () => {
    const { container } = render(<ExchangeRateInput {...props} currency="USD" />)

    expect(container).toBeEmptyDOMElement()
    expect(getExchangeRate).not.toHaveBeenCalled()
  })

  it('shows the automatic rate for the date as the placeholder', async () => {
    render(<ExchangeRateInput {...props} />)

    expect(await screen.findByPlaceholderText('17.1547')).toBeInTheDocument()
    expect(getExchangeRate).toHaveBeenCalledWith('USD', 'MXN', '2026-01-28')
  })

  it('asks for a rate when there is no automatic one', async () => {
    vi.mocked(getExchangeRate).mockRejectedValue(new Error('Not Found'))
    render(<ExchangeRateInput {...props} />)

    expect(await screen.findByText(/No automatic rate found/)).toBeInTheDocument()
  })

  it('ignores a slow result for a date that has been changed', async () => {
    let finishFirst: (result: { rate: number }) => void = () => {}
    vi.mocked(getExchangeRate)
      .mockReturnValueOnce(new Promise((resolve) => (finishFirst = resolve)))
      .mockResolvedValueOnce({ rate: 19.782 })

    const { rerender } = render(<ExchangeRateInput {...props} />)
    rerender(<ExchangeRateInput {...props} date="2026-12-15" />)
    await screen.findByPlaceholderText('19.782')
    finishFirst({ rate: 17.1547 })
    await Promise.resolve()

    expect(screen.getByPlaceholderText('19.782')).toBeInTheDocument()
  })
})
