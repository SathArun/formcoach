"""Colors and building blocks of the window. Every color is a pair: (light mode, dark mode)."""

import os

import customtkinter as ctk

BACK, SIDE = ("#F3F5F8", "#121419"), ("#E6EAF0", "#0C0E12")
CARD, FIELD = ("#FFFFFF", "#1B1E24"), ("#F3F5F8", "#262A32")
INK, SOFT, LINE = ("#191C21", "#F0F2F5"), ("#5A6270", "#9AA3B2"), ("#D5DAE2", "#343A45")
ACCENT, PRESSED = ("#1F6FD0", "#2F7DE0"), ("#185BAD", "#4A90EA")
CHOSEN = ("#D3E1F5", "#1E2A3C")
# The same meaning as on the coached video, darker in light mode so that text stays readable.
GOOD, OFF, BAD = ("#12803A", "#46DC6E"), ("#A85800", "#FFA028"), ("#C2185B", "#FF5CAD")


def tone(score):
    return GOOD if score >= 90 else OFF if score >= 75 else BAD


def font(size=14, bold=False):
    return ctk.CTkFont(size=size, weight="bold" if bold else "normal")


def fixed(size=13):
    """Every letter equally wide, so that tables line up."""
    return ctk.CTkFont("Consolas" if os.name == "nt" else "Courier", size)


def card(master, color=CARD, **kw):
    return ctk.CTkFrame(master, fg_color=color, corner_radius=14, **kw)


def plain(master, **kw):
    """A frame that is only there to group things."""
    return ctk.CTkFrame(master, fg_color="transparent", **kw)


def text(master, what="", size=14, bold=False, color=INK, **kw):
    return ctk.CTkLabel(master, text=what, font=font(size, bold), text_color=color,
                        **{"anchor": "w", "justify": "left", **kw})


def button(master, what, command, main=False, **kw):
    colors = ({"fg_color": ACCENT, "hover_color": PRESSED, "text_color": "#FFFFFF"} if main else
              {"fg_color": FIELD, "hover_color": LINE, "text_color": INK})
    return ctk.CTkButton(master, text=what, command=command, font=font(14, main),
                         **{"height": 36, "corner_radius": 9, **colors, **kw})


def entry(master, variable, width=100):
    return ctk.CTkEntry(master, textvariable=variable, width=width, height=36, corner_radius=9, border_width=1,
                        fg_color=FIELD, border_color=LINE, text_color=INK, font=font())


def tick(master, what, variable):
    return ctk.CTkCheckBox(master, text=what, variable=variable, font=font(13), text_color=INK, border_width=2,
                           fg_color=ACCENT, hover_color=ACCENT, checkbox_width=20, checkbox_height=20, corner_radius=5)


def menu(master, values, command, width=200, **kw):
    return ctk.CTkOptionMenu(master, values=values, command=command, width=width, height=36, corner_radius=9,
                             fg_color=FIELD, button_color=FIELD, button_hover_color=LINE, text_color=INK,
                             dropdown_fg_color=CARD, dropdown_text_color=INK, dropdown_hover_color=CHOSEN,
                             font=font(), dropdown_font=font(), dynamic_resizing=False, **kw)


def enable(part, yes):
    part.configure(state="normal" if yes else "disabled")


def show(part, yes):
    """Show or hide something that was placed with grid()."""
    part.grid() if yes else part.grid_remove()
