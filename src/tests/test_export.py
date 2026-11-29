"""Tests for export.py: saving who bought what to one CSV per person.
Run from the project folder with:  python -m pytest"""

import pandas as pd
import pytest

from export import csv_path, export, file_key
from receipt import Item, make_table

PEOPLE = ['Alice', 'Bob', 'Shared']


def table(*rows, people=PEOPLE):
    """A receipt table from (quantity, name, price) rows, e.g. table((2, 'Cola', 3.0))."""
    return make_table([Item(quantity=q, name=n, price=p) for q, n, p in rows], people)


def read(path):
    """Open an exported CSV the same way the app writes it."""
    return pd.read_csv(path, encoding='utf-8-sig')


@pytest.mark.parametrize('name, expected', [
    ('Alice', 'alice'), ('alice', 'alice'), ('  Bob ', 'bob'),
    ('Jo/Ann', 'joann'),  # characters not allowed in file names are removed
    ('???', 'person'),    # nothing usable left
])
def test_file_key(name, expected):
    assert file_key(name) == expected


def test_export_writes_one_file_per_person(tmp_path):
    df = table((2, 'Cola', 3.00), (1, 'Milk', 1.50))
    df.loc[0, ['Alice', 'Bob']] = [1, 1]
    df.loc[1, 'Shared'] = 1
    export(df, PEOPLE, tmp_path, 'receipt1.jpg', '2026-11-27T12:30:00')

    assert sorted(p.name for p in tmp_path.iterdir()) == [
        'alice_groceries.csv', 'bob_groceries.csv', 'shared_groceries.csv']
    alice = read(csv_path(tmp_path, 'Alice'))
    assert alice['item'].tolist() == ['Cola']
    assert alice['amount'].tolist() == [1.50]


def test_exporting_again_replaces_instead_of_duplicating(tmp_path):
    df = table((1, 'Milk', 1.50))
    df.loc[0, 'Alice'] = 1
    export(df, PEOPLE, tmp_path, 'receipt1.jpg', 'now')
    # Change of mind: the milk was Bob's
    df.loc[0, ['Alice', 'Bob']] = [0, 1]
    export(df, PEOPLE, tmp_path, 'receipt1.jpg', 'now')

    assert read(csv_path(tmp_path, 'Alice')).empty
    assert read(csv_path(tmp_path, 'Bob'))['item'].tolist() == ['Milk']


def test_export_keeps_other_receipts(tmp_path):
    first = table((1, 'Bread', 1.20))
    first.loc[0, 'Alice'] = 1
    export(first, PEOPLE, tmp_path, 'receipt1.jpg', 'earlier')
    second = table((1, 'Milk', 1.50))
    second.loc[0, 'Alice'] = 1
    export(second, PEOPLE, tmp_path, 'receipt2.jpg', 'later')

    assert read(csv_path(tmp_path, 'Alice'))['item'].tolist() == ['Bread', 'Milk']


def test_same_name_different_case_shares_a_file(tmp_path):
    df = table((1, 'Milk', 1.50), people=['alice', 'Shared'])
    df.loc[0, 'alice'] = 1
    export(df, ['alice', 'Shared'], tmp_path, 'receipt1.jpg', 'now')
    assert csv_path(tmp_path, 'Alice') == csv_path(tmp_path, 'alice')
    assert read(csv_path(tmp_path, 'Alice'))['item'].tolist() == ['Milk']