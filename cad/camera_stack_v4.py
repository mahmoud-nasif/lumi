"""Lumi v4 camera holder v2 (open back): cradle + XIAO/camera stack + pin headers + heat sink + strap + USB plug,
in the camera frame (local +z = out of the chest, lens axis at the origin, local y = along the 23.3 side, USB at +y).
The stack is the real geometry (Seeed STEP, OV5640 drawing): its middle is 6.33 mm off the lens, so the holder is off-centre.
The stack goes in from behind; the strap is screwed on (3 x M2) and presses only on the heat sink. Light: no shell, no body.
camera_holder_dupont shows straight Dupont jumpers on the headers (bench use; they do not fit in the body, see check_head_v4)."""
import build123d as bd
from cadgen import model

import head_v4 as h

PAD_IN, XD = h.PAD_IN, h.XIAO_D
zb = PAD_IN - XD


def lab(shape, name, color):
    shape.label, shape.color = name, color
    return shape


def parts(dupont=False):
    cr = lab(h.cradle_local(), "cradle", "#8c959f")
    st = lab(h.strap_local(), "strap", "#57606a")
    xiao = h.stack_local()                         # real XIAO Sense + OV5640 as boxes, lens on the centre line
    plug = h.usb_plug_local()
    hs = h.heatsink_local()
    hdr = h.headers_local()
    pad = h.stand_pad_local()
    out = [cr, st,
           lab(xiao, "xiao_sense_camera", "#2da44e"),
           lab(hdr, "pin_headers", "#24292f"),
           lab(plug, "usb_c_plug", "#6e7781"),
           lab(hs, "heatsink_10x10x10", "#d0d7de"),
           lab(pad, "chest_pad_stand_in", "#c9a96e")]
    if dupont:
        d = h.headers_local(h.HDR_PLASTIC + h.DUPONT_L) - h.headers_local(h.HDR_PLASTIC)       # housings slide over the pins
        out.append(lab(d, "dupont_jumpers", "#cf222e"))
    return out


@model
def camera_holder_assembled():
    return bd.Compound(children=parts(), label="camera_holder_assembled")


@model
def camera_holder_dupont():
    return bd.Compound(children=parts(dupont=True), label="camera_holder_dupont")


@model
def camera_holder_exploded():
    off = {"cradle": (0, 0, 0), "strap": (0, 0, -55), "xiao_sense_camera": (0, 0, -20), "pin_headers": (0, 0, -20),
           "usb_c_plug": (0, 22, -20), "heatsink_10x10x10": (0, 0, -38), "chest_pad_stand_in": (0, 0, 22)}
    out = []
    for s in parts():
        m = bd.Pos(*off[s.label]) * s
        m.label, m.color = s.label, s.color
        out.append(m)
    return bd.Compound(children=out, label="camera_holder_exploded")


if __name__ == "__main__":
    camera_holder_assembled()
    camera_holder_dupont()
    camera_holder_exploded()
