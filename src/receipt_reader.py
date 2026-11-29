"""Reading a receipt photo with an AI model.

This is the only file that talks to the AI provider. To use a different model
or provider, change this file: as long as extract() returns one
'quantity|item|price' line per item, the rest of the app works unchanged."""

import mimetypes
from functools import lru_cache

from google import genai
from google.genai import types

from receipt import Item

# Which Gemini model reads the receipt. Any Gemini model that accepts images works.
MODEL = 'gemini-3.5-flash'

PROMPT = ("Extract every item bought on this receipt. "
          "If an item has a discount, use the price after the discount. "
          "Leave out totals, subtotals, VAT, change and payment lines.")


@lru_cache(maxsize=1)
def get_client():
    """Create the Gemini client once and reuse it for every receipt.
    Reads the API key from the GEMINI_API_KEY environment variable."""
    return genai.Client()


def extract(image_path):
    """Send the receipt photo to Gemini and return its items as a list of
    Item objects, e.g. [Item(quantity=2, name='Milk', price=1.5)]."""
    print("Processing image...")
    with open(image_path, 'rb') as f:
        image_bytes = f.read()
    # Tell Gemini what kind of image it is (JPEG, PNG, ...) based on the file name.
    mime_type = mimetypes.guess_type(image_path)[0] or 'image/jpeg'

    response = get_client().models.generate_content(
        model=MODEL,
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            PROMPT,
        ],
        # Structured output: Gemini must reply with a JSON list matching Item,
        # and the library turns it into Item objects, so there's nothing to parse.
        config={
            'response_mime_type': 'application/json',
            'response_schema': list[Item],
        },
    )
    print("Image done processing.")
    if response.parsed is None:
        raise ValueError("the model's reply wasn't a list of items")
    return response.parsed