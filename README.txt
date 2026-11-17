LUMEN FILE EXPLORER
===================
A Tkinter file explorer with search, filters, live photo/video preview, music playback,
safe delete (asks first) and animated gradient themes.

FILES
  lumen_explorer.py   the app
  make_samples.py     creates a "Sample Media" folder of demo photos, videos, music and documents
  requirements.txt    optional extra libraries

HOW TO RUN
  1. Install Python 3 (Tkinter is included).
  2. Optional, once:   python -m pip install pillow opencv-python send2trash pygame-ce pypdfium2
       pillow        -> photo previews
       opencv-python -> live video preview
       send2trash    -> deleted files go to the Recycle Bin
       pygame-ce     -> play music (MP3, WAV, OGG, FLAC)
       pypdfium2     -> see PDF pages, turn pages with Prev / Next
  3. Optional, once:   python make_samples.py      (about 3 minutes; needs step 2)
  4. Start the app:    python lumen_explorer.py

  Run these commands from inside this folder.

KEYBOARD
  Ctrl+F search   Ctrl+L path bar   F5 refresh   Enter open   Delete delete
  F2 rename       Space play/pause video/music   Alt+Left/Right back/forward
  Left/Right or mouse wheel: turn PDF pages
