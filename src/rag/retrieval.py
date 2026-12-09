from functools import lru_cache

from langchain_core.documents import Document
from langchain_chroma import Chroma

from config.settings import (
    RAG_TOP_K,
    CHROMA_COLLECTION
)

from src.rag.ingestion import (
    CHROMA_DIR,
    get_embeddings
)

from src.models.learner import LearnerProfile

from src.tools.data_loader import get_objective_by_id


@lru_cache(maxsize=1)
def get_vector_store() -> Chroma:
    """Connect to the existing vector database."""

    if not CHROMA_DIR.exists():
        raise FileNotFoundError(
            "Vector database not found. Run ingestion first."
        )

    return Chroma(
        collection_name=CHROMA_COLLECTION,
        embedding_function=get_embeddings(),
        persist_directory=str(CHROMA_DIR)
    )


def retrieve_documents(
    query: str,
    objective_id: str | None = None,
    k: int = RAG_TOP_K
) -> list[Document]:
    """Retrieve relevant pedagogical documents."""

    if not query.strip():
        raise ValueError("The retrieval query cannot be empty.")

    if k < 1:
        raise ValueError("k must be greater than zero.")

    vector_store = get_vector_store()

    metadata_filter = None

    if objective_id is not None:

        get_objective_by_id(objective_id)

        metadata_filter = {
            "objective_id": objective_id
        }

    documents = vector_store.similarity_search(
        query=query,
        k=k,
        filter=metadata_filter
    )

    return documents


def build_learning_query(
    profile: LearnerProfile,
    objective_id: str
) -> str:
    """Build a retrieval query adapted to the learner."""

    objective = get_objective_by_id(objective_id)

    record = profile.mastery.get(objective_id)

    query_parts = [
        objective.title,
        objective.description,
        f"Learner level: {profile.level}",
        f"Difficulty: {profile.current_difficulty}"
    ]

    if record and record.misconceptions:

        for mistake_id, count in sorted(
            record.misconceptions.items(),
            key=lambda item: item[1],
            reverse=True
        ):

            description = objective.common_mistakes.get(
                mistake_id,
                mistake_id
            )

            query_parts.append(
                f"Misconception: {description}"
            )

    return "\n".join(query_parts)


def retrieve_learning_context(
    profile: LearnerProfile,
    objective_id: str
) -> list[Document]:
    """Retrieve context personalized to the learner."""

    query = build_learning_query(
        profile,
        objective_id
    )

    return retrieve_documents(
        query=query,
        objective_id=objective_id
    )


def format_context(
    documents: list[Document]
) -> str:
    """Format retrieved documents for the LLM."""

    context_parts = []

    for document in documents:

        source = document.metadata.get(
            "source", "Unknown"
        )

        chunk_id = document.metadata.get(
            "chunk_id", "Unknown"
        )

        context_parts.append(
            f"Source: {source}\n"
            f"Chunk: {chunk_id}\n"
            f"{document.page_content}"
        )

    return "\n\n---\n\n".join(context_parts)