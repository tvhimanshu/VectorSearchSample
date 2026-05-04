#!/usr/bin/env python3
"""
Runs demo semantic search queries against both the product catalog and knowledge base.

Reads slugs and API keys from ecommerce_setup.json and kb_setup.json (written by
scripts 01 and 02). Run those first, or pass overrides via CLI args.

Usage:
  python 03_semantic_search.py
  python 03_semantic_search.py --product-slug <slug> --product-key <key>
                               --kb-slug <slug>      --kb-key <key>
"""

import argparse
import json
from pathlib import Path
from typing import Optional

import requests
from rich.columns import Columns
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

console = Console()

ECOMMERCE_SETUP = Path(__file__).parent / "ecommerce_setup.json"
KB_SETUP        = Path(__file__).parent / "kb_setup.json"

BASE_URL = __import__("config").BASE_URL

PRODUCT_QUERIES = [
    "wireless headphones with good noise cancellation for travel",
    "comfortable running shoes with excellent cushioning",
    "book to learn backend system design and distributed databases",
    "fast charger that works with MacBook",
    "kitchen appliance for making espresso at home",
    "waterproof boots for hiking in wet conditions",
]

KB_QUERIES = [
    "how does retrieval augmented generation work",
    "differences between semantic search and keyword search",
    "background job processing with redis queues",
    "securing webhooks and API endpoints",
    "best practices for JWT refresh token rotation",
    "how to reduce LLM hallucinations in production",
]


# ─── Search ───────────────────────────────────────────────────────────────────

def search(slug: str, api_key: str, query: str, top_k: int = 4) -> dict:
    r = requests.post(
        f"{BASE_URL}/api/v1/search/{slug}",
        json={"query": query, "topK": top_k},
        headers={"X-API-Key": api_key},
        timeout=15,
    )
    r.raise_for_status()
    return r.json()["data"]


# ─── Display ──────────────────────────────────────────────────────────────────

def render_results(query: str, response: dict, id_field: str, title_field: str) -> Panel:
    results = response.get("results", [])
    latency = response.get("latencyMs", "—")

    table = Table(show_header=True, header_style="bold magenta", box=None, padding=(0, 1))
    table.add_column("#",      style="dim",    width=3)
    table.add_column("Score",  style="yellow", width=7)
    table.add_column("Result", style="white")

    if not results:
        table.add_row("—", "—", "[dim]No results returned (OpenAI key required for embeddings)[/dim]")
    else:
        for i, r in enumerate(results, 1):
            meta  = r.get("metadata", {})
            label = meta.get(title_field) or meta.get("title") or r.get(id_field, "—")
            score = f"{r.get('score', 0):.3f}"
            extra = _result_extra(meta)
            table.add_row(str(i), score, f"[bold]{label}[/bold]\n[dim]{extra}[/dim]")

    subtitle = f"[dim]{len(results)} result(s)  ·  {latency}ms[/dim]"
    return Panel(table, title=f"[cyan]{query}[/cyan]", subtitle=subtitle, border_style="blue")


def _result_extra(meta: dict) -> str:
    parts = []
    if meta.get("brand"):
        parts.append(meta["brand"])
    if meta.get("category"):
        parts.append(meta["category"])
    if meta.get("price"):
        parts.append(f"${meta['price']}")
    if meta.get("tags"):
        parts.append("  ".join(meta["tags"][:3]))
    return "  ·  ".join(parts) if parts else ""


# ─── Main ─────────────────────────────────────────────────────────────────────

def load_setup(path: Path, label: str) -> Optional[dict]:
    if path.exists():
        return json.loads(path.read_text())
    console.print(f"[yellow]Warning:[/yellow] {path.name} not found — skipping {label}. "
                  f"Run {'01_ingest_ecommerce.py' if 'ecommerce' in path.name else '02_ingest_knowledge_base.py'} first.")
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--product-slug", default=None)
    parser.add_argument("--product-key",  default=None)
    parser.add_argument("--kb-slug",      default=None)
    parser.add_argument("--kb-key",       default=None)
    args = parser.parse_args()

    console.print(Panel.fit(
        "[bold cyan]VectorSearchCore[/bold cyan]  ·  Semantic Search Demo",
        subtitle="[dim]03_semantic_search.py[/dim]",
    ))

    # ── E-Commerce search ────────────────────────────────────────────────────
    ecommerce = load_setup(ECOMMERCE_SETUP, "product search")
    prod_slug = args.product_slug or (ecommerce["search_url_slug"] if ecommerce else None)
    prod_key  = args.product_key  or (ecommerce["api_key"]         if ecommerce else None)

    if prod_slug and prod_key:
        console.rule("[bold]Product Catalog Queries")
        for query in PRODUCT_QUERIES:
            try:
                resp = search(prod_slug, prod_key, query)
                console.print(render_results(query, resp, "id", "title"))
            except requests.HTTPError as e:
                console.print(f"[red]Search failed for '{query}': {e.response.status_code}[/red]")

    # ── Knowledge Base search ────────────────────────────────────────────────
    kb = load_setup(KB_SETUP, "knowledge base search")
    kb_slug = args.kb_slug or (kb["search_url_slug"] if kb else None)
    kb_key  = args.kb_key  or (kb["api_key"]         if kb else None)

    if kb_slug and kb_key:
        console.rule("[bold]Knowledge Base Queries")
        for query in KB_QUERIES:
            try:
                resp = search(kb_slug, kb_key, query)
                console.print(render_results(query, resp, "id", "title"))
            except requests.HTTPError as e:
                console.print(f"[red]Search failed for '{query}': {e.response.status_code}[/red]")

    if not (prod_slug or kb_slug):
        console.print("[red]No setup files found. Run 01_ingest_ecommerce.py and/or 02_ingest_knowledge_base.py first.[/red]")


if __name__ == "__main__":
    main()
