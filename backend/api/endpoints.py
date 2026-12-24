
import logging
from pathlib import Path
from typing import Optional

import numpy as np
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

from backend.graph.workflow import SubGuardStateGraph


logger = logging.getLogger(__name__)

router = APIRouter()

analysis_cache = {
    "response": None,
}


# --------------------------------------------------
# NUMPY CONVERSION HELPER
# --------------------------------------------------

def convert_numpy_types(obj):

    if isinstance(obj, dict):
        return {
            str(key): convert_numpy_types(value)
            for key, value in obj.items()
        }

    if isinstance(obj, (list, tuple)):
        return [
            convert_numpy_types(value)
            for value in obj
        ]

    if isinstance(obj, np.ndarray):
        return obj.tolist()

    if isinstance(obj, np.generic):
        return obj.item()

    if isinstance(obj, pd.Timestamp):
        return obj.isoformat()

    if obj is pd.NaT:
        return None

    if pd.isna(obj):
        return None

    return obj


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

            "auditor_findings": [],
            "investigator_findings": [],

            "flagged_anomalies": [],
            "policy_matches": [],

            # New LLM analysis output.
            "ai_analysis": {},

            # Email functionality disabled.
            "drafted_emails": {},

            "execution_logs": [],
        }

        # --------------------------------------------------
        # STEP 4: RUN LANGGRAPH WORKFLOW
        # --------------------------------------------------

        logger.info("Starting RupeeGaurd LangGraph workflow")

        graph = SubGuardStateGraph()

        audit_state = graph.run(audit_state)

        logger.info("RupeeGaurd LangGraph workflow completed")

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
        # STEP 6: GET INDIVIDUAL FINDINGS
        # --------------------------------------------------

        auditor_findings = audit_state.get(
            "auditor_findings",
            [],
        )

        investigator_findings = audit_state.get(
            "investigator_findings",
            [],
        )

        flagged_anomalies = investigator_findings

        # --------------------------------------------------
        # STEP 7: CALCULATE FLAGGED TRANSACTION VALUE
        # --------------------------------------------------

        flagged_transaction_value = sum(
            float(item.get("amount") or 0)
            for item in investigator_findings
        )

        # --------------------------------------------------
        # STEP 8: GET AI ANALYSIS
        # --------------------------------------------------

        ai_analysis = audit_state.get(
            "ai_analysis",
            {},
        )

        # --------------------------------------------------
        # STEP 9: NORMALIZE OUTPUTS
        # --------------------------------------------------

        auditor_findings = convert_numpy_types(
            auditor_findings
        )

        investigator_findings = convert_numpy_types(
            investigator_findings
        )

        policy_matches = convert_numpy_types(
            audit_state.get("policy_matches", [])
        )

        execution_logs = convert_numpy_types(
            audit_state.get("execution_logs", [])
        )

        ai_analysis = convert_numpy_types(
            ai_analysis
        )

        # --------------------------------------------------
        # STEP 10: BUILD API RESPONSE
        # --------------------------------------------------

        response = AnalyzeResponse(
            total_spend=float(total_spend),

            # Preserving the existing response model field
            # for frontend compatibility.
            potential_savings=float(flagged_transaction_value),

            flagged_anomalies=investigator_findings,
            execution_logs=execution_logs,
            drafted_emails={},
        )

        response_payload = jsonable_encoder(response)

        response_payload["auditor_findings"] = jsonable_encoder(
            auditor_findings
        )

        response_payload["policy_matches"] = jsonable_encoder(
            policy_matches
        )

        response_payload["ai_analysis"] = jsonable_encoder(
            ai_analysis
        )

        response_payload["flagged_transaction_value"] = float(
            flagged_transaction_value
        )

        # Final safety conversion.
        response_payload = convert_numpy_types(
            response_payload
        )

        analysis_cache["response"] = response_payload

        logger.info(
            "Analysis completed. Auditor findings: %d | "
            "Investigator findings: %d | AI Analysis: %s",
            len(auditor_findings),
            len(investigator_findings),
            bool(ai_analysis),
        )

        return JSONResponse(
            content=response_payload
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
