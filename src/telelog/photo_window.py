"""Optional graphical viewer. Tk runs in its own process, separate from Textual."""

import sys
import tkinter as tk

from PIL import Image, ImageOps, ImageTk


def show(root, path, position):
    root.withdraw()
    root.title(f"TeleLog · {position}")
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
    width = min(image.width, 1200, int(root.winfo_screenwidth() * 0.85))
    height = min(image.height, 850, int(root.winfo_screenheight() * 0.8))
    x = max(
        0, min(root.winfo_pointerx() - width // 2, root.winfo_screenwidth() - width)
    )
    y = max(
        0,
        min(
            root.winfo_pointery() - height // 2, root.winfo_screenheight() - height - 60
        ),
    )
    root.geometry(f"{width}x{height}+{x}+{y}")
    panel = tk.Label(root, bg="black", borderwidth=0)
    panel.pack(fill="both", expand=True)

    def resize(event):
        size = (max(1, event.width), max(1, event.height))
        scaled = ImageOps.contain(image, size, Image.Resampling.LANCZOS)
        panel.photo = ImageTk.PhotoImage(scaled)
        panel.configure(image=panel.photo)

    panel.bind("<Configure>", resize)
    result = 0

    def finish(code):
        nonlocal result
        result = code
        root.destroy()

    for key, code in (("Escape", 0), ("Return", 0), ("Left", 10), ("Right", 11)):
        root.bind(f"<{key}>", lambda _, code=code: finish(code))
    root.deiconify()
    root.mainloop()
    return result


if __name__ == "__main__":
    sys.exit(show(tk.Tk(), sys.argv[1], sys.argv[2]))
