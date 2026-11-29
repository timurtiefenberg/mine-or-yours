# MineOrYours

A desktop app for splitting a grocery receipt. Take a photo of the receipt, and Gemini reads the items and prices. You then mark who each item belongs to and see what everyone owes.

![MineOrYours splitting a receipt between two people](docs/screenshot.png)

## Features

- **Reads receipts automatically.** Upload a photo and Gemini pulls out each line's quantity, item and price, with discounts applied.
- **Any number of people.** Enter how many people are splitting and their names when the app opens. You can change them later.
- **Split items by count.** For items bought more than once (e.g. 5 apples), use the − and + buttons to give 3 to one person and 2 to another. The app won't let you hand out more than were bought, and shows how many are still unassigned.
- **Shared column** for items everyone shares.
- **Live totals** for each person as you assign items.
- **Export to CSV.** Saves who bought what to one file per person (`alice_groceries.csv`, `bob_groceries.csv`, `shared_groceries.csv`). Exporting the same receipt again replaces its rows rather than duplicating them.
- **Runs locally as a desktop window**, and can be packaged as a single `.exe`. Your data stays on your computer (see [Privacy](#privacy)).

## How it works

1. The uploaded photo is saved to `inputs/` as `receipt1.jpg`, `receipt2.jpg`, and so on.
2. The image is sent to Gemini (`gemini-3.5-flash`) using structured output. The reply has to be a JSON list matching the `Item` model in receipt.py (quantity, name, price), so there's no free text to pick apart.
3. The `google-genai` library turns that JSON into Item objects, which become a pandas DataFrame.
4. The table is drawn with [NiceGUI](https://nicegui.io). Single items get checkboxes, and items bought more than once get − / + buttons.
5. Each person's total is that row's cost multiplied by the share of units they took (3 of 5 apples = 3/5 of the price).

## Privacy

MineOrYours runs on your own computer. There is no server, account or cloud storage. Receipt photos (`inputs/`), the names you enter and your exported CSVs (`data/`) are saved only on your device.

The one exception is reading the receipt. To do that, the photo is sent to the AI provider (Google, by default) along with the instructions in `PROMPT`. Nothing else is sent: not names, not who bought what, not the CSVs.

How the provider handles that photo depends on its terms. On the **free tier of the Gemini API**, Google may use what you send to improve its products, and human reviewers may see it. With **billing enabled** on your Google account, it isn't used that way. See the [Gemini API terms](https://ai.google.dev/gemini-api/terms) for the details. Receipts can include store locations and the last digits of a card, so keep that in mind on the free tier.

To keep everything on your computer, including the photo, use a local model through Ollama (see [Changing the model](#changing-the-model)).

## Getting started

### Requirements

- Python 3.10 or newer
- A Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey)

### Install

```bash
git clone https://github.com/<your-username>/mineoryours.git
cd mineoryours
python -m venv .venv
```

Activate the virtual environment:

```bash
# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate
```

Then install the dependencies:

```bash
pip install -r requirements.txt
```

### Set your API key

The app reads the key from the `GEMINI_API_KEY` environment variable.

```bash
# Windows (PowerShell, current session only)
$env:GEMINI_API_KEY = "your-key-here"

# Windows (saved permanently, takes effect in new terminals)
setx GEMINI_API_KEY "your-key-here"

# macOS / Linux
export GEMINI_API_KEY="your-key-here"
```

### Run

```bash
python main.py
```

### Changing the model

All the AI code is in `receipt_reader.py`. The app uses `gemini-3.5-flash` by default. To use a different Gemini model, change `MODEL` at the top of that file:

```python
MODEL = 'gemini-3.5-flash'
```

Any Gemini model that accepts images will work. You can find the available model names in the [Gemini API docs](https://ai.google.dev/gemini-api/docs/models). The instructions sent with the photo are in `PROMPT`, just below it, if you want to change those too. The shape of the reply is set by `Item` in `receipt.py`, and the model reads its field descriptions as extra instructions.

**Using a model from another provider** (OpenAI, Anthropic, or a local model through Ollama) takes a little more work, because `receipt_reader.py` uses Google's `google-genai` library. Rewrite `extract()` (and `get_client()`) in that file to call your provider's library instead. The rest of the app doesn't depend on the model: as long as `extract()` takes the image path and returns a list of `Item` objects, e.g.

```python
[Item(quantity=2, name='Milk', price=1.50), Item(quantity=1, name='Bread', price=0.95)]
```

everything else works unchanged. Most providers have their own structured output option that can use the same `Item` model. Remember to add your provider's library to `requirements.txt`.

**API keys for other providers.** Each provider's library looks for its own environment variable, so set that one instead of `GEMINI_API_KEY`:

| Provider | Environment variable |
|---|---|
| OpenAI | `OPENAI_API_KEY` |
| Anthropic | `ANTHROPIC_API_KEY` |
| Ollama (local) | None needed. The model runs on your own computer |

Set it the same way as shown in [Set your API key](#set-your-api-key), swapping in the variable name, for example:

```bash
# Windows (PowerShell, current session only)
$env:OPENAI_API_KEY = "your-key-here"

# macOS / Linux
export OPENAI_API_KEY="your-key-here"
```

For any other provider, check its documentation for the variable name. If its library doesn't read one automatically, read it yourself in `get_client()` with `os.environ['YOUR_VARIABLE_NAME']` and pass it to the client. Never write the key itself into the code, because it would end up in your git history.

## Usage

1. Enter how many people are splitting the bill and their names, then press **Done** or Enter.
2. Upload a photo of the receipt.
3. For each item, tick who it belongs to, or use − / + to split items bought more than once.
4. Check the totals at the bottom.
5. Click **Export to CSV** to save the results to the `data/` folder.

## Exported data

Each file in `data/` has one row per item a person took:

| Column | Meaning |
|---|---|
| `receipt` | Which photo it came from, e.g. `receipt3.jpg` |
| `uploaded` | When the photo was uploaded |
| `item` | Item name as read from the receipt |
| `units` | How many of the item this person took |
| `receipt_quantity` | How many were bought in total |
| `line_cost` | Price of the whole line on the receipt |
| `amount` | What this person pays for their share |

Person names are lowercased in file names, so "Alice" and "alice" share `alice_groceries.csv`.

## Building the .exe

NiceGUI includes a packaging command built on PyInstaller:

```bash
pip install pyinstaller
nicegui-pack --onefile --windowed --name "MineOrYours" main.py
```

The `.exe` is created in `dist/`. It creates `inputs/`, `data/` and `log.txt` next to itself, and needs `GEMINI_API_KEY` set on the computer it runs on.

## Limitations

- Prices are shown in pounds (£).
- Accuracy depends on Gemini reading the photo correctly. Blurry or crumpled receipts can give wrong items or prices, so check the table before exporting.
- The price is assumed to be the total for the line (5 apples = £5.00), not the price of one.
- Items sold by weight (e.g. 0.45 kg) count as a single item and can't be split by count.
- The `uploaded` date is when the photo was uploaded, not the date printed on the receipt.

## Running the tests

The logic that doesn't need the window or the AI model (reading the reply, working out who pays what, and exporting) has tests. From the project folder:

```bash
pip install pytest
python -m pytest
```

## Project structure

```
mineoryours/
├── MOY.py              # the window: setup, table, buttons, upload, start-up
├── receipt_reader.py    # sends the photo to the AI model (change the model here)
├── receipt.py           # turns the reply into a table and works out who pays what
├── export.py            # saves the results to one CSV per person
├── tests/
│   ├── test_receipt.py  # tests for receipt.py
│   └── test_export.py   # tests for export.py
├── requirements.txt
├── README.md
└── .gitignore
```

Created when the app runs (and kept out of git):

```
inputs/    # uploaded receipt photos
data/      # exported CSVs
log.txt    # output from the packaged .exe
```