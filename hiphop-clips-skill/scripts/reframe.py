#!/usr/bin/env python3
import json
import statistics
import sys
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks.python import BaseOptions, vision

MODELS = Path.home() / ".cache/mediapipe"
LANDMARKER_MODEL = MODELS / "face_landmarker.task"
DETECTOR_MODEL = MODELS / "face_detection_yunet_2023mar.onnx"
DETECT_WIDTH = 960
SAMPLES_PER_SECOND = 6
WINDOW_SECONDS = 1.0
TRACK_MATCH_DISTANCE = 0.08
SAME_POSITION = 0.06
MIN_SEGMENT_SECONDS = 2.0
SIGNIFICANT_FACE = 0.45
CLEAR_SPEAKER_STD = 0.012
CUT_PIXEL_DIFFERENCE = 22
SNAP_SECONDS = 1.2
MIN_SPLIT_SEPARATION = 0.22


def jaw_open(landmarker, frame, box):
    x, y, w, h = box
    margin = 0.6 * max(w, h)
    top, bottom = int(max(0, y - margin)), int(min(frame.shape[0], y + h + margin))
    left, right = int(max(0, x - margin)), int(min(frame.shape[1], x + w + margin))
    crop = cv2.resize(frame[top:bottom, left:right], (256, 256))
    result = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)))
    if not result.face_blendshapes:
        return None
    return next(s.score for s in result.face_blendshapes[0] if s.category_name == "jawOpen")


def sample_faces(video_path):
    capture = cv2.VideoCapture(str(video_path))
    fps = capture.get(cv2.CAP_PROP_FPS) or 30
    width, height = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)), int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    step = max(int(round(fps / SAMPLES_PER_SECOND)), 1)
    scale = DETECT_WIDTH / width
    detector = cv2.FaceDetectorYN.create(str(DETECTOR_MODEL), "", (DETECT_WIDTH, int(height * scale)), 0.7)
    landmarker = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(LANDMARKER_MODEL)),
        running_mode=vision.RunningMode.IMAGE, num_faces=1, output_face_blendshapes=True))
    samples, cuts, previous_thumbnail, index = [], [], None, 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        thumbnail = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (64, 36)).astype("float32")
        if previous_thumbnail is not None and abs(thumbnail - previous_thumbnail).mean() > CUT_PIXEL_DIFFERENCE:
            cuts.append(index / fps)
        previous_thumbnail = thumbnail
        if index % step == 0:
            _, detections = detector.detect(cv2.resize(frame, (DETECT_WIDTH, int(height * scale))))
            faces = []
            for detection in detections if detections is not None else []:
                x, y, w, h = (value / scale for value in detection[:4])
                faces.append({"x": (x + w / 2) / width, "y": (y + h / 2) / height, "width": w / width,
                              "jaw": jaw_open(landmarker, frame, (x, y, w, h))})
            samples.append((index / fps, faces))
        index += 1
    capture.release()
    landmarker.close()
    return samples, cuts, (width, height)


def assign_tracks(samples):
    tracks = []
    for time, faces in samples:
        for face in faces:
            nearest = min(tracks, key=lambda track: abs(track["x"] - face["x"]), default=None)
            if nearest and abs(nearest["x"] - face["x"]) < TRACK_MATCH_DISTANCE and time - nearest["last"] < 2:
                track = nearest
            else:
                track = {"points": []}
                tracks.append(track)
            track["x"], track["last"] = face["x"], time
            track["points"].append((time, face))
    return tracks


def summarize(points):
    jaws = [face["jaw"] for face in points if face["jaw"] is not None]
    return {
        "x": statistics.median(face["x"] for face in points),
        "y": statistics.median(face["y"] for face in points),
        "width": statistics.mean(face["width"] for face in points),
        "activity": statistics.pstdev(jaws) if len(jaws) > 1 else 0.0,
        "valid_jaws": len(jaws),
    }


def window_layout(tracks, start, end):
    faces = [summarize(points) for points in
             ([face for time, face in track["points"] if start <= time < end] for track in tracks) if len(points) >= 2]
    # Filter out wall posters / cartoon drawings that MediaPipe FaceLandmarker rejects
    real_faces = [f for f in faces if f["valid_jaws"] >= 2]
    if real_faces:
        faces = real_faces
    if not faces:
        return None
    largest = max(face["width"] for face in faces)
    faces = sorted((face for face in faces if face["width"] >= largest * SIGNIFICANT_FACE),
                   key=lambda face: face["activity"], reverse=True)
    if len(faces) == 1:
        return {"kind": "single", "faces": faces[:1]}
    speaker, runner_up = faces[0], faces[1]
    if speaker["activity"] > CLEAR_SPEAKER_STD and speaker["activity"] > runner_up["activity"] * 1.6:
        return {"kind": "single", "faces": [speaker]}
    # Also avoid splitting onto a static edge face/poster with zero mouth movement
    if runner_up["activity"] < 0.002 and (runner_up["x"] > 0.88 or runner_up["x"] < 0.12):
        return {"kind": "single", "faces": [speaker]}
    pair = sorted(sorted(faces, key=lambda face: face["width"], reverse=True)[:2], key=lambda face: face["x"])
    if abs(pair[1]["x"] - pair[0]["x"]) < MIN_SPLIT_SEPARATION:
        return {"kind": "single", "faces": [speaker]}
    return {"kind": "split", "faces": pair}


def same_layout(a, b):
    return a["kind"] == b["kind"] and all(
        abs(fa["x"] - fb["x"]) < SAME_POSITION for fa, fb in zip(a["faces"], b["faces"]))


def plan_segments(tracks, duration):
    windows, start = [], 0.0
    while start < duration:
        windows.append((start, window_layout(tracks, start, start + WINDOW_SECONDS)))
        start += WINDOW_SECONDS
    known = [layout for _, layout in windows if layout]
    if not known:
        return [{"start": 0.0, "kind": "single", "faces": [{"x": 0.5, "y": 0.4, "width": 0.1}]}]
    previous = known[0]
    segments = []
    for start, layout in windows:
        layout = layout or previous
        previous = layout
        if segments and same_layout(segments[-1], layout):
            continue
        segments.append({"start": start, **layout})
    kept = []
    for index, segment in enumerate(segments):
        next_start = segments[index + 1]["start"] if index + 1 < len(segments) else duration
        if kept and next_start - segment["start"] < MIN_SEGMENT_SECONDS:
            continue
        if kept and same_layout(kept[-1], segment):
            continue
        kept.append(segment)
    kept[0]["start"] = 0.0
    return kept


def snap_to_cuts(segments, cuts):
    for segment in segments[1:]:
        nearby = [cut for cut in cuts if abs(cut - segment["start"]) <= SNAP_SECONDS]
        if nearby:
            segment["start"] = min(nearby, key=lambda cut: abs(cut - segment["start"]))
    return segments


def crop_plan(video_path):
    samples, cuts, (width, height) = sample_faces(video_path)
    duration = samples[-1][0] + 1 / SAMPLES_PER_SECOND if samples else 0
    segments = snap_to_cuts(plan_segments(assign_tracks(samples), duration), cuts)
    return {"width": width, "height": height, "segments": segments}


if __name__ == "__main__":
    plan = crop_plan(sys.argv[1])
    for segment in plan["segments"]:
        print(f"{segment['start']:6.1f}s {segment['kind']:6} " +
              " ".join(f"x={f['x']:.2f}" for f in segment["faces"]), file=sys.stderr)
    print(json.dumps(plan))
