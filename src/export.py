"""Saving who bought what to one CSV per person, e.g. data/alice_groceries.csv."""

import re

import pandas as pd

from receipt import amounts

# One row per item a person took. 'amount' is what they pay for it.
DATA_COLUMNS = ['receipt', 'uploaded', 'item', 'units', 'receipt_quantity', 'line_cost', 'amount']


def file_key(name):
    """The name used in a person's CSV file: lowercase, so 'Alice' and 'alice' both
    use alice_groceries.csv. Characters that aren't allowed in file names are removed."""
    return re.sub(r'[^\w\- ]', '', name.lower()).strip() or 'person'


def csv_path(folder, name):
    """Where a person's CSV lives, e.g. data/alice_groceries.csv."""
    return folder / f'{file_key(name)}_groceries.csv'


def rows_for(df, col, receipt, uploaded):
    """This receipt's items for one person (or Shared), ready to save."""
    units = df[col].astype(int)
    taken = units > 0  # True for rows this person took some of
    return pd.DataFrame({
        'receipt': receipt,
        'uploaded': uploaded,
        'item': df.loc[taken, 'Item'],
        'units': units[taken],
        'receipt_quantity': df.loc[taken, 'Quantity'],
        'line_cost': df.loc[taken, 'Cost'],
        'amount': amounts(df, col)[taken].round(2),
    }, columns=DATA_COLUMNS)


def export(df, tick_columns, folder, receipt, uploaded):
    """Write this receipt into folder/<name>_groceries.csv for everyone in
    tick_columns. This receipt's old rows are removed first, so exporting it
    again replaces what was saved instead of adding it twice.
    Raises OSError if a file can't be written (e.g. it's open in Excel)."""
    new = {csv_path(folder, col): rows_for(df, col, receipt, uploaded) for col in tick_columns}
    # Every existing file (in case someone was removed from this receipt) plus any new ones
    paths = set(folder.glob('*_groceries.csv')) | set(new)
    for path in paths:
        if path.exists():
            old = pd.read_csv(path, dtype={'receipt': str, 'receipt_quantity': str},
                              encoding='utf-8-sig')
            old = old[old['receipt'] != receipt]
        else:
            old = pd.DataFrame(columns=DATA_COLUMNS)
        parts = [p for p in (old, new.get(path)) if p is not None and not p.empty]
        if not parts and not path.exists():
            continue  # nothing to save for this person yet
        combined = pd.concat(parts) if parts else pd.DataFrame(columns=DATA_COLUMNS)
        # utf-8-sig so Excel shows characters like £ and é correctly
        combined.to_csv(path, index=False, encoding='utf-8-sig')