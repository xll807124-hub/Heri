"""Local-only repeatable edge limit probe. Run against the loopback edge port."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, build_opener

OPENER = build_opener(ProxyHandler({}))


def request(url):
    try:
        with OPENER.open(url, timeout=5) as response:
            return response.status
    except HTTPError as error:
        return error.code
    except URLError:
        return "network_error"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8080")
    args = parser.parse_args()
    url = args.base.rstrip("/") + "/api/v1/health/live/"
    normal = []
    started = monotonic()
    for _ in range(20):
        normal.append(request(url))
        sleep(0.1)
    with ThreadPoolExecutor(max_workers=80) as pool:
        burst = list(pool.map(request, [url] * 80))
    print({"normal_10rps": dict(Counter(normal)), "burst_80": dict(Counter(burst)),
           "elapsed_seconds": round(monotonic() - started, 2)})
    if (Counter(normal) != {200: 20} or burst.count(429) == 0
            or burst.count(200) == 0 or set(burst) - {200, 429}):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
