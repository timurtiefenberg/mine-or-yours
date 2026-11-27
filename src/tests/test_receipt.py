"""Tests for receipt.py: reading the AI's reply and working out who pays what.
Run from the project folder with:  python -m pytest"""

import pytest

from receipt import amounts, count_of, parse

PEOPLE = ['Alice', 'Bob', 'Shared']


@pytest.mark.parametrize('quantity, expected', [
    ('5', 5), ('1', 1), (' 3 ', 3), ('2x', 2), ('2.0', 2),
    ('0.45', 1),  # weighed item
    ('kg', 1),    # not a number at all
])
def test_count_of(quantity, expected):
    assert count_of(quantity) == expected


def test_parse_reads_item_lines():
    df = parse('2|Milk|1.50\n1|Bread|£0.95', PEOPLE)
    assert list(df.columns) == ['Quantity', 'Item', 'Cost', 'Alice', 'Bob', 'Shared']
    assert df['Item'].tolist() == ['Milk', 'Bread']
    assert df['Cost'].tolist() == [1.50, 0.95]
    assert (df[PEOPLE] == 0).all().all()  # nothing assigned yet


def test_parse_skips_lines_that_are_not_items():
    text = 'Here are the items:\n2|Milk|1.50\nquantity|item|price\n\nTOTAL|3.00'
    assert parse(text, PEOPLE)['Item'].tolist() == ['Milk']


def test_amounts_split_by_count():
    df = parse('5|Apples|5.00\n1|Milk|1.50', PEOPLE)
    df.loc[0, ['Alice', 'Bob']] = [3, 2]  # Alice 3 apples, Bob 2
    df.loc[1, 'Alice'] = 1                # Alice the milk
    assert amounts(df, 'Alice').sum() == pytest.approx(4.50)
    assert amounts(df, 'Bob').sum() == pytest.approx(2.00)
    assert amounts(df, 'Shared').sum() == 0