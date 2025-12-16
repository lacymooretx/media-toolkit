import { useState, useCallback, useEffect } from 'react';
import {
  Container,
  Title,
  Stack,
  Paper,
  Button,
  Text,
  Select,
  NumberInput,
  Tabs,
  Slider,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { IconMusic, IconScissors, IconFileZip } from '@tabler/icons-react';
import { FileUpload } from '../components/FileUpload';
import { FileList } from '../components/FileList';
import { JobList } from '../components/JobList';
import { useFileUpload } from '../hooks/useFileUpload';
import { useJobPoller } from '../hooks/useJobPoller';
import { videoApi, uploadApi } from '../api/client';
import type { UploadedFile } from '../types';

const VIDEO_ACCEPT = {
  'video/*': ['.mp4', '.mov', '.avi', '.mkv', '.webm', '.wmv', '.flv'],
};

const AUDIO_FORMATS = [
  { value: 'mp3', label: 'MP3' },
  { value: 'aac', label: 'AAC' },
  { value: 'wav', label: 'WAV' },
  { value: 'flac', label: 'FLAC' },
  { value: 'ogg', label: 'OGG' },
];

const COMPRESSION_PRESETS = [
  { value: 'ultrafast', label: 'Ultrafast (lower quality)' },
  { value: 'fast', label: 'Fast' },
  { value: 'medium', label: 'Medium (balanced)' },
  { value: 'slow', label: 'Slow (higher quality)' },
  { value: 'veryslow', label: 'Very Slow (best quality)' },
];

const RESOLUTIONS = [
  { value: '', label: 'Keep original' },
  { value: '3840x2160', label: '4K (3840x2160)' },
  { value: '1920x1080', label: '1080p (1920x1080)' },
  { value: '1280x720', label: '720p (1280x720)' },
  { value: '854x480', label: '480p (854x480)' },
  { value: '640x360', label: '360p (640x360)' },
];

export function VideosPage() {
  const { uploads, uploadedFiles, uploadFiles, setUploadedFiles } = useFileUpload();
  const [selectedFile, setSelectedFile] = useState<string>('');
  const [processing, setProcessing] = useState(false);

  // Extract audio options
  const [audioFormat, setAudioFormat] = useState<string>('mp3');
  const [audioBitrate, setAudioBitrate] = useState<string>('192k');

  // Split options
  const [splitParts, setSplitParts] = useState<number>(2);

  // Compress options
  const [compressPreset, setCompressPreset] = useState<string>('medium');
  const [targetSizeMb, setTargetSizeMb] = useState<number | ''>('');
  const [resolution, setResolution] = useState<string>('');

  const { jobs, addJob, removeJob } = useJobPoller(videoApi.getJobStatus, {
    onComplete: () => {
      notifications.show({
        title: 'Video Processing Complete',
        message: 'Your video has been processed successfully',
        color: 'green',
      });
    },
    onError: (job) => {
      notifications.show({
        title: 'Video Processing Failed',
        message: job.error || 'An error occurred',
        color: 'red',
      });
    },
  });

  // Load existing video files on mount
  useEffect(() => {
    const loadFiles = async () => {
      try {
        const files = await uploadApi.listFiles();
        const videoFiles = files.filter((f) => f.content_type.startsWith('video/'));
        setUploadedFiles(videoFiles);
      } catch (error) {
        console.error('Error loading files:', error);
      }
    };
    loadFiles();
  }, [setUploadedFiles]);

  const handleDrop = useCallback(
    async (files: File[]) => {
      await uploadFiles(files);
    },
    [uploadFiles]
  );

  const handleSelect = useCallback((key: string) => {
    setSelectedFile((prev) => (prev === key ? '' : key));
  }, []);

  const handleExtractAudio = useCallback(async () => {
    if (!selectedFile) {
      notifications.show({
        title: 'No video selected',
        message: 'Please select a video first',
        color: 'yellow',
      });
      return;
    }

    setProcessing(true);
    try {
      const job = await videoApi.extractAudio({
        file_key: selectedFile,
        format: audioFormat as 'mp3' | 'aac' | 'wav' | 'flac' | 'ogg',
        bitrate: audioBitrate,
      });
      addJob(job);
      notifications.show({
        title: 'Extraction Started',
        message: `Extracting audio as ${audioFormat.toUpperCase()}`,
        color: 'blue',
      });
    } catch {
      notifications.show({
        title: 'Error',
        message: 'Failed to start extraction',
        color: 'red',
      });
    } finally {
      setProcessing(false);
    }
  }, [selectedFile, audioFormat, audioBitrate, addJob]);

  const handleSplit = useCallback(async () => {
    if (!selectedFile) {
      notifications.show({
        title: 'No video selected',
        message: 'Please select a video first',
        color: 'yellow',
      });
      return;
    }

    setProcessing(true);
    try {
      const job = await videoApi.split({
        file_key: selectedFile,
        parts: splitParts,
      });
      addJob(job);
      notifications.show({
        title: 'Split Started',
        message: `Splitting video into ${splitParts} parts`,
        color: 'blue',
      });
    } catch {
      notifications.show({
        title: 'Error',
        message: 'Failed to start split',
        color: 'red',
      });
    } finally {
      setProcessing(false);
    }
  }, [selectedFile, splitParts, addJob]);

  const handleCompress = useCallback(async () => {
    if (!selectedFile) {
      notifications.show({
        title: 'No video selected',
        message: 'Please select a video first',
        color: 'yellow',
      });
      return;
    }

    setProcessing(true);
    try {
      const job = await videoApi.compress({
        file_key: selectedFile,
        preset: compressPreset,
        target_size_mb: targetSizeMb || undefined,
        resolution: resolution || undefined,
      });
      addJob(job);
      notifications.show({
        title: 'Compression Started',
        message: 'Compressing video',
        color: 'blue',
      });
    } catch {
      notifications.show({
        title: 'Error',
        message: 'Failed to start compression',
        color: 'red',
      });
    } finally {
      setProcessing(false);
    }
  }, [selectedFile, compressPreset, targetSizeMb, resolution, addJob]);

  const handleDownload = useCallback(async (jobId: string) => {
    try {
      const url = await videoApi.downloadResult(jobId);
      window.open(url, '_blank');
    } catch {
      notifications.show({
        title: 'Download Failed',
        message: 'Could not download the processed file',
        color: 'red',
      });
    }
  }, []);

  const handleDeleteFile = useCallback(
    async (key: string) => {
      try {
        await uploadApi.deleteFile(key);
        setUploadedFiles((prev: UploadedFile[]) => prev.filter((f) => f.key !== key));
        if (selectedFile === key) setSelectedFile('');
      } catch {
        notifications.show({
          title: 'Delete Failed',
          message: 'Could not delete the file',
          color: 'red',
        });
      }
    },
    [selectedFile, setUploadedFiles]
  );

  return (
    <Container size="lg">
      <Stack gap="xl">
        <div>
          <Title order={2}>Video Tools</Title>
          <Text c="dimmed">Extract audio, split videos, or compress video files</Text>
        </div>

        <Paper p="md" withBorder>
          <FileUpload
            onDrop={handleDrop}
            uploads={uploads}
            accept={VIDEO_ACCEPT}
            title="Drop videos here"
            description="Supports MP4, MOV, AVI, MKV, WebM, WMV, FLV"
          />
        </Paper>

        {uploadedFiles.length > 0 && (
          <Paper p="md" withBorder>
            <FileList
              files={uploadedFiles}
              selectedFiles={selectedFile ? [selectedFile] : []}
              onSelect={handleSelect}
              onDelete={handleDeleteFile}
              selectable
              title="Select a video"
            />
          </Paper>
        )}

        {selectedFile && (
          <Tabs defaultValue="extract">
            <Tabs.List>
              <Tabs.Tab value="extract" leftSection={<IconMusic size={16} />}>
                Extract Audio
              </Tabs.Tab>
              <Tabs.Tab value="split" leftSection={<IconScissors size={16} />}>
                Split Video
              </Tabs.Tab>
              <Tabs.Tab value="compress" leftSection={<IconFileZip size={16} />}>
                Compress
              </Tabs.Tab>
            </Tabs.List>

            <Tabs.Panel value="extract" pt="md">
              <Paper p="md" withBorder>
                <Stack gap="md">
                  <Select
                    label="Audio Format"
                    value={audioFormat}
                    onChange={(v) => v && setAudioFormat(v)}
                    data={AUDIO_FORMATS}
                  />

                  <Select
                    label="Bitrate"
                    value={audioBitrate}
                    onChange={(v) => v && setAudioBitrate(v)}
                    data={[
                      { value: '128k', label: '128 kbps' },
                      { value: '192k', label: '192 kbps' },
                      { value: '256k', label: '256 kbps' },
                      { value: '320k', label: '320 kbps' },
                    ]}
                  />

                  <Button
                    leftSection={<IconMusic size={18} />}
                    onClick={handleExtractAudio}
                    loading={processing}
                  >
                    Extract Audio
                  </Button>
                </Stack>
              </Paper>
            </Tabs.Panel>

            <Tabs.Panel value="split" pt="md">
              <Paper p="md" withBorder>
                <Stack gap="md">
                  <div>
                    <Text size="sm" mb="xs">
                      Number of parts: {splitParts}
                    </Text>
                    <Slider
                      value={splitParts}
                      onChange={setSplitParts}
                      min={2}
                      max={20}
                      marks={[
                        { value: 2, label: '2' },
                        { value: 5, label: '5' },
                        { value: 10, label: '10' },
                        { value: 20, label: '20' },
                      ]}
                    />
                  </div>

                  <Button
                    leftSection={<IconScissors size={18} />}
                    onClick={handleSplit}
                    loading={processing}
                  >
                    Split into {splitParts} Parts
                  </Button>
                </Stack>
              </Paper>
            </Tabs.Panel>

            <Tabs.Panel value="compress" pt="md">
              <Paper p="md" withBorder>
                <Stack gap="md">
                  <Select
                    label="Compression Preset"
                    value={compressPreset}
                    onChange={(v) => v && setCompressPreset(v)}
                    data={COMPRESSION_PRESETS}
                  />

                  <NumberInput
                    label="Target Size (MB)"
                    description="Optional: Compress to a specific file size"
                    placeholder="Leave empty for auto"
                    value={targetSizeMb}
                    onChange={(v) => setTargetSizeMb(typeof v === 'number' ? v : '')}
                    min={1}
                  />

                  <Select
                    label="Resolution"
                    value={resolution}
                    onChange={(v) => setResolution(v || '')}
                    data={RESOLUTIONS}
                  />

                  <Button
                    leftSection={<IconFileZip size={18} />}
                    onClick={handleCompress}
                    loading={processing}
                  >
                    Compress Video
                  </Button>
                </Stack>
              </Paper>
            </Tabs.Panel>
          </Tabs>
        )}

        <JobList jobs={jobs} onDownload={handleDownload} onRemove={removeJob} title="Video Jobs" />
      </Stack>
    </Container>
  );
}
