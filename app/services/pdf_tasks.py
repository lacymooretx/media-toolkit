"""
PDF processing Celery tasks.

Supports: merge, split, extract pages, metadata extraction.
"""

import io
import tempfile
from pathlib import Path

from celery import current_task
from pypdf import PdfReader, PdfWriter

from app.services.storage import storage_service
from app.worker import celery_app


def update_progress(stage: str, progress: int, **kwargs):
    """Update task progress for WebSocket clients."""
    current_task.update_state(
        state="PROGRESS",
        meta={"stage": stage, "progress": progress, **kwargs},
    )


@celery_app.task(bind=True, name="pdf.merge")
def merge_pdfs_task(
    self,
    source_keys: list[str],
    target_key: str,
) -> dict:
    """
    Merge multiple PDFs into a single PDF.

    Args:
        source_keys: List of S3 keys for source PDFs (in order)
        target_key: S3 key for the merged output

    Returns:
        Dict with success status, target_key, and page count
    """
    import asyncio

    async def _merge():
        update_progress("initializing", 0, total_files=len(source_keys))

        writer = PdfWriter()
        total_pages = 0

        for idx, source_key in enumerate(source_keys):
            update_progress(
                "downloading",
                int((idx / len(source_keys)) * 30),
                current_file=source_key,
                file_number=idx + 1,
                total_files=len(source_keys),
            )

            # Download source PDF
            data = await storage_service.download_file(source_key)
            reader = PdfReader(io.BytesIO(data))

            # Append all pages
            for page in reader.pages:
                writer.add_page(page)
                total_pages += 1

            update_progress(
                "merging",
                30 + int((idx / len(source_keys)) * 50),
                current_file=source_key,
                pages_added=len(reader.pages),
                total_pages=total_pages,
            )

        # Write merged PDF to buffer
        update_progress("writing", 80, total_pages=total_pages)
        output_buffer = io.BytesIO()
        writer.write(output_buffer)
        output_buffer.seek(0)
        output_size = len(output_buffer.getvalue())

        # Upload to storage
        update_progress("uploading", 90, total_pages=total_pages)
        await storage_service.upload_file(
            key=target_key,
            data=output_buffer.getvalue(),
            content_type="application/pdf",
        )

        update_progress("complete", 100, total_pages=total_pages)

        return {
            "success": True,
            "target_key": target_key,
            "total_pages": total_pages,
            "output_size": output_size,
            "files_merged": len(source_keys),
        }

    return asyncio.get_event_loop().run_until_complete(_merge())


@celery_app.task(bind=True, name="pdf.split")
def split_pdf_task(
    self,
    source_key: str,
    target_key_prefix: str,
    page_ranges: list[tuple[int, int]],
) -> dict:
    """
    Split a PDF into multiple PDFs by page ranges.

    Args:
        source_key: S3 key of source PDF
        target_key_prefix: Prefix for output files (e.g., "split/user123/job456/")
        page_ranges: List of (start, end) tuples (1-indexed, inclusive)

    Returns:
        Dict with success status and list of output files
    """
    import asyncio

    async def _split():
        update_progress("downloading", 10)

        # Download source PDF
        data = await storage_service.download_file(source_key)
        reader = PdfReader(io.BytesIO(data))
        total_pages = len(reader.pages)

        update_progress("processing", 20, total_pages=total_pages)

        outputs = []

        for idx, (start, end) in enumerate(page_ranges):
            # Validate page range (1-indexed to 0-indexed)
            start_idx = max(0, start - 1)
            end_idx = min(total_pages, end)

            if start_idx >= total_pages or start_idx >= end_idx:
                continue

            writer = PdfWriter()
            for page_num in range(start_idx, end_idx):
                writer.add_page(reader.pages[page_num])

            # Write to buffer
            output_buffer = io.BytesIO()
            writer.write(output_buffer)
            output_buffer.seek(0)
            output_size = len(output_buffer.getvalue())

            # Generate output key
            output_key = f"{target_key_prefix}pages_{start}-{end}.pdf"

            # Upload
            await storage_service.upload_file(
                key=output_key,
                data=output_buffer.getvalue(),
                content_type="application/pdf",
            )

            outputs.append({
                "key": output_key,
                "pages": f"{start}-{end}",
                "page_count": end_idx - start_idx,
                "size": output_size,
            })

            update_progress(
                "splitting",
                20 + int(((idx + 1) / len(page_ranges)) * 70),
                current_range=f"{start}-{end}",
                outputs_created=len(outputs),
            )

        update_progress("complete", 100, outputs_created=len(outputs))

        return {
            "success": True,
            "source_pages": total_pages,
            "outputs": outputs,
        }

    return asyncio.get_event_loop().run_until_complete(_split())


@celery_app.task(bind=True, name="pdf.extract")
def extract_pages_task(
    self,
    source_key: str,
    target_key: str,
    pages: list[int],
) -> dict:
    """
    Extract specific pages from a PDF into a new PDF.

    Args:
        source_key: S3 key of source PDF
        target_key: S3 key for output PDF
        pages: List of page numbers to extract (1-indexed)

    Returns:
        Dict with success status and output info
    """
    import asyncio

    async def _extract():
        update_progress("downloading", 10)

        # Download source PDF
        data = await storage_service.download_file(source_key)
        reader = PdfReader(io.BytesIO(data))
        total_pages = len(reader.pages)

        update_progress("extracting", 30, total_pages=total_pages)

        writer = PdfWriter()
        extracted_count = 0

        for page_num in pages:
            # Convert to 0-indexed
            idx = page_num - 1
            if 0 <= idx < total_pages:
                writer.add_page(reader.pages[idx])
                extracted_count += 1

        if extracted_count == 0:
            return {
                "success": False,
                "error": "No valid pages to extract",
            }

        # Write to buffer
        update_progress("writing", 70, extracted_pages=extracted_count)
        output_buffer = io.BytesIO()
        writer.write(output_buffer)
        output_buffer.seek(0)
        output_size = len(output_buffer.getvalue())

        # Upload
        update_progress("uploading", 90)
        await storage_service.upload_file(
            key=target_key,
            data=output_buffer.getvalue(),
            content_type="application/pdf",
        )

        update_progress("complete", 100)

        return {
            "success": True,
            "target_key": target_key,
            "source_pages": total_pages,
            "extracted_pages": extracted_count,
            "output_size": output_size,
        }

    return asyncio.get_event_loop().run_until_complete(_extract())


@celery_app.task(bind=True, name="pdf.metadata")
def get_pdf_metadata_task(
    self,
    source_key: str,
) -> dict:
    """
    Extract metadata from a PDF.

    Args:
        source_key: S3 key of source PDF

    Returns:
        Dict with PDF metadata
    """
    import asyncio

    async def _metadata():
        update_progress("downloading", 20)

        # Download source PDF
        data = await storage_service.download_file(source_key)
        reader = PdfReader(io.BytesIO(data))

        update_progress("extracting", 60)

        metadata = reader.metadata
        meta_dict = {}

        if metadata:
            # Extract common metadata fields
            meta_dict = {
                "title": metadata.get("/Title"),
                "author": metadata.get("/Author"),
                "subject": metadata.get("/Subject"),
                "creator": metadata.get("/Creator"),
                "producer": metadata.get("/Producer"),
                "creation_date": str(metadata.get("/CreationDate")) if metadata.get("/CreationDate") else None,
                "modification_date": str(metadata.get("/ModDate")) if metadata.get("/ModDate") else None,
            }
            # Remove None values
            meta_dict = {k: v for k, v in meta_dict.items() if v is not None}

        update_progress("complete", 100)

        return {
            "success": True,
            "source_key": source_key,
            "page_count": len(reader.pages),
            "metadata": meta_dict,
            "is_encrypted": reader.is_encrypted,
        }

    return asyncio.get_event_loop().run_until_complete(_metadata())
