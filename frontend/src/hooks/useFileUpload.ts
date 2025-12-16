import { useState, useCallback } from 'react';
import { uploadApi } from '../api/client';
import type { UploadedFile } from '../types';

interface UploadProgress {
  filename: string;
  progress: number;
  status: 'pending' | 'uploading' | 'completed' | 'error';
  error?: string;
}

// Simple MD5 hash using SubtleCrypto (hex output)
async function computeMD5(blob: Blob): Promise<string> {
  const buffer = await blob.arrayBuffer();
  const hashBuffer = await crypto.subtle.digest('SHA-256', buffer);
  const hashArray = Array.from(new Uint8Array(hashBuffer));
  return hashArray.map((b) => b.toString(16).padStart(2, '0')).join('');
}

export function useFileUpload() {
  const [uploads, setUploads] = useState<Map<string, UploadProgress>>(new Map());
  const [uploadedFiles, setUploadedFiles] = useState<UploadedFile[]>([]);

  const uploadFile = useCallback(async (file: File): Promise<UploadedFile | null> => {
    const uploadId = `${file.name}-${Date.now()}`;

    setUploads((prev) =>
      new Map(prev).set(uploadId, {
        filename: file.name,
        progress: 0,
        status: 'pending',
      })
    );

    try {
      // Initialize upload session
      const session = await uploadApi.initSession(
        file.name,
        file.size,
        file.type || 'application/octet-stream'
      );

      setUploads((prev) =>
        new Map(prev).set(uploadId, {
          filename: file.name,
          progress: 0,
          status: 'uploading',
        })
      );

      // Upload chunks
      const chunkSize = session.chunk_size;
      const totalChunks = session.total_chunks;

      for (let i = 0; i < totalChunks; i++) {
        const start = i * chunkSize;
        const end = Math.min(start + chunkSize, file.size);
        const chunk = file.slice(start, end);
        const md5 = await computeMD5(chunk);

        await uploadApi.uploadChunk(session.session_id, i, chunk, md5);

        const progress = Math.round(((i + 1) / totalChunks) * 100);
        setUploads((prev) =>
          new Map(prev).set(uploadId, {
            filename: file.name,
            progress,
            status: 'uploading',
          })
        );
      }

      // Complete upload
      const result = await uploadApi.completeUpload(session.session_id);

      setUploads((prev) =>
        new Map(prev).set(uploadId, {
          filename: file.name,
          progress: 100,
          status: 'completed',
        })
      );

      setUploadedFiles((prev) => [...prev, result]);

      // Remove from progress after a short delay
      setTimeout(() => {
        setUploads((prev) => {
          const next = new Map(prev);
          next.delete(uploadId);
          return next;
        });
      }, 2000);

      return result;
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Upload failed';
      setUploads((prev) =>
        new Map(prev).set(uploadId, {
          filename: file.name,
          progress: 0,
          status: 'error',
          error: message,
        })
      );
      return null;
    }
  }, []);

  const uploadFiles = useCallback(
    async (files: File[]): Promise<UploadedFile[]> => {
      const results = await Promise.all(files.map(uploadFile));
      return results.filter((f): f is UploadedFile => f !== null);
    },
    [uploadFile]
  );

  const clearUploads = useCallback(() => {
    setUploads(new Map());
  }, []);

  const clearUploadedFiles = useCallback(() => {
    setUploadedFiles([]);
  }, []);

  return {
    uploads: Array.from(uploads.values()),
    uploadedFiles,
    uploadFile,
    uploadFiles,
    clearUploads,
    clearUploadedFiles,
    setUploadedFiles,
  };
}
