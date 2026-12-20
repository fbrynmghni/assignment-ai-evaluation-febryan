import os
from dotenv import load_dotenv
from ollama import Client

load_dotenv()
client = Client(host=os.getenv("OLLAMA_HOST", "http://localhost:11434"))
llm_model = os.getenv("LLM_MODEL", "gpt-oss:20b")
embedding_model = os.getenv("EMBEDDING_MODEL", "nomic-embed-text:latest")

# 1. Embedding: text to vector
emb = client.embed(model=embedding_model, input="search_query: reset password VPN")
vec = emb.embeddings[0]
print(f"[OK] embedding {embedding_model}: dimensi = {len(vec)}, contoh={vec[:3]}")


# 2. Generate: chat to teks
resp = client.chat(
    model=llm_model,
    messages=[{
        "role": "user",
        "content": "Balas satu kata: halo"
    }],
    think="low",
)
print(f"[OK] chat {llm_model}: {resp.message.content!r}")