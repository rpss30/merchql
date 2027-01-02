"""Download the Amazon Products Dataset 2026 (US) and unpack its two CSV files.

Source: https://www.kaggle.com/datasets/flybyapis/amazon-products-dataset-2026-us
Licence: CC BY 4.0 (FlyByAPIs, 2026)
Study: https://flybyapis.com/research/are-black-friday-deals-real/
"""

import urllib.request
import zipfile
from pathlib import Path

URL = "https://www.kaggle.com/api/v1/datasets/download/flybyapis/amazon-products-dataset-2026-us"
RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "amazon_us"
ZIP_PATH = RAW_DIR / "dataset.zip"
CSV_NAMES = ["amazon_products_us_2026.csv", "price_history_us_2026.csv"]


def main() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if ZIP_PATH.exists():
        print(f"using existing {ZIP_PATH.name}")
    else:
        print(f"downloading {URL}")
        urllib.request.urlretrieve(URL, ZIP_PATH)
    with zipfile.ZipFile(ZIP_PATH) as zf:
        for name in CSV_NAMES:
            zf.extract(name, RAW_DIR)
            print(f"wrote {name}")


if __name__ == "__main__":
    main()
