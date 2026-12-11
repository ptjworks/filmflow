"""Local picture restoration around cuts and inside takes."""
from __future__ import annotations

from itertools import islice
from math import ceil, cos, pi

import numpy as np

from ...config import FilmflowError
from .. import common
from .colour import quantize
from .io import Video, destination, finish, frame_range, write_video
from .motion import LUMA, analysis_size, checked_box, flow, opencv, remap, resize, resize_flow


def cut_context(video, cut):
    start = max(0, cut - 2)
    with video.frames(start) as images:
        frames = dict(enumerate(islice(images, 4 if cut > 1 else 3), start))
    if cut not in frames:
        raise FilmflowError(f"Cut frame {cut} needs a picture on either side in {video.path}")
    return frames


def seam(args) -> int:
    cv = opencv()
    video = Video(args.source)
    reference = Video(args.reference) if args.reference is not None else None
    if args.reference_cut is not None and reference is None:
        raise FilmflowError("--reference-cut requires --reference")
    inputs = [video.path, reference.path] if reference is not None else [video.path]
    out = destination(args, inputs)
    cut = args.cut
    context = cut_context(video, cut)
    small = analysis_size(video.size, args.analysis_width)
    neighbours = {i: resize(cv, rgb, small) for i, rgb in context.items()}

    def motion_luma(rgb):
        gray = rgb @ LUMA
        return gray - cv.GaussianBlur(gray, (0, 0), args.level_sigma)

    window = cv.createHanningWindow(small, cv.CV_32F)

    def measure(a, b):
        # Seed a broad framing shift before estimating local motion.
        shift, confidence = cv.phaseCorrelate(a * window, b * window)
        initial = None
        if confidence > args.phase_confidence:
            initial = np.empty((*a.shape, 2), dtype=np.float32)
            initial[:] = shift
        return flow(cv, a, b, args.flow_window, initial)

    gray = {i: motion_luma(rgb) for i, rgb in neighbours.items()}
    outgoing, incoming = gray[cut - 1], gray[cut]
    observed = measure(outgoing, incoming)
    expected_levels = 0
    if reference is not None:
        ref_cut = args.reference_cut if args.reference_cut is not None else cut
        ref = cut_context(reference, ref_cut)
        a, b = (resize(cv, ref[i], small) for i in (ref_cut - 1, ref_cut))
        expected_flow = measure(motion_luma(a), motion_luma(b))
        expected_levels = remap(cv, b.astype(np.float32), expected_flow, 1) - a
    else:
        steps = [measure(gray[i], gray[j]) for i, j in ((cut - 2, cut - 1), (cut, cut + 1))
                 if i in gray and j in gray]
        expected_flow = np.mean(steps, axis=0) if steps else np.zeros_like(observed)

    residual = cv.GaussianBlur(observed - expected_flow, (0, 0), args.flow_sigma)
    field = resize_flow(cv, residual, video.size)
    magnitude = np.linalg.norm(field, axis=-1)
    field *= np.minimum(1, args.max_shift / np.maximum(magnitude, 1e-6))[..., None]
    level = remap(cv, neighbours[cut].astype(np.float32), observed, 1) - neighbours[cut - 1] - expected_levels
    level = cv.GaussianBlur(level, (0, 0), args.level_sigma)
    level = np.clip(cv.resize(level, video.size), -args.max_level, args.max_level)
    outgoing_span = min(args.span, cut)

    def blend(frames):
        for i, rgb in enumerate(frames):
            outgoing_side = i < cut
            distance = cut - 1 - i if outgoing_side else i - cut
            span = outgoing_span if outgoing_side else args.span
            if distance >= span:
                yield rgb
                continue
            weight = 0.25 * (1 + cos(pi * distance / span)) * (1 if outgoing_side else -1)
            yield quantize(remap(cv, rgb, field, -weight).astype(np.float32) + weight * level)

    with video.frames() as images:
        count = write_video(video, out, blend(images), crf=args.crf, force=args.force)
    measurements = {"frames": count, "cut": cut, "outgoing_ramp_frames": outgoing_span,
                    "incoming_ramp_frames": min(args.span, count - cut),
                    "residual_shift_p95_px": float(np.percentile(magnitude, 95)),
                    "level_correction_p95_rgb": float(np.percentile(np.abs(level), 95))}
    warnings = [] if reference is not None or len(context) > 2 else ["No neighbouring motion samples were available."]
    return finish(args, out, inputs, measurements, warnings)


def detail_bands(cv, gray, fine_sigma, mid_sigma):
    fine = cv.GaussianBlur(gray, (0, 0), fine_sigma)
    coarse = cv.GaussianBlur(gray, (0, 0), mid_sigma)
    return gray - fine, fine - coarse


def detail(args) -> int:
    cv = opencv()
    ndimage = common.need("scipy").ndimage
    video = Video(args.source)
    out = destination(args, [video.path])
    if args.fine_sigma >= args.mid_sigma:
        raise FilmflowError("--fine-sigma must be less than --mid-sigma")
    if not args.min_gain <= 1 <= args.max_gain:
        raise FilmflowError("Gain limits must include 1")
    small = analysis_size(video.size, args.analysis_width)
    scale = small[0] / video.size[0]
    energies = []
    with video.frames() as images:
        for rgb in images:
            gray = resize(cv, rgb @ LUMA, small)
            fine, mid = detail_bands(cv, gray, args.fine_sigma * scale, args.mid_sigma * scale)
            energies.append((np.abs(fine).mean(), np.abs(mid).mean()))

    log_energy = np.log(np.maximum(energies, 0.01))
    baseline = ndimage.median_filter(log_energy, size=(args.window, 1), mode="nearest")
    gain = np.exp(baseline - log_energy)
    # The two sides must agree about a short excursion. This protects steps,
    # fades and the ends of the take from being treated as detail pulses.
    half = args.window // 2
    for i in range(len(gain)):
        left = log_energy[max(0, i - half):i]
        right = log_energy[i + 1:i + half + 1]
        if len(left) == 0 or len(right) == 0:
            gain[i] = 1
            continue
        sides = np.median(left, axis=0) - log_energy[i], np.median(right, axis=0) - log_energy[i]
        coherent = ((sides[0] > args.min_change) & (sides[1] > args.min_change)
                    | (sides[0] < -args.min_change) & (sides[1] < -args.min_change))
        gain[i, ~coherent] = 1
    gain = gain.clip(args.min_gain, args.max_gain)

    def equalize(frames):
        for rgb, (fine_gain, mid_gain) in zip(frames, gain, strict=True):
            if fine_gain == mid_gain == 1:
                yield rgb
                continue
            fine, mid = detail_bands(cv, rgb @ LUMA, args.fine_sigma, args.mid_sigma)
            change = (fine_gain - 1) * fine + (mid_gain - 1) * mid
            yield quantize(rgb + change[..., None])

    with video.frames() as images:
        count = write_video(video, out, equalize(images), crf=args.crf, force=args.force)
    return finish(args, out, [video.path], {"frames": count, "adjusted_frames": int(np.any(gain != 1, axis=1).sum()),
                                          "gain_ranges": np.stack((gain.min(axis=0), gain.max(axis=0))).T.tolist()})


def locate_box(cv, gray, template, box, radius, tolerance):
    x, y, w, h = box
    h_image, w_image = gray.shape
    best_score, best_box = -1.0, box
    for scale in dict.fromkeys((1, 1 - tolerance, 1 + tolerance)):
        # Scale around the most recent center but always resize the original template.
        tw = max(2, round(template.shape[1] * scale))
        th = max(2, round(template.shape[0] * scale))
        cx, cy = x + w // 2, y + h // 2
        left = max(0, cx - tw // 2 - radius)
        top = max(0, cy - th // 2 - radius)
        region = gray[top:min(h_image, cy + ceil(th / 2) + radius),
                      left:min(w_image, cx + ceil(tw / 2) + radius)]
        if region.shape[0] < th or region.shape[1] < tw:
            continue
        result = cv.matchTemplate(region, resize(cv, template, (tw, th)), cv.TM_CCOEFF_NORMED)
        _, score, _, (dx, dy) = cv.minMaxLoc(result)
        if score > best_score:
            best_score, best_box = score, (left + dx, top + dy, tw, th)
    return best_score, best_box


def blend_patch(cv, restored, native, box, sigma, feather, amount):
    x, y, w, h = box
    pad = ceil(3 * max(sigma, feather))
    left, top = max(0, x - pad), max(0, y - pad)
    bottom, right = min(restored.shape[0], y + h + pad), min(restored.shape[1], x + w + pad)
    a = restored[top:bottom, left:right].astype(np.float32)
    b = native[top:bottom, left:right].astype(np.float32)
    mask = np.zeros(a.shape[:2], dtype=np.float32)
    mask[y - top:y + h - top, x - left:x + w - left] = 1
    if feather:
        mask = cv.GaussianBlur(mask, (0, 0), feather)
    patch = cv.GaussianBlur(a, (0, 0), sigma) + b - cv.GaussianBlur(b, (0, 0), sigma)
    out = restored.copy()
    out[top:bottom, left:right] = quantize(a + (amount * mask[..., None]) * (patch - a))
    return out


def textpatch(args) -> int:
    cv = opencv()
    video, native = Video(args.source), Video(args.native)
    out = destination(args, [video.path, native.path])
    frame_range(args.start, args.stop)
    if abs(video.fps - native.fps) > 0.001:
        raise FilmflowError("Native and restored videos must have the same frame rate")
    box = checked_box(args.box, video.size)
    if min(box[2:]) < 2:
        raise FilmflowError("The tracked box must be at least 2 pixels wide and high")
    patched, skipped = [], []

    def restore(frames, originals):
        template = None
        active = box
        for i, rgb in enumerate(frames):
            if i < args.start or (args.stop is not None and i >= args.stop):
                yield rgb
                continue
            original = next(originals, None)
            if original is None:
                raise FilmflowError(f"Native video ends before the match for frame {i}")
            original = resize(cv, original, video.size)
            luma = original @ LUMA
            high = luma - cv.GaussianBlur(luma, (0, 0), args.sigma)
            if template is None:
                x, y, w, h = box
                template = high[y:y + h, x:x + w].copy()
                if np.std(template) < 0.1:
                    raise FilmflowError("The tracked box has too little native detail")
                score, match = 1.0, box
            else:
                score, match = locate_box(cv, high, template, active, args.search_radius, args.scale_tolerance)
            if score >= args.min_correlation:
                active = match
                patched.append(score)
                yield blend_patch(cv, rgb, original, active, args.sigma, args.feather, args.strength * score)
            else:
                skipped.append(i)
                yield rgb
        if i < args.start or (args.stop is not None and i + 1 < args.stop):
            raise FilmflowError("The tracking range extends past the end of the video")

    with video.frames() as images, native.frames(args.reference_start) as originals:
        count = write_video(video, out, restore(images, originals), crf=args.crf, force=args.force)
    warnings = ["Low-confidence tracking frames were left unchanged."] if skipped else []
    return finish(args, out, [video.path, native.path],
                  {"frames": count, "patched_frames": len(patched), "skipped_indices": skipped,
                   "mean_correlation": float(np.mean(patched))}, warnings)
