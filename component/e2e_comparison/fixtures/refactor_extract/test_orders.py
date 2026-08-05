import pytest
from orders import create_order, update_order

def test_create():
    assert create_order({'id': 1, 'qty': 2})['status'] == 'created'

def test_update():
    assert update_order({'id': 1, 'qty': 2})['status'] == 'updated'

def test_missing_id():
    with pytest.raises(ValueError):
        create_order({'qty': 1})

def test_bad_qty():
    with pytest.raises(ValueError):
        update_order({'id': 1, 'qty': 0})
