"""Validate CSV bytes before any row can be passed to the memory layer."""

from __future__ import annotations

import csv
import io
import math
from datetime import date
from typing import Any

from cia.data.sanitize import sanitize_caption
from cia.data.schema import (
    ALLOWED_COLUMNS,
    ALLOWED_PLATFORMS,
    MAX_CAPTION_LENGTH,
    MAX_CSV_BYTES,
    MAX_ROWS,
    NUMERIC_COLUMNS,
    OPTIONAL_COLUMNS,
    REQUIRED_COLUMNS,
    PostRecord,
    ValidationIssue,
    ValidationResult,
)


def _issue(row: int | None, column: str | None, message: str) -> ValidationIssue:
    return ValidationIssue(row=row, column=column, message=message)


def _number(value: str, row: int, column: str) -> tuple[float | None, ValidationIssue | None]:
    if not value.strip():
        return None, None
    try:
        parsed = float(value.strip())
    except (TypeError, ValueError):
        return None, _issue(row, column, "Value must be a non-negative number.")
    if not math.isfinite(parsed) or parsed < 0:
        return None, _issue(row, column, "Value must be a finite, non-negative number.")
    return parsed, None


def _read_text(data: Any) -> tuple[str | None, int, ValidationIssue | None]:
    if isinstance(data, bytes):
        size = len(data)
        if size > MAX_CSV_BYTES:
            return None, size, _issue(None, None, f"File exceeds the {MAX_CSV_BYTES}-byte limit.")
        try:
            return data.decode("utf-8-sig", errors="strict"), size, None
        except UnicodeDecodeError:
            return None, size, _issue(None, None, "File must use UTF-8 text encoding.")
    if isinstance(data, str):
        try:
            encoded = data.encode("utf-8", errors="strict")
        except UnicodeEncodeError:
            return None, 0, _issue(None, None, "File must use valid UTF-8 text encoding.")
        size = len(encoded)
        if size > MAX_CSV_BYTES:
            return None, size, _issue(None, None, f"File exceeds the {MAX_CSV_BYTES}-byte limit.")
        return data.removeprefix("\ufeff"), size, None
    return None, 0, _issue(None, None, "Upload must contain CSV bytes or text.")


def validate_csv(
    data: bytes | str,
    filename: str,
    *,
    expected_brand_id: str | None = None,
    today: date | None = None,
) -> ValidationResult:
    """Return valid normalized rows and row-numbered errors without echoing cell data."""
    if expected_brand_id is not None and (
        not isinstance(expected_brand_id, str)
        or not expected_brand_id.strip()
        or expected_brand_id != expected_brand_id.strip()
    ):
        return ValidationResult(
            (),
            (_issue(None, "brand_id", "Selected workspace has no valid server-assigned brand ID."),),
            (),
        )

    errors: list[ValidationIssue] = []
    warnings: list[ValidationIssue] = []
    rows: list[PostRecord] = []

    if not isinstance(filename, str) or not filename.lower().endswith(".csv"):
        return ValidationResult((), (_issue(None, None, "Upload must have a .csv file name."),), ())
    text, _size, file_error = _read_text(data)
    if file_error is not None or text is None:
        return ValidationResult((), (file_error or _issue(None, None, "File could not be read."),), ())

    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        header_row = next(reader)
    except StopIteration:
        return ValidationResult((), (_issue(None, None, "CSV file is empty."),), ())
    except csv.Error:
        return ValidationResult((), (_issue(None, None, "CSV header is malformed."),), ())

    headers = [item.strip().lower() for item in header_row]
    if any(not header for header in headers):
        errors.append(_issue(1, None, "CSV contains an empty column name."))
    if len(set(headers)) != len(headers):
        errors.append(_issue(1, None, "CSV contains duplicate column names."))
    unknown = sorted(set(headers) - ALLOWED_COLUMNS)
    if unknown:
        errors.append(_issue(1, None, "CSV contains unsupported column names."))
    missing = sorted(set(REQUIRED_COLUMNS) - set(headers))
    if missing:
        errors.append(_issue(1, None, "CSV is missing one or more required columns."))
    if errors:
        return ValidationResult((), tuple(errors), ())

    seen_ids: set[str] = set()
    count = 0
    current_day = today or date.today()
    try:
        for line_number, cells in enumerate(reader, start=2):
            if not cells or all(not cell.strip() for cell in cells):
                continue
            count += 1
            if count > MAX_ROWS:
                errors.append(_issue(line_number, None, f"CSV exceeds the {MAX_ROWS}-row limit."))
                break
            if len(cells) != len(headers):
                errors.append(_issue(line_number, None, "CSV row has a different number of cells than the header."))
                continue

            raw = dict(zip(headers, cells))
            row_errors: list[ValidationIssue] = []
            post_id = raw.get("post_id", "").strip()
            if not post_id:
                row_errors.append(_issue(line_number, "post_id", "Post ID is required."))
            elif post_id in seen_ids:
                row_errors.append(_issue(line_number, "post_id", "Post ID is duplicated in this file."))
            else:
                seen_ids.add(post_id)

            platform = raw.get("platform", "").strip().lower()
            if platform not in ALLOWED_PLATFORMS:
                row_errors.append(_issue(line_number, "platform", "Platform must be linkedin or instagram."))

            published_text = raw.get("published_date", "").strip()
            try:
                published = date.fromisoformat(published_text)
                if published.isoformat() != published_text:
                    raise ValueError
                if published > current_day:
                    row_errors.append(_issue(line_number, "published_date", "Date cannot be in the future."))
            except ValueError:
                published = None
                row_errors.append(_issue(line_number, "published_date", "Date must be a valid ISO YYYY-MM-DD date."))

            raw_caption = raw.get("caption", "")
            sanitized = sanitize_caption(raw_caption, max_length=MAX_CAPTION_LENGTH)
            if len(raw_caption) > MAX_CAPTION_LENGTH or sanitized.truncated:
                row_errors.append(_issue(line_number, "caption", f"Caption exceeds {MAX_CAPTION_LENGTH} characters."))
            content_format = raw.get("content_format", "").strip()
            if not content_format:
                row_errors.append(_issue(line_number, "content_format", "Content format is required."))

            if "brand_id" in raw and expected_brand_id is not None:
                csv_brand_id = raw["brand_id"].strip()
                if csv_brand_id and csv_brand_id != expected_brand_id:
                    row_errors.append(_issue(line_number, "brand_id", "Row brand does not match the selected workspace."))

            numbers: dict[str, float | None] = {}
            for column in NUMERIC_COLUMNS:
                if column in raw:
                    number, number_error = _number(raw[column], line_number, column)
                    numbers[column] = number
                    if number_error:
                        row_errors.append(number_error)
                else:
                    numbers[column] = None

            if row_errors:
                errors.extend(row_errors)
                continue

            row_warnings = sanitized.flags
            if sanitized.flagged:
                for flag in sanitized.flags:
                    warnings.append(_issue(line_number, "caption", f"Caption flagged for review: {flag}."))
            # CSV brand_id is only compared above; identity always comes from this server argument.
            rows.append(PostRecord(
                post_id=post_id,
                platform=platform,
                published_date=published,  # validated above
                caption=sanitized.text,
                content_format=content_format,
                topic=raw.get("topic", "").strip() or None,
                impressions=numbers["impressions"],
                likes=numbers["likes"],
                comments=numbers["comments"],
                shares=numbers["shares"],
                saves=numbers["saves"],
                clicks=numbers["clicks"],
                engagement_rate=numbers["engagement_rate"],
                brand_id=expected_brand_id,
                warnings=row_warnings,
            ))
    except csv.Error:
        errors.append(_issue(count + 2, None, "CSV row is malformed."))

    return ValidationResult(tuple(rows), tuple(errors), tuple(warnings))
