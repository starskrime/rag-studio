"""S5 (live, needs OPENAI_API_KEY): one ChatOpenAI structured-output call with an image block, on the Figure 2 crop from S4.

    docker compose -f compose.yaml -f backend/spikes/compose.spikes.yaml exec worker \
        sh -c 'cd /repo/backend/spikes && python s05_structured_vision.py'
"""

import base64
import os
import sys

import tiktoken
from common import ROOT, write_result
from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI
from openai import BadRequestError
from pydantic import BaseModel

CROP = ROOT / "docs" / "spike-assets" / "fig2-attention.png"
MODEL = os.environ.get("OPENAI_CHAT_MODEL")

if not os.environ.get("OPENAI_API_KEY") or not MODEL or not CROP.exists():
    sys.exit(
        "needs OPENAI_API_KEY, OPENAI_CHAT_MODEL and the S4 crop (run s04_coords.py first)"
    )


class FigureSummary(BaseModel):
    title: str
    panel_count: int
    text_in_image: (
        str | None
    )  # optional field: strict mode must express it as a nullable required one


message = HumanMessage(
    content=[
        {
            "type": "text",
            "text": "Describe this figure from a research paper. Set text_in_image to null if it has no legible text.",
        },
        {
            "type": "image_url",
            "image_url": {
                "url": "data:image/png;base64,"
                + base64.b64encode(CROP.read_bytes()).decode(),
                "detail": "high",
            },
        },
    ]
)


def call(**chat_kwargs) -> dict:
    llm = ChatOpenAI(model=MODEL, timeout=60, max_retries=1, **chat_kwargs)
    structured = llm.with_structured_output(
        FigureSummary, method="json_schema", include_raw=True, strict=True
    )
    return structured.invoke([message])


result = call()
raw = result["raw"]
out = {
    "model": MODEL,
    "parsed": result["parsed"].model_dump() if result["parsed"] else None,
    "parsing_error": result["parsing_error"] and str(result["parsing_error"]),
    "refusal": raw.additional_kwargs.get("refusal"),
    "usage_metadata": dict(raw.usage_metadata),
    "response_model": raw.response_metadata.get("model_name"),
}

# A rejected temperature is the finding, so the error text is recorded instead of raised.
try:
    call(temperature=0)
    out["temperature_0"] = "accepted"
except BadRequestError as exc:
    out["temperature_0"] = f"{type(exc).__name__}: {exc}"

try:
    out["tiktoken_encoding"] = tiktoken.encoding_for_model(MODEL).name
except KeyError:
    out["tiktoken_encoding"] = (
        f"KeyError for {MODEL}; fallback {tiktoken.get_encoding('o200k_base').name}"
    )

write_result("s05", out)
