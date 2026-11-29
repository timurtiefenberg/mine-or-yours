"""Tests for receipt.py: turning the AI's items into a table and working out who pays what.
Run from the project folder with:  python -m pytest"""

import pytest

from receipt import Item, amounts, count_of, make_table

PEOPLE = ['Alice', 'Bob', 'Shared']


@pytest.mark.parametrize('quantity, expected', [
    (5, 5), (1, 1), ('3', 3), ('2.0', 2),
    (0, 1),       # a 0 from the model still counts as one item
    ('0.45', 1),  # weighed item
    ('kg', 1),    # not a number at all
])
def test_count_of(quantity, expected):
    assert count_of(quantity) == expected


def test_make_table_from_items():
    items = [Item(quantity=2, name='Milk', price=1.50), Item(quantity=1, name='Bread', price=0.95)]
    df = make_table(items, PEOPLE)
    assert list(df.columns) == ['Quantity', 'Item', 'Cost', 'Alice', 'Bob', 'Shared']
    assert df['Quantity'].tolist() == [2, 1]
    assert df['Item'].tolist() == ['Milk', 'Bread']
    assert df['Cost'].tolist() == [1.50, 0.95]
    assert (df[PEOPLE] == 0).all().all()  # nothing assigned yet


def test_make_table_skips_items_with_no_name():
    items = [Item(quantity=1, name='  ', price=0.0), Item(quantity=1, name=' Milk ', price=1.50)]
    assert make_table(items, PEOPLE)['Item'].tolist() == ['Milk']


def test_make_table_with_no_items_is_empty():
    df = make_table([], PEOPLE)
    assert df.empty
    assert list(df.columns) == ['Quantity', 'Item', 'Cost', 'Alice', 'Bob', 'Shared']


def test_item_reads_the_models_json():
    # The reply Gemini sends with structured output, turned into an Item
    item = Item.model_validate_json('{"quantity": 3, "name": "Apples", "price": 2.4}')
    assert item == Item(quantity=3, name='Apples', price=2.4)


def test_amounts_split_by_count():
    items = [Item(quantity=5, name='Apples', price=5.00), Item(quantity=1, name='Milk', price=1.50)]
    df = make_table(items, PEOPLE)
    df.loc[0, ['Alice', 'Bob']] = [3, 2]  # Alice 3 apples, Bob 2
    df.loc[1, 'Alice'] = 1                # Alice the milk
    assert amounts(df, 'Alice').sum() == pytest.approx(4.50)
    assert amounts(df, 'Bob').sum() == pytest.approx(2.00)
    assert amounts(df, 'Shared').sum() == 0