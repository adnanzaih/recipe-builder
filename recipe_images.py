from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError


MAX_RECIPE_PHOTO_BYTES = 20 * 1024 * 1024
MAX_RECIPE_PHOTO_PIXELS = 40_000_000
MAX_RECIPE_PHOTO_DIMENSION = 1600
ALLOWED_IMAGE_TYPES = {
    "image/jpeg": "JPEG",
    "image/png": "PNG",
    "image/webp": "WEBP",
}


def normalize_recipe_photo(image_bytes: bytes, mime_type: str) -> bytes:
    expected_format = ALLOWED_IMAGE_TYPES.get(mime_type)
    if expected_format is None and mime_type not in {"", "application/octet-stream"}:
        raise ValueError("Please use a JPEG, PNG, or WebP image.")
    if not image_bytes:
        raise ValueError("The selected picture is empty.")
    if len(image_bytes) > MAX_RECIPE_PHOTO_BYTES:
        raise ValueError("Choose a picture smaller than 20 MB.")

    try:
        with Image.open(BytesIO(image_bytes)) as source:
            if source.format not in ALLOWED_IMAGE_TYPES.values():
                raise ValueError("Please use a JPEG, PNG, or WebP image.")
            if expected_format is not None and source.format != expected_format:
                raise ValueError("The picture contents do not match its file type.")
            if source.width * source.height > MAX_RECIPE_PHOTO_PIXELS:
                raise ValueError("Choose a picture with fewer than 40 million pixels.")
            image = ImageOps.exif_transpose(source)
            image.thumbnail(
                (MAX_RECIPE_PHOTO_DIMENSION, MAX_RECIPE_PHOTO_DIMENSION),
                Image.Resampling.LANCZOS,
            )
            rgba = image.convert("RGBA")
            background = Image.new("RGBA", rgba.size, "white")
            background.alpha_composite(rgba)
            output = BytesIO()
            background.convert("RGB").save(output, format="JPEG", quality=88, optimize=True)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise ValueError("Choose a valid JPEG, PNG, or WebP picture.") from error


def recipe_thumbnail(image_bytes: bytes) -> Image.Image:
    with Image.open(BytesIO(image_bytes)) as image:
        return ImageOps.fit(
            image.convert("RGB"),
            (640, 360),
            method=Image.Resampling.LANCZOS,
        )
