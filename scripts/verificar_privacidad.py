"""Contrasta secretos locales conocidos con archivos versionables y el build, sin mostrarlos."""

import argparse
import base64
import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    # Este control necesita el .env real mediante uv --env-file; no usa las
    # claves sintéticas de settings.test, que sí pertenecen a las pruebas.
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.development"
    import django

    django.setup()
    from django.conf import settings

    values = [
        settings.SECRET_KEY,
        settings.DATABASES["default"]["PASSWORD"],
        os.environ.get("POSTGRES_TEST_PASSWORD"),
        settings.EMAIL_HOST_PASSWORD,
        settings.IDENTITY_LIMITS_SECRET,
        *settings.EMAIL_CONFIRMATION_SIGNING_KEYS.values(),
        *settings.PASSWORD_RESET_SIGNING_KEYS.values(),
    ]
    values = {value for value in values if type(value) is str and value}
    patterns = set()
    for value in values:
        patterns.update(
            part.encode("utf-8")
            for part in (
                value,
                json.dumps(value, ensure_ascii=True)[1:-1],
                quote(value, safe=""),
                base64.b64encode(value.encode("utf-8")).decode("ascii"),
            )
        )
    names = (
        subprocess.check_output(
            [
                "git",
                "-c",
                f"safe.directory={ROOT.as_posix()}",
                "ls-files",
                "-z",
                "--cached",
                "--others",
                "--exclude-standard",
            ],
            cwd=ROOT,
        )
        .decode("utf-8")
        .split("\0")
    )
    tracked = {ROOT / name for name in names if name}
    compiled = {p for p in (ROOT / "frontend/dist").rglob("*") if p.is_file()}
    if not compiled:
        raise ValueError("El build debe existir antes de ejecutar este control.")
    findings = []
    for file in sorted(tracked | compiled):
        content = file.read_bytes()
        if any(pattern in content for pattern in patterns):
            findings.append(file.relative_to(ROOT).as_posix())
    report = {
        "versionables": len(tracked),
        "compilados": len(compiled),
        "valores_contrastados": len(values),
        "formas": ["texto", "escape JSON", "porcentaje URL", "base64"],
        "coincidencias": findings,
        "limites": "Solo valores privados configurados en esta instalación y esas cuatro representaciones; no prueba ausencia de otros secretos o codificaciones.",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "versionables": len(tracked),
                "compilados": len(compiled),
                "coincidencias": len(findings),
            }
        )
    )
    return bool(findings)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception:
        raise SystemExit(
            "No se completó el control de privacidad; no se muestran valores locales."
        ) from None
