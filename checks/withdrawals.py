"""The same withdrawal rules apply to the verifier and published health check."""

def blocked(key: str, item: dict, denied: set[str]) -> bool:
    # Every link to an archive delivers all its members.
    return bool(denied.intersection([key, item["sha256"], item["url"], item["notice"],
                                     *item.get("members", {}).values()]))
