"""Repeated pictures, optical flow and similarity registration."""
from __future__ import annotations

import csv
import sys

import numpy as np

from ...config import FilmflowError
from .. import common
from .colour import quantize
from .io import Video, destination, finish, local_input, paired, picture, write_video

LUMA = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)


def opencv():
    cv = common.need("cv2")
    cv.setNumThreads(1)
    return cv


def as_gray(image):
    return np.rint(image @ LUMA).astype(np.uint8)


def resize(cv, image, size):
    if image.shape[1::-1] == size:
        return image
    method = cv.INTER_AREA if size[0] <= image.shape[1] and size[1] <= image.shape[0] else cv.INTER_CUBIC
    return cv.resize(image, size, interpolation=method)


def analysis_size(size, width):
    w, h = size
    scale = min(1, width / max(w, h))
    return max(1, round(w * scale)), max(1, round(h * scale))


def flow(cv, previous, following, window, initial=None):
    flags = cv.OPTFLOW_USE_INITIAL_FLOW if initial is not None else 0
    return cv.calcOpticalFlowFarneback(previous, following, initial, 0.5, 3, window, 3, 5, 1.2, flags)


def resize_flow(cv, field, size):
    scale = np.array(size, dtype=np.float32) / np.array(field.shape[1::-1], dtype=np.float32)
    return resize(cv, field, size) * scale


def remap(cv, image, field, amount):
    h, w = field.shape[:2]
    x = np.arange(w, dtype=np.float32)[None, :] + amount * field[..., 0]
    y = np.arange(h, dtype=np.float32)[:, None] + amount * field[..., 1]
    return cv.remap(image, x, y, cv.INTER_LINEAR, borderMode=cv.BORDER_REFLECT_101)


def difference(a, b):
    return np.abs(np.subtract(a, b, dtype=np.int16))


def duplicate(delta, args):
    mean, peak = float(delta.mean()), int(delta.max())
    return mean <= args.mean_limit and peak <= args.peak_limit, mean, peak


def dupes(args) -> int:
    video = Video(args.source)
    out = destination(args, [video.path], (".csv",))
    matches = []
    with video.frames() as images:
        previous = next(images)
        count = 1
        for count, rgb in enumerate(images, 2):
            delta = difference(previous, rgb)
            same, mean, peak = duplicate(delta, args)
            if same:
                matches.append((count - 1, mean, int(np.quantile(delta, 0.99, method="higher")), peak))
            previous = rgb
    with out.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("frame", "mean_absolute_rgb", "p99_absolute_rgb", "peak_absolute_rgb"))
        writer.writerows(matches)
    warnings = []
    if len(matches) * 2 > count:
        warning = "This clip looks static or very slow. frames dupes is meant for moving shots."
        warnings.append(warning)
        print(f"Warning: {warning}", file=sys.stderr)
    return finish(args, out, [video.path], {"frames": count, "duplicates": len(matches),
                                          "frame_indices": [row[0] for row in matches]}, warnings)


def repair(args) -> int:
    cv = opencv()
    video = Video(args.source)
    out = destination(args, [video.path])
    if args.motion_min >= args.motion_max:
        raise FilmflowError("--motion-min must be less than --motion-max")
    fixed = []
    small = analysis_size(video.size, args.analysis_width)

    def replacements(images):
        previous = next(images)
        yield previous
        current = next(images, None)
        if current is None:
            return
        prior_repeat, prior_motion = True, 0.0
        repeat, incoming, _ = duplicate(difference(previous, current), args)
        for i, following in enumerate(images, 1):
            next_repeat, outgoing, _ = duplicate(difference(current, following), args)
            lo, hi = args.motion_min, args.motion_max
            if repeat and not (prior_repeat or next_repeat) and lo <= prior_motion <= hi and lo <= outgoing <= hi:
                a, b = (as_gray(resize(cv, image, small)) for image in (previous, following))
                forward = resize_flow(cv, flow(cv, a, b, args.flow_window), video.size)
                backward = resize_flow(cv, flow(cv, b, a, args.flow_window), video.size)
                mid_a = remap(cv, previous, forward, -0.5)
                mid_b = remap(cv, following, backward, -0.5)
                yield quantize((mid_a.astype(np.float32) + mid_b) * 0.5)
                fixed.append(i)
            else:
                yield current
            previous, current = current, following
            prior_repeat, prior_motion = repeat, incoming
            repeat, incoming = next_repeat, outgoing
        yield current

    with video.frames() as frames:
        count = write_video(video, out, replacements(frames), crf=args.crf, force=args.force)
    warnings = [] if fixed else ["No isolated duplicates surrounded by eligible motion were found."]
    return finish(args, out, [video.path], {"frames": count, "repaired_indices": fixed}, warnings)


def checked_box(box, size):
    x, y, w, h = box
    if x < 0 or y < 0 or w < 1 or h < 1 or x + w > size[0] or y + h > size[1]:
        raise FilmflowError("Box must have positive dimensions and lie inside the image")
    return x, y, w, h


def similarity(cv, source, target, args):
    if len(source) < args.min_inliers:
        return None
    matrix, inliers = cv.estimateAffinePartial2D(source, target, ransacReprojThreshold=args.reprojection_error)
    if matrix is None or inliers.sum() < args.min_inliers:
        return None
    return matrix


def track_static(cv, video, ref, mask, args):
    small = analysis_size(video.size, args.analysis_width)
    reference = as_gray(resize(cv, ref, small))
    if mask is not None:
        mask = cv.resize(mask, small, interpolation=cv.INTER_NEAREST)
    points = cv.goodFeaturesToTrack(reference, args.features, 0.01, 4, mask=mask)
    if points is None or len(points) < args.min_inliers:
        raise FilmflowError("The reference region has too few distinct features to stabilize")
    scale = np.array(video.size) / small
    samples = []
    with video.frames() as images:
        for i, rgb in enumerate(images):
            gray = as_gray(resize(cv, rgb, small))
            tracked, status, _ = cv.calcOpticalFlowPyrLK(reference, gray, points, None)
            back, reverse, _ = cv.calcOpticalFlowPyrLK(gray, reference, tracked, None)
            valid = (status[:, 0] & reverse[:, 0]).astype(bool)
            valid &= np.linalg.norm(back[:, 0] - points[:, 0], axis=1) <= args.track_error
            matrix = similarity(cv, (tracked[valid, 0] + 0.5) * scale - 0.5,
                                (points[valid, 0] + 0.5) * scale - 0.5, args)
            if matrix is not None:
                samples.append((i, matrix))
    return samples, i + 1


def lock_matrices(samples, count, smooth):
    if not samples:
        raise FilmflowError("No frame had enough reliable matches for stabilization")
    indices, measured = zip(*samples)
    indices = np.asarray(indices)
    transforms = np.asarray(measured).reshape(-1, 6)
    neighbours = transforms.copy()
    if smooth > 1:
        radius = smooth // 2
        starts = np.searchsorted(indices, indices - radius)
        stops = np.searchsorted(indices, indices + radius, side="right")
        for i, (start, stop) in enumerate(zip(starts, stops)):
            # Only apply the median when measurements bracket this frame.
            if start < i < stop - 1:
                neighbours[i] = np.median(transforms[start:stop], axis=0)

    # Bridge missing registrations and hold the closest transform at either end.
    frames = np.arange(count)
    dense = np.column_stack([np.interp(frames, indices, component) for component in neighbours.T])
    dense[indices] = transforms
    return dense.reshape(-1, 2, 3)


def stride_pairs(pairs, stride):
    """Sample by stride and include the last pair so the fit covers the end."""
    for i, pair in enumerate(pairs):
        if i % stride == 0:
            yield i, pair
    if i % stride:
        yield i, pair


def track_pairs(cv, source, reference, args):
    a_size = analysis_size(source.size, args.analysis_width)
    b_size = analysis_size(reference.size, args.analysis_width)
    a_scale, b_scale = np.array(source.size) / a_size, np.array(reference.size) / b_size
    sift = cv.SIFT_create(args.features)
    matcher = cv.BFMatcher()
    samples = []
    attempts = 0
    with paired(source, reference, reference_start=args.reference_start) as pairs:
        for i, (a, b) in stride_pairs(pairs, args.sample_every):
            attempts += 1
            ka, da = sift.detectAndCompute(as_gray(resize(cv, a, a_size)), None)
            kb, db = sift.detectAndCompute(as_gray(resize(cv, b, b_size)), None)
            if da is None or db is None or len(db) < 2:
                continue
            matches = [pair[0] for pair in matcher.knnMatch(da, db, k=2)
                       if len(pair) == 2 and pair[0].distance < args.ratio * pair[1].distance]
            # Keep each target feature at most once.
            unique = {}
            for match in sorted(matches, key=lambda match: match.distance):
                unique.setdefault(match.trainIdx, match)
            if len(unique) < args.min_inliers:
                continue
            src = (np.array([ka[m.queryIdx].pt for m in unique.values()]) + 0.5) * a_scale - 0.5
            dst = (np.array([kb[m.trainIdx].pt for m in unique.values()]) + 0.5) * b_scale - 0.5
            matrix = similarity(cv, src, dst, args)
            if matrix is not None:
                samples.append((i, matrix))
    return samples, i + 1, attempts


def smooth_models(samples, count, source_size, args):
    if not samples:
        raise FilmflowError("No frame had enough reliable matches for registration")
    indices, matrices = zip(*samples)
    matrices = np.asarray(matrices)
    center = (np.array(source_size) - 1) * 0.5
    radius = max(source_size) * 0.5
    mapped = matrices[:, :, :2] @ center + matrices[:, :, 2]
    observations = np.column_stack((matrices[:, 0, 0] * radius, matrices[:, 1, 0] * radius, mapped))
    n = len(indices)
    origin = indices[0]
    span = max(1, indices[-1] - origin)
    x = (np.asarray(indices) - origin) / span
    fit_x = ((np.arange(count) - origin) / span).clip(x[0], x[-1])
    candidates = []
    supported_order = 1 if n == 3 else max(0, n // 2 - 1)
    for order in range(min(args.max_order, supported_order) + 1):
        design = np.polynomial.polynomial.polyvander(x, order)
        weights = np.ones(n)
        for _ in range(5):
            coeff = np.linalg.lstsq(design * weights[:, None], observations * weights[:, None], rcond=None)[0]
            distance = np.linalg.norm((observations - design @ coeff) / args.noise, axis=1)
            weights = 1 / np.sqrt(1 + distance**2 / 4)
        # Student-t residuals keep a bad match from selecting a more flexible model.
        bic = 8 * np.log1p(distance**2 / 4).sum() + 4 * (order + 1) * np.log(n)
        candidates.append((bic, coeff))
    best = min(score for score, _ in candidates)
    order, (score, coeff) = next((order, candidate) for order, candidate in enumerate(candidates)
                                 if candidate[0] <= best + args.bic_margin)
    fitted = np.polynomial.polynomial.polyvander(fit_x, order) @ coeff
    a, b, cx, cy = fitted.T
    result = np.stack((a, -b, b, a), axis=-1).reshape(-1, 2, 2) / radius
    shifts = np.column_stack((cx, cy)) - result @ center
    result = np.concatenate((result, shifts[..., None]), axis=-1)
    stats = {"model_order": order, "model_bic": float(score), "registered_frames": n,
             "first_registration": indices[0], "last_registration": indices[-1],
             "first_matrix": result[0].tolist(), "last_matrix": result[-1].tolist()}
    return result, stats


def render_geometry(cv, args, source, out, target, matrices):
    with source.frames() as images:
        rendered = (cv.warpAffine(rgb, matrix, target.size, flags=cv.INTER_CUBIC,
                                   borderMode=cv.BORDER_REFLECT_101)
                    for rgb, matrix in zip(images, matrices, strict=True))
        return write_video(source, out, rendered, size=target.size, sar=target.sar, crf=args.crf, force=args.force)


def stabilize(args) -> int:
    cv = opencv()
    video = Video(args.source)
    reference = local_input(args.reference) if args.reference is not None else video.path
    mask_path = local_input(args.mask) if args.mask is not None else None
    inputs = list(dict.fromkeys([video.path, reference, *([mask_path] if mask_path else [])]))
    out = destination(args, inputs)
    ref = picture(reference, args.reference_frame) if reference != video.path else video.at(args.reference_frame)
    if ref.shape[1::-1] != video.size:
        raise FilmflowError("Stabilization reference and input must have the same pixel dimensions")
    mask = None
    if mask_path:
        mask = np.uint8(as_gray(picture(mask_path)) >= 128) * 255
        if mask.shape != ref.shape[:2]:
            raise FilmflowError("Stabilization mask and reference must have the same pixel dimensions")
    elif args.box:
        x, y, w, h = checked_box(args.box, video.size)
        mask = np.zeros(ref.shape[:2], dtype=np.uint8)
        mask[y:y + h, x:x + w] = 255
    samples, count = track_static(cv, video, ref, mask, args)
    matrices = lock_matrices(samples, count, args.smooth)
    fallback = count - len(samples)
    stats = {"frames": render_geometry(cv, args, video, out, video, matrices),
             "registration_attempts": count, "registered_frames": len(samples), "fallback_frames": fallback,
             "first_registration": samples[0][0], "last_registration": samples[-1][0],
             "first_matrix": matrices[0].tolist(), "last_matrix": matrices[-1].tolist()}
    warnings = [f"Used neighbouring transforms on {fallback} of {count} frames after registration failed."] if fallback else []
    return finish(args, out, inputs, stats, warnings)


def align(args) -> int:
    cv = opencv()
    source, reference = Video(args.source), Video(args.reference)
    out = destination(args, [source.path, reference.path])
    samples, count, attempts = track_pairs(cv, source, reference, args)
    matrices, stats = smooth_models(samples, count, source.size, args)
    stats["frames"] = render_geometry(cv, args, source, out, reference, matrices)
    stats["registration_attempts"] = attempts
    warnings = ["Frames without reliable registration use the fitted model."] if len(samples) < attempts else []
    return finish(args, out, [source.path, reference.path], stats, warnings)
