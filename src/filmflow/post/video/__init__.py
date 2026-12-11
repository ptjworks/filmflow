"""Picture repair and per-frame checks for local media."""
from __future__ import annotations

from argparse import ArgumentTypeError
from math import isfinite
from pathlib import Path

from . import colour, motion, qa, restore


def number(kind, low, high=None):
    def parse(text):
        value = kind(text)
        if not isfinite(value) or value < low or (high is not None and value > high):
            limits = f"between {low} and {high}" if high is not None else f"at least {low}"
            raise ArgumentTypeError(f"must be {limits}")
        return value
    return parse


index = number(int, 0)
positive = number(int, 1)
fraction = number(float, 0, 1)
pixels = number(float, 0.01)


def odd_window(text):
    window = number(int, 3, 99)(text)
    if window % 2 == 0:
        raise ArgumentTypeError("must be an odd number")
    return window


def median_window(text):
    window = number(int, 0, 99)(text)
    if window and window % 2 == 0:
        raise ArgumentTypeError("must be zero or an odd number")
    return window


def leaf(actions, name, handler, help_text, *, media="FILE", render=False, directory=False):
    parser = actions.add_parser(name, help=help_text, description=help_text)
    parser.set_defaults(handler=handler)
    parser.add_argument("source", metavar=media, type=Path)
    parser.add_argument("--out", metavar="DIR" if directory else "FILE", required=True, type=Path,
                        help="output directory" if directory else "new output file")
    parser.add_argument("--force", action="store_true", help="replace existing output")
    if render:
        parser.add_argument("--crf", type=number(int, 0, 51), default=16, help="H.264 constant rate factor (default 16)")
    return parser


def frame_span(parser):
    parser.add_argument("--start", type=index, default=0, metavar="FRAME", help="first frame to process (zero based)")
    parser.add_argument("--stop", type=index, metavar="FRAME", help="stop before this frame (default end of file)")


def reference_option(parser, *, required=False, media="VIDEO"):
    parser.add_argument("--reference", type=Path, metavar=media, required=required, help="reference media file")


def reference_start(parser):
    parser.add_argument("--reference-start", type=index, default=0, metavar="FRAME",
                        help="reference index paired with the first processed source frame (default 0)")


def flow_window(parser):
    parser.add_argument("--flow-window", type=odd_window, default=15, metavar="PX",
                        help="dense flow window in analysis pixels (default 15)")


def analysis_width(parser, default):
    parser.add_argument("--analysis-width", type=number(int, 16, 4096), default=default, metavar="PX",
                        help=f"maximum long edge for analysis (default {default})")


def detail_scales(parser):
    parser.add_argument("--fine-sigma", type=pixels, default=0.8, metavar="PX", help="fine detail blur radius")
    parser.add_argument("--mid-sigma", type=pixels, default=2.0, metavar="PX", help="mid detail blur radius")


def register_colour(actions):
    parser = leaf(actions, "match", colour.match, "Fit CIE Lab corrections from a still or video segment.",
                  render=True)
    reference_option(parser, required=True, media="FILE")
    frame_span(parser)
    parser.add_argument("--reference-frame", type=index, default=0, metavar="FRAME", help="reference video frame index")
    parser.add_argument("--sample-every", type=positive, default=4, metavar="N", help="measure every Nth frame")
    parser.add_argument("--sample-width", type=number(int, 8, 1024), default=192, metavar="PX",
                        help="maximum image width for Lab statistics")
    parser.add_argument("--chroma-scale", type=pixels, nargs=2, default=(0.5, 2.0), metavar=("MIN", "MAX"),
                        help="bounds for the fitted chroma scale")
    parser.add_argument("--apply", action="store_true", help="write the corrected video instead of a YAML file")

    parser = leaf(actions, "apply", colour.apply, "Apply a frame-range Lab recipe or a 3D cube LUT.", render=True,
                  media="VIDEO")
    parser.epilog = ("YAML uses a corrections list. Each entry can specify start, exclusive stop, "
                     "l_offset, a_scale, a_offset, b_scale, b_offset, strength, ellipse [cx, cy, rx, ry] "
                     "in pixels, and feather as a fraction of the ellipse radius.")
    parser.add_argument("correction", metavar="YAML_OR_CUBE", type=Path)

    parser = leaf(actions, "lut", colour.lut, "Fit a display-referred 3D cube LUT from matching frames.", media="VIDEO")
    reference_option(parser, required=True)
    reference_start(parser)
    frame_span(parser)
    parser.add_argument("--size", type=number(int, 2, 65), default=17, metavar="N", help="LUT samples per channel")
    parser.add_argument("--sample-every", type=positive, default=4, metavar="N", help="consider every Nth frame")
    parser.add_argument("--max-samples", type=number(int, 1, 256), default=32, metavar="N", help="maximum training pairs")
    parser.add_argument("--sample-width", type=number(int, 8, 256), default=96, metavar="PX",
                        help="maximum thumbnail width for training")
    parser.add_argument("--gradient-percentile", type=number(float, 0, 100), default=80, metavar="P",
                        help="discard pixels above this percentile of local gradients")
    parser.add_argument("--ridge", type=number(float, 1e-8, 1), default=0.001,
                        help="amount of regularization towards identity for the global fit")
    parser.add_argument("--lut-sigma", type=pixels, default=1, metavar="CELLS", help="colour grid smoothing radius")


def register_duplicates(actions):
    for name, handler, help_text in (("dupes", motion.dupes, "Report consecutive near-identical frames."),
                                     ("repair", motion.repair, "Replace isolated repeats with optical-flow midpoints.")):
        parser = leaf(actions, name, handler, help_text, media="VIDEO", render=name == "repair")
        parser.add_argument("--mean-limit", type=number(float, 0, 255), default=0.8, metavar="LEVEL",
                            help="maximum mean absolute RGB change for a repeat")
        parser.add_argument("--peak-limit", type=number(int, 0, 255), default=12, metavar="LEVEL",
                            help="maximum single-channel change for a repeat")
        if name == "repair":
            analysis_width(parser, 640)
            flow_window(parser)
            parser.add_argument("--motion-min", type=number(float, 0, 255), default=2, metavar="LEVEL",
                                help="minimum RGB change on both sides of an isolated repeat")
            parser.add_argument("--motion-max", type=number(float, 0, 255), default=40, metavar="LEVEL",
                                help="maximum RGB change on either side before treating the step as a possible cut")


def register_geometry(actions):
    for name, handler, help_text in (("stabilize", motion.stabilize, "Lock each frame of a shot to a reference."),
                                     ("align", motion.align, "Align matched takes with a smoothed similarity transform.")):
        parser = leaf(actions, name, handler, help_text, render=True, media="VIDEO")
        reference_option(parser, required=name == "align", media="VIDEO" if name == "align" else "FILE")
        analysis_width(parser, 640)
        parser.add_argument("--features", type=number(int, 3, 10000), default=800, metavar="N",
                            help="maximum features per image")
        parser.add_argument("--min-inliers", type=number(int, 3), default=6, metavar="N",
                            help="minimum supported feature matches per transform")
        parser.add_argument("--reprojection-error", type=pixels, default=2, metavar="PX",
                            help="maximum match residual in output pixels")
        if name == "stabilize":
            parser.add_argument("--reference-frame", type=index, default=0, metavar="FRAME",
                                help="reference frame index (source frame 0 by default)")
            region = parser.add_mutually_exclusive_group()
            region.add_argument("--mask", type=Path, metavar="IMAGE", help="white pixels select static features")
            region.add_argument("--box", type=int, nargs=4, metavar=("X", "Y", "W", "H"),
                                help="static feature region in reference pixels")
            parser.add_argument("--track-error", type=pixels, default=1.2, metavar="PX",
                                help="maximum round-trip tracking error at analysis size")
            parser.add_argument("--smooth", type=median_window, default=0, metavar="N",
                                help="odd median window for filling gaps in registration (default 0 disables smoothing)")
        else:
            reference_start(parser)
            parser.add_argument("--sample-every", type=positive, default=1, metavar="N", help="fit every Nth frame")
            parser.add_argument("--max-order", type=number(int, 0, 3), default=2, metavar="N",
                                help="highest polynomial order to consider (0 is constant)")
            parser.add_argument("--noise", type=pixels, default=0.6, metavar="PX", help="registration noise scale")
            parser.add_argument("--bic-margin", type=number(float, 0), default=6, metavar="BIC",
                                help="prefer the simplest fit within this BIC distance of the best")
            parser.add_argument("--ratio", type=fraction, default=0.75,
                                help="maximum ratio of closest to second-closest feature distance")


def register_restoration(actions):
    parser = leaf(actions, "seam", restore.seam, "Ease excess motion and colour shift around a continuous-action cut.",
                  render=True, media="VIDEO")
    reference_option(parser)
    parser.add_argument("--cut", type=positive, required=True, metavar="FRAME", help="first incoming frame (zero based)")
    parser.add_argument("--reference-cut", type=positive, metavar="FRAME", help="matching cut index in reference")
    parser.add_argument("--span", type=positive, default=5, metavar="N", help="ramp length on each side of the cut")
    analysis_width(parser, 480)
    flow_window(parser)
    parser.add_argument("--phase-confidence", type=fraction, default=0.2,
                        help="minimum phase correlation confidence for seeding the flow")
    parser.add_argument("--flow-sigma", type=pixels, default=2, metavar="PX", help="residual motion smoothing radius")
    parser.add_argument("--level-sigma", type=pixels, default=5, metavar="PX", help="level difference smoothing radius")
    parser.add_argument("--max-shift", type=number(float, 0), default=12, metavar="PX",
                        help="maximum full residual motion in output pixels")
    parser.add_argument("--max-level", type=number(float, 0, 255), default=24, metavar="LEVEL",
                        help="maximum full residual level correction in 8-bit RGB units")

    parser = leaf(actions, "detail", restore.detail, "Smooth short-lived changes in fine and mid-frequency detail.",
                  render=True, media="VIDEO")
    analysis_width(parser, 1920)
    detail_scales(parser)
    parser.add_argument("--window", type=odd_window, default=5, metavar="FRAMES", help="temporal median window")
    parser.add_argument("--min-change", type=number(float, 0), default=0.04,
                        help="minimum absolute change in log detail energy to correct")
    parser.add_argument("--min-gain", type=fraction, default=0.75, help="minimum detail gain")
    parser.add_argument("--max-gain", type=number(float, 1, 4), default=1.35, help="maximum detail gain")

    parser = leaf(actions, "textpatch", restore.textpatch, "Restore image detail inside a tracked lettering box.",
                  render=True, media="VIDEO")
    parser.add_argument("--native", required=True, type=Path, metavar="VIDEO", help="aligned native-resolution take")
    reference_start(parser)
    frame_span(parser)
    parser.add_argument("--box", required=True, type=int, nargs=4, metavar=("X", "Y", "W", "H"),
                        help="lettering box at the starting frame in restored pixels")
    parser.add_argument("--sigma", type=pixels, default=3, metavar="PX", help="blur radius separating detail from tone")
    parser.add_argument("--feather", type=number(float, 0), default=2, metavar="PX", help="box edge feather radius")
    parser.add_argument("--strength", type=fraction, default=1, help="detail restoration strength")
    parser.add_argument("--search-radius", type=positive, default=20, metavar="PX", help="box search radius per frame")
    parser.add_argument("--scale-tolerance", type=number(float, 0, 0.5), default=0.1,
                        help="maximum scale difference from the initial box")
    parser.add_argument("--min-correlation", type=fraction, default=0.55, help="minimum template match confidence")


def register_qa(actions):
    parser = leaf(actions, "qa", qa.run, "Write frame signals, flagged deviations, and diagnostic strips.",
                  media="VIDEO", directory=True)
    reference_option(parser)
    reference_start(parser)
    analysis_width(parser, 480)
    detail_scales(parser)
    flow_window(parser)
    parser.add_argument("--baseline", type=positive, default=8, metavar="N", help="neighbour frames per side")
    parser.add_argument("--threshold", type=pixels, default=4, metavar="K", help="local robust deviation multiplier")
    parser.add_argument("--detail-floor", type=pixels, default=0.35, help="minimum detail deviation in RGB levels")
    parser.add_argument("--residual-floor", type=pixels, default=2, help="minimum residual deviation in RGB levels")
    parser.add_argument("--motion-floor", type=pixels, default=0.6, help="minimum motion deviation in analysis pixels")
    parser.add_argument("--colour-floor", type=pixels, default=1, help="minimum colour deviation in CIE Lab units")
    parser.add_argument("--strips", type=number(int, 1, 8), default=3, metavar="N", help="maximum diagnostic strips")
    parser.add_argument("--strip-radius", type=number(int, 0, 6), default=1, metavar="FRAMES",
                        help="neighbours per side on each strip")
    parser.add_argument("--strip-width", type=number(int, 64, 640), default=192, metavar="PX",
                        help="maximum thumbnail width on each strip")


def register(cmds) -> None:
    colour_actions = cmds.add_parser("colour", help="match and apply picture colour").add_subparsers(
        dest="action", required=True)
    frame_actions = cmds.add_parser("frames", help="inspect and repair video frames").add_subparsers(
        dest="action", required=True)
    register_colour(colour_actions)
    register_duplicates(frame_actions)
    register_geometry(frame_actions)
    register_restoration(frame_actions)
    register_qa(frame_actions)
