"""The receipt as a table: turning the AI's reply into rows, and working out
what each person pays. Nothing in here touches the screen, so it's easy to test."""

import pandas as pd

ITEM_COLUMNS = ['Quantity', 'Item', 'Cost']  # the columns that come from the receipt
SHARED = 'Shared'                            # extra column for shared items


def count_of(quantity):
    """How many separate units a Quantity is, e.g. '5' -> 5.
    Anything that isn't a whole number (like '0.45kg') counts as 1 item."""
    try:
        n = float(str(quantity).strip().rstrip('xX'))
    except ValueError:
        return 1
    return int(n) if n >= 1 and n.is_integer() else 1


def parse(text, tick_columns):
    """Turn the AI's 'quantity|item|price' lines into a table with one column
    per person (plus Shared), given as tick_columns.
    Every item starts with nothing assigned to anyone."""
    rows = []
    for line in text.strip().splitlines():
        parts = [p.strip() for p in line.split('|')]
        if len(parts) != 3:
            continue  # not an item line (e.g. a blank line or extra chatter)
        quantity, item, cost = parts
        try:
            cost = float(cost.lstrip('£$€'))  # a number, so it can be added up
        except ValueError:
            continue  # skips lines like a header or "TOTAL" with no usable price
        rows.append([quantity, item, cost] + [0] * len(tick_columns))
    return pd.DataFrame(rows, columns=ITEM_COLUMNS + list(tick_columns))


def amounts(df, col):
    """What person (or Shared) `col` pays for each row. Cost is the price for
    the whole row, so someone who took 3 of 5 pays 3/5 of it."""
    return df['Cost'] * df[col].astype(float) / df['Quantity'].map(count_of)