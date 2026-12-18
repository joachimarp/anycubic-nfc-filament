# -*- mode: python ; coding: utf-8 -*-
# Build with:  pyinstaller AnycubicNFCApp.spec
# Result: dist/AnycubicNFCApp.exe (opens its own window, no console)

a = Analysis(
    ['run.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('anycubic_nfc_app/templates', 'anycubic_nfc_app/templates'),
        ('anycubic_nfc_app/static', 'anycubic_nfc_app/static'),
    ],
    hiddenimports=[
        'engineio.async_drivers.threading',
        'simple_websocket',
        'clr',
        'keyring.backends.Windows',
        'webview.platforms.winforms',
        'webview.platforms.edgechromium',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['eventlet', 'tkinter'],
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
    name='AnycubicNFCApp',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='anycubic_nfc_app/static/images/favicon/favicon.ico',
)
