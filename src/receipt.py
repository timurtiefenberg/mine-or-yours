"""The receipt as a table: turning the AI's reply into rows, and working out
what each person pays. Nothing in here touches the screen, so it's easy to test."""

import pandas as pd
from pydantic import BaseModel, Field

ITEM_COLUMNS = ['Quantity', 'Item', 'Cost']  # the columns that come from the receipt
SHARED = 'Shared'                            # extra column for shared items

class Item(BaseModel):
    """One item on the receipt. This is also the exact shape the AI model is told
    to reply in (see receipt_reader.py), and it reads these descriptions."""
    quantity: int = Field(description='How many were bought. Use 1 for items sold by weight.')
    name: str = Field(description='The item name as printed on the receipt.')
    price: float = Field(description='Price for the whole line after any discount, '
                                     'e.g. 1.50 for 2 milk at 0.75 each. No currency symbol.')

def count_of(quantity):
    """How many separate units a Quantity is, e.g. '5' -> 5.
    Anything that isn't a whole number (like '0.45kg') counts as 1 item."""
    try:
        n = float(str(quantity).strip().rstrip('xX'))
    except ValueError:
        return 1
    return int(n) if n >= 1 and n.is_integer() else 1


def make_table(items, tick_columns):
    """Turn the AI's list of Items into a table with one column per person
    (plus Shared), given as tick_columns.
    Every item starts with nothing assigned to anyone."""
    rows = [[item.quantity, item.name.strip(), item.price] + [0] * len(tick_columns)
            for item in items
            if item.name.strip()]  # skip any item that came back with no name
    return pd.DataFrame(rows, columns=ITEM_COLUMNS + list(tick_columns))


def amounts(df, col):
    """What person (or Shared) `col` pays for each row. Cost is the price for
    the whole row, so someone who took 3 of 5 pays 3/5 of it."""
    return df['Cost'] * df[col].astype(float) / df['Quantity'].map(count_of)