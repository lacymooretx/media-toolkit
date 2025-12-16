export interface User {
  id: string;
  email: string;
  name: string;
  domain: string;
}

export interface AuthState {
  user: User | null;
  isLoading: boolean;
  isAuthenticated: boolean;
}

export interface UploadSession {
  session_id: string;
  filename: string;
  total_size: number;
  chunk_size: number;
  total_chunks: number;
  uploaded_chunks: number[];
  created_at: string;
  expires_at: string;
}

export interface UploadedFile {
  key: string;
  filename: string;
  size: number;
  content_type: string;
  uploaded_at: string;
}

export interface JobStatus {
  job_id: string;
  status: 'pending' | 'processing' | 'completed' | 'failed';
  progress?: number;
  result_key?: string;
  error?: string;
  created_at?: string;
  completed_at?: string;
}

export interface ConversionResult {
  original_key: string;
  converted_key: string;
  original_format: string;
  target_format: string;
  original_size: number;
  converted_size: number;
}

export interface ImageConversionOptions {
  target_format: string;
  quality?: number;
  resize_width?: number;
  resize_height?: number;
}

export interface PDFMergeOptions {
  file_keys: string[];
}

export interface PDFSplitOptions {
  file_key: string;
  ranges: string; // e.g., "1-5,8,10-12"
}

export interface VideoExtractAudioOptions {
  file_key: string;
  format: 'mp3' | 'aac' | 'wav' | 'flac' | 'ogg';
  bitrate?: string;
}

export interface VideoSplitOptions {
  file_key: string;
  parts: number;
}

export interface VideoCompressOptions {
  file_key: string;
  preset?: string;
  target_size_mb?: number;
  resolution?: string;
}

export interface AIGenerateOptions {
  prompt: string;
  style?: string;
  aspect_ratio?: string;
}

export interface AIEditOptions {
  file_key: string;
  prompt: string;
}

export interface AIDescribeOptions {
  file_key: string;
}

export interface UsageStats {
  total_operations: number;
  ai_operations: number;
  ai_cost_usd: string;
  storage_bytes: number;
  period_start: string;
  period_end: string;
}

export interface UsageTrend {
  date: string;
  operations: number;
  ai_operations: number;
  ai_cost: number;
}

export type ImageFormat = 'png' | 'jpg' | 'jpeg' | 'webp' | 'gif' | 'bmp' | 'tiff' | 'heic';
export type AudioFormat = 'mp3' | 'aac' | 'wav' | 'flac' | 'ogg';
export type AIStyle = 'photorealistic' | 'digital_art' | 'oil_painting' | 'watercolor' | 'sketch' | 'anime' | '3d_render' | 'pixel_art' | 'minimalist' | 'vintage';
export type AspectRatio = 'square' | 'landscape' | 'portrait' | 'wide' | 'tall';
