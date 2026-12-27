"""Summarize transition and output events without retaining device identifiers."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

PID = re.compile(r"^\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d+\s+(\d+)\s+\d+ ")
RECORD = re.compile(r"tNs=(\d+) ([a-z-]+)(.*)")
AUDIO_CHANGES = {"sink-pause", "sink-stop", "sink-release"}


def read_events(logs):
    events = {}
    for log in logs:
        for line in log.read_text(encoding="utf-8-sig").splitlines():
            match = RECORD.search(line)
            if match is not None:
                time, name, payload = match.groups()
                fields = dict(part.split("=", 1) for part in payload.split() if "=" in part)
                pid = PID.match(line)
                fields["_process"] = pid.group(1) if pid else "0"
                events[(int(time), fields["_process"], name, tuple(sorted(fields.items())))] = (name, fields)
    return [(key[0], *events[key]) for key in sorted(events)]


def summarize(events):
    counts = Counter(name for _, name, _ in events)
    routes = Counter(data["routeType"] for _, name, data in events if name == "sink-write")
    transitions = []
    last_tracks = {}
    for index, (start, name, data) in enumerate(events):
        process = data.get("_process")
        if name == "sink-write":
            last_tracks[process] = data["object"]
        if name != "prepare" or data.get("seamless") != "true":
            continue
        outgoing = last_tracks.get(process)
        window = []
        for event in events[index:]:
            if event[0] > start + 30 * 10**9:
                break
            if event[2].get("_process") == process:
                window.append(event)
        start_new = next((event for event in window if event[1] == "sink-play"
                          and event[2]["object"] != outgoing), None)
        start_old_exit = next((event[0] for event in window if event[1] in AUDIO_CHANGES
                               and event[2]["object"] == outgoing), None)
        stats = {"prepare_monotonic_ns": start, **public_fields(data)}
        if start_new is not None and start_old_exit is not None:
            incoming = start_new[2]["object"]
            writes = [fields for ns, kind, fields in window
                      if kind == "sink-write" and start_new[0] <= ns <= start_old_exit]
            stats.update({
                "overlap_to_first_outgoing_stop_ms": round((start_old_exit - start_new[0]) / 1e6, 3),
                "outgoing_track": int(outgoing), "incoming_track": int(incoming),
                "pcm_tracks_writing": sorted({int(fields["object"]) for fields in writes
                                              if int(fields["frames"]) > 0}),
                "route_types": sorted({int(fields["routeType"]) for fields in writes}),
            })
        transitions.append(stats)
    return {
        "event_counts": counts, "output_write_counts_by_route": routes,
        "max_sampled_track_underruns": max(
            (int(data["underruns"]) for _, name, data in events if name == "sink-write"), default=0),
        "android_seamless_transitions": transitions,
        "rate_trace": summarize_rates(events),
        "asset_duration_trace": summarize_asset_durations(events),
        "candidate_render_matches": summarize_candidate_render_matches(events),
        "smart_entrances": summarize_smart_entrances(events),
    }


def summarize_smart_entrances(events):
    entrances = []
    pending = {}
    for timestamp, name, data in events:
        process = data["_process"]
        if name == "transition-reset":
            pending.pop(process, None)
        elif name == "tahoe-smart-entrance-trigger":
            entrance = {"trigger_monotonic_ns": timestamp, **public_fields(data)}
            entrances.append(entrance)
            pending[process] = entrance
        elif process in pending:
            entrance = pending[process]
            if name == "tahoe-entrance-seek" and "seek" not in entrance:
                entrance["seek"] = public_fields(data)
            elif name == "fade-in-renderer-input" and "renderer" not in entrance:
                entrance["renderer"] = public_fields(data)
            elif name == "incoming-buffer" and data.get("follow") == entrance.get("renderer", {}).get("follow"):
                entrance["first_pcm"] = public_fields(data)
                offset = int(data["rendererOffsetUs"])
                expected = int(entrance["plannedRendererStartUs"]) - int(entrance["followSongUs"])
                entrance["renderer_offset_error_us"] = offset - expected
                entrance["first_pcm_song_error_us"] = int(data["mappedPositionUs"]) - int(entrance["followSongUs"])
                pending.pop(process)
    return entrances


def summarize_candidate_render_matches(events):
    candidates = defaultdict(dict)
    matches = []
    for timestamp, name, fields in events:
        process = fields["_process"]
        if name == "transition-reset":
            candidates.pop(process, None)
        if name not in {"tahoe-candidates", "transition-start-items"}:
            continue
        pair = fields.get("leadItem"), fields.get("followItem")
        if any(item in (None, "0") for item in pair):
            continue
        if name == "tahoe-candidates":
            if int(fields["leadCount"]) >= 0 and int(fields["followCount"]) >= 0:
                candidates[process][pair] = timestamp, fields
            continue
        candidate = candidates[process].pop(pair, None)
        if candidate is not None:
            candidate_time, candidate_fields = candidate
            matches.append({
                "candidate_monotonic_ns": candidate_time,
                "render_start_monotonic_ns": timestamp,
                "candidate": public_fields(candidate_fields),
                "render": public_fields(fields),
            })
    return matches


def public_fields(data):
    return {key: value for key, value in data.items() if not key.startswith("_")}


def summarize_asset_durations(events):
    updates = defaultdict(list)
    plans = []
    for timestamp, name, fields in events:
        process = fields.get("_process")
        if name == "asset-duration":
            updates[(process, fields["item"])].append((timestamp, fields))
        elif name == "composer-enter":
            plans.append((timestamp, process, fields))

    result = []
    for timestamp, process, fields in plans:
        plan = {"t_ns": timestamp}
        for role in ("lead", "follow"):
            item = fields[role + "Item"]
            samples = updates.get((process, item), [])
            before = next((sample for sample in reversed(samples) if sample[0] <= timestamp), None)
            after = next((sample for sample in samples if sample[0] > timestamp), None)
            observation = {"item": item}
            for label, sample in (("latest_before", before), ("first_after", after)):
                observation[label] = None
                if sample is not None:
                    time, data = sample
                    observation[label] = {
                        **public_fields(data),
                        "offset_ms": round((time - timestamp) / 1e6, 3),
                    }
            plan[role] = observation
        result.append(plan)
    return result


def summarize_rates(events):
    pending = {}
    status_counts = Counter()
    anomaly_counts = Counter()
    applications = []
    mismatches = []
    playout = []
    delays_ms = []
    sample_state = {}
    head_events = []
    for timestamp, name, fields in events:
        proc = fields.get("_process")
        key = (proc, fields.get("sink"), fields.get("epoch"), fields.get("reqId"))
        if name == "rate-request":
            status = fields["status"]
            status_counts[status] += 1
            if status in ("queued", "before-init"):
                pending[key] = public_fields(fields)
        elif name == "rate-cancel":
            pending.pop(key, None)
            anomaly_counts["cancel-" + fields["reason"]] += 1
        elif name == "rate-apply":
            pending.pop(key, None)
            sample = {"t_ns": timestamp, **public_fields(fields)}
            applications.append(sample)
            error = max(abs(float(fields["reqSpeed"]) - float(fields["appliedSpeed"])),
                        abs(float(fields["reqPitch"]) - float(fields["appliedPitch"])))
            if error > 1e-5 or fields["reqSkipSilence"] != fields["appliedSkipSilence"]:
                mismatches.append({"max_speed_or_pitch_delta": error, **sample})
            delay_ns = int(fields["delayNs"])
            if delay_ns >= 0:
                delays_ms.append(round(delay_ns / 1e6, 3))
        elif name == "rate-playout":
            playout.append({"t_ns": timestamp, **public_fields(fields)})
        elif name == "rate-anomaly":
            anomaly_counts[fields["reason"]] += 1
        elif name in ("sink-play", "sink-pause", "sink-flush", "sink-stop", "sink-release"):
            sample_state.pop((proc, fields["object"]), None)
        elif name == "sink-write" and "headFrames" in fields:
            track = (proc, fields["object"])
            head, underruns = int(fields["headFrames"]), int(fields["underruns"])
            previous = sample_state.get(track)
            if previous is not None and previous[2] == fields["routeType"]:
                last_head, last_underruns, _ = previous
                if head < last_head and last_head - head < 2**31:
                    head_events.append({"t_ns": timestamp, "track": track[1], "reason": "head-regression",
                                        "delta_frames": head - last_head})
                if underruns > last_underruns:
                    head_events.append({"t_ns": timestamp, "track": track[1], "reason": "underrun-increase",
                                        "count": underruns - last_underruns})
            sample_state[track] = (head, underruns, fields["routeType"])
    return {
        "requests_by_status": status_counts,
        "applications": applications,
        "request_to_apply_ms": delays_ms,
        "playout_checkpoints_observed": playout,
        "applications_with_speed_or_pitch_delta": mismatches,
        "anomaly_callbacks_and_request_cancellations": anomaly_counts,
        "audio_track_counter_changes": head_events,
        "requests_unresolved_at_capture_end": list(pending.values()),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps(summarize(read_events(args.logs)), indent=2))
