"""
wifi_signal_logger.py

Porting dari macro VBA (Excel) ke Python untuk memantau signal level
beberapa SSID WiFi tertentu menggunakan perintah `netsh wlan show
networks mode=bssid`, lalu menyimpan hasilnya ke file CSV.

Catatan penting:
- Script ini HANYA berjalan di Windows, karena bergantung pada perintah
  `netsh wlan`. Tidak akan berfungsi di Linux/macOS.
- Jalankan dari terminal biasa (tidak perlu admin), CMD/PowerShell/VS Code
  terminal semuanya bisa.

Cara pakai cepat:
    python wifi_signal_logger.py

Bisa dikustomisasi lewat argumen command line, contoh:
    python wifi_signal_logger.py --ssid "TIP" "UMJAkses" "Arumsari 2" \
        --duration 172800 --interval 0.5 --output SignalLevels.csv
"""

import argparse
import csv
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path


def get_netsh_output() -> str:
    """Menjalankan `netsh wlan show networks mode=bssid` dan mengembalikan
    output sebagai teks. Encoding disesuaikan dengan code page default
    Windows (biasanya cp437/cp850/cp932 tergantung region), dengan fallback
    ke utf-8 kalau gagal."""
    result = subprocess.run(
        ["netsh", "wlan", "show", "networks", "mode=bssid"],
        capture_output=True,
    )
    raw = result.stdout

    # Coba beberapa encoding umum di Windows sebelum menyerah ke 'replace'
    for enc in ("cp932", "cp437", "utf-8"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def parse_signal_levels(output: str, target_ssids: list[str]) -> dict[str, str]:
    """Parsing output netsh untuk mengambil signal level (%) dari SSID-SSID
    yang ditentukan di target_ssids. Mengembalikan dict {ssid: 'xx%'} atau
    '#N/A' kalau SSID tidak ketemu / tidak ada sinyal."""

    signals = {ssid: "#N/A" for ssid in target_ssids}
    current_ssid = None

    for line in output.splitlines():
        stripped = line.strip()

        if stripped.startswith("SSID"):
            # Format baris: "SSID 1 : NamaSSID"
            match = re.match(r"SSID\s+\d+\s*:\s*(.*)", stripped)
            if match:
                current_ssid = match.group(1).strip()
            continue

        if "%" in stripped and current_ssid in target_ssids:
            # Ambil angka sebelum tanda %, contoh "Signal : 80%"
            match = re.search(r"(\d+)\s*%", stripped)
            if match and signals[current_ssid] == "#N/A":
                signals[current_ssid] = f"{match.group(1)}%"

    return signals


def main():
    parser = argparse.ArgumentParser(description="WiFi signal level logger (porting dari VBA)")
    parser.add_argument(
        "--ssid",
        nargs="+",
        default=["TIP", "UMJAkses", "Arumsari 2"],
        help="Daftar SSID yang ingin dipantau (pisahkan dengan spasi, gunakan kutip jika ada spasi)",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=60,
        help="Total durasi monitoring dalam detik (default: 172800 = 2 hari, sama seperti VBA asli)",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=0.5,
        help="Jeda antar pengukuran dalam detik (default: 0.5, sama seperti Sleep 500 di VBA)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="SignalLevels.csv",
        help="Path file CSV output (default: SignalLevels.csv di folder saat ini)",
    )
    args = parser.parse_args()

    if sys.platform != "win32":
        print("PERINGATAN: script ini bergantung pada 'netsh wlan', hanya berjalan di Windows.")

    csv_path = Path(args.output)
    header = ["Timestamp"] + args.ssid

    # Tulis header (mode write, timpa file lama seperti versi VBA)
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)

    print(f"Mulai monitoring SSID: {args.ssid}")
    print(f"Durasi: {args.duration} detik | Interval: {args.interval} detik")
    print(f"Output: {csv_path.resolve()}")
    print("Tekan Ctrl+C untuk berhenti lebih awal.\n")

    start_time = time.monotonic()

    try:
        while (time.monotonic() - start_time) <= args.duration:
            output = get_netsh_output()
            signals = parse_signal_levels(output, args.ssid)

            row = [datetime.now().strftime("%Y-%m-%d %H:%M:%S")] + [
                signals[ssid] for ssid in args.ssid
            ]

            with csv_path.open("a", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(row)

            print(row)

            time.sleep(args.interval)

    except KeyboardInterrupt:
        print("\nMonitoring dihentikan oleh pengguna.")

    print("Selesai.")


if __name__ == "__main__":
    main()