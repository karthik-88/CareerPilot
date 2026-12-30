
import os

from google import genai
from google.genai import types
from app.llm.prompts import CAREERPILOT_SYSTEM_INSTRUCTION

client = None
DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_TIMEOUT_MS = 20_000


def get_model_name():
    model = os.environ.get("CAREERPILOT_GEMINI_MODEL", DEFAULT_MODEL).strip()
    if not model:
        raise RuntimeError("CAREERPILOT_GEMINI_MODEL must not be empty.")
    return model


def _get_client():
    global client

    if client is None:
        try:
            timeout_ms = int(os.environ.get(
                "CAREERPILOT_GEMINI_TIMEOUT_MS",
                str(DEFAULT_TIMEOUT_MS),
            ))
        except ValueError as error:
            raise RuntimeError(
                "CAREERPILOT_GEMINI_TIMEOUT_MS must be an integer."
            ) from error

        if timeout_ms < 1:
            raise RuntimeError(
                "CAREERPILOT_GEMINI_TIMEOUT_MS must be positive."
            )

        client = genai.Client(
            http_options=types.HttpOptions(timeout=timeout_ms)
        )

    return client


def generate_response(prompt):

    response = _get_client().models.generate_content(
        model=get_model_name(),
        contents=prompt,
        config=types.GenerateContentConfig(
        system_instruction=CAREERPILOT_SYSTEM_INSTRUCTION,
        )       
    )

    return response.text


def stream_response(prompt):

    response_stream = _get_client().models.generate_content_stream(
        model=get_model_name(),
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=CAREERPILOT_SYSTEM_INSTRUCTION
        )
    )

    for chunk in response_stream:
        if chunk.text:
            yield chunk.text

