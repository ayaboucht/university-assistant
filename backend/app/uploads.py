"""Validation et stockage local des fichiers documentaires."""

from codecs import BOM_UTF16_BE, BOM_UTF16_LE
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial
from hashlib import sha256
from http import HTTPStatus
from itertools import chain
from logging import getLogger
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile
from typing import BinaryIO

from fastapi import UploadFile

from .errors import ApiError
from .models.document import SHA256_HEX_LENGTH

COPY_CHUNK_BYTES = 1024 * 1024
PDF_EXTENSION = ".pdf"
TEXT_EXTENSION = ".txt"
PDF_HEADER_WINDOW = 1024
PDF_HEADER = b"%PDF-"

logger = getLogger(__name__)


@dataclass(frozen=True)
class StagedUpload:
    """Fichier temporaire validé et identifié par son empreinte."""

    path: Path
    filename: str
    extension: str
    sha256: str

    def store(self) -> None:
        """Publie le fichier au chemin calculé à partir de son empreinte."""
        self.path.replace(self.path.with_name(f"{self.sha256}{self.extension}"))


@contextmanager
def stage_document_removal(
    upload_dir: Path, filename: str, fingerprint: str
) -> Iterator[None]:
    """Met le fichier de côté jusqu’à la validation de sa suppression en base."""
    extension = PurePosixPath(filename).suffix.lower()
    if (
        extension not in {PDF_EXTENSION, TEXT_EXTENSION}
        or len(fingerprint) != SHA256_HEX_LENGTH
        or any(char not in "0123456789abcdef" for char in fingerprint)
    ):
        yield
        return

    source = upload_dir / f"{fingerprint}{extension}"
    backup: Path | None = None
    try:
        if source.exists() or source.is_symlink():
            with NamedTemporaryFile(
                dir=upload_dir, prefix=".delete-", delete=False
            ) as temporary_file:
                backup = Path(temporary_file.name)
            try:
                source.replace(backup)
            except OSError:
                backup.unlink(missing_ok=True)
                backup = None
                raise
        try:
            yield
        except BaseException:
            if backup is not None:
                backup.replace(source)
            raise
        else:
            if backup is not None:
                try:
                    backup.unlink(missing_ok=True)
                except OSError:
                    logger.warning(
                        "Le fichier documentaire supprimé reste en attente de nettoyage."
                    )
    except OSError as error:
        raise ApiError(
            HTTPStatus.SERVICE_UNAVAILABLE,
            "Le stockage des documents est indisponible.",
            "DOCUMENT_STORAGE_UNAVAILABLE",
        ) from error


def unsupported_document(detail: str) -> ApiError:
    """Signale un fichier dont le type ne correspond pas aux formats acceptés."""
    return ApiError(
        HTTPStatus.UNSUPPORTED_MEDIA_TYPE, detail, "DOCUMENT_TYPE_UNSUPPORTED"
    )


def document_filename(upload: UploadFile) -> tuple[str, str]:
    """Lit le nom affiché et vérifie que l’extension est autorisée."""
    filename = PurePosixPath((upload.filename or "").replace("\\", "/")).name.strip()
    extension = PurePosixPath(filename).suffix.lower()
    if "\x00" in filename or extension not in {PDF_EXTENSION, TEXT_EXTENSION}:
        raise unsupported_document("Seuls les fichiers PDF et TXT sont acceptés.")
    return filename, extension


def copy_document(source: BinaryIO, destination: BinaryIO, extension: str) -> str:
    """Copie le document par blocs et calcule son empreinte."""
    chunks = iter(partial(source.read, COPY_CHUNK_BYTES), b"")
    first = next(chunks, b"")
    if not first:
        raise ApiError(
            HTTPStatus.UNPROCESSABLE_ENTITY, "Le fichier est vide.", "DOCUMENT_EMPTY"
        )
    if extension == PDF_EXTENSION and PDF_HEADER not in first[:PDF_HEADER_WINDOW]:
        raise unsupported_document("Le fichier ne contient pas d’en-tête PDF valide.")

    check_text = extension == TEXT_EXTENSION and not first.startswith(
        (BOM_UTF16_LE, BOM_UTF16_BE)
    )
    fingerprint = sha256()
    for block in chain((first,), chunks):
        if check_text and b"\x00" in block:
            raise unsupported_document("Le fichier TXT contient des données binaires.")
        fingerprint.update(block)
        destination.write(block)
    return fingerprint.hexdigest()


@contextmanager
def stage_document(upload: UploadFile, upload_dir: Path) -> Iterator[StagedUpload]:
    """Prépare le fichier dans son répertoire final et retire le brouillon en sortie."""
    filename, extension = document_filename(upload)
    temporary_path = None
    try:
        upload_dir.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            mode="wb", dir=upload_dir, prefix=".upload-", delete=False
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            fingerprint = copy_document(upload.file, temporary_file, extension)
        yield StagedUpload(temporary_path, filename, extension, fingerprint)
    except OSError as error:
        raise ApiError(
            HTTPStatus.SERVICE_UNAVAILABLE,
            "Le stockage des documents est indisponible.",
            "DOCUMENT_STORAGE_UNAVAILABLE",
        ) from error
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
