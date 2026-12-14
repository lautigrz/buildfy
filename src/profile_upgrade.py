"""CLI y helpers para migrar perfiles JSON de v1 a v2."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from src.profile_normalizer import upgrade_profile_to_v2
from src.schema import Profile


def _serialize_profile(profile: Profile) -> str:
    payload = profile.model_dump(mode="json", exclude_none=True)
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def _load_and_upgrade(input_path: Path) -> tuple[str, Profile]:
    path = Path(input_path)
    if not path.is_file():
        raise FileNotFoundError(f"No existe el perfil: {path}")
    raw_text = path.read_text(encoding="utf-8")
    profile = Profile.model_validate_json(raw_text)
    upgraded = upgrade_profile_to_v2(profile)
    validated = Profile.model_validate(upgraded.model_dump())
    return raw_text, validated


def _skill_stats(profile: Profile) -> tuple[int, int, int]:
    total = len(profile.skill_entries)
    proven = sum(1 for skill in profile.skill_entries if skill.proficiency == "proven")
    unspecified = sum(
        1 for skill in profile.skill_entries if skill.proficiency == "unspecified"
    )
    return total, proven, unspecified


def upgrade_profile_file(
    input_path: Path,
    output_path: Path | None = None,
    *,
    in_place: bool = False,
) -> tuple[Profile, Path | None]:
    """Carga un perfil v1/v2, lo normaliza a v2 y opcionalmente lo escribe en disco."""
    if output_path is not None and in_place:
        raise ValueError("No se puede combinar output_path con in_place=True.")

    _, validated = _load_and_upgrade(input_path)
    target: Path | None = None
    if in_place:
        target = Path(input_path)
    elif output_path is not None:
        target = Path(output_path)

    if target is not None:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(_serialize_profile(validated), encoding="utf-8", newline="\n")

    return validated, target


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="buildfy profile-upgrade",
        description="Migra un perfil JSON v1 al formato v2 con IDs estables y evidencias.",
    )
    parser.add_argument(
        "input",
        type=Path,
        help="Archivo JSON del perfil de entrada.",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "-o",
        "--out",
        type=Path,
        default=None,
        help="Ruta del archivo JSON v2 de salida.",
    )
    mode_group.add_argument(
        "--in-place",
        action="store_true",
        help="Sobrescribe el archivo de entrada con el perfil migrado a v2.",
    )
    mode_group.add_argument(
        "--check",
        action="store_true",
        help="Verifica si el archivo ya coincide con el JSON v2 canónico sin modificarlo.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(list(argv) if argv is not None else None)

    try:
        if args.check:
            raw_text, validated = _load_and_upgrade(args.input)
            canonical = _serialize_profile(validated)
            total, proven, unspecified = _skill_stats(validated)
            if raw_text == canonical:
                print(
                    f"Perfil v2 al día: {args.input} "
                    f"(skills: {total}, proven: {proven}, unspecified: {unspecified})."
                )
                return 0
            print(
                f"El perfil requiere migración a v2: {args.input} "
                f"(skills: {total}, proven: {proven}, unspecified: {unspecified})."
            )
            return 1

        validated, written_path = upgrade_profile_file(
            args.input,
            args.out,
            in_place=args.in_place,
        )
    except (FileNotFoundError, ValidationError, OSError, ValueError) as exc:
        print(f"Error al migrar perfil: {exc}", file=sys.stderr)
        return 1

    total, proven, unspecified = _skill_stats(validated)
    if written_path is not None:
        print(
            f"Perfil migrado a v2 en {written_path} "
            f"(skills: {total}, proven: {proven}, unspecified: {unspecified})."
        )
    else:
        sys.stdout.write(_serialize_profile(validated))
        print(
            f"Perfil migrado a v2 "
            f"(skills: {total}, proven: {proven}, unspecified: {unspecified}).",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
