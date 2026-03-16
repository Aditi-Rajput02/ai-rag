from sentence_transformers import SentenceTransformer
import chromadb
from openai import OpenAI
import os

# Use absolute path so ChromaDB location is consistent regardless of
# the working directory from which app.py is launched (local vs Docker).
_CHROMA_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "chroma_db")

class RAGModel:
    def __init__(self):
        self.embedder = SentenceTransformer('all-MiniLM-L6-v2')
        self.client = chromadb.PersistentClient(path=_CHROMA_DB_PATH)
        # IMPORTANT: collection name must match agentic_pipeline.py ("documents")
        self.collection = self.client.get_or_create_collection("documents")
        self.llm = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))

    def add_document(self, text, doc_id):
        chunks = self.chunk_text(text)
        if not chunks:
            return
        embeddings = self.embedder.encode(chunks)
        ids = [f"{doc_id}_{i}" for i in range(len(chunks))]
        self.collection.add(
            embeddings=embeddings.tolist(),
            documents=chunks,
            ids=ids
        )

    def chunk_text(self, text, chunk_size=500):
        words = text.split()
        chunks = []
        for i in range(0, len(words), chunk_size):
            chunk = ' '.join(words[i:i+chunk_size])
            chunks.append(chunk)
        return chunks

    def query(self, question):
        query_emb = self.embedder.encode([question])[0]
        results = self.collection.query(
            query_embeddings=[query_emb.tolist()],
            n_results=5
        )
        docs = results['documents'][0] if results['documents'] else []

        # ── Guard: no documents uploaded yet ──────────────────────────────────
        if not docs:
            return (
                "⚠️ No documents found in the knowledge base. "
                "Please upload a document, video, or URL first before asking questions."
            )

        # ── Guard: check relevance scores (distances) ─────────────────────────
        # ChromaDB returns L2 distances — lower = more similar.
        # If the best match is too far away, the content is likely irrelevant.
        distances = results.get('distances', [[]])[0]
        if distances and min(distances) > 1.5:
            return (
                "⚠️ I couldn't find relevant information in the uploaded content "
                "to answer your question. Please make sure the correct document or "
                "video has been uploaded."
            )

        context = '\n\n'.join(docs)

        # ── Strict RAG prompt — ONLY answer from context ───────────────────────
        system_prompt = (
            "You are a helpful assistant that answers questions STRICTLY based on "
            "the provided context. This context comes from documents, PDFs, or video "
            "transcripts that the user has uploaded.\n\n"
            "IMPORTANT RULES:\n"
            "1. ONLY use information from the provided context to answer.\n"
            "2. Do NOT use your general knowledge or training data.\n"
            "3. If the answer is not found in the context, say exactly: "
            "'I could not find the answer in the uploaded content.'\n"
            "4. Quote or reference specific parts of the context when possible.\n"
            "5. If the context is a video transcript, mention that the answer "
            "comes from the video."
        )

        user_prompt = (
            f"Context (from uploaded documents/videos):\n"
            f"{'='*60}\n"
            f"{context}\n"
            f"{'='*60}\n\n"
            f"Question: {question}\n\n"
            f"Answer (based ONLY on the context above):"
        )

        try:
            response = self.llm.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user",   "content": user_prompt},
                ],
                temperature=0.1,   # low temperature = more factual, less creative
            )
            return response.choices[0].message.content
        except Exception as e:
            return f"Error generating answer: {str(e)}"
