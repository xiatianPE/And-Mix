"""Build the gain defaults used by Tahoe's fallback style lookup."""

from hashlib import sha256
import json
import re


STYLE_HASH = "fe3d0a36625ccb043c519bcc5119c98190893a9911cfa58412ad60cbab04d120"
RESOURCE = ("25G83__MacBookPro17,1/System/Library/PrivateFrameworks/"
            "_SonicKit_MusicKit_Packages.framework/Versions/A/Resources/TransitionStyles.json")
CURVE_TAG = {"ease-in-0.5": 0, "ease-out-0.5": 64}
GRAPH_HASH = "8326e890fd6905a0fba94176ed57ae200fe38c206dbac1c07d8355c278dafd2a"
GRAPH_RESOURCE = RESOURCE.replace("TransitionStyles.json", "DSPGraph.dspg")


def emit_smart_reverb_defaults(path):
    contents = path.read_bytes()
    if sha256(contents).hexdigest() != GRAPH_HASH:
        raise ValueError("Expected Tahoe 25G83 SmartTransitions DSPGraph.dspg")
    graph = contents.decode("ascii")
    for name, slot, value in (("Fcf1", 3, 2500), ("Fcg1", 4, 0), ("Fbw1", 5, 2)):
        if (f"param {name} {value} in" not in graph
                or f"wireGraphParam {name} (AUFilter {slot} 0)" not in graph):
            raise ValueError(f"Unexpected Smart AUFilter parameter {name}")
    if ("param DLdw 0 in" not in graph
            or "wireGraphParam DLdw (AUDelay 0 0)" not in graph):
        raise ValueError("Expected the dry AUDelay route in SmartTransitions")
    for lane in (1, 2):
        for tag, unit, cutoff in (("HP", "AUHipass", 10), ("LP", "AULowpass", 22000)):
            for suffix, slot, value in (("f", 0, cutoff), ("r", 1, 0)):
                parameter = f"{tag}{lane}{suffix}"
                if (f"param {parameter} {value} in" not in graph
                        or f"wireGraphParam {parameter} ({unit}{lane} {slot} 0)" not in graph):
                    raise ValueError(f"Unexpected Smart filter parameter {parameter}")
    defaults = []
    for index, name in enumerate(("RVdw", "RVga", "RVmi", "RVma", "RVlf", "RVhf", "RVrr")):
        parameter = re.search(rf"^param {name} (\S+) in\s*$", graph, re.MULTILINE)
        if parameter is None or f"wireGraphParam {name} (AUReverb {index} 0)" not in graph:
            raise ValueError(f"Missing Smart AUReverb2 parameter {index}: {name}")
        defaults.append(float(parameter[1]).hex() + "f")
    return ", ".join(defaults) + "\n"


def read_styles(path):
    contents = path.read_bytes()
    if sha256(contents).hexdigest() != STYLE_HASH:
        raise ValueError("Expected Tahoe 25G83 TransitionStyles.json")
    return {item["id"]: item for item in json.loads(contents)}


def emit_fallback_defaults(styles):
    style = styles[1]
    if style["offset"] != {"relative": 0}:
        raise ValueError("Expected aligned fallback regions")
    rows = []
    for role in ("outgoing", "incoming"):
        effect, = style["instructions"][role]
        gain, = effect["automations"]
        if (effect["name"] != "GAIN" or gain["parameterId"] != "out_gain"
                or effect["placement"] != {"start": {"relative": 0}, "end": {"relative": 1}}
                or gain["startTime"] != {"default": {"relative": 0}}
                or gain["endTime"] != {"default": {"relative": 1}}):
            raise ValueError(f"Unexpected fallback gain placement for {role}")
        start = gain["startValue"]["default"]
        end = gain["endValue"]["default"]
        rows.append(f"    {{{float(start).hex()}, {float(end).hex()}, "
                    f"{CURVE_TAG[gain['interpolation']]}}},")
    return "\n".join(rows) + "\n"


def emit_gapless_gain(styles):
    style = styles[0]
    if style["offset"] != {"relative": 0, "offsetInSeconds": 0}:
        raise ValueError("Expected aligned Gapless regions")
    rows = []
    for role in ("outgoing", "incoming"):
        effect, = style["instructions"][role]
        gain, = effect["automations"]
        if (effect["name"] != "GAIN" or gain["parameterId"] != "out_gain"
                or gain["startTime"] != {"default": {"relative": 0}}
                or gain["endTime"] != {"default": {"relative": 1}}):
            raise ValueError(f"Unexpected Gapless gain definition for {role}")
        points = []
        for key in ("start", "end"):
            point = effect["placement"][key]
            if set(point) - {"relative", "offsetInSeconds"}:
                raise ValueError(f"Unexpected Gapless gain placement for {role}")
            relative = float(point["relative"]).hex()
            offset = float(point.get("offsetInSeconds", 0)).hex()
            points.append(f"{{{relative}, {offset}}}")
        start = float(gain["startValue"]["default"]).hex()
        end = float(gain["endValue"]["default"]).hex()
        rows.append(f"    {{{points[0]}, {points[1]}, {start}, {end}, {CURVE_TAG[gain['interpolation']]}}},")
    return "\n".join(rows) + "\n"


def emit_smart_automations(styles):
    parameters = {
        "GAIN": {"out_gain": "AM_APPLE_SMART_OUT_GAIN"},
        "AUReverb2": {
            "fx_reverb_high_frequency_decay_time": "AM_APPLE_SMART_HIGH_DECAY",
            "fx_reverb_low_frequency_decay_time": "AM_APPLE_SMART_LOW_DECAY",
            "fx_reverb_min_delay_time": "AM_APPLE_SMART_MIN_DELAY",
            "fx_reverb_dry_wet": "AM_APPLE_SMART_DRY_WET",
            "send_mixer_gain": "AM_APPLE_SMART_SEND_GAIN",
            "fx_mixer_wet": "AM_APPLE_SMART_WET_GAIN",
        },
    }
    curves = {"linear": 128, "ease-out-0.5": CURVE_TAG["ease-out-0.5"]}

    def time(point):
        if set(point) - {"relative", "offsetInSeconds"}:
            raise ValueError(f"Unexpected Smart placement: {point}")
        return "{" + float(point["relative"]).hex() + ", " + float(point.get("offsetInSeconds", 0)).hex() + "}"

    rows = []
    for style_id in (3, 33, 4, 44):
        style = styles[style_id]
        # These are catalog declarations. Their scheduling anchors are resolved separately.
        if style_id in (3, 33):
            if "offset" in style:
                raise ValueError(f"Expected no top-level offset for Smart style {style_id}")
        elif style.get("offset") != {"relative": 0}:
            raise ValueError(f"Expected an explicit relative zero offset for Smart style {style_id}")
        for lane, role in enumerate(("outgoing", "incoming")):
            for effect in style["instructions"][role]:
                placement = effect["placement"]
                for automation in effect["automations"]:
                    param = parameters[effect["name"]][automation["parameterId"]]
                    points = (placement["start"], placement["end"], automation["startTime"]["default"],
                              automation["endTime"]["default"])
                    values = (float(automation[key]["default"]).hex() for key in ("startValue", "endValue"))
                    rows.append(f"    {{{style_id}, {lane}, {param}, {curves[automation['interpolation']]}, "
                                f"{', '.join(map(time, points))}, {', '.join(values)}}},")
    return "\n".join(rows) + "\n"


def emit_rate_placements(styles):
    def point(data):
        if not data.keys() <= {"relative", "offsetInSeconds"}:
            raise ValueError("Unexpected rate placement point")
        return ("{" + float(data["relative"]).hex() + ", "
                + float(data.get("offsetInSeconds", 0)).hex() + "}")

    rows = []
    for style_id in range(6, 13):
        lanes = []
        for role in ("outgoing", "incoming"):
            effect, = (item for item in styles[style_id]["instructions"][role]
                       if item["name"] == "TimeStretching")
            rate, = effect["automations"]
            if rate["parameterId"] != "ts_rate" or rate["interpolation"] != "linear":
                raise ValueError(f"Unexpected time-stretch automation in style {style_id}")
            placement = effect["placement"]
            lanes.append("{" + ", ".join(map(point, (placement["start"], placement["end"],
                         rate["startTime"]["default"], rate["endTime"]["default"]))) + "}")
        rows.append(f"    {{{style_id}, {{{', '.join(lanes)}}}}},")
    return "\n".join(rows) + "\n"


def emit_style8_effects(styles):
    kinds = {"GAIN": ("AM_APPLE_GAIN", "out_gain"),
             "AULowpass": ("AM_APPLE_LOWPASS", "lp_cutoff_freq"),
             "AUHipass": ("AM_APPLE_HIGHPASS", "hp_cutoff_freq")}
    curves = {"linear": "AM_APPLE_LINEAR", "ease-out-2": "AM_APPLE_EASE_OUT_2",
              "ease-in-4": "AM_APPLE_EASE_IN_4"}
    rows = []
    for lane, role in enumerate(("outgoing", "incoming")):
        for effect in styles[8]["instructions"][role]:
            if effect["name"] == "TimeStretching":
                continue
            kind, parameter = kinds[effect["name"]]
            automation, = effect["automations"]
            if (automation["parameterId"] != parameter
                    or automation["startTime"] != {"default": {"relative": 0}}
                    or automation["endTime"] != {"default": {"relative": 1}}):
                raise ValueError(f"Unexpected Style 8 automation for {role}: {kind}")
            start, end = (effect["placement"][key] for key in ("start", "end"))
            if any(set(point) - {"relative", "offsetInSeconds"} for point in (start, end)):
                raise ValueError(f"Unexpected Style 8 placement for {role}: {kind}")
            points = ", ".join(
                "{" + float(point["relative"]).hex() + ", "
                + float(point.get("offsetInSeconds", 0)).hex() + "}"
                for point in (start, end))
            values = ", ".join(float(automation[key]["default"]).hex()
                               for key in ("startValue", "endValue"))
            rows.append(f"    {{{lane}, {kind}, {curves[automation['interpolation']]}, "
                        f"{points}, {values}}},")
    return "\n".join(rows) + "\n"


def emit_beat_effects(styles):
    """Flatten the original nested effect/ramp placements, retaining lane order."""
    kinds = {"GAIN": ("AM_APPLE_GAIN", "out_gain"),
             "AULowpass": ("AM_APPLE_LOWPASS", "lp_cutoff_freq"),
             "AUHipass": ("AM_APPLE_HIGHPASS", "hp_cutoff_freq")}
    curves = {"linear":"AM_APPLE_LINEAR", "ease-out-2":"AM_APPLE_EASE_OUT_2",
              "ease-in-4":"AM_APPLE_EASE_IN_4", "ease-out-0.5":"AM_APPLE_EASE_OUT_HALF",
              "ease-in-0.5":"AM_APPLE_EASE_IN_HALF"}
    def point(value):
        if set(value)-{"relative","offsetInSeconds"}: raise ValueError(value)
        return float(value["relative"]),float(value.get("offsetInSeconds",0))
    def compose(first,last,inner):
        a,b=point(first),point(last);r,o=point(inner)
        return "{"+float(a[0]+(b[0]-a[0])*r).hex()+", "+float(a[1]+(b[1]-a[1])*r+o).hex()+"}"
    result=[]
    for style in (3,6,8,9,12):
        rows=[]
        for lane,role in enumerate(("outgoing","incoming")):
            for effect in styles[style]["instructions"][role]:
                if effect["name"]=="TimeStretching": continue
                kind,param=kinds[effect["name"]]
                automation,=effect["automations"]
                if automation["parameterId"]!=param: raise ValueError(automation)
                placement=effect["placement"]
                start,end=[compose(placement["start"],placement["end"],automation[k]["default"]) for k in ("startTime","endTime")]
                values=[float(automation[k]["default"]).hex() for k in ("startValue","endValue")]
                rows.append(f"    {{{lane}, {kind}, {curves[automation['interpolation']]}, {start}, {end}, {values[0]}, {values[1]}}},")
        if rows:
            result.append(f"static const AmAppleEffectDefinition beat_effects_{style}[] = {{\n"+"\n".join(rows)+"\n};")
    result.append("const AmAppleEffectDefinition *am_apple_beat_effects(unsigned int style, unsigned long *count) {\n    switch (style) {")
    result.append("    case 3: *count=0; return 0;")
    for style in (6,8,9,12):
        result.append(f"    case {style}: *count=sizeof(beat_effects_{style})/sizeof(*beat_effects_{style}); return beat_effects_{style};")
    result.append("    default: *count=(unsigned long)-1; return 0;\n    }\n}")
    return "\n".join(result)+"\n"
