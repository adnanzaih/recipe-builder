import os
from typing import cast

import streamlit as st
from openai import OpenAIError

from recipe_extraction import extract_recipe
from recipe_images import (
    MAX_RECIPE_PHOTO_BYTES,
    normalize_recipe_photo,
    recipe_thumbnail,
)
from recipe_storage import (
    Recipe,
    database_path,
    delete_recipe,
    initialize_database,
    list_recipes,
    save_recipe,
)
from recipe_rendering import escape_markdown


st.set_page_config(page_title="Recipe Binder", page_icon=":material/menu_book:")

initialize_database()


def _get_openai_key() -> str:
    configured_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if configured_key:
        return configured_key
    try:
        return str(st.secrets.get("OPENAI_API_KEY", "")).strip()
    except (FileNotFoundError, KeyError):
        return ""


def _get_openai_model() -> str:
    configured_model = os.environ.get("OPENAI_MODEL", "").strip()
    if configured_model:
        return configured_model
    try:
        return str(st.secrets.get("OPENAI_MODEL", "gpt-4o-mini")).strip() or "gpt-4o-mini"
    except (FileNotFoundError, KeyError):
        return "gpt-4o-mini"


def _as_text_lines(value: str) -> list[str]:
    return [line.strip() for line in value.splitlines() if line.strip()]


def _editor(recipe: dict[str, object], key: str, recipe_id: int | None = None) -> None:
    current_photo = recipe.get("photo")
    if not isinstance(current_photo, bytes):
        current_photo = None
    photo_options = (
        ("Keep current", "Take a photo", "Choose from library", "Remove")
        if current_photo
        else ("No picture", "Take a photo", "Choose from library")
    )
    photo_source = st.segmented_control(
        "Optional recipe picture",
        photo_options,
        default=photo_options[0],
        key=f"photo_source_{key}",
    )
    new_photo = None
    if photo_source == "Take a photo":
        new_photo = st.camera_input(
            "Take a cover photo",
            key=f"cover_camera_{key}",
        )
    elif photo_source == "Choose from library":
        new_photo = st.file_uploader(
            "Choose a cover photo",
            type=["jpg", "jpeg", "png", "webp"],
            max_upload_size=20,
            key=f"cover_library_{key}",
        )
    prepared_photo = None
    photo_error = ""
    if new_photo is not None:
        try:
            prepared_photo = normalize_recipe_photo(
                new_photo.getvalue(),
                new_photo.type or "",
            )
        except ValueError as error:
            photo_error = str(error)
            st.error(photo_error)
        else:
            st.image(
                prepared_photo,
                caption="New recipe picture",
                alt="Preview of the new recipe picture",
                width=260,
            )
    if current_photo:
        st.image(
            recipe_thumbnail(current_photo),
            caption="Current recipe picture",
            alt="Current recipe picture",
            width=260,
        )
    st.caption(
        "This optional picture is stored with your recipe on this computer. "
        "It is not sent to OpenAI."
    )

    with st.form(f"recipe_editor_{key}"):
        title = st.text_input("Recipe name", value=str(recipe.get("title", "")))
        ingredients = st.text_area(
            "Ingredients — one per line",
            value="\n".join(cast(list[str], recipe.get("ingredients", []))),
            height=150,
        )
        directions = st.text_area(
            "Directions (optional) — one step per line",
            value="\n".join(cast(list[str], recipe.get("directions", []))),
            height=120,
        )
        notes = st.text_area(
            "Notes (optional)",
            value=str(recipe.get("notes", "")),
            height=100,
        )
        reference_link = st.text_input(
            "Reference link (optional)",
            value=str(recipe.get("reference_link", "")),
            placeholder="https://example.com/recipe",
        )
        submitted = st.form_submit_button(
            "Save recipe",
            type="primary",
            width="stretch",
        )

    if submitted:
        if photo_error:
            return
        photo = current_photo
        remove_photo = photo_source == "Remove"
        if prepared_photo is not None:
            photo = prepared_photo
        draft: Recipe = {
            "title": title,
            "ingredients": _as_text_lines(ingredients),
            "directions": _as_text_lines(directions),
            "notes": notes,
            "reference_link": reference_link,
            "photo": photo,
        }
        try:
            save_recipe(
                draft,
                recipe_id=recipe_id,
                remove_photo=remove_photo,
            )
        except ValueError as error:
            st.error(str(error))
            return
        if key.startswith("draft_"):
            st.session_state.pop("draft_recipe", None)
            st.session_state.pop("draft_key", None)
            st.session_state["pending_view"] = "My recipes"
        elif key.startswith("manual_"):
            generation = int(st.session_state.get("manual_form_generation", 0))
            st.session_state["manual_form_generation"] = generation + 1
            st.session_state["pending_view"] = "My recipes"
        if recipe_id is not None:
            st.session_state.pop("editing_recipe_id", None)
        st.session_state["edit_form_generation"] = (
            int(st.session_state.get("edit_form_generation", 0)) + 1
        )
        st.success("Recipe saved on this home-network computer.")
        st.rerun()


def _recipe_text(recipe: dict[str, object]) -> str:
    lines = [str(recipe["title"])]
    lines.extend(["", "Ingredients"])
    lines.extend(f"- {item}" for item in cast(list[str], recipe["ingredients"]))
    directions = cast(list[str], recipe["directions"])
    if directions:
        lines.extend(["", "Directions"])
        lines.extend(f"{index}. {step}" for index, step in enumerate(directions, start=1))
    if recipe["notes"]:
        lines.extend(["", "Notes", str(recipe["notes"])])
    if recipe["reference_link"]:
        lines.extend(["", "Reference", str(recipe["reference_link"])])
    return "\n".join(lines)


def _render_binder() -> None:
    recipes = list_recipes()
    st.header("Your collection", icon=":material/menu_book:")
    if not recipes:
        with st.container(border=True):
            st.subheader("Your recipe book is ready")
            st.write("Save a family favorite or turn a recipe photo into an editable card.")
            if st.button(
                "Add your first recipe",
                type="primary",
                icon=":material/add:",
                width="stretch",
            ):
                st.session_state["pending_view"] = "Add a recipe"
                st.rerun()
        return

    search = st.text_input(
        "Search recipes",
        type="search",
        placeholder="Search by recipe name",
        key="recipe_search",
    )
    filtered_recipes = [
        recipe
        for recipe in recipes
        if search.casefold() in str(recipe["title"]).casefold()
    ]
    st.caption(
        f"{len(filtered_recipes)} of {len(recipes)} "
        f"recipe{'s' if len(recipes) != 1 else ''}"
    )
    if not filtered_recipes:
        st.info("No recipes match that search. Try another name.")
        return

    with st.grid("auto", min_column_width=250, gap="small"):
        for recipe in filtered_recipes:
            recipe_id = int(recipe["id"])
            title = str(recipe["title"])
            ingredients = cast(list[str], recipe["ingredients"])
            photo = recipe["photo"]
            with st.container(border=True):
                if isinstance(photo, bytes) and photo:
                    st.image(
                        recipe_thumbnail(photo),
                        alt=f"Recipe picture for {title}",
                        width="stretch",
                    )
                else:
                    st.caption("No picture added")
                if st.button(
                    escape_markdown(title),
                    icon=":material/arrow_forward:",
                    type="secondary",
                    key=f"view_{recipe_id}",
                    width="stretch",
                ):
                    st.session_state["viewing_recipe_id"] = recipe_id
                    st.rerun()
                if ingredients:
                    for ingredient in ingredients[:3]:
                        st.markdown(f"- {escape_markdown(ingredient)}")
                    if len(ingredients) > 3:
                        st.caption(f"{len(ingredients) - 3} more ingredients")
                else:
                    st.caption("No ingredients added")

                edit_col, delete_col = st.columns(2)
                if edit_col.button(
                    "Edit",
                    icon=":material/edit:",
                    key=f"edit_{recipe_id}",
                    width="stretch",
                ):
                    st.session_state["editing_recipe_id"] = recipe_id
                    st.session_state["edit_form_generation"] = (
                        int(st.session_state.get("edit_form_generation", 0)) + 1
                    )
                    st.rerun()
                if delete_col.button(
                    "Delete",
                    icon=":material/delete:",
                    key=f"delete_{recipe_id}",
                    width="stretch",
                ):
                    st.session_state["confirm_delete_recipe_id"] = recipe_id
                    st.rerun()

                if st.session_state.get("editing_recipe_id") == recipe_id:
                    st.subheader("Edit recipe")
                    generation = st.session_state.get("edit_form_generation", 0)
                    _editor(
                        recipe,
                        key=f"saved_{recipe_id}_{generation}",
                        recipe_id=recipe_id,
                    )
                    if st.button("Cancel editing", key=f"cancel_edit_{recipe_id}"):
                        st.session_state.pop("editing_recipe_id", None)
                        st.rerun()

                if st.session_state.get("confirm_delete_recipe_id") == recipe_id:
                    _confirm_delete_recipe(recipe_id, title)

    viewing_id = st.session_state.get("viewing_recipe_id")
    if viewing_id is not None:
        selected_recipe = next(
            (recipe for recipe in recipes if int(recipe["id"]) == viewing_id),
            None,
        )
        if selected_recipe is None:
            st.session_state.pop("viewing_recipe_id", None)
        else:
            _show_recipe_details(selected_recipe)


@st.dialog("Delete this recipe?", icon=":material/delete:")
def _confirm_delete_recipe(recipe_id: int, title: str) -> None:
    st.write(f"“{escape_markdown(title)}” will be permanently removed.")
    st.caption("This cannot be undone.")
    cancel, confirm = st.columns(2)
    if cancel.button("Keep recipe", width="stretch"):
        st.session_state.pop("confirm_delete_recipe_id", None)
        st.rerun()
    if confirm.button(
        "Delete permanently",
        type="primary",
        width="stretch",
    ):
        delete_recipe(recipe_id)
        st.session_state.pop("confirm_delete_recipe_id", None)
        st.session_state.pop("editing_recipe_id", None)
        st.rerun()


def _clear_viewing_recipe() -> None:
    st.session_state.pop("viewing_recipe_id", None)


@st.dialog(
    "Recipe details",
    width="large",
    icon=":material/menu_book:",
    on_dismiss=_clear_viewing_recipe,
)
def _show_recipe_details(recipe: dict[str, object]) -> None:
    recipe_id = int(recipe["id"])
    title = str(recipe["title"])
    photo = recipe["photo"]
    if isinstance(photo, bytes) and photo:
        st.image(
            recipe_thumbnail(photo),
            alt=f"Recipe picture for {title}",
            width="stretch",
        )

    st.subheader(escape_markdown(title))
    st.subheader("Ingredients", icon=":material/grocery:")
    ingredients = cast(list[str], recipe["ingredients"])
    if ingredients:
        for ingredient in ingredients:
            st.markdown(f"- {escape_markdown(ingredient)}")
    else:
        st.caption("No ingredients have been added.")

    st.subheader("Directions", icon=":material/format_list_numbered:")
    directions = cast(list[str], recipe["directions"])
    if directions:
        for index, step in enumerate(directions, start=1):
            st.markdown(f"{index}. {escape_markdown(step)}")
    else:
        st.caption("No directions have been added.")

    st.subheader("Notes", icon=":material/sticky_note_2:")
    if recipe["notes"]:
        st.markdown(escape_markdown(str(recipe["notes"])))
    else:
        st.caption("No notes have been added.")

    st.subheader("Reference", icon=":material/link:")
    if recipe["reference_link"]:
        st.link_button(
            "Open reference",
            str(recipe["reference_link"]),
            width="stretch",
        )
    else:
        st.caption("No reference link has been added.")

    safe_title = (
        "".join(
            character
            if character.isalnum() or character in " ._-"
            else "_"
            for character in title
        ).strip(" .")
        or "recipe"
    )
    st.download_button(
        "Export",
        data=_recipe_text(recipe),
        file_name=f"{safe_title}.txt",
        mime="text/plain",
        icon=":material/download:",
        key=f"export_{recipe_id}",
    )

    edit_col, close_col = st.columns(2)
    if edit_col.button(
        "Edit recipe",
        icon=":material/edit:",
        key=f"detail_edit_{recipe_id}",
        width="stretch",
    ):
        st.session_state["editing_recipe_id"] = recipe_id
        st.session_state["edit_form_generation"] = (
            int(st.session_state.get("edit_form_generation", 0)) + 1
        )
        st.session_state.pop("viewing_recipe_id", None)
        st.rerun()
    if close_col.button(
        "Close",
        key=f"close_recipe_{recipe_id}",
        width="stretch",
    ):
        st.session_state.pop("viewing_recipe_id", None)
        st.rerun()


def _render_add_recipe() -> None:
    st.header("Add a recipe", icon=":material/add_circle:")
    entry_mode = st.segmented_control(
        "Choose how to add it",
        ("Take a photo", "Choose photos", "Enter manually"),
        default="Take a photo",
        key="add_recipe_mode",
    )

    scan_files = []
    if entry_mode == "Take a photo":
        st.caption(
            "Center the recipe in the frame. Camera access requires HTTPS in most "
            "mobile browsers."
        )
        camera_image = st.camera_input("Take a recipe photo", key="recipe_camera")
        if camera_image is not None:
            scan_files = [camera_image]
    elif entry_mode == "Choose photos":
        st.caption(
            "Select all recipe pages in the photo picker. The images are sent "
            "together for one extraction and are not saved with the recipe."
        )
        scan_files = st.file_uploader(
            "Choose recipe photos",
            type=["jpg", "jpeg", "png", "webp"],
            accept_multiple_files=True,
            max_upload_size=20,
            key="recipe_photos",
        ) or []
    elif entry_mode == "Enter manually":
        manual_recipe: Recipe = {
            "title": "",
            "ingredients": [],
            "directions": [],
            "notes": "",
            "reference_link": "",
            "photo": None,
        }
        generation = st.session_state.get("manual_form_generation", 0)
        _editor(manual_recipe, key=f"manual_{generation}")
        return

    scan_images = []
    scan_ready = False
    if scan_files:
        total_size = sum(image.size for image in scan_files)
        if total_size > MAX_RECIPE_PHOTO_BYTES:
            st.error("The selected photos exceed the 20 MB combined limit.")
        else:
            scan_errors = []
            with st.grid("auto", min_column_width=160, gap="small"):
                for index, image in enumerate(scan_files, start=1):
                    try:
                        normalized_image = normalize_recipe_photo(
                            image.getvalue(),
                            image.type or "",
                        )
                    except ValueError as error:
                        scan_errors.append(f"Photo {index}: {error}")
                        continue
                    scan_images.append(normalized_image)
                    st.image(
                        normalized_image,
                        caption=f"Page {index}",
                        alt=f"Recipe page {index} for extraction",
                        width="stretch",
                    )

            if scan_errors:
                st.error("\n".join(scan_errors))
            else:
                scan_ready = bool(scan_images)
                st.caption(
                    f"{len(scan_images)} photo"
                    f"{'s' if len(scan_images) != 1 else ''} selected · "
                    f"{total_size / (1024 * 1024):.1f} MB total · 20 MB maximum"
                )

    if st.button(
        "Extract recipe",
        type="primary",
        icon=":material/auto_awesome:",
        width="stretch",
        disabled=not scan_ready,
    ):
        api_key = _get_openai_key()
        if not api_key:
            st.error(
                "OpenAI is not configured. Set OPENAI_API_KEY on the home-network "
                "computer, or add it to .streamlit/secrets.toml."
            )
        else:
            photo_label = "photo" if len(scan_images) == 1 else "photos"
            with st.spinner(f"Reading {len(scan_images)} {photo_label}…"):
                try:
                    st.session_state["draft_recipe"] = extract_recipe(
                        images=scan_images,
                        api_key=api_key,
                        model=_get_openai_model(),
                    )
                except (OpenAIError, ValueError) as error:
                    st.error("The recipe could not be extracted.")
                    st.code(str(error))
                else:
                    current_key = str(st.session_state.get("draft_key", "0"))
                    next_key = int(current_key) + 1 if current_key.isdigit() else 1
                    st.session_state["draft_key"] = str(next_key)

    if "draft_recipe" in st.session_state:
        st.subheader("Review and edit")
        st.caption(
            "Extraction fills in the recipe name and ingredients. Add directions, "
            "notes, a separate cover picture, or a reference link yourself."
        )
        _editor(
            cast(dict[str, object], st.session_state["draft_recipe"]),
            key=f"draft_{st.session_state.get('draft_key', '0')}",
        )


def _render_settings() -> None:
    st.header("Settings", icon=":material/settings:")
    key_configured = bool(_get_openai_key())
    with st.container(border=True):
        st.subheader("OpenAI")
        if key_configured:
            st.success("API key is configured on this computer.")
        else:
            st.warning("Add an API key on the host computer to extract recipes.")
        st.caption("Set these values in your environment or .streamlit/secrets.toml:")
        st.code('OPENAI_API_KEY="your-key"\nOPENAI_MODEL="gpt-4o-mini"', language="toml")
    with st.container(border=True):
        st.subheader("Local storage")
        st.code(str(database_path()))
        st.caption(
            "Recipes and optional cover pictures stay in this computer's SQLite "
            "database. Recipe scans are sent to OpenAI for extraction but are not "
            "saved with the recipe."
        )


st.title("Recipe Binder", icon=":material/menu_book:")
st.caption("A personal home for the recipes you want to make again.")
pending_view = st.session_state.pop("pending_view", None)
if pending_view in {"My recipes", "Add a recipe", "Settings"}:
    st.session_state["main_view"] = pending_view
else:
    st.session_state.setdefault("main_view", "My recipes")
view = st.segmented_control(
    "Choose a section",
    ("My recipes", "Add a recipe", "Settings"),
    key="main_view",
    label_visibility="collapsed",
)

if view != "My recipes":
    st.session_state.pop("confirm_delete_recipe_id", None)
    st.session_state.pop("viewing_recipe_id", None)

if view == "Add a recipe":
    _render_add_recipe()
elif view == "Settings":
    _render_settings()
else:
    _render_binder()
