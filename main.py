"""MineOrYours: upload a photo of a receipt, let an AI model read the items,
then tick who each item belongs to and see everyone's total.
Items bought more than once (e.g. 5 apples) can be split by count, e.g. 3 and 2.

This file is the window: everything you see and click. The other files are
  receipt_reader.py  sends the photo to the AI model
  receipt.py         turns the reply into a table and works out who pays what
  export.py          saves the results to CSV files"""

import os
import sys
import re

import multiprocessing
from datetime import datetime
from pathlib import Path

import pandas as pd
from nicegui import app, native, run, ui

from export import export, file_key
from receipt import ITEM_COLUMNS, SHARED, amounts, count_of, make_table
from receipt_reader import extract


# ---------------------------------------------------------------------------
# Folders and logging
# ---------------------------------------------------------------------------

# Where the app lives. When packaged as an .exe, __file__ points to a temporary
# folder that is deleted on exit, so use the folder the .exe sits in instead.
if getattr(sys, 'frozen', False):
    BASE = Path(sys.executable).parent
else:
    BASE = Path(__file__).parent

# A packaged app has no console window, so print() and error messages have
# nowhere to go. Send them to log.txt next to the app instead.
if sys.stdout is None:
    sys.stdout = sys.stderr = open(BASE / 'log.txt', 'a')

# Uploaded receipt photos are saved here (receipt1.png, receipt2.jpg, ...).
INPUTS = BASE / 'inputs'
INPUTS.mkdir(exist_ok=True)

# Who-bought-what is saved here, one CSV per person
# (alice_groceries.csv, bob_groceries.csv, shared_groceries.csv).
DATA = BASE / 'data'
DATA.mkdir(exist_ok=True)


# ---------------------------------------------------------------------------
# The app's current state
# ---------------------------------------------------------------------------

MAX_PEOPLE = 10

PEOPLE = []  # the names typed in at start-up, e.g. ['Alice', 'Bob']


def tick_columns():
    """The checkbox columns: one per person, then Shared."""
    return PEOPLE + [SHARED]


def columns():
    """Every column in the table, in the order they appear on screen."""
    return ITEM_COLUMNS + tick_columns()


# The current receipt; replaced on each upload. Each person/Shared column holds
# how many units of that row they took (0 = none; for a single item, 1 = ticked).
df = pd.DataFrame(columns=columns())

current_receipt = None  # file name of the receipt on screen, e.g. 'receipt3.jpg'
uploaded_at = None      # when it was uploaded, e.g. '2026-11-27T12:30:00'


# ---------------------------------------------------------------------------
# Choosing who is splitting the bill
# ---------------------------------------------------------------------------

wanted = 2   # how many people the setup box is currently asking for
draft = []   # names typed so far in the setup box (kept if the number changes)


def people_count(value):
    """Turn whatever is in the number box into a whole number from 1 to MAX_PEOPLE."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = 1
    return max(1, min(MAX_PEOPLE, n))


def on_count_change(value):
    """Runs when the 'How many people?' number changes: show that many name boxes."""
    global wanted
    if value is None:
        return  # the box is empty while the user is typing; wait for a number
    wanted = people_count(value)
    name_fields.refresh()


def remember_name(n, value):
    """Store what's typed in name box n, so it isn't lost when the boxes are redrawn."""
    draft[n] = value or ''


@ui.refreshable
def name_fields():
    """One text box per person. name_fields.refresh() redraws them when the number changes."""
    draft.extend([''] * (wanted - len(draft)))  # make room for any new people
    for n in range(wanted):
        # n=n "freezes" the current value for this box, same trick as the checkboxes.
        ui.input(f'Person {n + 1}', value=draft[n],
                 on_change=lambda e, n=n: remember_name(n, e.value)) \
            .classes('w-full').on('keydown.enter', confirm_people)  # Enter = Done


def set_people(names):
    """Use these names as the checkbox columns. Items already on screen are kept,
    but who-has-what is cleared because the columns have changed."""
    global PEOPLE, df
    PEOPLE = names
    df = df[ITEM_COLUMNS].copy()
    for col in tick_columns():
        df[col] = 0
    people_summary.refresh()
    table.refresh()
    uploader.enable()


def confirm_people():
    """Runs when 'Done' is clicked in the setup box: check the names, then use them."""
    names = [name.strip() for name in draft[:wanted]]
    reserved = {file_key(c) for c in ITEM_COLUMNS + [SHARED]}

    if any(not name for name in names):
        ui.notify('Please enter a name for everyone.', type='warning')
        return
    # Compare by file name, so 'Alice' and 'alice' (which would share alice_groceries.csv) count as the same
    if len({file_key(name) for name in names}) != len(names):
        ui.notify('Each person needs a different name.', type='warning')
        return
    if any(file_key(name) in reserved for name in names):
        ui.notify('Quantity, Item, Cost and Shared are already column names. '
                  'Please pick another name.', type='warning')
        return

    set_people(names)
    setup.close()


@ui.refreshable
def people_summary():
    """The line at the top showing who is splitting, with a button to change it."""
    if not PEOPLE:
        return  # nobody chosen yet; the setup box is open
    with ui.row().classes('items-center gap-3'):
        ui.label(f'Splitting between: {", ".join(PEOPLE)}')
        ui.button('Change people', on_click=setup.open).props('flat dense')


# ---------------------------------------------------------------------------
# Exporting
# ---------------------------------------------------------------------------

def on_export():
    """Runs when 'Export to CSV' is clicked: save the receipt on screen to data/."""
    if current_receipt is None:
        return  # nothing uploaded yet
    try:
        export(df, tick_columns(), DATA, current_receipt, uploaded_at)
    except OSError as err:
        # Usually means the file is open in Excel, which locks it on Windows
        ui.notify(f"Couldn't save to {err.filename or 'the data folder'}. "
                  'Is it open in another program?', type='negative')
        return
    ui.notify(f'Exported {current_receipt} to the data folder.', type='positive')


# ---------------------------------------------------------------------------
# Checkboxes and totals
# ---------------------------------------------------------------------------

boxes = {}   # (row, column) -> checkbox or number box, so one can change the others
totals = {}  # column -> label at the bottom
left = {}    # row -> "2 of 5 not assigned" label, only for items bought more than once
steppers = {}  # (row, column) -> its (−, +) buttons, so they can be greyed out at the limits


def money(amount):
    """Format a number as pounds, e.g. 3.5 -> '£3.50'."""
    return f'£{amount:.2f}'


def update_totals():
    """Recalculate each person's total at the bottom of the table."""
    for col in tick_columns():
        totals[col].set_text(money(amounts(df, col).sum()))


def update_left(r):
    """Show how many units of row r nobody has been given yet."""
    if r not in left:
        return  # single item, no counter
    qty = count_of(df.at[r, 'Quantity'])
    given = sum(int(df.at[r, c]) for c in tick_columns())
    left[r].set_text(f'{qty - given} of {qty} not assigned' if given < qty else '')


def on_tick(r, col, value):
    """Runs whenever a checkbox changes (rows with a single item)."""
    df.at[r, col] = 1 if value else 0  # remember the tick in the table
    if value:
        # Only one box per row: ticking this one unticks all the others.
        for other in tick_columns():
            if other != col:
                boxes[(r, other)].value = False
    update_totals()


def update_limits(r):
    """Let each number box in row r go up only as far as the units still free,
    so the up arrow stops once every unit has an owner."""
    if r not in left:
        return  # single item, no number boxes
    qty = count_of(df.at[r, 'Quantity'])
    given = sum(int(df.at[r, c]) for c in tick_columns())
    for col in tick_columns():
        units = int(df.at[r, col])
        limit = units + qty - given
        boxes[(r, col)].max = limit
        minus, plus = steppers[(r, col)]
        minus.set_enabled(units > 0)     # grey out − at 0
        plus.set_enabled(units < limit)  # grey out + when nothing is left to give


def step(r, col, delta):
    """Runs when a − or + button is clicked: change that box by one.
    Setting the value runs on_units, which keeps it within the limits."""
    box = boxes[(r, col)]
    box.value = int(box.value or 0) + delta


def on_units(r, col, value):
    """Runs whenever a number box changes (rows bought more than once)."""
    box = boxes[(r, col)]
    qty = count_of(df.at[r, 'Quantity'])
    others = sum(int(df.at[r, c]) for c in tick_columns() if c != col)
    units = max(0, int(value or 0))   # an empty box counts as 0
    units = min(units, qty - others)  # can't hand out more than were bought
    df.at[r, col] = units
    if value is not None and value != units:
        # Put the corrected number back in the box. NiceGUI doesn't send a change
        # made inside a box's own on_change to the screen, so push it with update().
        box.value = units
        box.update()
    update_limits(r)
    update_left(r)
    update_totals()


# ---------------------------------------------------------------------------
# The table on screen
# ---------------------------------------------------------------------------

@ui.refreshable
def table():
    """Draw the items table. table.refresh() redraws it after a new upload
    or when the people change."""
    boxes.clear()
    totals.clear()
    left.clear()
    steppers.clear()
    if df.empty:
        return  # nothing uploaded yet
    with ui.grid(columns=len(columns())).classes('items-center gap-x-8'):
        # Header row
        for col in columns():
            ui.label(col).classes('font-bold')

        # One row per item: 3 labels, then a box for each person and Shared.
        # A single item gets checkboxes; several of the same item get number boxes
        # so they can be split, e.g. 3 for one person and 2 for another.
        for r, row in df.iterrows():
            qty = count_of(row['Quantity'])
            ui.label(str(row['Quantity']))
            with ui.column().classes('gap-0'):
                ui.label(row['Item'])
                if qty > 1:
                    left[r] = ui.label().classes('text-xs text-orange-700')
            with ui.column().classes('gap-0'):
                ui.label(money(row['Cost']))
                if qty > 1:
                    ui.label(f'{money(row["Cost"] / qty)} each').classes('text-xs text-gray-500')
            for col in tick_columns():
                # r=r, col=col "freezes" the current values for this box;
                # without it, every box would use the last row and column.
                if qty > 1:
                    # − button, number box, + button side by side in one cell
                    with ui.row().classes('items-center gap-1 no-wrap'):
                        minus = ui.button(icon='remove',
                                          on_click=lambda r=r, col=col: step(r, col, -1)) \
                            .props('round unelevated color=grey-4 text-color=black')
                        boxes[(r, col)] = ui.number(
                            value=int(row[col]), min=0, max=qty, step=1, precision=0,
                            on_change=lambda e, r=r, col=col: on_units(r, col, e.value),
                        ).props('dense outlined input-class=text-center').classes('w-12 stepper')
                        plus = ui.button(icon='add',
                                         on_click=lambda r=r, col=col: step(r, col, +1)) \
                            .props('round unelevated color=grey-4 text-color=black')
                    steppers[(r, col)] = (minus, plus)
                else:
                    boxes[(r, col)] = ui.checkbox(
                        value=bool(row[col]),
                        on_change=lambda e, r=r, col=col: on_tick(r, col, e.value),
                    )
            update_limits(r)
            update_left(r)

        # Totals row: receipt total under Cost, each person's total under their column
        ui.label('Total').classes('font-bold')
        ui.label('')  # empty cell under Item
        ui.label(money(df['Cost'].sum())).classes('font-bold')
        for col in tick_columns():
            totals[col] = ui.label().classes('font-bold')

    ui.button('Export to CSV', icon='download', on_click=on_export).classes('mt-4')

    update_totals()


# ---------------------------------------------------------------------------
# Uploading
# ---------------------------------------------------------------------------

def next_receipt_path(original_name):
    """Pick the next free name: receipt1, receipt2, ... keeping the file type.
    Uses the highest existing number + 1, so deleted files are never overwritten."""
    numbers = [int(m.group(1)) for f in INPUTS.iterdir()
               if (m := re.fullmatch(r'receipt(\d+)\.\w+', f.name, re.IGNORECASE))]
    suffix = Path(original_name).suffix.lower() or '.jpg'
    return INPUTS / f'receipt{max(numbers, default=0) + 1}{suffix}'


async def handle_upload(e):
    """Runs when a photo is uploaded: save it, read it with the AI model, show the items.
    async lets the window keep responding while we wait on the slow steps."""
    global df, current_receipt, uploaded_at
    path = next_receipt_path(e.file.name)
    await e.file.save(path)
    e.sender.reset()  # clears the picture from the uploader

    # Show the spinner and block further uploads while the model is working
    e.sender.disable()
    loading.set_visibility(True)
    try:
        items = await run.io_bound(extract, path)  # runs the LLM without freezing the page
    except Exception as err:
        ui.notify(f'Could not read the receipt: {err}', type='negative')
        return
    finally:
        # Runs whether it worked or failed
        loading.set_visibility(False)
        e.sender.enable()

    df = make_table(items, tick_columns())
    current_receipt = path.name  # saved rows are labelled with this, e.g. 'receipt3.jpg'
    uploaded_at = datetime.now().isoformat(timespec='seconds')
    if df.empty:
        ui.notify("Couldn't find any items on that receipt.", type='warning')
    await table.refresh()


# ---------------------------------------------------------------------------
# Page layout and start-up
# ---------------------------------------------------------------------------

def root():
    """Build the page. It lives in a function (rather than at the top level)
    so the packaged .exe can build it without re-running this file."""
    global loading, uploader, setup

    # Hide the tiny built-in arrows on number boxes; the − and + buttons replace them.
    ui.add_css('''
        .stepper input[type=number]::-webkit-inner-spin-button,
        .stepper input[type=number]::-webkit-outer-spin-button { -webkit-appearance: none; margin: 0; }
        .stepper input[type=number] { -moz-appearance: textfield; appearance: textfield; }
    ''')

    # Setup box asking how many people and their names. 'persistent' means it
    # can't be closed by clicking outside it, so names are always chosen first.
    with ui.dialog().props('persistent') as setup, ui.card().classes('w-80'):
        ui.label('Who is splitting the bill?').classes('text-lg font-bold')
        ui.number('How many people?', value=wanted, min=1, max=MAX_PEOPLE,
                  step=1, precision=0,
                  on_change=lambda e: on_count_change(e.value)) \
            .classes('w-full').on('keydown.enter', confirm_people)  # Enter = Done
        name_fields()
        ui.button('Done', on_click=confirm_people).classes('self-end')

    people_summary()

    uploader = ui.upload(on_upload=handle_upload, auto_upload=True,
                         max_file_size=20_000_000).classes('max-w-full').props('accept=image/*')
    if not PEOPLE:
        uploader.disable()  # enabled once the names are chosen

    # Spinner shown while the model reads the receipt; hidden until an upload starts
    with ui.row().classes('items-center gap-3') as loading:
        ui.spinner(size='lg')
        ui.label('Reading the receipt… this usually takes a few seconds.')
    loading.set_visibility(False)

    table()

    if not PEOPLE:
        setup.open()  # ask for the names as soon as the app opens


# Closing the window disconnects it from the app, so treat that as "quit".
app.on_disconnect(app.shutdown)

# native=True opens a desktop window instead of a browser tab.
# reload=False and find_open_port() are needed for the packaged .exe.
try:
    ui.run(root, native=True, reload=False, port=native.find_open_port(),
           window_size=(1000, 700), title='MineOrYours')
finally:
    # ui.run() only returns once the app has stopped. A request to the AI model
    # still running in the background could otherwise keep Python alive, so end
    # the program here. The window itself runs in a second process that also runs
    # this file, so only do this in the main one, or the window would close at once.
    if multiprocessing.current_process().name == 'MainProcess':
        sys.stdout.flush()  # make sure everything is written to log.txt first
        sys.stderr.flush()
        os._exit(0)