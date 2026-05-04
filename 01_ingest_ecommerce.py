#!/usr/bin/env python3
"""
Full ingest pipeline for the e-commerce product catalog.

Steps:
  1. Authenticate (register on first run)
  2. Create a project
  3. Create a datapoint with product schema
  4. Create a public search URL
  5. Generate a search API key
  6. HMAC-sign and ingest all 20 products
  7. Save setup to ecommerce_setup.json for downstream scripts
"""

import hashlib
import hmac
import json
import time
from pathlib import Path

import requests
from rich.console import Console
from rich.panel import Panel
from rich.progress import track
from rich.table import Table

from config import BASE_URL, EMAIL, PASSWORD

console = Console()
DATA_FILE   = Path(__file__).parent / "data" / "ecommerce_products.json"
OUTPUT_FILE = Path(__file__).parent / "ecommerce_setup.json"


# ─── Utilities ────────────────────────────────────────────────────────────────

def hmac_sign(secret: str, body: dict) -> str:
    payload = json.dumps(body, separators=(",", ":"), ensure_ascii=False)
    digest  = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"sha256={digest}"


class APIClient:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})

    def authenticate(self) -> None:
        r = self.session.post(f"{BASE_URL}/api/auth/login",
                              json={"email": EMAIL, "password": PASSWORD})
        if r.status_code == 401:
            self.session.post(
                f"{BASE_URL}/api/auth/register",
                json={"name": "Demo User", "email": EMAIL, "password": PASSWORD, "plan": "FREE"},
            ).raise_for_status()
            r = self.session.post(f"{BASE_URL}/api/auth/login",
                                  json={"email": EMAIL, "password": PASSWORD})
        r.raise_for_status()
        token = r.json()["data"]["accessToken"]
        self.session.headers["Authorization"] = f"Bearer {token}"

    def post(self, path: str, payload: dict) -> dict:
        r = self.session.post(f"{BASE_URL}{path}", json=payload)
        r.raise_for_status()
        return r.json()["data"]

    def get(self, path: str) -> dict:
        r = self.session.get(f"{BASE_URL}{path}")
        r.raise_for_status()
        return r.json()["data"]


# ─── Pipeline Steps ───────────────────────────────────────────────────────────

def create_project(client: APIClient) -> dict:
    return client.post("/api/projects", {
        "name": "E-Commerce Product Catalog",
        "description": "Semantic search across Electronics, Footwear, Books, and Kitchen products.",
        "embeddingModel": "text-embedding-3-small",
    })["project"]


def create_datapoint(client: APIClient, project_id: str) -> dict:
    return client.post(f"/api/projects/{project_id}/datapoints", {
        "name": "products",
        "type": "PRODUCT_CATALOG",
        "sourceType": "WEBHOOK",
        "schema": [
            {"name": "title",       "type": "string", "inVector": True},
            {"name": "description", "type": "string", "inVector": True},
            {"name": "brand",       "type": "string", "inVector": False},
            {"name": "category",    "type": "string", "inVector": False},
            {"name": "price",       "type": "number", "inVector": False},
            {"name": "tags",        "type": "array",  "inVector": False},
        ],
    })["datapoint"]


def create_search_url(client: APIClient, project_id: str, datapoint_id: str) -> dict:
    return client.post(f"/api/projects/{project_id}/search-urls", {
        "name": "Product Search",
        "datapointIds": [datapoint_id],
        "topK": 5,
        "minScore": 0.3,
    })["searchUrl"]


def create_api_key(client: APIClient) -> str:
    data = client.post("/api/settings/api-keys", {
        "label": "Demo — Products",
        "keyType": "SEARCH",
        "permissions": ["search:read"],
    })
    return data["rawKey"]


def ingest_products(datapoint_id: str, webhook_secret: str, products: list) -> int:
    success = 0
    for product in track(products, description="[cyan]Ingesting products"):
        body = {"event": "record.created", "data": product}
        sig  = hmac_sign(webhook_secret, body)
        try:
            r = requests.post(
                f"{BASE_URL}/api/ingest/{datapoint_id}",
                json=body,
                headers={"X-VectraSearch-Signature": sig},
                timeout=10,
            )
            r.raise_for_status()
            success += 1
        except requests.HTTPError as e:
            console.print(f"[red]  Failed {product['id']}: {e.response.status_code}[/red]")
        time.sleep(0.05)
    return success


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    console.print(Panel.fit(
        "[bold cyan]VectorSearchCore[/bold cyan]  ·  E-Commerce Ingest Pipeline",
        subtitle="[dim]01_ingest_ecommerce.py[/dim]",
    ))

    products = json.loads(DATA_FILE.read_text())
    console.print(f"[dim]Loaded {len(products)} products from {DATA_FILE.name}[/dim]\n")

    client = APIClient()

    with console.status("Authenticating..."):
        client.authenticate()
    console.print("[green]✓[/green] Authenticated")

    with console.status("Creating project..."):
        project = create_project(client)
    console.print(f"[green]✓[/green] Project    [dim]{project['id']}[/dim]")

    with console.status("Creating datapoint..."):
        dp = create_datapoint(client, project["id"])
    console.print(f"[green]✓[/green] Datapoint  [dim]{dp['id']}[/dim]")

    dp_full        = client.get(f"/api/projects/{project['id']}/datapoints/{dp['id']}")["datapoint"]
    webhook_secret = dp_full["webhookSecret"]

    with console.status("Creating search URL..."):
        search_url = create_search_url(client, project["id"], dp["id"])
    console.print(f"[green]✓[/green] Search URL [bold]{search_url['slug']}[/bold]\n")

    with console.status("Generating API key..."):
        api_key = create_api_key(client)

    ingested = ingest_products(dp["id"], webhook_secret, products)

    setup = {
        "project_id":      project["id"],
        "datapoint_id":    dp["id"],
        "search_url_slug": search_url["slug"],
        "api_key":         api_key,
        "total_ingested":  ingested,
    }
    OUTPUT_FILE.write_text(json.dumps(setup, indent=2))

    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column(style="dim", no_wrap=True)
    table.add_column(style="white bold")
    table.add_row("Project ID",       project["id"])
    table.add_row("Datapoint ID",     dp["id"])
    table.add_row("Search slug",      search_url["slug"])
    table.add_row("API key",          api_key)
    table.add_row("Records ingested", f"{ingested} / {len(products)}")

    console.print(Panel(table, title="[green]Pipeline complete", border_style="green"))
    console.print(f"[dim]Saved to {OUTPUT_FILE.name}  ·  next: python 03_semantic_search.py[/dim]")


if __name__ == "__main__":
    main()
