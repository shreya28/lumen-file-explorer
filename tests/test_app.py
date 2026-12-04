"""
End-to-end checks for Lumen File Explorer.

Builds a throwaway folder of sample files, drives the real app window and checks
listing, search, filters, previews (photo, GIF, text, PDF, video, music), sorting,
navigation, rename and confirmed delete. Music plays at volume 0.

Run from the project folder:   python tests/test_app.py
Needs the optional libraries for the preview checks (they are skipped if missing).
"""
import os
import shutil
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import tkinter as tk                       # noqa: E402
from tkinter import messagebox, simpledialog   # noqa: E402
import lumen_explorer as L                 # noqa: E402

results = []


def check(name, cond):
    results.append((name, bool(cond)))


def skip(name):
    results.append((name + "  (skipped: library missing)", True))


def build_samples(base):
    os.makedirs(os.path.join(base, "sub"))
    with open(os.path.join(base, "notes.txt"), "w") as f:
        f.write("hello\nworld\n")
    with open(os.path.join(base, "script.py"), "w") as f:
        f.write("def hi(x):\n    # comment\n    return 'hi' + str(42)\n")
    with open(os.path.join(base, ".hidden.txt"), "w") as f:
        f.write("x")
    with open(os.path.join(base, "sub", "deep_report.txt"), "w") as f:
        f.write("deep")
    with open(os.path.join(base, "broken.pdf"), "wb") as f:
        f.write(b"%PDF-1.4 not really a pdf")
    if L.HAS_PIL:
        from PIL import Image
        Image.new("RGB", (800, 500), (120, 80, 200)).save(os.path.join(base, "photo.png"))
        frames = [Image.new("RGB", (60, 60), (i * 60, 100, 200)) for i in range(4)]
        frames[0].save(os.path.join(base, "anim.gif"), save_all=True, append_images=frames[1:],
                       duration=100, loop=0)
        pages = [Image.new("RGB", (400, 560), "white") for _ in range(2)]
        pages[0].save(os.path.join(base, "doc.pdf"), save_all=True, append_images=pages[1:])
    if L.HAS_CV2:
        import numpy as np
        import cv2
        w = cv2.VideoWriter(os.path.join(base, "clip.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 30, (320, 180))
        for i in range(60):
            fr = np.zeros((180, 320, 3), np.uint8)
            cv2.circle(fr, (20 + i * 4, 90), 20, (80, 220, 255), -1)
            w.write(fr)
        w.release()
    import wave
    import struct
    with wave.open(os.path.join(base, "tone.wav"), "wb") as wv:
        wv.setnchannels(1)
        wv.setsampwidth(2)
        wv.setframerate(22050)
        wv.writeframes(b"".join(struct.pack("<h", int(8000 * ((i // 50) % 2 * 2 - 1)))
                                for i in range(22050 * 3)))


def main():
    base = tempfile.mkdtemp(prefix="lumen_test_")
    build_samples(base)
    messagebox.askyesno = lambda *a, **k: True            # auto-answer "Are you sure?"
    root = tk.Tk()
    app = L.FileExplorer(root, base)
    app.vol.set(0)

    def names():
        return sorted(e["name"] for e in app.shown)

    def pick(name):
        app.search_var.set("")
        app.apply_filters()
        ok = app._select_path(os.path.join(base, name))
        root.update()
        return ok

    def run():
        try:
            root.update()
            visible = [n for n in os.listdir(base) if not n.startswith(".")]
            check("lists all visible items", len(app.shown) == len(visible))
            app.hidden_var.set(True); app.apply_filters()
            check("Show hidden reveals .hidden.txt", ".hidden.txt" in names())
            app.hidden_var.set(False)

            app.set_filter(".txt"); check("filter .txt", names() == ["notes.txt"])
            app.set_filter(".py"); check("filter .py", names() == ["script.py"])
            app.set_filter("Folders"); check("filter Folders", names() == ["sub"])
            app.set_filter("Music"); check("filter Music", names() == ["tone.wav"])
            app.set_filter("All")

            app.search_var.set(".py"); app.apply_filters()
            check("search by extension", names() == ["script.py"])
            app.search_var.set("NOTE"); app.apply_filters()
            check("search ignores case", names() == ["notes.txt"])
            app.search_var.set("*.t?t"); app.apply_filters()
            check("wildcard search", names() == ["notes.txt"])

            app.search_var.set("")
            app.sort_var.set("Size"); app.sort_desc = True; app.apply_filters()
            files = [e for e in app.shown if not e["is_dir"]]
            check("sort by size, biggest first", files == sorted(files, key=lambda e: -e["size"]))
            check("folders listed first", app.shown[0]["is_dir"])
            app.sort_var.set("Name"); app.sort_desc = False

            check("text preview", pick("notes.txt") and app.pv_text.winfo_ismapped())
            check("python preview coloured", pick("script.py") and app.pv_text.tag_ranges("kw"))
            check("folder preview", pick("sub") and "1 items" in app.info_vals["Details"].cget("text"))
            check("broken PDF falls back to info card", pick("broken.pdf") and app._pdf is None)

            if L.HAS_PIL:
                check("photo preview", pick("photo.png") and "800 × 500" in app.info_vals["Details"].cget("text"))
                check("GIF animates", pick("anim.gif") and len(app._gif) == 4)
            else:
                skip("photo preview"); skip("GIF animates")

            if L.HAS_PDF and L.HAS_PIL:
                check("PDF page preview", pick("doc.pdf") and app.pdf_lbl.cget("text") == "Page 1 / 2")
                app.pdf_step(1)
                check("PDF next page", app.pdf_lbl.cget("text") == "Page 2 / 2")
            else:
                skip("PDF page preview"); skip("PDF next page")

            if L.HAS_CV2 and L.HAS_PIL:
                check("video plays", pick("clip.mp4") and app._cap is not None and app._playing)
                app.toggle_play()
                check("video pauses", not app._playing)
            else:
                skip("video plays"); skip("video pauses")

            if L.HAS_AUDIO:
                ok = pick("tone.wav")
                check("music plays", ok and app._audio and app._playing)
                app.toggle_play()
                check("music pauses", not app._playing)
            else:
                skip("music plays"); skip("music pauses")

            app.recursive_var.set(True); app.search_var.set("deep"); app.apply_filters()
            for _ in range(150):
                root.update(); root.after(20)
                if app._search_cache:
                    break
            check("subfolder search", [e.get("rel") for e in app.shown] == [os.path.join("sub", "deep_report.txt")])
            app.recursive_var.set(False); app.search_var.set(""); app.apply_filters()

            simpledialog.askstring = lambda *a, **k: "renamed.txt"
            pick("notes.txt"); app.rename_selected(); root.update()
            check("rename", os.path.exists(os.path.join(base, "renamed.txt")))

            messagebox.askyesno = lambda *a, **k: False
            pick("renamed.txt"); app.delete_selected(); root.update()
            check("delete cancelled keeps file", os.path.exists(os.path.join(base, "renamed.txt")))
            messagebox.askyesno = lambda *a, **k: True
            app.delete_selected(); root.update()
            check("delete confirmed removes file", not os.path.exists(os.path.join(base, "renamed.txt")))

            if L.HAS_AUDIO:
                pick("tone.wav"); app.delete_selected(); root.update()
                check("delete while music plays", not os.path.exists(os.path.join(base, "tone.wav")))

            app.navigate(os.path.join(base, "sub")); app.go_up(); root.update()
            check("go up selects the folder you came from", app._current() and app._current()["name"] == "sub")
            app.go_back(); root.update()
            check("back button", os.path.normcase(app.cwd) == os.path.normcase(os.path.join(base, "sub")))
            app.apply_theme("Sunset"); root.update()
            check("theme switch", app.theme_name == "Sunset")
        except Exception:
            traceback.print_exc()
            results.append(("unexpected error", False))
        finally:
            app._on_close()

    root.after(500, run)
    root.mainloop()
    shutil.rmtree(base, ignore_errors=True)
    for name, ok in results:
        print("PASS" if ok else "FAIL", name)
    failed = [n for n, ok in results if not ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
