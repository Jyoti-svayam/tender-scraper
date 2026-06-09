import json
import hashlib
import logging
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
from bs4 import BeautifulSoup

DATA_DIR = Path("tender_data")
DATA_DIR.mkdir(exist_ok=True)

LOG_FILE = DATA_DIR / "scraper.log"
SEEN_FILE = DATA_DIR / "seen_tenders.json"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler(LOG_FILE), logging.StreamHandler()],
)
log = logging.getLogger(__name__)


def load_seen_ids():
    if SEEN_FILE.exists():
        with open(SEEN_FILE) as f:
            return set(json.load(f))
    return set()


def save_seen_ids(ids):
    with open(SEEN_FILE, "w") as f:
        json.dump(list(ids), f, indent=2)


def tender_id(tender):
    raw = f"{tender.get('title','')}{tender.get('closing_date','')}"
    return hashlib.md5(raw.encode()).hexdigest()


def save_tenders(tenders, source):
    date_str = datetime.now().strftime("%Y-%m-%d")
    out_file = DATA_DIR / f"tenders_{source}_{date_str}.json"
    existing = []
    if out_file.exists():
        with open(out_file) as f:
            existing = json.load(f)
    existing.extend(tenders)
    with open(out_file, "w") as f:
        json.dump(existing, f, indent=2, ensure_ascii=False)
    log.info(f"Saved {len(tenders)} tenders to {out_file}")


def scrape_gem(page):
    tenders = []
    log.info("Opening gem.gov.in...")
    try:
        page.goto("https://gem.gov.in/bids", wait_until="networkidle", timeout=30000)
        page.wait_for_timeout(3000)
        html = page.content()
        soup = BeautifulSoup(html, "lxml")
        rows = soup.select("table tbody tr")
        log.info(f"[GeM] Found {len(rows)} rows")
        for row in rows:
            cols = row.find_all("td")
            if len(cols) >= 4:
                tender = {
                    "source": "gem.gov.in",
                    "bid_id": cols[0].get_text(strip=True),
                    "title": cols[1].get_text(strip=True),
                    "ministry": cols[2].get_text(strip=True),
                    "closing_date": cols[3].get_text(strip=True),
                    "scraped_at": datetime.now().isoformat(),
                }
                tenders.append(tender)
    except PlaywrightTimeout:
        log.warning("[GeM] Timeout")
    except Exception as e:
        log.error(f"[GeM] Error: {e}")
    return tenders


def scrape_eprocure(page):
    tenders = []
    log.info("Opening eprocure.gov.in...")
    try:
        page.goto("https://eprocure.gov.in/eprocure/app", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(3000)
        html = page.content()
        soup = BeautifulSoup(html, "lxml")
        table = soup.find("table", {"id": "table"}) or soup.find("table", class_="list_table")
        if not table:
            log.warning("[eProcure] Table not found")
            return tenders
        rows = table.find_all("tr")[1:]
        log.info(f"[eProcure] Found {len(rows)} rows")
        for row in rows:
            cols = row.find_all("td")
            if len(cols) >= 5:
                link_tag = cols[1].find("a")
                tender = {
                    "source": "eprocure.gov.in",
                    "ref_no": cols[0].get_text(strip=True),
                    "title": cols[1].get_text(strip=True),
                    "link": "https://eprocure.gov.in" + link_tag["href"] if link_tag else "",
                    "organisation": cols[2].get_text(strip=True),
                    "closing_date": cols[4].get_text(strip=True),
                    "scraped_at": datetime.now().isoformat(),
                }
                tenders.append(tender)
    except PlaywrightTimeout:
        log.warning("[eProcure] Timeout")
    except Exception as e:
        log.error(f"[eProcure] Error: {e}")
    return tenders


def run_scraper():
    log.info("=" * 50)
    log.info(f"Scraper started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    seen_ids = load_seen_ids()
    all_new = []
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-setuid-sandbox"],
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
        )
        page = context.new_page()
        for source_name, scraper_fn in [("gem", scrape_gem), ("eprocure", scrape_eprocure)]:
            log.info(f"--- Running {source_name} scraper ---")
            try:
                tenders = scraper_fn(page)
                new_tenders = []
                for t in tenders:
                    tid = tender_id(t)
                    if tid not in seen_ids:
                        t["tender_hash"] = tid
                        new_tenders.append(t)
                        seen_ids.add(tid)
                log.info(f"[{source_name}] {len(tenders)} total | {len(new_tenders)} NEW")
                if new_tenders:
                    save_tenders(new_tenders, source_name)
                    all_new.extend(new_tenders)
            except Exception as e:
                log.error(f"[{source_name}] crashed: {e}")
        browser.close()
    save_seen_ids(seen_ids)
    log.info(f"Done. Total new tenders: {len(all_new)}")
    log.info("=" * 50)
    return all_new


if __name__ == "__main__":
    new_tenders = run_scraper()
    if new_tenders:
        print(f"\n{len(new_tenders)} NEW tenders found:")
        for t in new_tenders[:5]:
            print(f"  [{t['source']}] {t.get('title','N/A')[:60]} | Closes: {t.get('closing_date','?')}")
    else:
        print("\nNo new tenders found this run.")