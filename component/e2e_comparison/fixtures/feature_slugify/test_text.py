from text import slugify

def test_basic():
    assert slugify('Hello World!') == 'hello-world'

def test_trim():
    assert slugify('  Foo_Bar  ') == 'foo-bar'

def test_multi():
    assert slugify('a---b__c') == 'a-b-c'
