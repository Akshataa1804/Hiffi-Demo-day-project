import re

SENTENCE_END = re.compile(r"[.?!][\"')\]]*$")
LEAD_IN, TAIL = 0.12, 0.35
WEAK_OPENERS = {"and", "but", "so", "because", "cause", "or", "then"}


def sentence_ends(words, pause, edge):
    ends = []
    for i, (start, end, text) in enumerate(words):
        gap = words[i + 1][0] - end if i + 1 < len(words) else None
        if gap is None and end > edge - 0.3:
            continue
        punctuated = bool(SENTENCE_END.search(text))
        if punctuated or (gap is not None and gap >= pause):
            ends.append((i, punctuated))
    return ends


def pick_start(words, ends, target, before, at_video_start):
    candidates = [i + 1 for i, _ in ends if i + 1 < len(words)]
    if at_video_start:
        candidates.append(0)
    in_window = [j for j in candidates if target - before <= words[j][0] <= target + 3]
    if not in_window:
        return min(range(len(words)), key=lambda j: abs(words[j][0] - target)), False
    def cost(j):
        distance = (target - words[j][0]) if words[j][0] <= target else 1.5 * (words[j][0] - target)
        return distance + (2.0 if re.sub(r"\W", "", words[j][2].lower()) in WEAK_OPENERS else 0)
    return min(in_window, key=cost), True


DANGLING = {"and", "but", "so", "or", "because", "cause", "like", "said", "says", "the", "a", "to", "of",
            "that", "is", "was", "i", "he", "she", "they", "we", "you", "if", "when", "then", "with", "for"}


def end_cost(words, item, target):
    idx, punctuated = item
    end = words[idx][1]
    gap = (words[idx + 1][0] - end) if idx + 1 < len(words) else 1.0
    pause_penalty = 4.0 if gap < 0.25 else 0.0
    return (end - target if end >= target else 1.5 * (target - end)) + (0 if punctuated else 1.5) + pause_penalty


def pick_end(words, ends, first, target, before, after, min_length, max_length):
    clip_start = words[first][0]
    fits = [(i, punctuated) for i, punctuated in ends
            if i >= first and min_length <= words[i][1] - clip_start <= max_length]
    for low, high in ((target - before * 2, target + after), (clip_start + min_length, clip_start + max_length)):
        in_window = [item for item in fits if low <= words[item[0]][1] <= high]
        if in_window:
            return min(in_window, key=lambda item: end_cost(words, item, target))[0], True
    pauses = [i for i in range(first, len(words) - 1)
              if min_length <= words[i][1] - clip_start <= max_length
              and re.sub(r"\W", "", words[i][2].lower()) not in DANGLING]
    if pauses:
        return max(pauses, key=lambda i: words[i + 1][0] - words[i][1]), False
    long_enough = [i for i in range(first, len(words)) if words[i][1] - clip_start >= min_length]
    if long_enough:
        return min(long_enough, key=lambda i: abs(words[i][1] - target)), False
    return min(range(first, len(words)), key=lambda i: abs(words[i][1] - target)), False


def clean_cut(words, start, end, edge, settings, at_video_start):
    ends = sentence_ends(words, settings["sentence_pause"], edge)
    first, start_ok = pick_start(words, ends, start, settings["boundary_before"], at_video_start)
    last, end_ok = pick_end(words, ends, first, end, settings["boundary_before"], settings["boundary_after"],
                            settings["min_seconds"], settings["max_seconds"])
    previous_end = words[first - 1][1] if first > 0 else 0.0
    next_start = words[last + 1][0] if last + 1 < len(words) else edge
    cut_start = max(previous_end + 0.05, words[first][0] - LEAD_IN, 0.0)
    cut_end = min(words[last][1] + TAIL, max(words[last][1] + 0.02, next_start - 0.08), edge)
    if cut_end - cut_start < max(15.0, settings["min_seconds"] * 0.7):
        cut_start = max(0.0, min(start, edge - max(25.0, settings["min_seconds"])))
        cut_end = min(edge, max(end, cut_start + settings["min_seconds"]))
    return {
        "start": cut_start, "end": cut_end, "clean_start": start_ok, "clean_end": end_ok,
        "first_words": " ".join(w for _, _, w in words[first:first + 6]),
        "last_words": " ".join(w for _, _, w in words[max(first, last - 5):last + 1]),
    }
