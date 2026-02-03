#!/usr/bin/env python3
"""
DMR Contact Book Generator for Radtel RT-4D

Generates a CSV contact list for Ukrainian DMR users from radioid.net database.
Uses streaming processing to handle large CSV files efficiently.
"""

import argparse
import csv
import sys
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterator, Tuple


@dataclass(frozen=True)
class Config:
    """Application configuration."""
    USER_CSV_URL: str = "https://www.radioid.net/static/user.csv"
    MAX_CONTACTS: int = 2000
    MAX_ALIAS_LENGTH: int = 16
    TARGET_COUNTRY: str = "Ukraine"

    # Paths relative to project root
    @property
    def project_root(self) -> Path:
        return Path(__file__).parent.parent

    @property
    def static_dir(self) -> Path:
        return self.project_root / "data" / "static"

    @property
    def cache_dir(self) -> Path:
        return self.project_root / "data" / "cache"

    @property
    def output_dir(self) -> Path:
        return self.project_root / "data" / "output"

    @property
    def initial_csv(self) -> Path:
        return self.static_dir / "Initial.csv"

    @property
    def user_csv(self) -> Path:
        return self.cache_dir / "user.csv"


config = Config()


def format_contact_alias(first_name: str, callsign: str, city: str) -> str:
    """
    Format Contact Alias: "FIRST_NAME CALLSIGN CITY"
    Truncates to MAX_ALIAS_LENGTH (16) characters.

    Examples:
        ("Dmytro", "UZ5DX", "Uzhgorod") -> "Dmytro UZ5DX Uzh"
        ("Alex", "UT0UR", "Kiev") -> "Alex UT0UR Kiev"
    """
    parts = [p.strip() for p in (first_name, callsign, city) if p and p.strip()]
    alias = " ".join(parts)

    if len(alias) > config.MAX_ALIAS_LENGTH:
        alias = alias[:config.MAX_ALIAS_LENGTH]

    return alias


def ukraine_contacts_generator(user_csv_path: Path) -> Iterator[Tuple[str, str, str, str]]:
    """
    Generator that reads user.csv line by line, yielding only Ukrainian contacts.

    Memory efficient: O(1) - only current row in memory.

    Yields:
        Tuple of (radio_id, callsign, first_name, city)
    """
    with open(user_csv_path, 'r', encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)

        for row in reader:
            if row.get('COUNTRY', '').strip() != config.TARGET_COUNTRY:
                continue

            yield (
                row.get('RADIO_ID', '').strip(),
                row.get('CALLSIGN', '').strip(),
                row.get('FIRST_NAME', '').strip(),
                row.get('CITY', '').strip()
            )


def download_user_csv(force: bool = False) -> Path:
    """
    Download user.csv from radioid.net using streaming.

    Args:
        force: Force re-download even if file exists

    Returns:
        Path to downloaded file
    """
    output_path = config.user_csv
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if output_path.exists() and not force:
        print(f"Using cached: {output_path}")
        return output_path

    print(f"Downloading from {config.USER_CSV_URL}...")

    chunk_size = 8192

    with urllib.request.urlopen(config.USER_CSV_URL) as response:
        total_size = int(response.headers.get('Content-Length', 0))
        downloaded = 0

        with open(output_path, 'wb') as out_file:
            while chunk := response.read(chunk_size):
                out_file.write(chunk)
                downloaded += len(chunk)

                if total_size:
                    progress = (downloaded / total_size) * 100
                    print(f"\rProgress: {progress:.1f}%", end='', flush=True)

    size_mb = output_path.stat().st_size / 1024 / 1024
    print(f"\nDownloaded: {output_path} ({size_mb:.1f} MB)")
    return output_path


def generate_contact_book(download: bool = True) -> Path:
    """
    Generate DMR contact book for RT-4D.

    Args:
        download: Whether to download fresh user.csv

    Returns:
        Path to generated file
    """
    # Prepare directories
    config.output_dir.mkdir(parents=True, exist_ok=True)

    # Generate output filename with date
    date_str = datetime.now().strftime("%Y%m%d")
    output_path = config.output_dir / f"RT-4D_UkraineContacts_{date_str}.csv"

    # Download user.csv if needed
    if download:
        download_user_csv()

    if not config.user_csv.exists():
        raise FileNotFoundError(f"User CSV not found: {config.user_csv}")

    if not config.initial_csv.exists():
        raise FileNotFoundError(f"Initial CSV not found: {config.initial_csv}")

    print(f"Generating: {output_path}")

    counter = 0

    with open(output_path, 'w', encoding='utf-8', newline='') as out_file:
        writer = csv.writer(out_file)

        # Write header
        writer.writerow(['No.', 'Call Type', 'Contact Alias', 'Call ID'])

        # Copy Initial.csv (without header)
        with open(config.initial_csv, 'r', encoding='utf-8', newline='') as init_file:
            reader = csv.reader(init_file)
            next(reader)  # Skip header

            for row in reader:
                if row and row[0]:  # Skip empty rows
                    writer.writerow(row)
                    counter = int(row[0])

        print(f"Initial contacts: {counter}")

        # Add Ukrainian contacts from user.csv (streaming)
        ukraine_count = 0

        for radio_id, callsign, first_name, city in ukraine_contacts_generator(config.user_csv):
            if counter >= config.MAX_CONTACTS:
                break

            counter += 1
            ukraine_count += 1

            alias = format_contact_alias(first_name, callsign, city)
            writer.writerow([counter, 'Individual Call', alias, radio_id])

        print(f"Ukraine contacts added: {ukraine_count}")

        # Fill remaining rows with empty entries
        empty_count = 0
        while counter < config.MAX_CONTACTS:
            counter += 1
            empty_count += 1
            writer.writerow([counter, '', '', ''])

        if empty_count:
            print(f"Empty rows added: {empty_count}")

    print(f"Generated: {output_path}")
    print(f"Total rows: {counter}")

    return output_path


def main() -> int:
    """Entry point with CLI argument handling."""
    parser = argparse.ArgumentParser(
        description='Generate DMR contact book for Radtel RT-4D'
    )
    parser.add_argument(
        '--no-download',
        action='store_true',
        help='Use cached user.csv without downloading'
    )
    parser.add_argument(
        '--force-download',
        action='store_true',
        help='Force download even if cached file exists'
    )

    args = parser.parse_args()

    try:
        if args.force_download:
            download_user_csv(force=True)

        output = generate_contact_book(download=not args.no_download)
        print(f"\nSuccess! Output: {output}")
        return 0

    except FileNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    except urllib.error.URLError as e:
        print(f"Network error: {e}", file=sys.stderr)
        return 2
    except Exception as e:
        print(f"Unexpected error: {e}", file=sys.stderr)
        return 3


if __name__ == '__main__':
    sys.exit(main())
