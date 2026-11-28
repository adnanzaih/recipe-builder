import base64
import json
from typing import TypedDict

from openai import OpenAI


class ExtractedRecipe(TypedDict):
    title: str
    ingredients: list[str]


RECIPE_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "ingredients": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "amount": {"type": "string"},
                    "unit": {"type": "string"},
                    "name": {"type": "string"},
                    "notes": {"type": "string"},
                },
                "required": ["amount", "unit", "name", "notes"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["title", "ingredients"],
    "additionalProperties": False,
}


def _format_ingredient(item: dict[str, str]) -> str:
    quantity = " ".join(part for part in (item["amount"].strip(), item["unit"].strip()) if part)
    line = " ".join(part for part in (quantity, item["name"].strip()) if part)
    notes = item["notes"].strip()
    return f"{line} ({notes})" if notes else line


def extract_recipe(
    image: bytes,
    mime_type: str,
    api_key: str,
    model: str,
) -> ExtractedRecipe:
    encoded_image = base64.b64encode(image).decode("ascii")
    client = OpenAI(api_key=api_key)
    response = client.chat.completions.create(
        model=model,
        temperature=0,
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "recipe",
                "strict": True,
                "schema": RECIPE_SCHEMA,
            },
        },
        messages=[
            {
                "role": "system",
                "content": (
                    "Transcribe only the recipe title and ingredients visible in the "
                    "image. Preserve the source's measurements and wording. Never "
                    "guess missing or unclear ingredients. Do not extract directions, "
                    "notes, yield, or times. Return the requested schema."
                ),
            },
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Extract the recipe title and ingredients."},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{mime_type};base64,{encoded_image}",
                            "detail": "high",
                        },
                    },
                ],
            },
        ],
    )
    content = response.choices[0].message.content
    if not content:
        raise ValueError("The model returned an empty recipe.")
    result = json.loads(content)
    ingredients = [_format_ingredient(item) for item in result["ingredients"]]
    return {
        "title": result["title"],
        "ingredients": ingredients,
    }
