using System.Net.Http.Json;
using MediaToolkit.Web.Models;

namespace MediaToolkit.Web.Services;

public class ApiService
{
    private readonly HttpClient _http;

    public ApiService(HttpClient http)
    {
        _http = http;
    }

    // Auth
    public async Task<User?> GetCurrentUserAsync()
    {
        try
        {
            return await _http.GetFromJsonAsync<User>("/auth/me");
        }
        catch (HttpRequestException)
        {
            return null;
        }
    }

    public void Login()
    {
        // Redirect to login endpoint - handled by navigation
    }

    public async Task LogoutAsync()
    {
        await _http.PostAsync("/auth/logout", null);
    }

    // Uploads
    public async Task<UploadSession> InitUploadAsync(string filename, long fileSize, string contentType)
    {
        var request = new InitUploadRequest(filename, fileSize, contentType);
        var response = await _http.PostAsJsonAsync("/api/v1/uploads/init", request);
        response.EnsureSuccessStatusCode();
        return (await response.Content.ReadFromJsonAsync<UploadSession>())!;
    }

    public async Task UploadChunkAsync(string sessionId, int chunkIndex, byte[] chunk, string md5)
    {
        // API uses 1-based chunk numbers
        int chunkNumber = chunkIndex + 1;

        using var content = new MultipartFormDataContent();
        content.Add(new ByteArrayContent(chunk), "chunk", "chunk.bin");
        content.Add(new StringContent(md5), "md5");

        var response = await _http.PostAsync($"/api/v1/uploads/{sessionId}/chunks/{chunkNumber}", content);
        response.EnsureSuccessStatusCode();
    }

    public async Task<UploadedFile> CompleteUploadAsync(string sessionId)
    {
        var response = await _http.PostAsync($"/api/v1/uploads/{sessionId}/complete", null);
        response.EnsureSuccessStatusCode();
        return (await response.Content.ReadFromJsonAsync<UploadedFile>())!;
    }

    public async Task<List<StoredFileInfo>> ListFilesAsync()
    {
        var response = await _http.GetFromJsonAsync<FileListResponse>("/api/v1/uploads/files");
        return response?.Files ?? new();
    }

    public async Task DeleteFileAsync(string fileKey)
    {
        await _http.DeleteAsync($"/api/v1/uploads/files/{Uri.EscapeDataString(fileKey)}");
    }

    public async Task<string> GetDownloadUrlAsync(string fileKey)
    {
        var response = await _http.GetFromJsonAsync<DownloadUrlResponse>(
            $"/api/v1/uploads/files/{Uri.EscapeDataString(fileKey)}/download");
        return response?.Url ?? "";
    }

    // Images
    public async Task<string[]> GetImageFormatsAsync()
    {
        var response = await _http.GetFromJsonAsync<ImageFormatsResponse>("/api/v1/images/formats");
        return response?.Formats ?? Array.Empty<string>();
    }

    public async Task<JobStatus> ConvertImageAsync(ImageConvertRequest request)
    {
        var response = await _http.PostAsJsonAsync("/api/v1/images/convert", request);
        response.EnsureSuccessStatusCode();
        return (await response.Content.ReadFromJsonAsync<JobStatus>())!;
    }

    public async Task<JobStatus> GetImageJobStatusAsync(string jobId)
    {
        return (await _http.GetFromJsonAsync<JobStatus>($"/api/v1/images/jobs/{jobId}"))!;
    }

    public async Task<string> GetImageJobDownloadUrlAsync(string jobId)
    {
        var response = await _http.GetFromJsonAsync<DownloadUrlResponse>($"/api/v1/images/jobs/{jobId}/download");
        return response?.Url ?? "";
    }

    // PDFs
    public async Task<JobStatus> MergePdfsAsync(string[] sourceKeys)
    {
        var request = new PdfMergeRequest(sourceKeys);
        var response = await _http.PostAsJsonAsync("/api/v1/pdfs/merge", request);
        response.EnsureSuccessStatusCode();
        return (await response.Content.ReadFromJsonAsync<JobStatus>())!;
    }

    public async Task<JobStatus> SplitPdfAsync(string sourceKey, string ranges)
    {
        // Parse ranges like "1-5, 8, 10-12" into list of [start, end] pairs
        var pageRanges = ParsePageRanges(ranges);
        var request = new PdfSplitRequest(sourceKey, pageRanges);
        var response = await _http.PostAsJsonAsync("/api/v1/pdfs/split", request);
        response.EnsureSuccessStatusCode();
        return (await response.Content.ReadFromJsonAsync<JobStatus>())!;
    }

    private static List<int[]> ParsePageRanges(string ranges)
    {
        var result = new List<int[]>();
        var parts = ranges.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries);
        foreach (var part in parts)
        {
            if (part.Contains('-'))
            {
                var rangeParts = part.Split('-');
                if (rangeParts.Length == 2 && int.TryParse(rangeParts[0], out var start) && int.TryParse(rangeParts[1], out var end))
                {
                    result.Add(new[] { start, end });
                }
            }
            else if (int.TryParse(part, out var page))
            {
                result.Add(new[] { page, page });
            }
        }
        return result;
    }

    public async Task<JobStatus> GetPdfJobStatusAsync(string jobId)
    {
        return (await _http.GetFromJsonAsync<JobStatus>($"/api/v1/pdfs/jobs/{jobId}"))!;
    }

    public async Task<string> GetPdfJobDownloadUrlAsync(string jobId)
    {
        var response = await _http.GetFromJsonAsync<DownloadUrlResponse>($"/api/v1/pdfs/jobs/{jobId}/download");
        return response?.Url ?? "";
    }

    // Videos
    public async Task<VideoFormatsResponse> GetVideoFormatsAsync()
    {
        return (await _http.GetFromJsonAsync<VideoFormatsResponse>("/api/v1/videos/formats"))!;
    }

    public async Task<JobStatus> ExtractAudioAsync(VideoExtractAudioRequest request)
    {
        var response = await _http.PostAsJsonAsync("/api/v1/videos/extract-audio", request);
        response.EnsureSuccessStatusCode();
        return (await response.Content.ReadFromJsonAsync<JobStatus>())!;
    }

    public async Task<JobStatus> SplitVideoAsync(VideoSplitRequest request)
    {
        var response = await _http.PostAsJsonAsync("/api/v1/videos/split", request);
        response.EnsureSuccessStatusCode();
        return (await response.Content.ReadFromJsonAsync<JobStatus>())!;
    }

    public async Task<JobStatus> CompressVideoAsync(VideoCompressRequest request)
    {
        var response = await _http.PostAsJsonAsync("/api/v1/videos/compress", request);
        response.EnsureSuccessStatusCode();
        return (await response.Content.ReadFromJsonAsync<JobStatus>())!;
    }

    public async Task<JobStatus> GetVideoJobStatusAsync(string jobId)
    {
        return (await _http.GetFromJsonAsync<JobStatus>($"/api/v1/videos/jobs/{jobId}"))!;
    }

    public async Task<string> GetVideoJobDownloadUrlAsync(string jobId)
    {
        var response = await _http.GetFromJsonAsync<DownloadUrlResponse>($"/api/v1/videos/jobs/{jobId}/download");
        return response?.Url ?? "";
    }

    // AI
    public async Task<AiOptionsResponse> GetAiOptionsAsync()
    {
        return (await _http.GetFromJsonAsync<AiOptionsResponse>("/api/v1/ai/options"))!;
    }

    public async Task<JobStatus> GenerateImageAsync(AiGenerateRequest request)
    {
        var response = await _http.PostAsJsonAsync("/api/v1/ai/generate", request);
        response.EnsureSuccessStatusCode();
        return (await response.Content.ReadFromJsonAsync<JobStatus>())!;
    }

    public async Task<JobStatus> EditImageAsync(AiEditRequest request)
    {
        var response = await _http.PostAsJsonAsync("/api/v1/ai/edit", request);
        response.EnsureSuccessStatusCode();
        return (await response.Content.ReadFromJsonAsync<JobStatus>())!;
    }

    public async Task<JobStatus> RemoveBackgroundAsync(string sourceKey)
    {
        var request = new AiRemoveBackgroundRequest(sourceKey);
        var response = await _http.PostAsJsonAsync("/api/v1/ai/remove-background", request);
        response.EnsureSuccessStatusCode();
        return (await response.Content.ReadFromJsonAsync<JobStatus>())!;
    }

    public async Task<JobStatus> DescribeImageAsync(string sourceKey)
    {
        var request = new AiDescribeRequest(sourceKey);
        var response = await _http.PostAsJsonAsync("/api/v1/ai/describe", request);
        response.EnsureSuccessStatusCode();
        return (await response.Content.ReadFromJsonAsync<JobStatus>())!;
    }

    public async Task<JobStatus> GetAiJobStatusAsync(string jobId)
    {
        return (await _http.GetFromJsonAsync<JobStatus>($"/api/v1/ai/jobs/{jobId}"))!;
    }

    public async Task<string> GetAiJobDownloadUrlAsync(string jobId)
    {
        var response = await _http.GetFromJsonAsync<DownloadUrlResponse>($"/api/v1/ai/jobs/{jobId}/download");
        return response?.Url ?? "";
    }

    // Analytics
    public async Task<UsageStats?> GetUsageStatsAsync(string? startDate = null, string? endDate = null)
    {
        try
        {
            var query = new List<string>();
            if (startDate != null) query.Add($"start_date={startDate}");
            if (endDate != null) query.Add($"end_date={endDate}");
            var qs = query.Count > 0 ? "?" + string.Join("&", query) : "";

            var response = await _http.GetFromJsonAsync<UserUsageResponse>($"/api/v1/analytics/usage/me{qs}");
            if (response == null) return null;

            // Convert to simplified UsageStats for dashboard
            var totalOps = response.FileOperations.Sum(o => o.Count);
            var aiOps = response.AiOperations.Sum(o => o.Count);
            var aiCost = response.AiOperations.Sum(o => o.TotalCostUsd);
            var storageBytes = response.FileOperations.Sum(o => o.TotalBytes ?? 0);

            return new UsageStats(
                totalOps,
                aiOps,
                aiCost.ToString("F2"),
                storageBytes,
                response.PeriodStart,
                response.PeriodEnd
            );
        }
        catch
        {
            return null;
        }
    }

    public async Task<List<UsageTrend>> GetUsageTrendsAsync(int days = 30)
    {
        try
        {
            var response = await _http.GetFromJsonAsync<UsageTrendResponse>($"/api/v1/analytics/trends/me?days={days}");
            if (response?.DataPoints == null) return new();

            return response.DataPoints.Select(dp => new UsageTrend(
                dp.Date,
                dp.Operations,
                0, // AI operations not in daily data
                dp.AiCostUsd
            )).ToList();
        }
        catch
        {
            return new();
        }
    }

    // Feedback
    public async Task<bool> IsFeedbackEnabledAsync()
    {
        try
        {
            var response = await _http.GetFromJsonAsync<FeedbackEnabledResponse>("/api/v1/feedback/enabled");
            return response?.Enabled ?? false;
        }
        catch
        {
            return false;
        }
    }

    public async Task<FeedbackResponse> SubmitFeedbackAsync(string title, string description, string feedbackType)
    {
        var request = new FeedbackRequest(title, description, feedbackType);
        var response = await _http.PostAsJsonAsync("/api/v1/feedback", request);
        response.EnsureSuccessStatusCode();
        return (await response.Content.ReadFromJsonAsync<FeedbackResponse>())!;
    }
}
