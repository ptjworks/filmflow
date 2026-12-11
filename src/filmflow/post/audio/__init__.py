"""File-based audio editing and review commands."""
from __future__ import annotations

import argparse
from functools import partial
from pathlib import Path

from . import alignment, mixing, speech, verification


def register(cmds) -> None:
    group = cmds.add_parser("audio", help="edit, align, analyze and mix local audio")
    actions = group.add_subparsers(dest="audio_action", required=True,
                                   parser_class=partial(argparse.ArgumentParser, allow_abbrev=False))

    def action(name, description, handler, *, epilog=None):
        parser = actions.add_parser(name, help=description, description=description, epilog=epilog,
                                    formatter_class=argparse.RawDescriptionHelpFormatter)
        parser.add_argument("--out", required=True, type=Path, metavar="FILE", help="output path")
        parser.add_argument("--force", action="store_true", help="replace existing outputs and reports")
        parser.add_argument("--rate", type=int, default=48000, metavar="HZ", help="mono sample rate (default 48000)")
        parser.set_defaults(handler=handler)
        return parser

    def phrases(parser):
        parser.add_argument("--voice", type=Path, required=True, help="source voice-over media")
        parser.add_argument("--phrase", type=float, nargs=2, action="append", required=True, metavar=("START", "END"),
                            help="source slice in seconds, with edges inside pauses (repeat in order)")
        parser.add_argument("--voice-cue", type=float, nargs=2, action="append", metavar=("START", "END"),
                            help="reviewed speech span inside each slice, in source seconds (repeat, or omit all for RMS)")
        parser.add_argument("--min-gap", type=float, default=0.06, metavar="SECONDS",
                            help="minimum silence between slices (default 0.06)")
        parser.add_argument("--pause-window", type=float, default=0.005, metavar="SECONDS",
                            help="quiet audio required on each side of a cut (default 0.005)")
        parser.add_argument("--pause-db", type=float, default=-40, metavar="DBFS",
                            help="RMS level below which audio counts as quiet (default -40)")
        parser.add_argument("--onset-tolerance", type=float, default=0.08, metavar="SECONDS",
                            help="warn when a placed onset misses its target by this much (default 0.08)")

    align = action("align", "Move intact voice-over slices to reviewed take cues and write a WAV.", alignment.align)
    phrases(align)
    align.add_argument("--take", type=Path, required=True, help="reference audio or video")
    align.add_argument("--take-cue", type=float, nargs=2, action="append", required=True, metavar=("START", "END"),
                       help="reference speech span in take seconds (repeat in phrase order)")
    align.add_argument("--duration", type=float, metavar="SECONDS", help="trim the output to this take duration")

    mouth = action("lipsync", "Move voice-over onsets to measured mouth openings and write a WAV.", alignment.lipsync)
    phrases(mouth)
    mouth.add_argument("--take", type=Path, required=True, help="reference video with a consistently framed face")
    mouth.add_argument("--face-box", type=int, nargs=4, required=True, metavar=("X", "Y", "WIDTH", "HEIGHT"),
                       help="fixed face rectangle in video pixels")
    mouth.add_argument("--mouth-box", type=float, nargs=4, default=(0.2, 0.55, 0.6, 0.4),
                       metavar=("X", "Y", "WIDTH", "HEIGHT"), help="mouth rectangle as fractions of the face box")
    mouth.add_argument("--analysis-fps", type=float, metavar="FPS", help="uniform analysis rate (default take FPS)")
    mouth.add_argument("--dark-ratio", type=float, default=0.6, help="dark pixel cutoff relative to local brightness")
    mouth.add_argument("--min-opening", type=float, default=0.04,
                       help="minimum increase in dark mouth-area fraction (default 0.04)")
    mouth.add_argument("--opening-window", type=float, default=0.12, metavar="SECONDS",
                       help="maximum time over which an opening can develop (default 0.12)")
    mouth.add_argument("--event-gap", type=float, default=0.15, metavar="SECONDS",
                       help="ignore repeated detections within this interval (default 0.15)")
    mouth.add_argument("--near", type=float, action="append", metavar="SECONDS",
                       help="expected time near each opening (repeat to choose among extra detections)")
    mouth.add_argument("--search", type=float, default=0.25, metavar="SECONDS",
                       help="maximum opening distance from each --near hint (default 0.25)")

    def pitch_range(parser):
        parser.add_argument("--min-hz", type=float, default=65, help="lowest expected fundamental (default 65)")
        parser.add_argument("--max-hz", type=float, default=500, help="highest expected fundamental (default 500)")
        parser.add_argument("--min-correlation", type=float, default=0.6,
                            help="voicing confidence threshold from 0 to 1 (default 0.6)")
        parser.add_argument("--pitch-window", type=float, default=0.04, metavar="SECONDS",
                            help="analysis window duration (default 0.04)")

    pitch = action("pitch", "Reshape one voiced region and write a WAV.", speech.pitch)
    pitch_range(pitch)
    pitch.add_argument("--voice", type=Path, required=True, help="source speech media")
    pitch.add_argument("--span", type=float, nargs=2, required=True, metavar=("START", "END"),
                       help="voiced region in source seconds")
    pitch.add_argument("--point", type=float, nargs=2, action="append", required=True, metavar=("TIME", "FACTOR"),
                       help="pitch multiplier at a source time (repeat in increasing time order)")
    pitch.add_argument("--length", type=float, default=1, metavar="FACTOR",
                       help="duration multiplier for the region (default 1)")
    pitch.add_argument("--blend", type=float, default=0.01, metavar="SECONDS",
                       help="crossfade at each edge inside the region (default 0.01)")

    measure = action("measure", "Write timing, pitch and dBFS measurements as JSON.", speech.measure)
    pitch_range(measure)
    measure.add_argument("--voice", type=Path, required=True, help="speech media")
    measure.add_argument("--pause-db", type=float, default=-40, help="quiet RMS threshold in dBFS (default -40)")
    measure.add_argument("--hop", type=float, default=0.01, metavar="SECONDS",
                         help="timing and pitch measurement interval (default 0.01)")

    verify = action("verify", "Write a JSON check of rendered dialogue against source samples.", verification.verify)
    verify.add_argument("--render", type=Path, required=True, help="rendered video with isolated dialogue")
    verify.add_argument("--voice", type=Path, required=True, help="original voice-over media")
    mapping = verify.add_mutually_exclusive_group(required=True)
    mapping.add_argument("--slice", type=float, nargs=3, action="append", metavar=("START", "END", "AT"),
                         help="source start/end and rendered start in seconds (repeat in order)")
    mapping.add_argument("--placements", type=Path, help="JSON sidecar from align or lipsync at the same --rate")
    verify.add_argument("--protected", type=float, nargs=2, action="append", default=[], metavar=("START", "END"),
                        help="word span in source seconds that must stay within one intact slice (repeat)")
    verify.add_argument("--tolerance", type=float, default=1 / 32768, metavar="AMPLITUDE",
                        help="maximum absolute sample difference (default one 16-bit PCM step)")

    mix = action("mix", "Lay score and effects under dialogue, normalize, and write a WAV.", mixing.mix,
                 epilog=mixing.CUE_HELP)
    mix.add_argument("--cues", required=True, type=Path, help="YAML cue sheet")
    mix.add_argument("--dialogue", type=Path, help="dialogue stem (defaults to first audio stream of --cut if present)")
    mix.add_argument("--cut", type=Path, help="reference video, which sets the output duration")
    mix.add_argument("--duration", type=float, metavar="SECONDS",
                     help="output duration when no cut is supplied (defaults to dialogue length)")
    mix.add_argument("--mux", type=Path, metavar="VIDEO", help="also write MP4, MOV or MKV with picture copied from --cut")
    mix.add_argument("--duck-db", type=float, default=-12, help="gain under continuous dialogue (default -12)")
    mix.add_argument("--duck-threshold-db", type=float, default=-40, help="dialogue activity threshold (default -40 dBFS)")
    mix.add_argument("--duck-window", type=float, default=0.35, metavar="SECONDS",
                     help="smoothing window centered on dialogue activity (default 0.35)")
    mix.add_argument("--duck-hop", type=float, default=0.01, metavar="SECONDS",
                     help="dialogue activity measurement interval (default 0.01)")
    mix.add_argument("--target-lufs", type=float, default=-16, help="integrated loudness target (default -16)")
    mix.add_argument("--true-peak", type=float, default=-1.5, metavar="DBTP", help="true peak ceiling (default -1.5)")
    mix.add_argument("--loudness-range", type=float, default=11, metavar="LU",
                     help="target loudness range for dynamic normalization (default 11)")
    mix.add_argument("--aac-bitrate", type=int, default=192, metavar="KBPS",
                     help="audio bitrate for the optional mux (default 192)")
