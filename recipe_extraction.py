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
    images: list[bytes],
    api_key: str,
    model: str,
) -> ExtractedRecipe:
    if not images:
        raise ValueError("Choose at least one recipe image.")

    encoded_images = [base64.b64encode(image).decode("ascii") for image in images]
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
                    "The images show pages or sections of one recipe. Use all of them "
                    "together. Transcribe only the recipe title and ingredients, "
                    "combining ingredients across pages in source order and omitting "
                    "obvious duplicates repeated at page boundaries. Preserve the "
                    "source's measurements and wording. Never guess missing or unclear "
                    "ingredients. Do not extract directions, notes, yield, or times. "
                    "Return the requested schema."
                ),
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": (
                            "These images are parts of one recipe. Extract its title "
                            "and combine all of its ingredients."
                        ),
                    },
                    *[
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/jpeg;base64,{encoded_image}",
                                "detail": "high",
                            },
                        }
                        for encoded_image in encoded_images
                    ],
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
