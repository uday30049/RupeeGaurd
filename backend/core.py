
import os
import logging
import base64
from pathlib import Path
from dataclasses import dataclass
from functools import lru_cache

import httpx
from dotenv import load_dotenv
from langchain_openai import AzureChatOpenAI
from langchain.schema import HumanMessage, SystemMessage, AIMessage


# --------------------------------------------------
# ENVIRONMENT CONFIGURATION
# --------------------------------------------------

load_dotenv(
    dotenv_path=Path(__file__).resolve().parent / ".env",
    override=True
)

logger = logging.getLogger(__name__)


# --------------------------------------------------
# COMMON RESPONSE FORMAT
# --------------------------------------------------

@dataclass
class LLMResponse:
    content: str


# --------------------------------------------------
# GEMINI FALLBACK CLIENT
# --------------------------------------------------

class FallbackLLMClient:
    """Gemini REST API fallback client."""

    def __init__(self, api_key: str, model: str):
        self.api_key = api_key
        self.model = model

        self.url = (
            "https://generativelanguage.googleapis.com/"
            f"v1beta/models/{self.model}:generateContent"
        )

    def _convert_content_parts(self, content):
        """
        Convert LangChain text and image content blocks
        into Gemini API parts.
        """

        if isinstance(content, str):
            return [{"text": content}]

        if not isinstance(content, list):
            return [{"text": str(content)}]

        parts = []

        for item in content:

            if not isinstance(item, dict):
                parts.append({"text": str(item)})
                continue

            item_type = item.get("type")

            if item_type == "text":
                parts.append({
                    "text": item.get("text", "")
                })

            elif item_type == "image_url":

                image_data = item.get("image_url", {})
                image_url = (
                    image_data.get("url", "")
                    if isinstance(image_data, dict)
                    else image_data
                )

                if not image_url.startswith("data:"):
                    raise ValueError(
                        "Gemini fallback requires a base64 image data URL."
                    )

                try:
                    header, encoded_data = image_url.split(",", 1)

                    mime_type = (
                        header.split(";")[0]
                        .replace("data:", "")
                    )

                    if ";base64" not in header:
                        raise ValueError(
                            "Image data URL must use base64 encoding."
                        )

                    image_bytes = base64.b64decode(
                        encoded_data,
                        validate=True
                    )

                    parts.append({
                        "inline_data": {
                            "mime_type": mime_type,
                            "data": base64.b64encode(
                                image_bytes
                            ).decode("utf-8")
                        }
                    })

                except Exception as error:
                    raise ValueError(
                        "Unable to convert image for Gemini."
                    ) from error

            else:
                parts.append({
                    "text": str(item)
                })

        return parts

    def _convert_messages(self, messages):

        system_instruction = None
        contents = []

        if isinstance(messages, str):
            messages = [HumanMessage(content=messages)]

        for message in messages:

            content = getattr(
                message,
                "content",
                str(message)
            )

            if isinstance(message, SystemMessage):
                if isinstance(content, list):
                    system_instruction = "\n".join(
                        str(item.get("text", ""))
                        if isinstance(item, dict)
                        else str(item)
                        for item in content
                    )
                else:
                    system_instruction = str(content)

                continue

            if isinstance(message, AIMessage):
                role = "model"
            else:
                role = "user"

            contents.append({
                "role": role,
                "parts": self._convert_content_parts(content)
            })

        if not contents:
            raise ValueError("No messages supplied to Gemini.")

        payload = {
            "contents": contents,
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": 1500
            }
        }

        if system_instruction:
            payload["systemInstruction"] = {
                "parts": [{"text": system_instruction}]
            }

        return payload

    def _headers(self):

        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY is missing.")

        return {
            "x-goog-api-key": self.api_key,
            "Content-Type": "application/json"
        }

    def _extract_response(self, data):

        candidates = data.get("candidates", [])

        if not candidates:
            raise RuntimeError(
                f"Gemini returned no candidates: {data}"
            )

        parts = candidates[0].get(
            "content", {}
        ).get("parts", [])

        answer = "".join(
            part.get("text", "")
            for part in parts
        )

        if not answer:
            raise RuntimeError(
                "Gemini returned an empty response."
            )

        return LLMResponse(content=answer)

    def invoke(self, messages):

        payload = self._convert_messages(messages)

        response = httpx.post(
            self.url,
            headers=self._headers(),
            json=payload,
            timeout=60
        )

        response.raise_for_status()

        return self._extract_response(response.json())

    async def ainvoke(self, messages):

        payload = self._convert_messages(messages)

        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                self.url,
                headers=self._headers(),
                json=payload
            )

        response.raise_for_status()

        return self._extract_response(response.json())


# --------------------------------------------------
# AZURE + GEMINI FALLBACK WRAPPER
# --------------------------------------------------

class FallbackLLMWrapper:
    """Azure OpenAI primary, Gemini fallback."""

    def __init__(self, azure_client=None, gemini_client=None):
        self.azure_client = azure_client
        self.gemini_client = gemini_client

    def invoke(self, messages):

        if self.azure_client is not None:
            try:
                print(
                    ">>> TRYING AZURE OPENAI",
                    flush=True
                )

                result = self.azure_client.invoke(messages)

                print(
                    ">>> AZURE OPENAI SUCCESS",
                    flush=True
                )

                return result

            except Exception as error:
                print(
                    f">>> AZURE FAILED: {error}",
                    flush=True
                )

        if self.gemini_client is not None:
            print(
                ">>> GEMINI FALLBACK ACTIVATED",
                flush=True
            )

            result = self.gemini_client.invoke(messages)

            print(
                ">>> GEMINI RESPONSE SUCCESS",
                flush=True
            )

            return result

        raise RuntimeError(
            "Neither Azure nor Gemini is available."
        )

    async def ainvoke(self, messages):

        if self.azure_client is not None:
            try:
                print(
                    ">>> TRYING AZURE OPENAI",
                    flush=True
                )

                result = await self.azure_client.ainvoke(messages)

                print(
                    ">>> AZURE OPENAI SUCCESS",
                    flush=True
                )

                return result

            except Exception as error:
                print(
                    f">>> AZURE FAILED: {error}",
                    flush=True
                )

        if self.gemini_client is not None:
            print(
                ">>> GEMINI FALLBACK ACTIVATED",
                flush=True
            )

            result = await self.gemini_client.ainvoke(messages)

            print(
                ">>> GEMINI RESPONSE SUCCESS",
                flush=True
            )

            return result

        raise RuntimeError(
            "Neither Azure nor Gemini is available."
        )


# --------------------------------------------------
# AZURE OPENAI CLIENT
# --------------------------------------------------

def get_azure_openai_client():

    endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
    api_key = os.getenv("AZURE_OPENAI_API_KEY")
    deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME")

    version = os.getenv(
        "OPENAI_API_VERSION",
        "2025-01-01-preview"
    )

    if not all([endpoint, api_key, deployment]):
        raise ValueError(
            "Missing Azure OpenAI environment variables."
        )

    return AzureChatOpenAI(
        azure_deployment=deployment,
        azure_endpoint=endpoint,
        api_version=version,
        api_key=api_key,
        temperature=0.2,
        max_tokens=1500
    )


# --------------------------------------------------
# MAIN LLM CLIENT FACTORY
# --------------------------------------------------

@lru_cache(maxsize=1)
def get_llm_client_with_fallback():
    """
    Initialize Azure as primary and Gemini as fallback.

    The initialized wrapper is cached and reused
    across subsequent requests.
    """

    azure_client = None
    gemini_client = None

    try:
        azure_client = get_azure_openai_client()

        print(
            ">>> AZURE OPENAI CLIENT INITIALIZED",
            flush=True
        )

    except Exception as error:
        print(
            f">>> AZURE INITIALIZATION FAILED: {error}",
            flush=True
        )

    gemini_key = os.getenv("GEMINI_API_KEY")

    gemini_model = os.getenv(
        "GEMINI_MODEL",
        "gemini-3.8-flash"
    )

    if gemini_key:
        gemini_client = FallbackLLMClient(
            api_key=gemini_key,
            model=gemini_model
        )

        print(
            f">>> GEMINI CLIENT INITIALIZED: {gemini_model}",
            flush=True
        )

    else:
        print(
            ">>> WARNING: GEMINI_API_KEY IS MISSING",
            flush=True
        )

    if azure_client is None and gemini_client is None:
        raise RuntimeError(
            "Neither Azure nor Gemini is configured."
        )

    return FallbackLLMWrapper(
        azure_client=azure_client,
        gemini_client=gemini_client
    )
