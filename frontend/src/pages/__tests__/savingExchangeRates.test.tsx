/**
 * Checks what each screen sends to Supabase for an amount in pesos on a USD
 * trip. These use the real Supabase client with a fake server, so they cover
 * the table and column names that the balance calculation reads.
 */
import { describe, it, expect, beforeAll, beforeEach, afterAll, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'
import type { ReactElement } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import AddManualExpense from '../AddManualExpense'
import AddReceipt from '../AddReceipt'
import ReceiptDetail from '../ReceiptDetail'
import RecordPaymentModal from '../../components/RecordPaymentModal'

vi.hoisted(() => {
  vi.stubEnv('VITE_SUPABASE_URL', 'http://supabase.test')
  vi.stubEnv('VITE_SUPABASE_ANON_KEY', 'test-key')
  vi.stubEnv('VITE_API_URL', 'http://api.test')
})

// Choosing payers is not under test: one click has Alice pay the whole total
vi.mock('../../components/MultiPayerPicker', () => ({
  default: ({
    totalCents,
    onChange,
  }: {
    totalCents: number
    onChange: (payers: object[]) => void
  }) => (
    <button
      type="button"
      onClick={() => onChange([{ participantId: 'p1', participantName: 'Alice', amount: totalCents }])}
    >
      Alice pays
    </button>
  ),
}))

let savedReceiptRate: number | null = null
let saved: Record<string, Record<string, unknown>> = {}

const REST = 'http://supabase.test/rest/v1'
const server = setupServer(
  http.get('http://api.test/exchange-rate', () => HttpResponse.json({ rate: 17.1547 })),
  http.post('http://api.test/ocr/parse', () =>
    HttpResponse.json({
      vendor_name: 'Tienda',
      receipt_date: '2026-01-28',
      currency: 'MXN',
      line_items: [{ description: 'Tacos', unit_price_cents: 100000, quantity: 1 }],
      tax_lines: [],
      total_cents: 100000,
    })
  ),
  http.post('http://supabase.test/storage/v1/*', () => HttpResponse.json({ Key: 'receipt' })),
  http.get(`${REST}/trips`, () => HttpResponse.json({ id: 'trip-uuid', base_currency: 'USD' })),
  http.get(`${REST}/receipt_payments`, () => HttpResponse.json([])),
  http.get(`${REST}/active_receipts`, () =>
    HttpResponse.json({
      id: 'r1',
      receipt_date: '2026-01-28',
      receipt_currency: 'MXN',
      exchange_rate: savedReceiptRate,
      total: 1000,
      created_at: '2026-01-30T09:00:00+00:00',
      line_items: [],
      tax_lines: [],
    })
  ),
  http.post(`${REST}/:table`, async ({ request, params }) => {
    saved[params.table as string] = (await request.json()) as Record<string, unknown>
    return HttpResponse.json({ id: 'r1' }, { status: 201 })
  }),
  http.patch(`${REST}/receipts`, async ({ request }) => {
    const changes = (await request.json()) as { exchange_rate: number | null }
    savedReceiptRate = changes.exchange_rate
    return new HttpResponse(null, { status: 204 })
  })
)

beforeAll(() => {
  server.listen({ onUnhandledRequest: 'error' })
  URL.createObjectURL = () => 'blob:receipt' // Missing from jsdom, used for the image preview
})
beforeEach(() => {
  savedReceiptRate = null
  saved = {}
})
afterAll(() => {
  server.close()
  vi.unstubAllEnvs()
})

function renderPage(page: ReactElement) {
  return render(
    <MemoryRouter initialEntries={['/trip/ABC123/page/r1']}>
      <Routes>
        <Route path="/trip/:tripId/page/:receiptId" element={page} />
        <Route path="*" element={<p>Left the page</p>} />
      </Routes>
    </MemoryRouter>
  )
}

const rateField = () => screen.findByLabelText('Exchange rate (optional)')

describe('saving exchange rates', () => {
  it('saves the rate entered for a manual expense', async () => {
    const user = userEvent.setup()
    renderPage(<AddManualExpense />)

    await user.selectOptions(screen.getByDisplayValue('USD'), 'MXN')
    await user.type(await rateField(), '18.5')
    await user.type(screen.getByPlaceholderText('Description'), 'Tacos')
    fireEvent.change(screen.getByPlaceholderText('Amount'), { target: { value: '1000' } })
    await user.click(screen.getByText('Alice pays'))
    await user.click(screen.getByRole('button', { name: 'Add Expense' }))

    await screen.findByText('Left the page')
    expect(saved.receipts).toMatchObject({ receipt_currency: 'MXN', exchange_rate: 18.5, total: 1000 })
  })

  it('saves no rate for a scanned receipt when the field is left blank', async () => {
    const user = userEvent.setup()
    const { container } = renderPage(<AddReceipt />)

    await user.upload(
      container.querySelector<HTMLInputElement>('input[type="file"]')!,
      new File(['image'], 'receipt.jpg', { type: 'image/jpeg' })
    )
    await user.click(screen.getByRole('button', { name: 'Scan Receipt' }))
    await rateField()
    await user.click(screen.getByText('Alice pays'))
    await user.click(screen.getByRole('button', { name: 'Save Receipt' }))

    await screen.findByText('Left the page')
    expect(saved.receipts).toMatchObject({ receipt_currency: 'MXN', exchange_rate: null, total: 1000 })
  })

  it('saves the rate entered for a payment between people', async () => {
    const user = userEvent.setup()
    const onPaymentRecorded = vi.fn()
    render(
      <RecordPaymentModal
        tripId="trip-uuid"
        participants={[
          { id: 'p1', primary_alias: 'Alice' },
          { id: 'p2', primary_alias: 'Bob' },
        ]}
        baseCurrency="USD"
        isOpen
        onClose={() => {}}
        onPaymentRecorded={onPaymentRecorded}
      />
    )

    const [from, to, currency] = screen.getAllByRole('combobox')
    await user.selectOptions(from, 'Bob')
    await user.selectOptions(to, 'Alice')
    await user.type(screen.getByPlaceholderText('0.00'), '500')
    await user.selectOptions(currency, 'MXN')
    await user.type(await rateField(), '18.5')
    await user.click(screen.getByRole('button', { name: 'Record Payment' }))

    await waitFor(() => expect(onPaymentRecorded).toHaveBeenCalled())
    expect(saved.direct_payments).toMatchObject({ currency: 'MXN', exchange_rate: 18.5, amount: 500 })
  })

  it('clears a typed rate when the currency changes', async () => {
    const user = userEvent.setup()
    renderPage(<AddManualExpense />)

    await user.selectOptions(screen.getByDisplayValue('USD'), 'MXN')
    await user.type(await rateField(), '18.5')
    await user.selectOptions(screen.getByDisplayValue('MXN'), 'EUR')

    expect(await rateField()).toHaveValue(null)
  })

  it('lets people set the rate on an existing receipt, then go back to automatic', async () => {
    const user = userEvent.setup()
    renderPage(<ReceiptDetail />)

    expect(await screen.findByText('Automatic, from the receipt date')).toBeInTheDocument()
    const editRate = () =>
      user.click(screen.getByText('Exchange Rate').parentElement!.querySelector('button')!)

    await editRate()
    await user.type(await rateField(), '18.5')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('1 USD = 18.5 MXN')).toBeInTheDocument()
    expect(savedReceiptRate).toBe(18.5)

    await editRate()
    await user.clear(await rateField())
    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('Automatic, from the receipt date')).toBeInTheDocument()
    expect(savedReceiptRate).toBeNull()
  })
})
