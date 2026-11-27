"""Reading a receipt photo with an AI model.

This is the only file that talks to the AI provider. To use a different model
or provider, change this file: as long as extract() returns one
'quantity|item|price' line per item, the rest of the app works unchanged."""

import mimetypes
from functools import lru_cache

from google import genai
from google.genai import types

# Which Gemini model reads the receipt. Any Gemini model that accepts images works.
MODEL = 'gemini-3.5-flash'

PROMPT = ("Extract every line item as quantity|item|price, one per line. Make discounts override actual price."
          "Write the price as a plain number with no currency symbol, e.g. 2|Milk|1.50. "
          "Output nothing else.")


@lru_cache(maxsize=1)
def get_client():
    """Create the Gemini client once and reuse it for every receipt.
    Reads the API key from the GEMINI_API_KEY environment variable."""
    return genai.Client()


def extract(image_path):
    """Send the receipt photo to Gemini and return its reply as text,
    e.g. '2|Milk|1.50\\n1|Bread|0.95'."""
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
    )
    print("Image done processing.")
    return response.text