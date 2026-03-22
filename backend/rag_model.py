from sentence_transformers import SentenceTransformer
import chromadb
from openai import OpenAI
import os
import re

_CHROMA_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "chroma_db")

class RAGModel:
    def __init__(self):
        self.embedder = SentenceTransformer('all-MiniLM-L6-v2')
        self.client = chromadb.PersistentClient(path=_CHROMA_DB_PATH)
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

    # Default system prompt used when the caller does not supply one
    DEFAULT_SYSTEM_PROMPT = (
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

    def query(self, question, system_prompt=None, n_results=5):
        """
        Answer *question* using RAG.

        Parameters
        ----------
        question : str
            The user's question.
        system_prompt : str | None
            Custom system prompt to prepend.  If None, DEFAULT_SYSTEM_PROMPT is used.
        n_results : int
            Number of context chunks to retrieve from ChromaDB (default 5).

        Returns
        -------
        str  — the LLM answer, or an error/warning string.

        Prompt structure sent to the LLM
        ---------------------------------
        [system]  <system_prompt>
        [user]    Context:
                  ============================================================
                  <retrieved chunks joined by blank lines>
                  ============================================================

                  Question: <question>

                  Answer (based ONLY on the context above):
        """
        # ── 1. Retrieve relevant chunks ───────────────────────────────────────
        query_emb = self.embedder.encode([question])[0]
        results = self.collection.query(
            query_embeddings=[query_emb.tolist()],
            n_results=n_results,
        )
        docs = results['documents'][0] if results['documents'] else []

        # ── Guard: no documents uploaded yet ─────────────────────────────────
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

        # ── 2. Build prompt ───────────────────────────────────────────────────
        effective_system_prompt = (
            system_prompt.strip() if system_prompt and system_prompt.strip()
            else self.DEFAULT_SYSTEM_PROMPT
        )

        context = '\n\n'.join(docs)

        user_prompt = (
            f"Context (from uploaded documents/videos):\n"
            f"{'='*60}\n"
            f"{context}\n"
            f"{'='*60}\n\n"
            f"Question: {question}\n\n"
            f"Answer (based ONLY on the context above):"
        )

        # ── 3. Call LLM ───────────────────────────────────────────────────────
        try:
            response = self.llm.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": effective_system_prompt},
                    {"role": "user",   "content": user_prompt},
                ],
                temperature=0.1,   # low temperature = more factual, less creative
            )
            return response.choices[0].message.content
        except Exception as e:
            return f"Error generating answer: {str(e)}"

    def generate_related_questions(self, question, context, n=5):
        """
        Generate *n* related questions based on the user's question and the
        retrieved context.  These come purely from the LLM (not the vector DB).

        Parameters
        ----------
        question : str   — the original user question
        context  : str   — the retrieved chunks joined as a single string
        n        : int   — number of related questions to generate (default 5)

        Returns
        -------
        list[str]  — list of related question strings
        """
        prompt = (
            f"You are a helpful assistant. Based on the following context and the "
            f"user's question, generate exactly {n} different but related questions "
            f"that a learner might also want to ask about this topic.\n\n"
            f"Context:\n{context}\n\n"
            f"Original question: {question}\n\n"
            f"Generate {n} related questions (one per line, numbered 1-{n}, "
            f"no extra explanation):"
        )
        try:
            response = self.llm.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": "You generate related questions based on context."},
                    {"role": "user",   "content": prompt},
                ],
                temperature=0.7,   # higher temperature = more diverse questions
            )
            raw = response.choices[0].message.content.strip()
            # Parse numbered list: "1. ...", "2. ...", etc.
            questions = []
            for line in raw.splitlines():
                line = line.strip()
                if not line:
                    continue
                # Remove leading number + dot/paren: "1. ", "1) ", "1 - "
                cleaned = re.sub(r"^\d+[\.\)\-]\s*", "", line).strip()
                if cleaned:
                    questions.append(cleaned)
            return questions[:n]
        except Exception as e:
            return [f"Error generating related questions: {e}"]

    def query_with_related(self, question, system_prompt=None, n_results=5, n_related=5):
        """
        Full RAG query that returns both:
          - answer   : str   — RAG answer from vector DB context
          - context  : list  — the retrieved chunks used
          - related  : list  — n_related similar questions from LLM

        Returns a dict:
        {
            "answer":            str,
            "context_chunks":    list[str],
            "related_questions": list[str],
        }
        """
        # ── 1. Retrieve relevant chunks ───────────────────────────────────────
        query_emb = self.embedder.encode([question])[0]
        results = self.collection.query(
            query_embeddings=[query_emb.tolist()],
            n_results=n_results,
        )
        docs = results['documents'][0] if results['documents'] else []

        # ── Guard: no documents ───────────────────────────────────────────────
        if not docs:
            return {
                "answer": (
                    "⚠️ No documents found in the knowledge base. "
                    "Please upload a document, video, or URL first before asking questions."
                ),
                "context_chunks": [],
                "related_questions": [],
            }

        # ── Guard: relevance check ────────────────────────────────────────────
        distances = results.get('distances', [[]])[0]
        if distances and min(distances) > 1.5:
            return {
                "answer": (
                    "⚠️ I couldn't find relevant information in the uploaded content "
                    "to answer your question. Please make sure the correct document or "
                    "video has been uploaded."
                ),
                "context_chunks": docs,
                "related_questions": [],
            }

        # ── 2. Build RAG answer ───────────────────────────────────────────────
        effective_system_prompt = (
            system_prompt.strip() if system_prompt and system_prompt.strip()
            else self.DEFAULT_SYSTEM_PROMPT
        )
        context = '\n\n'.join(docs)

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
                    {"role": "system", "content": effective_system_prompt},
                    {"role": "user",   "content": user_prompt},
                ],
                temperature=0.1,
            )
            answer = response.choices[0].message.content
        except Exception as e:
            answer = f"Error generating answer: {e}"

        # ── 3. Generate related questions from LLM ────────────────────────────
        related = self.generate_related_questions(question, context, n=n_related)

        return {
            "answer":            answer,
            "context_chunks":    docs,
            "related_questions": related,
        }
