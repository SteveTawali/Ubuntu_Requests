# Ubuntu_Requests

Ubuntu-Inspired Image Fetcher — "I am because we are"

## Features
- Accept one or many image URLs (comma/space separated)
- Create `Fetched_Images` directory if missing
- Validate HTTP status and content type (`image/*` only)
- Stream download with size cap (20MB) and timeouts
- Derive filename from URL or Content-Disposition; ensure extension
- Prevent duplicates via SHA-256 hash + `manifest.json`
- Graceful error handling

## Setup
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Usage
```bash
python ubuntu_image_fetcher.py
```
Enter one or more image URLs, e.g.:
```text
https://example.com/ubuntu.jpg, https://example.com/logo.png
```

Images save under `Fetched_Images/`, with `manifest.json` used for deduplication.

## Notes
- Max size 20MB; adjust `MAX_BYTES` in code if needed
- Timeouts are `(5s connect, 20s read)`; adjust `DEFAULT_TIMEOUT`

## Push to GitHub
```bash
git init
git add .
git commit -m "Ubuntu image fetcher"
git branch -M main
git remote add origin https://github.com/<your-username>/Ubuntu_Requests.git
git push -u origin main
```
