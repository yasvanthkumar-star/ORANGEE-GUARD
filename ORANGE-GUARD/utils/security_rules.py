import re
from dataclasses import dataclass
from typing import Optional, Sequence, Tuple


URL_PATTERN = re.compile(
    r"https?://\S+|www\.\S+|discord\.gg/\S+|discord(?:app)?\.com/invite/\S+",
    re.IGNORECASE,
)
WINDOW_SECONDS = 10.0


@dataclass(frozen=True)
class SpamThresholds:
    duplicate_messages: int
    mention_limit: int
    links_per_message: int
    link_messages: int


MessageSample = Tuple[float, str, int]


def detect_spam(
    content: str,
    mention_count: int,
    now: float,
    recent: Sequence[MessageSample],
    thresholds: SpamThresholds,
) -> Optional[str]:
    normalized = " ".join(content.casefold().split())
    if mention_count >= thresholds.mention_limit:
        return "mention spam"

    urls = len(URL_PATTERN.findall(content))
    if urls >= thresholds.links_per_message:
        return "link spam"

    active = [sample for sample in recent if now - sample[0] <= WINDOW_SECONDS]
    if (
        normalized
        and sum(sample[1] == normalized for sample in active) + 1
        >= thresholds.duplicate_messages
    ):
        return "duplicate messages"
    if urls and sum(sample[2] > 0 for sample in active) + 1 >= thresholds.link_messages:
        return "link spam"
    return None


def add_message_sample(recent: list[MessageSample], content: str, now: float) -> None:
    normalized = " ".join(content.casefold().split())
    urls = len(URL_PATTERN.findall(content))
    recent[:] = [sample for sample in recent if now - sample[0] <= WINDOW_SECONDS]
    recent.append((now, normalized, urls))
