import os
import requests
import pandas as pd
from jinja2 import Environment, FileSystemLoader
from datetime import datetime
from dotenv import load_dotenv
import json

# Load environment variables from .env file
load_dotenv()

# Configuration from environment variables
PRODUCTHUNT_TOKEN = os.getenv("PRODUCTHUNT_TOKEN")
KEYWORDS = os.getenv("KEYWORDS", "").split(",")
UPVOTE_THRESHOLD = int(os.getenv("UPVOTE_THRESHOLD", 10))
RESULTS_PER_KEYWORD = int(os.getenv("RESULTS_PER_KEYWORD", 20))
OUTPUT_DIR = os.getenv("OUTPUT_DIR", "docs")
POSTED_AFTER = os.getenv("POSTED_AFTER", None)  # Format: YYYY-MM-DD

# Ensure output directory exists
os.makedirs(OUTPUT_DIR, exist_ok=True)

# GraphQL query for Product Hunt API (fetch posts ordered by votes)
QUERY = """
query($first: Int!, $after: String, $postedAfter: DateTime) {
  posts(first: $first, after: $after, order: VOTES, postedAfter: $postedAfter) {
    pageInfo {
      hasNextPage
      endCursor
    }
    edges {
      node {
        name
        tagline
        votesCount
        url
        thumbnail {
          url
        }
        description
        commentsCount
        createdAt
        reviewsRating
        topics {
          edges {
            node {
              name
            }
          }
        }
        makers {
          name
        }
      }
    }
  }
}
"""

def fetch_producthunt_data(first, after=None, posted_after=None):
    """Fetch data from Product Hunt API."""
    url = "https://api.producthunt.com/v2/api/graphql"
    headers = {
        "Authorization": f"Bearer {PRODUCTHUNT_TOKEN}",
        "Content-Type": "application/json"
    }
    variables = {
        "first": first,
        "after": after,
        "postedAfter": posted_after
    }
    payload = {
        "query": QUERY,
        "variables": variables
    }
    
    try:
        response = requests.post(url, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()
        print(f"API response: {json.dumps(data, indent=2)}")  # Debug print
        return data
    except requests.RequestException as e:
        print(f"Error fetching data: {e}")
        return None

def parse_producthunt_data(data, keywords):
    """Parse the API response and filter by keywords and upvote threshold."""
    if not data or "data" not in data or "posts" not in data["data"]:
        print("No valid data in response")
        return [], False, None
    
    edges = data["data"]["posts"]["edges"]
    page_info = data["data"]["posts"]["pageInfo"]
    results = []
    
    for edge in edges:
        node = edge["node"]
        # Check if any keyword appears in name, tagline, description, or topics
        text = f"{node['name']} {node['tagline']} {node['description'] or ''}".lower()
        topics_list = [e["node"]["name"].lower() for e in node["topics"]["edges"]]
        if any(keyword.lower() in text or keyword.lower() in topics_list for keyword in keywords) and node["votesCount"] >= UPVOTE_THRESHOLD:
            results.append({
                "name": node["name"],
                "tagline": node["tagline"],
                "votesCount": node["votesCount"],
                "url": node["url"],
                "thumbnail": node["thumbnail"]["url"] if node["thumbnail"] else "",
                "commentsCount": node["commentsCount"],
                "createdAt": node["createdAt"],
                "reviewsRating": node.get("reviewsRating", 0.0),
                "topics": ", ".join([e["node"]["name"] for e in node["topics"]["edges"]]),
                "makers": ", ".join([m["name"] for m in node["makers"]]) if node["makers"] else ""
            })
    
    return results, page_info["hasNextPage"], page_info["endCursor"]

def save_to_csv(data, timestamp):
    """Save data to CSV file."""
    if not data:
        return
    df = pd.DataFrame(data)
    output_file = os.path.join(OUTPUT_DIR, f"ph_results_{timestamp}.csv")
    df.to_csv(output_file, index=False, encoding='utf-8')
    print(f"Saved CSV: {output_file}")

def save_to_json(data, timestamp):
    """Save data to JSON file."""
    if not data:
        return
    output_file = os.path.join(OUTPUT_DIR, f"ph_results_{timestamp}.json")
    with open(output_file, "w", encoding='utf-8') as f:
        json.dump(data, f, indent=2)
    print(f"Saved JSON: {output_file}")

def save_to_html(data, timestamp):
    """Save data to HTML file using Jinja2 template."""
    if not data:
        return
    env = Environment(loader=FileSystemLoader("."))
    template = env.get_template("template.html")
    output_file = os.path.join(OUTPUT_DIR, "index.html")
    with open(output_file, "w", encoding='utf-8') as f:
        f.write(template.render(products=data, timestamp=timestamp))
    print(f"Saved HTML: {output_file}")

def main():
    """Main function to fetch, process, and save Product Hunt data."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    all_results = {}
    posted_after = POSTED_AFTER + "T00:00:00Z" if POSTED_AFTER else None  # Convert to ISO if set
    
    print("Fetching data for posts...")
    current_results = []
    after = None
    has_next = True
    page_size = min(50, RESULTS_PER_KEYWORD * len(KEYWORDS))  # Fetch enough for all keywords
    
    while has_next and len(current_results) < (RESULTS_PER_KEYWORD * len(KEYWORDS)):
        data = fetch_producthunt_data(page_size, after, posted_after)
        if data:
            results, has_next, after = parse_producthunt_data(data, KEYWORDS)
            current_results.extend(results)
        else:
            break
    
    # Deduplicate by URL
    for result in current_results:
        all_results[result["url"]] = result
    
    all_results_list = list(all_results.values())
    
    if all_results_list:
        # Sort by votes descending
        df = pd.DataFrame(all_results_list).sort_values(by="votesCount", ascending=False)
        all_results_list = df.to_dict(orient="records")
        
        # Print basic stats for research
        print(f"Number of unique results: {len(df)}")
        print(f"Average votes: {df['votesCount'].mean():.2f}")
        print(f"Highest votes: {df['votesCount'].max()} ({df.loc[df['votesCount'].idxmax()]['name']})")
        
        save_to_csv(all_results_list, timestamp)
        save_to_json(all_results_list, timestamp)
        save_to_html(all_results_list, timestamp)
    else:
        print("No results found above the upvote threshold or matching keywords.")

if __name__ == "__main__":
    main()