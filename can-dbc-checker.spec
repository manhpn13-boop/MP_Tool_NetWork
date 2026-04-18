# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = ['can.io.blf', 'tkinter']
hiddenimports += collect_submodules('can')
hiddenimports += collect_submodules('cantools')


a = Analysis(
    ['C:\\MP_tool\\NetWork\\src\\\\can_dbc_checker_gui.py'],
    pathex=['C:\\MP_tool\\NetWork\\.vendor', 'C:\\MP_tool\\NetWork\\src'],
    binaries=[],
    datas=[],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='can-dbc-checker',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['C:\\MP_tool\\NetWork\\assets\\brand.ico'],
)
