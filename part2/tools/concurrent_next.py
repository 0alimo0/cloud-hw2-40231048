"""Drain a local queue filled by concurrent_join.py without --drain."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import threading
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--count", type=int, default=200)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be positive")

    url = f"{args.url.rstrip('/')}/next"
    start = threading.Event()

    def take() -> tuple[int, str]:
        start.wait()
        try:
            with urlopen(Request(url, data=b"", method="POST"), timeout=60) as response:
                return response.status, response.read().decode("utf-8")
        except HTTPError as error:
            return error.code, error.read().decode("utf-8")
        except (URLError, OSError) as error:
            return 0, str(error)

    with ThreadPoolExecutor(max_workers=min(args.count, 200)) as pool:
        futures = [pool.submit(take) for _ in range(args.count)]
        start.set()
        results = [future.result() for future in futures]

    actual = Counter(name for status, name in results if status == 200)
    expected = Counter(f"student-{i:03d}" for i in range(args.count))
    failures = [(status, body) for status, body in results if status != 200]
    final = take()
    passed = not failures and actual == expected and final == (404, "empty")
    print(json.dumps({
        "sent": args.count,
        "successful": actual.total(),
        "missing_names": list((expected - actual).elements()),
        "extra_names": list((actual - expected).elements()),
        "errors": failures,
        "final_next": {"status": final[0], "body": final[1]},
        "passed": passed,
    }, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
