
import io
import json
import re
from datetime import datetime
from typing import Optional

import pandas as pd

from langchain.schema import HumanMessage, SystemMessage

from backend.core import get_llm_client_with_fallback


# --------------------------------------------------
# COLUMN NORMALIZATION
# --------------------------------------------------

def normalize_column_name(col_name: str) -> str:
    """Normalize a column name for matching."""
    return re.sub(r"[^a-z0-9]", "", str(col_name).lower())


def dynamic_column_mapping(columns) -> dict:
    """Map commonly used CSV column names to canonical names."""
    norm_cols = {
        normalize_column_name(column): column
        for column in columns
    }

    mapping = {}

    candidates = {
        "transactionid": [
            "transactionid",
            "txn_id",
            "id",
            "transaction_id",
        ],
        "date": [
            "date",
            "timestamp",
            "trans_date",
            "transaction_date",
        ],
        "merchant": [
            "merchant",
            "receiver_name",
            "payee",
            "merchant_category",
        ],
        "amount": [
            "amount",
            "transamount",
            "transaction_amount",
            "amt",
            "value",
            "amount_inr",
        ],
    }

    canonical_names = {
        "transactionid": "TransactionID",
        "date": "Date",
        "merchant": "Merchant",
        "amount": "Amount",
    }

    for canonical, aliases in candidates.items():
        for alias in aliases:
            normalized_alias = normalize_column_name(alias)

            if normalized_alias in norm_cols:
                original_column = norm_cols[normalized_alias]
                mapping[original_column] = canonical_names[canonical]
                break

    extras = [
        "fraud_flag",
        "status",
        "transaction_status",
        "sender_state",
        "device_type",
        "hour_of_day",
        "sender_upi_id",
        "receiver_upi_id",
    ]

    for extra in extras:
        normalized_extra = normalize_column_name(extra)

        if normalized_extra in norm_cols:
            original_column = norm_cols[normalized_extra]

            if extra == "status" or extra == "transaction_status":
                mapping[original_column] = "Status"
            else:
                mapping[original_column] = extra

    return mapping


# --------------------------------------------------
# MERCHANT CLEANING
# --------------------------------------------------

def clean_merchant_name(raw_name: str) -> str:
    if not isinstance(raw_name, str):
        return ""

    value = raw_name.strip()
    tokens = value.split("/")

    noise_tokens = {
        "upi",
        "dr",
        "cr",
        "yesb",
        "no",
        "yes",
        "payment",
        "auto",
        "netflix",
        "paytm",
        "phonepe",
        "gpay",
        "googlepay",
        "amazon",
        "paymentgateway",
    }

    filtered = [
        token
        for token in tokens
        if token.lower() not in noise_tokens
        and not re.match(r"^\d{4,}$", token)
    ]

    merchant_name = " ".join(filtered) if filtered else value

    return merchant_name.title()


# --------------------------------------------------
# AMOUNT PARSING
# --------------------------------------------------

def parse_amount(val) -> Optional[float]:
    if pd.isna(val):
        return None

    if isinstance(val, str):
        cleaned = re.sub(r"[₹$€,]", "", val.strip())

        try:
            amount = float(cleaned)
            return abs(amount) if amount != 0 else None
        except (ValueError, TypeError):
            return None

    try:
        amount = float(val)
        return abs(amount) if amount != 0 else None
    except (ValueError, TypeError):
        return None


# --------------------------------------------------
# TRANSACTION ID GENERATION
# --------------------------------------------------

def auto_generate_ids(n: int, prefix: str = "TXN-") -> list:
    return [
        f"{prefix}{str(i + 1).zfill(4)}"
        for i in range(n)
    ]


# --------------------------------------------------
# LOCAL CSV COLUMN MAPPING
# --------------------------------------------------

def local_fallback_mapping(columns) -> Optional[dict]:
    """
    Use local mapping when the CSV already contains
    TransactionID, Date, Merchant and Amount columns.
    """

    normalized_columns = {
        normalize_column_name(column): column
        for column in columns
    }

    required = {
        "transactionid",
        "date",
        "merchant",
        "amount",
    }

    if not required.issubset(set(normalized_columns.keys())):
        return None

    mapping = {}

    canonical_names = {
        "transactionid": "TransactionID",
        "date": "Date",
        "merchant": "Merchant",
        "amount": "Amount",
    }

    for normalized_name, canonical_name in canonical_names.items():
        original_column = normalized_columns[normalized_name]
        mapping[original_column] = canonical_name

    return mapping


# --------------------------------------------------
# AI-BASED CSV SCHEMA MAPPING
# --------------------------------------------------

def call_llm_schema_mapper(
    headers_csv: str,
    execution_logs: list = None,
) -> dict:

    client = get_llm_client_with_fallback()

    system_prompt = """
You are a CSV schema mapping assistant.

Your task is to identify which CSV columns correspond to
the following canonical transaction fields:

- transaction_id
- date
- merchant
- amount
- status

Return a valid JSON object with exactly these keys.

The value for each key must be:
- The original CSV column name if a matching column exists.
- null if no matching column exists.

Do not rename the original CSV columns.
Do not invent column names.
Return only valid JSON without Markdown fences or explanations.

Example:
{
    "transaction_id": "Txn Ref",
    "date": "Transaction Date",
    "merchant": "Receiver Name",
    "amount": "Transaction Value",
    "status": null
}
"""

    user_prompt = f"""
CSV headers and sample rows:

{headers_csv}

Identify the matching columns.
"""

    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_prompt),
    ]

    # Azure OpenAI is attempted first.
    # Gemini is used automatically if Azure invocation fails.
    response = client.invoke(messages)

    content = response.content

    if not isinstance(content, str):
        content = str(content)

    # Handle accidental Markdown code fences.
    content = content.strip()

    if content.startswith("```"):
        content = re.sub(
            r"^```(?:json)?\s*",
            "",
            content,
            flags=re.IGNORECASE,
        )
        content = re.sub(r"\s*```$", "", content)

    try:
        mapping = json.loads(content)

    except json.JSONDecodeError:
        # Try extracting a JSON object if the model added extra text.
        match = re.search(r"\{.*\}", content, flags=re.DOTALL)

        if not match:
            raise RuntimeError(
                f"Could not extract JSON from LLM response: {content}"
            )

        try:
            mapping = json.loads(match.group(0))
        except json.JSONDecodeError as error:
            raise RuntimeError(
                f"Invalid JSON returned by LLM: {content}"
            ) from error

    if not isinstance(mapping, dict):
        raise RuntimeError("LLM schema mapping did not return a JSON object.")

    expected_fields = [
        "transaction_id",
        "date",
        "merchant",
        "amount",
        "status",
    ]

    # Ensure all expected keys exist.
    for field in expected_fields:
        mapping.setdefault(field, None)

    if execution_logs is not None:
        execution_logs.append(
            f"LLM schema mapping result: {mapping}"
        )

    return mapping


# --------------------------------------------------
# CSV PARSING
# --------------------------------------------------

def parse_csv(
    file_bytes: bytes,
    execution_logs: list = None,
) -> tuple[pd.DataFrame, dict]:

    try:
        df = pd.read_csv(io.BytesIO(file_bytes))

    except Exception as error:
        raise ValueError(
            f"Could not parse CSV: {str(error)}"
        ) from error

    if df.empty:
        raise ValueError("CSV is empty.")

    # Limit the number of rows processed.
    truncated = False
    MAX_ROWS = 1000

    if len(df) > MAX_ROWS:
        df = df.head(MAX_ROWS).copy()
        truncated = True

    if execution_logs is not None and truncated:
        execution_logs.append(
            "Note: CSV truncated to first 250 rows for efficient processing."
        )

    original_columns = df.columns.tolist()

    # --------------------------------------------------
    # STEP 1: TRY LOCAL COLUMN MAPPING
    # --------------------------------------------------

    fallback = local_fallback_mapping(df.columns)

    if fallback:
        if execution_logs is not None:
            execution_logs.append(
                "Using local CSV column mapping."
            )

        df.rename(columns=fallback, inplace=True)

        # Date handling.
        if "Date" in df.columns:
            df["Date"] = pd.to_datetime(
                df["Date"],
                errors="coerce",
            ).fillna(
                pd.Timestamp(
                    datetime.today().strftime("%Y-%m-%d")
                )
            )
        else:
            df["Date"] = pd.Timestamp.today().normalize()

        # Merchant handling.
        if "Merchant" in df.columns:
            df["Merchant"] = df["Merchant"].apply(
                clean_merchant_name
            )

        # Amount handling.
        if "Amount" in df.columns:
            df["Amount"] = df["Amount"].apply(parse_amount)

            # Preserve the original local-mapping behaviour:
            # rows without valid amounts are removed.
            df = df[df["Amount"].notna()]

        # Generate missing transaction IDs.
        if "TransactionID" not in df.columns:
            df["TransactionID"] = auto_generate_ids(len(df))

        # Default category.
        if "Category" not in df.columns:
            df["Category"] = "General"

        df.reset_index(drop=True, inplace=True)

        detected_columns = {
            "transaction_id": "TransactionID" in df.columns,
            "date": "Date" in df.columns,
            "merchant": (
                "Merchant" in df.columns
                and df["Merchant"].astype(str).str.strip().astype(bool).any()
            ),
            "amount": (
                "Amount" in df.columns
                and df["Amount"].notna().any()
            ),
            "status": "Status" in df.columns,
        }

        if execution_logs is not None:
            if not detected_columns["merchant"]:
                execution_logs.append(
                    "Warning: 'Merchant' column not detected; "
                    "some analyses will be skipped."
                )

            if not detected_columns["amount"]:
                execution_logs.append(
                    "Warning: 'Amount' column not detected; "
                    "some analyses will be skipped."
                )

        return df, detected_columns

    # --------------------------------------------------
    # STEP 2: USE AI COLUMN MAPPING
    # --------------------------------------------------

    if execution_logs is not None:
        execution_logs.append(
            "Standard columns not found. Using AI schema mapping."
        )

    sample_csv = df.head(2).to_csv(index=False)

    mapping = call_llm_schema_mapper(
        sample_csv,
        execution_logs,
    )

    if execution_logs is not None:
        execution_logs.append(
            f"LLM returned mapping: {mapping}"
        )
        execution_logs.append(
            f"CSV columns: {original_columns}"
        )

    # --------------------------------------------------
    # STEP 3: RENAME MAPPED COLUMNS
    # --------------------------------------------------

    canonical_names = {
        "transaction_id": "TransactionID",
        "date": "Date",
        "merchant": "Merchant",
        "amount": "Amount",
        "status": "Status",
    }

    rename_dict = {}

    for canonical_field, csv_column in mapping.items():

        if (
            canonical_field in canonical_names
            and csv_column is not None
            and csv_column in df.columns
        ):
            rename_dict[csv_column] = canonical_names[canonical_field]

    df.rename(columns=rename_dict, inplace=True)

    # --------------------------------------------------
    # STEP 4: HANDLE MISSING COLUMNS
    # --------------------------------------------------

    if "Date" in df.columns:
        df["Date"] = pd.to_datetime(
            df["Date"],
            errors="coerce",
        ).fillna(
            pd.Timestamp(
                datetime.today().strftime("%Y-%m-%d")
            )
        )
    else:
        df["Date"] = pd.Timestamp.today().normalize()

    if "Merchant" in df.columns:
        df["Merchant"] = df["Merchant"].apply(
            clean_merchant_name
        )
    else:
        df["Merchant"] = ""

    if "Amount" in df.columns:
        df["Amount"] = df["Amount"].apply(parse_amount)

        # Keep rows with missing amounts for partial analysis.
    else:
        df["Amount"] = None

    if "TransactionID" not in df.columns:
        df["TransactionID"] = auto_generate_ids(len(df))

    if "Category" not in df.columns:
        df["Category"] = "General"

    # --------------------------------------------------
    # STEP 5: DETECT AVAILABLE COLUMNS
    # --------------------------------------------------

    df.reset_index(drop=True, inplace=True)

    detected_columns = {
        "transaction_id": "TransactionID" in df.columns,
        "date": "Date" in df.columns,
        "merchant": (
            "Merchant" in df.columns
            and df["Merchant"].astype(str).str.strip().astype(bool).any()
        ),
        "amount": (
            "Amount" in df.columns
            and df["Amount"].notna().any()
        ),
        "status": "Status" in df.columns,
    }

    if execution_logs is not None:

        if not detected_columns["merchant"]:
            execution_logs.append(
                "Warning: 'Merchant' column not detected or empty; "
                "some analyses will be skipped."
            )

        if not detected_columns["amount"]:
            execution_logs.append(
                "Warning: 'Amount' column not detected or empty; "
                "some analyses will be skipped."
            )

    return df, detected_columns
