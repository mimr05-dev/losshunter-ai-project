import csv
import io
from datetime import date, datetime

from openpyxl import load_workbook

ALLOWED_EXTENSIONS = (".csv", ".xlsx")


class FileFormatError(ValueError):
    pass


def _clean_header(value) -> str:
    return str(value or "").strip().lower().replace(" ", "_")


def _clean_cell(value):
    # Turns Excel cell values into the plain strings and numbers the validators expect
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        value = value.strip()
        return value if value != "" else None
    return value


def read_csv(content: bytes, max_rows: int) -> list[dict]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise FileFormatError("CSV must be UTF-8 encoded") from exc
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise FileFormatError("CSV has no header row")
    headers = [_clean_header(h) for h in reader.fieldnames]
    if len(set(headers)) != len(headers):
        raise FileFormatError("CSV has duplicate column names")
    rows = []
    for raw in reader:
        if None in raw:
            raise FileFormatError(f"Row {len(rows) + 2} has more values than the header")
        row = {headers[i]: _clean_cell(value) for i, value in enumerate(raw.values())}
        if all(value is None for value in row.values()):
            continue
        rows.append(row)
        if len(rows) > max_rows:
            raise FileFormatError(f"File has more than {max_rows} rows; split it into smaller files")
    return rows


def read_excel(content: bytes, max_rows: int) -> list[dict]:
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise FileFormatError("File is not a valid .xlsx workbook") from exc
    sheet = workbook.worksheets[0]
    iterator = sheet.iter_rows(values_only=True)
    try:
        headers = [_clean_header(h) for h in next(iterator)]
    except StopIteration as exc:
        raise FileFormatError("Workbook is empty") from exc
    if not any(headers) or len(set(headers)) != len(headers):
        raise FileFormatError("First row must hold unique column names")
    rows = []
    for values in iterator:
        row = {headers[i]: _clean_cell(v) for i, v in enumerate(values) if i < len(headers) and headers[i]}
        if all(value is None for value in row.values()):
            continue
        rows.append(row)
        if len(rows) > max_rows:
            raise FileFormatError(f"File has more than {max_rows} rows; split it into smaller files")
    workbook.close()
    return rows


def read_table(filename: str, content: bytes, max_rows: int) -> list[dict]:
    # Reads a CSV or Excel upload into a list of row dictionaries
    name = filename.lower()
    if name.endswith(".csv"):
        return read_csv(content, max_rows)
    if name.endswith(".xlsx"):
        return read_excel(content, max_rows)
    raise FileFormatError("Only .csv and .xlsx files are accepted")
