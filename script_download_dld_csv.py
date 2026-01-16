import os
import time
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse

BASE = "https://www.dubaipulse.gov.ae"

# Known DLD services
SERVICE_PAGES = {
    "land":         "/organisation/dld/service/dld-land",
    "licenses":     "/organisation/dld/service/dld-licenses",
    "records":      "/organisation/dld/service/dld-records",
    "registration": "/organisation/dld/service/dld-registration",
    "transactions": "/organisation/dld/service/dld-transactions",
    "valuations":   "/organisation/dld/service/dld-valuations",
}

session = requests.Session()
session.headers["User-Agent"] = "Mozilla/5.0 (DLD-CSV-Scraper/1.0)"

def get_soup(url: str) -> BeautifulSoup:
    print(f"GET {url}")
    r = session.get(url, timeout=25)
    r.raise_for_status()
    return BeautifulSoup(r.text, "html.parser")

def sanitize(s: str) -> str:
    return "".join(c for c in s if c.isalnum() or c in ("-", "_")).strip("_") or "dataset"

def is_http_url(href: str) -> bool:
    href = href.strip()
    parsed = urlparse(href)
    # no scheme => relative HTTP URL
    if not parsed.scheme:
        return True
    return parsed.scheme in ("http", "https")

def find_dataset_links(service_url: str):
    """
    On each service page (e.g. dld-land) there are dataset entries such as
    /data/dld-land/dld_map_requests-open plus share mailto links; only
    the former are kept. [attached_file:1]
    """
    soup = get_soup(service_url)
    links = set()
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()

        # skip mailto:, javascript:, etc.
        if not is_http_url(href):
            continue

        full = urljoin(BASE, href)

        # keep only dataset pages of this organisation
        if "/data/dld-" in full and "-open" in full:
            links.add(full)

    return sorted(links)

def find_csv_links(dataset_url: str):
    """
    On a dataset page, CSV datafiles have links ending with .csv. [web:54]
    """
    soup = get_soup(dataset_url)
    csv_links = set()
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()

        if not is_http_url(href):
            continue

        if href.lower().endswith(".csv"):
            full = urljoin(BASE, href)
            csv_links.add(full)

    return sorted(csv_links)

def download(url: str, folder: str):
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        print(f"Skipping non-http URL: {url}")
        return

    os.makedirs(folder, exist_ok=True)
    filename = os.path.basename(parsed.path) or "data.csv"
    path = os.path.join(folder, filename)

    print(f"Downloading {url} -> {path}")
    r = session.get(url, stream=True, timeout=60)
    r.raise_for_status()

    with open(path, "wb") as f:
        for chunk in r.iter_content(chunk_size=8192):
            if chunk:
                f.write(chunk)

def main():
    base_out = "dld_csv_downloads"
    os.makedirs(base_out, exist_ok=True)

    for service_name, rel_path in SERVICE_PAGES.items():
        service_url = urljoin(BASE, rel_path)
        print(f"\nService: {service_name} -> {service_url}")

        try:
            dataset_links = find_dataset_links(service_url)
        except Exception as e:
            print(f"  Error reading service page {service_url}: {e}")
            continue

        print(f"  {len(dataset_links)} dataset pages found")

        for ds_url in dataset_links:
            ds_slug = ds_url.rstrip("/").split("/")[-1]
            ds_folder = os.path.join(base_out,
                                     sanitize(service_name),
                                     sanitize(ds_slug))
            print(f"  Dataset: {ds_slug}")

            try:
                csv_links = find_csv_links(ds_url)
            except Exception as e:
                print(f"    Error reading dataset page {ds_url}: {e}")
                continue

            print(f"    {len(csv_links)} CSV files found")

            for csv_url in csv_links:
                try:
                    download(csv_url, ds_folder)
                    time.sleep(1)  # be polite
                except Exception as e:
                    print(f"    Error downloading {csv_url}: {e}")

if __name__ == "__main__":
    main()
