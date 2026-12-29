"""Build and verify the final blind project archive."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib
import cv2

ROOT = Path('/home/user')
PROJ = ROOT / 'blind_project'
OUT = PROJ / 'blind_project_package.zip'

files = [
    PROJ / 'blind_jury_cycles.mp4',
    PROJ / 'blind_jury_poster.png',
    PROJ / 'automatic_blind.ino',
    PROJ / 'CALCULATIONS.md',
    PROJ / 'JURY_QUESTIONS.md',
    PROJ / 'PROJECT_PLAN.md',
    PROJ / 'assembly_3d.obj',
    PROJ / 'assembly_3d.mtl',
    ROOT / 'models.md',
    PROJ / 'blender_cycles.py',
    PROJ / 'make_jury_video.py',
    PROJ / 'realistic_scene.py',
    PROJ / 'export_obj.py',
    PROJ / 'arduino_stub' / 'Arduino.h',
    PROJ / 'arduino_stub' / 'EEPROM.h',
    PROJ / 'cycles_wound.png',
    PROJ / 'cycles_lowered.png',
    PROJ / 'cycles_adapter.png',
    PROJ / 'cycles_motor.png',
    PROJ / 'cycles_fabric.png',
    PROJ / 'cycles_fabric_end.png',
    PROJ / 'cycles_electronics.png',
    PROJ / 'cycles_usb.png',
    PROJ / 'cycles_final.png',
]
for p in files:
    if not p.exists():
        raise FileNotFoundError(p)

manifest = ['# Final blind project manifest', '']
for p in files:
    data = p.read_bytes()
    manifest.append(f'{p.name}\t{len(data)} bytes\tsha256={hashlib.sha256(data).hexdigest()}')
manifest_path = PROJ / 'PACKAGE_MANIFEST.txt'
manifest_path.write_text('\n'.join(manifest) + '\n', encoding='utf-8')
files.append(manifest_path)

with ZipFile(OUT, 'w', ZIP_DEFLATED) as z:
    for p in files:
        if p == ROOT / 'models.md':
            arcname = 'models.md'
        elif p.parent == PROJ / 'arduino_stub':
            arcname = 'arduino_stub/' + p.name
        else:
            arcname = p.name
        z.write(p, arcname)
with ZipFile(OUT) as z:
    bad = z.testzip()
    if bad:
        raise RuntimeError('ZIP CRC failure: ' + bad)
    print('ZIP entries:', len(z.infolist()))
    for info in z.infolist():
        print(info.filename, info.file_size)

cap = cv2.VideoCapture(str(PROJ / 'blind_jury_cycles.mp4'))
if not cap.isOpened():
    raise RuntimeError('Could not open final MP4')
print('VIDEO:', int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), 'x', int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
      cap.get(cv2.CAP_PROP_FPS), 'fps', int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), 'frames')
cap.release()
print('ZIP bytes:', OUT.stat().st_size)
