from calc import average

def test_basic():
    assert average([2, 4]) == 3

def test_empty():
    assert average([]) == 0
