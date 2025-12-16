using System.Text.Json.Serialization;

namespace MediaToolkit.Web.Models;

public record User(
    [property: JsonPropertyName("id")] string Id,
    [property: JsonPropertyName("email")] string Email,
    [property: JsonPropertyName("name")] string Name,
    [property: JsonPropertyName("domain")] string Domain
);

public record UploadSession(
    [property: JsonPropertyName("session_id")] string SessionId,
    [property: JsonPropertyName("chunk_size")] int ChunkSize,
    [property: JsonPropertyName("total_chunks")] int TotalChunks,
    [property: JsonPropertyName("expires_at")] string ExpiresAt
);

public record UploadedFile(
    [property: JsonPropertyName("file_id")] int FileId,
    [property: JsonPropertyName("key")] string Key,
    [property: JsonPropertyName("filename")] string Filename,
    [property: JsonPropertyName("size")] long Size,
    [property: JsonPropertyName("content_type")] string ContentType,
    [property: JsonPropertyName("download_url")] string DownloadUrl
);

// File listing response from API
public record StoredFileInfo(
    [property: JsonPropertyName("id")] int Id,
    [property: JsonPropertyName("key")] string Key,
    [property: JsonPropertyName("filename")] string Filename,
    [property: JsonPropertyName("size")] long Size,
    [property: JsonPropertyName("content_type")] string ContentType,
    [property: JsonPropertyName("created_at")] string CreatedAt
);

public record FileListResponse(
    [property: JsonPropertyName("files")] List<StoredFileInfo> Files,
    [property: JsonPropertyName("total")] int Total
);

public record JobStatus(
    [property: JsonPropertyName("job_id")] string JobId,
    [property: JsonPropertyName("status")] string Status,
    [property: JsonPropertyName("progress")] int? Progress = null,
    [property: JsonPropertyName("result_key")] string? ResultKey = null,
    [property: JsonPropertyName("error")] string? Error = null,
    [property: JsonPropertyName("created_at")] string? CreatedAt = null,
    [property: JsonPropertyName("completed_at")] string? CompletedAt = null
);

// Usage analytics response from API
public record OperationCount(
    [property: JsonPropertyName("operation_type")] string OperationType,
    [property: JsonPropertyName("count")] int Count,
    [property: JsonPropertyName("total_bytes")] long? TotalBytes = null
);

public record AIUsageSummary(
    [property: JsonPropertyName("operation_type")] string OperationType,
    [property: JsonPropertyName("count")] int Count,
    [property: JsonPropertyName("total_cost_usd")] decimal TotalCostUsd,
    [property: JsonPropertyName("total_tokens")] int? TotalTokens = null
);

public record UserUsageResponse(
    [property: JsonPropertyName("user_id")] string UserId,
    [property: JsonPropertyName("period_start")] string PeriodStart,
    [property: JsonPropertyName("period_end")] string PeriodEnd,
    [property: JsonPropertyName("file_operations")] List<OperationCount> FileOperations,
    [property: JsonPropertyName("ai_operations")] List<AIUsageSummary> AiOperations,
    [property: JsonPropertyName("totals")] Dictionary<string, object> Totals
);

public record DailyUsagePoint(
    [property: JsonPropertyName("date")] string Date,
    [property: JsonPropertyName("operations")] int Operations,
    [property: JsonPropertyName("ai_cost_usd")] decimal AiCostUsd,
    [property: JsonPropertyName("bytes_processed")] long BytesProcessed
);

public record UsageTrendResponse(
    [property: JsonPropertyName("period_start")] string PeriodStart,
    [property: JsonPropertyName("period_end")] string PeriodEnd,
    [property: JsonPropertyName("data_points")] List<DailyUsagePoint> DataPoints
);

// Simplified stats for dashboard display
public record UsageStats(
    [property: JsonPropertyName("total_operations")] int TotalOperations,
    [property: JsonPropertyName("ai_operations")] int AiOperations,
    [property: JsonPropertyName("ai_cost_usd")] string AiCostUsd,
    [property: JsonPropertyName("storage_bytes")] long StorageBytes,
    [property: JsonPropertyName("period_start")] string PeriodStart,
    [property: JsonPropertyName("period_end")] string PeriodEnd
);

public record UsageTrend(
    [property: JsonPropertyName("date")] string Date,
    [property: JsonPropertyName("operations")] int Operations,
    [property: JsonPropertyName("ai_operations")] int AiOperations,
    [property: JsonPropertyName("ai_cost")] decimal AiCost
);

public record ImageFormatsResponse([property: JsonPropertyName("formats")] string[] Formats);

public record VideoFormatsResponse(
    [property: JsonPropertyName("audio_formats")] string[] AudioFormats,
    [property: JsonPropertyName("compression_presets")] string[] CompressionPresets
);

public record AiOptionsResponse(
    [property: JsonPropertyName("styles")] string[] Styles,
    [property: JsonPropertyName("aspect_ratios")] string[] AspectRatios,
    [property: JsonPropertyName("api_available")] bool ApiAvailable
);

public record DownloadUrlResponse(
    [property: JsonPropertyName("download_url")] string Url
);

public record InitUploadRequest(
    [property: JsonPropertyName("filename")] string Filename,
    [property: JsonPropertyName("total_size")] long TotalSize,
    [property: JsonPropertyName("content_type")] string ContentType
);

public record ImageConvertRequest(
    [property: JsonPropertyName("source_key")] string SourceKey,
    [property: JsonPropertyName("output_format")] string OutputFormat,
    [property: JsonPropertyName("quality")] int? Quality = null,
    [property: JsonPropertyName("resize_width")] int? ResizeWidth = null,
    [property: JsonPropertyName("resize_height")] int? ResizeHeight = null,
    [property: JsonPropertyName("svg_threshold")] int? SvgThreshold = null,
    [property: JsonPropertyName("svg_turdsize")] int? SvgTurdsize = null
);

public record PdfMergeRequest(
    [property: JsonPropertyName("source_keys")] string[] SourceKeys
);

public record PdfSplitRequest(
    [property: JsonPropertyName("source_key")] string SourceKey,
    [property: JsonPropertyName("page_ranges")] List<int[]> PageRanges
);

public record VideoExtractAudioRequest(
    [property: JsonPropertyName("source_key")] string SourceKey,
    [property: JsonPropertyName("audio_format")] string AudioFormat,
    string? Bitrate = null
);

public record VideoSplitRequest(
    [property: JsonPropertyName("source_key")] string SourceKey,
    [property: JsonPropertyName("num_parts")] int NumParts
);

public record VideoCompressRequest(
    [property: JsonPropertyName("source_key")] string SourceKey,
    string? Preset = null,
    [property: JsonPropertyName("target_size_mb")] int? TargetSizeMb = null,
    string? Resolution = null
);

public record AiGenerateRequest(
    string Prompt,
    string? Style = null,
    [property: JsonPropertyName("aspect_ratio")] string? AspectRatio = null
);

public record AiEditRequest(
    [property: JsonPropertyName("source_key")] string SourceKey,
    [property: JsonPropertyName("edit_prompt")] string EditPrompt
);

public record AiRemoveBackgroundRequest(
    [property: JsonPropertyName("source_key")] string SourceKey
);

public record AiDescribeRequest(
    [property: JsonPropertyName("source_key")] string SourceKey
);

// Feedback
public record FeedbackRequest(
    [property: JsonPropertyName("title")] string Title,
    [property: JsonPropertyName("description")] string Description,
    [property: JsonPropertyName("feedback_type")] string FeedbackType
);

public record FeedbackResponse(
    [property: JsonPropertyName("success")] bool Success,
    [property: JsonPropertyName("issue_number")] int? IssueNumber,
    [property: JsonPropertyName("issue_url")] string? IssueUrl,
    [property: JsonPropertyName("message")] string Message
);

public record FeedbackEnabledResponse(
    [property: JsonPropertyName("enabled")] bool Enabled
);
