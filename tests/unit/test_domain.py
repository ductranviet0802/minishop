from copy import deepcopy
from types import SimpleNamespace

import pytest

from app.errors import DomainError
from app.seed import load_manifest, manifest_rows
from app.services import require_open_cart, require_placed_order, total_amount


@pytest.mark.parametrize(
    ("items", "expected"),
    [([], 0), ([{"line_total": 80_000}, {"line_total": 90_000}], 170_000)],
)
def test_total_amount(items, expected):
    assert total_amount(items) == expected


@pytest.mark.parametrize(
    ("require_status", "allowed_status", "rejected_status", "code"),
    [
        (require_open_cart, "OPEN", "CHECKED_OUT", "CART_ALREADY_CHECKED_OUT"),
        (require_placed_order, "PLACED", "CANCELLED", "ORDER_ALREADY_CANCELLED"),
    ],
)
def test_state_transition_guards(require_status, allowed_status, rejected_status, code):
    require_status(SimpleNamespace(status=allowed_status))
    with pytest.raises(DomainError) as conflict:
        require_status(SimpleNamespace(status=rejected_status))
    assert (conflict.value.status_code, conflict.value.code) == (409, code)


def test_fixture_rows_reference_the_expected_tables_without_mutating_manifest():
    manifest = load_manifest()
    original = deepcopy(manifest)
    rows = manifest_rows(manifest)

    assert {table.name: len(values) for table, values in rows} == {
        "products": 4,
        "customers": 2,
        "carts": 9,
        "cart_items": 10,
        "orders": 3,
        "order_items": 4,
    }
    assert manifest == original


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (lambda manifest: manifest["orders"][0].update(totalAmount=5), "totalAmount"),
        (lambda manifest: manifest["carts"][0].update(customer="UNKNOWN"), "UNKNOWN"),
        (lambda manifest: manifest["products"][1].update(key="MUG"), "duplicate alias"),
    ],
)
def test_fixture_rows_reject_inconsistent_data(edit, message):
    manifest = load_manifest()
    edit(manifest)
    with pytest.raises(ValueError, match=message):
        manifest_rows(manifest)
