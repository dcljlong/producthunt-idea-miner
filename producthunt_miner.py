import os
import requests
import pandas as pd
from jinja2 import Environment, FileSystemLoader
from datetime import datetime
from dotenv import load_dotenv
from pathlib import Path

env_path = Path(__file__).parent / ".env"
load_dotenv(env_path, override=True)
print("Loaded .env contents:", os.getenv("PRODUCTHUNT_TOKEN"))
TOKEN = os.getenv("PRODUCTHUNT_TOKEN")
if not TOKEN:
    print("ERROR: PRODUCTHUNT_TOKEN not set in .env. See README or docs.")
    exit(1)

KEYWORDS = os.getenv("KEYWORDS", "saas,artificial-intelligence,productivity").split(",")
UPVOTE_THRESHOLD = int(os.getenv("UPVOTE_THRESHOLD", 50))
RESULTS_PER_KEYWORD = int(os.getenv("RESULTS_PER_KEYWORD", 20))
OUTPUT_DIR = os.getenv("OUTPUT_DIR", "docs")

def query_producthunt(keyword, count):
    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "Content-Type": "application/json"
    }
    query = """
    query($first: Int!) {
      posts(first: $first) {
        edges {
          node {
            id
            name
            tagline
            votesCount
            url
            thumbnail {
              url
            }
            topics(first: 10) {
              edges {
                node {
                  name
                }
              }
            }
            createdAt
          }
        }
      }
    }
    """
    payload = {
        "query": query,
        "variables": {"first": count}
    }
    resp = requests.post("https://api.producthunt.com/v2/api/graphql", headers=headers, json=payload)
    print(f"DEBUG: API response for all posts: status={resp.status_code}, response={resp.text}")
    if resp.status_code != 200 or "errors" in resp.json():
        return []
    results = []
    edges = resp.json().get("data", {}).get("posts", {}).get("edges", [])
    print(f"DEBUG: Found {len(edges)} posts before filtering by keyword and threshold (threshold={UPVOTE_THRESHOLD})")
    for edge in edges:
        node = edge["node"]
        topics = [t["node"]["name"] for t in node["topics"]["edges"]]
        if keyword.lower() in [t.lower() for t in topics] and node["votesCount"] >= UPVOTE_THRESHOLD:
            results.append({
                "id": node["id"],
                "name": node["name"],
                "tagline": node["tagline"],
                "votes": node["votesCount"],
                "thumbnail": node["thumbnail"]["url"] if node["thumbnail"] else "",
                "redirect_url": node["url"],
                "topics": topics,
                "created_at": node["createdAt"]
            })
    print(f"DEBUG: Found {len(results)} posts for {keyword} after filtering")
    return results

def save_results(all_results):
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    df = pd.DataFrame(all_results)
    if df.empty:
        print("No high-upvote items found with current settings.")
    csv_path = os.path.join(OUTPUT_DIR, f"ph_results_{timestamp}.csv")
    json_path = os.path.join(OUTPUT_DIR, f"ph_results_{timestamp}.json")
    html_path = os.path.join(OUTPUT_DIR, f"index.html")
    df.to_csv(csv_path, index=False)
    df.to_json(json_path, orient="records", indent=2)
    env = Environment(loader=FileSystemLoader("templates"))
    template = env.get_template("report_template.html")
    html_content = template.render(rows=df.to_dict("records"), generated_at=timestamp)
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html_content)
    print(f"[+] saved: {csv_path}, {json_path}, {html_path}")

def main():
    all_results = []
    for keyword in KEYWORDS:
        print(f"[+] searching: {keyword}")
        results = query_producthunt(keyword.strip(), RESULTS_PER_KEYWORD)
        all_results.extend(results)
    save_results(all_results)

if __name__ == "__main__":
    main()