
import logging
from pathlib import Path
from typing import Optional

import pandas as pd

from fastapi import (
    APIRouter,
    Body,
    UploadFile,
    File,
    Form,
    HTTPException,
)
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel

from backend.core import get_llm_client_with_fallback
from backend.utils import parse_csv
from backend.models import AnalyzeResponse, CaseDecisionRequest
from backend.graph.investigator import SubGuardStateGraph


logger = logging.getLogger(__name__)

router = APIRouter()

analysis_cache = {
    "response": None,
}


class CaseChatRequest(BaseModel):
    case_id: str
    question: str
    case_context: dict


# --------------------------------------------------
# CASE CHAT API
# --------------------------------------------------

@router.post("/case-chat")
async def case_chat(request: CaseChatRequest = Body(...)):

    logger.warning("STEP 1: Case Chat endpoint entered")

    try:
        logger.warning("STEP 2: Creating LLM client")

        client = get_llm_client_with_fallback()

        logger.warning(
            "STEP 3: Client created: %s",
            type(client).__name__
        )

        prompt = f"""
You are a helpful forensic analyst.

Case ID: {request.case_id}
Question: {request.question}
Case context: {request.case_context}

Answer concisely using only the supplied information.
"""

        logger.warning("STEP 4: About to invoke LLM")

        response = await client.ainvoke(prompt)

        logger.warning("STEP 5: LLM response received")

        return {"answer": response.content}

    except Exception as error:
        logger.exception("CASE CHAT ERROR")

        raise HTTPException(
            status_code=500,
            detail=f"Case chat failed: {str(error)}"
        ) from error

# --------------------------------------------------
# ANALYZE API
# --------------------------------------------------

@router.post("/analyze")
async def analyze(
    file: Optional[UploadFile] = File(None),
    use_sample: Optional[bool] = Form(None),
):

    try:

        # --------------------------------------------------
        # STEP 1: READ INPUT CSV
        # --------------------------------------------------

        if file is not None:

            contents = await file.read()

            if not contents:
                raise HTTPException(
                    status_code=400,
                    detail="Uploaded file is empty.",
                )

            df, detected_columns = parse_csv(contents)

        elif use_sample:

            sample_path = (
                Path(__file__).resolve().parents[1]
                / "data"
                / "sample_statement.csv"
            )

            if not sample_path.exists():
                raise HTTPException(
                    status_code=404,
                    detail="Sample transaction CSV was not found.",
                )

            df = pd.read_csv(sample_path)

            detected_columns = {
                "transaction_id": "TransactionID" in df.columns,
                "date": "Date" in df.columns,
                "merchant": "Merchant" in df.columns,
                "amount": "Amount" in df.columns,
                "status": "Status" in df.columns,
            }

        else:

            raise HTTPException(
                status_code=400,
                detail="No valid input provided.",
            )

        # --------------------------------------------------
        # STEP 2: VALIDATE DATASET
        # --------------------------------------------------

        if df.empty:
            raise HTTPException(
                status_code=400,
                detail="The CSV contains no transactions.",
            )

        # --------------------------------------------------
        # STEP 3: INITIALIZE AUDIT STATE
        # --------------------------------------------------

        audit_state = {
            "raw_transactions": df.to_dict(orient="records"),
            "detected_columns": detected_columns,
            "flagged_anomalies": [],
            "policy_matches": [],
            "drafted_emails": [],
            "execution_logs": [],
        }

        # --------------------------------------------------
        # STEP 4: RUN INVESTIGATION GRAPH
        # --------------------------------------------------

        graph = SubGuardStateGraph()

        audit_state = graph.run(audit_state)

        # --------------------------------------------------
        # STEP 5: CALCULATE TOTAL SPEND
        # --------------------------------------------------

        if "Amount" in df.columns:

            total_spend = float(
                pd.to_numeric(
                    df["Amount"],
                    errors="coerce",
                ).fillna(0).sum()
            )

        else:
            total_spend = 0.0

        # --------------------------------------------------
        # STEP 6: CALCULATE HIGH-RISK EXPOSURE
        # --------------------------------------------------

        flagged_anomalies = audit_state.get(
            "flagged_anomalies",
            [],
        )

        high_risk_exposure = sum(
            float(item.get("amount") or 0)
            for item in flagged_anomalies
        )

        # --------------------------------------------------
        # STEP 7: PREPARE DRAFTED EMAILS
        # --------------------------------------------------

        drafted_emails = {
            item.get(
                "case_id",
                item.get(
                    "transaction_id",
                    f"case_{i}",
                ),
            ): item.get("draft_notice", "")
            for i, item in enumerate(flagged_anomalies)
        }

        # --------------------------------------------------
        # STEP 8: BUILD API RESPONSE
        # --------------------------------------------------

        response = AnalyzeResponse(
            total_spend=total_spend,
            potential_savings=high_risk_exposure,
            flagged_anomalies=flagged_anomalies,
            execution_logs=audit_state.get(
                "execution_logs",
                [],
            ),
            drafted_emails=drafted_emails,
        )

        analysis_cache["response"] = response

        return JSONResponse(
            content=jsonable_encoder(response)
        )

    except HTTPException:
        raise

    except Exception as error:

        logger.exception(
            "Error in analyze endpoint"
        )

        raise HTTPException(
            status_code=500,
            detail=f"Transaction analysis failed: {str(error)}",
        ) from error


# --------------------------------------------------
# CASE DECISION API
# --------------------------------------------------

@router.post("/case-decision")
async def case_decision(
    request: CaseDecisionRequest = Body(...),
):

    decision = request.decision
    case_id = request.case_id
    notes = request.notes

    status_map = {
        "BLOCK_PAYEE": "Blocked",
        "STEP_UP_OTP": "Step-Up OTP Sent",
        "CLEAR_SAFE": "Cleared Safe",
    }

    status = status_map.get(
        decision,
        "Unknown",
    )

    updated_state = {
        "case_id": case_id,
        "status": status,
        "notes": notes,
    }

    return {
        "status": "success",
        "updated_state": updated_state,
    }
