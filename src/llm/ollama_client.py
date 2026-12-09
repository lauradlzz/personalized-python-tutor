# src/llm/ollama_client.py

from langchain_ollama import ChatOllama
from functools import lru_cache
from pydantic import BaseModel

from config.settings import (
    LLM_MODEL,
    LLM_BASE_URL,
    LLM_TEMPERATURE,
    LLM_MAX_TOKENS,
    LLM_KEEP_ALIVE,
    LLM_REASONING,
    LLM_TIMEOUT
)


@lru_cache(maxsize=1)
def get_llm() -> ChatOllama:
    """
    Initialize and return a reusable local LLM client.
    """

    return ChatOllama(
        model=LLM_MODEL,
        base_url=LLM_BASE_URL,
        temperature=LLM_TEMPERATURE,
        num_predict=LLM_MAX_TOKENS,
        keep_alive=LLM_KEEP_ALIVE,
        reasoning=LLM_REASONING,
        client_kwargs={"timeout": LLM_TIMEOUT}
    )


def generate_response(prompt: str) -> str:
    """
    Generate a text response from the local LLM.
    """

    llm = get_llm()
    response = llm.invoke(prompt)

    return response.content

def generate_structured_response(
    prompt: str,
    schema: type[BaseModel]
) -> BaseModel:
    """Generate a response following a Pydantic schema."""

    llm = get_llm()

    structured_llm = llm.with_structured_output(
        schema,
        method="json_schema"
    )

    response = structured_llm.invoke(prompt)

    if not isinstance(response, schema):
        raise ValueError(
            "The LLM returned an invalid structured response."
        )

    return response