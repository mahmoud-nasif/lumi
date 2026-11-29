"""Lumi v4 exploded view: every part pulled out along its own assembly direction (for the 'what connects to what' render).
Offsets are in world mm. Head parts: lifted by HEAD_LIFT, then moved along the face normal u (tilted up TILT_H)."""
import math
import json
import pathlib

import build123d as bd
from cadgen import model

import head_v4 as h

L = 150.0
U = (math.cos(math.radians(h.TILT_H)), 0.0, math.sin(math.radians(h.TILT_H)))


def along_u(k, z=L):
    return (k * U[0], 0.0, z + k * U[2])


def side(s, dy, dx=0.0, dz=0.0):
    return (dx, s * dy, dz)


# part label -> (offset, group, short role)
OFFSETS = {
    # head: front-to-back stack along the face normal
    "head4_front": (along_u(95), "head", "front shell + glass lip"),
    "ESP32-S3-TOUCH-LCD-2_1B_ASM": (along_u(48), "head", "Waveshare 2.1B display"),
    "head4_plate": (along_u(0), "head", "display carrier plate"),
    "head4_cap": (along_u(-55), "head", "rear cap"),
    "head4_ear_outer": ((-25, 28, L + 45), "ears", "ear"),
    "head4_ear_outer_R": ((-25, -28, L + 45), "ears", "ear"),
    "head4_ear_inner": ((15, 28, L + 45), "ears", "ear inlay"),
    "head4_ear_inner_R": ((15, -28, L + 45), "ears", "ear inlay"),
    "head4_cheek": (side(1, 45, dz=L), "head", "cheek disc"),
    "head4_cheek_R": (side(-1, 45, dz=L), "head", "cheek disc"),
    # neck
    "head4_adapter": ((0, 0, 105), "neck", "servo adapter"),
    "body4_collar": ((0, 0, 105), "neck", "collar"),
    "body4_bow": ((52, 0, 115), "neck", "bow"),
    "env_sg90_horn": ((0, 0, 70), "servo", "horn"),
    "env_sg90_horn_screw": ((0, 0, 95), "servo", "horn screw"),
    "env_sg90_body": ((0, 0, 60), "servo", "SG90"),
    "env_sg90_tab_screw_1": ((0, 0, 85), "servo", "tab screw"),
    "env_sg90_tab_screw_2": ((0, 0, 85), "servo", "tab screw"),
    # body interior
    "body4_deck": ((0, 0, 40), "body", "servo deck"),
    "env_amp_3006": ((0, 0, 22), "body", "amp"),
    "env_xl4015": ((0, 0, -70), "body", "XL4015 buck"),
    "env_usbc_4090": ((-30, 0, -70), "body", "USB-C breakout"),
    "port_usbc": ((-55, 0, -70), "body", "power port cartridge"),
    "env_wiring_board": ((0, 0, 22), "body", "wiring board"),
    "body4_tower": ((0, 0, 45), "servo", "bearing tower"),
    "env_xl4015_standoffs": ((0, 0, -60), "body", "brass standoffs"),
    "body4_cam_strap": ((0, 0, 85), "camera", "camera strap"),
    "env_heatsink": ((0, 50, 78), "camera", "heat sink"),
    "env_xiao_headers": ((0, 50, 70), "camera", "pin headers"),
    "body4_cradle": ((0, 0, 70), "camera", "camera cradle"),
    "env_xiao_stack": ((0, 50, 70), "camera", "XIAO + camera"),
    "env_xiao_usb_plug": ((0, 50, 70), "camera", "USB plug"),
    "env_cradle_pin": ((0, 0, 70), "camera", "filament pin (1.75 mm)"),
    "body4_floor": ((0, 0, -80), "body", "floor"),
    "env_led_ring_1463": ((0, 0, -45), "body", "LED ring"),
    "env_speaker_thin_generic": ((0, 0, -45), "body", "speaker"),
    # body outside
    "body4_shell": ((0, 0, 0), "body", "body shell"),
    "body4_arm": (side(1, 55), "limbs", "arm"),
    "body4_arm_R": (side(-1, 55), "limbs", "arm"),
    "body4_foot": (side(1, 40, dx=25), "limbs", "foot"),
    "body4_foot_R": (side(-1, 40, dx=25), "limbs", "foot"),
    "body4_tail": ((-50, 0, 0), "limbs", "tail"),
    "body4_button_lens": ((75, 0, 0), "camera", "camera button"),
    "body4_button_dark": ((75, 0, 0), "buttons", "decoy button"),
    "body4_button_dark_2": ((75, 0, 0), "buttons", "decoy button"),
}


def parts():
    return h.printed_children() + h.sg90_real4() + h.env_parts()


def exploded():
    out, meta = [], []
    for s in parts():
        off, grp, role = OFFSETS[s.label]
        b0 = s.bounding_box()
        c0 = ((b0.min.X + b0.max.X) / 2, (b0.min.Y + b0.max.Y) / 2, (b0.min.Z + b0.max.Z) / 2)
        lab, col = s.label, s.color
        m = bd.Pos(*off) * s
        m.label, m.color = lab, col
        out.append(m)
        meta.append(dict(label=lab, role=role, group=grp, c0=c0, off=off))
    return out, meta


@model
def lumi_v4_exploded():
    out, meta = exploded()
    pathlib.Path(__file__).with_name("renders").joinpath("explode_v4_meta.json").write_text(json.dumps(meta))
    return bd.Compound(children=out, label="lumi_v4_exploded")


if __name__ == "__main__":
    lumi_v4_exploded()
