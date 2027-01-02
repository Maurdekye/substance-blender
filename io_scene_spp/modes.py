"""Extra channel blends shared by shader nodes, mask evaluation and import."""
import numpy as np

# Append choices to preserve the numeric EnumProperty values in older scenes.
EXTRA = [(k, v, "") for k, v in (
    ("LINEAR_LIGHT", "Linear Light"), ("EXCLUSION", "Exclusion"),
    ("HARD_LIGHT", "Hard Light"), ("VIVID_LIGHT", "Vivid Light"),
    ("PIN_LIGHT", "Pin Light"), ("ADD_SUB", "Signed Addition"),
    ("LINEAR_BURN", "Linear Burn"), ("REVERSE_SUB", "Inverse Subtract"),
    ("REVERSE_DIV", "Inverse Divide"))]
CUSTOM = {k for k, *_ in EXTRA[2:]} | {"BURN"}
MASK_EXTRA = [("OVERLAY", "Overlay", ""), ("SOFT_LIGHT", "Soft Light", ""),
              ("DIVIDE", "Divide", ""), *EXTRA]

# Observations, not an official enumeration. Mask records are interpreted
# separately from layer records. See docs/format.md for the comparison.
LAYER = {2: "HARD_LIGHT", 4: "MULTIPLY", 5: "BURN", 9: "COLOR", 10: "LINEAR_BURN",
         11: "SOFT_LIGHT", 15: "SOFT_LIGHT", 25: "MIX", 29: "SUBTRACT"}
MASK = {2: "MULTIPLY", 4: "MULTIPLY", 29: "MULTIPLY"}


def layer_mode(key, code):
    if key == "normal":
        return "MIX"
    value = LAYER.get(code, "MIX")
    if value == "COLOR" and key not in {"color", "glow"}:
        return "MIX"
    return value


def native(mode):
    return "MIX" if mode in CUSTOM else mode


def formula(mode, a, b, op):
    """Evaluate custom operations at full strength. The caller applies opacity."""
    if mode == "BURN":
        # Clamp the full-strength burn before mixing the painted coverage.
        ratio = op("DIVIDE", op("SUBTRACT", 1., a), op("MAXIMUM", 1e-8, b))
        return op("MINIMUM", 1., op("MAXIMUM", 0., op("SUBTRACT", 1., ratio)))
    if mode == "REVERSE_SUB":
        return op("SUBTRACT", b, a)
    if mode == "REVERSE_DIV":
        return op("DIVIDE", b, a)
    if mode in {"LINEAR_BURN", "ADD_SUB"}:
        return op("SUBTRACT", op("ADD", a, b), 1. if mode == "LINEAR_BURN" else .5)
    twice = op("MULTIPLY", b, 2.)
    signed = op("SUBTRACT", twice, 1.)
    if mode == "PIN_LIGHT":
        return op("MINIMUM", op("MAXIMUM", a, signed), twice)
    if mode == "HARD_LIGHT":
        low = op("MULTIPLY", a, op("MINIMUM", twice, 1.))
        high = op("MULTIPLY", op("SUBTRACT", 1., a), op("MAXIMUM", signed, 0.))
        return op("ADD", low, high)
    if mode == "VIVID_LIGHT":
        value = op("ADD", a, op("MINIMUM", signed, 0.))
        distance = op("MINIMUM", twice, op("SUBTRACT", 2., twice))
        ratio = op("DIVIDE", value, op("MAXIMUM", 1e-6, distance))
        return op("MINIMUM", 1., op("MAXIMUM", 0., ratio))
    raise ValueError("Unsupported blend " + mode)


def divide(a, b):
    out = np.zeros(np.broadcast_shapes(np.shape(a), np.shape(b)), np.float32)
    return np.divide(a, b, out=out, where=np.asarray(b) != 0)


NUMPY = {"ADD": np.add, "SUBTRACT": np.subtract, "DIVIDE": divide, "MULTIPLY": np.multiply,
         "MINIMUM": np.minimum, "MAXIMUM": np.maximum}


def values(mode, a, b):
    """A grayscale mask step before opacity, inversion and output clamping."""
    if mode in CUSTOM:
        return formula(mode, a, b, lambda name, x, y: NUMPY[name](x, y))
    if mode == "DIVIDE":
        # MixRGB keeps the lower color when the divisor is zero.
        return np.where(np.asarray(b) == 0, a, divide(a, b))
    if mode in NUMPY:
        return NUMPY[mode](a, b)
    if mode == "DARKEN":
        return np.minimum(a, b)
    if mode == "LIGHTEN":
        return np.maximum(a, b)
    if mode == "SCREEN":
        return a + b - a*b
    if mode == "DIFFERENCE":
        return np.abs(a-b)
    if mode == "OVERLAY":
        return np.where(a < .5, 2*a*b, 1-2*(1-a)*(1-b))
    if mode == "SOFT_LIGHT":
        return (1-a)*a*b + a*(1-(1-a)*(1-b))
    if mode == "LINEAR_LIGHT":
        return a + 2*b - 1
    if mode == "EXCLUSION":
        return a + b - 2*a*b
    return b


def connect(add, link, prefix, x, y, mix, mode):
    """Attach a live blend operation ahead of the standard opacity mixer."""
    if mode not in CUSTOM:
        return
    lower = mix.inputs[1].links[0].from_socket
    if mix.inputs[2].is_linked:
        upper = mix.inputs[2].links[0].from_socket
    else:
        uniform = add("RGB", prefix + "uniform", x-220, y)
        upper = uniform.outputs[0]
    count = 0

    def operation(kind, a, b):
        nonlocal count
        node = add("VectorMath", prefix + "blend " + str(count), x + 180*(count % 3), y - 160*(count//3))
        node.operation = kind
        count += 1
        for socket, value in zip(node.inputs, (a, b)):
            if isinstance(value, float):
                socket.default_value = (value,)*3
            else:
                link(value, socket)
        return node.outputs["Vector"]

    link(formula(mode, lower, upper, operation), mix.inputs[2])
