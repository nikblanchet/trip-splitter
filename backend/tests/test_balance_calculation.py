"""Tests for balance calculation logic."""

import httpx
import pytest
from unittest.mock import patch, AsyncMock, MagicMock
from app.services.settlement import calculate_balances


class TestCalculateBalances:
    """Tests for the calculate_balances function."""

    # Basic scenarios

    @pytest.mark.asyncio
    async def test_empty_trip_returns_zero_balances(self):
        """Trip with participants but no receipts should return zero balances."""
        mock_data = {
            "base_currency": "USD",
            "participants": [
                {"id": "p1", "trip_id": "trip1", "primary_alias": "Alice"},
                {"id": "p2", "trip_id": "trip1", "primary_alias": "Bob"},
            ],
            "receipts": [],
            "line_items": [],
            "item_assignments": [],
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [],
        }

        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=mock_data,
        ):
            balances = await calculate_balances("test-trip-id")

        assert balances == {"p1": 0.0, "p2": 0.0}

    @pytest.mark.asyncio
    async def test_single_receipt_payer_gets_full_credit(self):
        """Payer of a receipt should get full credit for the total amount."""
        mock_data = {
            "base_currency": "USD",
            "participants": [
                {"id": "p1", "trip_id": "trip1", "primary_alias": "Alice"},
            ],
            "receipts": [
                {
                    "id": "r1",
                    "trip_id": "trip1",
                    "payer_participant_id": "p1",
                    "total": 100.00,
                }
            ],
            "line_items": [],
            "item_assignments": [],
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [],
        }

        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=mock_data,
        ):
            balances = await calculate_balances("test-trip-id")

        # Alice paid $100, no items to consume, so she's owed $100
        assert balances["p1"] == 100.0

    @pytest.mark.asyncio
    async def test_all_participants_zero_when_no_receipts(self):
        """All participants should have zero balance when there are no receipts."""
        mock_data = {
            "base_currency": "USD",
            "participants": [
                {"id": "p1", "trip_id": "trip1", "primary_alias": "Alice"},
                {"id": "p2", "trip_id": "trip1", "primary_alias": "Bob"},
                {"id": "p3", "trip_id": "trip1", "primary_alias": "Carol"},
            ],
            "receipts": [],
            "line_items": [],
            "item_assignments": [],
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [],
        }

        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=mock_data,
        ):
            balances = await calculate_balances("test-trip-id")

        assert balances == {"p1": 0.0, "p2": 0.0, "p3": 0.0}

    # Share splitting

    @pytest.mark.asyncio
    async def test_equal_share_split_between_two_participants(self):
        """Two participants with equal shares should split item cost evenly."""
        mock_data = {
            "base_currency": "USD",
            "participants": [
                {"id": "p1", "trip_id": "trip1", "primary_alias": "Alice"},
                {"id": "p2", "trip_id": "trip1", "primary_alias": "Bob"},
            ],
            "receipts": [
                {
                    "id": "r1",
                    "trip_id": "trip1",
                    "payer_participant_id": "p1",
                    "total": 100.00,
                }
            ],
            "line_items": [
                {"id": "li1", "receipt_id": "r1", "amount": 100.00, "description": "Dinner"},
            ],
            "item_assignments": [
                {"id": "a1", "line_item_id": "li1", "participant_id": "p1", "shares": 1},
                {"id": "a2", "line_item_id": "li1", "participant_id": "p2", "shares": 1},
            ],
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [],
        }

        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=mock_data,
        ):
            balances = await calculate_balances("test-trip-id")

        # Alice paid $100, consumed $50 -> +$50 (is owed)
        # Bob paid $0, consumed $50 -> -$50 (owes)
        assert balances["p1"] == 50.0
        assert balances["p2"] == -50.0

    @pytest.mark.asyncio
    async def test_unequal_share_split_calculates_proportionally(self):
        """Unequal shares should split proportionally."""
        mock_data = {
            "base_currency": "USD",
            "participants": [
                {"id": "p1", "trip_id": "trip1", "primary_alias": "Alice"},
                {"id": "p2", "trip_id": "trip1", "primary_alias": "Bob"},
            ],
            "receipts": [
                {
                    "id": "r1",
                    "trip_id": "trip1",
                    "payer_participant_id": "p1",
                    "total": 90.00,
                }
            ],
            "line_items": [
                {"id": "li1", "receipt_id": "r1", "amount": 90.00, "description": "Drinks"},
            ],
            "item_assignments": [
                # Bob gets 2/3, Alice gets 1/3
                {"id": "a1", "line_item_id": "li1", "participant_id": "p1", "shares": 1},
                {"id": "a2", "line_item_id": "li1", "participant_id": "p2", "shares": 2},
            ],
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [],
        }

        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=mock_data,
        ):
            balances = await calculate_balances("test-trip-id")

        # Alice paid $90, consumed $30 (1/3 of $90) -> +$60 (is owed)
        # Bob paid $0, consumed $60 (2/3 of $90) -> -$60 (owes)
        assert balances["p1"] == 60.0
        assert balances["p2"] == -60.0

    @pytest.mark.asyncio
    async def test_participant_with_multiple_item_assignments(self):
        """Participant assigned to multiple items should sum all their shares."""
        mock_data = {
            "base_currency": "USD",
            "participants": [
                {"id": "p1", "trip_id": "trip1", "primary_alias": "Alice"},
                {"id": "p2", "trip_id": "trip1", "primary_alias": "Bob"},
            ],
            "receipts": [
                {
                    "id": "r1",
                    "trip_id": "trip1",
                    "payer_participant_id": "p1",
                    "total": 100.00,
                }
            ],
            "line_items": [
                {"id": "li1", "receipt_id": "r1", "amount": 40.00, "description": "Appetizer"},
                {"id": "li2", "receipt_id": "r1", "amount": 60.00, "description": "Main"},
            ],
            "item_assignments": [
                # Appetizer: Alice only
                {"id": "a1", "line_item_id": "li1", "participant_id": "p1", "shares": 1},
                # Main: Both split equally
                {"id": "a2", "line_item_id": "li2", "participant_id": "p1", "shares": 1},
                {"id": "a3", "line_item_id": "li2", "participant_id": "p2", "shares": 1},
            ],
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [],
        }

        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=mock_data,
        ):
            balances = await calculate_balances("test-trip-id")

        # Alice paid $100, consumed $40 + $30 = $70 -> +$30 (is owed)
        # Bob paid $0, consumed $30 -> -$30 (owes)
        assert balances["p1"] == 30.0
        assert balances["p2"] == -30.0

    # Unassigned items

    @pytest.mark.asyncio
    async def test_unassigned_items_split_equally_among_all(self):
        """Unassigned items should be split equally among all participants."""
        mock_data = {
            "base_currency": "USD",
            "participants": [
                {"id": "p1", "trip_id": "trip1", "primary_alias": "Alice"},
                {"id": "p2", "trip_id": "trip1", "primary_alias": "Bob"},
                {"id": "p3", "trip_id": "trip1", "primary_alias": "Carol"},
            ],
            "receipts": [
                {
                    "id": "r1",
                    "trip_id": "trip1",
                    "payer_participant_id": "p1",
                    "total": 90.00,
                }
            ],
            "line_items": [
                {"id": "li1", "receipt_id": "r1", "amount": 90.00, "description": "Shared meal"},
            ],
            "item_assignments": [],  # No assignments - split equally
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [],
        }

        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=mock_data,
        ):
            balances = await calculate_balances("test-trip-id")

        # Alice paid $90, consumed $30 -> +$60 (is owed)
        # Bob paid $0, consumed $30 -> -$30 (owes)
        # Carol paid $0, consumed $30 -> -$30 (owes)
        assert balances["p1"] == 60.0
        assert balances["p2"] == -30.0
        assert balances["p3"] == -30.0

    @pytest.mark.asyncio
    async def test_mixed_assigned_and_unassigned_items(self):
        """Trip with both assigned and unassigned items calculates correctly."""
        mock_data = {
            "base_currency": "USD",
            "participants": [
                {"id": "p1", "trip_id": "trip1", "primary_alias": "Alice"},
                {"id": "p2", "trip_id": "trip1", "primary_alias": "Bob"},
            ],
            "receipts": [
                {
                    "id": "r1",
                    "trip_id": "trip1",
                    "payer_participant_id": "p1",
                    "total": 80.00,
                }
            ],
            "line_items": [
                {"id": "li1", "receipt_id": "r1", "amount": 40.00, "description": "Bob's steak"},
                {"id": "li2", "receipt_id": "r1", "amount": 40.00, "description": "Shared dessert"},
            ],
            "item_assignments": [
                # Only Bob's steak is assigned
                {"id": "a1", "line_item_id": "li1", "participant_id": "p2", "shares": 1},
                # Dessert (li2) is unassigned - split equally
            ],
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [],
        }

        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=mock_data,
        ):
            balances = await calculate_balances("test-trip-id")

        # Alice paid $80, consumed $20 (half of dessert) -> +$60 (is owed)
        # Bob paid $0, consumed $40 (steak) + $20 (half dessert) = $60 -> -$60 (owes)
        assert balances["p1"] == 60.0
        assert balances["p2"] == -60.0

    # Direct payments

    @pytest.mark.asyncio
    async def test_direct_payment_adjusts_both_balances(self):
        """Direct payment should increase payer's balance and decrease recipient's."""
        mock_data = {
            "base_currency": "USD",
            "participants": [
                {"id": "p1", "trip_id": "trip1", "primary_alias": "Alice"},
                {"id": "p2", "trip_id": "trip1", "primary_alias": "Bob"},
            ],
            "receipts": [],
            "line_items": [],
            "item_assignments": [],
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [
                {
                    "id": "dp1",
                    "trip_id": "trip1",
                    "from_participant_id": "p2",  # Bob pays
                    "to_participant_id": "p1",    # Alice receives
                    "amount": 50.00,
                }
            ],
        }

        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=mock_data,
        ):
            balances = await calculate_balances("test-trip-id")

        # Bob paid $50 directly to Alice
        # Bob's balance: +$50 (he effectively "paid" into the trip)
        # Alice's balance: -$50 (she "received" from the trip)
        assert balances["p1"] == -50.0
        assert balances["p2"] == 50.0

    @pytest.mark.asyncio
    async def test_multiple_direct_payments_accumulate(self):
        """Multiple direct payments should accumulate correctly."""
        mock_data = {
            "base_currency": "USD",
            "participants": [
                {"id": "p1", "trip_id": "trip1", "primary_alias": "Alice"},
                {"id": "p2", "trip_id": "trip1", "primary_alias": "Bob"},
                {"id": "p3", "trip_id": "trip1", "primary_alias": "Carol"},
            ],
            "receipts": [],
            "line_items": [],
            "item_assignments": [],
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [
                {
                    "id": "dp1",
                    "trip_id": "trip1",
                    "from_participant_id": "p2",  # Bob pays Alice $30
                    "to_participant_id": "p1",
                    "amount": 30.00,
                },
                {
                    "id": "dp2",
                    "trip_id": "trip1",
                    "from_participant_id": "p3",  # Carol pays Alice $20
                    "to_participant_id": "p1",
                    "amount": 20.00,
                },
            ],
        }

        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=mock_data,
        ):
            balances = await calculate_balances("test-trip-id")

        # Alice received $30 + $20 = $50 -> -$50
        # Bob paid $30 -> +$30
        # Carol paid $20 -> +$20
        assert balances["p1"] == -50.0
        assert balances["p2"] == 30.0
        assert balances["p3"] == 20.0

    # Complex integration

    @pytest.mark.asyncio
    async def test_complex_trip_data_calculates_correctly(self, complex_trip_data):
        """Full trip with receipts, assignments, and payments calculates correctly."""
        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=complex_trip_data,
        ):
            balances = await calculate_balances("test-trip-id")

        # Let's calculate expected values manually:
        # Receipt: Alice paid $100
        # Line items:
        #   li1 ($40): Alice and Bob split equally (share 1 each) -> $20 each
        #   li2 ($30): Bob gets 2/3 ($20), Carol gets 1/3 ($10)
        #   li3 ($30): Unassigned, split among 3 -> $10 each
        # Direct payment: Bob pays Alice $10

        # Alice: +$100 (paid) - $20 (li1) - $10 (li3) - $10 (received from Bob) = +$60
        # Bob: +$0 (paid) - $20 (li1) - $20 (li2) - $10 (li3) + $10 (paid to Alice) = -$40
        # Carol: +$0 (paid) - $10 (li2) - $10 (li3) = -$20

        assert balances["p1"] == 60.0
        assert balances["p2"] == -40.0
        assert balances["p3"] == -20.0

    # Edge cases

    @pytest.mark.asyncio
    async def test_missing_participant_id_in_assignment_skipped(self):
        """Assignments with missing or invalid participant_id should be skipped."""
        mock_data = {
            "base_currency": "USD",
            "participants": [
                {"id": "p1", "trip_id": "trip1", "primary_alias": "Alice"},
            ],
            "receipts": [
                {
                    "id": "r1",
                    "trip_id": "trip1",
                    "payer_participant_id": "p1",
                    "total": 100.00,
                }
            ],
            "line_items": [
                {"id": "li1", "receipt_id": "r1", "amount": 100.00, "description": "Item"},
            ],
            "item_assignments": [
                # Valid assignment
                {"id": "a1", "line_item_id": "li1", "participant_id": "p1", "shares": 1},
                # Invalid: participant doesn't exist
                {"id": "a2", "line_item_id": "li1", "participant_id": "nonexistent", "shares": 1},
            ],
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [],
        }

        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=mock_data,
        ):
            balances = await calculate_balances("test-trip-id")

        # Alice paid $100, has 1 share out of 2 total shares for the item
        # But only her share counts toward her balance (nonexistent is skipped)
        # Item cost for Alice: $100 * (1/2) = $50
        # Balance: $100 - $50 = $50
        assert balances["p1"] == 50.0

    @pytest.mark.asyncio
    async def test_decimal_precision_maintained(self):
        """Decimal precision should be maintained and rounded to 2 decimal places."""
        mock_data = {
            "base_currency": "USD",
            "participants": [
                {"id": "p1", "trip_id": "trip1", "primary_alias": "Alice"},
                {"id": "p2", "trip_id": "trip1", "primary_alias": "Bob"},
                {"id": "p3", "trip_id": "trip1", "primary_alias": "Carol"},
            ],
            "receipts": [
                {
                    "id": "r1",
                    "trip_id": "trip1",
                    "payer_participant_id": "p1",
                    "total": 100.00,
                }
            ],
            "line_items": [
                # $100 split 3 ways = $33.333... each
                {"id": "li1", "receipt_id": "r1", "amount": 100.00, "description": "Dinner"},
            ],
            "item_assignments": [],  # Unassigned - split equally
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [],
        }

        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=mock_data,
        ):
            balances = await calculate_balances("test-trip-id")

        # Alice paid $100, consumed $33.33 (rounded) -> +$66.67
        # Bob paid $0, consumed $33.33 -> -$33.33
        # Carol paid $0, consumed $33.33 -> -$33.33
        # Note: due to rounding, these should add up close to 0

        # Verify 2 decimal place precision
        for balance in balances.values():
            rounded = round(balance, 2)
            assert abs(balance - rounded) < 0.001

        # Check approximate values (accounting for rounding)
        assert abs(balances["p1"] - 66.67) < 0.01
        assert abs(balances["p2"] - (-33.33)) < 0.01
        assert abs(balances["p3"] - (-33.33)) < 0.01

    @pytest.mark.asyncio
    async def test_receipt_with_no_payer_ignored(self):
        """Receipt with missing payer_participant_id should not add credit."""
        mock_data = {
            "base_currency": "USD",
            "participants": [
                {"id": "p1", "trip_id": "trip1", "primary_alias": "Alice"},
            ],
            "receipts": [
                {
                    "id": "r1",
                    "trip_id": "trip1",
                    "payer_participant_id": None,  # No payer
                    "total": 100.00,
                }
            ],
            "line_items": [],
            "item_assignments": [],
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [],
        }

        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=mock_data,
        ):
            balances = await calculate_balances("test-trip-id")

        # No credit given since no payer
        assert balances["p1"] == 0.0

    @pytest.mark.asyncio
    async def test_line_item_with_missing_amount_treated_as_zero(self):
        """Line item with missing amount should be treated as zero."""
        mock_data = {
            "base_currency": "USD",
            "participants": [
                {"id": "p1", "trip_id": "trip1", "primary_alias": "Alice"},
            ],
            "receipts": [
                {
                    "id": "r1",
                    "trip_id": "trip1",
                    "payer_participant_id": "p1",
                    "total": 50.00,
                }
            ],
            "line_items": [
                {"id": "li1", "receipt_id": "r1", "description": "No amount"},  # Missing amount
            ],
            "item_assignments": [
                {"id": "a1", "line_item_id": "li1", "participant_id": "p1", "shares": 1},
            ],
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [],
        }

        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=mock_data,
        ):
            balances = await calculate_balances("test-trip-id")

        # Alice paid $50, consumed $0 (no amount on item) -> +$50
        assert balances["p1"] == 50.0

    @pytest.mark.asyncio
    async def test_assignment_for_nonexistent_line_item_ignored(self):
        """Assignment referencing nonexistent line_item should be ignored."""
        mock_data = {
            "base_currency": "USD",
            "participants": [
                {"id": "p1", "trip_id": "trip1", "primary_alias": "Alice"},
            ],
            "receipts": [
                {
                    "id": "r1",
                    "trip_id": "trip1",
                    "payer_participant_id": "p1",
                    "total": 100.00,
                }
            ],
            "line_items": [
                {"id": "li1", "receipt_id": "r1", "amount": 100.00, "description": "Item"},
            ],
            "item_assignments": [
                {"id": "a1", "line_item_id": "li1", "participant_id": "p1", "shares": 1},
                # Reference to nonexistent line item
                {"id": "a2", "line_item_id": "nonexistent", "participant_id": "p1", "shares": 1},
            ],
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [],
        }

        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=mock_data,
        ):
            balances = await calculate_balances("test-trip-id")

        # Alice paid $100, consumed $100 -> $0
        assert balances["p1"] == 0.0

    @pytest.mark.asyncio
    async def test_multiple_receipts_with_different_payers(self):
        """Multiple receipts paid by different people should all contribute credit."""
        mock_data = {
            "base_currency": "USD",
            "participants": [
                {"id": "p1", "trip_id": "trip1", "primary_alias": "Alice"},
                {"id": "p2", "trip_id": "trip1", "primary_alias": "Bob"},
            ],
            "receipts": [
                {
                    "id": "r1",
                    "trip_id": "trip1",
                    "payer_participant_id": "p1",
                    "total": 60.00,
                },
                {
                    "id": "r2",
                    "trip_id": "trip1",
                    "payer_participant_id": "p2",
                    "total": 40.00,
                },
            ],
            "line_items": [
                {"id": "li1", "receipt_id": "r1", "amount": 60.00, "description": "Dinner"},
                {"id": "li2", "receipt_id": "r2", "amount": 40.00, "description": "Drinks"},
            ],
            "item_assignments": [],  # Split equally
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [],
        }

        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=mock_data,
        ):
            balances = await calculate_balances("test-trip-id")

        # Alice: paid $60, consumed $50 (half of $100) -> +$10
        # Bob: paid $40, consumed $50 -> -$10
        assert balances["p1"] == 10.0
        assert balances["p2"] == -10.0

    @pytest.mark.asyncio
    async def test_zero_share_assignment_contributes_nothing(self):
        """Assignment with zero share should not contribute to participant's consumption."""
        mock_data = {
            "base_currency": "USD",
            "participants": [
                {"id": "p1", "trip_id": "trip1", "primary_alias": "Alice"},
                {"id": "p2", "trip_id": "trip1", "primary_alias": "Bob"},
            ],
            "receipts": [
                {
                    "id": "r1",
                    "trip_id": "trip1",
                    "payer_participant_id": "p1",
                    "total": 100.00,
                }
            ],
            "line_items": [
                {"id": "li1", "receipt_id": "r1", "amount": 100.00, "description": "Item"},
            ],
            "item_assignments": [
                {"id": "a1", "line_item_id": "li1", "participant_id": "p1", "shares": 0},
                {"id": "a2", "line_item_id": "li1", "participant_id": "p2", "shares": 1},
            ],
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [],
        }

        with patch(
            "app.services.settlement.fetch_trip_data",
            new_callable=AsyncMock,
            return_value=mock_data,
        ):
            balances = await calculate_balances("test-trip-id")

        # Total shares = 0 + 1 = 1
        # Alice: paid $100, consumed $0 (0/1 of $100) -> +$100
        # Bob: paid $0, consumed $100 (1/1 of $100) -> -$100
        assert balances["p1"] == 100.0
        assert balances["p2"] == -100.0


class TestCalculateBalancesFromDatabaseRows:
    """Tests that run fetch_trip_data and calculate_balances together.

    The tests above replace fetch_trip_data, so they cannot notice a wrong
    column name or a missing filter. These answer its HTTP requests with rows
    that use the column names from supabase/migrations.
    """

    @pytest.fixture
    def supabase_tables(self):
        """Empty tables behind a fake Supabase REST API; tests add the rows.

        Like the real API, it returns soft-deleted rows unless the request
        asks for deleted_at=is.null. Set a table to None to make requests for it fail.
        """
        tables = {
            "trips": [{"base_currency": "USD"}],
            "participants": [],
            "receipts": [],
            "line_items": [],
            "item_assignments": [],
            "receipt_payments": [],
            "tax_lines": [],
            "direct_payments": [],
        }

        def handle_request(request: httpx.Request) -> httpx.Response:
            rows = tables[request.url.path.rsplit("/", 1)[-1]]
            if rows is None:
                return httpx.Response(500)
            if request.url.params.get("deleted_at") == "is.null":
                rows = [row for row in rows if row["deleted_at"] is None]
            return httpx.Response(200, json=rows)

        real_client = httpx.AsyncClient
        settings = MagicMock(
            supabase_url="https://test.supabase.co",
            supabase_service_key="test-service-key",
        )

        with (
            patch("app.services.settlement.get_settings", return_value=settings),
            patch(
                "app.services.settlement.httpx.AsyncClient",
                lambda: real_client(transport=httpx.MockTransport(handle_request)),
            ),
        ):
            yield tables

    @pytest.mark.asyncio
    async def test_uneven_split_uses_shares_column(self, supabase_tables):
        """Regression: the column is "shares"; reading "share" made every split even."""
        supabase_tables["participants"] = [
            {"id": "p1", "deleted_at": None},
            {"id": "p2", "deleted_at": None},
        ]
        supabase_tables["receipts"] = [
            {"id": "r1", "payer_participant_id": None, "total": 90.00, "deleted_at": None},
        ]
        supabase_tables["receipt_payments"] = [
            {"id": "rp1", "receipt_id": "r1", "participant_id": "p1", "amount": 90.00, "deleted_at": None},
        ]
        supabase_tables["line_items"] = [
            {"id": "li1", "receipt_id": "r1", "amount": 90.00, "deleted_at": None},
        ]
        supabase_tables["item_assignments"] = [
            {"id": "a1", "line_item_id": "li1", "participant_id": "p1", "shares": 1, "deleted_at": None},
            {"id": "a2", "line_item_id": "li1", "participant_id": "p2", "shares": 2, "deleted_at": None},
        ]

        balances = await calculate_balances("trip1")

        # p1 paid $90, consumed $30 (1/3) -> +$60
        # p2 paid $0, consumed $60 (2/3) -> -$60
        assert balances == {"p1": 60.0, "p2": -60.0}

    @pytest.mark.asyncio
    async def test_deleted_direct_payment_not_counted(self, supabase_tables):
        """Regression: payments deleted on the Settlements page still changed balances."""
        supabase_tables["participants"] = [
            {"id": "p1", "deleted_at": None},
            {"id": "p2", "deleted_at": None},
        ]
        supabase_tables["direct_payments"] = [
            {
                "id": "dp1",
                "from_participant_id": "p2",
                "to_participant_id": "p1",
                "amount": 50.00,
                "deleted_at": None,
            },
            {
                "id": "dp2",
                "from_participant_id": "p2",
                "to_participant_id": "p1",
                "amount": 20.00,
                "deleted_at": "2026-01-28T12:00:00+00:00",
            },
        ]

        balances = await calculate_balances("trip1")

        # Only the $50 payment that was not deleted counts
        assert balances == {"p1": -50.0, "p2": 50.0}

    @staticmethod
    def add_participants(tables, *participant_ids):
        """Add participants that have not been deleted."""
        tables["participants"] += [{"id": pid, "deleted_at": None} for pid in participant_ids]

    @staticmethod
    def add_receipt(
        tables,
        receipt_id,
        items,
        *,
        total,
        tip=None,
        taxes=(),
        currency="USD",
        receipt_date="2026-01-28",
        exchange_rate=None,
    ):
        """Add a receipt paid in full by p1.

        Each item is (amount, participant_ids). The participants share the item
        equally; an empty list leaves it unassigned.
        """
        tables["receipts"].append(
            {
                "id": receipt_id,
                "payer_participant_id": None,
                "total": total,
                "tip_amount": tip,
                "receipt_currency": currency,
                "receipt_date": receipt_date,
                "exchange_rate": exchange_rate,
                "created_at": "2026-01-30T09:00:00+00:00",
                "deleted_at": None,
            }
        )
        tables["receipt_payments"].append(
            {"receipt_id": receipt_id, "participant_id": "p1", "amount": total, "deleted_at": None}
        )
        tables["tax_lines"] += [
            {"receipt_id": receipt_id, "amount": amount, "deleted_at": None} for amount in taxes
        ]
        for number, (amount, participant_ids) in enumerate(items):
            item_id = f"{receipt_id}-item{number}"
            tables["line_items"].append(
                {"id": item_id, "receipt_id": receipt_id, "amount": amount, "deleted_at": None}
            )
            tables["item_assignments"] += [
                {"line_item_id": item_id, "participant_id": pid, "shares": 1, "deleted_at": None}
                for pid in participant_ids
            ]

    @pytest.mark.asyncio
    async def test_tax_and_tip_shared_in_proportion_to_items(self, supabase_tables):
        """Regression: the payer was credited for tax and tip, but nobody was charged."""
        self.add_participants(supabase_tables, "p1", "p2")
        self.add_receipt(
            supabase_tables,
            "r1",
            [(20.00, ["p1"]), (10.00, ["p2"])],
            taxes=[3.00],
            tip=6.00,
            total=39.00,
        )

        balances = await calculate_balances("trip1")

        # p1 paid $39, owes 2/3 of everything: $20 + $2 tax + $4 tip = $26 -> +$13
        # p2 paid $0, owes 1/3 of everything: $10 + $1 tax + $2 tip = $13 -> -$13
        assert balances == {"p1": 13.0, "p2": -13.0}

    @pytest.mark.asyncio
    async def test_tip_on_unassigned_items_split_among_everyone(self, supabase_tables):
        """Tip on an unassigned item should be split equally, like the item itself."""
        self.add_participants(supabase_tables, "p1", "p2", "p3")
        self.add_receipt(supabase_tables, "r1", [(90.00, [])], tip=9.00, total=99.00)

        balances = await calculate_balances("trip1")

        # $99 split three ways is $33 each; p1 paid all of it
        assert balances == {"p1": 66.0, "p2": -33.0, "p3": -33.0}

    @pytest.mark.asyncio
    async def test_tax_stays_on_its_own_receipt(self, supabase_tables):
        """Tax on one receipt should not be charged to people on another."""
        self.add_participants(supabase_tables, "p1", "p2")
        self.add_receipt(supabase_tables, "r1", [(50.00, ["p1"])], taxes=[10.00], total=60.00)
        # The total is $5 above the items so that the cap at the receipt total
        # cannot hide tax leaking in from r1
        self.add_receipt(supabase_tables, "r2", [(50.00, ["p2"])], total=55.00)

        balances = await calculate_balances("trip1")

        # p1 paid $115 and owes $60 for r1; p2 owes only the $50 item on r2
        assert balances == {"p1": 55.0, "p2": -50.0}

    @pytest.mark.asyncio
    async def test_tax_included_in_prices_not_charged_twice(self, supabase_tables):
        """Tax that is already part of the item prices should not be added again."""
        self.add_participants(supabase_tables, "p1", "p2")
        self.add_receipt(
            supabase_tables, "r1", [(116.00, ["p1", "p2"])], taxes=[16.00], total=116.00
        )

        balances = await calculate_balances("trip1")

        # The receipt total is $116, so each person owes $58, not half of $132
        assert balances == {"p1": 58.0, "p2": -58.0}

    @pytest.mark.asyncio
    async def test_deleted_tax_line_not_charged(self, supabase_tables):
        """A deleted tax line should not be charged to anyone."""
        self.add_participants(supabase_tables, "p1", "p2")
        self.add_receipt(
            supabase_tables, "r1", [(100.00, ["p1", "p2"])], taxes=[10.00], total=110.00
        )
        supabase_tables["tax_lines"][0]["deleted_at"] = "2026-01-28T12:00:00+00:00"

        balances = await calculate_balances("trip1")

        # Each person owes $50 for the item and none of the deleted $10
        assert balances == {"p1": 60.0, "p2": -50.0}

    @pytest.fixture
    def exchange_rates(self):
        """Rates the fake lookup knows, keyed by (from, to, date); any other fails."""
        rates = {}

        async def fake_fetch_rate(from_currency, to_currency, rate_date):
            key = (from_currency, to_currency, rate_date.isoformat())
            if key not in rates:
                raise ValueError(f"Could not fetch exchange rate for {from_currency} to {to_currency}")
            return rates[key], "frankfurter", False

        with patch("app.services.settlement.fetch_rate", fake_fetch_rate):
            yield rates

    @pytest.mark.asyncio
    async def test_foreign_receipt_converted_at_receipt_date_rate(
        self, supabase_tables, exchange_rates
    ):
        """Regression: 1,000 pesos used to count as $1,000."""
        exchange_rates["USD", "MXN", "2026-01-28"] = 20.0
        self.add_participants(supabase_tables, "p1", "p2")
        self.add_receipt(
            supabase_tables, "r1", [(900.00, ["p1", "p2"])], tip=100.00, total=1000.00, currency="MXN"
        )

        balances = await calculate_balances("trip1")

        # 1,000 MXN at 20 MXN per USD is $50, so each person owes $25
        assert balances == {"p1": 25.0, "p2": -25.0}

    @pytest.mark.asyncio
    async def test_rate_saved_on_receipt_used_instead_of_lookup(
        self, supabase_tables, exchange_rates
    ):
        """A rate someone entered for a receipt should beat the automatic one."""
        exchange_rates["USD", "MXN", "2026-01-28"] = 20.0
        self.add_participants(supabase_tables, "p1", "p2")
        self.add_receipt(
            supabase_tables,
            "r1",
            [(1000.00, ["p1", "p2"])],
            total=1000.00,
            currency="MXN",
            exchange_rate=25.0,
        )

        balances = await calculate_balances("trip1")

        # 1,000 MXN at the entered 25 MXN per USD is $40, so each person owes $20
        assert balances == {"p1": 20.0, "p2": -20.0}

    @pytest.mark.asyncio
    async def test_receipts_in_different_currencies_added_in_trip_currency(
        self, supabase_tables, exchange_rates
    ):
        """A trip that is not in USD should convert dollars and leave pesos alone."""
        supabase_tables["trips"] = [{"base_currency": "MXN"}]
        exchange_rates["MXN", "USD", "2026-01-28"] = 0.05
        self.add_participants(supabase_tables, "p1", "p2")
        self.add_receipt(supabase_tables, "r1", [(300.00, ["p2"])], total=300.00, currency="MXN")
        self.add_receipt(supabase_tables, "r2", [(10.00, ["p2"])], total=10.00, currency="USD")

        balances = await calculate_balances("trip1")

        # 300 MXN, plus 10 USD at 0.05 USD per MXN, which is 200 MXN
        assert balances == {"p1": 500.0, "p2": -500.0}

    @pytest.mark.asyncio
    async def test_receipt_without_date_uses_day_it_was_added(
        self, supabase_tables, exchange_rates
    ):
        """The receipt date is optional, so fall back to created_at for the rate."""
        exchange_rates["USD", "MXN", "2026-01-30"] = 20.0
        self.add_participants(supabase_tables, "p1", "p2")
        self.add_receipt(
            supabase_tables,
            "r1",
            [(1000.00, ["p2"])],
            total=1000.00,
            currency="MXN",
            receipt_date=None,
        )

        balances = await calculate_balances("trip1")

        assert balances == {"p1": 50.0, "p2": -50.0}

    @pytest.mark.asyncio
    async def test_foreign_direct_payments_converted(self, supabase_tables, exchange_rates):
        """Payments between people use a saved rate, or the rate on the payment date."""
        exchange_rates["USD", "MXN", "2026-02-01"] = 20.0
        self.add_participants(supabase_tables, "p1", "p2")
        payment = {
            "from_participant_id": "p2",
            "to_participant_id": "p1",
            "amount": 1000.00,
            "currency": "MXN",
            "payment_date": "2026-02-01",
            "created_at": "2026-02-03T09:00:00+00:00",
            "deleted_at": None,
        }
        supabase_tables["direct_payments"] = [
            {"id": "dp1", "exchange_rate": None, **payment},
            {"id": "dp2", "exchange_rate": 25.0, **payment},
        ]

        balances = await calculate_balances("trip1")

        # $50 at the looked-up 20, plus $40 at the entered 25
        assert balances == {"p1": -90.0, "p2": 90.0}

    @pytest.mark.asyncio
    async def test_missing_rate_raises_instead_of_guessing(self, supabase_tables, exchange_rates):
        """With no rate there is no right answer, so do not return a wrong one."""
        self.add_participants(supabase_tables, "p1", "p2")
        self.add_receipt(supabase_tables, "r1", [(1000.00, ["p2"])], total=1000.00, currency="MXN")

        with pytest.raises(ValueError, match="USD to MXN"):
            await calculate_balances("trip1")

    @pytest.mark.asyncio
    async def test_older_receipt_with_single_payer_converted(self, supabase_tables, exchange_rates):
        """Receipts from before receipt_payments existed need converting too."""
        exchange_rates["USD", "MXN", "2026-01-28"] = 20.0
        self.add_participants(supabase_tables, "p1", "p2")
        self.add_receipt(supabase_tables, "r1", [(1000.00, ["p2"])], total=1000.00, currency="MXN")
        supabase_tables["receipts"][0]["payer_participant_id"] = "p1"
        supabase_tables["receipt_payments"] = []

        balances = await calculate_balances("trip1")

        assert balances == {"p1": 50.0, "p2": -50.0}

    @pytest.mark.asyncio
    async def test_failed_trip_lookup_raises_instead_of_assuming_usd(self, supabase_tables):
        """Without the trip's currency, any balance could be in the wrong one."""
        supabase_tables["trips"] = None
        self.add_participants(supabase_tables, "p1")

        with pytest.raises(httpx.HTTPStatusError):
            await calculate_balances("trip1")
