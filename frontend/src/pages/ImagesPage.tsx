import { useState, useCallback, useEffect } from 'react';
import {
  Container,
  Title,
  Stack,
  Paper,
  Select,
  Button,
  Group,
  Text,
  Slider,
  NumberInput,
  Divider,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { IconTransform } from '@tabler/icons-react';
import { FileUpload } from '../components/FileUpload';
import { FileList } from '../components/FileList';
import { JobList } from '../components/JobList';
import { useFileUpload } from '../hooks/useFileUpload';
import { useJobPoller } from '../hooks/useJobPoller';
import { imageApi, uploadApi } from '../api/client';
import type { UploadedFile } from '../types';

const IMAGE_FORMATS = ['png', 'jpg', 'webp', 'gif', 'bmp', 'tiff'];

const IMAGE_ACCEPT = {
  'image/*': ['.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp', '.tiff', '.heic', '.heif'],
};

export function ImagesPage() {
  const { uploads, uploadedFiles, uploadFiles, setUploadedFiles } = useFileUpload();
  const [selectedFiles, setSelectedFiles] = useState<string[]>([]);
  const [targetFormat, setTargetFormat] = useState<string>('webp');
  const [quality, setQuality] = useState<number>(85);
  const [resizeWidth, setResizeWidth] = useState<number | ''>('');
  const [resizeHeight, setResizeHeight] = useState<number | ''>('');
  const [converting, setConverting] = useState(false);

  const { jobs, addJob, removeJob } = useJobPoller(imageApi.getJobStatus, {
    onComplete: () => {
      notifications.show({
        title: 'Conversion Complete',
        message: 'Your image has been converted successfully',
        color: 'green',
      });
    },
    onError: (job) => {
      notifications.show({
        title: 'Conversion Failed',
        message: job.error || 'An error occurred',
        color: 'red',
      });
    },
  });

  // Load existing files on mount
  useEffect(() => {
    const loadFiles = async () => {
      try {
        const files = await uploadApi.listFiles();
        const imageFiles = files.filter((f) => f.content_type.startsWith('image/'));
        setUploadedFiles(imageFiles);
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
    setSelectedFiles((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]
    );
  }, []);

  const handleConvert = useCallback(async () => {
    if (selectedFiles.length === 0) {
      notifications.show({
        title: 'No files selected',
        message: 'Please select at least one image to convert',
        color: 'yellow',
      });
      return;
    }

    setConverting(true);
    try {
      const conversionJobs = await Promise.all(
        selectedFiles.map((fileKey) =>
          imageApi.convert({
            file_key: fileKey,
            target_format: targetFormat,
            quality: targetFormat !== 'png' ? quality : undefined,
            resize_width: resizeWidth || undefined,
            resize_height: resizeHeight || undefined,
          })
        )
      );

      conversionJobs.forEach((job) => addJob(job));
      setSelectedFiles([]);

      notifications.show({
        title: 'Conversion Started',
        message: `Converting ${conversionJobs.length} image(s) to ${targetFormat.toUpperCase()}`,
        color: 'blue',
      });
    } catch {
      notifications.show({
        title: 'Error',
        message: 'Failed to start conversion',
        color: 'red',
      });
    } finally {
      setConverting(false);
    }
  }, [selectedFiles, targetFormat, quality, resizeWidth, resizeHeight, addJob]);

  const handleDownload = useCallback(async (jobId: string) => {
    try {
      const url = await imageApi.downloadResult(jobId);
      window.open(url, '_blank');
    } catch {
      notifications.show({
        title: 'Download Failed',
        message: 'Could not download the converted image',
        color: 'red',
      });
    }
  }, []);

  const handleDeleteFile = useCallback(
    async (key: string) => {
      try {
        await uploadApi.deleteFile(key);
        setUploadedFiles((prev: UploadedFile[]) => prev.filter((f) => f.key !== key));
        setSelectedFiles((prev) => prev.filter((k) => k !== key));
      } catch {
        notifications.show({
          title: 'Delete Failed',
          message: 'Could not delete the file',
          color: 'red',
        });
      }
    },
    [setUploadedFiles]
  );

  return (
    <Container size="lg">
      <Stack gap="xl">
        <div>
          <Title order={2}>Image Conversion</Title>
          <Text c="dimmed">Convert images between formats (PNG, JPG, WEBP, GIF, BMP, TIFF, HEIC)</Text>
        </div>

        <Paper p="md" withBorder>
          <FileUpload
            onDrop={handleDrop}
            uploads={uploads}
            accept={IMAGE_ACCEPT}
            title="Drop images here"
            description="Supports PNG, JPG, WEBP, GIF, BMP, TIFF, HEIC"
          />
        </Paper>

        {uploadedFiles.length > 0 && (
          <Paper p="md" withBorder>
            <FileList
              files={uploadedFiles}
              selectedFiles={selectedFiles}
              onSelect={handleSelect}
              onDelete={handleDeleteFile}
              selectable
              title="Select images to convert"
            />
          </Paper>
        )}

        {selectedFiles.length > 0 && (
          <Paper p="md" withBorder>
            <Stack gap="md">
              <Title order={4}>Conversion Options</Title>

              <Select
                label="Target Format"
                value={targetFormat}
                onChange={(v) => v && setTargetFormat(v)}
                data={IMAGE_FORMATS.map((f) => ({ value: f, label: f.toUpperCase() }))}
              />

              {targetFormat !== 'png' && (
                <div>
                  <Text size="sm" mb="xs">
                    Quality: {quality}%
                  </Text>
                  <Slider
                    value={quality}
                    onChange={setQuality}
                    min={10}
                    max={100}
                    marks={[
                      { value: 25, label: '25%' },
                      { value: 50, label: '50%' },
                      { value: 75, label: '75%' },
                      { value: 100, label: '100%' },
                    ]}
                  />
                </div>
              )}

              <Divider label="Optional Resize" labelPosition="center" />

              <Group grow>
                <NumberInput
                  label="Width (px)"
                  placeholder="Auto"
                  value={resizeWidth}
                  onChange={(v) => setResizeWidth(typeof v === 'number' ? v : '')}
                  min={1}
                  max={10000}
                />
                <NumberInput
                  label="Height (px)"
                  placeholder="Auto"
                  value={resizeHeight}
                  onChange={(v) => setResizeHeight(typeof v === 'number' ? v : '')}
                  min={1}
                  max={10000}
                />
              </Group>

              <Button
                leftSection={<IconTransform size={18} />}
                onClick={handleConvert}
                loading={converting}
                fullWidth
              >
                Convert {selectedFiles.length} Image{selectedFiles.length !== 1 && 's'}
              </Button>
            </Stack>
          </Paper>
        )}

        <JobList jobs={jobs} onDownload={handleDownload} onRemove={removeJob} title="Conversions" />
      </Stack>
    </Container>
  );
}
