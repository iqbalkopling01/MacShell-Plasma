#!/usr/bin/env python3
"""Validate bundled shader serialization and GLES targets with optional PySide6.

This does not create a renderer, compile GPU driver code, or measure performance.
"""
from pathlib import Path

from PySide6.QtCore import QByteArray, qVersion
from PySide6.QtGui import QShader, QShaderVersion


def main() -> int:
    root = Path(__file__).resolve().parent.parent / "MacShell"
    shaders = sorted(root.glob("*.qsb"))
    failures = []
    print("QShader deserialization with Qt " + qVersion())
    if not shaders:
        print("FAIL: No shader bundles found.")
        return 1
    for path in shaders:
        shader = QShader.fromSerialized(QByteArray(path.read_bytes()))
        keys = shader.availableShaders()
        gles = [key for key in keys if key.source() == QShader.Source.GlslShader
                and key.sourceVersion().flags() & QShaderVersion.Flag.GlslEs]
        nonempty = all(bytes(shader.shader(key).shader()) for key in keys)
        ok = shader.isValid() and bool(gles) and nonempty
        print(("PASS" if ok else "FAIL") + ": " + path.name
              + "; targets=" + str(len(keys))
              + "; GLSL ES=" + ",".join(str(key.sourceVersion().version()) for key in gles)
              + "; every target nonempty=" + str(nonempty))
        if not ok:
            failures.append(path.name)
    print("GPU driver compilation and rendering were not tested.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
