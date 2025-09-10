import os
import sys
import json
import hashlib
import shutil
from pathlib import Path
from typing import Iterable, Optional, Tuple

try:
	import requests
except ModuleNotFoundError:
	print("✗ Missing dependency: requests. Run 'pip install -r requirements.txt' and try again.")
	sys.exit(1)
from urllib.parse import urlparse


FETCH_DIR = Path("Fetched_Images")
MANIFEST_PATH = FETCH_DIR / "manifest.json"
DEFAULT_TIMEOUT = (5, 20)  # (connect, read) seconds
MAX_BYTES = 20 * 1024 * 1024  # 20 MB safety cap
CHUNK_SIZE = 8192


def load_manifest() -> dict:
	if MANIFEST_PATH.exists():
		try:
			with MANIFEST_PATH.open("r", encoding="utf-8") as f:
				return json.load(f)
		except Exception:
			return {}
	return {}


def save_manifest(manifest: dict) -> None:
	MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
	with MANIFEST_PATH.open("w", encoding="utf-8") as f:
		json.dump(manifest, f, indent=2, sort_keys=True)


def sanitize_filename(name: str) -> str:
	invalid = '<>:"/\\|?*\n\r\t'
	clean = ''.join('_' if c in invalid else c for c in name).strip()
	return clean or "downloaded_image"


def guess_extension_from_content_type(content_type: Optional[str]) -> str:
	if not content_type:
		return ""
	content_type = content_type.split(";")[0].strip().lower()
	mapping = {
		"image/jpeg": ".jpg",
		"image/jpg": ".jpg",
		"image/pjpeg": ".jpg",
		"image/png": ".png",
		"image/gif": ".gif",
		"image/webp": ".webp",
		"image/bmp": ".bmp",
		"image/tiff": ".tiff",
		"image/x-icon": ".ico",
	}
	return mapping.get(content_type, "")


def extract_filename(url: str, response: requests.Response) -> str:
	# Prefer Content-Disposition filename if present
	cd = response.headers.get("Content-Disposition", "")
	filename: Optional[str] = None
	if "filename=" in cd:
		# naive parse for filename="..." or filename=...
		try:
			part = cd.split("filename=", 1)[1]
			if part.startswith('"'):
				filename = part.split('"', 2)[1]
			else:
				filename = part.split(";", 1)[0].strip()
		except Exception:
			filename = None

	if not filename:
		parsed = urlparse(url)
		filename = os.path.basename(parsed.path) or ""

	filename = sanitize_filename(filename)
	# Ensure an image extension exists if we know the content type
	if not os.path.splitext(filename)[1]:
		ext = guess_extension_from_content_type(response.headers.get("Content-Type"))
		if ext:
			filename += ext
	return filename or "downloaded_image"


def ensure_unique_path(base_dir: Path, filename: str) -> Path:
	base = base_dir / filename
	if not base.exists():
		return base
	stem, ext = os.path.splitext(filename)
	counter = 1
	while True:
		candidate = base_dir / f"{stem}_{counter}{ext}"
		if not candidate.exists():
			return candidate
		counter += 1


def is_valid_url(url: str) -> bool:
	try:
		parsed = urlparse(url)
		return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
	except Exception:
		return False


def iterate_urls_from_input(raw: str) -> Iterable[str]:
	for part in raw.replace("\n", ",").replace(" ", ",").split(","):
		u = part.strip()
		if u:
			yield u


def fetch_image(url: str, manifest: dict) -> Tuple[bool, str]:
	if not is_valid_url(url):
		return False, f"✗ Invalid URL: {url}"

	headers = {
		"User-Agent": "UbuntuImageFetcher/1.0 (+community)",
		"Accept": "image/*,application/octet-stream;q=0.9,*/*;q=0.8",
	}

	try:
		with requests.get(url, headers=headers, stream=True, timeout=DEFAULT_TIMEOUT) as resp:
			resp.raise_for_status()

			content_type = resp.headers.get("Content-Type", "").lower()
			if not content_type.startswith("image/"):
				return False, f"✗ Not an image (Content-Type: {content_type or 'unknown'})"

			# Size guard using Content-Length if available
			cl_header = resp.headers.get("Content-Length")
			if cl_header:
				try:
					total = int(cl_header)
					if total > MAX_BYTES:
						return False, f"✗ Image too large ({total} bytes > {MAX_BYTES})"
				except ValueError:
					pass

			FETCH_DIR.mkdir(parents=True, exist_ok=True)
			tmp_path = FETCH_DIR / ".tmp_download"
			sha256 = hashlib.sha256()
			downloaded = 0
			with tmp_path.open("wb") as f:
				for chunk in resp.iter_content(chunk_size=CHUNK_SIZE):
					if not chunk:
						continue
					downloaded += len(chunk)
					if downloaded > MAX_BYTES:
						f.close()
						tmp_path.unlink(missing_ok=True)
						return False, f"✗ Image exceeds size limit (> {MAX_BYTES} bytes)"
					sha256.update(chunk)
					f.write(chunk)

			content_hash = sha256.hexdigest()
			if content_hash in manifest:
				existing_name = manifest[content_hash]
				existing_path = FETCH_DIR / existing_name
				if existing_path.exists():
					tmp_path.unlink(missing_ok=True)
					return False, f"✓ Already downloaded (duplicate detected) as {existing_name}"
				# If manifest says it exists but file is missing, recreate it now
				preferred_name = sanitize_filename(existing_name) or extract_filename(url, resp)
				target_path = ensure_unique_path(FETCH_DIR, preferred_name)
				shutil.move(str(tmp_path), str(target_path))
				manifest[content_hash] = target_path.name
				save_manifest(manifest)
				return True, f"✓ Re-saved missing file as {target_path.name}\n✓ Image saved to {target_path}"

			filename = extract_filename(url, resp)
			target_path = ensure_unique_path(FETCH_DIR, filename)
			shutil.move(str(tmp_path), str(target_path))

			manifest[content_hash] = target_path.name
			save_manifest(manifest)
			return True, f"✓ Successfully fetched: {target_path.name}\n✓ Image saved to {target_path}"

	except requests.exceptions.RequestException as e:
		return False, f"✗ Connection error: {e}"
	except Exception as e:
		return False, f"✗ An error occurred: {e}"


def main() -> None:
	print("Welcome to the Ubuntu Image Fetcher")
	print("A tool for mindfully collecting images from the web\n")

	print("Enter one or more image URLs (comma or space separated):")
	raw = input().strip()
	urls = list(iterate_urls_from_input(raw))
	if not urls:
		print("✗ No URLs provided.")
		return

	manifest = load_manifest()
	for url in urls:
		ok, message = fetch_image(url, manifest)
		print(message)

	print("\nConnection strengthened. Community enriched.")


if __name__ == "__main__":
	main()


