import sys
import os
import logging
from datetime import datetime
from pathlib import Path

# Script ke folder mein ja
script_dir = Path(__file__).parent.resolve()
os.chdir(script_dir)
sys.path.insert(0, str(script_dir))

from tender_scraper import run_scraper

LOG_FILE = script_dir / "tender_data" / "cron.log"
LOG_FILE.parent.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [CRON] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)


def main():
    log.info(f"--- Cron job started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ---")
    try:
        new_tenders = run_scraper()
        if new_tenders:
            log.info(f"{len(new_tenders)} new tenders found this run")
            for t in new_tenders[:5]:
                log.info(f"  [{t['source']}] {t.get('title','N/A')[:60]}")
        else:
            log.info("No new tenders this run")
    except Exception as e:
        log.error(f"Cron job failed: {e}", exc_info=True)
        sys.exit(1)
    log.info("--- Cron job complete ---\n")


if __name__ == "__main__":
    main()