
import numpy as np
import pandas as pd


# --------------------------------------------------
# HELPER FUNCTIONS
# --------------------------------------------------

def get_safe_value(row, *column_names, default=""):
    for column in column_names:
        value = row.get(column)

        if value is not None and pd.notna(value):
            return value

    return default


def get_status_columns(df):
    return [
        col
        for col in [
            "Status",
            "status",
            "transaction_status",
            "Transaction_Status"
        ]
        if col in df.columns
    ]


def get_sender_column(df):
    return next(
        (
            col for col in [
                "Sender UPI ID",
                "sender_upi_id"
            ]
            if col in df.columns
        ),
        None
    )


def get_merchant_column(df):
    return next(
        (
            col for col in ["Merchant", "merchant"]
            if col in df.columns
        ),
        None
    )


# --------------------------------------------------
# TOOL 1: STATISTICAL BASELINE
# --------------------------------------------------

class ComputeStatisticalBaselineTool:

    name = "compute_statistical_baseline"

    description = (
        "Compare transaction amount and timestamp "
        "against statistical dataset baselines."
    )

    def __init__(self, df: pd.DataFrame):
        self.df = df

    def _run(self, transaction_id: str) -> str:

        txns = self.df

        row_matches = txns.loc[
            txns["TransactionID"].astype(str) == str(transaction_id)
        ]

        if row_matches.empty:
            return ""

        row = row_matches.iloc[0]

        amount = row["Amount"]
        timestamp = row["Date"]

        merchant = get_safe_value(
            row,
            "Merchant",
            "merchant",
            default="unknown"
        )

        if pd.isna(amount):
            return ""

        amounts = pd.to_numeric(
            txns["Amount"],
            errors="coerce"
        ).dropna()

        if amounts.empty:
            return ""

        mean_amount = amounts.mean()
        p95_amount = np.percentile(amounts, 95)

        merchant_col = get_merchant_column(txns)

        if merchant_col:

            merchant_amounts = pd.to_numeric(
                txns.loc[
                    txns[merchant_col] == merchant,
                    "Amount"
                ],
                errors="coerce"
            ).dropna()

        else:
            merchant_amounts = pd.Series(dtype="float64")

        merchant_mean = (
            merchant_amounts.mean()
            if not merchant_amounts.empty
            else mean_amount
        )

        evidence = []

        if amount > 3 * mean_amount:
            evidence.append(
                f"Amount ₹{amount:.2f} exceeds 3 times "
                f"the dataset average of ₹{mean_amount:.2f}."
            )

        if amount > p95_amount:
            evidence.append(
                f"Amount ₹{amount:.2f} exceeds the "
                f"95th percentile of ₹{p95_amount:.2f}."
            )

        if amount > 3 * merchant_mean:
            evidence.append(
                f"Amount ₹{amount:.2f} exceeds 3 times "
                f"the average for merchant {merchant} "
                f"(₹{merchant_mean:.2f})."
            )

        if pd.notna(timestamp) and 0 <= timestamp.hour <= 5:
            evidence.append(
                f"Transaction occurred at "
                f"{timestamp.strftime('%H:%M')}, "
                "within the unusual 12 AM–5 AM time window."
            )

        return "; ".join(evidence)

    def run(self, transaction_id: str) -> str:
        return self._run(transaction_id)


# --------------------------------------------------
# TOOL 2: FAILURE AND VELOCITY PATTERNS
# --------------------------------------------------

class CheckFailureAndVelocityPatternsTool:

    name = "check_failure_and_velocity_patterns"

    description = (
        "Checks repeated failed attempts by the same sender "
        "and rapid transaction bursts by the same sender."
    )

    def __init__(self, df: pd.DataFrame):
        self.df = df

    def _run(self, transaction_id: str) -> str:

        txns = self.df

        row_matches = txns.loc[
            txns["TransactionID"].astype(str) == str(transaction_id)
        ]

        if row_matches.empty:
            return ""

        row = row_matches.iloc[0]

        sender_col = get_sender_column(txns)
        status_columns = get_status_columns(txns)

        evidence = []

        if sender_col and status_columns:

            sender = row.get(sender_col)

            if pd.notna(sender):

                sender_mask = txns[sender_col] == sender

                statuses = (
                    txns[status_columns[0]]
                    .fillna("")
                    .astype(str)
                    .str.strip()
                    .str.upper()
                )

                sender_failed = int(
                    (
                        sender_mask
                        & (statuses == "FAILED")
                    ).sum()
                )

                if sender_failed > 1:
                    evidence.append(
                        f"Sender has {sender_failed} FAILED "
                        "transaction attempts in the dataset."
                    )

        if sender_col:

            sender = row.get(sender_col)
            timestamp = row["Date"]

            if pd.notna(sender) and pd.notna(timestamp):

                sender_transactions = txns.loc[
                    txns[sender_col] == sender
                ]

                sender_dates = pd.to_datetime(
                    sender_transactions["Date"],
                    errors="coerce"
                )

                window_start = (
                    timestamp - pd.Timedelta(minutes=5)
                )

                window_end = (
                    timestamp + pd.Timedelta(minutes=5)
                )

                burst_count = int(
                    (
                        (sender_dates >= window_start)
                        & (sender_dates <= window_end)
                    ).sum()
                )

                if burst_count > 3:
                    evidence.append(
                        f"Rapid transaction burst: sender made "
                        f"{burst_count} transactions within a "
                        "10-minute window around this transaction."
                    )

        return "; ".join(evidence)

    def run(self, transaction_id: str) -> str:
        return self._run(transaction_id)


# --------------------------------------------------
# INVESTIGATION ENGINE
# --------------------------------------------------

class SubGuardStateGraph:

    def __init__(self):
        self.df = None

    def run(self, audit_state: dict) -> dict:

        raw_txns = audit_state.get(
            "raw_transactions",
            []
        )

        self.df = pd.DataFrame(raw_txns)

        if self.df.empty:

            audit_state.setdefault(
                "execution_logs",
                []
            ).append("No transactions to analyze.")

            audit_state["investigator_findings"] = []

            return audit_state

        # Validate required columns.
        required_columns = [
            "TransactionID",
            "Amount",
            "Date"
        ]

        missing_columns = [
            col for col in required_columns
            if col not in self.df.columns
        ]

        if missing_columns:
            raise ValueError(
                "Missing required transaction columns: "
                + ", ".join(missing_columns)
            )

        # Normalize data.
        self.df["Date"] = pd.to_datetime(
            self.df["Date"],
            errors="coerce"
        )

        self.df["Amount"] = pd.to_numeric(
            self.df["Amount"],
            errors="coerce"
        )

        status_columns = get_status_columns(self.df)
        sender_col = get_sender_column(self.df)
        merchant_col = get_merchant_column(self.df)

        # Initialize tools.
        baseline_tool = ComputeStatisticalBaselineTool(
            self.df
        )

        failure_tool = CheckFailureAndVelocityPatternsTool(
            self.df
        )

        tools = [
            baseline_tool,
            failure_tool
        ]

        flagged = []

        # Statistical baselines.
        valid_amounts = self.df["Amount"].dropna()

        mean_amount = (
            valid_amounts.mean()
            if not valid_amounts.empty
            else 0
        )

        p95_amount = (
            np.percentile(valid_amounts, 95)
            if not valid_amounts.empty
            else 0
        )

        # --------------------------------------------------
        # CALCULATE RISK SCORES
        # --------------------------------------------------

        for _, row in self.df.iterrows():

            risk_score = 0
            scoring_evidence = []

            txid = row["TransactionID"]
            amount = row["Amount"]
            timestamp = row["Date"]

            # ----------------------------------------------
            # 1. FAILED TRANSACTION: +10
            # ----------------------------------------------

            failed_status = any(
                str(row.get(col, "")).strip().upper() == "FAILED"
                for col in status_columns
            )

            if failed_status:

                risk_score += 10

                scoring_evidence.append(
                    "Transaction status is FAILED "
                    "(risk contribution: +10 points)."
                )

            # ----------------------------------------------
            # 2. AMOUNT ANOMALY: +20 OR +35
            # ----------------------------------------------

            amount_score = 0
            merchant_mean = 0

            if pd.notna(amount):

                if merchant_col:

                    merchant = row.get(merchant_col)

                    if pd.notna(merchant):

                        merchant_amounts = pd.to_numeric(
                            self.df.loc[
                                self.df[merchant_col] == merchant,
                                "Amount"
                            ],
                            errors="coerce"
                        ).dropna()

                        if not merchant_amounts.empty:
                            merchant_mean = merchant_amounts.mean()

                # Extreme anomaly:
                # More than 5x dataset mean,
                # more than 2x the 95th percentile,
                # OR more than 5x merchant average.

                extreme_amount = False

                if mean_amount > 0 and amount > 5 * mean_amount:
                    extreme_amount = True

                if p95_amount > 0 and amount > 2 * p95_amount:
                    extreme_amount = True

                if merchant_mean > 0 and amount > 5 * merchant_mean:
                    extreme_amount = True

                # Moderate anomaly:
                # More than 3x dataset mean,
                # above the 95th percentile,
                # OR more than 3x merchant average.

                moderate_amount = False

                if mean_amount > 0 and amount > 3 * mean_amount:
                    moderate_amount = True

                if p95_amount > 0 and amount > p95_amount:
                    moderate_amount = True

                if merchant_mean > 0 and amount > 3 * merchant_mean:
                    moderate_amount = True

                if extreme_amount:
                    amount_score = 35

                    scoring_evidence.append(
                        f"Extreme amount anomaly: ₹{float(amount):.2f} "
                        "is significantly higher than statistical "
                        "dataset or merchant baselines "
                        "(risk contribution: +35 points)."
                    )

                elif moderate_amount:
                    amount_score = 20

                    scoring_evidence.append(
                        f"Moderate amount anomaly: ₹{float(amount):.2f} "
                        "is higher than the expected dataset or "
                        "merchant baseline "
                        "(risk contribution: +20 points)."
                    )

            risk_score += amount_score

            # ----------------------------------------------
            # 3. REPEATED FAILED ATTEMPTS: +15
            # ----------------------------------------------

            if sender_col and status_columns:

                sender = row.get(sender_col)

                if pd.notna(sender):

                    sender_mask = (
                        self.df[sender_col] == sender
                    )

                    statuses = (
                        self.df[status_columns[0]]
                        .fillna("")
                        .astype(str)
                        .str.strip()
                        .str.upper()
                    )

                    sender_failed_count = int(
                        (
                            sender_mask
                            & (statuses == "FAILED")
                        ).sum()
                    )

                    if sender_failed_count > 1:

                        risk_score += 15

                        scoring_evidence.append(
                            f"Sender has {sender_failed_count} "
                            "FAILED attempts in the dataset "
                            "(risk contribution: +15 points)."
                        )

            # ----------------------------------------------
            # 4. RAPID TRANSACTION BURST: +20
            # ----------------------------------------------

            if sender_col:

                sender = row.get(sender_col)

                if pd.notna(sender) and pd.notna(timestamp):

                    sender_dates = pd.to_datetime(
                        self.df.loc[
                            self.df[sender_col] == sender,
                            "Date"
                        ],
                        errors="coerce"
                    )

                    window_start = (
                        timestamp - pd.Timedelta(minutes=5)
                    )

                    window_end = (
                        timestamp + pd.Timedelta(minutes=5)
                    )

                    burst_count = int(
                        (
                            (sender_dates >= window_start)
                            & (sender_dates <= window_end)
                        ).sum()
                    )

                    if burst_count > 3:

                        risk_score += 20

                        scoring_evidence.append(
                            f"Sender made {burst_count} transactions "
                            "within a 10-minute window "
                            "(risk contribution: +20 points)."
                        )

            # ----------------------------------------------
            # 5. UNUSUAL TRANSACTION TIME: +10
            # ----------------------------------------------

            if (
                pd.notna(timestamp)
                and 0 <= timestamp.hour <= 5
            ):

                risk_score += 10

                scoring_evidence.append(
                    f"Transaction occurred at "
                    f"{timestamp.strftime('%H:%M')} during "
                    "the unusual 12 AM–5 AM window "
                    "(risk contribution: +10 points)."
                )

            # Keep transactions with at least one risk signal.
            if risk_score > 0:

                flagged.append(
                    (
                        min(risk_score, 100),
                        row,
                        scoring_evidence
                    )
                )

        # Highest-risk transactions first.
        flagged.sort(
            key=lambda x: x[0],
            reverse=True
        )

        # Investigate top 20.
        top_cases = flagged[:20]

        results = []

        # --------------------------------------------------
        # INVESTIGATE FLAGGED TRANSACTIONS
        # --------------------------------------------------

        for score, tx_row, scoring_evidence in top_cases:

            txid = tx_row["TransactionID"]

            tools_invoked = []

            evidence_bullets = list(scoring_evidence)

            # Run the supporting tools.
            # Their overlapping observations are not appended
            # because the scoring engine already provides
            # canonical evidence for each risk signal.

            for tool in tools:

                tool.run(txid)
                tools_invoked.append(tool.name)

            if not evidence_bullets:

                evidence_bullets.append(
                    "Transaction was flagged by the risk "
                    "scoring engine. No additional supporting "
                    "evidence was available."
                )

            # ----------------------------------------------
            # RISK CLASSIFICATION
            # ----------------------------------------------

            if score >= 70:

                risk_level = "Critical"

                recommended_action = (
                    "Escalate to RBI Compliance Team"
                )

            elif score >= 50:

                risk_level = "High"

                recommended_action = (
                    "Prioritize Manual Investigation"
                )

            elif score >= 30:

                risk_level = "Medium"

                recommended_action = (
                    "Monitor and Review"
                )

            else:

                risk_level = "Low"

                recommended_action = (
                    "Routine Monitoring"
                )

            # ----------------------------------------------
            # FORMAT DATE
            # ----------------------------------------------

            transaction_date = tx_row["Date"]

            if pd.notna(transaction_date):

                formatted_datetime = (
                    transaction_date.strftime(
                        "%Y-%m-%d %H:%M:%S"
                    )
                )

                formatted_date = (
                    transaction_date.strftime("%Y-%m-%d")
                )

            else:

                formatted_datetime = ""
                formatted_date = ""

            # ----------------------------------------------
            # TRANSACTION DETAILS
            # ----------------------------------------------

            merchant_or_payee = get_safe_value(
                tx_row,
                "Merchant",
                "merchant",
                default=""
            )

            amount_value = (
                float(tx_row["Amount"])
                if pd.notna(tx_row["Amount"])
                else 0.0
            )

            # ----------------------------------------------
            # CUSTOMER NOTIFICATION
            # ----------------------------------------------

            draft_notice = (
                f"Dear Customer, your transaction {txid} "
                f"of amount ₹{amount_value:.2f} on "
                f"{formatted_date} has triggered a risk alert. "
                "Please review the transaction and contact "
                "your bank if you do not recognize it."
            )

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

                "rbi_citation": None,

                "recommended_action": recommended_action,

                "draft_notice": draft_notice
            }

            results.append(case_result)

        # --------------------------------------------------
        # STORE INVESTIGATION RESULTS
        # --------------------------------------------------

        audit_state["investigator_findings"] = results

        audit_state.setdefault(
            "execution_logs",
            []
        ).append(
            f"Investigator Node: Completed investigation "
            f"for {len(results)} flagged transactions."
        )

        return audit_state
