import time

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_ollama import OllamaEmbeddings
from langchain_chroma import Chroma

from config.settings import (
    EMBEDDING_MODEL,
    LLM_BASE_URL,
    CHUNK_SIZE,
    CHUNK_OVERLAP,
    CHROMA_COLLECTION,
    EMBEDDING_TIMEOUT
)

from src.tools.data_loader import (
    PROJECT_ROOT,
    DATA_DIR,
    get_objective_by_id
)


MATERIALS_DIR = DATA_DIR / "learning_materials"

CHROMA_DIR = PROJECT_ROOT / "chroma_db"


def load_learning_materials() -> list[Document]:
    """Load pedagogical Markdown documents."""

    documents = []

    for file_path in sorted(MATERIALS_DIR.glob("*.md")):

        objective_id = file_path.stem

        objective = get_objective_by_id(objective_id)

        content = file_path.read_text(encoding="utf-8")

        if not content.strip():
            raise ValueError(
                f"Empty learning material: {file_path.name}"
            )

        document = Document(
            page_content=content,
            metadata={
                "objective_id": objective.id,
                "chapter": objective.chapter,
                "title": objective.title,
                "source": file_path.name
            }
        )

        documents.append(document)

    if not documents:
        raise ValueError("No learning materials found.")

    return documents


def split_documents(
    documents: list[Document]
) -> list[Document]:
    """Split learning materials into smaller chunks."""

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n## ", "\n\n", "\n", " ", ""],
        add_start_index=True
    )

    chunks = splitter.split_documents(documents)

    for index, chunk in enumerate(chunks):

        chunk.metadata["chunk_id"] = (
            f"{chunk.metadata['objective_id']}_{index}"
        )

    return chunks


def get_embeddings() -> OllamaEmbeddings:
    """Initialize the local embedding model."""

    return OllamaEmbeddings(
        model=EMBEDDING_MODEL,
        base_url=LLM_BASE_URL,
        client_kwargs={
            "timeout": EMBEDDING_TIMEOUT
        }
    )


def build_vector_store() -> Chroma:
    """Build and persist the pedagogical vector database."""

    start = time.perf_counter()

    documents = load_learning_materials()

    print(f"Documents loaded: {len(documents)}")

    chunks = split_documents(documents)

    print(f"Chunks created: {len(chunks)}")

    embeddings = get_embeddings()

    vector_store = Chroma(
        collection_name=CHROMA_COLLECTION,
        embedding_function=embeddings,
        persist_directory=str(CHROMA_DIR)
    )

    # Rebuild the collection to avoid duplicated
    # or outdated documents
    vector_store.reset_collection()

    vector_store.add_documents(
        documents=chunks,
        ids=[
            chunk.metadata["chunk_id"]
            for chunk in chunks
        ]
    )

    elapsed = time.perf_counter() - start

    print(f"Vector database: {CHROMA_DIR}")
    print(f"Ingestion time: {elapsed:.2f} seconds")

    return vector_store


if __name__ == "__main__":

    build_vector_store()

    print("\nIngestion completed successfully!")