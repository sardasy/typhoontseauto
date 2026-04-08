# rag/retriever.py — ChromaDB-based RAG retriever for HTAF
#
# Queries ChromaDB collections for test patterns relevant to a given topology.
# Gracefully returns empty results if ChromaDB is not initialized.

import chromadb
from typing import List, Dict, Any, Optional
from rag.knowledge_base import (
    COLLECTION_TYPHOON_API,
    COLLECTION_IEEE_1547,
    COLLECTION_PYTEST,
    ALL_COLLECTIONS,
    get_typhoon_api_documents,
    get_ieee_1547_documents,
    get_pytest_documents,
)

# ── ChromaDB client (persistent storage) ─────────────────────────────────────

_client: Optional[chromadb.ClientAPI] = None


def _get_client() -> chromadb.ClientAPI:
    global _client
    if _client is None:
        import os
        db_path = os.path.join(os.path.dirname(__file__), "..", "chroma_db")
        os.makedirs(db_path, exist_ok=True)
        _client = chromadb.PersistentClient(path=db_path)
    return _client


# ── Initialization ───────────────────────────────────────────────────────────

def init_knowledge_base() -> Dict[str, int]:
    """
    Create collections and index all documents.
    Returns dict of collection_name -> document_count.
    """
    client = _get_client()
    results = {}

    data_map = {
        COLLECTION_TYPHOON_API: get_typhoon_api_documents(),
        COLLECTION_IEEE_1547: get_ieee_1547_documents(),
        COLLECTION_PYTEST: get_pytest_documents(),
    }

    for coll_name, data in data_map.items():
        # Delete existing to re-index cleanly
        try:
            client.delete_collection(coll_name)
        except Exception:
            pass

        collection = client.create_collection(
            name=coll_name,
            metadata={"hnsw:space": "cosine"},
        )
        collection.add(
            ids=data["ids"],
            documents=data["documents"],
            metadatas=data["metadatas"],
        )
        results[coll_name] = collection.count()

    return results


def get_status() -> Dict[str, Any]:
    """Return status of all RAG collections."""
    client = _get_client()
    status = {"initialized": False, "collections": {}}

    existing = [c.name for c in client.list_collections()]
    if not existing:
        return status

    status["initialized"] = any(c in existing for c in ALL_COLLECTIONS)
    for coll_name in ALL_COLLECTIONS:
        if coll_name in existing:
            coll = client.get_collection(coll_name)
            status["collections"][coll_name] = coll.count()
        else:
            status["collections"][coll_name] = 0

    return status


# ── Query ────────────────────────────────────────────────────────────────────

def query_patterns(
    topology: str,
    category: str = "ieee_test",
    n_results: int = 5,
) -> List[Dict[str, Any]]:
    """
    Query ChromaDB for patterns matching topology and category.

    Args:
        topology: model topology (buck, boost, dab, 3ph_inverter, etc.)
        category: "api_pattern", "ieee_test", or "pytest_pattern"
        n_results: max results to return

    Returns:
        List of {id, content, metadata, distance} dicts.
        Empty list if collection not initialized.
    """
    # Map category to collection
    coll_map = {
        "api_pattern": COLLECTION_TYPHOON_API,
        "ieee_test": COLLECTION_IEEE_1547,
        "pytest_pattern": COLLECTION_PYTEST,
    }
    coll_name = coll_map.get(category, COLLECTION_IEEE_1547)

    try:
        client = _get_client()
        existing = [c.name for c in client.list_collections()]
        if coll_name not in existing:
            return []

        collection = client.get_collection(coll_name)

        # Query with topology context
        query_text = f"{topology} test pattern"
        result = collection.query(
            query_texts=[query_text],
            n_results=min(n_results, collection.count()),
            where={"$or": [
                {"topology": topology},
                {"topology": "all"},
            ]} if collection.count() > 0 else None,
        )

        patterns = []
        if result["ids"] and result["ids"][0]:
            for i, doc_id in enumerate(result["ids"][0]):
                patterns.append({
                    "id": doc_id,
                    "content": result["documents"][0][i],
                    "metadata": result["metadatas"][0][i] if result["metadatas"] else {},
                    "distance": result["distances"][0][i] if result["distances"] else 0,
                })
        return patterns

    except Exception:
        return []


def get_ieee_tests_for_topology(topology: str) -> List[Dict[str, Any]]:
    """Get IEEE 1547 test patterns relevant to a specific topology."""
    return query_patterns(topology, "ieee_test", n_results=5)


def get_api_patterns() -> List[Dict[str, Any]]:
    """Get all Typhoon HIL API usage patterns."""
    return query_patterns("all", "api_pattern", n_results=10)


def get_pytest_best_practices() -> List[Dict[str, Any]]:
    """Get pytest best practices for HIL testing."""
    return query_patterns("all", "pytest_pattern", n_results=5)
