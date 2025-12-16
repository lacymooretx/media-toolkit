import axios from 'axios';
import type {
  User,
  UploadSession,
  UploadedFile,
  JobStatus,
  UsageStats,
  UsageTrend,
  ImageConversionOptions,
  PDFMergeOptions,
  PDFSplitOptions,
  VideoExtractAudioOptions,
  VideoSplitOptions,
  VideoCompressOptions,
  AIGenerateOptions,
  AIEditOptions,
  AIDescribeOptions,
} from '../types';

const api = axios.create({
  baseURL: '',
  withCredentials: true,
});

// Auth
export const authApi = {
  getMe: async (): Promise<User> => {
    const response = await api.get('/auth/me');
    return response.data;
  },
  login: () => {
    window.location.href = '/auth/login';
  },
  logout: async () => {
    await api.post('/auth/logout');
    window.location.href = '/';
  },
};

// Uploads
export const uploadApi = {
  initSession: async (
    filename: string,
    fileSize: number,
    contentType: string
  ): Promise<UploadSession> => {
    const response = await api.post('/api/v1/uploads/init', {
      filename,
      file_size: fileSize,
      content_type: contentType,
    });
    return response.data;
  },

  uploadChunk: async (
    sessionId: string,
    chunkIndex: number,
    chunk: Blob,
    md5: string
  ): Promise<void> => {
    const formData = new FormData();
    formData.append('chunk', chunk);
    formData.append('chunk_index', String(chunkIndex));
    formData.append('md5', md5);
    await api.post(`/api/v1/uploads/${sessionId}/chunk`, formData);
  },

  completeUpload: async (sessionId: string): Promise<UploadedFile> => {
    const response = await api.post(`/api/v1/uploads/${sessionId}/complete`);
    return response.data;
  },

  getStatus: async (sessionId: string): Promise<UploadSession> => {
    const response = await api.get(`/api/v1/uploads/${sessionId}/status`);
    return response.data;
  },

  listFiles: async (): Promise<UploadedFile[]> => {
    const response = await api.get('/api/v1/uploads/files');
    return response.data;
  },

  deleteFile: async (fileKey: string): Promise<void> => {
    await api.delete(`/api/v1/uploads/files/${encodeURIComponent(fileKey)}`);
  },

  getDownloadUrl: async (fileKey: string): Promise<string> => {
    const response = await api.get(
      `/api/v1/uploads/files/${encodeURIComponent(fileKey)}/download`
    );
    return response.data.url;
  },
};

// Images
export const imageApi = {
  getFormats: async (): Promise<string[]> => {
    const response = await api.get('/api/v1/images/formats');
    return response.data.formats;
  },

  convert: async (options: ImageConversionOptions & { file_key: string }): Promise<JobStatus> => {
    const response = await api.post('/api/v1/images/convert', options);
    return response.data;
  },

  convertBatch: async (
    files: Array<ImageConversionOptions & { file_key: string }>
  ): Promise<JobStatus[]> => {
    const response = await api.post('/api/v1/images/convert/batch', { files });
    return response.data.jobs;
  },

  getJobStatus: async (jobId: string): Promise<JobStatus> => {
    const response = await api.get(`/api/v1/images/jobs/${jobId}`);
    return response.data;
  },

  downloadResult: async (jobId: string): Promise<string> => {
    const response = await api.get(`/api/v1/images/jobs/${jobId}/download`);
    return response.data.url;
  },
};

// PDFs
export const pdfApi = {
  merge: async (options: PDFMergeOptions): Promise<JobStatus> => {
    const response = await api.post('/api/v1/pdfs/merge', options);
    return response.data;
  },

  split: async (options: PDFSplitOptions): Promise<JobStatus> => {
    const response = await api.post('/api/v1/pdfs/split', options);
    return response.data;
  },

  extract: async (fileKey: string, pages: number[]): Promise<JobStatus> => {
    const response = await api.post('/api/v1/pdfs/extract', {
      file_key: fileKey,
      pages,
    });
    return response.data;
  },

  getMetadata: async (fileKey: string): Promise<Record<string, unknown>> => {
    const response = await api.post('/api/v1/pdfs/metadata', { file_key: fileKey });
    return response.data;
  },

  getJobStatus: async (jobId: string): Promise<JobStatus> => {
    const response = await api.get(`/api/v1/pdfs/jobs/${jobId}`);
    return response.data;
  },

  downloadResult: async (jobId: string): Promise<string> => {
    const response = await api.get(`/api/v1/pdfs/jobs/${jobId}/download`);
    return response.data.url;
  },
};

// Videos
export const videoApi = {
  getFormats: async (): Promise<{ audio_formats: string[]; compression_presets: string[] }> => {
    const response = await api.get('/api/v1/videos/formats');
    return response.data;
  },

  extractAudio: async (options: VideoExtractAudioOptions): Promise<JobStatus> => {
    const response = await api.post('/api/v1/videos/extract-audio', options);
    return response.data;
  },

  split: async (options: VideoSplitOptions): Promise<JobStatus> => {
    const response = await api.post('/api/v1/videos/split', options);
    return response.data;
  },

  compress: async (options: VideoCompressOptions): Promise<JobStatus> => {
    const response = await api.post('/api/v1/videos/compress', options);
    return response.data;
  },

  getInfo: async (fileKey: string): Promise<Record<string, unknown>> => {
    const response = await api.post('/api/v1/videos/info', { file_key: fileKey });
    return response.data;
  },

  getJobStatus: async (jobId: string): Promise<JobStatus> => {
    const response = await api.get(`/api/v1/videos/jobs/${jobId}`);
    return response.data;
  },

  downloadResult: async (jobId: string): Promise<string> => {
    const response = await api.get(`/api/v1/videos/jobs/${jobId}/download`);
    return response.data.url;
  },
};

// AI
export const aiApi = {
  getOptions: async (): Promise<{
    styles: string[];
    aspect_ratios: string[];
    api_available: boolean;
  }> => {
    const response = await api.get('/api/v1/ai/options');
    return response.data;
  },

  generate: async (options: AIGenerateOptions): Promise<JobStatus> => {
    const response = await api.post('/api/v1/ai/generate', options);
    return response.data;
  },

  edit: async (options: AIEditOptions): Promise<JobStatus> => {
    const response = await api.post('/api/v1/ai/edit', options);
    return response.data;
  },

  removeBackground: async (fileKey: string): Promise<JobStatus> => {
    const response = await api.post('/api/v1/ai/remove-background', { file_key: fileKey });
    return response.data;
  },

  describe: async (options: AIDescribeOptions): Promise<JobStatus> => {
    const response = await api.post('/api/v1/ai/describe', options);
    return response.data;
  },

  getJobStatus: async (jobId: string): Promise<JobStatus> => {
    const response = await api.get(`/api/v1/ai/jobs/${jobId}`);
    return response.data;
  },

  downloadResult: async (jobId: string): Promise<string> => {
    const response = await api.get(`/api/v1/ai/jobs/${jobId}/download`);
    return response.data.url;
  },
};

// Analytics
export const analyticsApi = {
  getUsage: async (
    startDate?: string,
    endDate?: string
  ): Promise<UsageStats> => {
    const params = new URLSearchParams();
    if (startDate) params.append('start_date', startDate);
    if (endDate) params.append('end_date', endDate);
    const response = await api.get(`/api/v1/analytics/usage/me?${params}`);
    return response.data;
  },

  getTrends: async (days?: number): Promise<UsageTrend[]> => {
    const params = days ? `?days=${days}` : '';
    const response = await api.get(`/api/v1/analytics/trends/me${params}`);
    return response.data.trends;
  },

  exportData: async (format: 'csv' | 'json'): Promise<Blob> => {
    const response = await api.get(`/api/v1/analytics/export/me?format=${format}`, {
      responseType: 'blob',
    });
    return response.data;
  },
};

export default api;
