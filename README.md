# VectorSearchCore — Python Samples

End-to-end Python demos for the VectorSearchCore API, showing how to ingest data,
run semantic searches, and pull analytics — all via authenticated REST calls.

## What's included

| Script | What it does |
|--------|-------------|
| `01_ingest_ecommerce.py` | Creates a project, datapoints, search URL, and ingests 20 products |
| `02_ingest_knowledge_base.py` | Same pipeline for 15 AI/ML technical articles |
| `03_semantic_search.py` | Runs 12 demo semantic queries across both datasets |
| `04_analytics_report.py` | Renders a full analytics + billing report in the terminal |

## Dataset samples

**`data/ecommerce_products.json`** — 20 products across 4 categories:
- Electronics (Sony, Apple, Logitech, Samsung, Anker)
- Footwear (Nike, Adidas, Timberland, Vans, New Balance)
- Books (O'Reilly, Addison-Wesley, Packt)
- Kitchen (KitchenAid, Ninja, Instant Pot, Vitamix, Breville)

**`data/tech_knowledge_base.json`** — 15 technical articles covering:
- AI fundamentals (embeddings, RAG, fine-tuning, prompt engineering)
- Search technology (semantic vs keyword, vector databases)
- Backend engineering (BullMQ, Redis, JWT, Prisma, Webhooks)

## Setup

```bash
cd python-samples
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env with your server URL and credentials
```

## Run in order

```bash
# 1. Ingest product catalog (creates project, datapoint, search URL, API key)
python 01_ingest_ecommerce.py

# 2. Ingest knowledge base
python 02_ingest_knowledge_base.py

# 3. Run semantic search queries against both datasets
python 03_semantic_search.py

# 4. Pull analytics + billing report
python 04_analytics_report.py --days 7
```

## Notes

- Scripts 01 and 02 save their output (project IDs, slugs, API keys) to
  `ecommerce_setup.json` and `kb_setup.json`. Script 03 reads these automatically.
- Semantic search results require **OPENAI_API_KEY** and **PINECONE_API_KEY** set on the server
  for the embedding pipeline to run. Without them, records are stored but not vectorised.
- HMAC signatures are computed over the raw JSON body using `sha256=<hex>` format,
  matching the server's `X-VectraSearch-Signature` validation.
- The server must be running: `npm run dev` from the project root (port 4000).
