
import os, sys, shutil, urllib.request, zipfile, pathlib

BASE = pathlib.Path(__file__).parent
MODELS_DIR = BASE / "models"
EN_DIR = MODELS_DIR / "vosk-en"
SW_DIR = MODELS_DIR / "vosk-sw"

EN_URLS = [
    "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip",
    "https://github.com/alphacephei/vosk-api/releases/download/v0.3.32/vosk-model-small-en-us-0.15.zip"
]
SW_URLS = [
    # community sw model: replace or provide direct URL if known
    "https://github.com/openspeechorg/vosk-model-sw/releases/download/v0.0/vosk-model-sw.zip"
]

def download_and_unzip(url, target_dir):
    print(f"Downloading {url} ...")
    target_dir = pathlib.Path(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    local_zip = target_dir / "tmp_model.zip"
    try:
        urllib.request.urlretrieve(url, local_zip)
    except Exception as e:
        print("Download failed:", e)
        return False
    try:
        with zipfile.ZipFile(local_zip, 'r') as zf:
            zf.extractall(target_dir)
        print("Extracted to", target_dir)
        local_zip.unlink()
        return True
    except Exception as e:
        print("Unzip failed:", e)
        return False

def try_urls(urls, target_dir):
    for u in urls:
        try:
            ok = download_and_unzip(u, target_dir)
            if ok:
                return True
        except Exception as e:
            print("Error with", u, e)
    return False

def main():
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    print("=== Fetching English model ===")
    if not EN_DIR.exists() or not any(EN_DIR.iterdir()):
        ok = try_urls(EN_URLS, EN_DIR)
        if not ok:
            print("English model download failed. Please provide a direct URL when prompted.")
            u = input("Enter direct URL for English model zip (or leave blank to skip): ").strip()
            if u:
                download_and_unzip(u, EN_DIR)
    else:
        print("English model already present.")

    print("\\n=== Fetching Swahili model ===")
    if not SW_DIR.exists() or not any(SW_DIR.iterdir()):
        ok = try_urls(SW_URLS, SW_DIR)
        if not ok:
            print("Swahili model download failed. Please provide a direct URL for a Swahili model zip.")
            u = input("Enter direct URL for Swahili model zip (or leave blank to skip): ").strip()
            if u:
                download_and_unzip(u, SW_DIR)
    else:
        print("Swahili model already present.")

    print("\\nDone. Check the 'models' directory.")

if __name__ == '__main__':
    main()
