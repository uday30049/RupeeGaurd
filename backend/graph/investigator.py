import json
import numpy as np
import pandas as pd


# --------------------------------------------------
# HELPER FUNCTION
# --------------------------------------------------

def get_safe_value(row, *column_names, default=""):

    for column in column_names:

        value = row.get(column)

        if value is not None and pd.notna(value):
            return value

    return default


# --------------------------------------------------
# TOOL 1: STATISTICAL BASELINE
# --------------------------------------------------

class ComputeStatisticalBaselineTool:

    name = "compute_statistical_baseline"

    description = (
        "Compute statistical baseline comparing transaction amount "
        "and timestamp against norms in dataset."
    )

    def __init__(self, df: pd.DataFrame):
        self.df = df

    def _run(self, transaction_id: str) -> str:

        txns = self.df

        row_matches = txns.loc[
            txns["TransactionID"] == transaction_id
        ]

        if row_matches.empty:
            return f"TransactionID {transaction_id} not found."

        row = row_matches.iloc[0]

        amount = row["Amount"]

        merchant = get_safe_value(
            row,
            "Merchant",
            "merchant",
            default="unknown"
        )

        timestamp = pd.to_datetime(
            row["Date"],
            errors="coerce"
        )

        if pd.isna(amount) or pd.isna(timestamp):
            return (
                "Transaction data incomplete for "
                "statistical assessment."
            )

        amounts = pd.to_numeric(
            txns["Amount"],
            errors="coerce"
        ).dropna()

        if amounts.empty:
            return (
                "Transaction data incomplete for "
                "statistical assessment."
            )

        mean_amount = amounts.mean()

        p95_amount = np.percentile(
            amounts,
            95
        )

        if "Merchant" in txns.columns:

            cat_amounts = pd.to_numeric(
                txns.loc[
                    txns["Merchant"] == merchant,
                    "Amount"
                ],
                errors="coerce"
            ).dropna()

        else:
            cat_amounts = pd.Series(
                dtype="float64"
            )

        cat_mean = (
            cat_amounts.mean()
            if not cat_amounts.empty
            else mean_amount
        )

        risk_messages = []

        if amount > 3 * mean_amount:

            risk_messages.append(
                f"Amount {amount} is > 3x mean "
                f"{mean_amount:.2f}."
            )

        if amount > p95_amount:

            risk_messages.append(
                f"Amount {amount} exceeds 95th percentile "
                f"{p95_amount:.2f}."
            )

        if amount > 3 * cat_mean:

            risk_messages.append(
                f"Amount {amount} is > 3x average for merchant "
                f"{merchant} ({cat_mean:.2f})."
            )

        if 0 <= timestamp.hour <= 5:

            risk_messages.append(
                f"Transaction time {timestamp.hour} "
                "is in odd hours (0-5 AM)."
            )

        if risk_messages:
            return "; ".join(risk_messages)

        return (
            "Transaction appears normal within "
            "statistical baselines."
        )

    def run(self, transaction_id: str) -> str:
        return self._run(transaction_id)


# --------------------------------------------------
# TOOL 2: FAILURE AND VELOCITY PATTERNS
# --------------------------------------------------

class CheckFailureAndVelocityPatternsTool:

    name = "check_failure_and_velocity_patterns"

    description = (
        "Checks repeated failed attempts, rapid bursts, or unusual "
        "state/device jumps for sender/merchant/UPI ID."
    )

    def __init__(self, df: pd.DataFrame):
        self.df = df

    def _run(self, transaction_id: str) -> str:

        txns = self.df

        row_matches = txns.loc[
            txns["TransactionID"] == transaction_id
        ]

        if row_matches.empty:
            return f"TransactionID {transaction_id} not found."

        row = row_matches.iloc[0]

        sender_state = row.get("sender_state")
        device_type = row.get("device_type")

        merchant = get_safe_value(
            row,
            "Merchant",
            "merchant",
            default=None
        )

        # Identify the available status column.
        status_col = next(
            (
                col
                for col in [
                    "Status",
                    "status",
                    "transaction_status"
                ]
                if col in txns.columns
            ),
            None
        )

        # Identify the available sender column.
        sender_col = next(
            (
                col
                for col in [
                    "Sender UPI ID",
                    "sender_upi_id"
                ]
                if col in txns.columns
            ),
            None
        )

        sender = (
            row.get(sender_col)
            if sender_col
            else None
        )

        failed_retry_messages = []

        # Check repeated failed attempts.
        if status_col:

            statuses = (
                txns[status_col]
                .fillna("")
                .astype(str)
                .str.upper()
            )

            if sender_col and pd.notna(sender):

                sender_mask = (
                    txns[sender_col] == sender
                )

                sender_failed = int(
                    (
                        sender_mask
                        & (statuses == "FAILED")
                    ).sum()
                )

                if sender_failed > 1:

                    failed_retry_messages.append(
                        f"Sender has {sender_failed} "
                        "FAILED attempts."
                    )

            if (
                "Merchant" in txns.columns
                and merchant is not None
                and pd.notna(merchant)
            ):

                merchant_mask = (
                    txns["Merchant"] == merchant
                )

                merchant_failed = int(
                    (
                        merchant_mask
                        & (statuses == "FAILED")
                    ).sum()
                )

                if merchant_failed > 1:

                    failed_retry_messages.append(
                        f"Merchant has {merchant_failed} "
                        "FAILED attempts."
                    )

        # Check rapid transaction bursts within five minutes.
        txns_time = txns.copy()

        txns_time["Date"] = pd.to_datetime(
            txns_time["Date"],
            errors="coerce"
        )

        date_val = pd.to_datetime(
            row["Date"],
            errors="coerce"
        )

        if (
            pd.notna(date_val)
            and "Merchant" in txns_time.columns
            and merchant is not None
            and pd.notna(merchant)
        ):

            time_window = (
                date_val + pd.Timedelta(minutes=5)
            )

            burst_mask = (
                (txns_time["Merchant"] == merchant)
                & (txns_time["Date"] >= date_val)
                & (txns_time["Date"] <= time_window)
            )

            burst_txns = txns_time.loc[
                burst_mask
            ]

            if len(burst_txns) > 3:

                failed_retry_messages.append(
                    f"Rapid transaction burst: "
                    f"{len(burst_txns)} txns within 5 mins."
                )

        # Check unusual sender states.
        if "sender_state" in txns.columns:

            unique_states = (
                txns["sender_state"]
                .dropna()
                .unique()
            )

        else:
            unique_states = []

        if (
            sender_state is not None
            and pd.notna(sender_state)
            and sender_state not in unique_states
        ):

            failed_retry_messages.append(
                f"Sender state {sender_state} "
                "unusual for dataset."
            )

        # Check unusual device types.
        if "device_type" in txns.columns:

            unique_devices = (
                txns["device_type"]
                .dropna()
                .unique()
            )

        else:
            unique_devices = []

        if (
            device_type is not None
            and pd.notna(device_type)
            and device_type not in unique_devices
        ):

            failed_retry_messages.append(
                f"Device type {device_type} "
                "unusual for dataset."
            )

        if failed_retry_messages:
            return "; ".join(failed_retry_messages)

        return "No failure or velocity anomalies detected."

    def run(self, transaction_id: str) -> str:
        return self._run(transaction_id)


# --------------------------------------------------
# TOOL 3: RBI COMPLIANCE KNOWLEDGE BASE
# --------------------------------------------------

class QueryRBIComplianceKBTool:

    name = "query_rbi_compliance_kb"

    description = (
        "Searches RBI consumer protection policies knowledge base "
        "for relevant rules."
    )

    def __init__(self, kb_path: str):

        with open(
            kb_path,
            "r",
            encoding="utf-8"
        ) as file:

            self.kb = json.load(file)

    def _run(self, transaction_id: str) -> str:

        result_texts = []

        for policy in self.kb.get("policies", []):

            title = policy.get("title", "")
            details = policy.get("details", "")

            result_texts.append(
                f"{title}: {details}"
            )

        if result_texts:
            return "; ".join(result_texts)

        return "No RBI compliance policies found."

    def run(self, transaction_id: str) -> str:
        return self._run(transaction_id)


# --------------------------------------------------
# SUBGUARD INVESTIGATION GRAPH
# --------------------------------------------------

class SubGuardStateGraph:

    def __init__(self):

        self.df = None

        self.kb_path = (
            "backend/data/indian_consumer_policies.json"
        )

    def run(self, audit_state: dict) -> dict:

        raw_txns = audit_state.get(
            "raw_transactions",
            []
        )

        self.df = pd.DataFrame(raw_txns)

        # Handle empty transaction data.
        if self.df.empty:

            audit_state.setdefault(
                "execution_logs",
                []
            ).append(
                "No transactions to analyze."
            )

            audit_state["flagged_anomalies"] = []

            return audit_state

        # Validate columns BEFORE accessing them.
        required_columns = [
            "TransactionID",
            "Amount",
            "Date"
        ]

        missing_columns = [
            col
            for col in required_columns
            if col not in self.df.columns
        ]

        if missing_columns:

            raise ValueError(
                "Missing required transaction columns: "
                + ", ".join(missing_columns)
            )

        # Convert transaction dates and amounts.
        self.df["Date"] = pd.to_datetime(
            self.df["Date"],
            errors="coerce"
        )

        self.df["Amount"] = pd.to_numeric(
            self.df["Amount"],
            errors="coerce"
        )

        # Initialize tools.
        baseline_tool = ComputeStatisticalBaselineTool(
            self.df
        )

        failure_tool = CheckFailureAndVelocityPatternsTool(
            self.df
        )

        rbi_tool = QueryRBIComplianceKBTool(
            self.kb_path
        )

        tools = [
            baseline_tool,
            failure_tool,
            rbi_tool
        ]

        flagged = []

        mean_amount = self.df["Amount"].mean()

        # --------------------------------------------------
        # CALCULATE RISK SCORES
        # --------------------------------------------------

        for _, row in self.df.iterrows():

            risk_score = 0

            # Fraud flag contributes 50 points.
            fraud_flag = row.get(
                "fraud_flag",
                0
            )

            if str(fraud_flag).strip() in ["1", "1.0", "True", "true"]:
                risk_score += 50

            # Failed transaction contributes 30 points.
            status_columns = [
                col
                for col in [
                    "Status",
                    "status",
                    "transaction_status"
                ]
                if col in self.df.columns
            ]

            if any(
                str(row.get(col, "")).strip().upper() == "FAILED"
                for col in status_columns
            ):

                risk_score += 30

            # Amount more than 3x the dataset mean contributes 20 points.
            amount = row["Amount"]

            if (
                pd.notna(amount)
                and pd.notna(mean_amount)
                and amount > 3 * mean_amount
            ):

                risk_score += 20

            if risk_score > 0:

                flagged.append(
                    (risk_score, row)
                )

        # Highest-risk transactions first.
        flagged.sort(
            key=lambda x: x[0],
            reverse=True
        )

        # Investigate the top five.
        top_cases = flagged[:20]

        results = []

        # --------------------------------------------------
        # INVESTIGATE FLAGGED TRANSACTIONS
        # --------------------------------------------------

        for score, tx_row in top_cases:

            txid = tx_row["TransactionID"]

            tools_invoked = []
            evidence_bullets = []

            rbi_citation = ""

            # Run all investigation tools.
            for tool in tools:

                result = tool.run(txid)

                tools_invoked.append(
                    tool.name
                )

                if result:
                    evidence_bullets.append(
                        result
                    )

                if tool.name == "query_rbi_compliance_kb":

                    rbi_citation = result or ""

            # Determine recommended action.
            recommended_action = (
                "Escalate to RBI Compliance Team"
                if score >= 70
                else "Monitor and Review"
            )

            # Determine risk level.
            risk_level = (
                "Critical"
                if score >= 80
                else (
                    "High"
                    if score >= 50
                    else "Medium"
                )
            )

            # Format transaction date safely.
            transaction_date = tx_row["Date"]

            if pd.notna(transaction_date):

                formatted_datetime = (
                    transaction_date.strftime(
                        "%Y-%m-%d %H:%M:%S"
                    )
                )

                formatted_date = (
                    transaction_date.strftime(
                        "%Y-%m-%d"
                    )
                )

            else:

                formatted_datetime = ""
                formatted_date = ""

            # Get merchant safely, even if the value is NaN.
            merchant_or_payee = get_safe_value(
                tx_row,
                "Merchant",
                "merchant",
                default=""
            )

            # Convert amount to a regular Python float.
            amount_value = (
                float(tx_row["Amount"])
                if pd.notna(tx_row["Amount"])
                else 0.0
            )

            # Generate customer notification.
            draft_notice = (
                f"Dear Customer, your transaction {txid} "
                f"of amount {amount_value} on "
                f"{formatted_date} has triggered a risk alert. "
                "Please review the transaction and contact "
                "your bank if you do not recognize it."
            )

            # Every flagged case receives a case_id.
            case_result = {

                "case_id": f"CASE-{txid}",

                "transaction_id": str(txid),

                "merchant_or_payee": str(
                    merchant_or_payee
                ),

                "amount": amount_value,

                "date": formatted_datetime,

                "risk_score": int(score),

                "risk_level": risk_level,

                "evidence_bullets": evidence_bullets,

                "tools_invoked": tools_invoked,

                "rbi_citation": rbi_citation,

                "recommended_action": recommended_action,

                "draft_notice": draft_notice
            }

            results.append(
                case_result
            )

        # Store investigation results.
        audit_state["flagged_anomalies"] = results

        audit_state.setdefault(
            "execution_logs",
            []
        ).append(
            "Completed risk triage and investigation "
            "for top flagged transactions."
        )

        return audit_state