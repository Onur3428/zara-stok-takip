import argparse
import sys

from checker import run_checker, run_once

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Stok takip botu")
    parser.add_argument("--once", action="store_true", help="bir kez kontrol et ve çık")
    parser.add_argument("--report", action="store_true", help="--once ile: sonucu her durumda Telegram'a yaz")
    parser.add_argument("--state", default="state.json", help="--once ile: bildirilenlerin tutulduğu dosya")
    args = parser.parse_args()
    try:
        if args.once:
            run_once(args.state, report=args.report)
        else:
            run_checker()
    except KeyboardInterrupt:
        print("Durduruldu.")
    except (OSError, ValueError) as exc:
        sys.exit(f"Hata: {exc}")
