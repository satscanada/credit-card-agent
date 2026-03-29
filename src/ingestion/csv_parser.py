import logging
from datetime import date
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, field_validator

logger = logging.getLogger(__name__)

REQUIRED_HEADERS = {"bank_name", "card_type", "date", "amount", "description"}
VALID_CARD_TYPES = {"Visa", "Mastercard", "Amex", "Discover"}


class TransactionCreate(BaseModel):
    bank_name: str
    card_type: str
    date: date
    amount: Decimal
    description: str

    @field_validator("card_type")
    @classmethod
    def validate_card_type(cls, v: str) -> str:
        if v not in VALID_CARD_TYPES:
            raise ValueError(f"card_type must be one of {sorted(VALID_CARD_TYPES)}, got '{v}'")
        return v

    @field_validator("description")
    @classmethod
    def validate_description(cls, v: str) -> str:
        if len(v) > 255:
            raise ValueError(f"description exceeds 255 characters (got {len(v)})")
        if not v.strip():
            raise ValueError("description cannot be blank")
        return v.strip()

    @field_validator("bank_name")
    @classmethod
    def validate_bank_name(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("bank_name cannot be blank")
        return v.strip()


class ParseResult(BaseModel):
    transactions: list[TransactionCreate]
    errors: list[dict]


def parse_csv(content: str) -> ParseResult:
    """Parse CSV content into validated TransactionCreate models.

    Rejects the entire file if any row fails validation.
    Returns ParseResult with transactions=[] and errors populated on failure.
    """
    lines = content.splitlines()
    if not lines:
        return ParseResult(transactions=[], errors=[{"row": 0, "error": "CSV file is empty"}])

    # Parse and validate headers
    raw_headers = [h.strip().lower() for h in lines[0].split(",")]
    missing = REQUIRED_HEADERS - set(raw_headers)
    if missing:
        return ParseResult(
            transactions=[],
            errors=[{"row": 0, "error": f"Missing required columns: {sorted(missing)}"}],
        )

    header_map = {h: i for i, h in enumerate(raw_headers)}
    data_lines = lines[1:]

    if not data_lines or all(not line.strip() for line in data_lines):
        return ParseResult(transactions=[], errors=[{"row": 0, "error": "CSV has no data rows"}])

    errors: list[dict] = []
    transactions: list[TransactionCreate] = []

    for line_num, line in enumerate(data_lines, start=2):
        if not line.strip():
            continue  # skip blank lines silently

        cols = line.split(",")
        if len(cols) < len(raw_headers):
            errors.append({"row": line_num, "error": f"Expected {len(raw_headers)} columns, got {len(cols)}"})
            continue

        raw: dict = {field: cols[header_map[field]].strip() for field in REQUIRED_HEADERS}

        # Parse date manually — never rely on pandas auto-parsing
        try:
            from datetime import datetime
            parsed_date = datetime.strptime(raw["date"], "%Y-%m-%d").date()
        except ValueError:
            errors.append({"row": line_num, "error": f"Invalid date '{raw['date']}' — expected YYYY-MM-DD"})
            continue

        # Parse amount
        try:
            parsed_amount = Decimal(raw["amount"])
        except InvalidOperation:
            errors.append({"row": line_num, "error": f"Invalid amount '{raw['amount']}'"})
            continue

        try:
            tx = TransactionCreate(
                bank_name=raw["bank_name"],
                card_type=raw["card_type"],
                date=parsed_date,
                amount=parsed_amount,
                description=raw["description"],
            )
            transactions.append(tx)
        except Exception as exc:
            errors.append({"row": line_num, "error": str(exc)})

    if errors:
        logger.warning("CSV parse failed with %d error(s)", len(errors))
        return ParseResult(transactions=[], errors=errors)

    logger.info("CSV parsed successfully: %d rows", len(transactions))
    return ParseResult(transactions=transactions, errors=[])
